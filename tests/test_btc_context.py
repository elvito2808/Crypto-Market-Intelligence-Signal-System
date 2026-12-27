"""BTC phase one. All packets, clocks and transports are offline."""
from decimal import Decimal as D
import io
import json
from urllib.parse import parse_qs,urlsplit

import pytest
import local
from tools import analyze, btc_context as bc, contracts, current, incremental, recorder
from tools.kucoin import utc
from test_current import live

offline_collect = bc.collect
END=1800000000


def packet(base,frame,count,end=END):
    step=bc.INTERVALS[frame]
    end=int(end)//step*step
    rows=[]
    for i in range(count):
        t=end+(i-count)*step
        p=str(100+i+(i%3)*3)
        rows.append(dict(open_at=utc(t),close_at=utc(t+step),closed=True,
                         open=p,high=p,low=p,close=p,base_volume='12'))
    return dict(pair=base+'-USDT',interval=frame,end=utc(end),
                status='OK',received_at=utc(end)),rows


def packets(end=END):
    return {b+'/'+i:packet(b,i,n,end) for b,i,n in [
        ('BTC','1m',64),('BTC','5m',195),('BTC','1h',2161),('BTC','1d',455),('SOL','1h',2161)]}


def test_complete():
    report=bc.report('SOL',packets(),END)
    assert report['regime']=='STRONG_BULLISH'
    assert all(f['status']=='OK' for f in report['frames'].values())
    assert (bc.ind.stamp(report['frames']['1w']['end'])-4*86400)%(7*86400)==0
    assert [w['hours'] for w in report['windows']]==list(bc.WINDOWS)
    for w in report['windows']:
        assert D(w['pearson'])==D(w['spearman'])==1
        assert D(w['relative_pct'])==0 and D(w['excess_pp'])==0
    assert report['windows'][0]['upside']['status']=='INSUFFICIENT_SAMPLE'
    w=report['windows'][-1]
    assert all(D(w[k]['value'])==1 for k in ('beta','upside','downside'))
    assert bc.report('BTC',packets(),END)['windows']==[]


def test_asymmetric_beta_ties_and_relative_return():
    assert bc.ranks([3,1,1])==[3,D('1.5'),D('1.5')]
    x,y=[D(100)],[D(200)]
    for i in range(1,13):
        for delta,coef in [(i,2),(-i,3)]:
            x.append(x[-1]*(1+D(delta)/100))
            y.append(y[-1]*(1+D(delta)*coef/100))
    w=bc.dependence(x,y,END,24)
    assert abs(D(w['upside']['value'])-2)<D('1e-20')
    assert abs(D(w['downside']['value'])-3)<D('1e-20')
    assert D(w['relative_pct'])<0
    flat=bc.dependence([D(100)]*25,y,END,24)
    assert flat['pearson'] is None and flat['beta']['status']=='ZERO_VARIANCE'


@pytest.mark.parametrize('bad',['gap','open','future','wrong_pair','stale'])
def test_invalid_btc_hourly(bad):
    p=packets()
    m,r=p['BTC/1h']
    if bad=='gap': del r[-4]
    if bad=='open': r[-1]['closed']=False
    if bad=='future': m['received_at']=utc(END+10)
    if bad=='wrong_pair': m['pair']='ETH-USDT'
    if bad=='stale': m['end']=utc(END-3600)
    report=bc.report('SOL',p,END)
    assert report['regime']=='UNCERTAIN'
    assert all(w['status']=='INCOMPLETE' for w in report['windows'])
    assert report['frames']['5m']['status']=='OK'


def test_pagination_delta_and_gap(monkeypatch):
    now=[END]
    monkeypatch.setattr(bc,'time',lambda:now[0])
    calls=[]
    cache=incremental.Cache('BTC')
    def fake(url,timeout):
        args=parse_qs(urlsplit(url).query)
        times=range(int(args['startAt'][0]),int(args['endAt'][0])+1,3600)
        calls.append(len(times))
        data=[[str(t),'1','1','1','1','2','2'] for t in times if t!=END+3600]
        return io.BytesIO(json.dumps(dict(code='200000',data=data)).encode())
    def read(n):
        return bc.load('BTC','1h',n,now[0],cache,fake)
    read(64)
    meta,rows=read(2161)
    assert calls==[64,1500,597] and len(rows)==2161 and meta['reused']==64
    assert read(2161)[0]['fetched']==0
    now[0]+=3600
    assert read(2161)[0]['fetched']==1
    now[0]+=7200
    meta,rows=read(2161)
    assert meta['status']=='MISSING' and len(rows)==1
    assert cache.load('BTC','USDT-kucoin-1h-2161')['end']==END+3600


