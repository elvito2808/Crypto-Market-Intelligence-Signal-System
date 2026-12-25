"""Only synthetic local forecasts and simulated KuCoin candles."""
import json
from decimal import Decimal as D
from copy import deepcopy
import pytest
import local
from tools import forward as fw, forward_log as log, recorder, current, analyze
from tools.indicators import stamp
from tools.kucoin import utc
from test_current import live

T=1800000000
KEY='CMISS-123456789012'


def bar(i=0,o=100,h=101,l=99,c=100,v=100):
    t=T+3600*i
    return dict(open_at=utc(t),close_at=utc(t+3600),closed=True,open=str(o),high=str(h),
                low=str(l),close=str(c),base_volume=str(v))


def plan():
    rows=[bar(i) for i in range(-65,-1)]
    report=dict(interval='1h',asset='BTC-USDT',analysis_id=KEY,admission='UNAUTHENTICATED',
                window_end=utc(T-3600),forward_seed=fw.levels(rows,D('.01')),
                personal_review=dict(method='test',preliminary='WAIT',confidence_limits=['NEWS']),
                calculations={'technical/kucoin':dict(close='100',previous='99',ema20='99',
                   atr14='2',macd_histogram='1',prior_regime='UP'),'liquidity/kucoin':dict(ask='100')})
    return fw.plan(report,utc(T-3500))


def test_plan_and_cost():
    p=plan()
    assert p['start']==utc(T) and p['trigger_until']==utc(T+10800)
    assert set(p['scenarios'])=={'breakout','pullback','breakdown','range','shadow'}
    assert set(p['forecast'])=={'1','3','6','12'}
    assert list(map(D,p['scenarios']['breakout']['zone']))==[D('101'),D('101.50')]
    assert all(len(s.get('targets',[]))<=3 for s in p['scenarios'].values())
    case=fw.economics(D(100),D(99),D(103))
    assert 2<D(case['reward_risk'])<3 and 25<D(case['break_even_win_pct'])<35
    assert fw.plan({},utc(T))['status']=='INSUFFICIENT_DATA'


def test_trigger_wait_for_next_open_and_outside():
    p=plan()
    fire=bar(h=110,c=102,v=160)
    assert fw.scenario(p,'breakout',[fire])['status']=='AWAITING_OPEN'
    assert fw.scenario(p,'breakout',[fire,bar(1)])['status']=='OUTSIDE_ZONE'
    result=fw.scenario(p,'breakout',[fire,bar(1,101.2,102.2,101,102)])
    assert result['status']=='TP1_HIT' and result['targets'][1]['status']=='TRIGGERED'
    assert result['entry_at']==utc(T+3600)
    assert D(result['targets'][0]['net_pct'])>0
    assert fw.scenario(p,'breakout',[bar(i) for i in range(3)])['status']=='EXPIRED'
    assert fw.scenario(p,'range',[bar(i) for i in range(3)])['status']=='RANGE_HELD'
    assert fw.scenario(p,'range',[fire])['status']=='INVALIDATED'


def test_stop_gap_ambiguity_finer_and_downside():
    p=plan()
    first=bar(h=102,c=101.2,v=151)
    both=bar(1,101.2,103,99,101)
    assert fw.scenario(p,'breakout',[first,both])['status']=='AMBIGUOUS'
    fine=lambda b:[bar(1,101.2,101.4,99,101),bar(1,101,103,101,101)]
    assert fw.scenario(p,'breakout',[first,both],fine)['status']=='STOP_HIT'
    gap=fw.scenario(p,'breakout',[first,bar(1,101.2,101.4,101,101),bar(2,98,101,97,100)])
    assert gap['targets'][0]['price']=='98' and gap['status']=='STOP_HIT'
    down=fw.scenario(p,'breakdown',[bar(l=98,c=98.8,v=200),bar(1,98.8,99,97,98)])
    assert down['status']=='TP1_HIT' and 'net_pct' not in down['targets'][0]
    assert fw.scenario(p,'pullback',[bar(o=99,h=100,l=98.9,c=99.5),bar(1,99.5,101,99,100)])['status']=='TP1_HIT'


