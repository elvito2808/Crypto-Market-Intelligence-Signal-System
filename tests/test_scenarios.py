"""Offline diagnostic integration. All prices and event paths are synthetic."""
from decimal import Decimal as D

import pytest

from tools import analyze, current, scenarios as s
from test_current import live
from test_m05_pipeline import at, fixture


def triggered():
    market=fixture()[1]['market_data']
    for source in market['sources']:
        source['candles'][-1].update(open='140',low='139',high='144',close='143',base_volume='120')
    row=market['sources'][0]
    m=current.ind.calculate(market)['sources'][0]['metrics']
    book=dict(observed_at=at(),bid='142.99',ask='143.01',one_base_buy_vwap='143.02',one_base_sell_vwap='142.98')
    report=dict(interval='1h',as_of=at(2),window_end=at(),conflicts=[],
                review=dict(valid_until=at(7202),review_at=at(3600),constraints=[]),
                calculations={'liquidity/kucoin':book,'confirmation/kucoin':{}})
    return report,(row,m),dict(data=dict(priceIncrement='0.01'))


def test_conditional_and_redacted():
    r,series,meta=triggered()
    result=s.evaluate(r,'kucoin',series,meta)
    assert result['state']=='TRIGGERED'
    assert 'breakout' in result['patterns'] and result['risk']['actual_fee'] is None
    assert not {'stop','target','entry','order','quantity'}.intersection(result)
    assert result['statistics']['status']=='INSUFFICIENT_SAMPLE'
    assert 'frequencies' not in result['statistics']
    r['review']['valid_until']=at(1)
    assert s.evaluate(r,'kucoin',series,meta)['state']=='EXPIRED'


@pytest.mark.parametrize('bid,ask,stamp,state',[
    ('149','150',0,'LATE_ENTRY'),('139','140',0,'INVALIDATED'),
    ('142','143',-14,'INSUFFICIENT_EVIDENCE'),('142','143',3,'INSUFFICIENT_EVIDENCE')])
def test_quote_reassessment(bid,ask,stamp,state):
    r,series,meta=triggered()
    r['calculations']['liquidity/kucoin'].update(bid=bid,ask=ask,observed_at=at(stamp))
    assert s.evaluate(r,'kucoin',series,meta)['state']==state


def test_costs_once():
    book=dict(bid='99',ask='101',one_base_buy_vwap='102',one_base_sell_vwap='98')
    costs=s.economics(D(100),D(95),D(110),book)
    first=costs['cases'][0]
    assert D(first['flat_roundtrip_bps'])==400
    assert D(first['net_gain_pct'])==D('5.8')
    assert D(first['net_loss_pct'])==D('8.9')
    assert D(first['break_even_fraction'])==D('8.9')/D('14.7')
    assert all(D(x['flat_roundtrip_bps'])>400 for x in costs['cases'][1:])
    assert s.economics(D(100),D(95),D(102),book)['cases'][0]['costs_erase_gain']
    with pytest.raises(ValueError):
        s.economics(D(100),D(101),D(102),book)


def test_touch_order_and_gap():
    both=dict(open='100',high='108',low='90',close='101')
    assert s.first_touch([both],95,105)==('stop',95,1,True)
    assert s.first_touch([dict(both,open='91')],95,105)[1]==91
    assert s.first_touch([dict(both,low='98')],95,105)[0]=='target'
    assert s.first_touch([dict(both,low='98',high='103')],95,105)[0]=='neither'


