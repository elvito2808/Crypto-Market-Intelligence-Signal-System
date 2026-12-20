import io,json
import pytest
from tools.kucoin import normalize,fetch
S=360000; E=S+7200

def row(t): return [str(t),'100.123456789','101','102','99','0.001','0.1005']
def payload(*rows): return {'code':'200000','data':list(rows)}
def test_order_precision():
    r=normalize(payload(row(S+3600),row(S)),S,E,E)
    assert r['status']=='OK' and r['candles'][0]['open']=='100.123456789'
    assert r['candles'][0]['close']=='101' and r['candles'][0]['high']=='102'
    assert r['candles'][0]['low']=='99' and r['candles'][0]['base_volume']=='0.001'
    assert r['candles'][0]['quote_turnover']=='0.1005'
def test_gap(): assert normalize(payload(row(S+3600)),S,E,E)['status']=='MISSING'
def test_empty(): assert normalize(payload(),S,E,E)['status']=='MISSING'
def test_stale(): assert normalize(payload(row(S)),S,E,E)['status']=='STALE'
def test_historical(): assert normalize(payload(row(S),row(S+3600)),S,E,E+3600)['status']=='STALE'
@pytest.mark.parametrize('bad',[['x']*7,[str(S),'NaN','101','102','99','1','100'],[str(S),'100','101','90','99','1','100'],row(E),row(S+1)])
def test_invalid(bad):
    with pytest.raises(ValueError): normalize(payload(bad),S,E,E)
def test_duplicate():
    with pytest.raises(ValueError): normalize(payload(row(S),row(S)),S,E,E)
def test_source_error():
    with pytest.raises(ValueError): normalize({'code':'429000'},S,E,E)
def test_fetch_mock():
    def opener(url,timeout):
        assert 'symbol=BTC-USDT' in url and f'endAt={E-1}' in url and timeout==15
        return io.BytesIO(json.dumps(payload(row(S),row(S+3600))).encode())
    assert fetch(2,clock=lambda:E,opener=opener)['status']=='OK'
def test_network_failure():
    def fail(*a,**kw): raise OSError('offline fixture')
    with pytest.raises(OSError): fetch(2,clock=lambda:E,opener=fail)