def test_wait_statistics():
    p=plan()
    rows=[bar(i,100,100.5,99.5,100) for i in range(12)]
    result=fw.evaluate(p,rows)
    assert result['forecast']['12']['actual']=='RANGE'
    assert result['scenarios']['shadow']['status']=='TIME_EXIT'
    assert D(result['benchmark']['mfe_pct'])==D('.5') and D(result['benchmark']['mae_pct'])==D('-.5')
    item=dict(plan=p,host=None,result=result)
    other=deepcopy(item)
    other['plan']['controls']=[]
    other['result']['benchmark']['buy_hold_net_pct']='1'
    totals=log.summary([item,other])
    prefix='conditional-v1/test/BTC-USDT/1h/UP/'
    stats=totals['groups'][prefix+'model/WAIT']
    assert stats['counts']=={'MISSED':1,'AVOIDED':1}
    assert D(stats['expectancy_pct'])<0 and D(stats['break_even_pct'])>50
    assert totals['groups'][prefix+'control/NEWS']['WITHOUT']['n']==1


def test_registration_and_incremental_results(tmp_path,monkeypatch):
    p=plan()
    original=tmp_path/(KEY+'.json.gz')
    recorder.write(original,dict(split='evaluation',analysis=dict(forward_plan=p)))
    before=original.read_bytes()
    source=tmp_path/'review.json'
    data=dict(analysis_id=KEY,decision='WAIT',watch=['range'],reasons=['GAPS'],
              forecast={str(n):'RANGE' for n in fw.HORIZONS})
    source.write_text(json.dumps(data))
    monkeypatch.setattr(log.time,'time',lambda:T)
    with pytest.raises(ValueError,match='CLOSED'):
        log.register(tmp_path,source)
    monkeypatch.setattr(log.time,'time',lambda:T-1)
    log.register(tmp_path,source)
    with pytest.raises(FileExistsError):
        log.register(tmp_path,source)
    calls=[]
    def fetch(base,frame,left,right,now,cache):
        calls.append((left,right))
        return [bar(i,100,100.4,99.6,100) for i in range((left-T)//3600,(right-T)//3600)]
    monkeypatch.setattr(log,'fetch',fetch)
    def run(n,retrieve=True):
        return log.observe(tmp_path,p,retrieve,T+n*3600,{})[0]
    assert run(1,False)['unmeasured_due']==1 and not calls
    assert run(0)['result']['status']=='PENDING'
    assert run(3)['result']['forecast']['3']['host']=='RANGE'
    assert run(12)['result']['status']=='COMPLETE'
    assert run(13)==run(12,False)
    assert calls==[(T,T+10800),(T+10800,T+43200)]
    assert original.read_bytes()==before
    with pytest.raises(ValueError,match='UNLINKED'):
        log.observe(tmp_path,dict(p,decision='BUY'),True,T+43200,{})


def test_integrated_sample_and_offline_chart(live,tmp_path,monkeypatch):
    fetch=current.fetch
    def add_tick(urls):
        records,data=fetch(urls)
        data['meta_kucoin']['data']['priceIncrement']='0.01'
        return records,data
    monkeypatch.setattr(current,'fetch',add_tick)
    r=analyze.analyze('SOL')
    recorder.record(r,tmp_path,'evaluation')
    output=tmp_path/'out.json'
    local.export(tmp_path/'evaluation',output)
    sample=json.loads(output.read_text())['samples'][0]
    assert sample['forward_plan']['status']=='FROZEN'
    assert sample['forward_plan']['version']=='conditional-v2'
    assert sample['forward_result']['status']=='PENDING'
    html=output.with_suffix('.html').read_text()
    assert '<svg' in html and 'https:' not in html and '<script' not in html
    assert 'forward_seed' not in sample and 'https:' not in output.read_text()


def test_persist_minute_evidence(tmp_path,monkeypatch):
    p=plan()
    calls=[]
    def fetch(base,frame,left,right,now,cache):
        calls.append(frame)
        if frame=='1m':
            result=[]
            for j in range(60):
                r=bar(o=101.2 if j==0 else 101,h=103 if j==1 else 101.5,l=99 if j==0 else 101,c=101)
                r.update(open_at=utc(left+j*60),close_at=utc(left+(j+1)*60))
                result.append(r)
            return result
        data=[bar(0,h=102,c=101.2,v=151),bar(1,101.2,103,99,101)]+[bar(i) for i in range(2,12)]
        return data[(left-T)//3600:(right-T)//3600]
    monkeypatch.setattr(log,'fetch',fetch)
    for count in (2,4,12):
        item,_=log.observe(tmp_path,p,True,T+count*3600,{})
        assert item['result']['scenarios']['breakout']['status']=='STOP_HIT'
    assert calls.count('1m')==1


def test_missing_and_no_retroactive_plan(tmp_path,monkeypatch):
    monkeypatch.setattr(log,'fetch',lambda *args:[])
    sample=dict(recorded_at=utc(T-1000),forward_plan=plan())
    old=dict(recorded_at=utc(T-5000))
    log.collect(tmp_path,[sample,old],True,T+3600)
    assert 'forward_result' not in old
    assert sample['forward_result']['status']=='INSUFFICIENT_DATA'
    assert sample['unmeasured_due']==1
    assert not list(tmp_path.glob('p3-*'))


def test_unsupported_host_buy(tmp_path,monkeypatch):
    recorder.write(tmp_path/(KEY+'.json.gz'),dict(split='evaluation',analysis=dict(forward_plan=plan())))
    source=tmp_path/'review.json'
    source.write_text(json.dumps(dict(analysis_id=KEY,decision='BUY',watch=['range'],reasons=['GAPS'],
                                      forecast={str(n):'UNKNOWN' for n in fw.HORIZONS})))
    monkeypatch.setattr(log.time,'time',lambda:T-90)
    with pytest.raises(ValueError,match='UNSUPPORTED_ACTION'):
        log.register(tmp_path,source)
    assert not list(tmp_path.glob('host-*'))


def test_cli_followup_chart_and_no_refetch(tmp_path,monkeypatch):
    import sys
    p=plan()
    directory=tmp_path/'private'
    path=recorder.location(directory,'evaluation')
    from tools import m07
    original=path/(KEY+'.json.gz')
    recorder.write(original,dict(split='evaluation',protocol=m07.PROTOCOL,
        recorded_at=p['recorded_at'],analysis=dict(analysis_id=KEY,forward_plan=p,
        asset=p['asset'],interval='1h',signals=[],scenario_status='NO_SIGNAL')))
    monkeypatch.setenv('CMISS_DATA_DIR',str(directory))
    monkeypatch.setattr(local,'ROOT',tmp_path)
    monkeypatch.setattr(log.time,'time',lambda:T+43200)
    calls=[]
    def fetch(*args):
        calls.append(1)
        return [bar(i,100,100.5,99.5,100) for i in range(12)]
    monkeypatch.setattr(log,'fetch',fetch)
    for action in ('followup','export','followup'):
        monkeypatch.setattr(sys,'argv',['local.py',action])
        assert local.main()==0
    assert len(calls)==1
    assert len(list(tmp_path.glob('*.html')))==3
    for report in tmp_path.glob('CMISS-share*.json'):
        result=json.loads(report.read_text())
        assert result['samples'][0]['forward_result']['status']=='COMPLETE'
        assert result['performance']['reports']=={'NO_SIGNAL':1}
        assert result['forward_summary']['direction']
        assert 'RANGE_HELD' in report.with_suffix('.html').read_text()
