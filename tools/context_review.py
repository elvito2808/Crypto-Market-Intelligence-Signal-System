"""Single instrument context. Comparisons are diagnostics, never substituted quotes."""
from decimal import Decimal as D
from datetime import datetime
import zlib
from tools.market_data import INTERVALS


def supply_floor(asset, interval):
    # Percentage points over the observed 5–9 day snapshot, not annual issuance.
    floor = {'BTC': '0.02', 'ETH': '0.05'}.get(asset.split('-')[0], '0.1')
    return D(floor) * (2 if INTERVALS.get(interval,3600) < 14400 else 1)


def derivatives(rows, facts):
    price = facts.get('technical/kucoin', {})
    funding = {D(x['funding_fraction']).compare(0) for x in rows.values()
               if x.get('funding_fraction') is not None}
    oi = {D(x['oi_change_pct']).compare(0) for x in rows.values()
          if x.get('oi_change_pct') is not None}
    if not funding or not oi:
        return 'UNDETERMINED','نرخ تأمین مالی یا تغییر قرارداد باز در دسترس نیست'
    if len(oi)>1 or len(funding)>1 or -1 in oi:
        return 'MIXED','اختلاف داده‌ها یا کاهش قرارداد باز، جهت خالص نامشخص'
    if not price or oi=={0}:
        return 'UNDETERMINED','تأیید قیمت کوکوین یا رشد موقعیت باز در دسترس نیست'
    move = D(price['close']).compare(D(price['previous']))
    if move and funding == {move}:
        return ('BULLISH' if move>0 else 'BEARISH'), 'رشد موقعیت باز، حرکت قیمت و علامت تأمین مالی همسو، بازه‌های منابع ممکن است متفاوت باشند'
    return 'MIXED','رشد موقعیت باز بدون توافق قیمت و تأمین مالی، ریسک اهرمی'


def headlines(report):
    facts=report.get('calculations',{})
    index=facts.get('news/sentiment',{}).get('market_index')
    sentiment='UNDETERMINED' if index is None else (
        'BULLISH' if D(index)>50 else 'BEARISH' if D(index)<50 else 'NEUTRAL')
    feeds=('search_news','wire','secondary','release','project_updates','news')
    missing=next((d.get('unavailable',{}) for d in report.get('domains',[]) if d['domain']=='news'),{})
    used=[k for k in feeds if 'news/'+k in facts]
    empty=[k for k in feeds if missing.get(k)=='NO_RECENT_MATCH']
    failed=[k for k in feeds if k in missing and k not in empty]
    broad=any(k in used+empty for k in ('search_news','secondary','wire','news'))
    coverage=('PARTIAL' if failed else 'AVAILABLE') if broad else 'LIMITED'
    material=any(facts['news/'+k].get('material_event') for k in used)
    return dict(market_sentiment=sentiment,coverage=coverage,feeds=used,no_recent_match=empty,
                unavailable=failed,material=material,asset_direction='UNDETERMINED',
                confidence_effect='REDUCED' if material or not broad or failed else 'NO_EXTRA_PENALTY')


def seconds(a,b):
    return (datetime.fromisoformat(a)-datetime.fromisoformat(b)).total_seconds()


def quotes(report):
    facts=report.get('calculations',{})
    primary=facts.get('liquidity/kucoin')
    result={'primary':'kucoin','comparisons':{},'status':'NO_PRIMARY'}
    if not primary:
        return result
    result['status']='UNCONFIRMED'
    mid=lambda q:(D(q['ask'])+D(q['bid']))/2
    for key,q in facts.items():
        if not key.startswith('liquidity/') or key=='liquidity/kucoin':
            continue
        skew=abs(seconds(q['observed_at'],primary['observed_at']))
        row=result['comparisons'][key.split('/')[1]]=dict(skew_seconds=skew)
        if skew>5:
            row['status']='NOT_SYNCHRONOUS'
            continue
        gap=(mid(q)/mid(primary)-1)*10000
        cost=primary.get('owner_cost',{}).get('break_even_move_pct')
        threshold=D(cost)*100 if cost else D(20)
        row.update(gap_bps=str(gap),threshold_bps=str(threshold),
                   status='DIVERGENT' if abs(gap)>threshold else 'ALIGNED')
        if result['status']!='DIVERGENT':
            result['status']=row['status']
    return result


def reuse(provenance):
    bars={k:r['cache'] for k,r in provenance.items() if isinstance(r.get('cache'),dict)
          and 'reused' in r['cache']}
    hits=[k for k,r in provenance.items() if r.get('outcome')=='CACHE_HIT']
    full=[k for k,c in bars.items() if c['reused'] and c.get('requested_from') is None and not c.get('fetched')]
    return dict(reused_bars=sum(c['reused'] for c in bars.values()),
                fetched_bars=sum(c.get('fetched',0) for c in bars.values()),
                full_windows=full,snapshots=hits,avoided_calls_lower_bound=len(full)+len(hits),
                revalidated=[k for k,r in provenance.items() if r.get('outcome')=='REVALIDATED'],
                rate_limited=[k for k,r in provenance.items() if r.get('outcome')=='SKIPPED_RATE_LIMIT'
                              or r.get('reason')=='SKIPPED_RATE_LIMIT'])


def compare(report, previous):
    result=dict(analysis_id=previous['analysis_id'],as_of=previous['as_of'],
                elapsed_seconds=seconds(report['as_of'],previous['as_of']),
                previous_status=previous.get('scenario_status'),previous_method=previous.get('personal_review',{}).get('method','legacy'))
    def state(r):
        return r.get('diagnostics',{}).get('venues',{}).get('kucoin',{}).get('state')
    result.update(previous_setup=state(previous),current_setup=state(report))
    if state(previous)=='TRIGGERED':
        result['prior_trigger']='LOST' if state(report)=='INVALIDATED' else (
            'STILL_TRIGGERED' if state(report)=='TRIGGERED' else 'UNCONFIRMED')
    for key,field in [('technical/kucoin','close'),('liquidity/kucoin','ask')]:
        old=previous.get('calculations',{}).get(key,{}).get(field)
        new=report.get('calculations',{}).get(key,{}).get(field)
        if old and new and D(old)>0:
            result[field+'_change_pct']=str(100*(D(new)/D(old)-1))
    return result


def prior(report,path):
    from tools.recorder import read
    latest=None
    skipped=0
    for file in path.glob('CMISS-*.json.gz'):
        try:
            row=read(file)['analysis']
            if (row['asset']==report['asset'] and row['interval']==report['interval']
                    and row.get('admission')=='UNAUTHENTICATED'
                    and seconds(report['as_of'],row['as_of'])>0
                    and (not latest or seconds(row['as_of'],latest['as_of'])>0)):
                latest=row
        except (ValueError,OSError,EOFError,KeyError,TypeError,AttributeError,zlib.error):
            skipped+=1
    result=compare(report,latest) if latest else dict(status='NO_PRIOR_MATCH')
    result['unreadable_records']=skipped
    return result
