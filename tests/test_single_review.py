"""Offline P2 fixtures. No network or historical study."""
from decimal import Decimal as D
from email.utils import formatdate
from urllib.error import HTTPError

import pytest

import local
from tools import context_review as ctx, current, incremental, personal, recorder, scenarios
from tools.kucoin import utc


def test_cooldown_restart_and_expiry(tmp_path,monkeypatch):
    now=1800000000
    monkeypatch.setattr(current.time,'time',lambda:now)
    url='https://news.example.org/feed'
    calls=[]
    def limited(*args):
        calls.append(1)
        return dict(http=429,url=url,retry_seconds=60,outcome='HTTP_ERROR')
    monkeypatch.setattr(current,'capture',limited)
    for offset in (0,59,1):
        now+=offset
        token=incremental.active.set(incremental.Cache('BTC',tmp_path))
        try:
            row=current.fetch(dict(search_news=url))[0]['search_news']
        finally:
            incremental.active.reset(token)
        assert row['retry_at']==utc(1800000060 if offset!=1 else 1800000120)
        if offset==59:
            assert row['outcome']=='SKIPPED_RATE_LIMIT'
    assert len(calls)==2
    assert incremental.retry_delay(formatdate(now+70,usegmt=True),now)==70
    assert incremental.retry_delay('',now)==300


def test_bars_rate_limit(tmp_path,monkeypatch):
    monkeypatch.setattr(current.time,'time',lambda:1800000000)
    def denied(url):
        raise HTTPError(url,429,'limit',{'Retry-After':'60'},None)
    read=incremental.limited_opener(incremental.Cache('BTC',tmp_path),denied)
    with pytest.raises(HTTPError):
        read('https://api.example.org/a')
    with pytest.raises(incremental.RateLimited):
        read('https://api.example.org/b')


def test_depth_reasons():
    raw=dict(bids=[['1','0.1']],asks=[['2','0.2']],update=100000)
    with pytest.raises(ValueError,match='NO_EVENT_TIMESTAMP'):
        current.book(raw,'binance',100)
    with pytest.raises(ValueError,match='BOOK_AGE'):
        current.book(raw,'gate',116)
    with pytest.raises(ValueError,match='EMPTY_BOOK'):
        current.book(dict(raw,bids=[]),'gate',100)
    assert 'one_base_buy_vwap' not in current.book(raw,'gate',100)[1]


def sample(t=100):
    return dict(asset='BTC-USDT',interval='1h',as_of=utc(t),analysis_id='CMISS-123456789012',
        admission='UNAUTHENTICATED',scenario_status='RESEARCH_BUY',signals=[dict(venue='kucoin')],
        calculations={'liquidity/kucoin':dict(bid='99.99',ask='100.01',observed_at=utc(t)),
                      'liquidity/gate':dict(bid='100.39',ask='100.41',observed_at=utc(t))},
        diagnostics=dict(venues=dict(kucoin=dict(state='TRIGGERED',candidate_side='BUY'))))


def test_quotes_and_primary():
    r=sample()
    v=personal.assessment(r)
    assert v['quotes']['status']=='DIVERGENT' and v['preliminary']=='WAIT'
    r['calculations']['liquidity/gate']['observed_at']=utc(94)
    assert ctx.quotes(r)['comparisons']['gate']==dict(status='NOT_SYNCHRONOUS',skew_seconds=6)
    assert personal.assessment(r)['preliminary']=='BUY'
    r['signals']=[dict(venue='gate')]
    assert personal.assessment(r)['preliminary']=='WAIT'
    del r['diagnostics']['venues']['kucoin']
    assert personal.assessment(r)['preliminary']=='INSUFFICIENT_DATA'


def test_retest_and_loss():
    rows=[dict(high='100',close='99')]*24+[dict(high='101',close='101')]
    def check(mid):
        return scenarios.pullback(rows,dict(bid=mid,ask=mid),D(2),False)['status']
    assert check('100.1')=='RETEST_PENDING'
    assert check('99')=='LOST'
    rows.append(dict(high='101',close='100.4'))
    assert check('100.5')=='HELD'
    rows.append(dict(high='101',close='99.5'))
    assert check('101')=='LOST'