@pytest.mark.parametrize('bid,ask',[('142.99','143.01'),('140.19','140.21')])
def test_main_diagnostic(live,monkeypatch,tmp_path,bid,ask):
    original=current.collect
    fetch=current.fetch
    def candles(symbol,**opts):
        frame=opts['interval']
        step=current.INTERVALS[frame]
        market=original(symbol,**opts)
        market.update(interval=frame,window_start=at(-64*step))
        for source in market['sources']:
            for i,bar in enumerate(source['candles']):
                bar.update(open_at=at((i-64)*step),close_at=at((i-63)*step))
                if i==63:
                    bar.update(open='140',low='139',high='144',close='143',base_volume='120')
        return market
    def context(urls):
        records,data=fetch(urls)
        data['sentiment']=dict(status=dict(error_code=0),data=dict(value=50,update_time=at()))
        data['meta_kucoin']['data'].update(priceIncrement='0.01',quoteIncrement='0.01',baseIncrement='0.001',baseMinSize='0.001',baseMaxSize='1000',quoteMinSize='1',quoteMaxSize='100000',minFunds='1')
        data['book_kucoin']['data'].update(bids=[[bid,'5']],asks=[[ask,'5']])
        return records,data
    monkeypatch.setattr(current,'collect',candles)
    monkeypatch.setattr(current,'fetch',context)
    report=analyze.analyze('سولانا')
    if ask=='143.01':
        v=report['diagnostics']['venues']['kucoin']
        assert v['signal_blocker']=='NET_REWARD_BELOW_RISK'
        assert D(v['entry_case']['break_even_fraction'])>D('0.5')
        assert report['scenario_status']=='NO_SIGNAL'
        assert report['personal_review']['preliminary']=='WAIT'
        assert 'NET_REWARD_BELOW_RISK' in current.persian(report)
        return
    assert report['scenario_status']=='RESEARCH_BUY' and report['production_authorized'] is False
    signal,=report['signals']
    assert signal['venue']=='kucoin' and D(signal['stop'])<D(signal['entry'])==D(ask)<D(signal['target'])
    assert signal['scope']=='RESEARCH_ONLY' and 'expires_at' not in signal and signal['review_at']==report['review']['review_at']
    assert 'ورود مرجع' in current.persian(report)
    from tools import recorder
    assert recorder.record(report,tmp_path)['status']=='RECORDED'
    with pytest.raises(ValueError,match='SAFETY'):
        recorder.record(dict(report,production_authorized=True),tmp_path)
    assert report['admission']=='UNAUTHENTICATED'
    assert report['diagnostics']['venues']['kucoin']['state']=='TRIGGERED'
    assert report['calculations']['news/sentiment']['market_index']=='50'
    assert report['diagnostics']['venues']['kucoin']['risk']['owner_case']['assumed_fee_bps_each']==10
    assert report['diagnostics']['venues']['binance']['state']=='INSUFFICIENT_EVIDENCE'
    assert 'TRIGGERED' in current.persian(report)


