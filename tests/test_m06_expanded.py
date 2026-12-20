import json
from decimal import Decimal as D

import pytest

from tools import m06_study as s, m06_expand as e
from tools.m06_cases import cases


@pytest.mark.parametrize('i',e.STEPS)
@pytest.mark.parametrize('limit',[999,1499])
def test_pages(i,limit):
    step=e.STEPS[i]
    p=list(e.pages(step,limit))
    assert p[-1][1]==e.END
    assert all(0<b-a<=limit*step for a,b in p)
    assert all(a[1]==b[0] for a,b in zip(p,p[1:]))
    assert sum((b-a)//step for a,b in p)==(8760 if i=='1h' else 90*86400//step)


@pytest.mark.parametrize('status',[403,451,429])
def test_no_retry(status,monkeypatch,tmp_path):
    monkeypatch.setattr(e,'ROOT',tmp_path)
    monkeypatch.setattr(e.time,'sleep',lambda _:None)
    calls=[]
    def blocked(*args):
        calls.append(args)
        return dict(http=status)
    monkeypatch.setattr(e,'capture',blocked)
    e.download('kucoin')
    assert len(calls)==1


def test_bind():
    x=dict(id='SOL_USDT',base='SOL',quote='USDT',trade_status='tradable')
    assert e.active('gate','SOL',x)
    for k in ('id','quote','base','trade_status'):
        assert not e.active('gate','SOL',x|{k:'wrong'})
    assert not e.active('binance','SOL',{'symbols':[dict(symbol='SOLUSDT',baseAsset='SOL',
                quoteAsset='USDT',status='TRADING',isSpotTradingAllowed=1)]})


def test_formats():
    expected=(0,'2','3','1','2','5','10')
    rows={'gate':[['0','10','2','3','1','2','5','true']],
          'kucoin':dict(code='200000',data=[['0','2','2','3','1','5','10']]),
          'binance':[[0,'2','3','1','2','5',299999,'10']]}
    for k,row in rows.items():
        assert list(s.decode(k,row,300))==[expected]
    rows['gate'][0][-1]='false'
    with pytest.raises(ValueError):
        list(s.decode('gate',rows['gate'],300))
    with pytest.raises(ValueError):
        list(s.decode('binance',rows['binance'],3600))


def test_segments_and_future():
    assert list(s.chunks({0,1,3,5},0,5,1))==[[0,1],[3]]
    assert list(s.chunks({0,1,3,5},5,6,1))==[[5]]
    with pytest.raises(ValueError,match='LATE'):
        cases([dict(directory='expanded-book0',received_at='2026-01-01T00:00:00Z',name='x'),
               dict(directory='expanded-context',received_at='2026-01-01T00:00:01Z',name='y')])


def test_temporal_sample():
    x=[dict(state='CANDIDATE',outcome='TARGET',entry=D(100),exit=D(101),regime='flat',t=i*300)
       for i in range(110)]
    assert s.stats(x,300,None)['mean_cluster95'] is None
    for i,r in enumerate(x):
        r['t']=i*604800
    assert s.stats(x,300,None)['mean_cluster95']==[D('0.006985')]*2


@pytest.mark.parametrize('i',['1h','30m','5m'])
def test_fast_path(i):
    bars=s.h.grid('SOL',i)[1]
    for j in range(34,len(bars)+1):
        window=bars[j-34:j]
        slow=s.h.decision(window,i,window[-1]['close_at'])
        fast=s.signal(window)
        assert bool(fast)==(slow['state']=='CANDIDATE')
        if fast:
            assert all(abs(fast[k]-slow[k])<D('1e-24') for k in fast)


def test_stored():
    rows=json.loads((s.OUT/'historical-dataset-manifest.json').read_bytes())['records']
    assert len({r['id'] for r in rows})==len(rows)==257
    assert all(r['started_at']<=r['received_at'] for r in rows)
    for case in json.loads((s.OUT/'cases.json').read_bytes()):
        assert case['status']=='NO_SIGNAL' and not case['production_authorized']
        assert not case['venues']['kucoin']['top_covers']
    stats=json.loads((s.OUT/'evaluation.json').read_bytes())['series']
    sample=stats['kucoin-SOL-1h']['study']['evaluation']['single']
    assert sample['base']['resolved_trades']==736
    assert sample['base']['net_return'] is None
    assert abs(D(sample['base']['expectancy'])+D('0.00294895905566114235'))<D('1e-19')


def test_digest_and_binding(tmp_path):
    (tmp_path/'a.raw').write_bytes(b'changed')
    with pytest.raises(ValueError,match='DIGEST'):
        s.body(dict(directory=str(tmp_path),name='a',sha256='0'*64))
    with pytest.raises(ValueError,match='METADATA'):
        s.series([dict(directory='test',sha256=None,http=200,interval='1h',venue='gate',base='SOL')])


def test_alignment():
    x={i:dict.fromkeys(('open','high','low','close','base_volume'),str(i+10)) for i in range(6)}
    y={i:v for i,v in x.items() if i!=2}
    result=s.compare(x,y,1)
    assert result['pairs']==3 and result['overlap']==5
    assert result['r']==1
