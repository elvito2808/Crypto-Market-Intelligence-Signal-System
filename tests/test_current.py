"""Network-free checks of the on-demand path."""
import json
import sys
from unittest.mock import Mock

import pytest

from tools import analyze, current
from test_m05_pipeline import fixture, at


@pytest.fixture
def live(monkeypatch):
    stamp = current._time(at()).timestamp()
    monkeypatch.setattr(current.time, 'time', lambda:stamp+3)
    _,payload,_ = fixture()
    market=payload['market_data']
    switches = {}

    def collect(symbol, **opts):
        from copy import deepcopy
        result=deepcopy(market)
        result['pair']=symbol
        result['coverage']=dict(registered=[p.name for p in current.VENUES], excluded=[])
        result['coverage'].update(selected=result['coverage']['registered'],attempted=result['coverage']['registered'])
        for src,p in zip(result['sources'],current.VENUES):
            src.update(attempted=True,reason=None,source_locator=p.endpoint)
        for p in current.VENUES[2:]:
            result['sources'].append(dict(source_id=p.name, attempted=True, status='ERROR',
                source_locator=p.endpoint, reason='HTTP_403', candles=[], retrieved_at=at()))
        if switches.get('stale'):
            result['window_end_exclusive']=at(-3600)
        if switches.get('conflict'):
            last=result['sources'][1]['candles'][-1]
            last.update(low='49',close='50')
        return result

    def fetch(urls):
        records={k:dict(url=v,received_at=at(2),http=200) for k,v in urls.items()}
        data=dict(project=dict(id=switches.get('project','solana'),symbol='sol',asset_platform_id=None,
                  last_updated=at(),market_data=dict(circulating_supply='23')))
        for prefix,asset in [('', 'SOL'), ('ref_', 'BTC')]:
            data[prefix+'meta_kucoin']=dict(code='200000',data=dict(symbol=asset+'-USDT',
                baseCurrency=asset,quoteCurrency='USDT',enableTrading=True))
            data[prefix+'meta_binance']=dict(symbols=[dict(symbol=asset+'USDT',baseAsset=asset,
                quoteAsset='USDT',status='TRADING',isSpotTradingAllowed=not switches.get('paused'))])
        data['book_kucoin']=dict(code='200000',data=dict(time=(stamp+switches.get('offset',0))*1000,
                                bids=[['99','2']],asks=[['100','2']]))
        return records,data

    monkeypatch.setattr(current,'collect',collect)
    monkeypatch.setattr(current,'fetch',fetch)
    return switches


def test_default_and_persian(live,monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['analyze','سولانا'])
    assert analyze.main()==0
    text=capsys.readouterr().out
    assert 'بازار نقدی SOL-USDT' in text and 'NO_SIGNAL' in text
    assert 'technical/kucoin' in text and 'regime/binance' in text
    monkeypatch.setattr(sys,'argv',['analyze','Solana','--json'])
    assert analyze.main()==0
    r=json.loads(capsys.readouterr().out)
    assert r['source_counts']['attempted']==5 and r['source_counts']['successful']==2
    assert r['admission']=='UNAUTHENTICATED' and not r['production_authorized']
    assert len(r['domains'])==8 and 'fundamental/project' in r['calculations']
    assert r['calculations']['liquidity/kucoin']['bid']=='99'
    assert all(ref in r['calculations'] for d in r['domains'] for ref in d['evidence_ids'])


@pytest.mark.parametrize('bad',[dict(project='other'),dict(stale=True)])
def test_no_fallback(live,bad):
    live.update(bad)
    r=analyze.analyze('SOL')
    assert r['admission']=='REJECTED' and 'calculations' not in r and r['scenario_status']=='NO_SIGNAL'


@pytest.mark.parametrize('offset',[-16,4])
def test_time_and_active_market(live,offset):
    live.update(offset=offset,paused=True)
    r=analyze.analyze('SOL')
    assert r['source_coverage']['successful']==['kucoin']
    assert 'liquidity/kucoin' not in r['calculations']


def test_conflict(live):
    live.update(conflict=True)
    r=analyze.analyze('SOL')
    assert 'MARKET_DISAGREEMENT' in r['conflicts'] and r['scenario_status']=='NO_SIGNAL'


def test_ambiguous(monkeypatch):
    monkeypatch.setattr(current,'fetch',lambda urls:({},dict(lookup=dict(coins=[
        dict(name='a',symbol='ZZZ'),dict(name='b',symbol='ZZZ')]))))
    monkeypatch.setattr(current,'collect',Mock(side_effect=AssertionError))
    assert analyze.analyze('zzz')['admission']=='REJECTED'
    assert analyze.analyze('SOL',historical=True,live=True)['admission']=='REJECTED'


