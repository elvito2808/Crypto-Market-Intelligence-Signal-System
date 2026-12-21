"""Resolve price ordering only. No entry policy receives retrospective evidence."""
from collections import Counter
import json
from decimal import Decimal as D
from tools.m06_paths import ROOT, OUT, ordered, s


def prints(venue,records,t,bar,p):
    samples={}
    for rec in records:
        if rec['http']!=200:
            continue
        prefix=('https://api.binance.com/api/v3/aggTrades?symbol=SOLUSDT&' if venue=='binance'
                else 'https://api.gateio.ws/api/v4/spot/trades?currency_pair=SOL_USDT&')
        s.require(rec['url'].startswith(prefix),'PAIR')
        for row in json.loads(s.body(rec)):
            if venue=='gate':
                s.require(row['currency_pair']=='SOL_USDT','PAIR')
                key=int(row['id'])
                data=D(row['create_time_ms']),D(row['price']),D(row['amount'])
            else:
                key=row['a']
                data=D(row['T']),D(row['p']),D(row['q'])
            s.require(data[1]>0 and data[2]>0,"PRINT")
            if t*1000<=data[0]<(t+300)*1000:
                s.require(samples.setdefault(key,data)==data,'CONFLICT')
    if not samples:
        return None
    seq=[samples[k] for k in sorted(samples)]
    times,prices,volumes=zip(*seq)
    if (list(times)!=sorted(times) or (prices[0],max(prices),min(prices),prices[-1],sum(volumes))
            !=tuple(D(bar[k]) for k in ('open','high','low','close','base_volume'))):
        return dict(status='INCOMPLETE')
    entry=None
    for stamp,price,_ in seq:
        if entry is None and price>=p['trigger']:
            entry=stamp
        if entry and (price<=p['stop'] or price>=p['target']):
            return dict(status='STOPPED' if price<=p['stop'] else 'TARGET',touch_ms=entry,exit_ms=stamp)
    return dict(status='EXPIRED',touch_ms=entry,exit_ms=(t+300)*1000) if entry else None


def refine():
    tr=ROOT.parent/'audit-trades'
    sources=[dict(json.loads(line),directory=tr.name) for f in sorted(tr.glob('*.jsonl'))
             for line in f.read_text().splitlines()]
    for r in sources:
        s.body(r)
    old=json.loads((s.OUT/'historical-dataset-manifest.json').read_bytes())['records']
    streams=s.series(old)
    output={}
    for name,r in json.loads((OUT/'paths.json').read_bytes())['results'].items():
        if not r['paths']:
            continue
        lo,hi=map(D,r['after'])
        details=[]
        counts=Counter()
        for event in r['paths']:
            if event['revised'] in ('STOPPED','TARGET','EXPIRED'):
                continue
            v,i,start=event['id'].split('-')
            t=int(start)
            bar=streams[v,'SOL',i][t]
            p={k:D(x) for k,x in event['levels'].items()}
            recs=[a for a in sources if a['name'].startswith(event['id'])]
            data=prints(v,recs,t,bar,p) if i=="5m" else None
            info=dict(id=event['id'],sources=[a['name'] for a in recs])
            if not data and i!='5m' and event['revised']=='unavailable':
                for sub in ('5m','30m'):
                    step=s.STEPS[sub]
                    if step>=s.STEPS[i]:
                        continue
                    grid=streams[v,'SOL',sub]
                    times=range(t,t+s.STEPS[i],step)
                    if all(k in grid for k in times):
                        result,a,b=ordered(p,bar,[grid[k] for k in times])
                        data=dict(status=result,touch_bar=a,exit_bar=b)
                        info['sources']=[x['name'] for x in old if x.get('venue')==v and
                                         x['base']=='SOL' and x['interval']==sub and
                                         x['end']>t and x['start']<t+s.STEPS[i]]
                        break
            info.update(data or dict(status='UNAVAILABLE'))
            details.append(info)
            status=info['status']
            counts[status]+=1
            price={'STOPPED':p['stop'],'TARGET':p['target'],'EXPIRED':D(bar['close'])}.get(status)
            if price:
                value=s.h.net(p['trigger'],price,5)
                lo+=(value-s.h.net(p['trigger'],p['stop'],5))/r['n']
                hi+=(value-max(0,s.h.net(p['trigger'],p['target'],5)))/r['n']
        output[name]=dict(counts=dict(counts),bounds=[lo,hi],updates=details)
        # Reconstruct each complete path in time order, without pooling capital across venues.
        revised={e['id']:e['revised'] for e in r['paths']}
        revised.update({e['id']:e['status'] for e in details})
        if all(x in ('TARGET','STOPPED','EXPIRED') for x in revised.values()):
            from tools.m06_paths import selected
            v,i,_=r['paths'][0]['id'].split('-')
            data=streams[v,'SOL',i]
            step=s.STEPS[i]
            mid=(next(s.pages(step,999))[0]+s.END)//2
            data={t:b for t,b in data.items() if t>=mid}
            trades=[]
            for t,p,result in selected(data,step):
                if result['outcome']=='INDETERMINATE':
                    label=revised[f'{v}-{i}-{t}']
                    price={'TARGET':p['target'],'STOPPED':p['stop'],'EXPIRED':D(data[t]['close'])}[label]
                    result=dict(outcome=label,entry=p['trigger'],exit=price)
                trades.append(dict(state='CANDIDATE',**result))
            s.require(len(trades)==r['n'] and len(data)==(s.END-mid)//step,'GRID')
            trades.extend([dict(state='ABSTAIN')]*(len(data)-34-len(trades)))
            bench=D(data[mid+34*step]['open']),D(data[s.END-step]['close'])
            output[name]['portfolio']=s.h.summary(trades,5,bench)
    return dict(records=sources,series=output)


if __name__=='__main__':
    print(json.dumps(refine(),default=str,indent=2))
