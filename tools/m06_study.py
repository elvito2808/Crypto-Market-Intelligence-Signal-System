"""Offline expanded validation. Run only on the pinned local capture."""
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from decimal import Decimal as D, localcontext
from pathlib import Path
from statistics import pstdev, stdev, mean

from tools import indicators as ind, m06_history as h, m06_reference as ref
from tools.m06_expand import ROOT, END, STEPS, pages, url, active
from tools.market_data import Query, normalize
from tools.m05_domains import require

OUT=h.ROOT/'expanded-validation'


def decode(v,rows,step):
    if v=='kucoin':
        require(rows['code']=='200000','API')
        for t,o,c,hi,l,vb,q in rows['data']:
            yield int(t),o,hi,l,c,vb,q
    elif v=='gate':
        for t,q,c,hi,l,o,vb,closed in rows:
            require(closed=='true','OPEN')
            yield int(t),o,hi,l,c,vb,q
    elif v=='binance':
        for t,o,hi,l,c,vb,end,q,*_ in rows:
            require(t%1000==0 and end==t+step*1000-1,'END')
            yield t//1000,o,hi,l,c,vb,q
    else:
        raise ValueError('VENUE')


def body(r):
    raw=(Path('/workspace')/r['directory']/(r['name']+'.raw')).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==r['sha256'],'DIGEST')
    return raw


def series(records):
    data=defaultdict(dict)
    authorized=set()
    for r in records:
        if r['directory']==ROOT.name and 'interval' not in r and r['http']==200:
            v,b=r['name'][:-3],r['name'][-3:]
            require(active(v,b,json.loads(body(r))), 'IDENTITY')
            authorized.add((v,b))
    for r in records:
        if r['sha256']:
            body(r)
        if 'interval' not in r or r['http']!=200:
            continue
        v,b,i=r['venue'],r['base'],r['interval']
        require((v,b) in authorized, 'METADATA')
        t,e=r['start'],r['end']
        require(r['url']==url(v,b,i,t,e) and h._time(r['received_at']).timestamp()>=e,'BINDING')
        step=STEPS[i]
        rows=list(decode(v,json.loads(body(r)),step))
        _,bars,_=normalize(rows,Query(b,'USDT',i,t,e,END))
        stream=data[v,b,i]
        for k,bar in zip(sorted(x[0] for x in rows),bars,strict=True):
            require(k not in stream,'DUPLICATE')
            volume=D(bar['base_volume'])
            require(D(bar['low'])*volume<=D(bar['quote_turnover'])<=D(bar['high'])*volume,'VOLUME')
            stream[k]=bar
    return data


def chunks(data,start,end,step):
    for ok,group in itertools.groupby(range(start,end,step),lambda t:t in data):
        if ok:
            yield list(group)


def signal(bars):
    prices=[D(x['close']) for x in bars]
    if prices[-1]<=prices[-2] or not D(bars[-1]['base_volume']):
        return None
    if (prices[-1]<=ind.ema(prices,20)[-1] or ind.rsi(prices)[-1]<=50
            or ind.macd(prices)[2][-1]<=0):
        return None
    atr=ind.atr([D(x['high']) for x in bars],[D(x['low']) for x in bars],prices)[-1]
    p=prices[-1]
    return dict(trigger=p,stop=p-atr,target=p+2*atr) if atr>0 else None


