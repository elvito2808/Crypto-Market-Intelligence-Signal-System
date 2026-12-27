"""Multi-venue closed Spot candles; no trading or credentials."""
import argparse
import json
import re
import math
import time
import threading
from queue import Queue, Empty
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Protocol
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from tools.incremental import AccessDeferred, RateLimited, limited_opener
from tools.kucoin import utc
from tools.identity import validate_identity, verify_instrument_metadata

INTERVALS = {'1m':60,'3m':180,'5m':300,'15m':900,'30m':1800,'1h':3600,'2h':7200,'4h':14400,'6h':21600,'8h':28800,'12h':43200,'1d':86400}
KU = {k: k[:-1]+{'m':'min','h':'hour','d':'day'}[k[-1]] for k in INTERVALS}
ALIASES = {'BITCOIN':'BTC','ETHEREUM':'ETH','SOLANA':'SOL'}
def pair(asset):
    parts = asset.strip().upper().replace('/','-').split('-')
    if len(parts)==1: parts.append('USDT')
    parts[0]=ALIASES.get(parts[0],parts[0])
    if len(parts)!=2 or not all(re.fullmatch('[A-Z0-9]{1,20}',p) for p in parts) or parts[0]==parts[1]:
        raise ValueError('INVALID_PAIR')
    return tuple(parts)

@dataclass(frozen=True)
class Query:
    base: str
    quote: str
    interval: str
    start: int
    end: int
    as_of: int
    @property
    def step(self): return INTERVALS[self.interval]
    @property
    def count(self): return (self.end-self.start)//self.step

class Provider(Protocol):
    name: str
    intervals: dict
    limit: int
    endpoint: str
    def rows(self, q: Query, opener): ...
    def symbol(self, q: Query): ...

def get(url, params, opener):
    with opener(url+'?'+urlencode(params),timeout=10) as response:
        raw=response.read(2000001)
    if len(raw)>2000000: raise ValueError('RESPONSE_TOO_LARGE')
    return json.loads(raw,parse_float=Decimal)

class KuCoin:
    name='kucoin'
    endpoint='https://api.kucoin.com/api/v1/market/candles'
    intervals=KU
    limit=1500
    def symbol(self,q): return q.base+'-'+q.quote
    def rows(self,q,opener):
        p=get(self.endpoint,dict(symbol=self.symbol(q),type=self.intervals[q.interval],startAt=q.start,endAt=q.end-1),opener)
        if not isinstance(p,dict) or p.get('code')!='200000' or not isinstance(p.get('data'),list): raise ValueError('SOURCE_RESPONSE')
        for r in p['data']:
            if not isinstance(r,list) or len(r)!=7 or not all(isinstance(x,str) for x in r): raise ValueError('ROW_SCHEMA')
            yield int(r[0]),r[1],r[3],r[4],r[2],r[5],r[6]

class Binance:
    name='binance'
    endpoint='https://data-api.binance.vision/api/v3/klines'
    intervals=INTERVALS
    limit=1000
    def symbol(self,q): return q.base+q.quote
    def rows(self,q,opener):
        p=get(self.endpoint,dict(symbol=self.symbol(q),interval=q.interval,startTime=q.start*1000,endTime=q.end*1000-1,limit=q.count,timeZone=0),opener)
        if not isinstance(p,list): raise ValueError('SOURCE_RESPONSE')
        for r in p:
            if not isinstance(r,list) or len(r)!=12 or type(r[0]) is not int or type(r[6]) is not int or r[0]%1000 or r[6]!=r[0]+q.step*1000-1: raise ValueError('ROW_SCHEMA')
            yield r[0]//1000,r[1],r[2],r[3],r[4],r[5],r[7]

