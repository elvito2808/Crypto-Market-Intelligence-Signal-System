"""Portable, private public-data journal. No broker, model, order or scheduler account."""
import argparse
from contextlib import contextmanager
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import re
import tempfile
import time
from urllib.parse import quote,quote_plus
from zipfile import ZipFile

from tools import current, observations as obs, providers, selected
from tools.kucoin import utc
from tools.m04_contract import _time

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=Path.home()/'.cmiss'
MAX_BYTES=2*1024**3
KEEP_DAYS=30


def location(directory,split):
    if split not in ('development','evaluation'):
        raise ValueError('SPLIT')
    path=Path(directory).expanduser().resolve()/split
    if ROOT==path or ROOT in path.parents or path.is_symlink():
        raise ValueError('USE_PRIVATE_DIRECTORY_OUTSIDE_REPO')
    path.mkdir(parents=True,exist_ok=True,mode=0o700)
    return path


def encode(value):
    text=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    for name,_,_ in set(providers.AUTH.values()):
        token=os.getenv(name,'').strip()
        if token:
            for form in {json.dumps(token,ensure_ascii=False)[1:-1],quote(token,safe=''),quote_plus(token)}:
                if form in text:
                    raise ValueError('SECRET_IN_OUTPUT')
    return text.encode()


def write(path,value,replace=False):
    data=encode(value)
    if path.suffix=='.gz':
        data=gzip.compress(data,compresslevel=5,mtime=0)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        if replace:
            os.replace(tmp.name,path)
        else:
            os.link(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


@contextmanager
def lock(path,name='collector'):
    with (path/(name+'.lock')).open('a+b') as handle:
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def revision():
    try:
        return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,
                                       stderr=subprocess.DEVNULL,timeout=3).strip()
    except (OSError,subprocess.SubprocessError):
        return 'UNKNOWN'


def evidence(report):
    """Preserve normalized facts and provenance, never mirror third-party text or URLs with keys."""
    skip={'links','editions','feed_text','headlines','locator','title','story_id','url','rpc'}
    def clean(item):
        if isinstance(item,dict):
            return {k:clean(v) for k,v in item.items() if k not in skip}
        if isinstance(item,(list,tuple)):
            return [clean(v) for v in item]
        return item
    return clean(report)


def record(report,directory,split='development'):
    path=location(directory,split)
    identity=report['analysis_id']
    if not re.fullmatch(r'CMISS-[0-9a-f]{12}',identity):
        raise ValueError('ID')
    if report['production_authorized'] is not False:
        raise ValueError('SAFETY')
    if report['scenario_status']!='NO_SIGNAL' and not (
            report['scenario_status'] in ('RESEARCH_BUY','RESEARCH_EXIT')
            and report['admission']=='UNAUTHENTICATED' and report.get('signals')
            and all(s['scope']=='RESEARCH_ONLY' and 'RESEARCH_'+s['side']==report['scenario_status']
                    for s in report['signals'])):
        raise ValueError('SAFETY')
    from tools.m07 import PROTOCOL
    with lock(path,'reports'):
        if report.get('personal_review') and report.get('admission')=='UNAUTHENTICATED':
            from tools.context_review import prior
            try:
                report['comparison']=prior(report,path)
            except (ValueError,TypeError,ArithmeticError,LookupError,OSError,EOFError):
                report['comparison']=dict(status='HISTORY_UNAVAILABLE')
        commit=revision()
        record_time=time.time()
        if split=='evaluation':
            from tools import forward
            try:
                report['forward_plan']=forward.plan(report,utc(record_time))
            except current.ERRORS as exc:
                report['forward_plan']=dict(version=forward.VERSION,status='INSUFFICIENT_DATA',
                                            error=type(exc).__name__)
        expiry=report.get('review',{}).get('valid_until')
        quote=report.get('calculations',{}).get('liquidity/kucoin')
        eligible=bool(report['admission']=='UNAUTHENTICATED' and quote and expiry and
                      _time(report['as_of']).timestamp()<=record_time<_time(expiry).timestamp()
                      and 0<=_time(report['as_of']).timestamp()-_time(quote['observed_at']).timestamp()<=15)
        payload=dict(recorded_at=utc(record_time),split=split,commit=commit,eligible=eligible,
                     protocol=PROTOCOL if split=='evaluation' else None,
                     analysis=evidence(report),report=current.persian(report))
        write(path/(identity+'.json.gz'),payload)
        return dict(status='RECORDED',recorded_at=payload['recorded_at'],eligible=eligible,split=split,commit=commit)


