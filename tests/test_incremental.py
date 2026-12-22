import io
import json
from urllib.parse import parse_qs, urlsplit
from email.utils import formatdate

from tools import current, incremental, scenarios, market_data
from tools.kucoin import utc
from test_scenarios import triggered
from test_m05_pipeline import at


def test_candles_restart_partial_and_corruption(tmp_path):
    calls=[]
    end=360000
    def read(url,timeout):
        q=parse_qs(urlsplit(url).query)
        start=int(q['startAt'][0])
        calls.append(start)
        rows=[[str(t),'100','101','102','99','1','100'] for t in range(start,int(q['endAt'][0]),3600)]
        return io.BytesIO(json.dumps(dict(code='200000',data=rows)).encode())

    def run(now,opener=read):
        cache=incremental.Cache('BTC',tmp_path)
        return market_data.collect('BTC',providers=market_data.REGISTRY[:1],count=3,clock=lambda:now,
                                   opener=opener,cache=cache)['sources'][0]
    assert run(end)['cache']['fetched']==3
    hit=run(end+90)
    assert hit['cache']['reused']==3 and hit['retrieved_at']==utc(end)
    assert run(end+3600)['cache']['reused']==2
    assert calls==[end-10800,end]
    def broken(*args,**kwargs):
        raise TimeoutError
    assert run(end+7200,broken)['status']=='ERROR'
    assert run(end+7200)['cache']['fetched']==1
    assert calls[-1]==end+3600
    file,=tmp_path.rglob('*.json')
    file.write_text('broken')
    assert run(end+7200)['cache']['reused']==0
    assert run(end+86400)['cache']['fetched']==3


def test_feed_304_and_update_without_body(tmp_path,monkeypatch):
    cache=incremental.Cache('BTC',tmp_path)
    token=incremental.active.set(cache)
    now=1800000000
    calls=[]
    def capture(folder,k,url,auth,validators):
        calls.append(validators)
        status=304 if len(calls)==2 else 200
        body=f'<rss><item><title>Bitcoin upgrade {len(calls)}</title><description>unretained</description></item></rss>'.encode()
        if status==200:
            (folder/(k+'.raw')).write_bytes(body)
        return dict(http=status,url=url,received_at=utc(now),server_date=formatdate(now,usegmt=True),
                    age='0',outcome='RECEIVED' if status==200 else 'HTTP_ERROR',
                    sha256=current.sha256(body).hexdigest(),etag='"abc"')
    monkeypatch.setattr(current,'capture',capture)
    try:
        urls={'wire':'https://example.org/news'}
        assert current.fetch(urls)[0]['wire']['new_or_changed_items']==1
        records,data=current.fetch(urls)
        assert calls[1]=={'If-None-Match':'"abc"'}
        assert data['wire'][0].findtext('title')=='Bitcoin upgrade 1'
        assert records['wire']['new_or_changed_items']==0
        assert 'unretained' not in next(tmp_path.rglob('*.json')).read_text()
        assert current.fetch(urls)[0]['wire']['new_or_changed_items']==1
    finally:
        incremental.active.reset(token)


def test_api_budget(tmp_path,monkeypatch):
    cache=incremental.Cache('ETH',tmp_path)
    now=1800000000
    incremental.remember(cache,'cmc_supply','fundamental',utc(now-10),utc(now),{'circulating':'100'},3600)
    assert incremental.snapshot(cache,'cmc_supply',now+300) is None
    assert incremental.snapshot(incremental.Cache('BTC',tmp_path),'cmc_supply',now+1) is None
    monkeypatch.setenv('CMC_API_KEY','offline-placeholder-only')
    monkeypatch.setattr(current.time,'time',lambda:now+5)
    def unexpected(*args):
        raise AssertionError('unnecessary HTTP request')
    monkeypatch.setattr(current,'capture',unexpected)
    token=incremental.active.set(cache)
    try:
        r,d=current.fetch({'cmc_supply':'https://example.org/quote'})
        assert r['cmc_supply']['received_at']==utc(now) and d['cmc_supply']['values']['circulating']=='100'
    finally:
        incremental.active.reset(token)


def test_exit_survives_reading_and_review():
    report,series,metadata=triggered()
    report.update(asset='SOL-USDT',admission='UNAUTHENTICATED')
    rows,metrics=series
    rows['candles'][-1].update(open='85',high='86',close='80',low='79',base_volume='2000')
    metrics['rsi14'][-1]='30'
    metrics['macd_histogram'][-1]='-1'
    report['calculations']['confirmation/kucoin']=dict(close='80',ema20='90')
    report['calculations']['liquidity/kucoin'].update(bid='79.99',ask='80.01')
    d=dict(state='WAITING',expires_at=at(300),risks=[],evidence=['technical/kucoin'])
    signal=scenarios.research_signal(report,'kucoin',series,metadata,d)
    assert signal['side']=='EXIT' and signal['existing_holding_only']
    report['diagnostics']=dict(candidates=[signal])
    scenarios.decision(report,current.ind.stamp(at(3)))
    assert report['scenario_status']=='RESEARCH_EXIT'
    report['diagnostics']['candidates']=[signal]
    scenarios.decision(report,current.ind.stamp(at(180)))
    assert report['scenario_status']=='RESEARCH_EXIT' and not signal['review_due']
    scenarios.decision(report,current.ind.stamp(at(301)))
    assert signal['review_due'] and report['signals']==[signal]


def test_feed_preserves_security_topic_without_copying_text():
    from tools import adaptive, domain_sources
    original=adaptive.rss(b'<rss><item><title>Upgrade</title><description>critical vulnerability</description>'
                          b'<pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate></item></rss>')
    saved=incremental.feed_items(original)
    assert 'critical vulnerability' not in json.dumps(saved)
    reviewed={}
    def include(domain,k,stamp,values,ttl):
        reviewed[domain+'/'+k]=dict(values,provenance=k)
    adaptive.context('release',list(incremental.restore(saved)),'SOL','solana',True,
                     incremental.stamp('2026-12-20T13:00:00Z'),include)
    domain_sources.news_review(reviewed,{'release':{}},None)
    assert 'security' in reviewed['news/release']['topics']


def test_private_storage_failure_does_not_block_market(tmp_path):
    tmp_path.joinpath('unwritable').write_text('not a directory')
    cache=incremental.Cache('BTC',tmp_path/'unwritable')
    def fake(url, timeout):
        return io.BytesIO(b'{"code":"200000","data":[["3600","2","2","3","1","1","1"]]}')
    result=market_data.collect('BTC',providers=market_data.REGISTRY[:1],count=1,clock=lambda:7200,
                              opener=fake,cache=cache)
    assert result['sources'][0]['status']=='OK' and cache.errors


def test_conflicting_sides_and_due_review():
    valid=dict(side='BUY',quote_at=at(),review_at=at(10))
    report=dict(admission='UNAUTHENTICATED',diagnostics=dict(candidates=[valid,dict(valid,side='EXIT')]))
    scenarios.decision(report,current.ind.stamp(at(5)))
    assert report['scenario_status']=='NO_SIGNAL'
    report['diagnostics']['candidates']=[valid]
    scenarios.decision(report,current.ind.stamp(at(10)))
    assert report['signals'][0]['review_due']
