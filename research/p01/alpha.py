"""Offline P01 evaluator A. Synthetic closed candles and single-candidate replay."""
import hashlib
import json
from datetime import datetime, timezone
from decimal import Context, Decimal as D, ROUND_HALF_EVEN, localcontext

_CTX = Context(prec=34, rounding=ROUND_HALF_EVEN)
_ZERO = D(0)
_HOURS = dict(S01=8, S02=12, S03=4, S04=8, S05=6)
_GRID = dict(S01=(20, 15, 30), S02=(50, 45, 55), S03=(10, 5, 15),
             S04=(24, 12, 36), S05=(20, 15, 30))


def _mean(values):
    return sum(values, _ZERO) / len(values)


def _smooth(values, n, ema=False):
    """Emit only seeded values, retaining alignment at the right edge."""
    out = [_mean(values[:n])]
    alpha = D(2) / (n + 1)
    for value in values[n:]:
        if ema:
            out.append(out[-1] + alpha * (value - out[-1]))
        else:
            out.append((out[-1] * (n - 1) + value) / n)
    return out


def _rsi(change, period):
    gains = _smooth([max(_ZERO, x) for x in change], period)
    losses = _smooth([max(_ZERO, -x) for x in change], period)
    return [100 * g / (g + l) if g + l else D(50)
            for g, l in zip(gains[-2:], losses[-2:])]


def _bands(window):
    m = _mean(window)
    sd = _mean([(x - m) ** 2 for x in window]).sqrt()
    u, d = m + 2 * sd, m - 2 * sd
    return sd, u, d, (u - d) / m


def _frame(rows, end, step, cutoff):
    closed = []
    for row in rows:
        if type(row[0]) is not int:
            raise ValueError
        if row[0] <= cutoff:
            if row[0] % step:
                raise ValueError('misaligned closed timestamp')
            closed.append(row)
    # Slicing alone can hide a duplicate at the oldest required end.
    if any(row[0] >= end - 599 * step for row in closed[:-600]):
        raise ValueError('extra timestamp in required window')
    if len(closed) < 600:
        raise ValueError
    h, l, c, volume = [], [], [], []
    for offset, row in enumerate(closed[-600:], -599):
        if row[0] != end + offset * step or not all(isinstance(z, str) for z in row[1:]):
            raise ValueError
        o, high, low, price, v = map(D, row[1:])
        if not all(z.is_finite() for z in (o, high, low, price, v)):
            raise ValueError
        if not (0 < low <= o <= high and low <= price <= high and v >= 0):
            raise ValueError
        h.append(high)
        l.append(low)
        c.append(price)
        volume.append(v)

    tr, positive, negative, change = [], [], [], []
    for i in range(1, len(c)):
        change.append(c[i] - c[i-1])
        tr.append(max(h[i], c[i-1]) - min(l[i], c[i-1]))
        up, down = h[i] - h[i-1], l[i-1] - l[i]
        positive.append(up if up > max(0, down) else _ZERO)
        negative.append(down if down > max(0, up) else _ZERO)
    atr = _smooth(tr, 14)
    dx = []
    for a, p, m in zip(atr, _smooth(positive, 14), _smooth(negative, 14)):
        plus = 100 * p / a if a else _ZERO
        minus = 100 * m / a if a else _ZERO
        dx.append(100 * abs(plus - minus) / (plus + minus) if plus + minus else _ZERO)

    e20, e50 = _smooth(c, 20, True), _smooth(c, 50, True)
    r2, r14 = _rsi(change, 2), _rsi(change, 14)
    bands = [_bands(c[j-20:j]) for j in range(len(c)-121, len(c)+1)]
    sd, u, d, bw = bands[-1]
    base = _mean(volume[-21:-1])
    summary = dict(end=end, c=c[-1], sma5=_mean(c[-5:]), sma20=_mean(c[-20:]),
                   sma200=_mean(c[-200:]), ema20=e20[-1], ema50=e50[-1],
                   atr=atr[-1], rsi2=r2[-1], rsi14=r14[-1], adx=_smooth(dx, 14)[-1],
                   sd=sd, u=u, d=d, bw=bw, rv=volume[-1] / base if base else None,
                   plus_dm=positive[-1], minus_dm=negative[-1])
    return summary, (h, l, c, e20, e50, r2, r14, bands)


