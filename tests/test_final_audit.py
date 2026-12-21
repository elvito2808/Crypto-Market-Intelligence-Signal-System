from decimal import Decimal as D
import hmac
import json
import pytest
from tools.m06_intake import intake, digest, canonical
from tools.m06_paths import ordered, selected, OUT
from tools.m06_policy import priorities, technical_view
from test_m05_pipeline import fixture, KEY, at, build_conservative_plan


def packet(name='id',nonce='n'*24):
    req,p,opts=fixture()
    req['request_id']=name
    plan=build_conservative_plan(req)
    bodies={r['id']:b'fixture'.hex() for r in req['observations']}
    p.update(nonce=nonce,request_digest=digest(canonical(req)),plan_digest=digest(canonical(plan)),
             manifest={r['id']:dict(locator=r['source_locator'],sha256=digest(b'fixture'))
                       for r in req['observations']})
    cfg=dict(producers={'test':{'key_hex':KEY.hex(),'from':at(-10),'until':at(600),
                                 'enabled':True,'asset':req['asset']}},
             registry=opts['registry'],reference_venue='kucoin',
             benchmarks=[dict(**v,venue=a,pair=b,interval=c) for (a,b,c),v in opts['benchmarks'].items()])
    env=dict(payload=p,key_id='test',mac=hmac.digest(KEY,canonical(p),'sha256').hex())
    return dict(request=req,plan=plan,bodies=bodies,envelope=env),cfg


def test_receipt(tmp_path):
    r=intake(*packet(),tmp_path,at())
    assert r['status']=='AUTHENTICATED' and r['scenario_status']=='NO_SIGNAL'
    assert not r['production_authorized'] and 'offline_hypothesis' not in r
    for args in (packet('other'),packet(nonce='different'*4)):
        assert intake(*args,tmp_path,at())['status']=='REJECTED'


@pytest.mark.parametrize('bad',['producer','revoked','time','key','locator','body','missing','plan','expiry','asset'])
def test_closed(bad,tmp_path):
    x,cfg=packet()
    producer=cfg['producers']['test']
    if bad=='producer': x['envelope']['key_id']='other'
    if bad=='revoked': producer['enabled']=False
    if bad=='time': producer['from']=at(1)
    if bad=='key': producer['key_hex']='00'*32
    if bad=='locator': next(iter(x['envelope']['payload']['manifest'].values()))['locator']='foreign'
    if bad=='body': x['bodies']['technical_kucoin']='00'
    if bad=='missing': x['bodies'].clear()
    if bad=='plan': x['plan']['horizon']='swing'
    if bad=='asset': producer['asset']='ETH-USDT'
    r=intake(x,cfg,tmp_path,at(300 if bad=='expiry' else 0))
    assert r['status']=='REJECTED' and r['scenario_status']=='NO_SIGNAL'


def test_policy_isolation():
    assert priorities('swing',[])['fundamental']=='review'
    assert priorities('intraday',[])['fundamental']=='context'
    assert priorities('intraday',['news'])['news']=='material'
    assert priorities('swing',[])['liquidity']=='essential'
    assert technical_view(10,9,8,1,50)=='mixed'
    with pytest.raises(ValueError):
        technical_view(10,9,8,1,51,version='x')
    with pytest.raises(ValueError):
        list(selected({},60,'x'))


def test_path():
    p=dict(trigger=D(10),stop=D(9),target=D(12))
    parent=dict(open='9.5',low='8',high='11',close='10')
    first=dict(parent,open_at='a',close_at='b')
    assert ordered(p,parent,[first])[0]=='entry-order'
    second=dict(first,open='10',open_at='b',close_at='c')
    assert ordered(p,parent,[first|{'low':'9.2'},second])[0]=='STOPPED'
    assert ordered(p,parent,[])[0]=='unavailable'
    assert ordered(p,parent,[first|{'high':'13'}])[0]=='disagreement'


def test_external_check():
    data=json.loads((OUT/'paths.json').read_bytes())['results']
    for k,n,bps in [('kucoin1h',774,-29.489591),('trend',2134,-29.304847),('cost',604,-29.611400)]:
        row=data[k]
        assert row['n']==n and abs(float(row['mean_net'])*10000-bps)<1e-6
    assert all(D(r['before'][1])<0 for r in data.values())


def test_persistent_required():
    assert intake(*packet(),None,at())['status']=='REJECTED'


def test_complete_portfolios():
    raw=json.loads((OUT/'paths.json').read_bytes())['results']
    refined=json.loads((OUT/'refine.json').read_bytes())['series']
    pending=0
    for name,r in refined.items():
        events={e['id']:e['revised'] for e in raw[name]['paths']}
        events.update({e['id']:e['status'] for e in r['updates']})
        unknown=sum(v not in ('TARGET','STOPPED','EXPIRED') for v in events.values())
        pending+=unknown
        assert ('portfolio' in r)==(unknown==0)
        assert D(r['bounds'][1])<0
        if not unknown:
            assert D(r['portfolio']['net_return'])<D(r['portfolio']['buy_hold'])
    assert pending==46


def test_gap_bounds(monkeypatch):
    from tools import m06_paths as paths
    monkeypatch.setattr(paths,'selected',lambda *_:[(0,dict(trigger=D(10),stop=D(9),target=D(12)),
                                                    dict(outcome='INDETERMINATE'))])
    result=paths.evaluate({0:dict(open='8',close='10')},1)
    assert result['before'] is None and result['after'] is None


def test_target_denial():
    record=json.loads((OUT/'target.json').read_bytes())
    assert len(record['plan']['domains'])==8
    assert record['admission']['missing_data']==['UNAUTHENTICATED_SNAPSHOT']
    assert record['admission']['scenario_status']=='NO_SIGNAL'