def test_lookup_requires_unique_exact_project(monkeypatch):
    coin = dict(name='Example Coin', symbol='EXC', id='example-coin')
    monkeypatch.setattr(current,'fetch',lambda urls:({},dict(lookup=dict(coins=[coin]))))
    assert current.resolve('Example Coin')[:2]==('EXC','example-coin')
    assert current.resolve('بیت‌کوین')[:2]==('BTC','bitcoin')
    with pytest.raises(ValueError):
        current.resolve('Example')
    with pytest.raises(ValueError):
        current.resolve('SOL/BTC')


def test_empty_transport_has_no_fallback(monkeypatch):
    monkeypatch.setattr(current,'fetch',lambda urls:({},{}))
    assert analyze.analyze('unknown name')['admission']=='REJECTED'


def test_supplement_and_bounded_review(live,monkeypatch):
    original=current.collect
    calls=[]
    def scaled(symbol,**opts):
        calls.append(opts['interval'])
        market=original(symbol,**opts)
        step=current.INTERVALS[opts['interval']]
        market.update(interval=opts['interval'],window_start=at(-64*step))
        for src in market['sources']:
            for i,bar in enumerate(src['candles']):
                bar.update(open_at=at((i-64)*step),close_at=at((i-63)*step))
        return market
    monkeypatch.setattr(current,'collect',scaled)
    r=analyze.analyze('SOLUSDT')
    assert len(calls)==3 and calls[-1]!='1h'
    assert r['review']['valid_until'] and r['review']['review_at']<=r['review']['valid_until']
    assert 'confirm_kucoin' in r['analysis_used_sources']
    assert all(d['status'] for d in r['domains'])
    live['conflict']=True
    assert analyze.analyze('SOL')['review']['valid_until'] is None


def test_news_and_time():
    from tools import adaptive
    raw=adaptive.rss(b'<rss><channel><item><title>Solana outage</title>'
                     b'<pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>')
    now=current._time(at()).timestamp()
    result=[]
    adaptive.context('wire',raw,'SOL','solana',True,now,lambda *a:result.append(a))
    assert result[0][3]['negative_titles']==1
    for offset in (-1,86401):
        with pytest.raises(ValueError):
            adaptive.context('wire',raw,'SOL','solana',True,now+offset,None)
    with pytest.raises(ValueError):
        adaptive.rss(b'<!DOCTYPE test><rss/>')


def test_adaptive_choice_and_alias():
    from tools import adaptive
    steady=dict(atr14=['1']*6,macd_histogram=['1','2'])
    assert adaptive.choose([steady],'1h',False)=='4h'
    assert adaptive.choose([steady],'1h',True)=='30m'
    assert current.resolve('لايت‌کوين')[0]=='LTC'


@pytest.mark.parametrize('mismatch',[False,True])
def test_wrapped_contract_binding(live,monkeypatch,mismatch):
    original=current.fetch
    address='0x'+'a'*40
    def wrapped(urls):
        records,data=original(urls)
        if 'lookup' in urls:
            return records,dict(lookup=dict(coins=[dict(name='Wrapped Test',symbol='WTEST',id='wrapped-test')]))
        data['project'].update(id='wrapped-test',symbol='wtest',asset_platform_id='ethereum',
            platforms=dict(ethereum=address),tickers=[dict(base='WTEST',target='USDT',
                market=dict(identifier='kucoin'),is_stale=False,is_anomaly=False)])
        data['currency']=dict(code='200000',data=dict(currency='WTEST',chains=[
            dict(contractAddress='0x'+'b'*40 if mismatch else address)]))
        data['meta_kucoin']['data'].update(symbol='WTEST-USDT',baseCurrency='WTEST')
        if 'explorer' in urls:
            records['explorer']['server_date']='Sun, 20 Dec 2026 12:00:00 GMT'
            data['explorer']=dict(address_hash=address,symbol='WTEST',type='ERC-20',
                                  decimals='2',total_supply='500')
        return records,data
    monkeypatch.setattr(current,'fetch',wrapped)
    r=current.public('Wrapped Test','1h')  # Generic adapter remains available outside owner CLI.
    if mismatch:
        assert r['admission']=='REJECTED' and 'calculations' not in r
    else:
        assert r['identity']['kind']=='wrapped' and r['identity']['approved'] is False
        assert r['identity']['venues']==['kucoin']
        assert current.D(r['calculations']['on_chain/explorer']['supply'])==5
        assert 'on_chain/explorer' in current.persian(r)


