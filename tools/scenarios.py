"""Non-operational Spot diagnostics. Adapted from day-trader-skill, see DAY_TRADER_LICENSE.txt.
No executable prices, sizing, orders or changes to the admission contract.
"""
from collections import Counter
from decimal import Decimal as D, ROUND_FLOOR
from hashlib import sha256
import json

from tools import indicators as ind
from tools.market_data import INTERVALS

BP = D(10000)
ERRORS = (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError, OverflowError)


def tick_size(venue, raw):
    if venue=='kucoin':
        tick=D(raw['data']['priceIncrement'])
    elif venue=='gate':
        precision=int(raw['precision'])
        if not 0<=precision<=30:
            raise ValueError('PRECISION')
        tick=D(1).scaleb(-precision)
    elif venue=='coinbase':
        tick=D(raw['quote_increment'])
    elif venue=='okx':
        tick=D(raw['data'][0]['tickSz'])
    else:
        tick,=[D(f['tickSize']) for f in raw['symbols'][0]['filters'] if f['filterType']=='PRICE_FILTER']
    if not tick.is_finite() or tick<=0:
        raise ValueError('TICK')
    return tick


def scan(rows, metrics, i):
    """Prior highs exclude the decision candle. All slices end at or before i."""
    if i<34:
        raise ValueError('WARMUP')
    recent=rows[i-20:i]
    high=max(D(r['high']) for r in recent)
    close_high=max(D(r['close']) for r in recent)
    bar=rows[i]
    close,prev=D(bar['close']),D(rows[i-1]['close'])
    ema=D(metrics['ema20'][i])
    atr=D(metrics['atr14'][i])
    prior_atr=D(metrics['atr14'][i-1])
    if min(atr,prior_atr)<=0:
        raise ValueError('RANGE')
    rsi=D(metrics['rsi14'][i])
    strength=D(metrics['macd_histogram'][i])
    rising=ema>D(metrics['ema20'][i-3])
    momentum=close>prev and rsi>50 and strength>0
    volume=sum(D(r['base_volume']) for r in recent)
    ratio=20*D(bar['base_volume'])/volume if volume else None
    consolidation=rows[i-5:i]
    top=max(D(r['high']) for r in consolidation)
    bottom=min(D(r['low']) for r in consolidation)
    # Normalize the pole and consolidation by local range rather than equity percentages.
    pole=D(rows[i-6]['close'])-D(rows[i-16]['close'])
    flag=pole>2*prior_atr and top-bottom<pole/2 and bottom>D(rows[i-16]['close'])+pole/2
    reclaim=prev<=D(metrics['ema20'][i-1]) and close>ema
    pullback=rising and prev>ema and D(bar['low'])<=ema<close and close>prev
    failed=D(bar['high'])>high>=close or prev>max(D(r['high']) for r in rows[i-21:i-1])>=close
    bounce=D(metrics['rsi14'][i-1])<30 and close>prev
    flags={'closing_high':close>close_high,'breakout':close>high,'bull_flag':flag,
           'flag_break':flag and close>top,'ema_reclaim':reclaim,'oversold':rsi<30,
           'oversold_bounce':bounce,'trend_continuation':pullback,'weak_trend':not rising or strength<0,
           'failed_break':failed,'range_shock':D(bar['high'])-D(bar['low'])>2*prior_atr}
    setup=next((k for k in ('breakout','flag_break','ema_reclaim','trend_continuation','oversold_bounce')
                if flags[k]),None)
    anchor=high if setup=='breakout' else top if setup=='flag_break' else ema
    return dict(tags=[k for k,v in flags.items() if v],setup=setup,anchor=anchor,atr=atr,
                close=close,volume=ratio,momentum=momentum,rising=rising,
                confirmed=bool(setup and not failed and rising and momentum and ratio and ratio>1),
                regime='expanding' if atr>D(metrics['atr14'][i-5]) else 'stable_or_contracting')


