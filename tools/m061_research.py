"""Offline screen comparison. No runtime policy registration or order interface."""
from collections import Counter, defaultdict
from decimal import Decimal as D
import hashlib
import json
from statistics import median, mean
from tools import m06_study as s
from tools.m04_contract import DOMAINS
from tools.m06_policy import BASELINE

ROOT=s.OUT.parents[1]/'m061-validation'
STRUCT='structure-v1'
VENUES=('kucoin','binance','gate')
RULES=(STRUCT,BASELINE,'trend','cost')
H=3600


def net(entry,price,stress=5):
    rate=D(10+stress)/10000
    return (price-entry-(price+entry)*rate)/entry


def screen(rows,btc,peers,t,rule):
    s.require(rule in RULES,'UNKNOWN_POLICY')
    stamps=range(t-34*H,t,H)
    if any(k not in rows or k not in btc for k in stamps) or len(peers)!=3:
        return 'missing'
    w=[rows[k] for k in stamps]
    if any(b['closed'] is not True or b['close_at']!=s.h.utc(k+H)
           for k in stamps for b in (rows[k],btc[k])):
        return 'unclosed'
    close=D(w[-1]['close'])
    if close<=D(w[-2]['close']):
        return 'no_recovery'
    if rule!=STRUCT:
        p=s.signal(w)
        if rule=='trend':
            atr=s.ind.atr(*[[D(b[k]) for b in w] for k in ('high','low','close')])[-1]
            p=dict(trigger=close,stop=close-atr,target=close+2*atr)
        if not p:
            return 'baseline_filter'
        if rule=='cost' and close-p['stop']<D('.006')*close:
            return 'friction'
        return p|dict(hours=1)
    if any(abs(x/close-1)>D('.01') for x in peers):
        return 'venue_conflict'
    if D(btc[t-H]['close'])<=D('.98')*D(btc[t-25*H]['close']):
        return 'btc_stress'
    target=max(D(b['high']) for b in w[-24:])
    floor=min(D(b['low']) for b in w[-24:])
    if close<=D(w[-25]['close']) or 2*close<=target+floor:
        return 'weak_structure'
    stop=min(D(b['low']) for b in w[-3:])
    if not 0<stop<close<target or target-close<=close-stop:
        return 'invalid_structure'
    if net(close,target)<=0:
        return 'friction'
    scale=median(D(b['high'])-D(b['low']) for b in w[-12:])
    for hours in (1,2,4):
        if target-close<=hours*scale:
            return dict(trigger=close,target=target,stop=stop,hours=hours)
    return 'duration_unresolved'


def assess(proposal,domains,quote):
    """Controlled context experiment only. Does not grant authenticated admission."""
    reasons=[]
    if not isinstance(proposal,dict):
        reasons.append(proposal)
    if set(domains)!=set(DOMAINS):
        reasons.append('inventory')
    for d in DOMAINS:
        item=domains.get(d,{})
        if item.get('state')=='conflict':
            reasons.append('conflict/'+d)
        if d in ('technical','liquidity') or item.get('material',True):
            if item.get('state')!='supported' or not item.get('refs'):
                reasons.append('insufficient/'+d)
    if isinstance(proposal,dict) and (
            proposal.get('hours') not in (1,2,4) or
            not 0<proposal.get('stop',0)<proposal.get('trigger',0)<proposal.get('target',0)):
        reasons.append('structure')
    if not quote or not {'age','bid_size','ask_size','cost_fraction'}<=quote.keys() or not 0<=quote['age']<=15 or min(quote['bid_size'],quote['ask_size'])<1:
        reasons.append('execution')
    elif isinstance(proposal,dict) and not reasons:
        p=proposal
        cost=quote['cost_fraction']
        if not 0<cost<(p['target']/p['trigger']-1):
            reasons.append('cost')
    return dict(scenario_status='NO_SIGNAL',production_authorized=False,domains=domains,
                reasons=reasons,research=None if reasons else proposal)


def subbars(parent,t,grids):
    for step,grid in grids:
        part=[grid.get(k) for k in range(t,t+H,step)]
        if None in part:
            continue
        if (D(part[0]['open']),max(D(b['high']) for b in part),min(D(b['low']) for b in part),
            D(part[-1]['close']))==tuple(D(parent[k]) for k in ('open','high','low','close')):
            return part
    return [parent]


def execute(p,t,rows,grids):
    entry=D(rows[t]['open'])
    stop,target=p['stop'],p['target']
    if not p['trigger']<=entry<target:
        return None
    # Keep both the possible fill and continuation on an exact touch.
    exits=[]
    for j in range(p['hours']):
        k=t+j*H
        for b in subbars(rows[k],k,grids):
            o,l,h=(D(b[key]) for key in ('open','low','high'))
            if o<stop or o>target:
                exits.append((min(o,target),j+1))
                return entry,exits
            if l<=stop:
                exits.append((stop,j+1))
            if h>=target:
                exits.append((target,j+1))
            if l<stop or h>target:
                return entry,exits
    exits.append((D(rows[k]['close']),p['hours']))
    return entry,exits