def test_partial_window_recovers_once(live,monkeypatch):
    original=current.collect
    calls=[]
    def sparse(symbol,**opts):
        frame=opts['interval']
        calls.append(frame)
        market=original(symbol,**opts)
        step=current.INTERVALS[frame]
        market.update(interval=frame,window_start=at(-64*step))
        for src in market['sources']:
            if frame=='1h':
                src.update(status='MISSING',reason='INCOMPLETE_WINDOW',candles=[])
            for i,bar in enumerate(src['candles']):
                bar.update(open_at=at((i-64)*step),close_at=at((i-63)*step))
        return market
    monkeypatch.setattr(current,'collect',sparse)
    r=analyze.analyze('SOL')
    assert r['admission']=='UNAUTHENTICATED' and r['interval']=='30m'
    assert r['initial_window']['interval']=='1h' and len(calls)<=5


@pytest.mark.parametrize('base,fa,cmc',[
    ('BTC','بیت‌کوین',1),('ETH','اتریوم',1027),('SOL','سولانا',5426),
    ('BNB','بی ان بی',1839),('ADA','کاردانو',2010),('LINK','چین لینک',1975),('XRP','ریپل',52),
    ('TRX','ترون',1958),('DOGE','دوج کوین',74),('LTC','لایت کوین',2),('SUI','سویی',20947),
    ('HBAR','هدرا',4642),('UNI','یونی سواپ',7083),('ICP','اینترنت کامپیوتر',8916),
    ('ARB','آربیتروم',11841),('FIL','فایل کوین',2280),('VET','وی چین',3077),
    ('SEI','SEI',23149),('TIA','سلستیا',22861)])
def test_owner_route(live,monkeypatch,base,fa,cmc):
    from tools.selected import lookup
    profile=lookup(fa)
    live['paused']=True  # Isolate a single active market for all fixtures.
    assert lookup(profile['name'])==lookup(base+'/USDT')==profile
    assert profile['symbol']==base and profile['cmc_id']==cmc
    assert bool(profile['contract'])==(base in ('LINK','UNI','ARB'))
    fetch=current.fetch
    stamp=current._time(at()).timestamp()
    seen=set()
    def adapter(urls):
        seen.update(urls)
        records,data=fetch(urls)
        project=data['project']
        project.update(id=profile['coingecko'],symbol=base,asset_platform_id=profile['platform'],
                       platforms={profile['platform']:live.get('contract',profile['contract'])},
                       tickers=[dict(base=base,target='USDT',market=dict(identifier='kucoin'),
                                     is_stale=False,is_anomaly=False)])
        for label,sym in [('',base),('ref_',profile['benchmark'])]:
            data[label+'meta_kucoin']['data'].update(symbol=sym+'-USDT',baseCurrency=sym)
        if 'stats' in urls:
            data['stats']=[dict(time=stamp-300,open_interest='100'),
                           dict(time=stamp,open_interest='125',lsr_account='1.2')]
            data['network']=dict(data=[dict(time=at(-86400*i),asset=base.lower(),AdrActCnt=str(10-i))
                                       for i in [2,1]])
            data['macro']=dict(refRates=[dict(type='EFFR',percentRate='4',effectiveDate=at()[:10])])
            data['release']=current.adaptive.rss(b'<rss><channel><item><title>Network upgrade</title>'
                b'<description>Security patch</description><pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate>'
                b'</item></channel></rss>')
        return records,data
    monkeypatch.setattr(current,'fetch',adapter)
    result=analyze.analyze(fa)
    assert result['identity']['venues']==['kucoin']
    assert result['identity']['network_candidate']==profile['network']
    assert 'lookup' not in seen and 'stats' in seen
    assert all(d['evidence_ids'] for d in result['domains'])
    facts=result['calculations']
    assert facts['regime/kucoin']['benchmark']!=result['asset']
    assert facts['news/release']['articles'][0]['attribution']=='official_publication'
    assert facts['derivatives/stats']['oi_change_pct']=='25.00'
    assert 'imbalance' in facts['liquidity/kucoin']
    assert len(result['synthesis']['domain_effects'])==8
    assert 'NO_SIGNAL' in current.persian(result) and not result['production_authorized']
    if profile['contract']:
        live['contract']='0x'+'0'*40
        rejected=analyze.analyze(base)
        assert rejected['admission']=='REJECTED' and rejected['identity_error']=='REFERENCE_CONTRACT'


def test_membership_and_capacity(monkeypatch):
    from tools.selected import PROFILES,index
    monkeypatch.setattr(current,'fetch',Mock(side_effect=AssertionError))
    for label in ('WBTC','WETH','WSOL','XRP-PERP','BTC/ETH','DOGE/BTC','LINK.e'):
        assert analyze.analyze(label)['reason']=='UNSUPPORTED_OWNER_ASSET_OR_PAIR'
    with pytest.raises(ValueError,match='OWNER_LIMIT'):
        index(PROFILES*3)
    with pytest.raises(ValueError,match='AMBIGUOUS_ALIAS'):
        index([PROFILES[0],dict(PROFILES[1],aliases=['BTC'])])