def structure(rows,i,s,entry,tick,spread,bars):
    """Research geometry using venue precision and local volatility."""
    atr=s['atr']
    floor=lambda p:(p/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
    support=min(D(r['low']) for r in rows[i-4:i+1])
    invalidation=max(support,s['anchor'])
    stop=floor(invalidation-max(tick,spread,atr/2))
    resistance=[D(r['high']) for r in rows[i-34:i] if D(r['high'])>entry]
    # Range budget grows with elapsed time, capped by nearest previous overhead supply.
    budget=atr*D(bars).sqrt()
    target=floor(min([entry+budget,*resistance]))
    if not 0<stop<invalidation<entry<target:
        raise ValueError('INVALID_GEOMETRY')
    if entry-stop<=max(tick,spread):
        raise ValueError('STOP_INSIDE_NOISE')
    if entry-stop>budget+atr:
        raise ValueError('STOP_BEYOND_RANGE')
    if target-entry<=max(tick,spread):
        raise ValueError('NO_ROOM_TO_RESISTANCE')
    return stop,target


def friction(book,fee,spread_factor=1,slip_factor=1):
    """Both legs versus mid. VWAP already includes spread, so only add impact beyond top."""
    ask,bid=D(book['ask']),D(book['bid'])
    mid=(ask+bid)/2
    ref=book.get('owner_cost')
    if ref is not None:
        buy,sell=D(ref['buy_vwap']),D(ref['sell_vwap'])
    else:
        buy,sell=D(book['one_base_buy_vwap']),D(book['one_base_sell_vwap'])
    if not 0<sell<=bid<ask<=buy or not 0<=fee<BP:
        raise ValueError('DEPTH')
    half=(ask-bid)*spread_factor/2
    up=(half+(buy-ask)*slip_factor)/mid
    down=(half+(bid-sell)*slip_factor)/mid
    if down>=1:
        raise ValueError('IMPACT')
    return (1+up)*(1+fee/BP),(1-down)*(1-fee/BP)


def economics(entry,stop,target,book):
    if not 0<stop<entry<target:
        raise ValueError('GEOMETRY')
    risk,gain=(entry-stop)/entry,(target-entry)/entry
    cases=[]
    # Transparent sensitivity grid, not a fee schedule or a user's account rate.
    for fee,spread,slip in ((0,1,1),(10,1,1),(20,1,1),(10,2,1),(10,1,2)):
        paid,received=friction(book,D(fee),spread,slip)
        win=(1+gain)*received-paid
        loss=paid-(1-risk)*received
        cases.append(dict(assumed_fee_bps_each=fee,spread_factor=spread,impact_factor=slip,
                          flat_roundtrip_bps=str((paid-received)*BP),net_gain_pct=str(win*100),
                          net_loss_pct=str(loss*100),net_reward_risk=str(win/loss) if win>0 else None,
                          break_even_fraction=str(loss/(loss+win)) if win>0 else None,
                          costs_erase_gain=win<=0))
    return dict(basis='one base displayed depth, percent of reference mid, constant relative exit friction',
                fee_status='HYPOTHETICAL_ONLY',actual_fee=None,execution_verified=False,
                gross_risk_pct=str(100*risk),gross_gain_pct=str(100*gain),
                gross_reward_risk=str(gain/risk),cases=cases)


def first_touch(path,stop,target):
    for elapsed,r in enumerate(path,1):
        o,h,l=map(D,(r['open'],r['high'],r['low']))
        if o<=stop:
            return 'stop',o,elapsed,False
        if o>=target:
            return 'target',target,elapsed,False
        if l<=stop:
            return 'stop',stop,elapsed,h>=target
        if h>=target:
            return 'target',target,elapsed,False
    return 'neither',D(path[-1]['close']),len(path),False


def replay(rows,metrics,now_setup,step,duration,tick,book,fine=None):
    """Descriptive OHLC paths only. No randomly shuffled candles or policy estimation."""
    resolution,paths=fine or (step,rows)
    n=int(duration//resolution)
    by_time={r['open_at']:j for j,r in enumerate(paths)}
    result=dict(method='same venue, setup and ATR regime, non-overlapping forward paths',
                start=rows[0]['open_at'],end=rows[-1]['close_at'],sample_count=0,
                requested_seconds=duration,observed_seconds=n*resolution,resolution_seconds=resolution,simulated=False,
                limitations='Technical subset only. No historical book/news. Present tick and friction are proxies. No forecast.')
    if n<1:
        return dict(result,status='HORIZON_SHORTER_THAN_BAR')
    events=[]
    i=34
    while i<len(rows)-1:
        j=by_time.get(rows[i]['close_at'])
        if j is None or j+n>len(paths):
            i+=1
            continue
        try:
            s=scan(rows,metrics,i)
            if not s['confirmed'] or (s['setup'],s['regime'])!=(now_setup['setup'],now_setup['regime']):
                i+=1
                continue
            # At the decision close only the prefix is visible. No historical spread is imputed.
            entry=s['close']
            stop,target=structure(rows,i,s,entry,tick,D(0),D(n*resolution)/step)
        except ERRORS:
            i+=1
            continue
        outcome,price,delay,both=first_touch(paths[j:j+n],stop,target)
        events.append((outcome,price/entry-1,delay*resolution,both))
        i+=1+(n*resolution+step-1)//step
    count=len(events)
    result.update(sample_count=count,counts=dict(Counter(e[0] for e in events)),
                  ambiguous_stop_first=sum(e[3] for e in events),
                  first_touch_seconds={k:[e[2] for e in events if e[0]==k] for k in ('target','stop')})
    # Ten paths give at least one observation per outer decile. This is a reporting
    # floor, not evidence of independence or predictive calibration.
    if count<10:
        return dict(result,status='INSUFFICIENT_SAMPLE')
    def distribution(values):
        values=sorted(values)
        return {k:str(values[(len(values)-1)*p//100]*100)
                for k,p in [('min',0),('p10',10),('median',50),('p90',90),('max',100)]}
    returns=[e[1] for e in events]
    net={}
    for fee in (0,10,20):
        paid,received=friction(book,D(fee))
        net[str(fee)]=distribution([(1+r)*received-paid for r in returns])
    return dict(result,status='DESCRIPTIVE_ONLY',gross_pct=distribution(returns),
                hypothetical_net_pct_by_fee_bps=net,
                frequencies={k:str(D(result['counts'].get(k,0))/count) for k in ('target','stop','neither')})


def review_event(event, as_of, interval):
    """Classify leads for host review. A price move cannot verify a story."""
    if event['kind'] in ('scheduled', 'active_incident'):
        return 'BLOCK'
    topics = set(event['topics'])
    age = ind.stamp(as_of) - ind.stamp(event['published'])
    event['age_seconds'] = age
    event['recent'] = 0 <= age <= min(86400, INTERVALS[interval])
    if not topics:
        return 'CONTEXT'
    if 'security' in topics or event['kind']=='official_publication':
        return 'BLOCK'
    if event['recent'] and ('economic' in topics or
            (event['relevance'] != 'CONTEXT' and topics & {'legal','regulation','supply','network'})):
        return 'BLOCK'
    return 'REVIEW'


def events(report,rows):
    """Publication time is not necessarily event time. Compare only completed bars."""
    effects=[]
    for ref,x in report['calculations'].items():
        if x.get('within_horizon'):
            effects.append(dict(ref=ref,kind='scheduled',times=x['within_horizon'],material=True))
        if x.get('incident_status') in ('investigating','identified','monitoring'):
            effects.append(dict(ref=ref,kind='active_incident',material=True))
        for item in x.get('articles',[]):
            t=ind.stamp(item['published'])
            update_only=item.get('time_basis')=='update_only'
            j=next((i for i,r in enumerate(rows) if ind.stamp(r['close_at'])>t),len(rows))
            before=after=None
            if j>=2 and not update_only:
                before=D(rows[j-1]['close'])/D(rows[j-2]['close'])-1
            if j+1<len(rows) and not update_only:
                after=D(rows[j+1]['close'])/D(rows[j+1]['open'])-1
            comparison='unknown'
            if before is not None and after is not None:
                if before*after<0:
                    comparison='reversal_after_publication'
                elif abs(before)>abs(after):
                    comparison='larger_move_before_publication'
                elif before*after>0:
                    comparison='continued_after_publication'
            effects.append(dict(ref=ref,comparison=comparison,kind=item['attribution'],published=item['published'],
                relevance=item.get('relevance','UNKNOWN'), corroborated=x.get('corroborated',False),
                locator=item.get('locator'),updated=item.get('updated'),time_basis=item.get('time_basis','publication'),topics=item['topics'],material=bool(item['topics']),
                prior_move_pct=str(100*before) if before is not None else None,
                next_full_bar_pct=str(100*after) if after is not None else None,
                reversal=before*after<0 if before is not None and after is not None else None))
    return effects


def candidates(market,calculated,eligible):
    """Gate one bounded historical extension before the time-sensitive book capture."""
    names=set()
    for row,calc in zip(market['sources'],calculated['sources'],strict=True):
        if calc['status']=='OK' and row['source_id'] in eligible:
            try:
                if scan(row['candles'],calc['metrics'],len(row['candles'])-1)['confirmed']:
                    names.add(row['source_id'])
            except ERRORS:
                continue
    return names


def history_for(report,history,venue,baseline):
    if not history:
        return baseline,None
    row=next((r for r in history['sources'] if r['source_id']==venue),None)
    if not row:
        return baseline,None
    proof=dict(url=row['source_locator'],retrieved_at=row['retrieved_at'],status=row['status'],
               reason=row.get('reason'),used=False)
    if row['status']!='OK':
        return baseline,proof
    try:
        tape=row['candles']
        if (history['pair']!=report['asset'] or history['interval']!=report['interval']
                or history['window_end_exclusive']!=report['window_end']
                or not ind.stamp(report['window_end'])<=ind.stamp(row['retrieved_at'])<=ind.stamp(report['as_of'])
                or len(tape)<=len(baseline) or tape[-len(baseline):]!=baseline):
            raise ValueError('HISTORY_MISMATCH')
        proof.update(used=True,sha256=sha256(json.dumps(tape,sort_keys=True).encode()).hexdigest())
        return tape,proof
    except ERRORS:
        proof.update(used=False,reason='UNVERIFIED_WINDOW')
        return baseline,proof


def fine_paths(report,market,venue,baseline):
    # Refuse misaligned tapes even on the same symbol. Require matching aggregate OHLC.
    if not market or market['pair']!=report['asset']:
        return None
    small=INTERVALS[market['interval']]
    step=INTERVALS[report['interval']]
    if small>=step or step%small:
        return None
    row=next((x for x in market['sources'] if x['source_id']==venue and x['status']=='OK'),None)
    if not row:
        return None
    bars=row['candles']
    end=ind.stamp(market['window_end_exclusive'])
    if not end<=ind.stamp(row['retrieved_at'])<=ind.stamp(report['as_of']):
        return None
    ind.validate(bars,small,ind.stamp(market['window_start']),end)
    indices={b['open_at']:i for i,b in enumerate(bars)}
    matched=0
    for bar in baseline:
        pos=indices.get(bar['open_at'])
        if pos is None:
            continue
        chunk=bars[pos:pos+step//small]
        if len(chunk)!=step//small:
            continue
        if (D(chunk[0]['open'])!=D(bar['open']) or D(chunk[-1]['close'])!=D(bar['close'])
                or max(D(x['high']) for x in chunk)!=D(bar['high'])
                or min(D(x['low']) for x in chunk)!=D(bar['low'])):
            return None
        matched+=1
    return (small,bars) if matched else None


def pullback(rows, book, atr, failed):
    """Last closed breakout in five bars, support retention and later live retest."""
    for i in range(len(rows)-1,max(19,len(rows)-6),-1):
        level=max(D(b['high']) for b in rows[i-20:i])
        if D(rows[i]['close'])<=level:
            continue
        later=rows[i+1:]
        lost=any(D(b['close'])<=level for b in later)
        result=dict(level=str(level),closed_since=len(later),status='LOST' if lost else 'NO_BOOK')
        if book:
            mid=(D(book['bid'])+D(book['ask']))/2
            distance=(mid-level)/atr
            result.update(distance_atr=str(distance),retreat_atr=str((D(rows[i]['close'])-mid)/atr))
            result['status']=('LOST' if lost or distance<=0 else
                              'RETEST_PENDING' if distance<=D('0.1') and not later else
                              'HELD' if later else 'NEW')
        if failed:
            result['status']='FAILED_BREAK'
        return result
    return dict(status='FAILED_BREAK' if failed else 'NONE')


def evaluate(report,venue,series,metadata,history=None,secondary=None):
    row,metrics=series
    rows=row['candles']
    step=INTERVALS[report['interval']]
    now=ind.stamp(report['as_of'])
    end=ind.stamp(report['window_end'])
    ind.validate(rows,step,end-len(rows)*step,end)
    i=len(rows)-1
    s=scan(rows,metrics,i)
    review=report['review']
    until=review['valid_until']
    book=report['calculations'].get('liquidity/'+venue)
    timeline=events(report,rows)
    risks=list(review['constraints'])
    for event in timeline:
        event['impact'] = review_event(event, report['as_of'], report['interval'])
    if any(e['impact']=='BLOCK' for e in timeline):
        risks.append('EVENT_REVIEW')
    if 'range_shock' in s['tags']:
        risks.append('RANGE_SHOCK')
    result=dict(evidence=['technical/'+venue]+[k for k in ('confirmation/'+venue,'liquidity/'+venue,
                'regime/'+venue) if k in report['calculations']],patterns=s['tags'],setup=s['setup'],
                momentum=s['momentum'],rising=s['rising'],volume_multiple=str(s['volume']) if s['volume'] else None,
                expires_at=until,review_at=review['review_at'],risks=risks,events=timeline,
                invalidation='از دست رفتن ساختار بازپس‌گرفته، شکست کاذب، تغییر رژیم یا افت عمق نیازمند بازبینی است',
                required='بسته‌شدن معتبر، مشارکت حجم بالاتر از میانگین، روند و مومنتوم همسو، عمق تازه و مقیاس مکمل',
                exit_check='WITHHELD',statistics=dict(status='NO_ELIGIBLE_SETUP'))
    def state(code,reason):
        return dict(result,state=code,reason=reason)
    result['pullback']=pullback(rows,book,s['atr'],'failed_break' in s['tags'])
    if until and ind.stamp(until)<=now:
        return state('EXPIRED','افق ارزیابی سپری شده است')
    if 'failed_break' in s['tags']:
        return state('INVALIDATED','قیمت نتوانست شکست سقف قبلی را در پایان کندل حفظ کند')
    if report['conflicts'] or not until or 'confirmation/'+venue not in report['calculations']:
        return state('INSUFFICIENT_EVIDENCE','تعارض شواهد یا نبود افق و تأیید مکمل همین بازار')
    if not s['confirmed']:
        prior=scan(rows,metrics,i-1)
        if prior['confirmed'] and s['close']<=prior['anchor']:
            return state('INVALIDATED','حرکت قبلی سطح مرجع را از دست داده است')
        if prior['confirmed'] and now-end+step>=ind.stamp(until)-now:
            return state('EXPIRED','حرکت قبلی قدیمی‌تر از پنجره بررسی جاری است')
        return state('WAITING','شرط زودهنگام یا فاقد تأیید روند، حجم یا مومنتوم')
    if not book or not 0<=now-ind.stamp(book['observed_at'])<=15:
        return state('INSUFFICIENT_EVIDENCE','دفتر سفارش تازه همین بازار موجود نیست')
    ask,bid=D(book['ask']),D(book['bid'])
    mid=(ask+bid)/2
    spread=ask-bid
    if not 0<bid<ask or spread>=s['atr']:
        return state('INSUFFICIENT_EVIDENCE','شکاف نامعتبر یا هم‌اندازه دامنه معمول است')
    result['distance_atr']=str((mid-s['anchor'])/s['atr'])
    if mid<=s['anchor']:
        return state('INVALIDATED','مظنه تازه به زیر ساختار تأییدشده برگشته است')
    if mid-s['anchor']>s['atr']:
        return state('LATE_ENTRY','فاصله مظنه تا ساختار اولیه از یک دامنه معمول فراتر رفته است')
    if 'owner_cost' in book:
        if book['owner_cost']['status']!='ESTIMATED':
            return state('INSUFFICIENT_EVIDENCE','عمق یا مشخصات بازار برای محاسبه ۵۰۰ تتر کافی نیست')
    elif any(k not in book for k in ('one_base_buy_vwap','one_base_sell_vwap')):
        return state('INSUFFICIENT_EVIDENCE','عمق نمایشی برای مقایسه دوطرفه یک واحد پایه کافی نیست')
    if any(e['kind']=='active_incident' or (e['kind']=='official_publication' and
            'security' in e.get('topics',[])) for e in timeline):
        return state('WAITING','رخداد شبکه یا اطلاعیه امنیتی رسمی نیازمند بررسی مجدد است')
    scheduled=[ind.stamp(t) for e in timeline if e['kind']=='scheduled' for t,_ in e['times']
               if now<ind.stamp(t)<ind.stamp(until)]
    if scheduled:
        from tools.kucoin import utc
        result['expires_at']=until=utc(min(scheduled))
    duration=ind.stamp(until)-now
    try:
        tick=tick_size(venue,metadata)
    except ERRORS:
        return state('INSUFFICIENT_EVIDENCE','دقت قیمت بازار احراز نشده است')
    try:
        stop,target=structure(rows,i,s,mid,tick,spread,D(str(duration))/step)
    except ValueError as exc:
        result['exit_check']=str(exc)
        return state('INVALIDATED','فضای هدف یا فاصله ابطال با دامنه، شکاف و گام قیمت سازگار نیست')
    result['exit_check']='CONSISTENT_HYPOTHESIS_ONLY'
    result['geometry_basis']='reclaimed structure, volatility buffer, overhead resistance and venue price step'
    result['reference']='current same-venue midpoint, re-evaluated at each request'
    result['quote_at']=book['observed_at']
    result['risk']=economics(mid,stop,target,book)
    if 'owner_cost' in book:
        risk=result['risk']
        risk.update(basis='500 USDT KuCoin displayed depth, percent of reference mid',
                    fee_status='OWNER_DECLARED_WITH_SENSITIVITY',rate_source='OWNER_DECLARED',owner_case=risk['cases'][1])
    if any(c['costs_erase_gain'] for c in result['risk']['cases']):
        risks.append('COST_SENSITIVE')
    if duration<step:
        fine=None
        for market in (history,secondary):
            try:
                fine=fine_paths(report,market,venue,rows)
            except ERRORS:
                continue
            if fine and fine[0]<=duration:
                break
        result['statistics']=replay(rows,metrics,s,step,duration,tick,book,fine)
        if fine and fine[0]<=duration:
            result['statistics']['fine_source']=dict(interval=market['interval'],pair=market['pair'],
                venue=venue,start=market['window_start'],end=market['window_end_exclusive'],
                sha256=sha256(json.dumps(fine[1],sort_keys=True).encode()).hexdigest())
    else:
        tape,proof=history_for(report,history,venue,rows)
        replay_metrics=metrics
        if proof and proof['used']:
            try:
                # The exact overlapping tail was checked above. Validate all additional bars too.
                ind.validate(tape,step,end-len(tape)*step,end)
                subset=dict(history,sources=[r for r in history['sources'] if r['source_id']==venue])
                replay_metrics=ind.calculate(subset)['sources'][0]['metrics']
                if not replay_metrics:
                    raise ValueError('METRICS')
            except ERRORS:
                tape,replay_metrics=rows,metrics
                proof.update(used=False,reason='INVALID_HISTORY')
        result['statistics']=replay(tape,replay_metrics,s,step,duration,tick,book)
        result['statistics']['extension']=proof
    return state('TRIGGERED','شرط فنی در کندل بسته دیده شد، هزینه واقعی و مجوز اجرا تأیید نشده است')


def research_signal(report, venue, series, metadata, diagnostic):
    """Price observations for discretionary review only. No account or order access."""
    from tools.kucoin import utc
    facts=report['calculations']
    book=facts.get('liquidity/'+venue)
    confirm=facts.get('confirmation/'+venue)
    until=diagnostic.get('expires_at')
    def reject(code):
        diagnostic['signal_blocker']=code
        return None

    for failed,code in [(not book,'NO_VALID_BOOK'),(not confirm,'NO_CONFIRMATION'),
                        (not until,'NO_HORIZON'),(report['conflicts'],'CONFLICT'),
                        (diagnostic.get('error'),'DIAGNOSTIC_ERROR')]:
        if failed:
            return reject(code)
    now=ind.stamp(report['as_of'])
    quote=ind.stamp(book['observed_at'])
    review_at=min(ind.stamp(until), ind.stamp(report['review']['review_at']))
    if report.get('provenance',{}).get('cmc_supply',{}).get('excluded')=='CMC_ID':
        return reject('CMC_ID_CONFLICT')
    if report.get('stage_errors',{}).keys() & {'news','context_plan','synthesis'}:
        return reject('STAGE_FAILURE')
    if not 0<=now-quote<=15:
        return reject('QUOTE_TIME')
    if now>=review_at:
        return reject('REVIEW_DUE')
    if 'EVENT_REVIEW' in diagnostic['risks']:
        return reject('EVENT_REVIEW')
    bid,ask=D(book['bid']),D(book['ask'])
    tick=tick_size(venue,metadata)
    rows,metrics=series
    i=len(rows['candles'])-1
    bars=rows['candles']
    s=scan(bars,metrics,i)
    if not 0<bid<ask or ask-bid>=s['atr'] or bid%tick or ask%tick:
        return reject('BOOK_OR_TICK')
    if 'owner_cost' in book:
        if book['owner_cost']['status']!='ESTIMATED':
            return reject('OWNER_COST_UNKNOWN')
    elif not all(k in book for k in ('one_base_buy_vwap','one_base_sell_vwap')):
        return reject('INSUFFICIENT_DEPTH')
    if diagnostic['state']=='TRIGGERED' and D(confirm['close'])>D(confirm['ema20']):
        duration=D(str(ind.stamp(until)-now))/INTERVALS[report['interval']]
        stop,target=structure(bars,i,s,ask,tick,ask-bid,duration)
        costs=economics((bid+ask)/2,stop,target,book)
        diagnostic['entry_case']=costs['cases'][1]
        if stop>=bid or target<=ask:
            return reject('INVALID_LEVELS')
        if any(c['costs_erase_gain'] for c in costs['cases']):
            return reject('COST_SENSITIVE')
        if D(diagnostic['entry_case']['break_even_fraction']) > D('0.5'):
            return reject('NET_REWARD_BELOW_RISK')
        levels=dict(side='BUY',entry=str(ask),stop=str(stop),target=str(target),basis=s['setup'],
                    net_gain_pct_10bps=costs['cases'][1]['net_gain_pct'])
    else:
        support=min(D(r['low']) for r in bars[-21:-1])
        diagnostic['buy_check']='CONFIRMATION_BELOW_OR_AT_EMA' if diagnostic['state']=='TRIGGERED' else diagnostic['state']
        checks={'SUPPORT':s['close']<support and bid<support,
                'TREND':s['close']<D(metrics['ema20'][i]),
                'CONFIRMATION':D(confirm['close'])<D(confirm['ema20']),
                'RSI':D(metrics['rsi14'][i])<50, 'MACD':D(metrics['macd_histogram'][i])<0,
                'VOLUME':s['volume'] and s['volume']>1}
        diagnostic['exit_missing']=[k for k,ok in checks.items() if not ok]
        if diagnostic['exit_missing']:
            return reject('BUY_OR_EXIT_NOT_CONFIRMED')
        levels=dict(side='EXIT',exit=str(bid),basis='CLOSE_BELOW_PRIOR_20_LOW',
                    broken_support=str(support),existing_holding_only=True)
    identity='/'.join((report['asset'],venue,report['interval'],report['window_end'],levels['side']))
    return dict(levels,venue=venue,unit='USDT',quote_at=book['observed_at'],review_at=utc(review_at),analysis_until=until,
                signal_id=identity,evidence=diagnostic['evidence'],scope='RESEARCH_ONLY')


def decision(report, now):
    """Delivery never cancels a captured signal. Label a due review and dated quote."""
    diagnostics=report.get('diagnostics',{})
    valid=diagnostics.pop('candidates',report.get('signals',[]))
    for signal in valid:
        signal['review_due']=now>=ind.stamp(signal['review_at'])
        signal['quote_is_reference']=True
    sides={s['side'] for s in valid}
    if len(sides)>1:
        report['signal_reason']='CONFLICTING_SIDES'
    elif report.get('conflicts'):
        report['signal_reason']='CONFLICT'
    elif report.get('admission')!='UNAUTHENTICATED':
        report['signal_reason']='ADMISSION'
    if len(sides)!=1 or report.get('conflicts') or report.get('admission')!='UNAUTHENTICATED':
        valid=[]
    report['signals']=valid
    report['scenario_status']='RESEARCH_'+valid[0]['side'] if valid else 'NO_SIGNAL'
    if diagnostics:
        diagnostics['scenario_status']=report['scenario_status']


def attach(report,series,data,history=None,secondary=None):
    diagnostics={}
    for venue in report['source_coverage']['successful']:
        try:
            diagnostics[venue]=evaluate(report,venue,series[venue],data.get('meta_'+venue),history,secondary)
        except ERRORS as exc:
            diagnostics[venue]=dict(state='INSUFFICIENT_EVIDENCE',reason='کیفیت داده برای تشخیص کافی نیست',
                                    error=type(exc).__name__)
    candidates=[]
    for venue, diagnostic in diagnostics.items():
        try:
            signal=research_signal(report,venue,series[venue],data.get('meta_'+venue),diagnostic)
            if signal:
                diagnostic['candidate_side']=signal['side']
                candidates.append(signal)
        except ERRORS as exc:
            diagnostic['signal_error']=type(exc).__name__
    report['diagnostics']=dict(candidates=candidates,scope='SPOT_RESEARCH_ONLY',scenario_status='NO_SIGNAL',
        production_authorized=False,venues=diagnostics,conflicting_states=len({v['state'] for v in diagnostics.values()})>1,
        limitations='No account fees, orders, capital sizing or guaranteed losses. Publication is not causation.')
    return report


def render(report):
    diagnostics=report.get('diagnostics',{})
    lines=[]
    patterns=dict(closing_high='سقف پایانی دوره',breakout='شکست سقف',bull_flag='پرچم صعودی',
                  flag_break='شکست پرچم',ema_reclaim='بازپس‌گیری میانگین',oversold='اشباع فروش',
                  oversold_bounce='بازگشت از اشباع فروش',trend_continuation='ادامه روند',
                  weak_trend='ضعف روند',failed_break='شکست ناموفق',range_shock='جهش دامنه')
    effects={}
    for venue,v in diagnostics.get('venues',{}).items():
        lines.append(f"[technical/{venue}] {v['state']} — {v['reason']}")
        blocker=v.get('signal_blocker') or v.get('signal_error')
        if blocker:
            lines.append('علت توقف این بازار — '+blocker)
            if v.get('exit_missing'):
                lines.append('خرید — '+v['buy_check']+' | شروط ناقص خروج — '+', '.join(v['exit_missing']))
        if v.get('entry_case',{}).get('break_even_fraction'):
            lines.append(f"نرخ برد لازم برای سربه‌سر در فرض دو نتیجه — {100*D(v['entry_case']['break_even_fraction']):.2f}٪")
        if v.get('pullback'):
            lines.append('پایداری شکست — '+v['pullback']['status'])
        if v.get('patterns'):
            lines.append('الگوها — '+'، '.join(patterns.get(k,k) for k in v['patterns']))
        for event in v.get('events',[]):
            effect=event.get('comparison','unknown')
            if effect!='unknown':
                effects.setdefault(event['ref'],set()).add(effect)
        if v.get('risk'):
            risk=v['risk']
            lines.append(f"ریسک فرضی {D(risk['gross_risk_pct']):.3g}٪، نسبت ناخالص {D(risk['gross_reward_risk']):.3g}")
            for case in risk['cases']:
                if case['spread_factor']==case['impact_factor']==1:
                    label='اعلامی مالک' if case==risk.get('owner_case') else 'فرضی'
                    lines.append(f"کارمزد {label} هر طرف {case['assumed_fee_bps_each']} واحد پایه، هزینه رفت‌وبرگشت "
                                 f"{D(case['flat_roundtrip_bps']):.4g} واحد پایه، بازده خالص فرضی هدف {D(case['net_gain_pct']):.3g}٪")
            if 'COST_SENSITIVE' in v['risks']:
                lines.append('در برخی فرض‌ها هزینه تمام بازده بالقوه را از بین می‌برد.')
            if 'owner_case' in risk:
                case=risk['owner_case']
                lines.append('مبنای کوکوین ۵۰۰ تتر با نرخ اعلامی مالک است. نسبت خالص '+
                             (str(round(D(case['net_reward_risk']),3)) if case['net_reward_risk'] else 'فاقد بازده مثبت'))
            lines.append('لغزش از عمق لحظه‌ای برآورد شده است. زیان واقعی می‌تواند از برآورد فراتر برود.')
        stats=v.get('statistics',{})
        if stats.get('status')=='DESCRIPTIVE_ONLY':
            counts=stats['counts']
            lines.append(f"بازپخش توصیفی {stats['sample_count']} مسیر از {stats['start']} تا {stats['end']}، "
                         f"هدف {counts.get('target',0)}، زیان فرضی {counts.get('stop',0)}، "
                         f"بدون برخورد {counts.get('neither',0)}. فراوانی تاریخی احتمال موفقیت آینده نیست.")
        elif stats.get('status')=='INSUFFICIENT_SAMPLE':
            lines.append(f"فقط {stats['sample_count']} مسیر مشابه، برای درصد قابل گزارش کافی نیست.")
        elif stats.get('status')=='HORIZON_SHORTER_THAN_BAR':
            lines.append('افق از یک کندل کوتاه‌تر است و ترتیب حرکت قابل بازپخش نیست.')
        elif stats.get('status')=='NO_ELIGIBLE_SETUP':
            lines.append('شرایط لازم برای برآورد ریسک و بازپخش آماری فراهم نشد.')
    descriptions={'reversal_after_publication':'جهت حرکت بعد از انتشار برگشت',
                  'larger_move_before_publication':'حرکت پیشین بزرگ‌تر بود و انعکاس قبلی محتمل است',
                  'continued_after_publication':'حرکت قبلی ادامه یافت'}
    for ref,observed in effects.items():
        note=descriptions[next(iter(observed))] if len(observed)==1 else 'واکنش‌ها پیرامون زمان انتشار همسو نبودند'
        lines.append(f'[{ref}] {note}. تقدم زمانی به تنهایی علیت را نشان نمی‌دهد.')
    if diagnostics:
        lines.append('وضعیت‌ها صرفاً تشخیصی‌اند. مشاهده شرط فنی مجوز معامله نیست.')
    if diagnostics.get('conflicting_states'):
        lines.append('وضعیت سناریو بین بازارها متفاوت است. تأیید مشترک نداریم.')
    return lines
