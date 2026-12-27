"""Private weights, scenario boundaries and immutable research levels."""
from copy import deepcopy
from decimal import Decimal as D
import json
import sys
import pytest
import local
from tools import analyze, btc_context as bc, btc_risk as risk, incremental, recorder, current
from tools.kucoin import utc
from test_btc_context import packets, END
from test_current import live


def sample():
    signal=dict(venue='kucoin',scope='RESEARCH_ONLY',side='BUY',quote_at=utc(END-3),
                review_at=utc(END+60),analysis_until=utc(END+600),entry='100',stop='98',target='104')
    ctx=bc.report('SOL',packets(),END)
    ctx['regime']='BEARISH'
    return dict(asset='SOL-USDT',production_authorized=False,admission='UNAUTHENTICATED',as_of=utc(END),
                scenario_status='RESEARCH_BUY',btc_context=ctx,signals=[signal],
                calculations={k:dict(close='99',ema20='100') for k in ('technical/kucoin','confirmation/kucoin')})


def test_adverse_only_and_cap():
    assert D(risk.shocks(D(-2))[-1]['adverse_pct'])==0
    assert D(risk.shocks(D(30))[-1]['adverse_pct'])==-100
    assert risk.shocks(None)==[]


def test_stop_boundary_and_review():
    r=sample()
    original=deepcopy(r)
    x=risk.review(r)
    assert x['existing_holding_review']=='PRIORITY_REVIEW'
    assert [s['reaches_stop'] for s in x['scenarios']]==[False,False,True,True,True]
    assert original==r
    assert 'شوک' in ' '.join(risk.lines(x))


@pytest.mark.parametrize('change,want',[
    ({'review_due':True},'REVIEW_DUE'),({'venue':'gate'},'NO_RECORDED_BUY'),
    ({'side':'EXIT'},'NO_RECORDED_BUY'),({'stop':'101'},'INVALID_REFERENCE'),
    ({'quote_at':utc(END-16)},'INVALID_REFERENCE')])
def test_no_implied_stop(change,want):
    r=sample()
    r['signals'][0].update(change)
    x=risk.review(r)
    assert x['stop_status']==want and x['stop_distance_pct'] is None
    assert all(s['reaches_stop'] is None for s in x['scenarios'])


def test_risk_unavailable_and_self():
    r=sample()
    r['btc_context']['windows']=[]
    assert risk.review(r)['status']=='MISSING_BETA'
    r['asset']='BTC-USDT'
    assert risk.review(r)['status']=='UNAVAILABLE'
    r['btc_context']=bc.report('BTC',packets(),END)
    assert risk.review(r)['downside_beta']=='1'


def put(base,end=END):
    rows=[[t,str(v),str(v),str(v),str(v),'1','10'] for i,t in
          enumerate(range(end-169*3600,end,3600)) for v in [100+i%7+i%3]]
    incremental.Cache(base).save(base,'USDT-kucoin-1h-169',dict(rows=rows,end=end,received=utc(end)))


def test_weights_cash_correlation_and_cli(tmp_path,monkeypatch,capsys):
    put('BTC')
    put('SOL')
    path=tmp_path/'private.json'
    path.write_text('{"SOL":"30","BTC":"20","USDT":"50"}')
    assert risk.portfolio(path,END-1)['status']=='INSUFFICIENT_DATA'
    out=risk.portfolio(path,END+30)
    assert abs(D(out['downside']['value'])-D('.5'))<D('1e-20')
    assert D(out['correlations']['BTC/SOL'])==1 and out['age_seconds']==30
    monkeypatch.setattr(risk,'time',lambda:END+30)
    monkeypatch.setattr(sys,'argv',['cmiss','--portfolio',str(path)])
    monkeypatch.setattr(current,'public',lambda *a:pytest.fail('network'))
    assert analyze.main()==0
    assert str(path) not in capsys.readouterr().out


@pytest.mark.parametrize('invalid',['{"SOL":"80"}','{"BTC":"110","SOL":"-10"}',
    '{"DOG":"100"}','{"SOL":"NaN"}','{"SOL":"100","SOL":"100"}','{"USDT":"100"}'])
def test_private_input(tmp_path,invalid):
    path=tmp_path/'weights.json'
    path.write_text(invalid)
    with pytest.raises(ValueError):
        risk.portfolio(path)


def test_archive_share(live,monkeypatch,tmp_path):
    monkeypatch.setattr(bc,'collect',lambda base,now,*args:packets(now))
    original=analyze.analyze('SOL')
    assert original['btc_risk']['scope']=='REVIEW_ONLY'
    recorder.record(original,tmp_path,'evaluation')
    path=tmp_path/'share.json'
    local.export(tmp_path/'evaluation',path)
    assert json.loads(path.read_text())['samples'][0]['btc_risk']==original['btc_risk']


def test_repeated_returns_cannot_create_spurious_slope():
    x=[D('-0.05660377358490566037735849057')]*24
    assert bc.beta(list(zip(x,range(24))))['status']=='ZERO_VARIANCE'
    assert bc.ind.corr(x,x) is None
