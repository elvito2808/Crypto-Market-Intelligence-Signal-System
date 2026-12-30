"""Development-only diagnostic of frozen P04 evidence; no signal generation or tuning."""
import gzip, json, hashlib, sys
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal as D, getcontext
getcontext().prec=34
root=Path(sys.argv[1])
dest=Path(sys.argv[2])
def sha(path):
 with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
manifest=root/'manifest.json'
assert sha(manifest)=='9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537'
m=json.loads(manifest.read_text())
assert m['revision']=='b305fa0e8075ff54b63fc52f9ff5b90f5df588c2' and m['final_holdout']=='DENIED'
start,end=(m['partitions']['development'][k] for k in ('start','end'))
for f in ('development.json','development/executions.jsonl.gz'):
 assert sha(root/f)==m['artifacts'][f]
report=json.loads((root/'development.json').read_text())
candidates={f'S0{i}{v}' for i in range(1,6) for v in 'BLH'}
scenarios={'base','cost-1.5','cost-2','latency-30','latency-60'}
def empty():
 return dict(trades=0,wins=0,gross=D(0),net=D(0),fees=D(0),friction=D(0),hours=D(0),mfe=D(0),mae=D(0),positive_mfe_net_loss=0)
def accumulate(a,gross,net,fee,friction,hours,mfe,mae):
 a['trades']+=1
 a['wins']+=net>0
 for k,v in zip(('gross','net','fees','friction','hours','mfe','mae'),(gross,net,fee,friction,hours,mfe,mae)):a[k]+=v
 a['positive_mfe_net_loss']+=(mfe>0 and net<0)
def close(a,b):
 assert abs(D(a)-D(b))<=max(D(1),abs(D(a)),abs(D(b)))*D('1e-27'),(a,b)
pending={}
totals=defaultdict(empty)
groups=defaultdict(lambda:defaultdict(empty))
counts=defaultdict(Counter)
with gzip.open(root/'development/executions.jsonl.gz','rt') as f:
 for line in f:
  name,scenario,e=json.loads(line)
  if name not in candidates or scenario!='base':continue
  typ=e['event']; ident=(name,e['symbol'],e['id'])
  counts[name][typ+':'+e.get('reason','FILLED')]+=1
  if typ=='ENTRY':
   assert ident not in pending and start<e['time']<end
   pending[ident]=e
  elif typ=='EXIT':
   entry=pending.pop(ident)
   assert entry['time']==e['entry_at'] and entry['time']<=e['exit_at']<=end
   qty=D(entry['qty']);buy=D(entry['buy']);sell=D(e['sell'])
   gross=qty*(D(e['ref'])-D(entry['ref']))
   fee=D(entry['fee'])+D(e['fee'])
   friction=qty*((buy-D(entry['ref']))+(D(e['ref'])-sell))
   net=D(e['pnl'])
   close(gross-fee-friction,net)
   vals=(gross,net,fee,friction,D(e['exit_at']-e['entry_at'])/3600,D(e['mfe']),D(e['mae']))
   accumulate(totals[name],*vals)
   for cat,key in [('symbol',e['symbol']),('regime',e['regime']),('exit_reason',e['reason'])]:
    accumulate(groups[name,cat][key],*vals)
  else:assert typ=='NONFILL'
assert not pending
def summarize(a):
 n=a['trades']
 return {**a,'gross_per_trade':a['gross']/n,'net_per_trade':a['net']/n,'mean_hours':a['hours']/n,'mean_mfe':a['mfe']/n,'mean_mae':a['mae']/n,'win_rate':D(a['wins'])/n}
out={}
for name in sorted(candidates):
 p=report['portfolios'][name]
 a=totals[name];b=p['base']
 assert a['trades']==b['resolved'] and dict(counts[name])==b['events']
 close(a['net'],b['pnl']);close(a['net']/a['trades'],b['expectancy'])
 close(a['mfe']/a['trades'],b['mfe']);close(a['mae']/a['trades'],b['mae'])
 for cat in ('symbol','regime','exit_reason'):
  g=groups[name,cat]
  assert sum(v['trades'] for v in g.values())==a['trades']
  close(sum(v['net'] for v in g.values()),a['net'])
  if cat!='exit_reason':
   assert set(g)==set(b['by_'+cat])
   for key,val in g.items():
    assert val['trades']==b['by_'+cat][key]['trades'];close(val['net'],b['by_'+cat][key]['pnl'])
 out[name]={'base':summarize(a),'daily_mean':b['daily_mean'],'drawdown':b['max_drawdown'],'profit_factor':b['profit_factor'],'nonfills':{k.split(':')[1]:v for k,v in counts[name].items() if k.startswith('NONFILL:')},'sensitivity':{s:{k:p[s][k] for k in ('pnl','daily_mean','resolved','max_drawdown')} for s in sorted(scenarios)},'groups':{cat:{key:summarize(val) for key,val in sorted(groups[name,cat].items())} for cat in ('symbol','regime','exit_reason')},'opportunities':{key.split('/')[-1]:v for key,v in report['opportunities'].items() if key.startswith(name+'/base/')}}
comparators={name:{k:s['base'][k] for k in ('pnl','daily_mean','resolved','max_drawdown')} for name,s in report['portfolios'].items() if name not in candidates}
overlap={k:v for k,v in report['overlap'].items() if all(n.endswith('B') for n in k.split('/'))}
data={'schema':'cmiss-p01-05-diagnostic-v1','source_revision':m['revision'],'manifest_sha256':sha(manifest),'phase':'development','partition':{'start':start,'end':end},'definitions':{'gross':'same-quantity same-entry/exit reference prices, no execution friction/fees; NOT a zero-cost strategy replay','net':'actual frozen simulated net P&L','friction':'difference between reference and modeled execution prices times executed quantity','groups':'descriptive slices only, not selection or filters','positive_mfe_net_loss':'net loss despite positive reported MFE relative to modeled buy, not proof of achievable alternative exit'},'variants':out,'comparators':comparators,'base_overlap':overlap,'production_authorized':False}
with dest.open('x') as f:json.dump(data,f,default=str,sort_keys=True,indent=2);f.write('\n')
print('15 variants reconciled; DEVELOPMENT only; exit 0')
for n,d in out.items():
 a=d['base']; print(n,a['trades'],*[round(D(a[k]),2) for k in ('gross','net','fees','friction')],round(D(d['drawdown'])*100,2),round(D(d['daily_mean'])*100,5))
