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
    assert calls==['kucoin','binance','coinbase']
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
    assert calls==['kucoin','binance']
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
