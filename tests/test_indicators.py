from decimal import Decimal as D
from tools.indicators import sma,ema,rsi,macd,atr,bands,returns,corr,calculate
from tools.market_data import collect
from test_market_data import opener_for,E

def test_reference():
    x=list(map(D,range(1,41)))
    assert sma(x,20)[19]==D('10.5')
    assert ema(x,20)[-1]==D('30.5')
    assert rsi(x)[13] is None and rsi(x)[14]==100
    m,s,h=macd(x)
    assert m[25]==7 and s[32] is None and s[33]==7 and h[33]==0
    assert atr([v+1 for v in x],[v-1 for v in x],x)[13]==2
    assert returns([D(100),D(110)])[1]==10
    assert corr(x,x)==1 and corr(x,list(reversed(x)))==-1

def test_flat():
    x=[D(5)]*40
    assert rsi(x)[-1]==50
    assert all(v[-1]==5 for v in bands(x))
    assert corr(x,x) is None

def test_integration():
    _,opener=opener_for(('coinbase',))
    data=collect('SOL',count=2,clock=lambda:E,opener=opener)
    result=calculate(data)
    assert result['source_ids']==['kucoin','binance','okx']
    assert result['sources'][0]['metrics']['rsi14']==[None,None]
    assert result['sources'][2]['metrics'] is None
    assert result['return_correlations'][0]['value'] is None
    data['sources'][0]['candles'][0]['closed']=False
    assert calculate(data)['source_ids']==['binance','okx']
