from decimal import Decimal as D, localcontext

import pytest

from research.p01 import alpha, beta, fixtures
from research.p03 import engine
from research.p04 import data, metrics, signals
from research.p04.portfolio import Portfolio, CASH

T=fixtures.T


def rows(name,step):
    return fixtures.series(step,name)


def test_partition_and_holdout_guard():
    dev,val = (data.partition(k) for k in ('development','validation'))
    assert len(dev.decisions()) == 10512-25 and len(val.decisions()) == 3504-25
    assert next(iter(val.decisions())) == dev.end+1800
    assert dev.decisions()[-1] == dev.end-25*1800
    assert not dev.contains_trade(dev.end-12*3600,12)
    assert dev.contains_trade(dev.end-12*3600-1800,12)
    with pytest.raises(ValueError,match='PHASE_NOT_AUTHORIZED'):
        data.load(None,None,'holdout')
    with pytest.raises(ValueError,match='FINAL_HOLDOUT_DENIED'):
        metrics.final_gate({},{})


@pytest.mark.parametrize('name',fixtures.METHODS+('R10',))
def test_exact_cached_against_p01_p03(name):
    raw = {s:rows(name,s) for s in fixtures.STEPS}
    calcs = {s:signals.Calculations(data.Bars(series,s)) for s,series in raw.items()}
    fast = signals.state_at(calcs,T)
    slow = alpha.prepare(raw,T)
    independent = beta.prepare(raw,T)
    primary = engine.evaluate(engine.Synthetic({'BTC':raw}),T,'a'*40)
    decision_grid = signals.evaluate(fast,T,'BTC')
    for s,record in zip(fixtures.METHODS,primary):
        for v in signals.VARIANTS:
            features = alpha.features(fast,s,v)
            assert features == alpha.features(slow,s,v)
            ref = beta.decide(s,v,beta.features(independent,s,v),T,'BTC-USDT')
            trade,status,reason = decision_grid[s+v]
            assert (status,reason)==(ref['status'],ref['reason'])
            if trade:
                assert trade['id']==ref['id'] and trade['stop']==ref['stop']
            if v=='B':
                assert status==record['status'] and reason==record['reason']
                if trade:
                    assert engine.signal_record(s,trade)['id']==record['signal']['id']
    # Hourly comparator substitutes the same 1h window into the trigger leg.
    t=T-T%3600
    with localcontext(alpha._CTX):
        adapted = {1800:alpha._frame(raw[3600],t,3600,t),3600:slow[3600],14400:slow[14400]}
    cached = signals.state_at(calcs,t,3600)
    hourly = signals.evaluate(cached,t,'BTC',hourly=True)
    for s in fixtures.METHODS:
        assert alpha.features(cached,s,'B')==alpha.features(adapted,s,'B')
        b_state = {1800:independent[3600],3600:independent[3600],14400:independent[14400]}
        reference = beta.decide(s,'B',beta.features(b_state,s,'B'),t,'BTC-USDT')
        trade,status,reason = hourly[s+'-1h']
        assert (status,reason)==(reference['status'],reference['reason'])
        if trade:
            assert trade['id']!=reference['id'] and trade['target']==reference['target']


def test_future_mutation_and_rolling_seed():
    raw={s:rows('R10',s) for s in fixtures.STEPS}
    for s,series in raw.items():
        end=T-T%s
        series.insert(0,[end-600*s,'900','901','899','900','100'])
        series.append([end+s,'902','905','901','904','900'])
    def calc(raw):
        return {s:signals.Calculations(data.Bars(r,s)) for s,r in raw.items()}
    original = signals.state_at(calc(raw),T)
    for s,series in raw.items():
        series[-1][1:] = ['1','2','1','2','3333']
    assert signals.state_at(calc(raw),T)==original
    t=T+1800
    next_state=signals.state_at(calc(raw),t)
    for s in fixtures.METHODS:
        assert alpha.features(next_state,s,'B')==alpha.features(alpha.prepare(raw,t),s,'B')


