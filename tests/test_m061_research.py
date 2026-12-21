from decimal import Decimal as D
from fractions import Fraction
import json
import pytest
from tools import m061_research as r

H=r.H
T=34*H
PEERS=[D(100)]*3
PLAN=dict(trigger=D(100),stop=D(99),target=D(104),hours=2)


def sample(width=2):
    bars={k:dict(close='99.5',low=str(100-D(width)),high='100',closed=True,
                 close_at=r.s.h.utc(k+H)) for k in range(0,T,H)}
    bars[11*H].update(high='104',low='90')
    for i in (1,2,3):
        bars[T-i*H].update(low='99',high='100')
    bars[T-H]['close']='100'
    return bars


@pytest.mark.parametrize('width,hours',[(4,1),(2,2),(1,4),('.5',None)])
def test_duration(width,hours):
    result=r.screen(sample(width),sample(),PEERS,T,r.STRUCT)
    assert result==(PLAN|dict(hours=hours) if hours else 'duration_unresolved')


def test_causal():
    x=sample()
    x[T]=dict(close='200')
    assert r.screen(x,x,PEERS,T,r.STRUCT)==PLAN
    assert r.screen(x,x,[100,100,102],T,r.STRUCT)=='venue_conflict'
    x[0]['closed']=False
    assert r.screen(x,x,PEERS,T,r.STRUCT)=='unclosed'
    del x[0]
    assert r.screen(x,x,PEERS,T,r.STRUCT)=='missing'
    with pytest.raises(ValueError):
        r.screen(x,x,PEERS,T,'unknown')


def context():
    return ({d:dict(state='supported',refs=['fixture/'+d]) for d in r.DOMAINS},
            dict(age=1,bid_size=2,ask_size=1,cost_fraction=D('.003')))


@pytest.mark.parametrize('change',[dict(age=16),dict(age=-1),dict(bid_size=0),
                                   dict(ask_size=-1),dict(cost_fraction=D('.04'))])
def test_execution_controls(change):
    ds,q=context()
    ok=r.assess(PLAN,ds,q)
    assert ok['research']==PLAN and ok['scenario_status']=='NO_SIGNAL'
    assert not ok['production_authorized']
    assert not r.assess(PLAN,ds,q|change)['research']


def test_context():
    ds,q=context()
    ds['news']=dict(state='missing')
    assert not r.assess(PLAN,ds,q)['research']
    ds['news'].update(material=False)
    assert r.assess(PLAN,ds,q)['research']==PLAN
    ds['news'].update(state='conflict')
    assert not r.assess(PLAN,ds,q)['research']
    del ds['news']
    assert 'inventory' in r.assess(PLAN,ds,q)['reasons']
    assert not r.assess(PLAN|dict(stop=101),*context())['research']


def test_order():
    first=dict(open=100,low=100,high=103,close=102)
    last=dict(open=102,low=98,high=105,close=101)
    bars={0:first,H:last}
    assert r.execute(PLAN,0,bars,[])[1]==[(99,2),(104,2)]
    grid={H:last|dict(low=102),H+1800:last|dict(high=103)}
    assert r.execute(PLAN,0,bars,[(1800,grid)])[1]==[(104,2)]
    bars[H]=last|dict(open=97,low=97)
    assert r.execute(PLAN,0,bars,[])[1]==[(97,2)]
    bars[0]['low']=99
    assert r.execute(PLAN,0,bars,[])[1]==[(99,1),(97,2)]
    bars[0]['open']=99
    assert r.execute(PLAN,0,bars,[]) is None


def test_empty_and_bounds():
    block=dict(t=T,regime='flat')
    zero=r.stats([block|dict(reason='missing')])
    assert zero['mean_net'] is zero['profit_factor'] is zero['weekly95'] is None
    outcome=r.stats([block|dict(hours=2,entry=D(100),lo=D(99),hi=D(104),short=1,long=2)])
    assert outcome['compounded'] is outcome['max_drawdown'] is None
    assert outcome['per_block'][5]==[D('-.012985'),D('.03694')]


def test_frozen_cost_reconciliation():
    j=json.loads((r.ROOT/'results.json').read_text())
    for study in j['studies'].values():
        x=study['evaluation']['screens'][r.STRUCT]
        assert x['opportunities']==1086 and D(x['per_block']['5'][1])<0
        if not x['ambiguous']:
            gross=Fraction(x['mean_gross'])
            for stress,pair in x['per_block'].items():
                charge=Fraction(10+int(stress),10000)
                expected=(gross*(1-charge)-2*charge)*x['activated']/1086
                assert abs(expected-Fraction(pair[0]))<Fraction(1,10**24)
