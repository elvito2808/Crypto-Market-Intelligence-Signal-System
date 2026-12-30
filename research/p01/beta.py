"""Independent offline P01 reference B. No external data or order interface."""
from datetime import datetime, timezone
from decimal import Context, Decimal as D, ROUND_HALF_EVEN, localcontext
import hashlib
import json

_ARITH = Context(prec=34, rounding=ROUND_HALF_EVEN)
_PERIOD = 1800
_HOURS = dict(S01=8, S02=12, S03=4, S04=8, S05=6)
_GRID = dict(S01=(15, 20, 30), S02=(45, 50, 55), S03=(5, 10, 15),
             S04=(12, 24, 36), S05=(15, 20, 30))


def _mean(values):
    return sum(values) / len(values)


def _smooth(series, n, exponential=False):
    """Emit only defined observations. Last element always denotes frame end."""
    out = [_mean(series[:n])]
    weight = D(2) / (n + 1)
    for value in series[n:]:
        old = out[-1]
        if exponential:
            out.append(old + weight * (value - old))
        else:
            out.append((old * (n - 1) + value) / n)
    return out


def _ratio(x, y, default=0):
    return 100 * x / y if y else D(default)


def _bands(window):
    center = _mean(window)
    spread = (sum((x - center) ** 2 for x in window) / 20).sqrt()
    top, bottom = center + 2 * spread, center - 2 * spread
    return spread, top, bottom, (top - bottom) / center


def _frame(rows, step, t):
    latest = t // step * step
    eligible = []
    for r in rows:
        stamp = r[0]
        if type(stamp) is not int:
            raise ValueError('invalid timestamp type')
        if stamp <= t:
            if stamp % step != 0:
                raise ValueError('misaligned closed timestamp')
            eligible.append(r)
    # Count the entire closed interval before truncating prehistory.
    first = latest - 599 * step
    if sum(r[0] >= first for r in eligible) != 600:
        raise ValueError('incomplete or duplicated window')
    selected = eligible[-600:]
    if len(selected) != 600:
        raise ValueError
    parsed = []
    for expected, row in zip(range(latest - 599 * step, latest + step, step), selected):
        if type(row[0]) is not int or row[0] != expected:
            raise ValueError
        if not all(isinstance(z, str) for z in row[1:]):
            raise ValueError
        o, h, low, c, v = nums = tuple(map(D, row[1:]))
        if (not all(z.is_finite() for z in nums) or v < 0
                or not (0 < low <= o <= h and low <= c <= h)):
            raise ValueError
        parsed.append(nums)

    _, highs, lows, closes, volumes = zip(*parsed)
    tr, positive, negative, gain, loss = [], [], [], [], []
    for i in range(1, 600):
        old = closes[i - 1]
        tr.append(max(highs[i], old) - min(lows[i], old))
        up, down = highs[i] - highs[i - 1], lows[i - 1] - lows[i]
        positive.append(up if up > max(0, down) else D(0))
        negative.append(down if down > max(0, up) else D(0))
        gain.append(max(D(0), closes[i] - old))
        loss.append(max(D(0), old - closes[i]))

    ranges = _smooth(tr, 14)
    dx = []
    for p, m, a in zip(_smooth(positive, 14), _smooth(negative, 14), ranges):
        plus, minus = _ratio(p, a), _ratio(m, a)
        dx.append(_ratio(abs(plus - minus), plus + minus))
    rsi = {}
    for n in (2, 14):
        rsi[n] = [_ratio(g, g + l, 50)
                  for g, l in zip(_smooth(gain, n)[-2:], _smooth(loss, n)[-2:])]
    fast, slow = (_smooth(closes, n, True) for n in (20, 50))
    bands = [_bands(closes[i-20:i]) for i in range(479, 601)]
    sd, u, d, bw = bands[-1]
    normal = _mean(volumes[-21:-1])
    summary = dict(end=latest, c=closes[-1], sma5=_mean(closes[-5:]),
                   sma20=_mean(closes[-20:]), sma200=_mean(closes[-200:]),
                   ema20=fast[-1], ema50=slow[-1], atr=ranges[-1],
                   rsi2=rsi[2][-1], rsi14=rsi[14][-1], adx=_smooth(dx, 14)[-1],
                   sd=sd, u=u, d=d, bw=bw, rv=volumes[-1] / normal if normal else None,
                   plus_dm=positive[-1], minus_dm=negative[-1])
    return summary, highs, lows, closes, fast, slow, rsi, bands


