"""Private rolling cache for on-demand analysis only. No raw API responses or credentials."""
from contextvars import ContextVar
from threading import Lock
from datetime import datetime
from hashlib import sha256
import json
import re
import os
from pathlib import Path

from xml.etree import ElementTree as ET

from tools.kucoin import utc

_limit_write = Lock()
active = ContextVar('analysis_cache', default=None)
ERRORS = (OSError, ValueError, TypeError, LookupError, ArithmeticError, AttributeError, RecursionError)


def stamp(value):
    return int(datetime.fromisoformat(value).timestamp())


def data_root():
    parent = Path(__file__).resolve().parents[2]
    default = parent/'.cmiss-data' if parent == Path('/workspace') else Path.home()/'.cmiss'
    return Path(os.getenv('CMISS_DATA_DIR') or default).expanduser().resolve()


class Cache:
    def __init__(self, base, directory=None):
        root = Path(__file__).resolve().parents[1]
        directory = Path(directory or data_root()).expanduser().resolve()
        split = os.getenv('CMISS_SPLIT','development')
        if split not in ('development','evaluation') or directory==root or root in directory.parents:
            raise ValueError('PRIVATE_DIRECTORY_REQUIRED')
        self.path = directory/split/'cache-v1'
        self.base = base
        self.errors = {}

    def file(self, asset, key):
        if not asset.isascii() or not asset.isalnum() or not re.fullmatch(r'[A-Za-z0-9_-]+',key):
            raise ValueError('ASSET')
        return self.path/asset/(key+'.json')

    def load(self, asset, key):
        try:
            path=self.file(asset,key)
        except ERRORS as exc:
            self.errors[key]=type(exc).__name__
            return None
        own=self._read(path,asset,key)
        # Read through only closed public OHLCV windows. Never share marks,
        # analyses, books, outcomes, authenticated snapshots or forecasts.
        limit=asset in ('denied','limits')
        if not limit and not re.fullmatch(r'USDT-(kucoin|gate|binance|okx|coinbase)-[0-9]+[mhd]-[0-9]+',key):
            return own
        split='evaluation' if self.path.parent.name=='development' else 'development'
        peer=self.path.parents[1]/split/'cache-v1'/asset/path.name
        other=self._read(peer,asset,key)
        if limit:
            valid=[x for x in (own,other) if isinstance(x,dict) and type(x.get('until')) in (int,float)]
            return max(valid,key=lambda x:x['until'],default=None)
        candidates=[x for x in (own,other) if isinstance(x,dict) and type(x.get('end')) is int]
        return max(candidates,key=lambda x:x['end'],default=None)

    def _read(self,path,asset,key):
        try:
            if path.stat().st_size>5000000:
                raise ValueError('SIZE')
            from tools.recorder import encode
            item=json.loads(path.read_bytes())
            if item.pop('sha256')!=sha256(encode(item)).hexdigest():
                raise ValueError('CACHE_INTEGRITY')
            if item['asset']!=asset or item['key']!=key:
                raise ValueError('CACHE_BINDING')
            return item['data']
        except FileNotFoundError:
            return None
        except ERRORS as exc:
            self.errors[key]=type(exc).__name__
            return None

    def save(self, asset, key, data):
        try:
            from tools.recorder import encode, write
            path=self.file(asset,key)
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            item=dict(asset=asset,key=key,data=data)
            item['sha256']=sha256(encode(item)).hexdigest()
            write(path,item,replace=True)
        except ERRORS as exc:
            self.errors[key]=type(exc).__name__

    def bars(self, provider, q, opener, normalize):
        from dataclasses import replace
        key=f'{q.quote}-{provider.name}-{q.interval}-{q.count}'
        old=self.load(q.base,key)
        if q.interval=='1h' and provider.name=='kucoin' and q.count<2161:
            long=self.load(q.base,'USDT-kucoin-1h-2161') if q.quote=='USDT' else None
            if long and long['end']<=q.end and (old is None or old['end']<long['end']):
                old=long
        prefix=[]
        cursor=q.start
        if old:
            try:
                end=old['end']
                if q.start < end <= q.end and end <= stamp(old['received']) <= q.as_of:
                    rows=[r for r in old['rows'] if r[0]>=q.start]
                    status,_,_=normalize(rows,replace(q,end=end))
                    if status=='OK':
                        prefix=rows
                        cursor=end
            except ERRORS as exc:
                self.errors[key]=type(exc).__name__
        delta=replace(q,start=cursor)
        new=[]
        if cursor<q.end:
            _,fresh,_=normalize(provider.rows(delta,opener),delta)
            new=[[stamp(c['open_at']),c['open'],c['high'],c['low'],c['close'],
                  c['base_volume'],c['quote_turnover']] for c in fresh]
        result=normalize(prefix+new,q)
        info=dict(reused=len(prefix), fetched=len(new), requested_from=utc(cursor) if cursor<q.end else None,
                  prior_received_at=old['received'] if prefix else None)
        return result,info,(key,dict(end=q.end,rows=prefix+new)) if new and result[0]=='OK' else None


# A validator can revalidate a feed, not a quote. Keep only the fields needed to identify events.
def feed_items(items):
    result=[]
    for item in items:
        fields={k:item.findtext(k)[:2048] for k in ('title','id','guid','published','updated','pubDate')
                if item.findtext(k)}
        from tools.domain_sources import TOPICS
        content=item.findtext('encoded') or item.findtext('content') or item.findtext('description','')
        body=re.sub('<[^>]*>',' ',content)[:2000]
        fields['_topics']=[k for k,(pattern,_) in TOPICS.items()
                           if re.search(r'\b(?:'+pattern+r')\b',body,re.I)]
        link=item.find('link')
        if link is not None:
            url=link.get('href') or link.text or ''
            if url.startswith('https://') and len(url)<=2048:
                fields['link']=url
        result.append(fields)
    return result


