"""Preregistered P01-06A: offline Development-only transfer experiment."""
from collections import defaultdict
from decimal import Decimal as D, localcontext
import gzip
import hashlib
import json
from pathlib import Path
import sys
from research.p01 import alpha
from research.p03 import engine
from research.p04 import data, metrics
from research.p04.portfolio import Portfolio

FAMILIES = ('ST','WR','WF','ST-WF','WR-WF')
PARAMETERS = {'D':(10,D(3),14,2), 'O':(5,D('1.5'),50,4)}
COSTS = (D(1),D('1.5'),D(2))
INCUMBENTS = tuple(s+'B' for s in engine.STRATEGIES)

def ema(values,n):
    out=[None]*(n-1)
    if len(values)<n: return [None]*len(values)
    value=sum(values[:n])/n
    out.append(value)
    k=D(2)/(n+1)
    for x in values[n:]:
        value += k*(x-value)
        out.append(value)
    return out

def atr(h,l,c,n):
    tr=[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,len(c))]
    if len(tr)<n: return [None]*len(c)
    v=sum(tr[:n])/n
    out=[None]*n+[v]
    for x in tr[n:]:
        v=(v*(n-1)+x)/n
        out.append(v)
    return out

def supertrend(h,l,c,n,m):
    vol=atr(h,l,c,n)
    states=[False]*len(c)
    up=down=None
    for i,a in enumerate(vol):
        if a is None: continue
        mid=(h[i]+l[i])/2
        bu,bl=mid+m*a,mid-m*a
        if up is None:
            up,down=bu,bl
            continue
        up=bu if bu<up or c[i-1]>up else up
        down=bl if bl>down or c[i-1]<down else down
        states[i]=c[i]>=down if states[i-1] else c[i]>up
    return states

def williams(h,l,c,n):
    out=[None]*(n-1)
    if len(c)<n: return [None]*len(c)
    for i in range(n-1,len(c)):
        hi=max(h[i-n+1:i+1]); lo=min(l[i-n+1:i+1])
        out.append(-100*(hi-c[i])/(hi-lo) if hi>lo else None)
    return out

def confirmed_low(l,n):
    out=[False]*len(l)
    for i in range(2*n,len(l)):
        p=i-n
        out[i]=all(l[p]<l[j] for j in range(i-2*n,i+1) if j!=p)
    return out

def flags(h,l,c,params):
    n,m,w,f=params
    st,wr,wf=supertrend(h,l,c,n,m),williams(h,l,c,w),confirmed_low(l,f)
    out={}
    for i in range(1,len(c)):
        cross=wr[i-1] is not None and wr[i] is not None and wr[i-1]<=-80<wr[i]
        out[i]=(st[i] and not st[i-1],cross,wf[i],st[i] and wf[i],
                wr[i] is not None and wr[i]>-80 and wf[i])
    return out

def synthetic():
    h=list(map(D,[10,11,12,13,14,13,12,11,14,17,18,19,17,14,16,19,18,17,15,12]*4))
    l=[x-2 for x in h]; c=[x-1 for x in h]
    for params in PARAMETERS.values():
        reference=flags(h,l,c,params)
        for i in range(1,len(c)):
            assert flags(h[:i+1],l[:i+1],c[:i+1],params)[i]==reference[i]
    assert confirmed_low(list(map(D,[5,4,1,3,4])),2)==[False,False,False,False,True]
    assert not confirmed_low(list(map(D,[5,1,1,3,4])),2)[4]
    assert williams([D(2)]*5,[D(0)]*5,[D(1)]*5,5)[4]==-50
    assert williams([D(2)]*5,[D(2)]*5,[D(2)]*5,5)[4] is None
    assert atr([D(3)]*4,[D(1)]*4,[D(2)]*4,2)==[None,None,D(2),D(2)]
    print('Synthetic prefix invariance, confirmed pivot, flat WR, ATR: PASS',flush=True)