def candidate(hours=4):
    return dict(id='test',entry=D(100),stop=D(95),target=D(112),invalidate=D(96),
                hours=hours,regime='UP4')


def book(cost=1,latency=0):
    return Portfolio(data.Partition(T-1800,T+86400),cost,latency)


def test_costs_risk_cash_position_and_order():
    run=book()
    mid={'BTC':D(100)}
    entry=run.entry(T,'BTC',candidate(),mid)
    assert entry['buy']==D('100.1') and abs(entry['fee']-D('.5'))<D('1e-25')
    assert entry['risk']<=50 and run.cash<CASH
    assert run.entry(T,'BTC',candidate(),mid)[0]['reason']=='SYMBOL_CAP'
    for s in ('ETH','SOL','BNB','ADA'):
        mid[s]=D(100)
        assert run.entry(T,s,candidate(),mid)['event']=='ENTRY'
    assert list(run.positions)==['BTC','ETH','SOL','BNB','ADA']
    assert run.entry(T,'XRP',candidate(),mid|{'XRP':D(100)})[0]['reason']=='POSITION_CAP'
    run=book()
    run.cash=D(4)
    # Large gap risk scales size down, so simulate a cash constraint with marked inventory.
    held=book()
    held.entry(T,'BTC',candidate(),mid)
    run.positions=held.positions
    assert run.entry(T,'ETH',candidate(),mid)[0]['reason']=='CASH'
    for cost in (D('1.5'),D(2)):
        expensive=book(cost)
        assert expensive.entry(T,'BTC',candidate(),mid)['buy']==100*(1+cost*D('.001'))


@pytest.mark.parametrize('opening,reason',[('94','GAP_STOP'),('113','GAP_TARGET')])
def test_gaps_and_same_open_reentry(opening,reason):
    run=book()
    run.entry(T,'BTC',candidate(),{'BTC':D(100)})
    event,=run.at_open(T+1800,{'BTC':D(opening)})
    assert event['reason']==reason
    assert event['ref']==(D(94) if reason=='GAP_STOP' else D(112))
    assert abs(run.cash-CASH-event['pnl'])<D('1e-23')
    assert run.entry(T+1800,'BTC',candidate(),{'BTC':D(100)})['event']=='ENTRY'


def test_intrabar_priority_close_time_and_missing():
    run=book()
    mid={'BTC':D(100)}
    run.entry(T,'BTC',candidate(),mid)
    assert not list(run.at_open(T,mid))
    event,=run.path(T,{'BTC':(D(100),D(113),D(94),D(111))},{'BTC'})
    assert event['reason']=='BOTH_STOP'
    run.entry(T,'BTC',candidate(),mid)
    quiet={'BTC':(D(100),D(103),D(98),D(101))}
    assert not list(run.path(T,quiet,{'BTC'}))
    assert list(run.at_open(T+1800,mid))[0]['reason']=='CLOSE_RULE'
    run.entry(T,'BTC',candidate(),mid)
    assert not list(run.at_open(T+4*3600-1800,mid))
    assert list(run.at_open(T+4*3600,mid))[0]['reason']=='TIME'
    run.entry(T,'BTC',candidate(),mid)
    assert list(run.at_open(T+1800,{}))[0]['event']=='UNRESOLVED'
    assert run.equity({}) is None


def test_latency_invalidation_containment():
    for delay in (1800,3600):
        assert book(latency=delay).entry(T,'BTC',candidate(),{'BTC':D(100)})['reason']=='EXPIRED'
    assert book().entry(T,'BTC',candidate(),{'BTC':D(96)})['reason']=='INVALIDATED'
    assert book().entry(T,'BTC',candidate(),{})['reason']=='MISSING_OPEN'
    assert book().entry(T+72000,'BTC',candidate(),{'BTC':D(100)})['reason']=='BOUNDARY'
    assert book().entry(T,'BTC',candidate(),{'BTC':D(111)})['reason']=='NET_RISK_REWARD'


