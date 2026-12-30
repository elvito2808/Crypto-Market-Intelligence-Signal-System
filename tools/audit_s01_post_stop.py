"""Audit frozen S01B base-cost entries/exits and subsequent Development-only target touches."""
import json,gzip,hashlib,sys
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal as D,getcontext
from statistics import median
getcontext().prec=34
root,source,dest=map(Path,sys.argv[1:])
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
 with gzip.open(p,'rt') as f:
  for line in f: yield json.loads(line)
def equal(x,y):
 assert abs(x-y)<=max(D(1),abs(x),abs(y))*D('1e-27'),(x,y)
manifest=root/'manifest.json'
assert sha(manifest)=='9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537'
m=json.loads(manifest.read_text())
assert m['final_holdout']=='DENIED'
start,end=(m['partitions']['development'][k] for k in ('start','end'))
assert (start,end)==(1767052800,1785974400)
assert sha(source/'manifest.json')==m['manifest_sha256']
sm=json.loads((source/'manifest.json').read_text())
assert sha(root/'development/executions.jsonl.gz')==m['artifacts']['development/executions.jsonl.gz']
symbols=sorted(sm['symbols'])
assert len(symbols)==19
pending={};trades=[]
for n,c,e in rows(root/'development/executions.jsonl.gz'):
 if (n,c)!=('S01B','base'):continue
 k=e['symbol'],e['id']
 if e['event']=='ENTRY':
  assert k not in pending;pending[k]=e
 elif e['event']=='EXIT':
  a=pending.pop(k);assert a['time']==e['entry_at'];trades.append((a,e))
 else:assert e['event']=='NONFILL'
assert not pending and len(trades)==583
needed={(a['symbol'],a['time']):a['id'] for a,e in trades}
assert len(needed)==583
signals={}; price={}
for s in symbols:
 label=f'development/{s}.jsonl.gz'
 assert sha(root/label)==m['artifacts'][label]
 for t,status,d in rows(root/label):
  if (s,t) not in needed:continue
  assert start<t<end and status['S01B']=='TRIGGERED'
  q=d['S01B'];assert q['id']==needed[s,t]
  signals[s,t]=q
 label=f'canonical/{s}/30m.jsonl'
 assert sha(source/label)==sm['artifacts'][label]
 with (source/label).open() as f:
  for line in f:
   t,o,h,l,c,v=json.loads(line)
   assert t<=end,'past development boundary'
   if t>start:price[s,t]=tuple(map(D,(o,h,l,c)))
   if t==end:break
