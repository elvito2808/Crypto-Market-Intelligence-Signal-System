import json,gzip,hashlib,sys
from pathlib import Path
from decimal import Decimal as D,getcontext
from collections import Counter,defaultdict
getcontext().prec=34
p,source=map(Path,sys.argv[1:])
manifest=json.loads((p/'manifest.json').read_text())
symbols=set(f.stem.split('.')[0] for f in (p/'development').glob('*.jsonl.gz'))-{'marks','opportunities','executions'}
assert len(symbols)==19
families={f'S0{i}' for i in range(1,6)}
variants={f+v for f in families for v in 'BLH'}
hourly={f+'-1h' for f in families}
scenarios={'base':D('.001'),'cost-1.5':D('.0015'),'cost-2':D('.002'),'latency-30':D('.001'),'latency-60':D('.001')}
def rows(path):
 with gzip.open(path,'rt') as f:
  for line in f: yield json.loads(line)
def eq(x,y):
 x,y=D(x),D(y)
 assert abs(x-y)<=max(abs(x),abs(y),D(1))*D('1e-27'),(x,y)
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
assert sha(p/'manifest.json')=='9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537'
assert set(manifest['artifacts'])=={str(f.relative_to(p)) for f in p.rglob('*') if f.is_file() and f.name != 'manifest.json'}
assert all(sha(p/f)==h for f,h in manifest['artifacts'].items())
source_manifest=source/'manifest.json'
assert sha(source_manifest)==manifest['manifest_sha256']
source_hashes=json.loads(source_manifest.read_text())['artifacts']
assert all(sha(source/f'canonical/{s}/30m.jsonl')==source_hashes[f'canonical/{s}/30m.jsonl'] for s in symbols)
for phase in ('development','validation'):
 start,end=(manifest['partitions'][phase][k] for k in ('start','end'))
 allowed={'simple','range'}|(variants if phase=='development' else set())
 names=allowed|hourly|{'cash'}
 triggers={}
 for s in symbols:
  count=0
  for t,status,dec in rows(p/phase/(s+'.jsonl.gz')):
   count+=1
   assert t==start+count*1800 and t<end-43200
   assert set(status)==allowed|(hourly if t%3600==0 else set())
   assert set(dec)=={k for k,v in status.items() if v=='TRIGGERED'}
   for name,d in dec.items():
    key=(name,s,d['id'])
    assert key not in triggers and len(d['id'])==64
    assert D(d['stop'])<D(d['entry'])<D(d['target'])
    triggers[key]=(t,d)
  assert count==(end-start)//1800-25
 books={(n,c):{'cash':D(10000),'pos':{},'events':Counter(),'turnover':D(0),'peak':D(10000),'dd':D(0),'prev':D(10000),'day':{},'pnl':D(0),'exposure':0,'trades':0} for n in names for c in scenarios}
 report=json.loads((p/(phase+'.json')).read_text())
 assert set(report['portfolios'])==names
 seen=set(); event_rows=defaultdict(list); skips={}
 for n,c,e in rows(p/phase/'executions.jsonl.gz'):
  typ=e['event']; key=(n,e['symbol'],e['id'])
  assert key in triggers and (n,c) in books
  t,d=triggers[key]
  if typ in ('ENTRY','NONFILL'):
   assert e['time']==t and (key,c) not in seen; seen.add((key,c))
  else:
   assert typ=='EXIT' and e['entry_at']==t and t<=e['exit_at']<=end
  if e['event']=='NONFILL' and e['reason'] in ('SYMBOL_CAP','POSITION_CAP','CASH'):
   skips[(n,c,e['id'])]=e
  bar=(e['exit_at']-1800 if e.get('reason') in ('STOP','BOTH_STOP','TARGET') else e['exit_at']) if typ=='EXIT' else t
  assert start<=bar<end
  event_rows[bar].append((n,c,e))
 assert len(seen)==5*len(triggers)
 prices={}
 for s in symbols:
  path=source/'canonical'/s/'30m.jsonl'
  with path.open() as f:
   for line in f:
    a=json.loads(line); t=a[0]
    if t>end: raise AssertionError('read beyond allowed phase')
    if t>start: prices.setdefault(t,{})[s]=tuple(map(D,a[1:5]))
    if t==end: break
 assert len(prices)==(end-start)//1800 and all(set(x)==symbols for x in prices.values())
 total=Counter()
 for i,(closed,marks) in enumerate(rows(p/phase/'marks.jsonl.gz'),1):
  assert closed==start+i*1800 and set(marks)=={n+'/'+c for n,c in books}
  bar=closed-1800; price=prices[closed]
  for n,c,e in event_rows.pop(bar,[]):
   b=books[n,c]; s=e['symbol']; typ=e['event']; cost=scenarios[c]; t,d=triggers[n,s,e['id']]
   b['events'][typ+':'+e.get('reason','FILLED')]+=1
   total[typ]+=1
   b['turnover']+=D(e.get('turnover',0))
   if typ=='ENTRY':
    assert not c.startswith('latency') and s not in b['pos'] and len(b['pos'])<5
    qty,buy,fee,ref,eqty,risk=(D(e[k]) for k in ('qty','buy','fee','ref','marked_equity','risk'))
    assert qty>0 and risk>0 and ref==price[s][0]
    eq(buy,ref*(1+cost)); eq(fee,qty*buy*cost);eq(e['turnover'],qty*buy)
    equity=b['cash']+sum(q*price[x][0]*(1-cost)**2 for x,(q,_,_,_,_) in b['pos'].items())
    eq(eqty,equity)
    loss=buy*(1+cost)-D(d['stop'])*(1-cost)**2
    eq(risk,qty*loss); eq(qty,min(D(500)/buy,max(D(0),equity)*D('.005')/loss))
    payment=qty*buy+fee; assert payment<=b['cash']
    b['cash']-=payment; b['pos'][s]=(qty,payment,risk,e['id'],t)
   elif typ=='EXIT':
    qty,payment,risk,ident,t0=b['pos'].pop(s)
    assert ident==e['id'] and t0==e['entry_at']
    sell,fee,ref,pnl=(D(e[k]) for k in ('sell','fee','ref','pnl'))
    eq(sell,ref*(1-cost));eq(fee,sell*qty*cost);eq(e['turnover'],sell*qty);eq(pnl,sell*qty-fee-payment);eq(e['risk_units'],pnl/risk)
    reason=e['reason'];o,h,l,close=price[s];stop,target=D(d['stop']),D(d['target'])
    if reason in ('STOP','BOTH_STOP'): assert ref==stop and l<=stop and ((h>=target)==(reason=='BOTH_STOP'))
    elif reason=='TARGET': assert ref==target and h>=target and l>stop
    elif reason=='GAP_STOP': assert ref==o and o<=stop
    elif reason=='GAP_TARGET': assert ref==target and o>=target
    elif reason in ('TIME','CLOSE_RULE'): assert ref==o and stop<o<target
    else: raise AssertionError(reason)
    b['cash']+=sell*qty-fee; b['pnl']+=pnl; b['trades']+=1
   elif c.startswith('latency'): assert e['reason']=='EXPIRED' and e['observed_at']==t+int(c.split('-')[1])*60
  for (n,c),b in books.items():
   val,num=marks[n+'/'+c];cost=scenarios[c]
   assert num==len(b['pos'])<=5
   expected=b['cash']+sum(q*price[s][3]*(1-cost)**2 for s,(q,_,_,_,_) in b['pos'].items())
   eq(val,expected); v=D(val);b['peak']=max(v,b['peak']);b['dd']=max(b['dd'],1-v/b['peak']);b['exposure']+=num
   if closed%86400==0:
    b['day'][str(closed)]=v/b['prev']-1;b['prev']=v
 assert i==(end-start)//1800 and not event_rows
 for (n,c),b in books.items():
  expected=report['portfolios'][n][c]
  assert not b['pos'] and expected['unresolved']==expected['marks_missing']==0
  assert b['trades']==expected['resolved'] and dict(b['events'])==expected['events']
  assert b['day'].keys()==expected['daily'].keys()
  for k,v in b['day'].items():eq(v,expected['daily'][k])
  eq(sum(b['day'].values())/len(b['day']),expected['daily_mean']);eq(b['dd'],expected['max_drawdown']);eq(b['turnover'],expected['turnover']);eq(b['cash']-10000,expected['pnl']);eq(b['pnl'],expected['pnl']);eq(D(b['exposure'])/i,expected['mean_positions'])
 agg=defaultdict(lambda:{'resolved':0,'unresolved':0,'pnl':D(0)})
 for n,c,e,counter in rows(p/phase/'opportunities.jsonl.gz'):
  assert skips.pop((n,c,e['id']))==e and e['id']==counter['id'] and e['symbol']==counter['symbol']
  assert e['time']==counter['entry_at'] and e['time']<=counter.get('exit_at',counter.get('time'))<=end
  k=n+'/'+c+'/'+e['reason'];a=agg[k]
  if 'pnl' in counter:a['resolved']+=1;a['pnl']+=D(counter['pnl'])
  else:a['unresolved']+=1
 assert not skips and agg.keys()==report['opportunities'].keys()
 for k,a in agg.items():
  b=report['opportunities'][k];assert a['resolved']==b['resolved'] and a['unresolved']==b['unresolved'];eq(a['pnl'],b['pnl'])
 print(phase,'grid',i-25,'triggers',len(triggers),'portfolio/scenarios',len(books),'events',dict(total),'marks',i*len(books),'opportunities',sum(v['resolved']+v['unresolved'] for v in agg.values()),flush=True)
 if phase=='development':
  rejections={}
  for n in variants:
   a=report['portfolios'][n]['base']; reasons=[]
   if a['resolved']<100:reasons.append('TRADE_FLOOR')
   if D(a['daily_mean'])<=0:reasons.append('NONPOSITIVE_OR_UNDEFINED_MEAN')
   if D(a['max_drawdown'])>D('.15'):reasons.append('DRAWDOWN')
   assert 'NONPOSITIVE_OR_UNDEFINED_MEAN' in reasons
   rejections[n]=reasons
selection=json.loads((p/'selection.json').read_text());result=json.loads((p/'results.json').read_text())
assert selection['rejected']==result['rejected']==rejections and selection['choices']==result['development']==dict.fromkeys(families)
assert all(x=={'variant':None,'passed':False,'reasons':['NO_DEVELOPMENT_SELECTION']} for x in result['validation'].values()) and set(result['validation'])==families
assert sha(p/'results.json')=='39d4b1fd9dbd133f7c104d6b692f270b4eba7952104ab47a21b08dcad1ac2586'
assert sha(p/'selection.json')=='153d96ddeeb185afbcbb20b2a65788b8476b41620893cb42d9c746a67df016c7'
assert result['final_holdout']=='DENIED' and result['production_authorized'] is False
print('ALL PASSED; selection 0/15; holdout denied')
