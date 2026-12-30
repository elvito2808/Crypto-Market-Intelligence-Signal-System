"""One-way development-to-validation replay with append-only delivery directories."""
from bisect import bisect_left
from contextlib import ExitStack
from decimal import Decimal as D, localcontext
import gzip
import json
import multiprocessing as mp
from pathlib import Path

from research.p01 import alpha
from research.p03 import engine
from . import data, metrics, signals
from .portfolio import CASH, Portfolio

SCENARIOS = {'base':(D(1),0),'cost-1.5':(D('1.5'),0),'cost-2':(D(2),0),
             'latency-30':(D(1),1800),'latency-60':(D(1),3600)}
_GLOBAL = None


def write_json(path,value):
    with path.open('xb') as f:
        f.write(engine.serialize(value)+b'\n')


def writer(stack,path):
    raw = stack.enter_context(path.open('xb'))
    gz = stack.enter_context(gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0))
    return lambda row: gz.write(engine.serialize(row)+b'\n')


def generate_symbol(symbol):
    histories, part, folder, allowed = _GLOBAL
    frames = histories[symbol]
    calcs = {step:signals.Calculations(bars) for step,bars in frames.items()}
    path = folder / f'{symbol}.jsonl.gz'
    with ExitStack() as stack:
        emit = writer(stack,path)
        for t in part.decisions():
            state = signals.state_at(calcs,t)
            decisions = signals.evaluate(state,t,symbol,allowed=allowed)
            if t%3600==0:
                decisions.update(signals.evaluate(signals.state_at(calcs,t,3600),t,symbol,hourly=True,allowed=allowed))
            statuses, triggers = {},{}
            for key,(decision,status,reason) in decisions.items():
                if key not in allowed:
                    continue
                statuses[key] = reason
                if status=='SIGNAL':
                    triggers[key] = decision
                    if key in signals.CANDIDATES:
                        method,variant = key[:3],key[-1]
                        triggers[key] = decision | dict(
                            evidence=alpha.features(state,method,variant),
                            reference=engine.signal_record(method,decision))
            emit([t,statuses,triggers])
    return symbol


def decoded(decision):
    return decision | {k:D(decision[k]) for k in ('entry','stop','target','invalidate')}


def close_rule(histories,symbol,closed,step):
    bars = histories[symbol][step]
    i = bars.index(closed)
    return i is not None and i>=4 and bars.c[i]>sum(bars.c[i-4:i+1])/5


def shadow(histories,part,symbol,pos,cost,step):
    """Standalone opportunity proxy for capacity/cash skips, excluded from portfolio metrics."""
    book = Portfolio(part,cost)
    book.cash -= pos.payment
    book.positions[symbol] = pos
    bars = histories[symbol][1800]
    for opened in range(pos.time,pos.time+pos.decision['hours']*3600+1800,1800):
        if opened>=part.end:
            break
        bar = bars.bar(opened)
        for event in book.at_open(opened,{symbol:bar[0]} if bar else {}):
            return event
        closed = opened+1800
        rules = {symbol} if step and closed%step==0 and close_rule(histories,symbol,closed,step) else set()
        for event in book.path(opened,{symbol:bar} if bar else {},rules):
            return event
    return book.unresolved_event(pos,part.end)


def diagnostics(sets, outputs):
    result = {}
    names = sorted(sets)
    for i,a in enumerate(names):
        for b in names[i+1:]:
            left,right = sets[a],sets[b]
            union = len(left|right)
            jaccard = len(left&right)/union if union else None
            def conditional(x,y):
                by_symbol = {}
                for symbol,t in sorted(y):
                    by_symbol.setdefault(symbol,[]).append(t)
                count = 0
                for symbol,t in x:
                    other = by_symbol.get(symbol,[])
                    at = bisect_left(other,t-7200)
                    count += at<len(other) and other[at]<=t+7200
                return count/len(x) if x else None
            aa,bb = outputs[a]['base']['daily'],outputs[b]['base']['daily']
            pairs = [(float(aa[t]),float(bb[t])) for t in sorted(aa.keys()&bb.keys())
                     if aa[t] is not None and bb[t] is not None]
            correlation = metrics.correlation(*zip(*pairs)) if pairs else None
            result[a+'/'+b] = dict(jaccard=jaccard,left_given_right=conditional(right,left),
                right_given_left=conditional(left,right),daily_correlation=correlation,
                flag=(jaccard is not None and jaccard>=.5) or
                     (correlation is not None and abs(correlation)>=.8))
    return result


