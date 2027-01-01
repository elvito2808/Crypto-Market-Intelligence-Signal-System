"""Offline-only independent three-symbol incumbent comparison. No network or holdout."""
from pathlib import Path
import argparse, sys, json, hashlib, gzip, multiprocessing as mp
from itertools import islice
from collections import Counter, defaultdict
from decimal import Decimal as D, localcontext

HEAD = '1fa876756928bc7e7f9e356d54a3bf64feb1ea5f'
SOURCES = {
    'research/p01/alpha.py':'776bd8b91c6b89bc012dd85eaad05751d617bf5c',
    'research/p03/engine.py':'a6007cbbc4410c35e5b790357e496bbd6611ed60',
    'research/p04/data.py':'e48d39e78adb5fa189110ee4eec1d45bef7d5943',
    'research/p04/metrics.py':'4455e68be647dde8b6ac3949be3d6c8c1a6dfa30',
    'research/p04/portfolio.py':'d859d66adec2f9c3dcd8299d747019cd4e62ba16',
    'research/p04/replay.py':'122ea2d921cfa78fae3c98f00efa6dc2b405dbd7',
    'research/p04/signals.py':'afcc1f45db57b1eabd5b8e70e9ab547e31a2d969',
    'tools/selected.py':'9c530e36ffeec0d00780c826810679d3a3e57929',
}
P02_MANIFEST = '195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72'
P02_ARCHIVE = 'ff220f74984355489e20ee57f39be8fee21bd578f972bd8764864c1bf678a45e'
P04_MANIFEST = '9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537'
SYMBOLS = ('BTC','ETH','BNB')
COSTS = (D(1),D('1.5'),D(2))
CANDIDATES = tuple(s+v for s in ('S01','S02','S03','S04','S05') for v in 'BLH')
METHODS = (*CANDIDATES,'simple','range')
CHECKS = {}
def shafile(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def check(p, expected):
    got = shafile(p)
    if got != expected: raise ValueError(f'HASH_MISMATCH:{p.name}')
    return got
def verify_sources(repo):
    for name,expected in SOURCES.items():
        raw=(repo/name).read_bytes()
        actual=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        if actual != expected: raise ValueError('SOURCE_BLOB_MISMATCH:'+name)
def init_modules(repo):
    global alpha,engine,data,signals,metrics,Portfolio,replay
    sys.path.insert(0,str(repo))
    from research.p01 import alpha
    from research.p03 import engine
    from research.p04 import data,signals,metrics,replay
    from research.p04.portfolio import Portfolio
def read_phase(root,manifest,part):
    result={}
    for symbol in SYMBOLS:
        result[symbol]={}
        for step,name in engine.FRAMES.items():
            label=f'canonical/{symbol}/{name}.jsonl'
            p=root/label
            CHECKS['P02/'+label]=check(p,manifest['artifacts'][label])
            count=(part.end-engine.START)//step
            with p.open('rb') as f:
                rows=[json.loads(line) for line in islice(f,count)]
            if len(rows)!=count or rows[0][0]!=engine.START+step or rows[-1][0]!=part.end:
                raise ValueError('PHASE_COVERAGE')
            result[symbol][step]=data.Bars(rows,step)
    return result
def load_archived(path,phase,part,manifest):
    parsed={}
    for symbol in SYMBOLS:
        label=f'{phase}/{symbol}.jsonl.gz'
        p=path/label
        CHECKS['P04/'+label]=check(p,manifest['artifacts'][label])
        with gzip.open(p,'rt') as f: rows=[json.loads(line) for line in f]
        if [row[0] for row in rows] != list(part.decisions()): raise ValueError('DECISION_GRID')
        parsed[symbol]={t:(statuses,triggers) for t,statuses,triggers in rows}
    return parsed
def compare_eval(calcs,t,symbol,archived,allowed):
    decisions=signals.evaluate(signals.state_at(calcs,t),t,symbol,allowed=set(allowed))
    statuses,trigger=archived
    for name,(decision,status,reason) in decisions.items():
        if name not in allowed: continue
        if statuses[name]!=reason or (name in trigger)!=(status=='SIGNAL'): raise ValueError('P04_STATUS_PARITY')
        if name in trigger:
            for field in ('id','entry','stop','target','invalidate','hours','regime'):
                if str(decision[field])!=str(trigger[name][field]): raise ValueError('P04_LEVEL_PARITY:'+name+':'+field)
    return len(allowed)
def prepare_dev(hist,part,archived):
    checks=0
    result={}
    for s in SYMBOLS:
        result[s]={}
        calcs={step:signals.Calculations(b) for step,b in hist[s].items()}
        sample=list(part.decisions())[::701]
        sample+= [t for t,(_,tr) in archived[s].items() if any(x in tr for x in CANDIDATES)][:45]
        for t in sorted(set(sample)):
            checks+=compare_eval(calcs,t,s,archived[s][t],METHODS)
        for t,(_,tr) in archived[s].items():
            result[s][t]={k:replay.decoded(v) for k,v in tr.items() if k in METHODS}
    return result,checks
def validation_worker(payload):
    s,hist,part,archived=payload
    calcs={step:signals.Calculations(b) for step,b in hist.items()}
    result={}; checks=0
    for t in part.decisions():
        decisions=signals.evaluate(signals.state_at(calcs,t),t,s,allowed=set(METHODS))
        statuses,tr=archived[t]
        for name in ('simple','range'):
            value,status,reason=decisions[name]
            if statuses[name]!=reason or (name in tr)!=(status=='SIGNAL'): raise ValueError('P04_VALIDATION_CONTROL_PARITY')
            if name in tr:
                for key in ('id','entry','stop','target','invalidate','hours','regime'):
                    if str(value[key])!=str(tr[name][key]): raise ValueError('P04_VALIDATION_LEVEL_PARITY')
            checks+=1
        result[t]={k:v for k,(v,status,_) in decisions.items() if status=='SIGNAL' and k in METHODS}
    return s,result,checks
def prepare_validation(hist,part,archived):
    jobs=[(s,hist[s],part,archived[s]) for s in SYMBOLS]
    with mp.get_context('fork').Pool(3) as pool:
        out=list(pool.imap_unordered(validation_worker,jobs))
    return {s:values for s,values,_ in out},sum(c for _,_,c in out)

class Tracker:
    def __init__(self,part,cost,group,name,hist):
        self.book=Portfolio(part,cost); self.acc=metrics.Metrics(); self.group=group; self.name=name
        self.entries={}; self.trades=[]; self.signals=0; self.signal_symbols=Counter()
        self.costs=D(0); self.part=part; self.hist=hist; self.cost=cost
    def add(self,event):
        self.acc.event(event)
        if event['event']=='ENTRY':
            pos=self.book.positions[event['symbol']]
            self.entries[event['id']]=(event,pos.decision['target'])
        elif event['event']=='EXIT':
            e,target=self.entries.pop(event['id'])
            g=e['qty']*(event['ref']-e['ref'])
            fee=e['fee']+event['fee']
            friction=e['qty']*((e['buy']-e['ref'])+(event['ref']-event['sell']))
            if abs((g-event['pnl'])-(fee+friction))>D('1e-27'):
                raise ArithmeticError('COST_RECONCILIATION')
            self.costs+=fee+friction
            post={}
            if event['reason'] in ('STOP','BOTH_STOP','GAP_STOP'):
                first=event['exit_at']+(1800 if event['reason']=='GAP_STOP' else 0)
                for n in (3,5):
                    complete=first+n*1800<=self.part.end
                    post[n]=None if not complete else any(
                        self.hist[event['symbol']][1800].bar(t)[1]>=target
                        for t in range(first,first+n*1800,1800))
            self.trades.append(event|{'entry_ref':e['ref'],'gross_pnl':g,'fees':fee,
                                     'friction':friction,'post_stop':post})
    def report(self):
        s=self.acc.summary(); s.pop('daily')
        t=self.trades; n=len(t)
        net_wins=[x['pnl'] for x in t if x['pnl']>0]
        net_losses=[x['pnl'] for x in t if x['pnl']<0]
        streak=longest=0
        for x in t:
            streak=streak+1 if x['pnl']<0 else 0; longest=max(streak,longest)
        s.update(signals=self.signals,signals_by_symbol=dict(self.signal_symbols),
                 wins=len(net_wins),losses=len(net_losses),flat=n-len(net_wins)-len(net_losses),
                 win_rate=D(len(net_wins))/n if n else None,
                 gross_profit=sum((max(D(0),x['gross_pnl']) for x in t),D(0)),
                 gross_loss=-sum((min(D(0),x['gross_pnl']) for x in t),D(0)),
                 total_costs=self.costs, fees=sum((x['fees'] for x in t),D(0)),
                 spread_slippage=sum((x['friction'] for x in t),D(0)),
                 avg_holding_minutes=metrics.average([D(x['exit_at']-x['entry_at'])/60 for x in t]),
                 max_consecutive_losses=longest,
                 realized_win_loss=-(metrics.average(net_wins)/metrics.average(net_losses)) if net_wins and net_losses else None,
                 stop_count=sum(x['reason'] in ('STOP','BOTH_STOP','GAP_STOP') for x in t),
                 target_count=sum(x['reason'] in ('TARGET','GAP_TARGET') for x in t),
                 post_stop={str(k):{'observed':sum(x['post_stop'].get(k) is not None for x in t),
                                     'hits':sum(x['post_stop'].get(k) is True for x in t)}
                            for k in (3,5)})
        if s['pnl'] is not None and abs(s['gross_profit']-s['gross_loss']-s['total_costs']-s['pnl'])>D('1e-24'):
            raise ArithmeticError('BOOK_RECONCILIATION')
        return s

def run_book(hist,part,callbacks):
    groups={'POOL':SYMBOLS,**{s:(s,) for s in SYMBOLS}}
    runs={(g,name,str(cost)):Tracker(part,cost,group,name,hist)
          for g,group in groups.items() for name in METHODS for cost in COSTS}
    with localcontext(alpha._CTX):
        for t in range(part.start,part.end,1800):
            closed=t+1800
            bars={s:hist[s][1800].bar(t) for s in SYMBOLS}
            o={s:b[0] for s,b in bars.items()}; prices={s:b[3] for s,b in bars.items()}
            close_rule={s for s in SYMBOLS if replay.close_rule(hist,s,closed,1800)}
            candidates={n:[(s,callbacks[s][t][n]) for s in SYMBOLS
                           if n in callbacks[s].get(t,{})] for n in METHODS}
            for (g,name,cost),tracker in runs.items():
                group=tracker.group; book=tracker.book
                # P04 entry order is fixed registry; BTC,ETH,BNB relative ordering preserved.
                opens={s:o[s] for s in group}; subbars={s:bars[s] for s in group}
                for ev in book.at_open(t,opens): tracker.add(ev)
                for s,candidate in candidates[name]:
                    if s not in group: continue
                    tracker.signals+=1; tracker.signal_symbols[s]+=1
                    event=book.entry(t,s,candidate,opens)
                    tracker.add(event[0] if isinstance(event,tuple) else event)
                for ev in book.path(t,subbars,close_rule if name.startswith('S03') else ()): tracker.add(ev)
                if closed==part.end:
                    for s,pos in list(book.positions.items()):
                        tracker.add(book.unresolved_event(pos,closed)); del book.positions[s]
                tracker.acc.mark(closed,book.equity({s:prices[s] for s in group}),len(book.positions))
                if book.cash<0 or set(book.positions)-set(group): raise ValueError('BOOK_CAP')
        out={g:{name:{str(cost):runs[(g,name,str(cost))].report() for cost in COSTS} for name in METHODS}
                for g in groups}
    return out

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--p02',type=Path,required=True)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--p04',type=Path,required=True)
    parser.add_argument('--phase',required=True,choices=('development','validation'))
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    verify_sources(args.repo); init_modules(args.repo.resolve())
    CHECKS['p02_archive']=check(args.archive,P02_ARCHIVE)
    CHECKS['p02_manifest']=check(args.p02/'manifest.json',P02_MANIFEST)
    CHECKS['p04_manifest']=check(args.p04/'manifest.json',P04_MANIFEST)
    p02=json.loads((args.p02/'manifest.json').read_bytes()); p04=json.loads((args.p04/'manifest.json').read_bytes())
    # Accepted manifest validates original complete dataset, but only requested prefix is decoded.
    engine.Historical(args.p02)
    part=data.partition(args.phase)
    hist=read_phase(args.p02,p02,part)
    archived=load_archived(args.p04,args.phase,part,p04)
    print(args.phase,'verified source blobs, archived manifest hashes and exact prefix coverage',flush=True)
    callbacks,parity=(prepare_dev(hist,part,archived) if args.phase=='development'
                     else prepare_validation(hist,part,archived))
    print(args.phase,'signal parity checks',parity,flush=True)
    output=run_book(hist,part,callbacks)
    print(args.phase,'replay completed, accounting reconciled',flush=True)
    result={'phase':args.phase,'bounds_close':[part.start,part.end],
            'source_commit':HEAD,'source_blobs':SOURCES,'verified_sha256':CHECKS,
            'parity_rule_checks':parity,'symbols':SYMBOLS,'variants':METHODS,'scope':'research comparison only',
            'method':'Development authenticated frozen decisions; Validation recomputed all fixed candidates (not original validation selection).',
            'results':output}
    with args.out.open('xb') as f: f.write(engine.serialize(result)+b'\n')
    print(args.phase,'output SHA256',shafile(args.out),flush=True)
if __name__=='__main__': main()