def test_selection_no_fallback_and_undefined_metrics():
    good=dict(resolved=100,daily_mean=D('.01'),max_drawdown=D('.15'),unresolved=0,marks_missing=0)
    dev={s+v:good.copy() for s in metrics.METHODS for v in 'BLH'}
    dev['S02B']['resolved']=99
    dev['S02L']['max_drawdown']=D('.151')
    dev['S03B']['daily_mean']=0
    chosen,findings=metrics.select(dev)
    assert chosen==dict(S01='S01B',S02='S02H',S03='S03L',S04='S04B',S05='S05B')
    assert findings['S02B']==['TRADE_FLOOR']
    dev['S01B']['resolved']=49
    assert not metrics.validate(chosen,dev)['S01']['passed']
    dev['S01B']['resolved']=50
    assert metrics.validate(chosen,dev)['S01']['passed']
    assert metrics.Metrics().summary()['profit_factor'] is None
    assert metrics.correlation([1,1],[2,2]) is None


def test_synchronized_bootstrap_holm_and_synthetic_gate():
    vec={'a':[1.,2.,3.,4.],'b':[2.,4.,6.,8.],'zero':[0.]*4}
    p=metrics.shared_blocks(vec,3,200)
    assert p==metrics.shared_blocks(vec,3,200)
    assert abs(p['a']['lower']*2-p['b']['lower'])<1e-12
    assert p['zero']['p']==1 and p['zero']['lower']==0
    assert metrics.holm(dict(S01=.001,S02=.02,S03=1,S04=1,S05=1))['S02']==.08
    vectors=dict(S01=[.001]*70,cash=[0.]*70,simple=[0.]*70)
    trades=[dict(symbol=str(i%10),entry_at=86400*i,exit_at=86400*i+1,
                 regime=('UP4','RANGE4')[i%2]) for i in range(60)]
    a=dict(trades=trades,start=0,unresolved=0,marks_missing=0,concentration=.2,expectancy=1.,
           profit_factor=2.,max_drawdown=.1,cost_15_mean=.001,cost_2_mean=.0005)
    assert metrics.final_gate(vectors,{'S01':a},synthetic=True)['S01']['status']=='INCONCLUSIVE'
    a['trades']=[t|dict(entry_at=t['entry_at']+j*1800,exit_at=t['exit_at']+j*1800)
                 for t in trades for j in range(4)]
    a.update(concentration=D('.40'), profit_factor=D('1.20'), max_drawdown=D('.15'))
    assert metrics.final_gate(vectors,{'S01':a},synthetic=True)['S01']['status']=='PASS'
    a['concentration']=D('.400000000000000001')
    assert metrics.final_gate(vectors,{'S01':a},synthetic=True)['S01']['status']=='FAIL'


def test_synthetic_replay_outputs(tmp_path,monkeypatch):
    from research.p04 import replay
    import gzip, json
    raw={s:rows('S01',s) for s in fixtures.STEPS}
    for s,series in raw.items():
        end=series[-1][0]
        for i in range(1,28):
            series.append([end+i*s,'104','105','103','104','10'])
    history = {'BTC':{s:data.Bars(r,s) for s,r in raw.items()}}
    part = data.Partition(T-1800,T+26*1800)
    allowed={'S01B','cash'}
    monkeypatch.setattr(engine,'SYMBOLS',('BTC',))
    monkeypatch.setattr(replay,'_GLOBAL',(history,part,tmp_path,allowed))
    assert replay.generate_symbol('BTC')=='BTC'
    report=replay.simulate(history,part,tmp_path,allowed)
    assert report['portfolios']['S01B']['latency-30']['events']=={'NONFILL:EXPIRED':1}
    with gzip.open(tmp_path/'BTC.jsonl.gz','rb') as f:
        stamp,status,decisions=json.loads(f.readline())
        assert stamp==T and status=={'S01B':'TRIGGERED'}
        assert set(decisions)=={'S01B'}
    assert not report['portfolios']['cash']['base']['unresolved']
    assert report['portfolios']['cash']['base']['pnl']==0
