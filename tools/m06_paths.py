"""Research-only outcome audit. Network access only through explicit collect()."""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path
from tools import m06_study as s
from tools.m05_public import capture

ROOT=Path('/workspace/path-audit')
OUT=s.OUT.parent/'final-audit'


def selected(rows,step,rule='v1'):
    s.require(rule in ('v1','trend','cost'),'POLICY')
    for run in s.chunks(rows,min(rows),max(rows)+step,step):
        for j,t in enumerate(run[34:],34):
            w=[rows[k] for k in run[j-34:j]]
            p=s.signal(w)
            if rule=='trend' and D(w[-1]['close'])>D(w[-2]['close']):
                close=D(w[-1]['close'])
                atr=s.ind.atr(*[[D(b[k]) for b in w] for k in ('high','low','close')])[-1]
                p=dict(trigger=close,stop=close-atr,target=close+2*atr)
            if p and (rule!='cost' or p['trigger']-p['stop']>=D('.006')*p['trigger']):
                yield t,p,s.h.outcome(p,rows[t],s.h.utc(t),s.h.utc(t+step))


def datasets():
    records=json.loads((s.OUT/'historical-dataset-manifest.json').read_bytes())['records']
    for (v,b,i),rows in s.series(records).items():
        if b=='SOL':
            mid=(next(s.pages(s.STEPS[i],999))[0]+s.END)//2
            yield v,i,{k:r for k,r in rows.items() if k>=mid}


def minute_url(v,t,step):
    if v=='kucoin':
        return s.url(v,'SOL','5m',t,t+step).replace('5min','1min')
    return s.url(v,'SOL','1m',t,t+step)


def collect():
    ROOT.mkdir()
    data=list(datasets())
    def worker(venue):
        with (ROOT/(venue+'.jsonl')).open('x') as out:
            for v,i,rows in data:
                if v!=venue:
                    continue
                step=s.STEPS[i]
                for t,p,r in selected(rows,step):
                    if r['outcome']!='INDETERMINATE' or (v=='gate' and t<time.time()-9990*60):
                        continue
                    time.sleep(.35)
                    row=capture(ROOT,f'{v}-{i}-{t}',minute_url(v,t,step))
                    print(json.dumps(row),file=out,flush=True)
                    if row['http'] in (403,451,429):
                        return
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(worker,sorted({v for v,_,_ in data})))


def ordered(p,bar,rows):
    """Assume continuous touches inside bars, never infer entry order in a stop-touch minute."""
    trigger,stop,target=(p[k] for k in ('trigger','stop','target'))
    if not stop<D(bar['open'])<trigger:
        return 'opening-gap',None,None
    if not rows:
        return 'unavailable',None,None
    if (D(rows[0]['open']),max(D(b['high']) for b in rows),min(D(b['low']) for b in rows),
            D(rows[-1]['close']))!=tuple(D(bar[k]) for k in ('open','high','low','close')):
        return 'disagreement',None,None
    entry=None
    for b in rows:
        low,high,o=map(D,(b['low'],b['high'],b['open']))
        at=b['open_at']
        if not entry:
            if high<trigger:
                continue
            if o>trigger or (low<=stop and o<trigger):
                return 'entry-order',at,None
            entry=at
        if o<stop or o>target or low<=stop and high>=target:
            return 'exit-order',entry,at
        if low<=stop:
            return 'STOPPED',entry,at
        if high>=target:
            return 'TARGET',entry,at
    return ('EXPIRED' if entry else 'unavailable'),entry,rows[-1]['close_at']


def path(v,i,t,p,bar,records):
    key=f'{v}-{i}-{t}'
    rec=records.get(key)
    rows=[]
    if rec and rec['http']==200:
        step=s.STEPS[i]
        s.require(rec['url']==minute_url(v,t,step),'LOCATOR')
        source=json.loads(s.body(rec))
        status,bars,gaps=s.normalize(s.decode(v,source,60),s.Query('SOL','USDT','1m',t,t+step,s.END))
        if not gaps:
            rows=bars
    result,entry,exit_at=ordered(p,bar,rows)
    return dict(id=key,decision=s.h.utc(t),levels=p,source=rec and rec['name'],
                cause='gap' if not p['stop']<D(bar['open'])<p['target'] else
                'stop-touch' if D(bar['low'])<=p['stop'] else 'target-touch',
                revised=result,entry_minute=entry,exit_minute=exit_at)


def evaluate(rows,step,rule='v1',venue=None,interval=None,records=None):
    gap=False
    before=[D(0),D(0)]
    after=before.copy()
    net=[]
    drift=[]
    counts=s.Counter()
    paths=[]
    for t,p,r in selected(rows,step,rule):
        b=rows[t]
        drift.append(D(b['close'])/D(b['open'])-1)
        counts[r['outcome']]+=1
        if 'entry' in r:
            value=s.h.net(r['entry'],r['exit'],5)
            net.append(value)
            bounds=[value,value]
        elif r['outcome']=='UNTRIGGERED':
            bounds=[D(0)]*2
        else:
            gap |= not p["stop"]<D(b["open"])<p["target"]
            bounds=[min(0,s.h.net(p['trigger'],p['stop'],5)),max(0,s.h.net(p['trigger'],p['target'],5))]
        before=[x+y for x,y in zip(before,bounds)]
        if records is not None and r['outcome']=='INDETERMINATE':
            event=path(venue,interval,t,p,b,records)
            paths.append(event)
            price={'STOPPED':p['stop'],'TARGET':p['target'],'EXPIRED':D(b['close'])}.get(event['revised'])
            if price:
                bounds=[s.h.net(p['trigger'],price,5)]*2
        after=[x+y for x,y in zip(after,bounds)]
    n=len(drift)
    return dict(n=n,counts=dict(counts),resolved=len(net),mean_net=s.h.average(net),
                forward_gross=s.h.average(drift),before=[x/n for x in before] if n and not gap else None,
                after=[x/n for x in after] if n and not gap else None,paths=paths)


def audit():
    records={r['name']:dict(r,directory=ROOT.name) for f in sorted(ROOT.glob('*.jsonl'))
             for r in map(json.loads,f.read_text().splitlines())}
    for r in records.values():
        s.body(r)
    results={}
    for v,i,rows in datasets():
        results[v+i]=evaluate(rows,s.STEPS[i],'v1',v,i,records)
        if (v,i)==('kucoin','1h'):
            for rule in ('trend','cost'):
                results[rule]=evaluate(rows,3600,rule)
    source=json.loads((ROOT.parent/'audit-ident/history.raw').read_bytes())
    status,bars,_=s.normalize(s.decode('kucoin',source,3600),
                              s.Query('SOL','USDT','1h',1764547200,1765929600,s.END))
    s.require(status=='OK','HISTORY')
    for rule in ('v1','trend','cost'):
        results['earlier-'+rule]=evaluate(
            {1764547200+j*3600:b for j,b in enumerate(bars)},3600,rule)
    return dict(sources=records,results=results)


if __name__=='__main__':
    print(json.dumps(audit(),default=str,indent=2))