def candidates(histories,part):
    result=defaultdict(lambda:defaultdict(list))
    counts=defaultdict(int)
    for s in engine.SYMBOLS:
        b=histories[s][1800]; one=histories[s][3600]; four=histories[s][14400]
        e1=ema(one.c,50); e4=ema(four.c,50); a=atr(b.h,b.l,b.c,14)
        for suffix,p in PARAMETERS.items():
            f=flags(b.h,b.l,b.c,p)
            for t in part.decisions():
                i=b.index(t); j=one.index(t-t%3600); k=four.index(t-t%14400)
                assert i>=599 and j>=599 and k>=599
                if not (one.c[j]>e1[j] and four.c[k]>e4[k]): continue
                close=b.c[i]; stop=close-D('1.5')*a[i]; target=close+2*(close-stop)
                if not 0<stop<close<target: continue
                for name,hit in zip(FAMILIES,f[i]):
                    if not hit: continue
                    key=name+'-'+suffix
                    counts[key]+=1
                    result[t][key].append((s,dict(id=engine.sha(engine.serialize(['p0106a',key,s,t])),entry=close,
                        stop=stop,target=target,invalidate=stop,hours=8,regime='UP4')))
    return result,counts

def prior(basepath,part,output):
    manifest_bytes=(basepath/'manifest.json').read_bytes()
    assert hashlib.sha256(manifest_bytes).hexdigest()=='9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537'
    manifest=json.loads(manifest_bytes)
    artifacts=manifest['artifacts']
    for name in ['development.json', *(f'development/{s}.jsonl.gz' for s in engine.SYMBOLS)]:
        path=basepath/name
        with path.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==artifacts[name]
    for s in engine.SYMBOLS:
        with gzip.open(basepath/'development'/f'{s}.jsonl.gz','rt') as f:
            for t in part.decisions():
                stamp,_,triggers=json.loads(f.readline()); assert stamp==t
                for name in INCUMBENTS:
                    if name in triggers:
                        d=triggers[name]
                        output[t][name].append((s,d | {k:D(d[k]) for k in ('entry','stop','target','invalidate')}))
            assert not f.readline()
    return json.loads((basepath/'development.json').read_bytes())['portfolios']

def simulate(histories,part,signals):
    names=tuple(name+'-'+suffix for name in FAMILIES for suffix in PARAMETERS)
    runs={(name,str(cost)):(Portfolio(part,cost),metrics.Metrics()) for name in names for cost in COSTS}
    runs.update({(name,'1'):(Portfolio(part),metrics.Metrics()) for name in INCUMBENTS})
    for t in range(part.start,part.end,1800):
        bars={s:histories[s][1800].bar(t) for s in engine.SYMBOLS}
        assert all(v is not None for v in bars.values())
        opens={s:bar[0] for s,bar in bars.items()}; prices={s:bar[3] for s,bar in bars.items()}
        close30={s for s in bars if prices[s]>sum(histories[s][1800].c[histories[s][1800].index(t+1800)-4:histories[s][1800].index(t+1800)+1])/5}
        for (name,cost),(book,acc) in runs.items():
            for e in book.at_open(t,opens): acc.event(e)
            for s,signal in signals.get(t,{}).get(name,()):
                event=book.entry(t,s,signal,opens)
                acc.event(event[0] if isinstance(event,tuple) else event)
            for e in book.path(t,bars,close30 if name=='S03B' else ()): acc.event(e)
            if t+1800==part.end:
                assert not book.positions
            acc.mark(t+1800,book.equity(prices),len(book.positions))
    return {name+'/'+cost:acc.summary() for (name,cost),(book,acc) in runs.items()}

def main():
    dataset,archive,prior_path,out=map(Path,sys.argv[1:])
    synthetic()
    part=data.partition('development')
    histories=data.load(dataset,archive,'development')
    assert all(v[1800].rows[-1][0]==part.end for v in histories.values())
    decisions,counts=candidates(histories,part)
    print('Generated frozen external candidates',dict(counts),flush=True)
    old=prior(prior_path,part,decisions)
    res=simulate(histories,part,decisions)
    keys=('resolved','unresolved','marks_missing','daily_mean','max_drawdown','pnl','profit_factor','expectancy','turnover','events')
    for s in INCUMBENTS:
        actual=res[s+'/1']; expected=old[s]['base']
        for k in keys:
            assert json.loads(engine.serialize(actual[k]))==expected[k], (s,k,actual[k],expected[k])
    print('Five incumbent base replays match archived metrics exactly',flush=True)
    compact={name:{k:s[k] for k in (*keys,'daily')} for name,s in res.items()}
    for name,v in old.items():
        if name[:3] in engine.STRATEGIES and len(name)==4:
            compact.setdefault(name+'/1',{k:v['base'][k] for k in (*keys,'daily')})
    out.write_bytes(engine.serialize({'scope':'development only','candidates':dict(counts),'results':compact})+b'\n')
    print('Wrote',out,flush=True)

if __name__=='__main__':
    with localcontext(alpha._CTX): main()
