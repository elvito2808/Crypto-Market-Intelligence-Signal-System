from decimal import Decimal as D
import pytest
from tools import recorder as r, observations as o, selected, current, analyze, spot_cost
from test_current import live, at

P=selected.REGISTRY['SOL']
RULES=dict(priceIncrement='1',quoteIncrement='.01',baseIncrement='.01',baseMinSize='.01',
           baseMaxSize='1000',quoteMinSize='1',quoteMaxSize='100000',minFunds='1')
BIDS=[['99','3'],['98','3']]
ASKS=[['100','3'],['101','3']]


def test_fee():
    c=spot_cost.reference(BIDS,ASKS,RULES)
    assert c['status']=='ESTIMATED' and not c['account_verified']
    assert D(c['buy_fee_usdt'])==D('.49998') and D(c['sell_fee_usdt'])==D('.49104')
    assert D(c['roundtrip_usdt'])==D('9.93102')
    assert abs(sum(D(c[k+'_usdt']) for k in ('spread','buy_impact','sell_impact'))-D('8.94'))<D('1e-20')
    assert 2<D(c['break_even_move_pct'])<3
    for b,a in [(BIDS[:1],ASKS),(BIDS,ASKS[:1])]:
        assert spot_cost.reference(b,a,RULES)['status']=='UNAVAILABLE'


@pytest.mark.parametrize('code,status',[(403,'ACCESS_RESTRICTED'),(451,'ACCESS_RESTRICTED'),
    (429,'RATE_LIMITED'),(None,'PENDING_VPS_TEST'),(200,'INVALID_RESPONSE')])
def test_access(code,status):
    q,u=o.plan(P,1800000003)
    response=dict(url=u['bars'],http=code,received_at=at(),outcome='TimeoutError')
    row=o.check('bars',response,{},P,q,None)
    assert row['status']==status and not row['extracted']
    state={}
    r.advance(state,'k',row,1800000003)
    assert state['k']['due']>1800000063


def test_key(monkeypatch):
    monkeypatch.delenv('CMC_API_KEY',raising=False)
    q,u=o.plan(P,1800000003)
    rs,_=current.fetch({'cmc_supply':u['cmc_supply']})
    row=o.check('cmc_supply',rs['cmc_supply'],None,P,q,None)
    assert row['status']=='API_KEY_REQUIRED'
    monkeypatch.setenv('CMC_API_KEY','fixture-key')
    with pytest.raises(ValueError):
        r.encode({'test':'fixture-key'})
    with pytest.raises(ValueError):
        o.providers.authorize('cmc_supply','https://example.org/')
    v=dict(status=dict(error_code=0),data=[dict(symbol='SOL',id=P['cmc_id'],circulating_supply=123,
             quote=[dict(symbol='USD',market_cap=500,last_updated=at())])])
    rs['cmc_supply'].update(http=200,received_at=at())
    assert o.check('cmc_supply',rs['cmc_supply'],v,P,q,None)['fresh']
    v['data'][0]['symbol']='ETH'
    assert not o.check('cmc_supply',rs['cmc_supply'],v,P,q,None)['extracted']


def test_restart_probe(tmp_path,monkeypatch):
    clock=[1800000003]
    monkeypatch.setattr(current.time,'time',lambda:clock[0])
    def fetch(urls):
        now=clock[0]
        end=now//60*60
        body={'meta_kucoin':dict(code='200000',data=dict(RULES,symbol='SOL-USDT',baseCurrency='SOL',
                 quoteCurrency='USDT',enableTrading=True)),
              'book_kucoin':dict(code='200000',data=dict(time=now*1000,bids=BIDS,asks=ASKS)),
              'bars':dict(code='200000',data=[[str(i),'100','100','101','99','50','5000']
                       for i in range(max(end-120,1799999940),end,60)])}
        return {k:dict(url=v,http=200 if k in body else 403,received_at=r.utc(now)) for k,v in urls.items()},body
    monkeypatch.setattr(current,'fetch',fetch)
    path=r.location(tmp_path,'evaluation')
    def run():
        return r.run_once(path,[P],{'kucoin'})
    run()
    state=r.latest(path)['state']
    for k in ['meta_kucoin','bars','book_kucoin']:
        assert state['SOL/'+k]['status']=='ONLINE_VERIFIED',r.latest(path)['rows']
    assert run()['status']=='NOT_DUE'
    clock[0]+=120
    run()
    row=next(x for x in r.latest(path)['rows'] if x['source']=='bars')
    assert len(row['values']['candles'])==2
    checks=o.probe([P],{'kucoin'})['checks']
    assert any(x.get('reference_cost_status')=='ESTIMATED' for x in checks)
    assert any(x['status']=='ACCESS_RESTRICTED' for x in checks)
    with r.lock(path),pytest.raises(OSError):
        run()


def test_immutable(live,tmp_path,monkeypatch):
    report=analyze.analyze('SOL')
    report['review']['valid_until']=at(60)
    report['review']['review_at']=at(30)
    assert r.record(report,tmp_path)['eligible']
    with pytest.raises(FileExistsError):
        r.record(report,tmp_path)
    path=tmp_path/'development'
    f=next(path.glob('CMISS*'))
    original=f.read_bytes()
    monkeypatch.setattr(current.time,'time',lambda:current._time(at(61)).timestamp())
    rows=[dict(asset='SOL',source='bars',status='ONLINE_VERIFIED',
               values=dict(candles=[dict(close_at=at(60),closed=True,close='90')]))]
    r.outcomes(path,rows)
    assert D(r.read(next(path.glob('result-*')))['return_pct'])<0 and original==f.read_bytes()
    assert report['scenario_status']=='NO_SIGNAL' and not report['production_authorized']


def test_public_context():
    now=1800000003
    for symbol,key,payload in [
        ('SOL','ku_oi',dict(code='200000',data=[dict(ts=t*1000,openInterest=i)
                               for t,i in [(now-900,100),(now,120)]])),
        ('BNB','bsc_block',dict(result=dict(timestamp=hex(now),number='0x12',transactions=['a']))),
        ('XRP','xrp_ledger',dict(result=dict(status='success',validated=True,
             ledger=dict(ledger_index='1',total_coins='9000000',close_time=now-946684800)))),
        ('ETH','cq_liq',dict(result=dict(window='day',data=[dict(date=r.utc(now-86400)[:10],
                   long_liquidations_usd=100,short_liquidations_usd=3)])))]:
        profile=selected.REGISTRY[symbol]
        q,u=o.plan(profile,now)
        record=dict(url=o.public_url(u[key]),http=200,received_at=r.utc(now))
        row=o.check(key,record,payload,profile,q,None)
        assert row['status']=='ONLINE_VERIFIED',row
        if key=='ku_oi':
            payload['data'][0]['symbol']='ETHUSDTM'
            assert not o.check(key,record,payload,profile,q,None)['extracted']


def test_rejected(tmp_path):
    report=analyze.analyze('DOGE')
    assert report['admission']=='REJECTED'
    assert not r.record(report,tmp_path)['eligible']
