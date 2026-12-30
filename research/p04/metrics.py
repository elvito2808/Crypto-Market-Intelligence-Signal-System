"""Preregistered selection, diagnostics and synthetic-only final gate."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from math import floor, sqrt
from random import Random
from statistics import mean

METHODS = ('S01','S02','S03','S04','S05')


def average(values):
    return sum(values)/len(values) if values else None


class Metrics:
    def __init__(self):
        self.events = Counter()
        self.trades = []
        self.equity = self.peak = D(10000)
        self.drawdown = D(0)
        self.daily = {}
        self.last_day = D(10000)
        self.exposure = self.bars = self.missing_marks = 0
        self.turnover = D(0)

    def event(self,event):
        self.events[event['event']+':'+event.get('reason','FILLED')] += 1
        self.turnover += event.get('turnover',0)
        if event['event']=='EXIT':
            self.trades.append(event)

    def mark(self,t,value,open_count):
        self.bars += 1
        self.exposure += open_count
        self.equity = value
        if value is None:
            self.missing_marks += 1
        else:
            self.peak = max(value,self.peak)
            self.drawdown = max(self.drawdown,1-value/self.peak)
        if t%86400==0:
            self.daily[t] = value/self.last_day-1 if value is not None and self.last_day else None
            self.last_day = value

    def summary(self):
        positive = defaultdict(lambda:D(0))
        by_symbol,by_regime = defaultdict(list),defaultdict(list)
        for trade in self.trades:
            p = trade['pnl']
            positive[trade['symbol']] += max(0,p)
            by_symbol[trade['symbol']].append(p)
            by_regime[trade['regime']].append(p)
        wins = sum(positive.values())
        losses = -sum(min(0,t['pnl']) for t in self.trades)
        observed = [v for v in self.daily.values() if v is not None]
        def breakdown(groups):
            return {key:dict(trades=len(values),pnl=sum(values)) for key,values in groups.items()}
        return dict(resolved=len(self.trades), unresolved=sum(n for k,n in self.events.items()
                    if k.startswith('UNRESOLVED:')), marks_missing=self.missing_marks,
                    daily_mean=average(observed) if len(observed)==len(self.daily) else None,
                    max_drawdown=self.drawdown, daily=self.daily,
                    pnl=self.equity-10000 if self.equity is not None else None,
                    profit_factor=wins/losses if losses else None,
                    concentration=max(positive.values())/wins if wins else None,
                    expectancy=average([t['pnl'] for t in self.trades]),
                    expectancy_r=average([t['risk_units'] for t in self.trades]),
                    mfe=average([t['mfe'] for t in self.trades]),
                    mae=average([t['mae'] for t in self.trades]), turnover=self.turnover,
                    mean_positions=D(self.exposure)/self.bars if self.bars else None,
                    events=dict(self.events), by_symbol=breakdown(by_symbol),
                    by_regime=breakdown(by_regime))


def compare_threshold(metrics, minimum):
    reasons = []
    if metrics['resolved'] < minimum:
        reasons.append('TRADE_FLOOR')
    if metrics['daily_mean'] is None or D(metrics['daily_mean'])<=0:
        reasons.append('NONPOSITIVE_OR_UNDEFINED_MEAN')
    if D(metrics['max_drawdown'])>D('.15'):
        reasons.append('DRAWDOWN')
    if metrics['unresolved'] or metrics['marks_missing']:
        reasons.append('UNRESOLVED')
    return reasons


def select(development):
    choices, findings = {},{}
    for strategy in METHODS:
        names = [strategy+v for v in 'BLH']
        eligible = []
        for name in names:
            reasons = compare_threshold(development[name],100)
            findings[name] = reasons
            if not reasons:
                eligible.append(name)
        choices[strategy] = max(eligible,key=lambda k:D(development[k]['daily_mean'])) if eligible else None
        for name in eligible:
            if name != choices[strategy]:
                findings[name] = ['LOWER_MEAN_OR_TIE']
    return choices,findings


def validate(choices, validation):
    return {strategy:dict(variant=name,passed=bool(name) and not compare_threshold(validation[name],50),
                          reasons=compare_threshold(validation[name],50) if name else ['NO_DEVELOPMENT_SELECTION'])
            for strategy,name in choices.items()}


def correlation(a,b):
    if len(a)!=len(b) or len(a)<2:
        return None
    aa,bb = mean(a),mean(b)
    squared = sum((x-aa)**2 for x in a)*sum((y-bb)**2 for y in b)
    return sum((x-aa)*(y-bb) for x,y in zip(a,b))/sqrt(squared) if squared else None


def shared_blocks(series, block=7, draws=20000):
    """Resample all day columns with exactly the same circular block starts."""
    if not series:
        return {}
    n = len(next(iter(series.values())))
    if not n or any(len(v)!=n for v in series.values()):
        raise ValueError('UNSYNCHRONIZED_DAYS')
    rng = Random(20261230)
    whole,tail = divmod(n,block)
    prefix = {}
    for key,values in series.items():
        ext = values*((n+block-1)//n+1)
        sums = [0.]
        for value in ext:
            sums.append(sums[-1]+value)
        prefix[key] = sums
    samples = {key:[] for key in series}
    for _ in range(draws):
        starts = [rng.randrange(n) for _ in range(whole+bool(tail))]
        for key,p in prefix.items():
            total = sum(p[i+block]-p[i] for i in starts[:whole])
            if tail:
                i = starts[-1]
                total += p[i+tail]-p[i]
            samples[key].append(total/n)
    observed = {key:mean(values) for key,values in series.items()}
    return {key:dict(observed=observed[key], lower=sorted(samples[key])[max(0,floor(.01*draws)-1)],
                     upper=sorted(samples[key])[min(draws-1,floor(.99*draws))],
                     p=(1+sum(value-observed[key]>=observed[key] for value in samples[key]))/(draws+1))
            for key in series}


def holm(pvalues):
    if set(pvalues)!=set(METHODS):
        raise ValueError('FIVE_FAMILIES_REQUIRED')
    running = 0.
    adjusted = {}
    for rank,(key,p) in enumerate(sorted(pvalues.items(),key=lambda item:item[1])):
        running = max(running,(5-rank)*p)
        adjusted[key] = min(1.,running)
    return adjusted


def final_gate(vectors, stats, *, synthetic=False):
    """No entry point accepts a real holdout in this phase."""
    if synthetic is not True:
        raise ValueError('FINAL_HOLDOUT_DENIED')
    active = {s:vectors[s] for s in stats}
    if not active:
        return {}
    cash,simple = vectors['cash'],vectors['simple']
    if any(len(values)!=len(cash) for values in (*active.values(),simple)):
        raise ValueError('UNSYNCHRONIZED_DAYS')
    differences = {s:[a-b for a,b in zip(values,cash)] for s,values in active.items()}
    comparator = {s+'-simple':[a-b for a,b in zip(values,simple)] for s,values in active.items()}
    if 'S05' in active and len(vectors['range']) != len(cash):
        raise ValueError('UNSYNCHRONIZED_DAYS')
    tests = {n:shared_blocks(differences|comparator,n) for n in (3,7,14)}
    adjusted = holm({s:tests[7][s]['p'] if s in active else 1. for s in METHODS})
    result = {}
    for s,values in active.items():
        a = stats[s]
        # Count only the first trade per overlapping cluster, independently of P&L.
        ends, distinct = {},0
        trades = sorted(a['trades'],key=lambda t:(t['entry_at'],t['exit_at'],t['symbol']))
        blocks = defaultdict(set)
        for t in trades:
            symbol,start,stop = t['symbol'],t['entry_at'],t['exit_at']
            if start>=ends.get(symbol,-1):
                distinct += 1
            ends[symbol] = max(ends.get(symbol,-1),stop)
            blocks[t['regime']].add((start-a['start'])//(7*86400))
        days = len({t['entry_at']//86400 for t in trades})
        symbols = len({t['symbol'] for t in trades})
        coverage = (distinct>=200 and days>=60 and symbols>=10 and len(values)//7>=10
                    and sum(len(b)>=3 for b in blocks.values())>=2)
        def measure(key):
            value = a[key]
            if value is None:
                return None
            value = D(str(value))
            return value if value.is_finite() else None
        concentration, expectancy, pf, drawdown, stress = (
            measure(k) for k in ('concentration','expectancy','profit_factor','max_drawdown','cost_15_mean'))
        passed = (coverage and not a['unresolved'] and not a['marks_missing']
                  and concentration is not None and concentration<=D('.40')
                  and expectancy is not None and expectancy>0
                  and pf is not None and pf>=D('1.20')
                  and drawdown is not None and drawdown<=D('.15')
                  and stress is not None and stress>0
                  and adjusted[s]<=.05 and all(tests[n][s]['lower']>0 for n in tests)
                  and tests[7][s+'-simple']['observed']>0)
        result[s] = dict(status='INCONCLUSIVE' if not coverage else 'PASS' if passed else 'FAIL',
                         independent_trades=distinct, entry_days=days, symbols=symbols,
                         regime_blocks={k:len(v) for k,v in blocks.items()}, day_blocks=len(values)//7,
                         holm_p=adjusted[s], serial_correlation=correlation(values[:-1],values[1:]),
                         sensitivity={n:tests[n][s] for n in tests}, simple=tests[7][s+'-simple'],
                         cost_2_mean=a['cost_2_mean'])
        if s=='S05':
            result[s]['range_delta'] = mean(a-b for a,b in zip(values,vectors['range']))
    return result