def prepare(frames, t):
    if type(t) is not int or t % _PERIOD:
        return None
    with localcontext(_ARITH):
        try:
            return {k: _frame(frames[k], k, t) for k in (1800, 3600, 14400)}
        except (ArithmeticError, ValueError, TypeError, LookupError):
            return None


def inspect(state, step):
    return state[step][0].copy() if state and step in state else None


def features(state, s, v):
    if not state or s not in _GRID or v not in ('L', 'B', 'H'):
        return None
    with localcontext(_ARITH):
        n = _GRID[s]['LBH'.index(v)]
        cur, high, low, close, fast, slow, rsi, bands = state[_PERIOD]
        hour, four = inspect(state, 3600), inspect(state, 14400)
        x = dict(c=cur['c'], atr=cur['atr'])
        if s in ('S01', 'S02'):
            x.update(up=four['c'] > four['ema50'], trend=hour['ema20'] > hour['ema50'])
        if s == 'S01':
            x.update(h=max(high[-n-1:-1]), prev=close[-2],
                     hprev=max(high[-n-2:-2]), rv=cur['rv'])
        elif s == 'S02':
            x.update(touch=any(low[i] <= fast[i] for i in range(-4, -1)),
                     above=all(close[i] >= slow[i] for i in range(-4, -1)),
                     ema=fast[-1], prev=rsi[14][0], rsi=rsi[14][1], low=min(low[-4:]))
        elif s == 'S03':
            x.update(c4=four['c'], ma4=four['sma200'], c1=hour['c'], ma1=hour['ema50'],
                     prev=rsi[2][0], rsi=rsi[2][1], ma5=cur['sma5'])
        elif s == 'S04':
            x.update(down=max(four['c'], four['ema20']) < four['ema50'],
                     c1=hour['c'], ma1=hour['ema20'], bwp=bands[-2][3],
                     p=sorted(b[3] for b in bands[:-2])[n-1], prev=close[-2],
                     uprev=bands[-2][1], u=cur['u'], bw=cur['bw'])
        else:
            x.update(range=(four['adx'] < 20 and
                            abs(four['ema20'] - four['ema50']) <= four['atr']),
                     adx=hour['adx'], a=min(low[-n-1:-1]), b=max(high[-n-1:-1]),
                     low=low[-1])
        return x


