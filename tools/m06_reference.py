"""Independent formulae for the frozen numerical comparisons. No network."""
import json
from decimal import Decimal as D, localcontext, Context
from itertools import groupby
from statistics import mean, pstdev

from tools import indicators, m05_validation as capture
from tools.m04_contract import _time
from tools.m05_domains import hypothesis, require, sweep
from tools.m06_history import GRIDS, grid, metrics


def weighted(xs, n, alpha):
    """Expand all geometric weights directly, including the seed."""
    decay = 1-alpha
    out = [None]*min(n-1,len(xs))
    for end in range(n, len(xs)+1):
        tail = reversed(xs[n:end])
        out.append(mean(xs[:n])*decay**(end-n) +
                   alpha*sum(x*decay**i for i,x in enumerate(tail)))
    return out


def changes(xs):
    return [None]+[100*(b-a)/a if a else None for a,b in zip(xs,xs[1:])]


def reference(bars):
    prices, volumes = ([D(b[k]) for b in bars] for k in ('close','base_volume'))
    diff = [b-a for a,b in zip(prices,prices[1:])]
    total = weighted([abs(x) for x in diff],14,D(1)/14)
    signed = weighted(diff,14,D(1)/14)
    rsi = [None]+[None if a is None else D(50) if not a else 50*(1+b/a)
                  for a,b in zip(total,signed)]
    ranges = []
    for i,b in enumerate(bars):
        points = [D(b['high']), D(b['low'])]+prices[max(0,i-1):i]
        ranges.append(max(points)-min(points))
    fast, slow, ema = (weighted(prices,n,D(2)/(n+1)) for n in (12,26,20))
    line = [a-b if b is not None else None for a,b in zip(fast,slow)]
    signal = [None]*min(len(line),25)+weighted(line[25:],9,D('0.2'))
    hist = [a-b if b is not None else None for a,b in zip(line,signal)]
    returns = changes(prices)
    windows = [prices[i-20:i] for i in range(1,len(prices)+1)]
    mid, upper, lower, vol = [], [], [], []
    for i,w in enumerate(windows):
        ready = i >= 19
        mid.append(mean(w) if ready else None)
        upper.append(mean(w)+2*pstdev(w) if ready else None)
        lower.append(mean(w)-2*pstdev(w) if ready else None)
        vol.append(pstdev(returns[i-19:i+1]) if i >= 20 else None)
    return dict(sma20=mid, bb_middle20=mid, bb_upper20=upper, bb_lower20=lower,
                ema20=ema, atr14=weighted(ranges,14,D(1)/14), rsi14=rsi, macd=line,
                macd_signal=signal, macd_histogram=hist, price_change_pct=returns,
                volume_change_pct=changes(volumes), return_volatility20_pct=vol)


def compare(expected, actual, tol=D('1e-25')):
    worst = None
    nulls = 0
    for i,(a,b) in enumerate(zip(expected,actual,strict=True)):
        require((a is None)==(b is None), 'MASK')
        if a is None:
            nulls += 1
            continue
        error = abs(a-D(b))
        require(error <= tol*max(1,abs(a)), 'DIFFERENCE')
        if worst is None or error >= worst['difference']:
            worst = dict(index=i, expected=a, actual=b, difference=error)
    return dict(length=len(expected), nulls=nulls, worst=worst)


def pearson(x,y):
    n = len(x)
    cross = n*sum(a*b for a,b in zip(x,y,strict=True))-sum(x)*sum(y)
    def ss(v):
        return n*sum(a*a for a in v)-sum(v)**2
    den = (ss(x)*ss(y)).sqrt()
    return cross/den if den else None


def economics():
    facts = capture.load(capture.ROOT, 'facts')
    book = capture.depth(facts['latest_book'], facts['ticker_fees'], _time(capture.CUTOFF))
    vwap, impact = sweep([['100','1'],['103','2']], D(3), 1)
    scenario = hypothesis(('bullish',D(139),D(4),''), tuple(map(D,['139.1','139','1','0.1','0.1'])),
                          '2026-12-20T12:05:00Z', [], 'kucoin')
    # Hand cash flows in quote units: debit 139.4782, proceeds 146.8058 or 134.8058.
    expected = dict(ask_vwap='60.15',bid_vwap='60.14',spread='0.01',buy_impact_pct='0',
                    sell_impact_pct='0',assumed_public_taker_pct='0.1',stressed_round_trip_usdt='0.15029',
                    vwap='102',impact='2',trigger_price='139.1',stop='135.1',target='147.1',
                    risk_per_base='4.6724',reward_per_base='7.3276',cost_per_base='0.6724')
    actual = scenario | book | dict(vwap=vwap, impact=impact)
    return {k:compare([D(v)],[actual[k]],D(0)) for k,v in expected.items()}


def validate():
    results = {}
    with localcontext(Context(prec=70)):
        for interval in GRIDS:
            streams = {}
            for base in ('SOL','BTC'):
                _, bars = grid(base,interval)
                streams[base] = bars
                for present, chunk in groupby(bars, key=bool):
                    if not present:
                        continue
                    rows = list(chunk)
                    expected = reference(rows)
                    actual = metrics(rows,interval,base)
                    require(expected.keys()==actual.keys(), 'METRICS')
                    name = base+interval+'@'+rows[0]['open_at']
                    results[name] = {k:compare(v,actual[k]) for k,v in expected.items()}
            x,y = streams.values()
            pairs = [(a,b,c,d) for a,b,c,d in zip(x,x[1:],y,y[1:]) if all((a,b,c,d))]
            require(all(a['open_at']==c['open_at'] and b['open_at']==d['open_at']
                        for a,b,c,d in pairs), 'ALIGNMENT')
            left,right = zip(*[(changes([D(a['close']),D(b['close'])])[1],
                                changes([D(c['close']),D(d['close'])])[1]) for a,b,c,d in pairs])
            expected = [pearson(left[:i],right[:i]) for i in range(1,len(left)+1)]
            with localcontext(Context(prec=34)):
                actual = [indicators.corr(left[:i],right[:i]) for i in range(1,len(left)+1)]
            results[interval] = dict(pearson=compare(expected,actual), final=actual[-1])
        return dict(series=results, exact=economics())


if __name__ == '__main__':
    print(json.dumps(validate(), indent=2, default=str))