def outcomes(path,rows):
    """First completed minute at or after expiry. Never infer a fill or revise the analysis."""
    candles={}
    for row in rows:
        if row['source']=='bars' and row['status']=='ONLINE_VERIFIED':
            candles[row['asset']]=row['values']['candles']
    for file in path.glob('CMISS-*.json.gz'):
        target=file.with_name('result-'+file.name)
        if target.exists():
            continue
        saved=read(file)
        if not saved['eligible'] or saved['split']!=path.name:
            continue
        r=saved['analysis']
        ticker=r['asset'].split('-')[0]
        expiry=_time(r['review']['valid_until']).timestamp()
        if expiry<=_time(saved['recorded_at']).timestamp():
            continue
        for bar in candles.get(ticker,[]):
            delay=_time(bar['close_at']).timestamp()-expiry
            if 0<=delay<60 and expiry+delay<=time.time() and bar['closed'] is True:
                book=r['calculations']['liquidity/kucoin']
                mid=(current.D(book['bid'])+current.D(book['ask']))/2
                write(target,dict(analysis_id=r['analysis_id'],analysis_sha256=sha256(file.read_bytes()).hexdigest(),
                    measured_at=utc(time.time()),observed_at=bar['close_at'],horizon=r['review']['valid_until'],
                    delay_seconds=delay,venue='kucoin',pair=r['asset'],bar=bar,split=saved['split'],
                    return_pct=str((current.D(bar['close'])/mid-1)*100),basis='mid to closed bar, not a fill'))
                break


def prune(path,now,cap=MAX_BYTES,days=KEEP_DAYS):
    files=sorted(path.glob('batch-*.json.gz'))
    total=sum(f.stat().st_size for f in files)
    for f in files[:-1]:
        if f.stat().st_mtime<now-days*86400 or total>cap:
            total-=f.stat().st_size
            f.unlink()
        else:
            break
    return total


def latest(path):
    file=max(path.glob('batch-*.json.gz'),default=None)
    return read(file) if file else dict(state={},batch_at=None)