@pytest.mark.parametrize('delta,frame,want',[('-1e-14','1h','NEUTRAL'),('-0.0088','1h','NEUTRAL'),
                                            ('0.03','1h','NEUTRAL'),('0.03','4h','BEARISH')])
def test_supply(delta,frame,want):
    row=dict(domain='fundamental',evidence_ids=['s'])
    assert personal.direction(row,{'s':dict(implied_supply_change_pct=delta)},'BTC-USDT',frame)[0]==want
    assert ctx.supply_floor('BTC-USDT',frame)!=ctx.supply_floor('ETH-USDT',frame)


def test_derivatives_and_chain():
    rows=dict(perp=dict(funding_fraction='.0004'),oi=dict(oi_change_pct='2.68'))
    price={'technical/kucoin':dict(close='99',previous='100')}
    assert ctx.derivatives(rows,price)[0]=='MIXED'
    price['technical/kucoin']['close']='101'
    assert ctx.derivatives(rows,price)[0]=='BULLISH'
    assert personal.direction(dict(domain='on_chain',evidence_ids=['on_chain/tvl']),
                              {'on_chain/tvl':dict(change_pct='1')})[0]=='UNDETERMINED'


def test_sentiment_separate():
    r=sample()
    r['calculations']['news/sentiment']=dict(market_index='9')
    r['domains']=[dict(domain='news',evidence_ids=['news/sentiment'],unavailable={'search_news':'HTTP_429'})]
    v=personal.assessment(r)
    assert v['news']['market_sentiment']=='BEARISH' and v['domains']['news']['direction']=='UNDETERMINED'
    assert 'NEWS_COVERAGE_OR_EVENT' in v['confidence_limits']
    r['domains'][0]['unavailable']['search_news']='NO_RECENT_MATCH'
    assert ctx.headlines(r)['confidence_effect']=='NO_EXTRA_PENALTY'


def test_history_and_savings(tmp_path):
    r=sample()
    for i,prev in enumerate([sample(80),sample(90),sample(110),dict(sample(99),interval='4h')]):
        recorder.write(tmp_path/f'CMISS-{i}.json.gz',dict(analysis=prev))
    r['diagnostics']['venues']['kucoin']['state']='INVALIDATED'
    r['comparison']=ctx.prior(r,tmp_path)
    assert r['comparison']['elapsed_seconds']==10 and r['comparison']['prior_trigger']=='LOST'
    r['provenance']=dict(bars=dict(cache=dict(reused=63,fetched=1,requested_from='t')),
                         confirm=dict(cache=dict(reused=64,fetched=0,requested_from=None)),
                         project=dict(outcome='CACHE_HIT'),release=dict(outcome='REVALIDATED'))
    r['cache_usage']=ctx.reuse(r['provenance'])
    r['personal_review']=personal.assessment(r)
    saved=local.compact(dict(recorded_at=utc(100),analysis=r))
    assert saved['cache_usage']['avoided_calls_lower_bound']==2
    assert saved['cache_usage']['reused_bars']==127
    assert saved['comparison']['prior_trigger']=='LOST'
    assert saved['personal_review']['method']=='personal-v2'


def test_primary_pullback_guard():
    r=sample()
    r['calculations'].pop('liquidity/gate')
    r['diagnostics']['venues']['kucoin']['pullback']=dict(status='RETEST_PENDING')
    assert personal.assessment(r)['preliminary']=='WAIT'
    assert r['scenario_status']=='RESEARCH_BUY'
    assert r['signals'][0]['venue']=='kucoin'


def test_noise_and_history_directory(tmp_path):
    from tools.domain_sources import parse
    from tools.selected import REGISTRY
    now=1800000000
    points=[(now-604800)*1000,now*1000]
    observed=[]
    parse('supply_history',dict(prices=list(zip(points,[100,100])),
          market_caps=list(zip(points,['1000000000','999999999.9999999']))),
          REGISTRY['BTC'],utc(now),lambda *args:observed.append(args[3]),{})
    assert observed[0]['implied_supply_change_pct']=='0'
    assert ctx.prior(sample(),tmp_path)['status']=='NO_PRIOR_MATCH'
