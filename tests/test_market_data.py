import io
import json
import pytest
from tools.market_data import collect, pair, REGISTRY, normalize, Query
S=360000
E=S+7200
def opener_for(failed=()):
    calls=[]
    def opener(url,timeout):
        assert timeout==10
        name=next(p.name for p in REGISTRY if url.startswith(p.endpoint))
        calls.append(name)
        if name in failed: raise OSError('fixture')
        if name=='kucoin': data={'code':'200000','data':[[str(t),'100','101','102','99','1','100'] for t in (S,S+3600)]}
        elif name=='binance': data=[[t*1000,'100','103','99','102','1',(t+3600)*1000-1,'101',1,'0','0','0'] for t in (S,S+3600)]
        else: data=[[t,99,104,100,103,1] for t in (S,S+3600)]
        return io.BytesIO(json.dumps(data).encode())
    return calls,opener

@pytest.mark.parametrize('failed,mode,n',[((), 'MULTI_SOURCE',3),(('kucoin',),'MULTI_SOURCE',2),(('binance','coinbase'),'SINGLE_SOURCE',1),(('kucoin','binance'),'SINGLE_SOURCE',1),(('kucoin','binance','coinbase'),'NO_DATA',0)])
def test_all_attempted(failed,mode,n):
    calls,opener=opener_for(failed)
    r=collect('SOL',count=2,clock=lambda:E,opener=opener)
    assert sorted(calls)==['binance','coinbase','kucoin']
    assert r['mode']==mode and r['coverage']['counts']['used_for_comparison']==n
    assert r['coverage']['failed']==list(failed)
    assert r['analysis_used_sources'] is None
    if n>1: assert len(r['comparisons'])==2

def test_mapping():
    _,opener=opener_for()
    r=collect('Solana',count=2,clock=lambda:E,opener=opener)
    assert r['pair']=='SOL-USDT'
    assert r['comparisons'][0]['spread_absolute']=='2'
    assert r['sources'][2]['candles'][0]['quote_turnover'] is None
    assert r['sources'][0]['candles'][0]['high']=='102'

def test_unsupported():
    calls,opener=opener_for()
    r=collect('SOL',interval='4h',count=2,clock=lambda:E,opener=opener)
    assert sorted(calls)==['binance','kucoin']
    assert r['coverage']['excluded']==['coinbase']

def test_pair():
    assert pair('ETH/BTC')==('ETH','BTC')
    with pytest.raises(ValueError): pair('SOL?bad')

def test_missing_and_invalid():
    q=Query('SOL','USDT','1h',S,E,E)
    assert normalize([],q)[0]=='MISSING'
    assert normalize([(S,'1','2','1','2','1',None)],q)[0]=='STALE'
    with pytest.raises(ValueError): normalize([(E,'1','2','1','2','1',None)],q)
    with pytest.raises(ValueError): normalize([(S,'NaN','2','1','2','1',None)],q)

def test_bad_response_isolated():
    calls,good=opener_for()
    def opener(url,timeout):
        if 'kucoin' in url: return io.BytesIO(b'not json')
        return good(url,timeout)
    r=collect('SOL',count=2,clock=lambda:E,opener=opener)
    assert r['coverage']['failed']==['kucoin'] and r['mode']=='MULTI_SOURCE'

# M-03.7: no network; deterministic per-venue synthetic candles and wait fixtures.
import threading
import time

class FixtureVenue:
    intervals={'1m':60,'1h':3600,'1d':86400}
    limit=300
    def __init__(self,name,barrier=None,wait=0):
        self.name=name
        self.endpoint='fixture://'+name
        self.barrier=barrier
        self.wait=wait
    def rows(self,q,opener):
        if self.barrier: self.barrier.wait(timeout=1)
        if self.wait: time.sleep(self.wait)
        return [(t,'100','102','99','101','2','202') for t in range(q.start,q.end,q.step)]

def test_concurrent_all_sources_even_when_first_waits():
    barrier=threading.Barrier(3)
    venues=[FixtureVenue(n,barrier=barrier) for n in ('a','b','c')]
    r=collect('ETH-USDT',count=2,clock=lambda:E,providers=venues,deadline_seconds=2)
    assert r['mode']=='MULTI_SOURCE'
    assert r['coverage']['attempted']==['a','b','c']
    assert r['coverage']['used_for_comparison']==['a','b','c']
    assert all(x['status']=='OK' for x in r['sources'])

def test_hard_deadline_retains_fast_source_and_labels_slow():
    venues=[FixtureVenue('slow',wait=0.8),FixtureVenue('fast')]
    started=time.monotonic()
    r=collect('BTC-USDT',count=2,clock=lambda:E,providers=venues,deadline_seconds=0.08)
    elapsed=time.monotonic()-started
    assert elapsed<0.6
    assert r['mode']=='SINGLE_SOURCE'
    assert r['coverage']['attempted']==['slow','fast']
    assert r['coverage']['successful']==['fast']
    assert r['coverage']['failed']==['slow']
    assert r['sources'][0]['status']=='ERROR'
    assert r['sources'][0]['reason']=='OVERALL_DEADLINE_EXCEEDED'
    assert r['sources'][0]['retrieved_at'] is None
    assert r['sources'][1]['status']=='OK'
    assert r['analysis_used_sources'] is None

def test_all_timeout_produces_no_data():
    r=collect('SOL',count=1,clock=lambda:E,providers=[FixtureVenue('blocked',wait=0.8)],deadline_seconds=0.05)
    assert r['mode']=='NO_DATA' and r['coverage']['failed']==['blocked']
    assert r['sources'][0]['reason']=='OVERALL_DEADLINE_EXCEEDED'

@pytest.mark.parametrize('asset,interval',[
    ('BITCOIN','1m'),('ETH-USDT','1h'),('SOL/USDT','1d'),('ALGO-USDT','1h')])
def test_varied_assets_and_intervals(asset,interval):
    r=collect(asset,interval=interval,count=3,clock=lambda:86400*100,
              providers=[FixtureVenue('a'),FixtureVenue('b')])
    assert r['mode']=='MULTI_SOURCE'
    assert len(r['comparisons'])==3
    assert r['comparisons'][0]['spread_absolute']=='0'
    assert r['identity_status']=='SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION'

@pytest.mark.parametrize('value',[0,-1,121,float('inf'),float('nan'),True,'10'])
def test_invalid_deadline(value):
    with pytest.raises(ValueError,match='INVALID_DEADLINE'):
        collect('BTC',providers=[],deadline_seconds=value)
