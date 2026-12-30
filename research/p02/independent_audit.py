import base64, hashlib, json
from pathlib import Path
from decimal import Decimal as D, localcontext
from datetime import datetime, timezone
from collections import Counter

import sys
if not __debug__:
 raise RuntimeError('Assertions must be enabled')
root=Path(sys.argv[1]).resolve()
S,E,step=1758412800,1798588800,1800
eval_start=S+100*86400
syms='BTC ETH SOL BNB ADA LINK XRP TRX DOGE LTC SUI HBAR UNI ICP ARB FIL VET SEI TIA'.split()
sha=lambda b:hashlib.sha256(b).hexdigest()
M=json.loads((root/'manifest.json').read_bytes())
assert sha((root/'manifest.json').read_bytes())=='195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72'
assert set(M['artifacts'])=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file() and f.name!='manifest.json'}
assert len(M['artifacts'])==570
for rel,digest in M['artifacts'].items():
 assert sha((root/rel).read_bytes())==digest,rel
assert M['interval']==[S,E] and M['evaluation_start']==eval_start and M['production_authorized'] is False
assert M['source']=='https://api.kucoin.com/api/v1/market/candles'
assert M['schema']=='cmiss-p02-1'
assert set(M['symbols'])==set(syms)
pages={(p['pair'],p['start']):p for p in M['pages']}
assert len(pages)==len(M['pages'])==437
counts=Counter()
times=[]
cut=eval_start+10*3600+1800
for sym in syms:
 rows={}
 for a in range(S,E,1000*step):
  b=min(a+1000*step,E)
  p=pages[sym+'-USDT',a]
  assert p['end']==b and p['state']=='OK' and len(p['attempts'])==1
  meta=p['attempts'][0]
  r=json.loads((root/meta['file']).read_bytes())
  assert {k:v for k,v in r.items() if k!='body'}=={k:v for k,v in meta.items() if k!='file'}
  assert r['request']==dict(symbol=sym+'-USDT',type='30min',startAt=a,endAt=b-1)
  assert r['state']=='OK' and r['http']==200 and r['code']=='200000' and r['failure'] is None
  assert r['source']==M['source'] and r['schema']==M['schema']
  t=datetime.fromisoformat(r['retrieved_at'])
  assert t.utcoffset().total_seconds()==0 and t.timestamp()>=E
  times.append(t)
  body=base64.b64decode(r['body'],validate=True)
  assert sha(body)==r['body_sha256']
  raw=json.loads(body)
  assert raw['code']=='200000'
  data=raw['data']
  assert [int(x[0]) for x in data]==list(range(b-step,a-step,-step))
  for x in data:
   assert len(x)==7 and all(type(v) is str for v in x)
   ts=int(x[0])+step
   o,c,h,l,v,q=map(D,x[1:])
   assert all(n.is_finite() for n in (o,c,h,l,v,q)) and 0<l<=min(o,c)<=max(o,c)<=h and v>=0 and q>=0
   assert ts not in rows
   rows[ts]=(o,h,l,c,v,q)
  counts['pages']+=1
 stamps=list(range(S+step,E+1,step))
 assert sorted(rows)==stamps
 assert len(stamps)==22320
 audit=json.loads((root/'audit'/f'{sym}.json').read_bytes())
 assert audit['missing_open_intervals']==audit['rejected']==[]
 assert len(audit['windows'])==23
 for w,a in zip(audit['windows'],range(S,E,1000*step)):
  b=min(a+1000*step,E)
  assert w==dict(start=a,end=b,order='descending',received=(b-a)//step,absent=[])
 for label,n in [('30m',1),('1h',2),('4h',8)]:
  with localcontext() as ctx:
   ctx.prec=100
   expected=[]
   for i in range(0,len(stamps),n):
    chunk=stamps[i:i+n]
    vals=[rows[t] for t in chunk]
    assert len(chunk)==n and chunk[-1]%(step*n)==0
    expected.append((chunk[-1],vals[0][0],max(v[1] for v in vals),min(v[2] for v in vals),vals[-1][3],sum(v[4] for v in vals),sum(v[5] for v in vals)))
  p=root/'canonical'/sym
  norm=[json.loads(line) for line in (p/f'{label}.jsonl').read_text().splitlines()]
  turn=[json.loads(line) for line in (p/f'{label}.turnover.jsonl').read_text().splitlines()]
  assert len(norm)==len(turn)==len(expected)
  for a,b,c in zip(norm,turn,expected):
   assert len(a)==6 and len(b)==2 and type(a[0]) is int and type(b[0]) is int and all(type(v) is str for v in a[1:]+b[1:])
   assert a[0]==b[0]==c[0] and tuple(map(D,a[1:]+b[1:]))==c[1:]
  ends=[v[0] for v in expected]
  assert sum(t<=eval_start for t in ends)>=600
  assert max(t for t in ends if t<=cut)==cut-cut%(step*n)
  counts[label]+=len(expected)
 summary=M['symbols'][sym]
 assert summary==dict(expected=22320,received=22320,valid=22320,rejected=0,missing=0,bars_1h=11160,bars_4h=2790,longest=22320,warmup_at_evaluation_start=True,usable_slots=17520,actual_open_interval=[S,E],usable_close_intervals=[[eval_start+step,E+step]])
 assert len(range(eval_start+step,E+1,step))==17520
 print(sym,'PASS',flush=True)
assert counts==dict(pages=437,**{'30m':424080,'1h':212040,'4h':53010})
assert M['common_usable_slots']==17520 and M['common_close_intervals']==[[eval_start+step,E+step]]
assert M['requests']==M['http_responses']==M['planned_pages']==437 and M['page_states']=={'OK':437}
assert M['totals']==dict(expected=424080,received=424080,valid=424080,missing=0,rejected=0,bars_1h=212040,bars_4h=53010)
print('PASS',dict(counts),'artifacts',len(M['artifacts']),'first/last retrieval',min(times),max(times))