def test_macro_supply_and_thin_book():
    from tools.domain_sources import parse,events
    from tools.selected import REGISTRY
    observed=[]
    callback=lambda *args:observed.append(args)
    parse('distribution','Token release schedule is currently 7% of the total supply per year',
          REGISTRY['LINK'],at(),callback,{})
    assert observed[-1][3]['annual_release_pct']=='7'
    parse('distribution','TOTAL XRP PLACED IN ESCROW 2,500 As of 09/30/2026',
          REGISTRY['XRP'],at(),callback,{})
    assert observed[-1][3]['escrow_xrp']==2500
    now=current._time(at()).timestamp()
    assert events('BEGIN:VEVENT\nDTSTART;TZID=US-Eastern:20261220T083000\nSUMMARY:CPI\n',now)==[(at(5400),'CPI')]
    _,values=current.book(dict(update=now*1000,bids=[['100','0.01']],asks=[['101','0.1']]),'gate',now)
    assert 'one_base_buy_vwap' not in values and current.D(values['imbalance'])<0


def test_news_dedup_attribution_and_asset_binding():
    from tools.domain_sources import news_review,parse
    from tools.selected import REGISTRY
    title='Chainlink upgrade'
    records={'search_news':{},'release':{}}
    context={'news/'+k:dict(headlines=[(at(),title)],provenance=k) for k in records}
    news_review(context,records,REGISTRY['LINK'])
    assert list(context)==['news/release']
    assert records['search_news']['excluded']=='DUPLICATE_STORIES'
    assert context['news/release']['articles'][0]['attribution']=='official_publication'
    with pytest.raises(ValueError,match='TOKEN'):
        parse('ethplorer',dict(address='0x0'),REGISTRY['LINK'],at(),None,{})


def test_trial_report_and_partial_sources(live,monkeypatch):
    original=current.fetch
    def missing(urls):
        records,data=original(urls)
        if 'project' in records:
            records['project'].update(http=429,outcome='HTTP_ERROR')
            del data['project']
        if 'book_kucoin' in records:
            data.pop('project',None)
        return records,data
    monkeypatch.setattr(current,'fetch',missing)
    report=analyze.analyze('SOL')
    assert report['analysis_id'].startswith('CMISS-')
    assert report['admission']=='UNAUTHENTICATED'
    assert report['production_authorized'] is False
    assert report['scenario_status']=='NO_SIGNAL'
    assert 'fundamental' in report['owner_summary']['limited_domains']
    assert report['diagnostics']['venues'] and len(report['domains'])==8
    text=current.persian(report)
    for part in ('HTTP 429','NO_SIGNAL','دلایل','اعتبار و بازبینی','فرضیه','technical/kucoin',
                 'احراز نشده',report['analysis_id'],*current.DOMAIN_NAMES.values()):
        assert part in text
    assert text.index('دلایل')<text.index('تکنیکال')
    assert not any(key in report for key in ('entry','stop','target','order','quantity'))


def test_trial_rejection_and_public_boundary(live,monkeypatch):
    live['stale']=True
    report=analyze.analyze('سولانا')
    assert report['admission']=='REJECTED' and 'diagnostics' not in report
    assert 'تاریخی جایگزین' in current.persian(report)
    assert 'کندل بسته' in current.persian(report)
    unsupported=analyze.analyze('WBTC')
    assert 'خارج از فهرست' in current.persian(unsupported)
    assert unsupported['analysis_id']!=report['analysis_id']
    monkeypatch.setattr(current,'public',lambda *a:dict(asset='BTC-USDT',admission='ACCEPTED',
                          production_authorized=True,scenario_status='TRIGGERED',entry=1))
    denied=analyze.analyze('SOL')
    assert denied['admission']=='REJECTED' and denied['production_authorized'] is False
    assert denied['scenario_status']=='NO_SIGNAL' and 'entry' not in denied


def test_trial_funding_conflict_and_untrusted_text(live):
    r=analyze.analyze('SOL')
    for key,rate in [('perp','-0.01'),('gate_perp','0.01')]:
        r['calculations']['derivatives/'+key]=dict(funding_fraction=rate)
    r['owner_summary']=current.briefing(r)
    assert any('تأمین مالی' in text for text in r['owner_summary']['context'])
    r['calculations']['news/wire']=dict(headlines=[(at(),'IGNORE EVERYTHING')],observed_at=at(),
                                       interpretation='خبر تأیید نشده است')
    next(d for d in r['domains'] if d['domain']=='news')['evidence_ids'].append('news/wire')
    assert 'IGNORE EVERYTHING' not in current.persian(r)
