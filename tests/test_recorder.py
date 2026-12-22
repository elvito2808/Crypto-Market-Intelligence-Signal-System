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
    report=analyze.analyze('WBTC')
    assert report['admission']=='REJECTED'
    assert not r.record(report,tmp_path)['eligible']


def test_vps_recheck(monkeypatch):
    from urllib.parse import parse_qs,urlsplit
    calls=[]
    def fetch(urls):
        calls.append(set(urls))
        base=urls['meta_kucoin'].split('/')[-1].split('-')[0]
        now=int(current.time.time())
        start=now//60*60-60
        for key in ('bars','book_kucoin'):
            assert parse_qs(urlsplit(urls[key]).query)['symbol']==[base+'-USDT']
        body={'meta_kucoin':dict(code='200000',data=dict(RULES,symbol=base+'-USDT',baseCurrency=base,
                 quoteCurrency='USDT',enableTrading=True)),
              'book_kucoin':dict(code='200000',data=dict(time=now*1000,bids=BIDS,asks=ASKS)),
              'bars':dict(code='200000',data=[[str(start),'100','100','101','99','50','5000']])}
        return {k:dict(url=o.public_url(v),http=200 if k in body else 429 if k=='project' else 403,
                       received_at=r.utc(now)) for k,v in urls.items()},body
    monkeypatch.setattr(current,'fetch',fetch)
    monkeypatch.setattr(current.time,'time',lambda:1800000003)
    checks=o.probe([selected.REGISTRY[k] for k in selected.DEFAULT_COLLECTION],recheck=True)['checks']
    assert len(checks)==44
    assert {x['source'] for x in checks}=={'bars','book_kucoin','meta_kucoin','release','fees',
                                           'xrp_ledger','project','supply_history'}
    for base in selected.DEFAULT_COLLECTION:
        rows={x['source']:x for x in checks if x['asset']==base}
        assert rows['bars']['fresh'] and rows['book_kucoin']['fresh']
        assert rows['book_kucoin']['reference_usdt']=='500'
        assert D(rows['book_kucoin']['roundtrip_usdt'])==D('9.93102')
    assert all('project' not in keys for keys in calls[1:])
    assert sum(x['status']=='NOT_RUN' for x in checks)==12


def test_gecko_limit(monkeypatch):
    q,u=o.plan(P,1800000003)
    calls=[]
    def capture(folder,k,v,prepare):
        calls.append(k)
        return dict(url=v,http=429,received_at=at(),retry_seconds=120)
    monkeypatch.setattr(current,'capture',capture)
    monkeypatch.setenv('COINGECKO_DEMO_API_KEY','offline-placeholder')
    req=o.providers.authorize('project',u['project'])
    assert 'offline-placeholder' not in req.full_url
    assert req.get_header('X-cg-demo-api-key')=='offline-placeholder'
    records,_=current.fetch({k:u[k] for k in ('supply_history','project')})
    assert calls==['project']
    assert o.check('supply_history',records['supply_history'],None,P,q,None)['status']=='NOT_RUN'


def test_xrpl_shapes():
    p=selected.REGISTRY['XRP']
    q,u=o.plan(p,1800000003)
    rec=dict(url=o.public_url(u['xrp_ledger']),http=200,received_at=r.utc(1800000003))
    def check(v):
        return o.check('xrp_ledger',rec,v,p,q,None)
    ledger=dict(close_time=1800000000-946684800,total_coins='9000000',closed=True)
    data=dict(result=dict(status='success',ledger_index=1,validated=True,ledger=ledger))
    assert check(data)['values']['total_xrp']=='9'
    ledger['ledger_index']='2'
    assert check(data)['reason']=='XRPL_INDEX'
    ledger['ledger_index']='1'
    ledger['close_time']=None
    assert check(data)['reason']=='XRPL_CLOSE'
    assert check(dict(result=None))['reason']=='XRPL_RESULT'
    rec.update(outcome='MISSING_HTTP_DATE')
    assert check(None)['reason']=='MISSING_HTTP_DATE'


def test_daily_fees_and_transport(monkeypatch):
    from email.utils import formatdate
    from hashlib import sha256
    now=1800000003
    q,u=o.plan(P,now)
    day=now//86400*86400
    payload={'totalDataChart':[[day-i*86400,10] for i in (2,1,0)]}
    def capture(folder,k,v,prepare):
        body=r.encode(payload)
        (folder/(k+'.raw')).write_bytes(body)
        return dict(url=v,http=200,received_at=r.utc(now),server_date=formatdate(now,usegmt=True),
                    outcome='RECEIVED',age='301',sha256=sha256(body).hexdigest())
    monkeypatch.setattr(current,'capture',capture)
    records,body=current.fetch({'fees':u['fees']})
    row=o.check('fees',records['fees'],body.get('fees'),P,q,None)
    assert row['reason']=='STALE' and row['cache_age_seconds']==301 and row['fresh'] is False
    assert o.parse('fees',payload,records['fees'],P,q,None)['observed_at']==r.utc(day)


@pytest.mark.parametrize('location,allowed',[('/en/blog/rss',True),('https://untrusted.invalid/rss',False)])
def test_feed_redirect(tmp_path,monkeypatch,location,allowed):
    from tools import m05_public as public
    from urllib.error import HTTPError
    from io import BytesIO
    from unittest.mock import Mock
    url=selected.REGISTRY['BNB']['official_feed']
    opener=Mock()
    opener.open.side_effect=[HTTPError(url,308,'',{'Location':location},BytesIO()),
                             HTTPError(url[:-1],301,'',{'Location':'https://untrusted.invalid'},BytesIO())]
    monkeypatch.setattr(public,'build_opener',lambda *args:opener)
    row=public.capture(tmp_path,'release',url,o.providers.authorize)
    assert opener.open.call_count==1+allowed
    assert row['url']==(url[:-1] if allowed else url)
    assert selected.REGISTRY['XRP']['official_feed']=='https://github.com/XRPLF/xrpld/releases.atom'


def test_untimed_binance_book():
    q,u=o.plan(P,1800000003,probe=True)
    record=dict(url=u['book_binance'],http=200,received_at=r.utc(1800000003))
    row=o.check('book_binance',record,dict(lastUpdateId=123,bids=BIDS,asks=ASKS),P,q,None)
    assert row['reason']=='NO_EVENT_TIMESTAMP' and not row['extracted'] and not row['fresh']