def stats(events):
    n=len(events)
    active=[e for e in events if 'lo' in e]
    resolved=[e for e in active if e['lo']==e['hi']]
    values=[net(e['entry'],e['lo']) for e in resolved]
    losses=sum(x for x in values if x<0)
    def bounds(batch,stress):
        return [mean([net(e['entry'],e[k],stress) if k in e else D(0) for e in batch])
                for k in ('lo','hi')]
    weeks=defaultdict(list)
    for e in events:
        weeks[e['t']//604800].append(e)
    intervals=None
    if len(weeks)>=20 and len(active)>=100:
        intervals=[]
        for i,mu in enumerate(bounds(events,5)):
            scores=[len(g)*(bounds(g,5)[i]-mu) for g in weeks.values()]
            se=(sum(x*x for x in scores)*D(len(scores))/(len(scores)-1)).sqrt()/n
            intervals.append([mu-D('1.96')*se,mu+D('1.96')*se])
    candidates=sum('hours' in e for e in events)
    equity=peak=D(1)
    drawdown=D(0)
    complete=len(active)==len(resolved)
    if complete:
        for x in values:
            equity*=1+x
            peak=max(peak,equity)
            drawdown=max(drawdown,1-equity/peak)
    return dict(compounded=equity-1 if complete else None,
                max_drawdown=drawdown if complete else None,
                uncertain=[e for e in active if e['lo']!=e['hi']],
                activations_by_hours=dict(Counter(e['hours'] for e in active)),
                opportunities=n,candidates=candidates,coverage=D(candidates)/n,
                abstained=n-candidates,reasons=dict(Counter(e['reason'] for e in events if 'reason' in e)),
                horizons=dict(Counter(e['hours'] for e in events if 'hours' in e)),
                activated=len(active),resolved=len(values),ambiguous=len(active)-len(values),
                mean_gross=s.h.average([e['lo']/e['entry']-1 for e in resolved]),
                mean_net=s.h.average(values),median_net=median(values) if values else None,
                wins=sum(v>0 for v in values),win_rate=D(sum(v>0 for v in values))/len(values) if values else None,
                profit_factor=sum(v for v in values if v>0)/-losses if losses else None,
                per_block={z:bounds(events,z) for z in (0,5,10)},weekly95=intervals,
                mean_hours=[s.h.average([D(e[k]) for e in active]) for k in ('short','long')],
                exposure=[D(sum(e[k] for e in active))/(4*n) for k in ('short','long')],
                regimes={r:dict(n=len(g),bounds=bounds(g,5)) for r in ('up','flat','down')
                         if (g:=[e for e in events if e['regime']==r])})


def evaluate(data,v,a,z):
    rows=data[v,'SOL','1h']
    btc=data[v,'BTC','1h']
    grids=[(s.STEPS[i],data[v,'SOL',i]) for i in ('5m','30m')]
    times=range(a+36*H,z-3*H,4*H)
    # A missing future bar invalidates the dataset, never select on its outcome.
    s.require(all(k in rows and rows[k]['closed'] is True and
                  rows[k]['close_at']==s.h.utc(k+H)
                  for k in range(times[0],z,H)), 'INCOMPLETE_OUTCOMES')
    reports={}
    for rule in RULES:
        events=[]
        for t in times:
            peers=[D(b['close']) for w in VENUES
                   if (b:=data[w,'SOL','1h'].get(t-H)) and b['closed'] is True
                   and b['close_at']==s.h.utc(t)]
            if t-H not in rows or t-25*H not in rows:
                events.append(dict(t=t,reason='missing',regime='unknown'))
                continue
            drift=D(rows[t-H]['close'])/D(rows[t-25*H]['close'])-1
            event=dict(t=t,regime='up' if drift>D('.01') else 'down' if drift<D('-.01') else 'flat')
            p=screen(rows,btc,peers,t,rule)
            if isinstance(p,str):
                event.update(reason=p)
            else:
                event.update(hours=p['hours'])
                trade=execute(p,t,rows,grids)
                if trade:
                    entry,exits=trade
                    prices,hours=zip(*exits)
                    if min(prices)!=max(prices):
                        event.update(plan=p)
                    event.update(entry=entry,lo=min(prices),hi=max(prices),short=min(hours),long=max(hours))
            events.append(event)
        reports[rule]=stats(events)
    return dict(start=s.h.utc(times[0]),end=s.h.utc(z),cash=0,
                hold=net(D(rows[times[0]]['open']),D(rows[z-H]['close'])),screens=reports)


def run():
    source=s.OUT/'historical-dataset-manifest.json'
    s.require(hashlib.sha256(source.read_bytes()).hexdigest()==
              '5c50834be9cff80a265f6d5d6ee9562a781a0ecc187363e9cc885cfc48de604b','MANIFEST')
    data=s.series(json.loads(source.read_bytes())['records'])
    start=s.END-365*86400
    mid=(start+s.END)//2
    return dict(policy=STRUCT,scenario_status='NO_SIGNAL',production_authorized=False,
                manifest_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                protocol_sha256=hashlib.sha256((ROOT/'research-protocol.md').read_bytes()).hexdigest(),
                counts={'/'.join(k):len(x) for k,x in data.items()},
                studies={v:{label:evaluate(data,v,a,z) for label,a,z in
                            [('development',start,mid),('evaluation',mid,s.END)]} for v in VENUES})


if __name__=='__main__':
    print(json.dumps(run(),default=str,indent=2))