def stats(events,step,bench):
    if not events:
        return None
    trades=[r for r in events if 'entry' in r]
    base=h.summary(events,5,bench)
    complete=not base['outcomes'].get('INDETERMINATE')
    blocks=defaultdict(list)
    for r in trades:
        blocks[r['t']//604800].append(h.net(r['entry'],r['exit'],5))
    # Cluster-robust SE for mean per resolved trade, grouping by UTC epoch week.
    ci=None
    n=len(trades)
    if len(blocks)>=20 and n>=100:
        avg=base['expectancy']
        se=(sum((sum(g)-len(g)*avg)**2 for g in blocks.values())*D(len(blocks))/(len(blocks)-1)).sqrt()/n
        ci=[avg-D('1.96')*se,avg+D('1.96')*se]
    gross=D(1)
    for r in trades:
        gross*=r['exit']/r['entry']
    by_regime={}
    for regime in sorted({r['regime'] for r in events}):
        sample=[h.net(r['entry'],r['exit'],5) for r in trades if r['regime']==regime]
        by_regime[regime]=dict(n=len(sample),mean=mean(sample) if sample else None)
    return dict(by_regime=by_regime,mean_gross=h.average([r['exit']/r['entry']-1 for r in trades]),
                resolved_legs=2*n,base=base,decisions=len(events),candidates=sum(base['outcomes'].values()),
                regimes=dict(Counter(r['regime'] for r in events)),weeks_with_trades=len(blocks),
                mean_cluster95=ci,turnover_legs=2*n if complete else None,
                gross=gross-1 if complete and n else None,
                stress={s:h.summary(events,s,bench)['expectancy'] for s in (0,10)})


def study(data,i,confirmation):
    step=STEPS[i]
    start=next(pages(step,999))[0]
    mid=(start+END)//2
    result={}
    for label,a,z in [('development',start,mid),('evaluation',mid,END)]:
        events=[]
        paired=[]
        for run in chunks(data,a,z,step):
            for j in range(34,len(run)):
                t=run[j]
                window=[data[x] for x in run[j-34:j]]
                p=signal(window)
                closes=[D(b['close']) for b in window[-25:]]
                drift=closes[-1]/closes[0]-1
                trend='up' if drift>D('.01') else 'down' if drift<D('-.01') else 'flat'
                vol=pstdev(ind.returns(closes)[1:])
                row=dict(t=t,state='CANDIDATE' if p else 'ABSTAIN',
                         regime=trend+('/high' if vol>D('.5') else '/low'))
                if p:
                    row.update(h.outcome(p,data[t],h.utc(t),h.utc(t+step)))
                events.append(row)
                if i=='1h' and t-34*1800>=max(a,END-90*86400):
                    sub=[confirmation.get(k) for k in range(t-34*1800,t,1800)]
                    if None not in sub:
                        paired.append(row if signal(sub) else dict(t=t,state='ABSTAIN',regime=row['regime']))
        def summarize(seq):
            if not seq:
                return None
            first,last=seq[0]['t'],seq[-1]['t']
            continuous=last-first==(len(seq)-1)*step
            bench=(D(data[first]['open']),D(data[last]['close'])) if continuous else None
            s=stats(seq,step,bench)
            if not continuous:
                s.update(gross=None,turnover_legs=None)
                s['base'].update(net_return=None,max_drawdown=None,exposure=None)
            return s
        result[label]=dict(single=summarize(events),confirmed=summarize(paired))
    return result


def compare(x,y,step):
    times=sorted(x.keys() & y.keys())
    if not times:
        return None
    diff={k:[abs(D(y[t][k])/D(x[t][k])-1) for t in times] for k in ('open','high','low','close')}
    pairs=[t for t in times if t-step in x and t-step in y]
    u,v=([100*(D(s[t]['close'])/D(s[t-step]['close'])-1) for t in pairs] for s in (x,y))
    with localcontext() as ctx:
        ctx.prec=70
        reference=ref.pearson(u,v)
    check=ref.compare([reference],[ind.corr(u,v)])
    deltas={}
    if len(times)>=64 and times[-1]-times[-64]==63*step:
        interval=next(k for k,t in STEPS.items() if t==step)
        a,b=[h.metrics([s[t] for t in times[-64:]],interval) for s in (x,y)]
        for k in a:
            ds=[abs(D(l)-D(r)) for l,r in zip(a[k],b[k]) if l is not None and r is not None]
            deltas[k]=mean(ds) if ds else None
    return dict(pearson_check=check,indicator_mean_abs_delta_last64=deltas,overlap=len(times),pairs=len(u),r=ind.corr(u,v),sd=[pstdev(u),pstdev(v)],
                mean_abs_return_delta=mean(abs(a-b) for a,b in zip(u,v)),
                flags={k:[t for t,a in zip(times,w) if a>D('.01')] for k,w in diff.items()},
                mean_close=mean(diff['close']),maximum={k:max(w) for k,w in diff.items()},
                flagged={k:sum(a>D('.01') for a in w) for k,w in diff.items()},
                base_totals=[sum(D(s[t]['base_volume']) for t in times) for s in (x,y)])


def run(records):
    data=series(records)
    results={}
    numerical={}
    comparisons={}
    for (v,b,i),s in sorted(data.items()):
        step=STEPS[i]
        start=next(pages(step,999))[0]
        key=v+'-'+b+'-'+i
        missing=[t for t in range(start,END,step) if t not in s]
        results[key]=dict(count=len(s),missing_count=len(missing),first_missing=missing[:1],last_missing=missing[-1:])
        if b=='SOL':
            results[key]['study']=study(s,i,data.get((v,b,'30m'),{}))
        for w in ('kucoin','binance','gate'):
            if w>v and (w,b,i) in data:
                comparisons[key+'-'+w]=compare(s,data[w,b,i],step)
        for t in chunks(s,start,END,step):
            if len(t)>=64:
                bars=[s[k] for k in t[:64]]
                actual=h.metrics(bars,i,b)
                with localcontext() as ctx:
                    ctx.prec=70
                    expected=ref.reference(bars)
                    numerical[key]={k:ref.compare(r,actual[k]) for k,r in expected.items()}
                    numerical[key]['at']=bars[-1]['close_at']
                    numerical[key]['latest']={k:r[-1] for k,r in actual.items()}
                break
    return dict(series=results,cross=comparisons),numerical


if __name__=='__main__':
    records=json.loads((OUT/'historical-dataset-manifest.json').read_bytes())['records']
    for name,obj in zip(('evaluation','numerical'),run(records)):
        (OUT/(name+'.json')).write_text(json.dumps(obj,default=str,indent=2)+'\n')
