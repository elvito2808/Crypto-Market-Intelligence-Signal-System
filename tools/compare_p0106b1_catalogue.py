"""P01-06B1 frozen 25-method catalogue; Development-only, no network."""
from collections import defaultdict
from decimal import Decimal as D, localcontext
from itertools import combinations
from pathlib import Path
import json
import sys
from research.p01 import alpha
from research.p03 import engine
from research.p04 import data, metrics
from research.p04.portfolio import Portfolio
from tools import compare_p0106a_external_parameters as ext

IDS=tuple(f'{f}{n}' for f in 'ABCDE' for n in range(1,6))
COSTS=(D(1),D('1.5'),D(2))
HOURS={'A':8,'B':12,'C':4,'D':8,'E':6}

def mean(v): return sum(v)/len(v)
def sma(v,n):
    return [None]*(n-1)+[mean(v[i-n+1:i+1]) for i in range(n-1,len(v))]
def wilder(v,n):
    if len(v)<n: return [None]*len(v)
    x=mean(v[:n]); out=[None]*(n-1)+[x]
    for y in v[n:]:
        x=(x*(n-1)+y)/n; out.append(x)
    return out
def rsi(c,n):
    dx=[y-x for x,y in zip(c,c[1:])]
    g=wilder([max(0,x) for x in dx],n); l=wilder([max(0,-x) for x in dx],n)
    return [None]+[None if x is None else 100*x/(x+y) if x+y else D(50) for x,y in zip(g,l)]
def adx(h,l,c):
    tr=[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,len(c))]
    up=[h[i]-h[i-1] for i in range(1,len(c))]
    dn=[l[i-1]-l[i] for i in range(1,len(c))]
    p=wilder([x if x>max(0,y) else D(0) for x,y in zip(up,dn)],14)
    m=wilder([y if y>max(0,x) else D(0) for x,y in zip(up,dn)],14)
    dx=[100*abs(x-y)/(x+y) if x+y else D(0) for x,y in zip(p[13:],m[13:])]
    return [None]*14+wilder(dx,14)
def moments(v,n):
    mu=sma(v,n)
    sd=[None]*(n-1)+[(mean([(x-mu[i])**2 for x in v[i-n+1:i+1]])).sqrt() for i in range(n-1,len(v))]
    return mu,sd
def cross(a,b,i):
    return a[i-1] is not None and a[i] is not None and b[i-1] is not None and b[i] is not None and a[i-1]<=b[i-1] and a[i]>b[i]
def above(a,x,i):
    return a[i-1] is not None and a[i] is not None and a[i-1]<=x<a[i]
def pivots(v,n,high):
    result=[]; prev=None
    for i in range(len(v)):
        result.append(prev)
        if i>=2*n:
            p=i-n; value=v[p]
            if all((value>v[j] if high else value<v[j]) for j in range(i-2*n,i+1) if j!=p):
                prev=value
    return result
