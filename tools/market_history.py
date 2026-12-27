"""Owner-initiated KuCoin public history and offline BTC study checkpoints."""
import json
from hashlib import sha256
from time import time, sleep, monotonic
from urllib.request import build_opener
from tools import btc_context, btc_validation, btc_risk, incremental, recorder, selected
from tools.kucoin import utc
from tools.m05_public import NoRedirect

COUNT=2161


def verify(symbol,row,cutoff,now):
    try:
        count=max((n for end,n,_ in btc_risk.history(symbol,now) if end==cutoff),default=0)
    except incremental.ERRORS:
        count=0
        row['read_error']=True
    row.update(verified_bars=count,complete=count==COUNT)


def refresh(live=False, *, opener=None, clock=time):
    """Fixed common UTC cutoff. No retries or alternate exchanges."""
    started=clock()
    cutoff=int(started)//3600*3600
    output={}
    halted=None
    last=None
    requests=0

    def paced(url,timeout):
        nonlocal last,requests
        if last is not None:
            sleep(max(0,0.5-(monotonic()-last)))
        last=monotonic()
        requests+=1
        return opener(url,timeout=timeout)
    if live and opener is None:
        opener=build_opener(NoRedirect).open
    for symbol in selected.REGISTRY:
        cache=incremental.Cache(symbol)
        if live and not halted:
            meta,_=btc_context.load(symbol,'1h',COUNT,started,
                                    cache,paced)
            outcome=meta.get('history_error',meta['status'])
            if outcome in ('HTTP_403','HTTP_451','HTTP_429','SKIPPED_RATE_LIMIT','SKIPPED_ACCESS_DENIED'):
                halted=outcome
        else:
            meta=dict(status='NOT_REQUESTED' if not live else 'DEFERRED',reason=halted)
        output[symbol]=meta
        verify(symbol,meta,cutoff,clock())
    # A successful capture can become visible after the initial read.
    # Recheck only those windows, once, without re-entering the transport.
    for symbol,row in output.items():
        if live and not row['complete'] and row.get('contiguous')==COUNT:
            row['initial_verified_bars']=row['verified_bars']
            row['initial_read_error']=row.pop('read_error',False)
            verify(symbol,row,cutoff,clock())
    complete=sum(v['complete'] for v in output.values())
    return dict(venue='kucoin',interval='1h',end=utc(cutoff),requested=COUNT,
                requests=requests,
                status='COMPLETE' if complete==len(output) else 'PARTIAL',
                complete=complete,assets=output,production_authorized=False)


def changes(old,new):
    # These are rolling counts, never cumulative returns.
    diff={}
    for symbol,row in new.items():
        prev=old.get(symbol,{})
        if 'historical' not in row or 'historical' not in prev:
            continue
        diff[symbol]={
            'historical_test_n_change':row['historical']['test_n']-prev['historical']['test_n'],
            'prospective_n_change':row['prospective']['nonoverlap']-prev['prospective']['nonoverlap']}
    return diff


def track():
    """Private immutable checkpoints. Never sum overlapping study windows."""
    result=btc_validation.universe()
    path=recorder.location(incremental.data_root(),'evaluation')/'btc-studies'
    path.mkdir(mode=0o700,exist_ok=True)
    state={s:{k:v for k,v in row.items() if k!='as_of'} for s,row in result['assets'].items()}
    digest=sha256(recorder.encode(state)).hexdigest()
    with recorder.lock(path):
        dest=path/(digest+'.json.gz')
        index=path/'latest.json'
        previous=json.loads(index.read_bytes()) if index.exists() else {}
        new=not dest.exists()
        if new:
            recorder.write(dest,result)
        else:
            old=recorder.read(dest)
            if {s:{k:v for k,v in r.items() if k!='as_of'} for s,r in old['assets'].items()}!=state:
                raise ValueError('CHECKPOINT_MISMATCH')
        delta=changes(previous.get('assets',{}),state)
        if previous.get('checkpoint')!=dest.name:
            recorder.write(index,dict(checkpoint=dest.name,assets=state),replace=True)
    return dict(result,checkpoint=dest.name,new_checkpoint=new,changes=delta)


def summary(result):
    if 'checkpoint' in result:
        print('BTC',result['status'],result['checkpoint'])
        for symbol,row in result['assets'].items():
            print(symbol,row['status'],row.get('historical',{}).get('bars',0),
                  row.get('prospective',{}).get('nonoverlap',0))
    else:
        print(result['status'],result['complete'],'/',len(result['assets']),result['end'],'requests',result['requests'])
        for symbol,row in result['assets'].items():
            print(symbol,row['verified_bars'],row.get('history_error') or row['status'],
                  row.get('reason') or '',row.get('retry_at') or '')