assert len(signals)==583
stats=Counter(); hit_high=Counter();hit_close=Counter()
stopped=[]; times=defaultdict(list); returns=defaultdict(list); entry_gap=[]; stop_pct=[];target_pct=[];net_rr=[]
first5_adverse=[]; stopped_samebar=0;first5_by_reason=Counter();hit8=0
for a,e in trades:
 s=a['symbol'];t=a['time'];u=e['exit_at'];kind=e['reason'];q=signals[s,t]
 assert start<t<=u<end and 0<=u-t<=8*3600 and (u-t)%1800==0
 E,stop,target,inv=map(D,(q['entry'],q['stop'],q['target'],q['invalidate']))
 ev=q['evidence'];atr=D(ev['atr'])
 assert ev['up'] and ev['trend'] and D(ev['c'])>D(ev['h']) and D(ev['prev'])<=D(ev['hprev']) and D(ev['rv'])>=D('1.5')
 assert E==D(ev['c']) and inv==D(ev['h'])
 equal(stop,E-D('1.5')*atr);equal(target,E+2*(E-stop))
 ref,buy=map(D,(a['ref'],a['buy']))
 assert ref==price[s,t+1800][0] and ref>max(stop,inv) and ref<target and stop<buy<target
 equal(buy,ref*D('1.001'))
 loss=buy*D('1.001')-stop*D('.999')**2;reward=target*D('.999')**2-buy*D('1.001')
 assert reward>=loss>0
 entry_gap.append((ref/E-1)*100);stop_pct.append((1-stop/buy)*100);target_pct.append((target/buy-1)*100);net_rr.append(reward/loss)
 stats[kind]+=1
 group='stop' if kind in ('STOP','GAP_STOP','BOTH_STOP') else 'target' if kind in ('TARGET','GAP_TARGET') else 'time'
 assert kind in ('STOP','GAP_STOP','BOTH_STOP','TARGET','GAP_TARGET','TIME')
 if kind in ('TARGET','GAP_TARGET'):
  assert D(e['ref'])==target
  assert (price[s,u][1]>=target and price[s,u][2]>stop) if kind=='TARGET' else price[s,u+1800][0]>=target
 elif kind=='TIME':
  assert u==t+8*3600 and D(e['ref'])==price[s,u+1800][0]
 elif kind in ('STOP','BOTH_STOP'):assert D(e['ref'])==stop
 else:assert D(e['ref'])==price[s,u+1800][0]
 pnl=D(e['pnl']);minutes=(u-t)//60
 times['all'].append(minutes);times[group].append(minutes)
 returns[group].append(pnl);returns['all'].append(pnl)
 if group=='stop':
  stopped.append((a,e))
  # STOP is timestamped at the stop candle close; GAP_STOP at opening.
  # Exclude stop candle for intrabar stop, but include candle starting at gap exit.
  assert u+5*1800<=end
  if kind!='GAP_STOP':
   o,h,l,c=price[s,u]
   assert l<=stop
   if h>=target:stopped_samebar+=1
  else:assert price[s,u+1800][0]<=stop
  hh=cc=None;lower=None
  for i in range(1,6):
   o,h,l,c=price[s,u+i*1800]
   if hh is None:
    if h>=target:
     hh=i
     if lower is not None:first5_adverse.append(max(D(0), (1-lower/stop)*100))
     else:first5_adverse.append(D(0))
     first5_by_reason[kind]+=1
    else:lower=l if lower is None else min(lower,l)
   if cc is None and c>=target:cc=i
  hit_high[hh or 0]+=1;hit_close[cc or 0]+=1
  # Count price reaching target within original entry deadline, even when stop earlier.
  if any(price[s,v][1]>=target for v in range(u+1800,t+8*3600+1,1800)):
   hit8+=1
assert len(stopped)==330 and sum(hit_high.values())==330 and sum(hit_close.values())==330
def mean(a):return sum(map(D,a))/len(a)
def desc(a):return dict(n=len(a),mean=mean(a),median=median(a),min=min(a),max=max(a))
out=dict(schema='cmiss-p0106-s01-post-stop-v1',phase='development',variant='S01B',scenario='base',source_manifest=sha(manifest),counts=dict(stats),timing_minutes={k:desc(v) for k,v in times.items()},pnl={k:dict(sum=sum(v),mean=mean(v),wins=sum(x>0 for x in v),losses=sum(x<0 for x in v)) for k,v in returns.items()},entry_reference_gap_pct=desc(entry_gap),stop_distance_from_buy_pct=desc(stop_pct),target_distance_from_buy_pct=desc(target_pct),net_reward_risk_at_entry=desc(net_rr),post_stop={'first_high_hit_candle':dict(sorted(hit_high.items())),'first_close_hit_candle':dict(sorted(hit_close.items())),'within_original_8h_entry_deadline':hit8,'same_stop_candle_high_at_target':stopped_samebar,'post_stop_5_hit_by_exit_reason':dict(first5_by_reason),'maximum_further_adverse_in_completed_pre_hit_bars_pct_from_stop':desc(first5_adverse) if first5_adverse else None,'complete_pre_hit_bars_below_stop':sum(x>0 for x in first5_adverse)},production_authorized=False)
with dest.open('x') as f:json.dump(out,f,default=str,indent=2,sort_keys=True);f.write('\n')
print(json.dumps(out,default=str,indent=2))
