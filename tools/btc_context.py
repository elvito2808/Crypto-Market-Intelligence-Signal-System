"""Descriptive KuCoin Spot context. No signal, score or trading authority."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal as D
from itertools import groupby
from time import time, monotonic
from urllib.error import HTTPError

from tools import indicators as ind, incremental
from tools.kucoin import utc
from tools.market_data import INTERVALS, KuCoin, Query, normalize

HOUR = 3600
WINDOWS = (6, 12, 24, 72, 168, 720, 2160)
# Source interval, aggregation factor. Weekly closes are Monday 00:00 UTC.
FRAMES = {'1m': ('1m',1), '5m': ('5m',1), '15m': ('5m',3), '1h': ('1h',1),
          '4h': ('1h',4), '1d': ('1d',1), '1w': ('1d',7)}
MIN_SIDE = 10


class PagedKuCoin(KuCoin):
    def __init__(self, cache):
        self.cache = cache
        self.shared = 0
        self.shared_at = None

    def rows(self, q, opener):
        # Reuse the largest matching, closed suffix across screen and asset analysis.
        tail = []
        sizes = (2161,169,64) if q.interval=='1h' else (64,) if q.interval in ('5m','1d') else ()
        for size in sizes:
            previous = self.cache.load(q.base, f'USDT-kucoin-{q.interval}-{size}')
            if not previous or previous.get('end')!=q.end:
                continue
            try:
                if not q.end<=ind.stamp(previous['received'])<=q.as_of:
                    continue
                status,_,_ = normalize(previous['rows'],replace(q,start=q.end-size*q.step))
                if status=='OK':
                    tail = [r for r in previous['rows'] if r[0]>=q.start]
                    self.shared = len(tail)
                    self.shared_at = previous["received"]
                    q = replace(q,end=q.end-len(tail)*q.step)
                    break
            except incremental.ERRORS:
                continue
        for start in range(q.start, q.end, self.limit*q.step):
            page = replace(q, start=start, end=min(start+self.limit*q.step, q.end))
            yield from super().rows(page, opener)
        yield from tail


def load(base, frame, count, now, cache, opener):
    """Fetch only missing closed bars. Never save a gapped series as complete."""
    step = INTERVALS[frame]
    end = int(now)//step*step
    q = Query(base, 'USDT', frame, end-count*step, end, int(now))
    meta = dict(pair=base+'-USDT', interval=frame, end=utc(end), requested=count)
    try:
        provider = PagedKuCoin(cache)
        result, usage, save = cache.bars(provider, q, incremental.limited_opener(cache, opener), normalize)
        status, rows, missing = result
        received = utc(time()) if usage['requested_from'] else usage['prior_received_at']
        if provider.shared:
            meta['shared_at'] = provider.shared_at
            if usage['fetched']==provider.shared:
                received = provider.shared_at
        if save:
            key, data = save
            cache.save(base, key, dict(data, received=received))
        # A gap invalidates every window spanning it. Shorter suffixes remain usable.
        if missing:
            rows = [r for r in rows if r['open_at'] > max(missing)]
        meta.update(status=status, received_at=received, reused=usage['reused']+provider.shared,
                    fetched=usage['fetched']-provider.shared, contiguous=len(rows))
        return meta, rows
    except HTTPError as exc:
        meta.update(status='HTTP_'+str(exc.code), retry_at=getattr(exc,'retry_at',None))
    except incremental.AccessDeferred as exc:
        meta.update(status='SKIPPED_ACCESS_DENIED',retry_at=str(exc))
    except incremental.RateLimited as exc:
        meta.update(status='SKIPPED_RATE_LIMIT',retry_at=str(exc))
    except incremental.ERRORS as exc:
        meta.update(status=type(exc).__name__)
    # A failed history request cannot invalidate a verified shorter primary window.
    if frame=='1h':
        prior = cache.load(base,'USDT-kucoin-1h-64')
        try:
            if prior and prior['end']==end and end <= ind.stamp(prior['received']) <= now:
                status,rows,_ = normalize(prior['rows'],replace(q,start=end-64*step))
                if status=='OK':
                    meta.update(history_error=meta['status'],status='MISSING',received_at=prior['received'],
                                reused=64,fetched=0,contiguous=64)
                    return meta,rows
        except incremental.ERRORS:
            pass
    return meta, []


def collect(base, now, cache, opener):
    jobs = [('BTC','1m',64), ('BTC','5m',195), ('BTC','1h',2161), ('BTC','1d',455)]
    if base != 'BTC':
        jobs.extend([(base,'1h',2161),(base,'5m',195),(base,'1m',64)])
    deadline = monotonic()+8

    def bounded(url, timeout):
        left = deadline-monotonic()
        if left <= 0:
            raise TimeoutError
        return opener(url,timeout=min(timeout,left))

    with ThreadPoolExecutor(3) as pool:
        futures = {b+'/'+i:pool.submit(load,b,i,n,now,cache,bounded) for b,i,n in jobs}
        return {key:f.result() for key,f in futures.items()}


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [None]*len(order)
    start = 1
    for _, group in groupby(order, key=values.__getitem__):
        indices = list(group)
        for i in indices:
            result[i] = D(2*start+len(indices)-1)/2
        start += len(indices)
    return result


def fmt(x):
    return None if x is None else str(x)


def beta(pairs):
    n = len(pairs)
    if n < MIN_SIDE:
        return dict(n=n,status='INSUFFICIENT_SAMPLE',value=None)
    x,y = zip(*pairs)
    if min(x)==max(x):
        return dict(n=n,status='ZERO_VARIANCE',value=None)
    mx,my = ind.mean(x),ind.mean(y)
    variance = sum((v-mx)**2 for v in x)
    if not variance:
        return dict(n=n,status='ZERO_VARIANCE',value=None)
    slope = sum((a-mx)*(b-my) for a,b in pairs)/variance
    return dict(n=n,status='OK',value=fmt(slope))


def dependence(btc, asset, end, n):
    result = dict(hours=n,start=utc(end-n*HOUR),end=utc(end),
                  pairs=max(0,min(n,len(btc)-1,len(asset)-1)))
    if result['pairs'] < n:
        return dict(result,status='INCOMPLETE')
    b,a = btc[-n-1:],asset[-n-1:]
    x,y = ind.returns(b)[1:],ind.returns(a)[1:]
    pairs = list(zip(x,y))
    r = ind.corr(x,y)
    rs = ind.corr(ranks(x),ranks(y))
    prior = None
    enough = min(len(btc),len(asset)) >= 2*n+1
    if enough:
        prior = ind.corr(ind.returns(btc[-2*n-1:-n])[1:],ind.returns(asset[-2*n-1:-n])[1:])
    return dict(result,previous_pearson=fmt(prior),previous_pairs=n if enough else 0,
                delta_pearson=fmt(r-prior) if r is not None and prior is not None else None,
                status='OK' if r is not None else 'ZERO_VARIANCE',
                pearson=fmt(r),spearman=fmt(rs),beta=beta(pairs),
                upside=beta([p for p in pairs if p[0]>0]),
                downside=beta([p for p in pairs if p[0]<0]),
                ratio=fmt(a[-1]/b[-1]), relative_pct=fmt(100*(a[-1]*b[0]/(a[0]*b[-1])-1)),
                excess_pp=fmt(100*(a[-1]/a[0]-b[-1]/b[0])))


def adx14(h,l):
    # The common true-range denominator cancels in DX.
    moves = [(a-b,d-c) for a,b,c,d in zip(h[1:],h,l[1:],l)]
    pos = ind.wilder([u if u>max(v,0) else D(0) for u,v in moves],14)
    neg = ind.wilder([v if v>max(u,0) else D(0) for u,v in moves],14)
    dx = [100*abs(u-v)/(u+v) if u+v else D(0) for u,v in zip(pos[13:],neg[13:])]
    return ind.wilder(dx,14)[-1]


def trend(frame, rows, cutoff):
    src,factor = FRAMES[frame]
    step = INTERVALS[src]
    width = factor*step
    anchor = 4*86400 if frame=='1w' else 0
    end = (int(cutoff)-anchor)//width*width+anchor
    start = end-64*width
    window = [r for r in rows if start <= ind.stamp(r['open_at']) < end]
    result = dict(interval=frame,start=utc(start),end=utc(end))
    if len(window)!=64*factor:
        return dict(result,status='INCOMPLETE')
    h,l,c,v = ind.validate(window,step,start,end)
    if factor>1:
        def aggregate(xs, fn):
            return [fn(xs[i:i+factor]) for i in range(0,len(xs),factor)]
        h,l,c,v = aggregate(h,max),aggregate(l,min),c[factor-1::factor],aggregate(v,sum)
    ema = ind.ema(c,20)
    atr = ind.atr(h,l,c)
    slope = ema[-1]-ema[-4]
    direction = ('UP' if c[-1]>ema[-1] and slope>0 else
                 'DOWN' if c[-1]<ema[-1] and slope<0 else 'RANGE')
    move = (c[-1]-c[-21]) * (1 if direction=='UP' else -1)
    strength = 'STRONG' if direction!='RANGE' and move>2*atr[-1] else 'NORMAL'
    baseline = ind.mean([a/p for a,p in zip(atr[-21:-1],c[-21:-1])])
    vol = 'UNKNOWN' if not baseline else 'HIGH' if atr[-1]/c[-1]>D('1.5')*baseline else 'NORMAL'
    volume = ind.mean(v[-21:-1])
    changes = ind.returns(c)[-20:]
    avg = ind.mean(changes)
    realized = ind.mean([(x-avg)**2 for x in changes]).sqrt()
    return dict(result,adx14=fmt(adx14(h,l)),return_volatility20_pct=fmt(realized),
                status='OK',direction=direction,strength=strength,volatility=vol,
                close=fmt(c[-1]),ema20=fmt(ema[-1]),atr14=fmt(atr[-1]),rsi14=fmt(ind.rsi(c)[-1]),
                macd_histogram=fmt(ind.macd(c)[2][-1]),return_pct=fmt(ind.returns(c)[-1]),
                relative_volume=fmt(v[-1]/volume) if volume else None,
                prior_high20=fmt(max(h[-21:-1])),prior_low20=fmt(min(l[-21:-1])))


def regime(frames):
    fast,slow = frames['1h'],frames['4h']
    if any(f['status']!='OK' for f in (fast,slow)):
        return 'UNCERTAIN'
    a,b = fast['direction'],slow['direction']
    if a==b:
        if a=='RANGE':
            return 'RANGE'
        strong = fast['strength']==slow['strength']=='STRONG'
        return ('STRONG_' if strong else '')+('BULLISH' if a=='UP' else 'BEARISH')
    return {('UP','DOWN'):'BULLISH_RECOVERY',('DOWN','UP'):'PULLBACK'}.get((a,b),'UNCERTAIN')


def validate_packets(packets, cutoff):
    """The caller has already checked KuCoin identity for both instruments."""
    sources,valid = {},{}
    for key,(meta,rows) in packets.items():
        item = sources[key] = dict(meta)
        if not rows:
            continue
        symbol,frame = key.split('/')
        step = INTERVALS[frame]
        end = int(cutoff)//step*step
        try:
            if (meta['pair']!=symbol+'-USDT' or meta['interval']!=frame or
                    meta['status'] not in ('OK','MISSING') or meta['end']!=utc(end) or
                    not end <= ind.stamp(meta['received_at']) <= cutoff):
                raise ValueError('BINDING')
            ind.validate(rows,step,end-len(rows)*step,end)
            valid[key] = rows
        except incremental.ERRORS:
            item['status']='INVALID_OR_STALE'
    return sources,valid


def report(base, packets, cutoff):
    from tools import opportunities
    sources,valid=validate_packets(packets,cutoff)
    frames = {f:trend(f,valid.get('BTC/'+src,[]),cutoff) for f,(src,_) in FRAMES.items()}
    hourly_end = int(cutoff)//HOUR*HOUR
    def closes(symbol):
        return [D(r['close']) for r in valid.get(symbol+'/1h',[])]
    x,y = closes('BTC'),closes(base)
    windows = [] if base=='BTC' else [dependence(x,y,hourly_end,n) for n in WINDOWS]
    return dict(version='btc-context-v1',scope='DESCRIPTIVE_ONLY',venue='kucoin',
                benchmark='BTC-USDT',asset=base+'-USDT',as_of=utc(cutoff),
                regime=regime(frames),frames=frames,windows=windows,sources=sources,
                response=opportunities.response(base,valid) if base!='BTC' else None,
                dependency='SELF' if base=='BTC' else 'PAIRED_HOURLY')


def lines(context):
    if not context:
        return []
    if 'frames' not in context:
        return ['زمینهٔ بیت‌کوین کوکوین در دسترس نیست']
    result = ['وضعیت توصیفی بیت‌کوین در کوکوین '+context['regime']+' | UTC '+context['as_of']]
    for key,source in context['sources'].items():
        if source['status']!='OK':
            error = source.get('history_error') or source['status']
            result.append(f"پوشش ناقص {key} | {error} | تعداد پیوسته {source.get('contiguous',0)}")
    for name,item in context['frames'].items():
        if item['status']=='OK':
            result.append(f"{name} تا {item['end']} | جهت {item['direction']}، قدرت {item['strength']}، نوسان {item['volatility']}")
        else:
            result.append(name+' | دادهٔ ناکافی')
    for w in context['windows']:
        if w['status']=='INCOMPLETE':
            result.append(f"{w['hours']} ساعت | {w['pairs']} بازده از پنجرهٔ ناقص")
            continue
        def num(x):
            return 'نامشخص' if x is None else f'{D(x):.4f}'
        result.append(f"{w['hours']} ساعت تا {w['end']} | پیرسون {num(w['pearson'])}، "
                      f"تغییر پیرسون {num(w['delta_pearson'])}، اسپیرمن {num(w['spearman'])}، بتای صعودی {num(w['upside']['value'])} "
                      f"({w['upside']['n']})، نزولی {num(w['downside']['value'])} "
                      f"({w['downside']['n']})، تغییر نسبت به بیت‌کوین {num(w['relative_pct'])}٪")
    if context.get('response'):
        from tools.opportunities import describe
        result.extend(describe(context['response']))
    return result+['این شاخص‌ها توصیفی‌اند و مجوز خرید یا خروج نیستند.']
