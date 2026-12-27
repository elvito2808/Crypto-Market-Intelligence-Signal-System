"""Offline screen, integrity, causality and coverage checks."""
from decimal import Decimal as D
import json
import random
import sys
import pytest

from tools import analyze, current, opportunities as op, btc_context as bc, recorder
from test_btc_context import packet, END
from test_current import live
from tools.kucoin import utc


def series(returns):
    out=[D(1)]
    for r in returns:
        out.append(out[-1]*(1+D(r)/100))
    return out


def test_lag_orientation_and_common_sample():
    rng=random.Random(257)
    x=[rng.randrange(-5,6) for _ in range(194)]
    curve=op.lag_table(series(x),series([0]*3+x[:-3]),'5m')
    assert curve['pairs']==146
    row=next(r for r in curve['rows'] if r['minutes']==15)
    assert abs(D(row['btc_leads'])-1)<D('1e-20')
    assert abs(D(row['asset_leads']))<D('.4')
    assert op.lag_table(series(x),[D(1)]*195,'5m')['status']=='ZERO_VARIANCE'
    assert op.lag_table([],[],'1h')['rows']==[]


def test_residual_excludes_event():
    x=[1,-1]*36
    a=series(x+[2])
    one=op.residual(a,series([v*2 for v in x]+[1]))
    two=op.residual(a,series([v*2 for v in x]+[8]))
    assert one['beta']==two['beta']
    assert abs(D(one['beta'])-2)<D('1e-20')
    assert abs(D(one['residual_pp'])+3)<D('1e-20')
    assert one['lagging_rally'] and not two['lagging_rally']
    assert op.residual(a[:-1],a[:-1])['status']=='INCOMPLETE'
    assert op.residual([D(1)]*74,a)['status']=='ZERO_VARIANCE'


def ticker(bases):
    return dict(code='200000',data=dict(time=END*1000,ticker=[
        dict(symbol=base+'-USDT',buy='10',sell='10.01') for base in bases]))


def symbols(bases):
    return dict(code='200000',data=[
        dict(symbol=b+'-USDT',baseCurrency=b,quoteCurrency='USDT',enableTrading=True) for b in bases])


def test_identity_and_cost_gate():
    s=symbols(['BTC','BTC','LINK','SOL','ETH','OTHER'])
    s['data'][3]['enableTrading']=False
    s['data'][4]['quoteCurrency']='USD'
    assert op.active_symbols(s)=={'LINK'}
    t=ticker(['SOL','SOL','LINK','ETH'])
    t['data']['ticker'][-1]['buy']='20'
    fees,_=op.costs(t,END)
    assert set(fees)=={'LINK'} and D('.3')<fees['LINK']<D('.31')
    assert op.costs(t,END+16)[0]==op.costs(t,END-1)[0]=={}


def inputs(bases):
    out={}
    for b in bases:
        meta,rows=packet(b,'1h',169)
        for i,r in enumerate(rows):
            r['quote_turnover']='300' if i<145 or b=='BTC' else '400'
        out[b+'/1h']=(meta,rows)
    return out


def test_screen_missing_and_tied():
    bases={'BTC','SOL','ETH','LINK'}
    p=inputs(bases)
    p['ETH/1h'][1][-1]['closed']=False
    report=op.screen(p,bases,ticker(bases),END)
    assert report['coverage']['usable']==2
    assert report['breadth']['positive']['valid']==2
    assert report['rotation']['status']=='INSUFFICIENT_DATA'
    assert report['ranking']==[dict(asset=b,rank=1,mean_rank='1.5') for b in ('LINK','SOL')]
    assert report['scenario_status']=='NO_SIGNAL' and not report['production_authorized']
    assert 'هیچ سیگنالی' in op.persian(report)
    assert not op.screen(p,bases,{},END)['ranking']


def test_missing_btc():
    bases={'ETH','LINK'}
    r=op.screen(inputs(bases),bases,ticker(bases),END)
    assert not r['ranking'] and r['breadth']['outperform']['valid']==0
    assert r['breadth']['outperform']['pct'] is None