def test_replay_and_prefix():
    # Periodic synthetic bursts. Compute indicators with the project's causal implementation.
    market=fixture()[1]['market_data']
    market.update(window_start=at(-288*3600))
    market['sources']=market['sources'][:1]
    bars=[]
    for i in range(288):
        close=100+4*(i//8)
        bars.append(dict(open_at=at((i-288)*3600),close_at=at((i-287)*3600),
                         open=str(close),close=str(close),high=str(close+1),low=str(close-1),
                         base_volume='150' if i%8==0 else '20',closed=True))
    market['sources'][0]['candles']=bars
    metrics=current.ind.calculate(market)['sources'][0]['metrics']
    setup=s.scan(bars,metrics,80)
    prefix=dict(market,window_end_exclusive=bars[80]['close_at'],
                sources=[dict(market['sources'][0],candles=bars[:81])])
    first=current.ind.calculate(prefix)['sources'][0]['metrics']
    assert setup==s.scan(bars[:81],first,80) and setup['confirmed']
    book=triggered()[0]['calculations']['liquidity/kucoin']
    out=s.replay(bars,metrics,setup,3600,7200,D('.01'),book)
    assert out['status']=='DESCRIPTIVE_ONLY' and out['sample_count']>=10
    assert sum(out['counts'].values())==out['sample_count']
    assert D(out['hypothetical_net_pct_by_fee_bps']['20']['median'])<D(out['gross_pct']['median'])


def test_finer_paths_and_event_times():
    r,(row,m),meta=triggered()
    fine=fixture()[1]['market_data']
    fine.update(interval='30m')
    pieces=[]
    for bar in row['candles']:
        middle=current.utc(current._time(bar['open_at']).timestamp()+1800)
        pieces.extend([dict(bar,close_at=middle),dict(bar,open_at=middle)])
    fine['sources'][0].update(candles=pieces)
    r['asset']=fine['pair']
    r['review']['valid_until']=at(1802)
    r['calculations']['news/wire']=dict(articles=[dict(published=at(-9000),topics=['legal'],attribution='reported_claim')])
    res=s.evaluate(r,'kucoin',(row,m),meta,None,fine)
    assert res['statistics']['resolution_seconds']==1800
    assert res['events'][0]['next_full_bar_pct'] is not None
    pieces[0]['high']='1000'
    assert s.fine_paths(r,fine,'kucoin',row['candles']) is None


def test_publication_review_and_book_gap():
    r,series,meta=triggered()
    r['calculations']['news/release']=dict(articles=[
        dict(published=at(-9000),topics=['security'],attribution='official_publication')])
    result=s.evaluate(r,'kucoin',series,meta)
    assert result['state']=='WAITING' and 'risk' not in result
    del r['calculations']['news/release']
    r['calculations']['macro/calendar']=dict(within_horizon=[(at(900),'CPI')])
    result=s.evaluate(r,'kucoin',series,meta)
    assert result['expires_at']==at(900)
    assert result['statistics']['status']=='HORIZON_SHORTER_THAN_BAR'
    series[0]['candles'][-1]['closed']=False
    r['source_coverage']=dict(successful=['kucoin'])
    s.attach(r,{'kucoin':series},{'meta_kucoin':meta})
    assert r['diagnostics']['venues']['kucoin']['state']=='INSUFFICIENT_EVIDENCE'


def test_repost_and_update():
    from tools.domain_sources import news_review
    from tools.adaptive import rss,context
    raw=rss(b'<feed><entry><id>one</id><title>Solana network upgrade</title>'
            b'<updated>2026-12-20T11:00:00Z</updated><link href="https://example.org/a"/></entry></feed>')
    items={}
    def include(domain,k,stamp,values,ttl):
        items[domain+'/'+k]=dict(values,provenance=k,observed_at=stamp)
    context('release',raw,'SOL','solana',True,current._time(at()).timestamp(),include)
    items['news/wire']=dict(headlines=[(at(),'Solana update')],links={'Solana update':'https://example.org/a?utm_source=x'},provenance='wire')
    records={'wire':{}}
    news_review(items,records,None)
    assert list(items)==['news/release']
    assert items['news/release']['articles'][0]['time_basis']=='update_only'


def test_event_relevance_and_recency():
    event=dict(kind='discovery_only',topics=['network'],published=at(-1800),relevance='ASSET')
    assert s.review_event(event,at(),'1h')=='BLOCK'
    assert s.review_event(dict(event,relevance='CONTEXT'),at(),'1h')=='REVIEW'
    assert s.review_event(dict(event,published=at(-7200)),at(),'1h')=='REVIEW'
    assert s.review_event(dict(event,topics=['security']),at(),'1h')=='BLOCK'
    r,series,meta=triggered()
    r['calculations']['news/release']=dict(articles=[
        dict(published=at(-9000),topics=['security'],attribution='official_publication')])
    diagnostic=s.evaluate(r,'kucoin',series,meta)
    r['calculations']['confirmation/kucoin']=dict(close='140',ema20='130')
    assert s.research_signal(r,'kucoin',series,meta,diagnostic) is None
    assert diagnostic['signal_blocker']=='EVENT_REVIEW'