def simulate(histories,part,folder,allowed):
    output = {}
    sets = {name:set() for name in allowed if name in signals.CANDIDATES}
    runs = {(name,scenario):(Portfolio(part,cost,latency),metrics.Metrics())
            for name in signals.PORTFOLIOS if name in allowed for scenario,(cost,latency) in SCENARIOS.items()}
    buy_hold = {}
    units = {}
    opportunities = {}
    with ExitStack() as stack:
        trade_file = writer(stack,folder/'executions.jsonl.gz')
        marks_file = writer(stack,folder/'marks.jsonl.gz')
        opportunity_file = writer(stack,folder/'opportunities.jsonl.gz')
        sources = {s:stack.enter_context(gzip.open(folder/f'{s}.jsonl.gz','rb')) for s in engine.SYMBOLS}
        for t in range(part.start,part.end,1800):
            actionable = part.start<t<part.end-24*1800
            closed = t+1800
            candidates = {}
            bars = {s:histories[s][1800].bar(t) for s in engine.SYMBOLS}
            bars = {s:bar for s,bar in bars.items() if bar is not None}
            opens = {s:bar[0] for s,bar in bars.items()}
            prices = {s:bar[3] for s,bar in bars.items()}
            for s in engine.SYMBOLS:
                if actionable:
                    stamp,_status,triggers = json.loads(sources[s].readline())
                    if stamp != t:
                        raise ValueError('DECISION_GRID')
                    for name,signal in triggers.items():
                        candidates.setdefault(name,[]).append((s,decoded(signal)))
                        if name in sets:
                            sets[name].add((s,t))
            if t==part.start and len(opens)==len(engine.SYMBOLS):
                units = {s:CASH/len(opens)/(mid*D('1.001')*D('1.001')) for s,mid in opens.items()}
            if closed%86400==0:
                buy_hold[closed] = sum(q*prices[s]*D('.999')**2 for s,q in units.items()
                                       ) if units and set(units)<=prices.keys() else None
            close30 = {s for s in prices if close_rule(histories,s,closed,1800)}
            close60 = {s for s in prices if closed%3600==0 and close_rule(histories,s,closed,3600)}
            marks = {}
            for (name,scenario),(book,acc) in runs.items():
                def log(event):
                    acc.event(event)
                    trade_file([name,scenario,event])
                for event in book.at_open(t,opens):
                    log(event)
                step = (3600 if name in signals.HOURLY else 1800) if name.startswith('S03') else None
                for s,candidate in candidates.get(name,()):
                    event = book.entry(t,s,candidate,opens)
                    if isinstance(event,tuple):
                        event,pos = event
                        counterfactual = shadow(histories,part,s,pos,SCENARIOS[scenario][0],step)
                        opportunity_file([name,scenario,event,counterfactual])
                        key = name+'/'+scenario+'/'+event['reason']
                        aggregate = opportunities.setdefault(key,dict(resolved=0,unresolved=0,pnl=D(0)))
                        if 'pnl' in counterfactual:
                            aggregate['resolved'] += 1
                            aggregate['pnl'] += counterfactual['pnl']
                        else:
                            aggregate['unresolved'] += 1
                    log(event)
                for event in book.path(t,bars,close60 if step==3600 else close30 if step else ()):
                    log(event)
                if closed==part.end:
                    for s,pos in list(book.positions.items()):
                        log(book.unresolved_event(pos,closed))
                        del book.positions[s]
                mark = book.equity(prices)
                acc.mark(closed,mark,len(book.positions))
                marks[name+'/'+scenario] = [mark,len(book.positions)]
            marks_file([closed,marks])
        if any(f.readline() for f in sources.values()):
            raise ValueError('EXTRA_DECISIONS')
    for (name,scenario),(_,acc) in runs.items():
        output.setdefault(name,{})[scenario] = acc.summary()
    return dict(portfolios=output,overlap=diagnostics(sets,output),buy_hold=buy_hold,
                opportunities=opportunities)


def phase_run(root,archive,phase,folder,selected=None):
    global _GLOBAL
    part = data.partition(phase)
    if phase=='validation' and selected is None:
        raise ValueError('SELECTION_REQUIRED')
    allowed = set(signals.PORTFOLIOS)
    if phase=='validation':
        allowed -= set(signals.CANDIDATES)-set(selected.values())
    histories = data.load(root,archive,phase)
    folder.mkdir()
    _GLOBAL = histories,part,folder,allowed
    try:
        # Fork inherits admitted immutable histories. Workers communicate through pipes.
        with mp.get_context('fork').Pool(2) as pool:
            for symbol in pool.imap_unordered(generate_symbol,engine.SYMBOLS):
                print(phase,'technical checkpoint',symbol,flush=True)
    finally:
        _GLOBAL = None
    with localcontext(alpha._CTX):
        return simulate(histories,part,folder,allowed)