class Coinbase:
    name='coinbase'
    endpoint='https://api.exchange.coinbase.com/products'
    intervals={k:INTERVALS[k] for k in ('1m','5m','15m','1h','6h','1d')}
    limit=300
    def symbol(self,q): return q.base+'-'+q.quote
    def rows(self,q,opener):
        p=get(self.endpoint+'/'+self.symbol(q)+'/candles',dict(start=utc(q.start),end=utc(q.end-1),granularity=q.step),opener)
        if not isinstance(p,list): raise ValueError('SOURCE_RESPONSE')
        for r in p:
            if not isinstance(r,list) or len(r)!=6 or type(r[0]) is not int: raise ValueError('ROW_SCHEMA')
            if r[0]<q.start: continue # documented preceding buckets
            yield r[0],r[3],r[2],r[1],r[4],r[5],None

class OKX:
    name='okx'
    endpoint='https://www.okx.com/api/v5/market/candles'
    intervals={**{k:k[:-1]+'H' if k.endswith('h') else k for k in ('1m','3m','5m','15m','30m','1h','2h','4h')},
               '6h':'6Hutc','12h':'12Hutc','1d':'1Dutc'}
    # Latest candle may be unfinished, so reserve a slot for it.
    limit=299
    def symbol(self,q): return q.base+'-'+q.quote
    def rows(self,q,opener):
        p=get(self.endpoint,dict(instId=self.symbol(q),bar=self.intervals[q.interval],limit=q.count+1),opener)
        if not isinstance(p,dict) or p.get('code')!='0' or not isinstance(p.get('data'),list):
            raise ValueError('SOURCE_RESPONSE')
        for r in p['data']:
            if not isinstance(r,list) or len(r)!=9 or not all(isinstance(x,str) for x in r) or r[8] not in ('0','1'):
                raise ValueError('ROW_SCHEMA')
            t=int(r[0])
            if t%1000: raise ValueError('INVALID_TIMESTAMP')
            t//=1000
            if t<q.start or t>=q.end: continue
            if r[8]!='1': raise ValueError('UNCONFIRMED_CANDLE')
            yield t,r[1],r[2],r[3],r[4],r[5],r[7]

REGISTRY=(KuCoin(),Binance(),Coinbase(),OKX())