def advance(state,key,row,now):
    item=state.setdefault(key,{})
    cadence=obs.CADENCE.get(row['source'],86400)
    last=item.get('at')
    item.update(status=row['status'],attempt=now)
    if row['status']=='ONLINE_VERIFIED':
        stamp=_time(row['observed_at']).timestamp()
        if row['source']=='bars':
            first=_time(row['values']['candles'][0]['open_at']).timestamp()
            if last and first>last:
                row['gap_seconds']=first-last
        elif last and stamp-last>cadence*2:
            row['gap_seconds']=stamp-last
        item.update(failures=0,due=(now//cadence+1)*cadence+2)
        if row['source']=='book_kucoin':
            item['reference_cost_status']=row['values']['owner_cost']['status']
        if last and stamp<=last:
            return False
        item['at']=stamp
        if row['source']=='meta_kucoin':
            item['metadata']=row['values']
    else:
        count=min(item.get('failures',0)+1,8)
        wait=min(86400,max(cadence,60*2**count))
        if row['status']=='ACCESS_RESTRICTED':
            wait=86400
        if row['reason']=='CANDLE_GAP':
            item['resume']=int(now)//60*60
        item.update(failures=count,due=now+wait)
    return True


def run_once(path,profiles,allowed=None,slow=False):
    with lock(path):
        prior=latest(path)
        # Reconcile a crash between committing a batch and writing its linked outcomes.
        if prior.get('rows'):
            outcomes(path,prior['rows'])
        state=prior['state']
        rows=[]
        seen=set()
        before=time.time()
        if prior['batch_at'] and _time(prior['batch_at']).timestamp()>before:
            raise ValueError('CLOCK_REVERSED')
        # Dispatch the seven latency-sensitive KuCoin requests together. Context downloads
        # can take longer and must not determine the timestamp of a book.
        tasks=[]
        for p in profiles:
            base=p['symbol']
            now=time.time()
            bar=state.get(base+'/bars',{})
            q,urls=obs.plan(p,now,max(bar.get('at',0),bar.get('resume',0)))
            due={}
            for k,url in urls.items():
                host=obs.service(url)
                if allowed and host not in allowed or slow and obs.CADENCE.get(k,86400)<21600:
                    continue
                key=('ALL' if k in obs.SHARED else base)+'/'+k
                if key in seen or state.get(key,{}).get('due',0)>now or state.get('@'+host,{}).get('due',0)>now:
                    continue
                seen.add(key)
                due[k]=key
            if not due:
                continue
            tasks.append((p,base,q,due,urls))
        from concurrent.futures import ThreadPoolExecutor
        fast={'bars','book_kucoin','meta_kucoin'}
        def retrieve(task):
            due,urls=task[3:5]
            return current.fetch({k:urls[k] for k in due if k in fast})
        with ThreadPoolExecutor(4) as pool:
            immediate=list(pool.map(retrieve,tasks))
        feeds={}
        for (p,base,q,due,urls),(records,data) in zip(tasks,immediate):
            now=time.time()
            extra={k:urls[k] for k in due if k not in fast and
                   state.get('@'+obs.service(urls[k]),{}).get('due',0)<=now}
            for feed in ('wire','secondary'):
                if feed in extra and feed in feeds:
                    records[feed],data[feed]=feeds[feed]
                    del extra[feed]
            if extra:
                late,body=current.fetch(extra)
                for feed in ('wire','secondary'):
                    if feed in late:
                        feeds[feed]=late[feed],body.get(feed)
                records.update(late)
                data.update(body)
            for k,key in due.items():
                if k not in records:
                    continue
                now=_time(records[k]['received_at']).timestamp()
                meta=state.get(base+'/meta_kucoin',{})
                rules=meta.get('metadata') if meta.get('status')=='ONLINE_VERIFIED' and now-meta.get('at',0)<=300 else None
                row=obs.check(k,records[k],data.get(k),p,q,rules)
                if row['status']=='NOT_RUN':
                    continue
                if k in obs.SHARED:
                    row.update(asset='ALL',market='CONTEXT')
                if k=='bars' and not rules and row['extracted']:
                    row.update(status='DATA_UNAVAILABLE',reason='NO_FRESH_RULES',extracted=False)
                    row.pop('values',None)
                if row['status']=='RATE_LIMITED':
                    host='@'+row['service']
                    state[host]=dict(due=max(state.get(host,{}).get('due',0),
                                             now+max(900,records[k].get('retry_seconds',0))))
                if advance(state,key,row,now):
                    rows.append(row)
        if not seen:
            return dict(status='NOT_DUE',observations=0)
        stamp=time.time()
        batch=dict(batch_at=utc(stamp),rows=rows,state=state,commit=revision(),split=path.name)
        write(path/f'batch-{time.time_ns():020d}.json.gz',batch)
        outcomes(path,rows)
        if int(before//3600)!=int((_time(prior['batch_at']).timestamp() if prior['batch_at'] else 0)//3600):
            prune(path,stamp)
        return dict(status='STORED',observations=len(rows),at=batch['batch_at'],
                    failures=[(r['asset'],r['source'],r['status']) for r in rows if not r['extracted']])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('once','loop','status','backup','probe','export'))
    parser.add_argument('--assets',nargs='+',choices=selected.REGISTRY,default=list(selected.DEFAULT_COLLECTION))
    parser.add_argument('--services',nargs='+',help='allow only named public providers')
    parser.add_argument('--dir',default=os.getenv('CMISS_DATA_DIR',DEFAULT))
    parser.add_argument('--split',choices=['development','evaluation'],default=os.getenv('CMISS_SPLIT','development'))
    parser.add_argument('--recheck',action='store_true',help='probe only VPS correction paths')
    parser.add_argument('--slow',action='store_true',help='low frequency context only')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.recheck and args.action!='probe':
        parser.error('--recheck is only for probe')
    profiles=[selected.REGISTRY[k] for k in dict.fromkeys(args.assets)]
    if args.action=='probe':
        result=obs.probe(profiles,args.services,args.recheck)
        if args.output:
            if ROOT in args.output.resolve().parents:
                parser.error('write probe outside repository')
            write(args.output,result,replace=False)
        else:
            print(encode(result).decode())
        return
    path=location(args.dir,args.split)
    if args.action=='status':
        batch=latest(path)
        print(encode(dict(batch_at=batch['batch_at'],directory=str(path),state=batch['state'],
                          analyses=len(list(path.glob('CMISS-*.json.gz'))),
                          outcomes=len(list(path.glob('result-*.json.gz'))))).decode())
        return
    if args.action in ('backup','export'):
        if not args.output or ROOT in args.output.resolve().parents:
            parser.error('--output outside repository required')
        with lock(path),lock(path,'reports'):
            if args.action=='backup':
                with ZipFile(args.output,'x') as archive:
                    for f in sorted(path.glob('*.json.gz')):
                        archive.write(f,path.name+'/'+f.name)
            else:
                with args.output.open('xb') as f:
                    for batch in sorted(path.glob('batch-*.json.gz')):
                        for row in read(batch)['rows']:
                            f.write(encode(row)+b'\n')
        return
    if args.action=='once':
        print(encode(run_once(path,profiles,args.services,args.slow)).decode())
        return
    running=True
    def stop(*args):
        nonlocal running
        running=False
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,stop)
    while running:
        try:
            print(encode(run_once(path,profiles,args.services,args.slow)).decode(),flush=True)
        except (OSError,ValueError) as exc:
            print(json.dumps(dict(at=utc(time.time()),error=type(exc).__name__)),flush=True)
        deadline=time.time()+min(60,62-time.time()%60)
        while running and time.time()<deadline:
            time.sleep(1)


if __name__=='__main__':
    main()