def prior_day(b):
    days={}; result=[]
    for i,row in enumerate(b.rows):
        close=row[0]; start=close-close%86400; day=(close-1)//86400
        # Include the bar ending at midnight in the preceding completed day.
        v=days.get(day)
        days[day]=(max(v[0],b.h[i]),min(v[1],b.l[i]),b.c[i],v[3]+1) if v else (b.h[i],b.l[i],b.c[i],1)
        p=days.get(start//86400-1)
        result.append(p[:3] if p and p[3]==48 else None)
    return result

def features(b):
    o,h,l,c,v=b.o,b.h,b.l,b.c,b.v; n=len(c)
    ema20=ext.ema(c,20); atr14=ext.atr(h,l,c,14); atr10=ext.atr(h,l,c,10)
    ema12=ext.ema(c,12); ema26=ext.ema(c,26)
    mac=[x-y for x,y in zip(ema12[25:],ema26[25:])]
    sig=ext.ema(mac,9); hist=[None]*25+[None if y is None else x-y for x,y in zip(mac,sig)]
    wr=ext.williams(h,l,c,50); wr14=ext.williams(h,l,c,14)
    k=[None if x is None else x+100 for x in wr14]
    kd=[None]*n
    for i in range(15,n):
        if all(x is not None for x in k[i-2:i+1]): kd[i]=mean(k[i-2:i+1])
    typ=[(x+y+z)/3 for x,y,z in zip(h,l,c)]
    mt=sma(typ,20)
    cci=[None]*n
    for i in range(19,n):
        mad=mean([abs(x-mt[i]) for x in typ[i-19:i+1]])
        if mad: cci[i]=(typ[i]-mt[i])/(D('.015')*mad)
    pos=[D(0)]; neg=[D(0)]; obv=[D(0)]
    for i in range(1,n):
        flow=typ[i]*v[i]
        pos.append(flow if typ[i]>typ[i-1] else D(0)); neg.append(flow if typ[i]<typ[i-1] else D(0))
        obv.append(obv[-1]+(v[i] if c[i]>c[i-1] else -v[i] if c[i]<c[i-1] else D(0)))
    mfi=[None]*n
    for i in range(14,n):
        p=sum(pos[i-13:i+1]); q=sum(neg[i-13:i+1])
        if p+q: mfi[i]=100*p/(p+q)
    r=rsi(c,14)
    m20,s20=moments(c,20); m48,s48=moments(c,48)
    lower=[None if x is None else x-2*y for x,y in zip(m20,s20)]
    upper=[None if x is None else x+2*y for x,y in zip(m20,s20)]
    kc=[None if x is None or y is None else x+2*y for x,y in zip(ema20,atr10)]
    kl=[None if x is None or y is None else x-2*y for x,y in zip(ema20,atr10)]
    z=[None if s is None or not s else (x-m)/s for x,m,s in zip(c,m48,s48)]
    ret=[c[i]/c[i-1]-1 for i in range(1,n)]
    _,sd=moments(ret,20); sd=[None]+sd
    ph=pivots(h,4,True); pl=pivots(l,4,False); day=prior_day(b)
    rng=[x-y for x,y in zip(h,l)]
    roc=[None]*12+[c[i]/c[i-12]-1 for i in range(12,n)]
    result={}
    for i in range(100,n):
        p=i-1; a=atr14[i]
        rv0=mean(v[i-20:i]); rv=rv0>0 and v[i]>=D('1.2')*rv0
        high20=max(h[i-20:i]); prev20=max(h[i-21:i-1])
        lo20=min(l[i-20:i])
        hi48=max(h[i-48:i]); lo48=min(l[i-48:i])
        hp48=max(h[i-49:i-1]); lp48=min(l[i-49:i-1])
        quart=lo48+(hi48-lo48)/4; quart0=lp48+(hp48-lp48)/4
        daily=day[i]
        s1=2*mean(daily)-daily[0] if daily else None
        breakout=c[p]<=prev20 and c[i]>high20
        squeezed=lambda j: lower[j]>=kl[j] and upper[j]<=kc[j]
        flags=(
          c[p]<=max(h[i-56:i-1]) and c[i]>max(h[i-55:i]) and rv,
          ph[i] is not None and c[p]<=ph[i]<c[i],
          cross(c,kc,i),
          above(roc,D('.01'),i) and rv,
          obv[p]<=max(obv[i-21:i-1]) and obv[i]>max(obv[i-20:i]) and c[i]>ema20[i],
          above(wr,D(-80),i),
          cross(c,ema20,i) and l[p]<=ema20[p],
          above(hist,D(0),i) and any(l[j]<=ema20[j] for j in range(i-5,i)),
          cross(k,kd,i) and k[p]<=30,
          above(cci,D(-100),i),
          cross(c,lower,i),
          above(r,D(30),i),
          above(z,D('-1.5'),i),
          above(mfi,D(20),i),
          c[i-4]>c[i-3]>c[i-2]>c[p] and c[i-4]-c[p]>=atr14[p] and c[i]>h[p],
          squeezed(p) and not squeezed(i) and c[i]>ema20[i] and c[i]>c[i-12],
          rng[p]<min(rng[i-7:i-1]) and c[i]>h[p],
          h[p]<h[i-2] and l[p]>l[i-2] and c[i]>h[i-2],
          atr14[p]<=D('.7')*mean(atr14[i-49:i-1]) and breakout,
          sd[p]<=D('.7')*mean(sd[i-49:i-1]) and breakout,
          l[i]<lo20<c[i] and c[i]>(h[i]+l[i])/2,
          pl[i] is not None and c[p]>pl[i] and l[i]<=pl[i]<c[i] and c[i]>o[i],
          c[p]<=quart0 and quart<c[i]<(hi48+lo48)/2,
          daily is not None and l[i]<daily[1]<c[i],
          s1 is not None and l[i]<s1<c[i])
        result[i]=tuple(name for name,hit in zip(IDS,flags) if hit)
    return result,atr14

def synthetic():
    ext.synthetic()
    rows=[]
    for i in range(180):
        x=D(100)+D((i*17)%19)-D(i%7)
        rows.append((1800*(i+1),str(x),str(x+2),str(x-2),str(x+1),str(100+i%30)))
    b=data.Bars(rows,1800); values,_=features(b)
    for i in (100,110,143,150,179):
        assert features(data.Bars(rows[:i+1],1800))[0][i]==values[i]
    assert pivots(list(map(D,[6,8,11,8,7,9])),2,True)==[None,None,None,None,None,D(11)]
    assert prior_day(b)[47]==(max(b.h[:48]),min(b.l[:48]),b.c[47])
    assert len(adx(b.h,b.l,b.c))==len(rows)
    assert adx([D(3)]*50,[D(1)]*50,[D(2)]*50)[-1]==0
    assert rsi([D(1)]*50,14)[-1]==50
    print('Catalogue synthetic prefix, pivot timestamps, UTC day, flat ADX/RSI: PASS',flush=True)

def build(histories,part):
    callbacks=defaultdict(lambda:defaultdict(list)); counts=defaultdict(set)
    for s in engine.SYMBOLS:
        b=histories[s][1800]; one=histories[s][3600]; four=histories[s][14400]
        f,a=features(b); e1=ext.ema(one.c,20); m1=ext.ema(one.c,50)
        e4=ext.ema(four.c,20); m4=ext.ema(four.c,50)
        a4=ext.atr(four.h,four.l,four.c,14); d1=adx(one.h,one.l,one.c); d4=adx(four.h,four.l,four.c)
        for t in part.decisions():
            i=b.index(t); j=one.index(t-t%3600); k=four.index(t-t%14400)
            assert min(i,j,k)>=599
            up=four.c[k]>m4[k]; down=four.c[k]<m4[k] and e4[k]<m4[k]
            range4=d4[k]<25 and abs(e4[k]-m4[k])<=D('1.5')*a4[k]
            regime='DOWN4' if down else 'RANGE4' if range4 else 'UP4' if up else 'OTHER'
            ok={'A':up and e1[j]>m1[j],'B':up and e1[j]>m1[j],
                'C':not down and d1[j]<25,'D':not down and one.c[j]>e1[j],
                'E':range4 and d1[j]<25}
            close=b.c[i]; stop=close-D('1.5')*a[i]; target=close+3*a[i]
            if not 0<stop<close<target: continue
            for name in f[i]:
                if not ok[name[0]]:continue
                callbacks[t][name].append((s,dict(id=engine.sha(engine.serialize(['p0106b1',name,s,t])),entry=close,stop=stop,
                    target=target,invalidate=stop,hours=HOURS[name[0]],regime=regime,method=name)))
                counts[name].add((s,t))
    print('Catalogue triggers:',{k:len(counts[k]) for k in IDS},flush=True)
    return callbacks,counts

def simulate(histories,part,callbacks,groups,costs):
    runs={(name,str(cost)):(Portfolio(part,cost),metrics.Metrics()) for name in groups for cost in costs}
    # Base comparators only at base cost.
    runs={k:v for k,v in runs.items() if k[0] not in ext.INCUMBENTS or k[1]=='1'}
    registry={s:i for i,s in enumerate(engine.SYMBOLS)}
    for t in range(part.start,part.end,1800):
        bars={s:histories[s][1800].bar(t) for s in engine.SYMBOLS}
        assert all(v is not None for v in bars.values())
        opens={s:bar[0] for s,bar in bars.items()}; prices={s:bar[3] for s,bar in bars.items()}
        close30={s for s in bars if prices[s]>sum(histories[s][1800].c[histories[s][1800].index(t+1800)-4:histories[s][1800].index(t+1800)+1])/5}
        available=callbacks.get(t,{})
        ordered={name:sorted(((s,d) for member in members for s,d in available.get(member,())),key=lambda x:(registry[x[0]],x[1].get('method',''))) for name,members in groups.items()}
        for (name,cost),(book,acc) in runs.items():
            for e in book.at_open(t,opens): acc.event(e)
            for s,signal in ordered[name]:
                event=book.entry(t,s,signal,opens)
                acc.event(event[0] if isinstance(event,tuple) else event)
                assert len(book.positions)<=5 and book.cash>=0
            for e in book.path(t,bars,close30 if name=='S03B' else ()): acc.event(e)
            if t+1800==part.end: assert not book.positions
            acc.mark(t+1800,book.equity(prices),len(book.positions))
    return {name+'/'+cost:acc.summary() for (name,cost),(book,acc) in runs.items()}

def corr(x,y):
    days=sorted(x['daily'])
    return metrics.correlation([float(x['daily'][d]) for d in days],[float(y['daily'][d]) for d in days])
def plan_packages(base):
    rank={f:sorted((s for s in IDS if s[0]==f),key=lambda s:(-base[s+'/1']['daily_mean'],s)) for f in 'ABCDE'}
    def pool(f):
        p=rank[f]
        return ([s for s in p if base[s+'/1']['resolved']>=100 and base[s+'/1']['max_drawdown']<=D('.15')]
            or [s for s in p if base[s+'/1']['resolved']>=100] or p)
    def diversify(f,chosen):
        def key(s):
            vals=[corr(base[s+'/1'],base[x+'/1']) for x in chosen]
            return (sum(abs(v) if v is not None else 1 for v in vals)/len(vals),-base[s+'/1']['daily_mean'],s)
        return min(pool(f),key=key)
    p1=[pool(f)[0] for f in 'ABCDE']
    p2=[pool('A')[0],pool('D')[0]]
    p3=[pool('C')[0],pool('E')[0]]
    for f in 'BE': p2.append(diversify(f,p2))
    for f in 'BD': p3.append(diversify(f,p3))
    return rank,dict(P1=p1,P2=p2,P3=p3)

def main():
    dataset,archive,prior_path,out=map(Path,sys.argv[1:])
    synthetic(); part=data.partition('development')
    histories=data.load(dataset,archive,'development')
    callbacks,counts=build(histories,part)
    old=ext.prior(prior_path,part,callbacks)
    standalone=simulate(histories,part,callbacks,{s:[s] for s in (*IDS,*ext.INCUMBENTS)},COSTS)
    keys=('resolved','unresolved','marks_missing','daily_mean','max_drawdown','pnl','profit_factor','expectancy','turnover','events')
    for s in ext.INCUMBENTS:
        for k in keys:
            assert json.loads(engine.serialize(standalone[s+'/1'][k]))==old[s]['base'][k],(s,k)
    print('5 incumbent replays match archived metrics exactly',flush=True)
    ranks,packages=plan_packages(standalone)
    print('Packages frozen by preregistered rule',packages,flush=True)
    combined=simulate(histories,part,callbacks,packages,COSTS)
    pair={}
    for p,members in packages.items():
        pair[p]={}
        for a,b in combinations(members,2):
            union=counts[a]|counts[b]
            pair[p][a+'/'+b]={'corr':corr(standalone[a+'/1'],standalone[b+'/1']),
                'jaccard':len(counts[a]&counts[b])/len(union) if union else None}
    keep=(*keys,'by_regime','by_symbol')
    summary={k:{field:v[field] for field in keep} for k,v in (standalone|combined).items()}
    output=dict(scope='Development only',ranks=ranks,packages=packages,pairs=pair,signals={s:len(counts[s]) for s in IDS},results=summary)
    with out.open('xb') as f: f.write(engine.serialize(output)+b'\n')
    print('Wrote',out,flush=True)
if __name__=='__main__':
    with localcontext(alpha._CTX): main()