def normalize(rows,q):
    found={}
    for t,o,h,l,c,v,a in rows:
        if type(t) is not int or t%q.step or not q.start<=t<q.end or t in found: raise ValueError('INVALID_TIMESTAMP')
        try:
            if any(isinstance(x,(bool,float)) for x in (o,h,l,c,v,a)): raise ValueError('INVALID_NUMBER')
            o,h,l,c,v=map(Decimal,(o,h,l,c,v))
            a=None if a is None else Decimal(a)
        except (InvalidOperation,TypeError) as e: raise ValueError('INVALID_NUMBER') from e
        if not all(x.is_finite() for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0 or (a is not None and (not a.is_finite() or a<0)): raise ValueError('INVALID_OHLCV')
        found[t]=dict(open_at=utc(t),close_at=utc(t+q.step),closed=True,open=str(o),high=str(h),low=str(l),close=str(c),base_volume=str(v),quote_turnover=None if a is None else str(a))
    missing=[utc(t) for t in range(q.start,q.end,q.step) if t not in found]
    status='OK' if not missing else ('STALE' if found and q.end-q.step not in found else 'MISSING')
    return status,[found[t] for t in sorted(found)],missing

def collect(asset,interval='1h',count=24,*,providers=REGISTRY,clock=time.time,opener=urlopen,deadline_seconds=12,identity=None,metadata=None,require_metadata=False,cache=None):
    """Attempt every eligible venue concurrently; return at a monotonic overall deadline.

    Workers are daemon threads so a stuck DNS/socket/provider cannot prevent return.
    Expired outcomes are never silently counted as valid evidence. No retries.
    """
    base,quote=pair(asset)
    if interval not in INTERVALS or type(count) is not int or not 1<=count<=300: raise ValueError('INVALID_INTERVAL_OR_COUNT')
    if isinstance(deadline_seconds,bool) or not isinstance(deadline_seconds,(int,float)) or not 0<deadline_seconds<=120 or not math.isfinite(deadline_seconds):
        raise ValueError('INVALID_DEADLINE')
    now=int(clock()); step=INTERVALS[interval]; end=now//step*step
    q=Query(base,quote,interval,end-count*step,end,now)
    identity_record=None if identity is None else validate_identity(base,quote,identity)
    if require_metadata and identity_record is None: raise ValueError('IDENTITY_REQUIRED_FOR_METADATA_GATE')
    if metadata is not None and (identity_record is None or not isinstance(metadata,dict)):
        raise ValueError('INVALID_METADATA_MANIFEST')
    providers=tuple(providers)
    if len({p.name for p in providers})!=len(providers): raise ValueError('DUPLICATE_PROVIDER')
    results=[]
    eligible=[]
    for i,p in enumerate(providers):
        item=dict(source_id=p.name,source_locator=p.endpoint,attempted=False,response_valid=False,status='SKIPPED',reason=None,candles=[],missing_intervals=[],retrieved_at=None)
        results.append(item)
        if interval not in p.intervals or count>p.limit:
            item['reason']='UNSUPPORTED_INTERVAL_OR_COUNT'
            continue
        if identity_record is not None:
            binding=identity_record['venues'].get(p.name)
            if binding is None:
                item['reason']='IDENTITY_BINDING_MISSING'; continue
            if not callable(getattr(p,'symbol',None)) or binding['venue_symbol']!=p.symbol(q):
                item['reason']='IDENTITY_BINDING_MISMATCH'; continue
            item['identity_evidence_locator']=binding['evidence_locator']
            item['venue_symbol']=binding['venue_symbol']
            if require_metadata or metadata is not None:
                observed=None if metadata is None else metadata.get(p.name)
                if observed is None:
                    item['reason']='IDENTITY_METADATA_MISSING'; continue
                try:
                    verified=verify_instrument_metadata(p.name,binding,base,quote,observed,as_of=now)
                except ValueError as exc:
                    item['reason']=str(exc); continue
                item['identity_metadata']=verified
        item['attempted']=True
        eligible.append((i,p))

    done=Queue()
    deadline_at=time.monotonic()+deadline_seconds

    def worker(index,provider):
        item=dict(results[index])
        try:
            if cache is None:
                status,candles,missing=normalize(provider.rows(q,opener),q)
            else:
                (status,candles,missing),info,pending_save=cache.bars(provider,q,limited_opener(cache,opener),normalize)
                item['cache']=info
                if pending_save:
                    item['_save']=pending_save
            item.update(status=status,candles=candles,missing_intervals=missing,response_valid=True,
                        reason=None if status=='OK' else 'INCOMPLETE_WINDOW')
        except AccessDeferred as e:
            item.update(status='ERROR',reason='SKIPPED_ACCESS_DENIED',retry_at=str(e))
        except RateLimited as e:
            item.update(status='ERROR',reason='SKIPPED_RATE_LIMIT',retry_at=str(e))
        except HTTPError as e:
            if hasattr(e,'retry_at'):
                item['retry_at']=e.retry_at
            item.update(status='ERROR',reason='HTTP_'+str(e.code))
        except (OSError,ValueError,TypeError,ArithmeticError) as e:
            item.update(status='ERROR',reason=type(e).__name__)
        except Exception as e:
            item.update(status='ERROR',reason='PROVIDER_FAILURE:'+type(e).__name__)
        info=item.get('cache',{})
        item['retrieved_at']=(info['prior_received_at'] if info and info['requested_from'] is None
                              else utc(int(clock())))
        done.put((index,item,time.monotonic()))

    # Bounded by number of registered eligible providers; no executor shutdown wait.
    for index,p in eligible:
        threading.Thread(target=worker,args=(index,p),daemon=True,name='market-data-'+p.name).start()
    pending={i for i,_ in eligible}
    while pending:
        remaining=deadline_at-time.monotonic()
        if remaining<=0: break
        try:
            index,item,completed_at=done.get(timeout=remaining)
        except Empty:
            break
        if index in pending and completed_at<=deadline_at:
            results[index]=item
            pending.remove(index)
    # A worker may finish while the main thread is scheduling its last wakeup.
    while pending:
        try: index,item,completed_at=done.get_nowait()
        except Empty: break
        if index in pending and completed_at<=deadline_at:
            results[index]=item
            pending.remove(index)
    for index in pending:
        results[index].update(status='ERROR',reason='OVERALL_DEADLINE_EXCEEDED')
    for item in results:
        if '_save' in item:
            key,snapshot=item.pop('_save')
            cache.save(base,key,dict(snapshot,received=item['retrieved_at']))
    metadata_matched=[x['source_id'] for x in results if 'identity_metadata' in x]
    usable=[x for x in results if x['status']=='OK']
    names=lambda xs:[x['source_id'] for x in xs]
    coverage=dict(registered=names(results),selected=names([x for x in results if x['attempted']]),attempted=names([x for x in results if x['attempted']]),successful=names([x for x in results if x['response_valid']]),used_for_comparison=names(usable),failed=names([x for x in results if x['attempted'] and x['status']!='OK']),excluded=names([x for x in results if not x['attempted']]))
    coverage['counts']={k:len(v) for k,v in coverage.items()}
    comparisons=[]
    if len(usable)>1:
        for i in range(count):
            closes={x['source_id']:x['candles'][i]['close'] for x in usable}
            values=list(map(Decimal,closes.values()))
            comparisons.append(dict(open_at=usable[0]['candles'][i]['open_at'],closes=closes,spread_absolute=str(max(values)-min(values)),spread_pct_of_min=str((max(values)-min(values))/min(values)*100)))
    return dict(schema_version='0.2',pair=base+'-'+quote,market='spot',identity_status='SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION' if identity_record is None else ('METADATA_MATCHED_PROVENANCE_UNVERIFIED' if metadata_matched else 'METADATA_MISSING_OR_REJECTED') if metadata is not None or require_metadata else 'SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION',canonical_asset_id=None if identity_record is None else identity_record['canonical_asset_id'],canonical_quote_id=None if identity_record is None else identity_record['canonical_quote_id'],interval=interval,as_of=utc(now),window_start=utc(q.start),window_end_exclusive=utc(end),price_unit=quote+'/'+base,base_volume_unit=base,quote_turnover_unit=quote,overall_deadline_seconds=deadline_seconds,metadata_matched_sources=metadata_matched,coverage=coverage,mode='MULTI_SOURCE' if len(usable)>1 else 'SINGLE_SOURCE' if usable else 'NO_DATA',sources=results,comparisons=comparisons,analysis_used_sources=None)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('asset'); p.add_argument('--interval',default='1h',choices=INTERVALS); p.add_argument('--count',type=int,default=24); p.add_argument('--deadline',type=float,default=12); p.add_argument('--identity-file',help='UTF-8 JSON with canonical IDs and per-venue bindings'); p.add_argument('--metadata-file',help='UTF-8 JSON with official API-shaped instrument snapshots, supplied offline'); p.add_argument('--require-metadata',action='store_true',help='exclude any venue without matching metadata')
    a=p.parse_args()
    try:
        identity=None
        if a.identity_file:
            with open(a.identity_file,encoding='utf-8-sig') as file: identity=json.load(file)
        metadata=None
        if a.metadata_file:
            with open(a.metadata_file,encoding='utf-8-sig') as file: metadata=json.load(file)
        result=collect(a.asset,a.interval,a.count,deadline_seconds=a.deadline,identity=identity,metadata=metadata,require_metadata=a.require_metadata)
    except (ValueError,OSError) as e:
        print(json.dumps(dict(status='ERROR',reason=str(e)))); return 1
    print(json.dumps(result,indent=2)); return 2 if result['mode']=='NO_DATA' else 0

if __name__=='__main__': raise SystemExit(main())