def restore(items):
    for fields in items:
        item=ET.Element('item')
        for k,v in fields.items():
            if k=='_topics':
                item.set('cached_topics',','.join(v))
            else:
                ET.SubElement(item,k).text=v
        yield item


# Upper bounds for reusing validated observations. Original source TTL also applies.
REFRESH = dict(fred_cpi=3600, cmc_supply=300, unlocks=300, cq_liq=900, cq_oi=900,
               supply_history=900, sentiment=300, etherscan=120, helius=30)


# Only asset-independent, normalized observations may cross symbols.
SHARED = {'fred_cpi','sentiment','macro','policy','inflation','bls_cpi',
          'dollar','reserves','equities','calendar','fomc'}
REFRESH.update(macro=900, policy=900, inflation=3600, bls_cpi=3600,
               dollar=900, reserves=900, equities=900, calendar=300, fomc=300,
               distribution=3600)


def snapshot(cache, key, now):
    asset='GLOBAL' if key in SHARED else cache.base
    item=cache.load(asset,key)
    if item and 0 <= now-stamp(item['received']) < REFRESH[key] and now < item['expires']:
        # A release passing its deadline changes the interpretation immediately.
        if any(stamp(t) <= now for t,_ in item['values'].get('upcoming',[])):
            return None
        return item


def remember(cache, key, domain, observed, received, values, ttl):
    asset='GLOBAL' if key in SHARED else cache.base
    cache.save(asset,key,dict(domain=domain,observed=observed,received=received,
                              values=values,expires=stamp(observed)+ttl,ttl=ttl))


def feed_scope(cache, key):
    return 'GLOBAL' if key in ('wire','secondary','fed','backup_wire') else cache.base


def feed_headers(item, url):
    if not item or item['url']!=url:
        return {}
    return {k:v for k,v in item['validators'].items() if k in ('If-None-Match','If-Modified-Since')
            and v and v.isascii() and v.isprintable() and len(v)<=512}


def feed_record(cache, key, record, items, previous):
    rows=feed_items(items)
    def fingerprint(row):
        return sha256(json.dumps(row,sort_keys=True).encode()).hexdigest()
    old=(previous or {}).get('seen',[])
    updates=[fingerprint(row) for row in rows]
    record['new_or_changed_items']=len(set(updates)-set(old))
    cache.save(feed_scope(cache,key),key,dict(url=record['url'],received=record['received_at'],items=rows,
               seen=list(dict.fromkeys(updates+old))[:2000],
               validators={'If-None-Match':record.get('etag'),'If-Modified-Since':record.get('last_modified')}))


def retry_delay(value, now):
    from email.utils import parsedate_to_datetime
    from math import ceil
    try:
        if value and value.isdigit() and len(value)<=10:
            return max(1,int(value))
        return max(1,ceil(parsedate_to_datetime(value).timestamp()-now))
    except (ValueError,TypeError,AttributeError,OverflowError,OSError):
        return 300


def forbidden(cache, key, url, now, denied=False):
    # Short local backoff, not a claim about plan, IP or provider recovery time.
    # A deferred metadata request never grants identity. Books always need a live check.
    if not cache or (key not in REFRESH and not key.startswith(('meta_','ref_meta_')) and key not in {
            'network','explorer','transfers','release','fed','wire','secondary','backup_wire',
            'calendar','bls_cpi','fomc','derivatives','oi','public_bars'}):
        return 0
    if key.startswith('ref_meta_'):
        key=key[4:]
    digest = sha256((key+'|'+url).encode()).hexdigest()
    if denied:
        cache.save('denied',digest,dict(until=now+900))
        return now+900
    until = (cache.load('denied',digest) or {}).get('until',0)
    return until if now < until <= now+900 else 0


def cooldown(cache,url,now,delay=None):
    """Persist only a host digest and deadline across restarts and splits."""
    from urllib.parse import urlsplit
    from tools.recorder import lock
    if not cache:
        return 0
    key='limit-'+sha256((urlsplit(url).hostname or '').encode()).hexdigest()
    try:
        if delay is None:
            end=(cache.load('limits',key) or {}).get('until',0)
            return end if end>now else 0
        folder=cache.file('limits',key).parent
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        with _limit_write, lock(folder,key):
            end=(cache.load('limits',key) or {}).get('until',0)
            if delay is not None:
                end=max(end,now+delay)
                cache.save('limits',key,dict(until=end))
            return end if end>now else 0
    except ERRORS as exc:
        cache.errors[key]=type(exc).__name__
        return 0


class AccessDeferred(ValueError):
    pass


class RateLimited(ValueError):
    pass


def limited_opener(cache, opener):
    from urllib.error import HTTPError
    import time
    def open_url(request,*args,**kwargs):
        url=getattr(request,'full_url',request)
        until=cooldown(cache,url,time.time())
        if until:
            raise RateLimited(utc(until))
        from urllib.parse import urlsplit
        parsed=urlsplit(url)
        route=(parsed.hostname or '')+parsed.path
        blocked=forbidden(cache,'public_bars',route,time.time())
        if blocked:
            raise AccessDeferred(utc(blocked))
        try:
            return opener(request,*args,**kwargs)
        except HTTPError as exc:
            if exc.code==403 and cache:
                exc.retry_at=utc(forbidden(cache,'public_bars',route,time.time(),denied=True))
            if exc.code==429:
                now=time.time()
                delay=retry_delay((exc.headers or {}).get('Retry-After'),now)
                exc.retry_at=utc(cooldown(cache,url,now,delay) or now+delay)
            raise
    return open_url
