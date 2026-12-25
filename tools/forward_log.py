"""Private append-only plan reviews and observation checkpoints for local.py."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import re
import time
import zlib
from urllib.request import build_opener
from tools import forward as fw, outlook, incremental, indicators, market_data, recorder, selected
from tools.kucoin import utc
from tools.m05_public import NoRedirect

ERRORS=(ValueError,TypeError,ArithmeticError,LookupError,OSError,EOFError,AttributeError,zlib.error)


def digest(value):
    return sha256(recorder.encode(value)).hexdigest()


def register(path,source):
    from tools.analyze import decode
    with Path(source).open('rb') as f:
        raw=f.read(8193)
    if len(raw)>8192:
        raise ValueError('REVIEW_SIZE')
    data=decode(raw.decode('utf-8-sig'))
    if not isinstance(data,dict) or set(data)!={'analysis_id','decision','forecast','watch','reasons'}:
        raise ValueError('REVIEW_FIELDS')
    key=data['analysis_id']
    if not isinstance(key,str) or not re.fullmatch('CMISS-[0-9a-f]{12}',key):
        raise ValueError('ID')
    saved=recorder.read(path/(key+'.json.gz'))
    r=saved['analysis']
    plan=r['forward_plan']
    if (saved['split']!='evaluation' or plan['status']!='FROZEN' or plan['analysis_id']!=key
            or plan['version'] not in (fw.VERSION,outlook.VERSION)):
        raise ValueError('NO_PLAN')
    if not isinstance(data['forecast'],dict) or set(data['forecast'])!=set(plan['forecast']) or not all(
            x in fw.DIRECTIONS for x in data['forecast'].values()):
        raise ValueError('FORECAST')
    for field,allowed in [('watch',set(plan['scenarios'])-{'shadow','price_shadow'}),
                          ('reasons',{'TREND','VOLUME','SUPPORT','MOMENTUM','LIQUIDITY','NEWS',
                                      'MACRO','DERIVATIVES','SUPPLY','NETWORK','RISK','GAPS'})]:
        values=data[field]
        if (not isinstance(values,list) or not all(isinstance(x,str) for x in values) or len(values)!=len(set(values)) or
                not set(values)<=allowed or (field=='reasons' and not values)):
            raise ValueError('REVIEW_VALUES')
    if data['decision'] not in ('WAIT','INSUFFICIENT_DATA',plan['decision']):
        raise ValueError('UNSUPPORTED_ACTION')
    now=time.time()
    if not indicators.stamp(plan['recorded_at'])<=now<indicators.stamp(plan['start']):
        raise ValueError('REVIEW_CLOSED')
    recorder.write(path/('host-'+key+'.json.gz'),dict(data,registered_at=utc(now),plan_hash=digest(plan)))


def fetch(base,frame,start,end,now,cache):
    q=market_data.Query(base,'USDT',frame,start,end,now)
    provider=market_data.KuCoin()
    if base not in selected.REGISTRY or not 0<q.count<=provider.limit or end>now:
        raise ValueError('WINDOW')
    opener=incremental.limited_opener(cache,build_opener(NoRedirect).open)
    status,rows,_=market_data.normalize(provider.rows(q,opener),q)
    if status!='OK':
        raise ValueError('GAP')
    return rows


def observe(path,plan,retrieve,now,pool):
    key=plan['analysis_id']
    start=int(indicators.stamp(plan['start']))
    step=market_data.INTERVALS[plan['interval']]
    base=plan['asset'].split('-')[0]
    if (not re.fullmatch('CMISS-[0-9a-f]{12}',key) or base not in selected.REGISTRY
            or plan['asset']!=base+'-USDT' or plan['venue']!='kucoin'):
        raise ValueError('BINDING')
    binding=digest(plan)
    hostfile=path/('host-'+key+'.json.gz')
    host=recorder.read(hostfile) if hostfile.exists() else None
    if host and (host['plan_hash']!=binding or not indicators.stamp(plan['recorded_at'])<=
                 indicators.stamp(host['registered_at'])<start):
        raise ValueError('UNLINKED_REVIEW')
    def data(frame,left,right):
        token=(base,frame,left,right)
        if token not in pool:
            if pool.get('blocked'):
                raise ValueError('PROVIDER_UNAVAILABLE')
            cache=incremental.Cache(base,path.parent)
            cache.path=path/'cache-v1'
            try:
                bars=fetch(base,frame,left,right,now,cache)
                indicators.validate(bars,market_data.INTERVALS[frame],left,right)
            except ERRORS:
                pool['blocked']=True
                raise
            pool[token]=bars
        return pool[token]

    n=min(max(fw.HORIZONS),max(0,(now-start)//step))
    rows=[]
    finer={}
    result=dict(status='PENDING',bars=0)
    for count in range(1,n+1):
        file=path/f'p3-{key}-{count:02}.json.gz'
        if file.exists():
            item=recorder.read(file)
            if item['plan_hash']!=binding or item['host_hash']!=digest(host):
                raise ValueError('UNLINKED_RESULT')
            if item['rows'][:len(rows)]!=rows:
                raise ValueError('CHANGED_PREFIX')
            rows=item['rows']
            finer=item['finer']
            indicators.validate(rows,step,start,start+step*count)
            result=item['result']
    if len(rows)<n and retrieve:
        try:
            rows=rows+data(plan['interval'],start+len(rows)*step,start+n*step)
        except ERRORS as exc:
            return dict(plan=plan,host=host,result=dict(result,status='INSUFFICIENT_DATA',
                        error=type(exc).__name__),unmeasured_due=n-len(rows)),rows
        def fine(bar):
            key=bar['open_at']
            if step==60:
                return []
            if key not in finer:
                finer[key]=[]
                try:
                    minutes=data('1m',int(indicators.stamp(key)),int(indicators.stamp(bar['close_at'])))
                    if (D(minutes[0]['open'])==D(bar['open']) and D(minutes[-1]['close'])==D(bar['close'])
                            and max(D(x['high']) for x in minutes)==D(bar['high'])
                            and min(D(x['low']) for x in minutes)==D(bar['low'])):
                        finer[key]=minutes
                except ERRORS:
                    pass  # Keep ambiguity rather than infer an ordering.
            return finer[key]
        result=fw.evaluate(plan,rows,fine,host)
        result['minute_checks']={k:'VERIFIED' if v else 'UNAVAILABLE' for k,v in finer.items()}
        result.update(status='COMPLETE' if n==max(fw.HORIZONS) else 'PARTIAL',measured_at=utc(now))
        recorder.write(path/f'p3-{key}-{n:02}.json.gz',
                       dict(plan_hash=binding,host_hash=digest(host),finer=finer,rows=rows,result=result))
    return dict(plan=plan,host=host,result=result,unmeasured_due=n-len(rows)),rows


def summary(items):
    paired=defaultdict(Counter)
    scenario_pairs=defaultdict(Counter)
    observations=defaultdict(Counter)
    groups=defaultdict(list)
    forecast=defaultdict(Counter)
    for item in items:
        p,r,h=item['plan'],item['result'],item['host']
        prefix='/'.join((p['version'],p['method'],p['asset'],p['interval'],p['regime']))
        if 'baseline' in r:
            old=r['baseline']['scenarios']
            new=r['scenarios']
            for name in sorted(set(old)|set(new)):
                if name=='price_shadow':
                    continue
                first=old.get(name,{}).get('status','OMITTED')
                second=new.get(name,{}).get('status','OMITTED')
                scenario_pairs[prefix+'/'+name][first+' / '+second]+=1
        for horizon,row in r.get('forecast',{}).items():
            base=r.get('baseline',{}).get('forecast',{}).get(horizon)
            if base:
                pair=paired[prefix+'/'+horizon]
                if 'UNKNOWN' in (base['model'],row['model']):
                    pair['unscored']+=1
                else:
                    pair['n']+=1
                    pair['v1_correct']+=int(base['model']==row['actual'])
                    pair['v2_correct']+=int(row['model']==row['actual'])
            for source in ('model','host') if h else ('model',):
                label=row[source]
                counts=forecast[prefix+'/'+source+'/'+horizon]
                counts['unknown' if label=='UNKNOWN' else 'correct' if label==row['actual'] else 'wrong']+=1
        for name,value in r.get('scenarios',{}).items():
            if name=='price_shadow':
                observations[prefix+'/price_shadow'][value['status']]+=1
                continue
            if name=='range' and 'range_quality' in p:
                observations[prefix+'/range/'+p['range_quality']['grade']][value['status']]+=1
            for i,leg in enumerate(value.get('targets') or [value],1):
                suffix=name+'/'+str(i)
                groups[prefix+'/scenario/'+suffix].append(leg)
                if h and name in h['watch']:
                    groups[prefix+'/host_watch/'+suffix].append(leg)
        if 'benchmark' in r:
            b=r['benchmark']
            for source,decision in [('model',p['decision'])]+([('host',h['decision'])] if h else []):
                if decision=='INSUFFICIENT_DATA':
                    continue
                ret=D(b['buy_hold_net_pct'])
                if decision=='WAIT':
                    value=dict(status='MISSED' if ret>0 else 'AVOIDED' if ret<0 else 'FLAT',net_pct=str(-ret))
                elif decision=='EXIT':
                    value=dict(status='EXIT_VS_HOLD',net_pct=b['exit_advantage_pct'])
                else:
                    value=dict(status='BUY_AND_HOLD',net_pct=str(ret))
                groups[prefix+'/'+source+'/'+decision].append(value)
            for control in p['controls']:
                groups[prefix+'/control/'+control].append(dict(status='WITH',net_pct=b['buy_hold_net_pct']))
    # Same frozen buy-and-hold counterfactual for exposed and unexposed samples.
    for key in list(groups):
        if '/control/' not in key:
            continue
        prefix,control=key.split('/control/')
        for item in items:
            p=item['plan']
            if (prefix=='/'.join((p['version'],p['method'],p['asset'],p['interval'],p['regime']))
                    and control not in p['controls'] and 'benchmark' in item['result']):
                groups[key].append(dict(status='WITHOUT',net_pct=item['result']['benchmark']['buy_hold_net_pct']))
    def stats(rows):
        values=[D(v['net_pct']) for v in rows if 'net_pct' in v]
        wins=[v for v in values if v>0]
        losses=[-v for v in values if v<0]
        def avg(xs):
            return sum(xs)/len(xs) if xs else None
        return dict(counts=dict(Counter(v['status'] for v in rows)),n=len(values),
                    win_pct=str(100*D(len(wins))/len(values)) if values else None,
                    expectancy_pct=str(avg(values)) if values else None,
                    break_even_pct=str(100*avg(losses)/(avg(wins)+avg(losses))) if wins and losses else None)
    metrics={}
    for key,rows in groups.items():
        if '/control/' in key:
            metrics[key]={side:stats([x for x in rows if x['status']==side]) for side in ('WITH','WITHOUT')}
        else:
            metrics[key]=stats(rows)
    for counts in forecast.values():
        n=counts['correct']+counts['wrong']
        counts['evaluated']=n
        counts['accuracy_pct']=str(100*D(counts['correct'])/n) if n else None
    return dict(paired_direction=dict(paired),paired_scenarios=dict(scenario_pairs),
                observations=dict(observations),direction=dict(forecast),groups=metrics,
                descriptive_only=True,overlap_possible=True)


def collect(path,samples,retrieve=False,now=None):
    now=int(time.time() if now is None else now)
    items=[]
    charts=[]
    pool={}
    for sample in sorted(samples,key=lambda x:x['recorded_at']):
        plan=sample.get('forward_plan')
        if not plan or plan.get('status')!='FROZEN' or plan.get('version') not in (fw.VERSION,outlook.VERSION):
            continue
        try:
            item,rows=observe(path,plan,retrieve,now,pool)
        except ERRORS as exc:
            item,rows=dict(plan=plan,host=None,result=dict(status='INSUFFICIENT_DATA',error=type(exc).__name__)),[]
        items.append(item)
        charts.append((plan,rows,dict(item['result'],registered_forecast=(item.get('host') or {}).get('forecast',{}))))
        sample['forward_result']=item['result']
        sample['host_review']=item['host']
        sample['unmeasured_due']=item.get('unmeasured_due')
    return summary(items),charts