def prepare(frames, t):
    if type(t) is not int or t % 1800:
        return None
    with localcontext(_CTX):
        try:
            return {k: _frame(frames[k], t - t % k, k, t) for k in (1800, 3600, 14400)}
        except (ArithmeticError, LookupError, TypeError, ValueError):
            return None


def inspect(state, step):
    return state[step][0].copy() if state else None


def features(state, s, v):
    if not state:
        return None
    with localcontext(_CTX):
        n = _GRID[s][('B', 'L', 'H').index(v)]
        short, hourly, long = (inspect(state, k) for k in (1800, 3600, 14400))
        h, l, c, e20, e50, r2, r14, bands = state[1800][1]
        up = long['c'] > long['ema50']
        trend = hourly['ema20'] > hourly['ema50']
        common = dict(c=c[-1], atr=short['atr'])
        if s == 'S01':
            return dict(**common, up=up, trend=trend, h=max(h[-n-1:-1]),
                        prev=c[-2], hprev=max(h[-n-2:-2]), rv=short['rv'])
        if s == 'S02':
            return dict(**common, up=up, trend=trend, ema=e20[-1], low=min(l[-4:]),
                        touch=any(l[i] <= e20[i] for i in range(-4, -1)),
                        above=all(c[i] >= e50[i] for i in range(-4, -1)),
                        prev=r14[0], rsi=r14[1])
        if s == 'S03':
            return dict(**common, c4=long['c'], ma4=long['sma200'], c1=hourly['c'],
                        ma1=hourly['ema50'], prev=r2[0], rsi=r2[1], ma5=short['sma5'])
        if s == 'S04':
            return dict(**common, down=max(long['c'], long['ema20']) < long['ema50'],
                        c1=hourly['c'], ma1=hourly['ema20'], bwp=bands[-2][3],
                        p=sorted(b[3] for b in bands[:-2])[n-1], prev=c[-2],
                        uprev=bands[-2][1], u=short['u'], bw=short['bw'])
        return dict(**common, range=long['adx'] < 20 and
                    abs(long['ema20'] - long['ema50']) <= long['atr'],
                    adx=hourly['adx'], a=min(l[-n-1:-1]), b=max(h[-n-1:-1]), low=l[-1])


_REQUIRED = {
    'S01': 'up trend c h prev hprev rv atr',
    'S02': 'up trend touch above c ema prev rsi low atr',
    'S03': 'c4 ma4 c1 ma1 prev rsi c ma5 atr',
    'S04': 'down c1 ma1 bwp p prev uprev c u bw atr',
    'S05': 'range adx a b low c atr',
}