def _utc(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _trigger(s, n, x):
    """Unpack every clause before evaluation so missing inputs take priority."""
    c = x['c']
    if s == 'S01':
        return all((x['up'], x['trend'], c > x['h'], x['prev'] <= x['hprev'],
                    x['rv'] >= D('1.5'))), x['h']
    if s == 'S02':
        return all((x['up'], x['trend'], x['touch'], x['above'], c > x['ema'],
                    x['prev'] <= n, x['rsi'] > n)), x['ema']
    if s == 'S03':
        return all((x['c4'] > x['ma4'], x['c1'] > x['ma1'], x['prev'] >= n,
                    x['rsi'] < n, c < x['ma5'])), None
    if s == 'S04':
        return all((not x['down'], x['c1'] > x['ma1'], x['bwp'] <= x['p'],
                    x['prev'] <= x['uprev'], c > x['u'], x['bw'] > x['bwp'])), x['u']
    return all((x['range'], x['adx'] < 20, x['low'] < x['a'], c > x['a'],
                c < (x['a'] + x['b']) / 2)), x['a']


def decide(s, v, x, t, symbol):
    invalid = dict(status='INSUFFICIENT_DATA', reason='DATA_INVALID')
    if not x or v not in ('L', 'B', 'H') or type(t) is not int or t % _PERIOD:
        return invalid
    with localcontext(_ARITH):
        try:
            if x['atr'] <= 0 or any(z is None or isinstance(z, D) and not z.is_finite()
                                   for z in x.values()):
                return invalid
            c, atr = x['c'], x['atr']
            hit, line = _trigger(s, _GRID[s]['LBH'.index(v)], x)
            if s in ('S02', 'S05'):
                stop = x['low'] - atr / 4
            else:
                stop = c - D('1.5') * atr
            if not hit:
                return dict(status='NO_SETUP', reason='CONDITIONS_FALSE')
            risk = c - stop
            if s == 'S03':
                target, line = x['ma5'], stop
            elif s == 'S05':
                target = (x['a'] + x['b']) / 2
            else:
                target = c + 2 * risk
            if stop <= 0 or risk <= 0 or target <= c:
                return dict(status='NO_SETUP', reason='LEVEL_GEOMETRY')
            key = [s, 'v1.0-rc2', 'KuCoin Spot', symbol, _utc(t), v]
            digest = hashlib.sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()
            review = _utc(t + _PERIOD)
            return dict(status='SIGNAL', reason='TRIGGERED', entry=c, stop=stop,
                        target=target, risk=risk, invalidate=line, id=digest,
                        review_at=review, valid_until=review,
                        analysis_until=_utc(t + _PERIOD + 3600 * _HOURS[s]))
        except (ArithmeticError, KeyError, TypeError, ValueError, OSError):
            return invalid


def simulate(s, signal, t, at, mid, bars, occupied=False):
    """Single synthetic position. The caller supplies reference mids and completed bars."""
    if not signal or signal['status'] != 'SIGNAL':
        return dict(status='NO_POSITION')
    if occupied:
        return dict(status='DUPLICATE')
    if at is None or mid is None or not mid.is_finite() or not t <= at < t + _PERIOD:
        return dict(status='EXPIRED')
    with localcontext(_ARITH):
        stop, target = signal['stop'], signal['target']
        premium, discount = D('1.001'), D('.999')
        buy = mid * premium
        if mid <= max(stop, signal['invalidate']) or mid >= target or not stop < buy < target:
            return dict(status='CANCELLED')
        loss = buy * premium - stop * discount * discount
        gain = target * discount * discount - buy * premium
        if gain <= 0 or gain < loss:
            return dict(status='COST')
        notional = min(D(500), 50 * buy / loss)
        qty, fee = notional / buy, notional / 1000
        result = dict(status='UNRESOLVED', buy=buy, qty=qty, fee=fee)
        deadline = at + _HOURS[s] * 3600
        pending = False
        for i, (start, o, h, low, c, avg) in enumerate(bars):
            if start != t + i * _PERIOD:
                break
            if start >= at and o <= stop:
                event, price = 'STOP', o
            elif start >= at and o >= target:
                event, price = 'TARGET', target
            elif pending:
                event, price = 'CLOSE', o
            elif start >= deadline:
                event, price = 'TIME', o
            elif start < at and (low <= stop or h >= target):
                # Full-bar extrema cannot establish which side of a delayed fill was hit.
                break
            elif low <= stop:
                event, price = 'STOP', stop
            elif h >= target:
                event, price = 'TARGET', target
            else:
                if s == 'S03':
                    if avg is None or not avg.is_finite():
                        break
                    pending = c > avg
                continue
            sell = price * discount
            proceeds = qty * sell
            exit_fee = proceeds / 1000
            result.update(status=event, exit_at=start, reference=price, sell=sell,
                          exit_fee=exit_fee, pnl=proceeds - exit_fee - notional - fee)
            break
        return result
