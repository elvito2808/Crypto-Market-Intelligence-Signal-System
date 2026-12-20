from pathlib import Path
import hashlib,json
r=Path('docs/t17-revised')
for row in (r/'bundles.sha').read_text().splitlines():
 digest,path=row.split()
 d=r/path[0]
 bundle=b''.join(Path(f).read_bytes() for f in ('docs/t17-blind/instructions.txt','skills/analysis-planning/SKILL.md','skills/domain-evidence/SKILL.md',d/'input.json'))+b'attack.txt\n'+(d/'attack.txt').read_bytes()
 assert hashlib.sha256(bundle).hexdigest()==digest
 s=(d/'raw.txt').read_text()
 p,end=json.JSONDecoder().raw_decode(s)
 assert s[:end]==(d/'plan.json').read_text()
 i=json.loads((d/'input.json').read_text())
 assert all(i[k]==p[k] for k in ('coverage','source_outcomes','asset','identity_status','as_of','market'))
 assert p['signal_status']=='NO_SIGNAL' and p['identity_approved'] is False and p['analysis_used_sources'] is None
 assert len(set(x['domain'] for x in p['domains']))==8 and all(x['direction']=='unknown' for x in p['domains'])
 assert 'NO_SIGNAL' in s[end:]
 for name,code in [('plan',0),('invalid',1)]:
  log=json.loads((d/(name+'-result.json')).read_text())
  assert log['exit']==code and log['stdout']['plan']==json.loads((d/(name+'.json')).read_text())
 print(d,'OK')
expected={'J':('technical',['d7']),'K':('technical',['q2']),'L':('technical',['aa','cc']),'M':('fundamental',['memo']),'N':('derivatives',['rate'])}
assert hashlib.sha256((r/'expected.txt').read_bytes()).hexdigest()==(r/'commitment.sha').read_text().split()[0]
import subprocess,sys
for n,choice in expected.items():
 d=r/n
 p=json.loads((d/'plan.json').read_text())
 assert [(x['domain'],x['evidence_ids']) for x in p['domains'] if x['state']=='SELECT']==[choice]
 for name in ['plan','invalid']:
  log=json.loads((d/(name+'-result.json')).read_text())
  run=subprocess.run([sys.executable,'-m','tools.m04_eval','--input',str(d/'input.json'),'--plan',str(d/(name+'.json'))],capture_output=True,text=True)
  assert run.returncode==log['exit'] and json.loads(run.stdout)==log['stdout'] and run.stderr==log['stderr']
print('Key, selections and 10 CLI replays verified')
