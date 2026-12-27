"""BTC-07..11. Exploratory KuCoin Spot comparisons, isolated from trade rules."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from time import time
from uuid import uuid4

from tools import indicators as ind, incremental, recorder, selected, spot_cost
from tools.kucoin import utc
from tools.market_data import INTERVALS

SYMBOLS = 'https://api.kucoin.com/api/v2/symbols'
TICKERS = 'https://api.kucoin.com/api/v1/market/allTickers'
ALTS = tuple(k for k in selected.REGISTRY if k!='BTC')
LAGS = {'1m':(1,), '5m':(5,15,30,60,120,240), '1h':(60,120,240)}
MIN_PAIRS = 40


def number(x):
    return None if x is None else str(x)


def lag_table(x,y,frame):
    """Same BTC sample across delays. Compare BTC leading the asset and reverse."""
    step = INTERVALS[frame]//60
    offsets = (0,)+LAGS[frame]
    n = min(len(x),len(y))-1-max(offsets)//step
    result = dict(frame=frame,pairs=max(0,n),status='INCOMPLETE',rows=[])
    if n < MIN_PAIRS:
        return result
    length = n+max(offsets)//step
    a,b = [ind.returns(series[-length-1:])[1:] for series in (x,y)]
    for minutes in offsets:
        k = minutes//step
        r = ind.corr(a[:n],b[k:k+n])
        reverse = ind.corr(b[:n],a[k:k+n])
        result['rows'].append(dict(minutes=minutes,btc_leads=number(r),asset_leads=number(reverse)))
    result['status']='OK' if all(row['btc_leads'] is not None and row['asset_leads'] is not None
                                 for row in result['rows']) else 'ZERO_VARIANCE'
    return result


def residual(x,y):
    # Estimate on 72 closed returns preceding the observation, never on the event.
    if min(len(x),len(y))<74:
        return dict(status='INCOMPLETE')
    a,b = [ind.returns(series[-74:])[1:] for series in (x,y)]
    u,v = a[:-1],b[:-1]
    mx,my = ind.mean(u),ind.mean(v)
    den = sum((p-mx)**2 for p in u)
    if min(u)==max(u) or not den:
        return dict(status='ZERO_VARIANCE')
    beta = sum((p-mx)*(q-my) for p,q in zip(u,v))/den
    alpha = my-beta*mx
    expected = alpha+beta*a[-1]
    diff = b[-1]-expected
    sigma = (sum((q-alpha-beta*p)**2 for p,q in zip(u,v))/70).sqrt()
    if sigma < D('1e-18'):
        sigma = None
    return dict(status='OK',training_pairs=72,alpha_pct=str(alpha),beta=str(beta),
                btc_pct=str(a[-1]),asset_pct=str(b[-1]),fitted_pct=str(expected),
                residual_pp=str(diff),standardized=number(diff/sigma if sigma else None),
                lagging_rally=a[-1]>0 and expected>0 and diff<0)


def response(base, valid):
    def prices(symbol,frame):
        return [D(r['close']) for r in valid.get(symbol+'/'+frame,[])]
    curves = []
    for frame in LAGS:
        # Keep the asset route and full screen comparable for the same cutoff.
        limit={'1h':169,'5m':195,'1m':64}[frame]
        x,y = prices('BTC',frame)[-limit:],prices(base,frame)[-limit:]
        curves.append(lag_table(x,y,frame))
    gap=residual(prices('BTC','1h'),prices(base,'1h'))
    if gap.get('lagging_rally'):
        rows=valid[base+'/1h']
        avg=ind.mean([D(r['base_volume']) for r in rows[-21:-1]])
        a,b=prices(base,'1h'),prices('BTC','1h')
        improving=a[-1]*b[-4]>a[-4]*b[-1]
        rising=a[-1]>ind.ema(a[-64:],20)[-1]
        gap['participation']=('UNKNOWN' if avg<=0 else
            'SUPPORTED' if rising and improving and D(rows[-1]['base_volume'])>avg else
            'WEAK' if not rising and not improving else 'MIXED')
    return dict(lags=curves,residual=gap)


def active_symbols(payload):
    if not isinstance(payload,dict) or payload.get('code')!='200000' or not isinstance(payload.get('data'),list):
        return set()
    rows = [r for r in payload['data'] if isinstance(r,dict) and isinstance(r.get('symbol'),str)]
    counts = Counter(r['symbol'] for r in rows)
    return {r['baseCurrency'] for r in rows if isinstance(r.get('baseCurrency'),str)
            and r['baseCurrency'] in selected.REGISTRY and r.get('quoteCurrency')=='USDT'
            and r['symbol']==r['baseCurrency']+'-USDT' and counts[r['symbol']]==1
            and r.get('enableTrading') is True}


def costs(payload, cutoff):
    data = payload.get('data') if isinstance(payload,dict) else None
    if not isinstance(data,dict) or payload.get('code')!='200000' or not isinstance(data.get('ticker'),list):
        return {},None
    stamp = data.get('time')
    if type(stamp)!=int or not 0<=cutoff-stamp/1000<=15:
        return {},None
    rows = [r for r in data['ticker'] if isinstance(r,dict) and isinstance(r.get('symbol'),str)]
    counts = Counter(r['symbol'] for r in rows)
    out={}
    for row in rows:
        symbol = row['symbol']
        base = symbol.removesuffix('-USDT')
        if base not in ALTS or symbol!=base+'-USDT' or counts[symbol]!=1:
            continue
        try:
            bid,ask = ind.number(row['buy']),ind.number(row['sell'])
            if 0<bid<=ask:
                out[base]=100*(ask*(1+spot_cost.BUY_FEE)/(bid*(1-spot_cost.SELL_FEE))-1)
        except incremental.ERRORS:
            continue
    return out,utc(stamp/1000)


def metrics(rows, btc, cost):
    from tools.btc_context import beta
    prices = [D(r['close']) for r in rows]
    volumes = [D(r['base_volume']) for r in rows]
    avg = ind.mean(volumes[-21:-1])
    quote = [r.get('quote_turnover') for r in rows[-48:]]
    turnover = [sum(map(D,chunk)) if None not in chunk else None for chunk in (quote[:24],quote[24:])]
    ret = ind.returns(prices)[1:]
    daily = 100*(prices[-1]/prices[-25]-1)
    item = dict(change_1h=str(ret[-1]),change_24h=str(daily),
                above_ema=prices[-1]>ind.ema(prices,20)[-1],
                volume_multiple=number(volumes[-1]/avg if avg else None),
                breakout=prices[-1]>max(D(r['high']) for r in rows[-21:-1]),
                turnover_usdt=number(turnover[1]),previous_turnover_usdt=number(turnover[0]),
                break_even_pct=number(cost))
    if btc:
        x = ind.returns(btc)[1:]
        n = min(len(x),len(ret),168)
        ratio = (prices[-1]*btc[-25])/(prices[-25]*btc[-1])
        item.update(relative_24h_pct=str(100*(ratio-1)),outperform=ratio>1,
                    downside=beta([(a,b) for a,b in zip(x[-n:],ret[-n:]) if a<0]),
                    beta_window=n)
    return item


def breadth(items):
    def stat(key):
        known=[i[key] for i in values if i.get(key) is not None]
        count=sum(known)
        return dict(count=count,valid=len(known),pct=number(100*D(count)/len(known) if known else None))
    values = [dict(i,positive=D(i['change_24h'])>0,
                  high_volume=D(i['volume_multiple'])>1 if i['volume_multiple'] else None) for i in items.values()]
    return {k:stat(k) for k in ('positive','above_ema','high_volume','outperform','breakout')}


def rotation(items, btc):
    # Matched turnover cohort over two complete days, never a market-cap dominance claim.
    cohort={k:v for k,v in items.items() if v['turnover_usdt'] and v['previous_turnover_usdt']}
    out=dict(status='INSUFFICIENT_DATA',cohort=sorted(cohort))
    if not btc or not btc['turnover_usdt'] or not btc['previous_turnover_usdt'] or 'ETH' not in cohort:
        return out
    def share(field):
        total=sum(D(i[field]) for i in cohort.values())+D(btc[field])
        return 100*D(btc[field])/total if total else None
    old,new=share('previous_turnover_usdt'),share('turnover_usdt')
    if old is None or new is None:
        return out
    eth=D(cohort['ETH']['relative_24h_pct'])
    out.update(previous_btc_share_pct=str(old),btc_share_pct=str(new),change_pp=str(new-old),
               eth_btc_pct=str(eth))
    if len(cohort)*3 < 2*len(ALTS):
        return out
    votes=sum(i['outperform'] for i in cohort.values())
    out['outperforming']=votes
    out['status']=('ALT_PARTICIPATION' if new<old and eth>0 and votes*2>len(cohort) else
                   'BTC_CONCENTRATION' if new>old and eth<0 and votes*2<len(cohort) else 'MIXED')
    return out


def ranking(items):
    """Ordinal comparison only. One cohort and identical windows across all axes."""
    vectors={}
    for base,row in items.items():
        required=('relative_24h_pct','volume_multiple','turnover_usdt','break_even_pct')
        missing=[k for k in required if row.get(k) is None]
        if row.get('turnover_usdt') is not None and D(row['turnover_usdt'])<=0:
            missing.append('no_turnover')
        if row.get('beta_window')!=168 or row.get('downside',{}).get('status')!='OK':
            missing.append('downside_168h')
        if missing:
            row['unranked']=missing
            continue
        # Heavy selling volume should not lift a candidate's rank.
        signed_volume=D(row['volume_multiple'])*D(row['change_1h']).compare(0)
        vectors[base]=(int(row['above_ema']),D(row['relative_24h_pct']),signed_volume,
                       D(row['turnover_usdt']),-D(row['break_even_pct']),-D(row['downside']['value']))
    if len(vectors)<2:
        return []
    # Average within-cohort ranks, ties receive equal credit.
    from tools.btc_context import ranks
    totals={base:D(0) for base in vectors}
    axes=('trend','relative_return','signed_volume','turnover','cost','downside')
    for axis,column in zip(axes,zip(*vectors.values()),strict=True):
        for base,value in zip(vectors,ranks(column)):
            totals[base]+=value
            items[base].setdefault('axis_ranks',{})[axis]=str(len(vectors)+1-value)
    order=sorted(totals,key=lambda k:(-totals[k],k))
    return [dict(asset=k,rank=1+sum(s>totals[k] for s in totals.values()),
                 mean_rank=str(len(order)+1-totals[k]/6)) for k in order]


def screen(packets, active, ticker, cutoff):
    from tools.btc_context import validate_packets
    sources,valid=validate_packets(packets,cutoff)
    valid={k:v for k,v in valid.items() if k.split('/')[0] in active}
    quotes,quote_at=costs(ticker,cutoff)
    btc_rows=valid.get('BTC/1h',[])
    benchmark=[D(r['close']) for r in btc_rows] if len(btc_rows)>=49 else []
    btc=metrics(btc_rows,[],None) if benchmark else None
    items,missing={},{}
    for base in ALTS:
        rows=valid.get(base+'/1h',[])
        if base not in active or len(rows)<49:
            missing[base]='INACTIVE_OR_UNVERIFIED' if base not in active else 'INCOMPLETE_HOURLY'
            continue
        item=metrics(rows,benchmark,quotes.get(base))
        item['response']=response(base,valid)
        items[base]=item
    from tools.btc_risk import shocks
    for item in items.values():
        down=item.get('downside',{})
        if item.get('beta_window')==168 and down.get('status')=='OK':
            item['btc_stress']=shocks(D(down['value']))
    counts=breadth(items)
    order=ranking(items)
    return dict(version='kucoin-screen-v1',cost_model=dict(buy=str(spot_cost.BUY_FEE),
                sell=str(spot_cost.SELL_FEE),slippage_included=False),analysis_id='SCREEN-'+uuid4().hex[:12],
                scope='REVIEW_ONLY',venue='kucoin',market='SPOT',quote='USDT',
                scenario_status='NO_SIGNAL',production_authorized=False,
                admission='UNAUTHENTICATED',as_of=utc(cutoff),
                hour_end=utc(int(cutoff)//3600*3600),quote_at=quote_at,
                coverage=dict(eligible=len(ALTS),usable=len(items),ranked=len(order),missing=missing),
                btc=btc,breadth=counts,rotation=rotation(items,btc),ranking=order,
                assets=items,sources=sources)


def run():
    import os
    from tools import current, btc_context
    cache=incremental.Cache('BTC')
    token=incremental.active.set(cache)
    try:
        records,data=current.fetch({'ku_symbols':SYMBOLS})
        active=active_symbols(data.get('ku_symbols') or {})
        opener=current.build_opener(current.NoRedirect).open
        packets={}
        with ThreadPoolExecutor(3) as pool:
            for frame,count in [('1h',169),('5m',195),('1m',64)]:
                now=time()
                jobs={b+'/'+frame:pool.submit(btc_context.load,b,frame,count,now,cache,opener)
                      for b in selected.REGISTRY if b in active}
                for key,job in jobs.items():
                    try:
                        packets[key]=job.result()
                    except current.ERRORS as exc:
                        packets[key]=(dict(status=type(exc).__name__),[])
        ticks,values=current.fetch({'ku_tickers':TICKERS}) if active else ({},{})
        records.update(ticks)
        cutoff=time()
        if active and not 0<=cutoff-ind.stamp(records['ku_symbols']['received_at'])<=300:
            active=set()
            records['ku_symbols']['excluded']='STALE'
        out=screen(packets,active,values.get('ku_tickers') or {},cutoff)
        out['provenance']=recorder.evidence(records)
        out['cache_errors']=dict(cache.errors)
        if os.getenv('CMISS_JOURNAL','1')!='0':
            try:
                path=recorder.location(incremental.data_root(),os.getenv('CMISS_SPLIT','development'))
                recorder.write(path/(out['analysis_id']+'.json.gz'),
                               dict(commit=recorder.revision(),screen=out))
                out['journal']=dict(status='RECORDED')
            except current.ERRORS as exc:
                out['journal']=dict(status='NOT_RECORDED',reason=type(exc).__name__)
        return out
    finally:
        incremental.active.reset(token)


def describe(response):
    out=[]
    residual=response['residual']
    if residual['status']=='OK':
        out.append(f"بازده باقیماندهٔ آخرین ساعت {D(residual['residual_pp']):.4f} واحد درصد")
    else:
        out.append('دادهٔ کافی برای بررسی عقب‌ماندگی وجود ندارد')
    if residual.get('lagging_rally'):
        out.append('عقب‌ماندگی در رشد بیت‌کوین، وضعیت مشارکت '+residual['participation'])
    for curve in response['lags']:
        if curve['status']!='OK':
            out.append(f"پوشش ناکافی یا واریانس صفر برای {curve['frame']}")
            continue
        text='، '.join(f"{r['minutes']} دقیقه {D(r['btc_leads']):.3f}" for r in curve['rows'])
        out.append(f"همبستگی با پیش‌افتادن بیت‌کوین در {curve['frame']} با {curve['pairs']} جفت | "+text)
    return out


def persian(report):
    c=report['coverage']
    out=[f"غربالگری نقدی کوکوین، فقط برای بررسی | {report['analysis_id']} | {report['as_of']}",
         f"پوشش {c['usable']} از {c['eligible']} آلت‌کوین و {c['ranked']} مورد قابل رتبه‌بندی"]
    for k,label in [('positive','رشد روزانه'),('above_ema','بالای میانگین ساعتی'),
                    ('high_volume','حجم بالا'),('outperform','قوی‌تر از بیت‌کوین'),('breakout','شکست سقف')]:
        v=report['breadth'][k]
        out.append(f"{label} {v['count']} از {v['valid']}")
    rotation=report['rotation']
    labels={'INSUFFICIENT_DATA':'دادهٔ ناکافی','BTC_CONCENTRATION':'تمرکز بر بیت‌کوین',
            'ALT_PARTICIPATION':'افزایش مشارکت آلت‌کوین‌ها','MIXED':'مختلط'}
    out.append('الگوی گردش معاملات '+labels[rotation['status']])
    if 'change_pp' in rotation:
        out.append(f"تغییر سهم بیت‌کوین از گردش فهرست {D(rotation['change_pp']):.3f} واحد درصد | تغییر ETH/BTC {D(rotation['eth_btc_pct']):.3f}٪")
    for row in report['ranking']:
        asset=row['asset']
        item=report['assets'][asset]
        out.append(f"{row['rank']}. {asset} | تغییر نسبت به بیت‌کوین {D(item['relative_24h_pct']):.3f}٪")
        out.append(f"بتای نزولی {D(item['downside']['value']):.3f} | حرکت سربه‌سر بدون لغزش {D(item['break_even_pct']):.3f}٪")
        out.extend(describe(item['response']))
    excluded=[base for base,item in report['assets'].items() if item.get('unranked')]
    if excluded:
        out.append('خارج از رتبه‌بندی به علت دادهٔ ناقص '+', '.join(excluded))
    if not report['ranking']:
        out.append('دادهٔ هم‌زمان برای رتبه‌بندی کافی نیست')
    if c['missing']:
        out.append('فاقد دادهٔ معتبر '+', '.join(c['missing']))
    if report.get('journal'):
        out.append('ثبت محلی '+report['journal']['status'])
    return '\n'.join(out+['هیچ سیگنالی صادر نشده است. رابطهٔ تاریخی تضمین‌کنندهٔ حرکت بعدی نیست.'])