def test_rotation_matched_cohort():
    btc=dict(turnover_usdt='100',previous_turnover_usdt='100')
    alts={b:dict(eth=b=='ETH',outperform=True,relative_24h_pct='2',
                 previous_turnover_usdt='10',turnover_usdt='20') for b in op.ALTS}
    assert op.rotation(alts,btc)['status']=='ALT_PARTICIPATION'
    for b in alts.values():
        b.update(outperform=False,relative_24h_pct='-2',turnover_usdt='5')
    assert op.rotation(alts,btc)['status']=='BTC_CONCENTRATION'
    alts.pop('ETH')
    assert op.rotation(alts,btc)['status']=='INSUFFICIENT_DATA'


def test_cli_and_archive(monkeypatch,capsys,tmp_path):
    bases=['BTC','ETH','LINK']
    def fetch(urls):
        key=next(iter(urls))
        return {key:dict(received_at=utc(END))},{key:(symbols if key=='ku_symbols' else ticker)(bases)}
    p=inputs(bases)
    monkeypatch.setattr(current,'fetch',fetch)
    monkeypatch.setattr(op,'time',lambda:END)
    monkeypatch.setattr(bc,'load',lambda b,i,n,*args:p[b+'/1h'] if i=='1h' else packet(b,i,n))
    monkeypatch.setattr(sys,'argv',['cmiss.py','--screen','--json'])
    assert analyze.main()==0
    r=json.loads(capsys.readouterr().out)
    assert len(r['ranking'])==2 and r['journal']['status']=='RECORDED'
    assert recorder.read(next(tmp_path.rglob('SCREEN-*.json.gz')))['screen']['ranking']==r['ranking']
    assert not list(tmp_path.rglob('CMISS-*.json.gz'))


@pytest.mark.parametrize('bad',[['LINK'],['--archive'],['--interval','4h']])
def test_screen_rejects_mixed_inputs(monkeypatch,bad):
    monkeypatch.setattr(sys,'argv',['cmiss.py','--screen',*bad])
    with pytest.raises(SystemExit):
        analyze.main()


def test_screen_reuses_long_history(monkeypatch):
    cache=op.incremental.Cache('BTC')
    rows=[[t,'10','10','10','10','1','10'] for t in range(END-2161*3600,END,3600)]
    cache.save('BTC','USDT-kucoin-1h-2161',dict(rows=rows,end=END,received=utc(END)))
    def unexpected(*args,**kwargs):
        raise AssertionError('duplicate request')
    meta,tail=bc.load('BTC','1h',169,END,cache,unexpected)
    assert len(tail)==169 and meta['reused']==169 and meta['fetched']==0


def test_volume_direction_and_absent_quotes():
    row=dict(relative_24h_pct='3',volume_multiple='2',turnover_usdt='10000',
             break_even_pct='.3',beta_window=168,downside=dict(status='OK',value='.5'),
             above_ema=True,change_1h='1')
    items={'ETH':dict(row),'SOL':dict(row,change_1h='-1',volume_multiple='10'),
           'LINK':dict(row,break_even_pct=None)}
    assert [r['asset'] for r in op.ranking(items)]==['ETH','SOL']
    assert items['LINK']['unranked']==['break_even_pct']


def test_residual_context_and_insufficient_lags():
    x=[1,-1]*36
    def rows(values):
        return [dict(close=str(p),base_volume='1') for p in series(values)]
    valid={'BTC/1h':rows(x+[2]),'ETH/1h':rows(x+[-2])}
    ctx=op.response('ETH',valid)
    assert ctx['residual']['participation']=='WEAK'
    assert ctx['lags'][0]['status']=='INCOMPLETE'
    assert ctx['lags'][2]['status']=='OK'


def test_share_response(live,monkeypatch,tmp_path):
    import local
    from tools import contracts
    from test_btc_context import packets
    def collect(base,now,*args):
        data=packets(now)
        data['SOL/5m']=packet('SOL','5m',195,now)
        data['SOL/1m']=packet('SOL','1m',64,now)
        return data
    monkeypatch.setattr(bc,'collect',collect)
    report=analyze.analyze('SOL')
    recorder.record(report,tmp_path,'evaluation')
    path=tmp_path/'share.json'
    local.export(tmp_path/'evaluation',path)
    data=json.loads(path.read_text())
    received=data['samples'][0]['btc_context']['response']
    assert received['residual']['status']=='OK'
    assert received['lags'][0]['pairs']==62
    received['lags'][0]['rows'][0]['asset_leads']='not numeric'
    with pytest.raises(contracts.ContractError):
        contracts.validate_share(data)