def _utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def decide(s, v, x, t, symbol):
    with localcontext(_CTX):
        invalid = dict(status='INSUFFICIENT_DATA', reason='DATA_INVALID')
        if type(t) is not int or t % 1800:
            return invalid
        for key in _REQUIRED[s].split():
            value = (x or {}).get(key)
            if key in ('up', 'trend', 'touch', 'above', 'down', 'range'):
                if type(value) is not bool:
                    return invalid
            elif not isinstance(value, D) or not value.is_finite():
                return invalid
        if x['atr'] <= 0:
            return invalid
        n = _GRID[s][('B', 'L', 'H').index(v)]
        c = x['c']
        if s == 'S01':
            hit = (x['up'] and x['trend'] and c > x['h'] and
                   x['prev'] <= x['hprev'] and x['rv'] >= D('1.5'))
        elif s == 'S02':
            hit = (x['up'] and x['trend'] and x['touch'] and x['above']
                   and c > x['ema'] and x['prev'] <= n < x['rsi'])
        elif s == 'S03':
            hit = (x['c4'] > x['ma4'] and x['c1'] > x['ma1']
                   and x['rsi'] < n <= x['prev'] and c < x['ma5'])
        elif s == 'S04':
            hit = (not x['down'] and x['c1'] > x['ma1'] and x['bwp'] <= x['p']
                   and x['prev'] <= x['uprev'] and c > x['u'] and x['bw'] > x['bwp'])
        else:
            midpoint = (x['a'] + x['b']) / 2
            hit = x['range'] and x['adx'] < 20 and x['low'] < x['a'] < c < midpoint
        if not hit:
            return dict(status='NO_SETUP', reason='CONDITIONS_FALSE')
        stop = (x['low'] - x['atr'] / 4 if s in ('S02', 'S05')
                else c - D('1.5') * x['atr'])
        risk = c - stop
        target = x['ma5'] if s == 'S03' else midpoint if s == 'S05' else c + 2 * risk
        if not 0 < stop < c < target:
            return dict(status='NO_SETUP', reason='LEVEL_GEOMETRY')
        level = dict(S01='h', S02='ema', S04='u', S05='a')
        payload = [s, 'v1.0-rc2', 'KuCoin Spot', symbol, _utc(t), v]
        digest = hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode()).hexdigest()
        return dict(status='SIGNAL', reason='TRIGGERED', entry=c, stop=stop,
                    target=target, risk=risk, invalidate=stop if s == 'S03' else x[level[s]],
                    id=digest, review_at=_utc(t+1800), valid_until=_utc(t+1800),
                    analysis_until=_utc(t+1800+3600*_HOURS[s]))


def simulate(s, signal, t, at, mid, bars, occupied=False):
    """Fixed proxy costs, initial equity 10000. No order or market access."""
    if not signal or signal['status'] != 'SIGNAL':
        return dict(status='NO_POSITION')
    if occupied:
        return dict(status='DUPLICATE')
    if at is None or mid is None or not t <= at < t + 1800 or not mid.is_finite():
        return dict(status='EXPIRED')
    with localcontext(_CTX):
        stop, target = signal['stop'], signal['target']
        pay, receive = D('1.001'), D('.999')
        buy = mid * pay
        if mid <= max(stop, signal['invalidate']) or not stop < buy < target:
            return dict(status='CANCELLED')
        loss = buy * pay - stop * receive * receive
        reward = target * receive * receive - buy * pay
        if reward <= 0 or reward < loss:
            return dict(status='COST')
        notional = min(D(500), 50 * buy / loss)
        qty, fee = notional / buy, notional / 1000
        result = dict(status='UNRESOLVED', buy=buy, qty=qty, fee=fee)
        deadline = at + _HOURS[s] * 3600
        pending = False
        for index, (start, o, h, l, close, ma5) in enumerate(bars):
            if start != t + index * 1800:
                break
            # A delayed fill cannot use a pre-fill open or attribute an
            # ambiguous prior excursion to the holding period.
            if start < at:
                if l <= stop or h >= target:
                    break
                status = None
            elif o <= stop:
                status, ref = 'STOP', o
            elif o >= target:
                status, ref = 'TARGET', target
            elif pending:
                status, ref = 'CLOSE', o
            elif start >= deadline:
                status, ref = 'TIME', o
            elif l <= stop:
                status, ref = 'STOP', stop
            elif h >= target:
                status, ref = 'TARGET', target
            else:
                status = None
            if status is None:
                if s == 'S03' and (not isinstance(ma5, D) or not ma5.is_finite()):
                    break
                pending = s == 'S03' and close > ma5
                continue
            sell = ref * receive
            proceeds = qty * sell
            return dict(result, status=status, exit_at=start, reference=ref, sell=sell,
                        exit_fee=proceeds / 1000, pnl=proceeds * receive - notional - fee)
        return result