def test_pipeline_journal_share(live,monkeypatch,tmp_path):
    original=analyze.analyze('SOL')
    monkeypatch.setattr(bc,'collect',lambda base,now,*args:packets(now))
    report=analyze.analyze('SOL')
    assert report['btc_context']['windows'][-1]['pairs']==2160
    assert 'بتای صعودی' in current.persian(report)
    for key in ('admission','scenario_status','personal_review','signals','review','production_authorized'):
        assert report[key]==original[key]
    recorder.record(report,tmp_path,'evaluation')
    path=tmp_path/'share.json'
    local.export(tmp_path/'evaluation',path)
    data=json.loads(path.read_text())
    context=data['samples'][0]['btc_context']
    assert context['windows']==report['btc_context']['windows']
    context['windows'][0]['pearson']='unsafe'
    with pytest.raises(contracts.ContractError):
        contracts.validate_share(data)


def test_rolling_comparison_and_indicators():
    report=bc.report('SOL',packets(),END)
    assert report['windows'][2]['previous_pairs']==24
    assert D(report['windows'][2]['delta_pearson'])==0
    assert report['windows'][-1]['delta_pearson'] is None
    prices=[D(i) for i in range(1,65)]
    assert bc.adx14(prices,prices)==100
    assert bc.adx14([D(1)]*64,[D(1)]*64)==0
    f=report['frames']
    f['1h']['direction']='DOWN'
    assert bc.regime(f)=='PULLBACK'
    f['4h']['direction']='DOWN'
    assert bc.regime(f)=='STRONG_BEARISH'


def test_hourly_partial_coverage():
    p=packets()
    p['SOL/1h']=packet('SOL','1h',64)
    r=bc.report('SOL',p,END)
    assert r['windows'][2]['status']=='OK'
    assert r['windows'][3]['status']=='INCOMPLETE'
    assert r['windows'][3]['pairs']==63
    assert 'pearson' not in r['windows'][3]


def test_real_collector_with_fake_exchange(monkeypatch):
    # Use the actual batch function, isolated from the default fixture transport.
    monkeypatch.setattr(bc,'time',lambda:END)
    calls=[]
    def fake(url,timeout):
        args=parse_qs(urlsplit(url).query)
        calls.append(args['symbol'][0])
        step={'1min':60,'5min':300,'1hour':3600,'1day':86400}[args['type'][0]]
        times=range(int(args['startAt'][0]),int(args['endAt'][0])+1,step)
        rows=[[str(t),'1','1','1','1','1','1'] for t in times]
        return io.BytesIO(json.dumps(dict(code='200000',data=rows)).encode())
    data=offline_collect('SOL',END,incremental.Cache('SOL'),fake)
    assert len(calls)==9
    assert bc.report('SOL',data,END)['regime']=='RANGE'
    offline_collect('LINK',END,incremental.Cache('LINK'),fake)
    assert len(calls)==13 and calls[-4:]==['LINK-USDT']*4


def test_history_failure_uses_only_valid_short_tail(monkeypatch):
    cache=incremental.Cache('BTC')
    rows=[[t,'1','1','1','1','2','2'] for t in range(END-64*3600,END,3600)]
    cache.save('BTC','USDT-kucoin-1h-64',dict(rows=rows,end=END,received=utc(END)))
    def timeout(*args,**kwargs):
        raise TimeoutError
    meta,tail=bc.load('BTC','1h',2161,END,cache,timeout)
    assert len(tail)==64 and meta['history_error']=='TimeoutError'
    assert bc.load('BTC','1h',2161,END+3600,cache,timeout)[1]==[]
