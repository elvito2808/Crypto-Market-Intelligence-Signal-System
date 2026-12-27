"""Public, on-demand evidence. Optional data keys only, no trading or signal authority."""
import json
from contextvars import ContextVar
from http.client import HTTPException
import re
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener

from tools import incremental, adaptive, selected, domain_sources, scenarios, spot_cost, providers
from tools import indicators as ind, btc_context
from tools.identity import verify_instrument_metadata
from tools.instrument_metadata import endpoint
from tools.kucoin import utc
from tools.m04_contract import _time, build_conservative_plan
from tools.m05_domains import require, sweep
from tools.m05_public import SOURCES, CHAIN, NoRedirect, capture, supplement, rpc, FINALIZED
from tools.m06_expand import GATE, STEPS, active
from tools.m06_study import decode
from tools.m05_synthesis import build_report
from tools.market_data import INTERVALS, REGISTRY, Query, collect, get, pair

# Known native assets. No chain or mint inference from a venue ticker.
NATIVE = {k:p['coingecko'] for k,p in selected.REGISTRY.items() if not p['contract']}
NATIVE.update(DOGE='dogecoin', LTC='litecoin', AVAX='avalanche-2', DOT='polkadot', TRX='tron')
ALIASES = {'دوج کوین':'DOGE','avalanche':'AVAX','ترون':'TRX','لایت کوین':'LTC',
           'پولکادات':'DOT','آوالانچ':'AVAX','شیبا':'shiba inu','رپد بیت کوین':'wrapped bitcoin',
           'رپد اتر':'weth','bnb coin':'BNB'}
COINS = 'https://api.coingecko.com/api/v3/'
ERRORS = (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, IndexError,
          OSError, OverflowError, RecursionError, RuntimeError, HTTPException)


class Gate:
    name = 'gate'
    endpoint = GATE+'candlesticks'
    intervals = {**STEPS,'15m':900,'4h':14400,'1d':86400}
    limit = 1000

    def symbol(self, q):
        return q.base+'_'+q.quote

    def rows(self, q, opener):
        rows = get(self.endpoint, dict(currency_pair=self.symbol(q), interval=q.interval,
                                       **{'from':q.start, 'to':q.end-1}), opener)
        yield from decode('gate', rows, q.step)


VENUES = (*REGISTRY, Gate())


# Batch rate limits supplement the persistent, split-scoped cache.
batch_limits = ContextVar('batch_limits', default=None)


def news_backup(meta,data):
    # Independent publisher. Keep original denial, date checks and attribution.
    wire=meta.get('wire',{})
    if wire.get('http')==403 or wire.get('outcome')=='SKIPPED_ACCESS_DENIED':
        extra,content=fetch({'backup_wire':'https://decrypt.co/feed'})
        meta.update(extra)
        data.update(content)


def fetch(sources):
    """Reuse the read-only capture adapter. Retain only provenance after parsing."""
    with TemporaryDirectory() as tmp, ThreadPoolExecutor(8) as pool:
        folder = Path(tmp)
        records, data, jobs = {}, {}, {}
        cache=incremental.active.get()
        feeds={}
        # Submit the optional chart after its matching asset request completes.
        def chart_after(primary,url):
            try:
                first=primary.result()
            except ERRORS:
                first={}
            if first.get('http')==429:
                return dict(url=url,http=None,outcome='SKIPPED_RATE_LIMIT',received_at=utc(time.time()))
            return capture(folder,'supply_history',url,providers.authorize)
        for k in sorted(sources,key=lambda key:key=='supply_history'):
            v=sources[k]
            url = v[0] if isinstance(v,tuple) else v
            if cache and k in incremental.REFRESH and providers.key_status(k)!='API_KEY_REQUIRED':
                saved=incremental.snapshot(cache,k,time.time())
                if saved:
                    records[k]=dict(url=url,http=None,received_at=saved['received'],outcome='CACHE_HIT')
                    data[k]=saved
                    continue
            until=incremental.cooldown(cache,url,time.time()) if providers.key_status(k)!='API_KEY_REQUIRED' else 0
            if until:
                records[k]=dict(url=url,http=None,outcome='SKIPPED_RATE_LIMIT',
                                retry_at=utc(until),received_at=utc(time.time()))
                continue
            if (batch_limits.get() and urlsplit(url).hostname in batch_limits.get()
                    and providers.key_status(k)!='API_KEY_REQUIRED'):
                records[k]=dict(url=url,http=None,outcome='SKIPPED_RATE_LIMIT',received_at=utc(time.time()))
                continue
            blocked=incremental.forbidden(cache,k,url,time.time())
            if blocked and providers.key_status(k)!='API_KEY_REQUIRED':
                records[k]=dict(url=url,http=None,outcome='SKIPPED_ACCESS_DENIED',
                                retry_at=utc(blocked),received_at=utc(time.time()))
                continue
            if cache and k in adaptive.FEEDS:
                previous=cache.load(incremental.feed_scope(cache,k),k)
                validators=incremental.feed_headers(previous,url)
                feeds[k]=previous if previous and previous['url']==url else None
                jobs[k]=pool.submit(capture,folder,k,v,providers.authorize,validators)
                continue
            if k=='supply_history' and 'project' in jobs:
                jobs[k]=pool.submit(chart_after,jobs['project'],v)
                continue
            if providers.key_status(k)=='API_KEY_REQUIRED':
                records[k]=dict(url=v[0] if isinstance(v,tuple) else v,http=None,outcome='API_KEY_REQUIRED',
                                received_at=utc(time.time()))
            else:
                jobs[k]=pool.submit(capture, folder, k, v, providers.authorize)
        for k, job in jobs.items():
            try:
                r = records[k] = job.result()
            except ERRORS as exc:
                records[k]=dict(url=sources[k][0] if isinstance(sources[k],tuple) else sources[k],received_at=utc(time.time()),http=None,
                                outcome=type(exc).__name__)
                continue
            if r['http']==403:
                until=incremental.forbidden(cache,k,r['url'],time.time(),denied=True)
                if until:
                    r['retry_at']=r['local_retry_at']=utc(until)
            if r['http']==429:
                now=time.time()
                delay=r.get('retry_seconds',300)
                until=incremental.cooldown(cache,r['url'],now,delay)
                r['retry_at']=utc(until or now+delay)
                if batch_limits.get() is not None:
                    batch_limits.get().add(urlsplit(r['url']).hostname)
            if r['http']==304 and feeds.get(k) and incremental.feed_headers(feeds[k],r['url']):
                r.update(outcome='REVALIDATED',original_received_at=feeds[k]['received'],
                         new_or_changed_items=0)
            elif r['http'] != 200:
                continue
            try:
                require(r['outcome'] in ('RECEIVED','REVALIDATED'), 'BODY')
                r['validation_stage']='HTTP_TIME'
                require(bool(r.get('server_date')),'MISSING_HTTP_DATE')
                stamp = parsedate_to_datetime(r['server_date']).timestamp()
                r['date_lag_seconds']=round(_time(r['received_at']).timestamp()-stamp,3)
                r['cache_age_seconds']=int(r['age'] or 0)
                require(-3 <= _time(r['received_at']).timestamp()-stamp <= 300
                        and 0 <= int(r['age'] or 0) <= 300, 'STALE')
                if r['http']==304:
                    data[k]=list(incremental.restore(feeds[k]['items']))
                    r.pop('validation_stage')
                    continue
                r['validation_stage']='INTEGRITY'
                body = (folder/(k+'.raw')).read_bytes()
                require(sha256(body).hexdigest()==r['sha256'], 'DIGEST')
                r['validation_stage']='DECODE'
                if k in adaptive.FEEDS:
                    data[k]=adaptive.rss(body)
                    if cache:
                        incremental.feed_record(cache,k,r,data[k],feeds[k])
                elif k=='policy' or k in domain_sources.TEXT or k=='distribution':
                    data[k]=body.decode('utf8')
                else:
                    data[k] = json.loads(body, parse_float=str)
                r.pop('validation_stage')
            except ERRORS as exc:
                r['outcome']=str(exc) if str(exc) in ('STALE','MISSING_HTTP_DATE','DIGEST') else 'INVALID_RESPONSE'
    return records, data


class LookupFailure(ValueError):
    def __init__(self, records, candidates):
        self.records=records
        self.candidates=candidates


def resolve(asset):
    profile=selected.lookup(asset)
    if profile:
        return profile['symbol'],profile['coingecko'],{}
    name = ' '.join(asset.casefold().replace('ي','ی').replace('ك','ک').replace('‌',' ').split())
    if name.endswith('usdt') and name[:-4].upper() in NATIVE:
        name=name[:-4]
    known = {**{v:k for k,v in NATIVE.items()}, **ALIASES}
    token, sep, quote = name.replace('/', '-').partition('-')
    if sep and '/' not in name and quote!='usdt' and token.upper() not in NATIVE:
        token,sep,quote=name,'',''
    if name in known:
        token, sep, quote = known[name], '', ''
    token = known.get(token, token)
    if sep:
        require(quote=='usdt', 'QUOTE')
    require(token.upper() != 'USDT', 'PAIR')
    if token.upper() in NATIVE:
        return token.upper(), NATIVE[token.upper()], {}
    token=token.casefold()
    require(re.fullmatch(r'[a-z0-9 -]{1,48}', token), 'NAME')
    records, data = fetch({'lookup':COINS+'search?'+urlencode({'query':token})})
    if 'lookup' not in data:
        if records.get('lookup',{}).get('http')==429:
            raise LookupFailure(records,[])
        backup,body=fetch({'catalog':COINS+'coins/list'})
        records.update(backup)
        if not isinstance(body.get('catalog'),list):
            raise LookupFailure(records,[])
        data['lookup']=dict(coins=body['catalog'])
    candidates = [x for x in data['lookup']['coins']
                  if token in (x['name'].casefold(), x['symbol'].casefold())]
    if len(candidates)!=1:
        raise LookupFailure(records, [dict(name=x.get('name'),symbol=x.get('symbol'),id=x.get('id'))
                                      for x in candidates])
    coin = candidates[0]
    require(re.fullmatch('[a-z0-9-]+',coin['id']), 'ID')
    base, _ = pair(coin['symbol'])
    require(base == coin['symbol'].upper() and base not in NATIVE, 'SYMBOL')
    for key in ('catalog','lookup'):
        if key in records:
            records[key]['binding']='UNIQUE_LOOKUP'
            break
    return base, coin['id'], records


def metadata(q):
    return {'meta_'+p.name:(GATE+'currency_pairs/'+p.symbol(q) if p.name=='gate'
                            else endpoint(p.name,p.symbol(q))) for p in VENUES}


def matched(q, records, data, cutoff):
    good = set()
    for p in VENUES:
        key = 'meta_'+p.name
        r = records.setdefault(key,dict(outcome='MISSING_METADATA'))
        try:
            require(0 <= cutoff-_time(r['received_at']).timestamp() <= 300, 'TIME')
            if p.name=='gate':
                require(active('gate', q.base, data[key]), 'INACTIVE')
            else:
                verify_instrument_metadata(p.name, {'venue_symbol':p.symbol(q)}, q.base, q.quote,
                    dict(source_url=r['url'], retrieved_at=r['received_at'],payload=data[key]),
                    as_of=cutoff, max_age_seconds=300)
            good.add(p.name)
        except ERRORS:
            r['binding']='UNVERIFIED'
        else:
            r['binding']='ACTIVE_SPOT_PAIR'
    return good


def book(raw, venue, cutoff, instrument=None):
    if venue=='kucoin':
        require(isinstance(raw,dict) and raw.get('code')=='200000','KUCOIN_STATUS')
        raw=raw.get('data')
        require(isinstance(raw,dict),'KUCOIN_DATA')
        stamp=raw.get('time')
    elif venue=='okx':
        require(raw['code']=='0','BOOK')
        raw = raw['data'][0]
        stamp = raw['ts']
    elif venue=='coinbase':
        stamp = _time(raw['time']).timestamp()*1000
    elif venue=='gate':
        stamp = raw['update']
    else:
        raise ValueError('NO_EVENT_TIMESTAMP')
    require(stamp is not None,'NO_EVENT_TIMESTAMP')
    if venue=='kucoin':
        require(str(stamp).isdigit() or (isinstance(stamp,float) and stamp.is_integer()),'INVALID_TIMESTAMP')
    stamp = int(stamp)/1000
    require(stamp<=cutoff,'BOOK_FUTURE')
    require(cutoff-stamp<=15,'BOOK_AGE')
    if venue=='kucoin':
        for side in ('bids','asks'):
            require(isinstance(raw.get(side),list),'MISSING_'+side.upper())
            require(raw[side],'EMPTY_BOOK')
            for row in raw[side]:
                require(isinstance(row,(list,tuple)) and len(row)>=2,'INVALID_LEVEL')
                try:
                    require(all(D(x).is_finite() and D(x)>0 for x in row[:2]),'INVALID_AMOUNT')
                except (ArithmeticError,TypeError):
                    raise ValueError('INVALID_AMOUNT') from None
    else:
        require(raw['bids'] and raw['asks'],'EMPTY_BOOK')
    bid, ask = [[row[:2] for row in raw[k]] for k in ('bids','asks')]
    require(D(ask[0][0]) > D(bid[0][0]) > 0, 'CROSSED')
    values=domain_sources.depth(bid,ask)
    if venue=='kucoin':
        values['owner_cost']=spot_cost.reference(bid,ask,instrument or {})
    for side,levels,sign in (('buy',ask,1),('sell',bid,-1)):
        if sum(D(row[1]) for row in levels)>=1:
            price,slippage=sweep(levels,D(1),sign)
            values['one_base_'+side+'_vwap']=str(price)
            values[side+'_slippage_pct']=str(slippage)
    return utc(stamp),dict(values,bid=bid[0][0],ask=ask[0][0],unit='USDT')


def public_sources(q,coin,profile,start):
    base=q.base
    sources = {**metadata(q),
               'project':COINS+'coins/'+coin, 'macro':supplement(0)['bank'],
               'perp':supplement(0)['perp'].replace('SOLUSDTM',('XBT' if base=='BTC' else base)+'USDTM')}
    sources.update(adaptive.extra(base,coin))
    additions=domain_sources.sources(profile) if profile else {}
    if profile:
        additions.update(providers.sources(profile,start))
    sources.update(additions)
    if base=='SOL':
        sources.pop('news',None)
        sources.update(chain=CHAIN['supply_final'], status='https://status.solana.com/api/v2/incidents.json')
    return sources,additions


def public(asset, interval):
    try:
        base, coin, records = resolve(asset)
    except LookupFailure as exc:
        return dict(admission='REJECTED',reason='UNRESOLVED_OR_AMBIGUOUS_ASSET',
                    provenance=exc.records,candidates=exc.candidates,
                    prerequisite='Exact project name, chain and contract/mint' if exc.candidates
                    else 'Successful public project lookup and exact name or symbol')
    except ERRORS:
        return dict(admission='REJECTED',reason='UNRESOLVED_OR_AMBIGUOUS_ASSET')
    issues = {}
    def optional(stage, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ERRORS as exc:
            issues[stage] = type(exc).__name__
            return None

    symbol = base+'-USDT'
    step = INTERVALS[interval]
    from tools import regime_windows
    # Load optional analytics before taking the quote window.
    optional("regime_engine", regime_windows.engine)
    start = int(time.time())
    end = start//step*step
    q = Query(base,'USDT',interval,end-64*step,end,start)
    profile=selected.REGISTRY.get(base)
    benchmark=profile['benchmark'] if profile else 'BTC'
    bq = Query(benchmark,'USDT',interval,q.start,end,start)
    sources,additions=public_sources(q,coin,profile,start)
    sources.update({'ref_'+k:v for k,v in metadata(bq).items()})
    cache=incremental.active.get()
    def series(ticker):
        return collect(ticker, interval=interval, count=64, providers=VENUES,
                       clock=time.time,
                       opener=build_opener(NoRedirect).open,cache=cache)
    with ThreadPoolExecutor(3) as pool:
        primary = pool.submit(series,symbol)
        reference = pool.submit(series,benchmark+'-USDT')
        meta, data = fetch(sources)
        main, ref = primary.result(), optional('regime', reference.result)
    optional('news_backup',news_backup,meta,data)
    records.update(meta)
    initial={}
    if not any(row['status']=='OK' for row in main['sources']) and any(
            row['status'] in ('STALE','MISSING') for row in main['sources']):
        # One alternative sampling window for sparse or short listing histories.
        initial=dict(interval=interval,outcomes=[{k:r[k] for k in ('source_id','status','reason','retrieved_at')}
                     for r in main['sources']])
        interval='30m' if interval!='30m' else '5m'
        step=INTERVALS[interval]
        main=series(symbol)
        ref=optional('regime',series,benchmark+'-USDT')
        end=int(_time(main['window_end_exclusive']).timestamp())
    preliminary=matched(q,records,data,time.time())
    calculated_main=ind.calculate(main)
    metrics=[r['metrics'] for r in calculated_main['sources']
             if r['status']=='OK' and r['source_id'] in preliminary]
    event=False
    for key in adaptive.FEEDS.intersection(data):
        try:
            screen=[]
            adaptive.context(key,data[key],base,coin,base in NATIVE,time.time(),
                             lambda domain,source,stamp,values,ttl:screen.append(values))
            event |= screen[0]['material_event']
        except ERRORS:
            continue
    try:
        incident=data['status']['incidents'][0]
        if incident['status'] in ('investigating','identified','monitoring'):
            event |= 0<=time.time()-_time(incident['updated_at'].replace('+00:00','Z')).timestamp()<=86400
    except ERRORS:
        pass
    frame=optional('confirmation',adaptive.choose,metrics,interval,event) if metrics else None
    secondary=None
    out_frame_reason='recent_event' if event else 'range_expansion_or_momentum_turn' if frame and INTERVALS[frame]<step else 'trend_persistence'
    if frame:
        secondary=optional('confirmation',collect,symbol,interval=frame,count=64,providers=VENUES,
                          clock=time.time,opener=build_opener(NoRedirect).open,cache=cache)
    history=None
    if profile and secondary and not event:
        eligible=optional('history_candidates',scenarios.candidates,main,calculated_main,preliminary) or []
        history_venues=[p for p in VENUES if p.name in eligible]
        if history_venues:
            # With little time left a full bar cannot resolve a short review.
            remaining=end+step-time.time()
            finer=[k for k,t in INTERVALS.items() if t<step and step%t==0 and t<=remaining
                   and all(k in p.intervals for p in history_venues)]
            resolution=finer[-1] if finer and remaining<step/2 else interval
            history=optional('history',collect,symbol,interval=resolution,count=288,providers=history_venues,
                            clock=time.time,opener=build_opener(NoRedirect).open,cache=cache)
    books = {'book_'+p.name:SOURCES['book_'+p.name].replace('SOL-USDT',symbol).replace('SOLUSDT',base+'USDT')
             for p in REGISTRY if p.name in preliminary}
    if 'gate' in preliminary:
        books['book_gate'] = GATE+'order_book?currency_pair='+base+'_USDT&limit=20'
    if profile and profile['contract']:
        books['explorer']=selected.explorer_api(profile)
    try:
        candidate=data['project']
        platform_id=candidate['asset_platform_id']
        explorers={'ethereum':'eth.blockscout.com','base':'base.blockscout.com',
                   'optimistic-ethereum':'optimism.blockscout.com','arbitrum-one':'arbitrum.blockscout.com',
                   'polygon-pos':'polygon.blockscout.com'}
        mint=candidate['platforms'][platform_id]
        require(candidate['id']==coin and candidate['symbol'].upper()==base,'PROJECT')
        if not profile and platform_id in explorers and re.fullmatch('0x[0-9a-fA-F]{40}',mint):
            books['explorer']='https://'+explorers[platform_id]+'/api/v2/tokens/'+mint
        if (candidate['id']==coin and candidate['symbol'].upper()==base and
                candidate['asset_platform_id']=='solana' and re.fullmatch('[1-9A-HJ-NP-Za-km-z]{32,44}',mint)):
            books['token_supply']=rpc('getTokenSupply',[mint,FINALIZED])
    except ERRORS:
        pass
    # Collect optional context before the time-sensitive book, never in the signal inputs.
    btc_packets = None
    if profile and cache and 'kucoin' in preliminary:
        btc_verified = base=='BTC' or (benchmark=='BTC' and 'kucoin' in matched(
            bq, {k:dict(records.get('ref_'+k,{})) for k in metadata(bq)},
            {k:data['ref_'+k] for k in metadata(bq) if 'ref_'+k in data}, time.time()))
        if btc_verified:
            try:
                btc_packets = btc_context.collect(base,time.time(),cache,build_opener(NoRedirect).open)
            except ERRORS:
                btc_packets = None
    more, raw = optional('liquidity',fetch,books) or ({},{})
    records.update(more)
    data.update(raw)
    cutoff = time.time()
    as_of = utc(cutoff)
    out = dict(asset=symbol, mode='LIVE_PUBLIC_DIAGNOSTIC', as_of=as_of, interval=interval,
               window_end=utc(end), provenance=records, admission='REJECTED',
               assessment_origin='Public observations for host agent, no authenticated producer')
    out['initial_window']=initial
    out['stage_errors']=issues
    if profile:
        out['profile']=profile
    good = matched(q,records,data,cutoff)
    refs = matched(bq,{k:records.setdefault('ref_'+k,dict(outcome='MISSING_METADATA')) for k in metadata(bq)},
                   {k:data['ref_'+k] for k in metadata(bq) if 'ref_'+k in data},cutoff)
    currency=data.get('currency',{}).get('data',{}) if isinstance(data.get('currency'),dict) else {}
    try:
        if 'project' not in data and profile:
            # The curated network is a reference. A token fallback also needs a venue contract match.
            project=dict(id=coin,symbol=base,asset_platform_id=profile['platform'],
                         platforms={profile['platform']:profile['contract']},tickers=[])
        elif 'project' not in data and base in NATIVE:
            require(0<=cutoff-_time(records['currency']['received_at']).timestamp()<=300,'CURRENCY_TIME')
            require(data['currency']['code']=='200000' and currency['currency']==base and
                    currency['fullName'].casefold() in (coin,coin.split('-')[0],base.casefold())
                    and 'kucoin' in good,'CURRENCY')
            records['currency']['binding']='EXCHANGE_NAME_ONLY'
            project=dict(id=coin,symbol=base,asset_platform_id=None)
        else:
            project=data['project']
            require(0 <= cutoff-_time(records['project']['received_at']).timestamp() <= 300,'PROJECT_AGE')
            records['project']['binding']='CANDIDATE'
        require(project['id']==coin and project['symbol'].upper()==base, 'PROJECT')
        platform = project['asset_platform_id']
        if base in NATIVE:
            require(platform is None, 'CHAIN')
        elif platform is not None:
            require(isinstance(platform,str) and platform and project['platforms'][platform], 'CHAIN')
        out['identity'] = dict(candidate='coingecko:'+coin, platform=platform,
                               contract=project['platforms'].get(platform) if platform else 'native',
                               approved=False, quote='exchange USDT, transfer network unresolved')
        out['identity'].update(kind='wrapped' if 'wrapped' in coin or base in ('WETH','WBTC','WSOL')
            else 'token' if platform else 'native_candidate', network_candidate=platform or coin,
            evidence='project' if 'project' in data else 'currency', market='SPOT')
        if platform:
            contract=project['platforms'][platform]
            require(isinstance(contract,str) and re.fullmatch('[a-zA-Z0-9._:-]{3,160}',contract),'CONTRACT')
            if platform in ('ethereum','base','polygon-pos','binance-smart-chain'):
                require(re.fullmatch('0x[0-9a-fA-F]{40}',contract),'EVM')
            if platform=='solana':
                require(re.fullmatch('[1-9A-HJ-NP-Za-km-z]{32,44}',contract),'MINT')
        if profile:
            require(platform==profile['platform'],'REFERENCE_NETWORK')
            if platform:
                require(contract.lower()==profile['contract'].lower(),'REFERENCE_CONTRACT')
                for key, field in (('ethplorer','address'),('explorer','address_hash')):
                    if key not in data:
                        continue
                    token=data[key]
                    if not isinstance(token,dict):
                        token={}
                    address, ticker=token.get(field), token.get('symbol')
                    # An optional service error envelope is not a contrary binding.
                    if address or ticker:
                        require((not address or address.lower()==contract.lower()) and
                                (not ticker or ticker.upper()==base),'EXPLORER_CONFLICT')
                    if not address or not ticker:
                        records[key]['excluded']='EXPLORER_INCOMPLETE'
                        del data[key]
            out['identity'].update(kind=profile['kind'],network_candidate=profile['network'],
                                   contract=profile['contract'],cmc_id=profile['cmc_id'],
                                   evidence='project' if 'project' in data else 'owner_registry')
        if base not in NATIVE:
            # Require direct exchange association for names outside the curated native set.
            linked = {x['market']['identifier'] for x in project.get('tickers') or []
                      if x['base']==base and x['target']=='USDT' and x['is_stale'] is False
                      and x['is_anomaly'] is False}
            kucoin_active='kucoin' in good
            good &= {p.name for p in VENUES if {'gate':'gate','coinbase':'gdax',
                      'okx':'okex'}.get(p.name,p.name) in linked}
            if platform and kucoin_active and isinstance(currency,dict) and currency.get('currency')==base and data['currency'].get('code')=='200000':
                chains=currency.get('chains',[])
                if profile:
                    chains=[c for c in chains if selected.matches_network(profile,c)]
                contracts=[c['contractAddress'] for c in chains if c.get('contractAddress')]
                if contract.startswith('0x'):
                    contracts=[a.lower() for a in contracts]
                    contract=contract.lower()
                if contracts and contract not in contracts:
                    good.discard('kucoin')
                    records['currency']['excluded']='CONTRACT_MISMATCH'
                elif contracts:
                    records['currency']['binding']='CONTRACT_MATCH'
                    if profile:
                        good.add('kucoin')
        if 'project' in data:
            records['project']['binding']='PUBLIC_PROJECT'
        out['identity']['venues']=sorted(good)
        if profile:
            out['identity']['spot_symbols']={p.name:p.symbol(q) for p in VENUES if p.name in good}
    except ERRORS as exc:
        out['identity_error']=str(exc) if type(exc)==ValueError else type(exc).__name__
        out.pop('identity',None)
        good.clear()
    rows, facts, outcomes = [], {}, []
    def add(domain, source, stamp, values, available, key):
        require(_time(stamp) <= _time(available) <= _time(as_of), 'TIME')
        eid = domain+'/'+source
        rows.append(dict(id=eid, domain=domain, source_id=source, status='OK', observed_at=stamp,
                         available_at=available, closed=True, candles_count=64))
        facts[eid] = dict(values, observed_at=stamp, available_at=available, provenance=key)

    def valid_series(market):
        if (market['interval']!=interval or market['window_end_exclusive']!=utc(end)
                or market['window_start']!=utc(end-64*step) or not 0 <= cutoff-end < step):
            return {}
        calculated = ind.calculate(market)
        return {r['source_id']: (r, c['metrics']) for r,c in zip(market['sources'],calculated['sources'])
                if c['status']=='OK' and _time(utc(end)) <= _time(r['retrieved_at']) <= _time(as_of)}
    series_main=valid_series(main) if main['pair']==symbol else {}
    series_ref={}
    if ref and ref.get('pair')==benchmark+'-USDT':
        series_ref=optional('regime',valid_series,ref) or {}
    for prefix, market in (('bars_',main),('benchmark_',ref)):
        if not market or prefix=='benchmark_' and 'regime' in issues:
            continue
        for row in market['sources']:
            records[prefix+row['source_id']] = dict(pair=market['pair'], url=row['source_locator'],
                received_at=row['retrieved_at'], cache=row.get('cache'), retry_at=row.get('retry_at'), window_start=market['window_start'],
                window_end=market['window_end_exclusive'], interval=interval, status=row['status'],
                reason=row['reason'], normalized_sha256=sha256(json.dumps(
                    row['candles'],sort_keys=True).encode()).hexdigest() if row['status']=='OK' else None)
    used = []
    for p, src in zip(VENUES, main['sources'],strict=True):
        v = p.name
        reason = src['reason']
        if not src['attempted']:
            status='SKIPPED'
        elif v not in good or v not in series_main:
            status='ERROR'
            reason = reason or ('IDENTITY_UNVERIFIED' if v not in good else 'STALE_OR_INVALID_WINDOW')
        else:
            status='OK'
            used.append(v)
            bars,m = series_main[v]
            candles = bars['candles']
            # Classify the preceding trend without the decision bar or future price path.
            movement=D(candles[-2]['close'])-D(candles[-22]['close'])
            scale=D(m['atr14'][-2])
            prior_regime='UP' if movement>scale else 'DOWN' if movement < -scale else 'RANGE'
            add('technical',v,utc(end),dict(prior_regime=prior_regime,base_volume=candles[-1]['base_volume'],relative_volume=adaptive.activity(candles),close=candles[-1]['close'],previous=candles[-2]['close'],
                **{k:m[k][-1] for k in ('ema20','atr14','rsi14','macd_histogram','return_volatility20_pct')}),
                bars['retrieved_at'],'bars_'+v)
            if v in refs and v in series_ref:
                other = series_ref[v][0]
                x,y = [ind.returns([D(b['close']) for b in a['candles']])[1:] for a in (bars,other)]
                r = ind.corr(x,y)
                if r is not None:
                    add('regime',v,utc(end),dict(benchmark=benchmark+'-USDT',samples=len(x),r=str(r),benchmark_return=str(y[-1])),
                        max(bars['retrieved_at'],other['retrieved_at']),['bars_'+v,'benchmark_'+v])
            key = 'book_'+v
            if key in data:
                try:
                    phase='BOOK_PARSE'
                    stamp, values = book(data[key],v,cutoff,data.get('meta_kucoin',{}).get('data') if v=='kucoin' else None)
                    phase='BOOK_TIME_BINDING'
                    require(_time(stamp)<=_time(records[key]['received_at']),'EVENT_AFTER_RECEIPT')
                    add('liquidity',v,stamp,values,records[key]['received_at'],key)
                    if v!='kucoin' and not all(side in values for side in ('one_base_buy_vwap','one_base_sell_vwap')):
                        records[key]['depth_status']='INSUFFICIENT_DEPTH'
                    elif v=='kucoin':
                        records[key]['depth_status']=values['owner_cost']['status']
                except ERRORS as exc:
                    allowed={'BOOK_AGE','BOOK_FUTURE','NO_EVENT_TIMESTAMP','CROSSED','DEPTH_ORDER','EMPTY_BOOK'}
                    allowed.update({'KUCOIN_STATUS','KUCOIN_DATA','INVALID_TIMESTAMP','INVALID_AMOUNT',
                                    'INVALID_LEVEL','MISSING_BIDS','MISSING_ASKS','EVENT_AFTER_RECEIPT','TIME'})
                    records[key].update(book_stage=phase,book_error=type(exc).__name__,
                        excluded=str(exc) if str(exc) in allowed else 'INVALID_BOOK')
        outcomes.append(dict(source_id=v,status=status,reason=reason))
    coverage = dict(main['coverage'])
    coverage.update(successful=used, failed=[o['source_id'] for o in outcomes if o['status']=='ERROR'],
                    used_for_comparison=used if len(used)>1 else [])
    coverage.pop('counts', None)
    out.update(source_coverage=coverage, source_outcomes=outcomes,
               source_counts={k:len(v) for k,v in coverage.items()}, analysis_used_sources=None)
    if not good:
        return dict(out,reason='NO_VERIFIED_SPOT_IDENTITY',
                    prerequisite='Fresh closed bars and active USDT Spot metadata linked to the exact project, network and contract')
    if secondary and secondary.get('interval')==frame and secondary.get('pair')==symbol:
        confirmation = optional('confirmation',ind.calculate,secondary)
        if not confirmation:
            secondary = None
    else:
        secondary = None
    if secondary:
        size=INTERVALS[frame]
        close_at=secondary['window_end_exclusive']
        out['supplemental_interval']=frame
        out['supplemental_reason']=out_frame_reason
        for row,calc in zip(secondary['sources'],confirmation['sources'],strict=True):
            venue=row['source_id']
            key='confirm_'+venue
            records[key]=dict(url=row['source_locator'],status=calc['status'],reason=calc['reason'],
                interval=frame,cache=row.get('cache'), retry_at=row.get('retry_at'),received_at=row['retrieved_at'],window_end=close_at)
            if (venue in used and calc['status']=='OK' and len(row['candles'])==64
                    and 0<=cutoff-_time(close_at).timestamp()<size
                    and _time(close_at)<=_time(row['retrieved_at'])<=_time(as_of)):
                facts['confirmation/'+venue]=dict(interval=frame,observed_at=close_at,
                    available_at=row['retrieved_at'],provenance=key,close=row['candles'][-1]['close'],
                    ema20=calc['metrics']['ema20'][-1])
    context = {}
    def include(domain, key, stamp, values, ttl):
        received=records[key]['received_at']
        require(_time(stamp)<=_time(received)<=_time(as_of) and
                0 <= cutoff-_time(stamp).timestamp() <= ttl,'TIME')
        if cache and key in incremental.REFRESH and records[key].get('outcome')!='CACHE_HIT':
            incremental.remember(cache,key,domain,stamp,received,values,ttl)
        context[domain+'/'+key] = dict(values, observed_at=stamp,available_at=received,provenance=key)
    for k in (*additions,'project','perp','chain','macro','status','oi','derivatives','tvl','news','secondary','fed','policy','wire','backup_wire','search_news','token_supply','explorer'):
        if k not in data:
            continue
        try:
            value = data[k]
            if records[k].get('outcome')=='CACHE_HIT':
                include(value['domain'],k,value['observed'],value['values'],value['ttl'])
            elif k in providers.EXTRA:
                providers.parse(k,value,profile,records[k]['received_at'],include)
            elif k in additions and k not in ('release','project_updates'):
                domain_sources.parse(k,value,profile,records[k]['received_at'],include,facts)
            elif k=='project':
                supply=D(value['market_data']['circulating_supply'])
                require(supply.is_finite() and supply>0,'SUPPLY')
                total=value['market_data'].get('total_supply')
                outside=str(D(total)-supply) if total and D(total)>supply else None
                details=dict(circulating=str(supply),unit=base,outside=outside)
                market=value['market_data']
                for field,n in (('total_supply',total),('max_supply',market.get('max_supply')),
                                ('market_cap_usd',(market.get('market_cap') or {}).get('usd'))):
                    if n is not None and domain_sources.number(n)>0:
                        details[field]=str(n)
                require(not total or D(total)>=supply,'SUPPLY_CONFLICT')
                include('fundamental', k, value['last_updated'], details,3600)
            elif k=='perp':
                require(base in NATIVE or 'kucoin' in good,
                        'UNRESOLVED_DERIVATIVE')
                x=value['data']
                require(value['code']=='200000' and x['symbol']==sources[k].split('/')[-1]
                        and x['status']=='Open' and x['quoteCurrency']=='USDT','PERP')
                oi, funding = D(x['openInterest']), D(x['fundingFeeRate'])
                require(oi.is_finite() and oi>=0 and funding.is_finite(),'DERIVATIVES')
                extras={}
                for field in ('volumeOf24h','turnoverOf24h','markPrice','indexPrice'):
                    if x.get(field) is not None:
                        extras[field]=str(domain_sources.number(x[field]))
                include('derivatives',k,utc(parsedate_to_datetime(records[k]['server_date']).timestamp()),
                        dict(extras,contract=x['symbol'],open_interest_contracts=str(oi),funding_fraction=str(funding),
                             time_basis='HTTP response only, no settlement inference'),60)
            elif k=='chain':
                x=value['result']
                v=x['value']
                require(x['context']['slot']>0 and v['total']==v['circulating']+v['nonCirculating']>0,'SUPPLY')
                include('on_chain',k,records[k]['received_at'],dict(finalized_slot=x['context']['slot'],
                        total_sol=str(D(v['total'])/10**9),time_basis='RPC receipt, block time unknown'),60)
            elif k=='macro':
                x=value['refRates'][0]
                require(x['type']=='EFFR' and D(x['percentRate']).is_finite(),'RATE')
                change=None
                if len(value['refRates'])>1:
                    prev=value['refRates'][1]
                    if prev['type']=='EFFR' and prev['effectiveDate']<x['effectiveDate'] and D(prev['percentRate']).is_finite():
                        change=str(100*(D(x['percentRate'])-D(prev['percentRate'])))
                include('macro',k,x['effectiveDate']+'T00:00:00Z',
                        dict(change_bp=change,effr_pct=str(x['percentRate']),time_basis='effective date only'),7*86400)
            elif k=='status':
                incident=value['incidents'][0]
                require(incident['status'] in ('investigating','identified','monitoring','resolved','postmortem'),'STATUS')
                include('news',k,incident['updated_at'].replace('+00:00','Z'),
                        dict(incident_status=incident['status'],corroborated=False),86400)
            elif k=='explorer':
                require(value['address_hash'].lower()==contract.lower() and value['symbol'].upper()==base
                        and value['type']=='ERC-20','EXPLORER_ID')
                from tools.blockscout_review import uint, units
                decimals = uint(value['decimals'], 255)
                supply = uint(value['total_supply'])
                require(supply > 0, 'TOKEN_SUPPLY')
                include('on_chain',k,utc(parsedate_to_datetime(records[k]['server_date']).timestamp()),
                        dict(contract=contract,supply=units(supply, decimals),network=platform,
                             decimals=decimals,precision_source='EXPLORER_METADATA',
                             time_basis='HTTP response, indexed block unknown'),60)
            elif k=='token_supply':
                values=adaptive.context(k,value,base,coin,False,cutoff,include)
                include('on_chain',k,records[k]['received_at'],dict(values,mint=mint,time_basis='receipt'),60)
            else:
                adaptive.context(k,value,base,coin,base in NATIVE,cutoff,include)
        except ERRORS as exc:
            # A parser may have emitted a partial value before failing validation.
            for ref in [r for r,x in context.items() if x['provenance']==k]:
                del context[ref]
            records[k]['excluded']=str(exc) if type(exc)==ValueError and re.fullmatch('[A-Z_]+',str(exc)) else type(exc).__name__
    transfer = context.get('on_chain/transfers')
    explorer = context.get('on_chain/explorer')
    if transfer and explorer and transfer['decimals'] != explorer['decimals']:
        for key in ('transfers', 'explorer'):
            context.pop('on_chain/' + key)
            records[key]['excluded'] = 'DECIMALS_CONFLICT'
    optional('news',domain_sources.news_review,context,records,profile)
    if 'news' in issues:
        for ref in list(context):
            if ref.startswith('news/') and 'headlines' in context[ref]:
                records[context.pop(ref)['provenance']]['excluded']='NEWS_REVIEW_FAILED'
    if not used:
        # Valid identity but no price window. Preserve context without admitting a price analysis.
        return dict(out, reason='NO_VERIFIED_CURRENT_WINDOW', independent_context=context,
                    prerequisite='Fresh closed bars on a verified USDT Spot market')
    # Keep non-exchange context out of the venue registry. Validate a separate inventory.
    def plan(items, cov, results, age):
        req = dict(asset=symbol,market='SPOT',interval=interval,as_of=as_of,coverage=cov,
                   source_outcomes=results,observations=items,max_age_seconds=age,
                   identity_status='METADATA_MATCHED_PROVENANCE_UNVERIFIED')
        proposal=build_conservative_plan(req)
        require(build_report(req,proposal)['scenario_status']=='NO_SIGNAL','PLAN')
        return proposal
    primary_plan=plan(rows,coverage,outcomes,step)
    names=[v['provenance'] for v in context.values()]
    aux=dict.fromkeys(('registered','attempted','selected','successful'),names)
    aux.update(used_for_comparison=[],failed=[],excluded=[])
    auxiliary=optional('context_plan',plan,[dict(id=k,domain=k.split('/')[0],source_id=v['provenance'],status='OK',
                         observed_at=v['observed_at']) for k,v in context.items()],aux,
                   [dict(source_id=k,status='OK',reason=None) for k in names],7*86400)
    if not auxiliary:
        for x in context.values():
            records[x['provenance']]['excluded']='CONTEXT_PLAN_FAILED'
        context.clear()
        auxiliary=primary_plan
    domains=[a if a['state']=='SELECT' else b for a,b in zip(primary_plan['domains'],auxiliary['domains'])]
    views = [facts['technical/'+v] for v in used]
    closes = [D(x['close']) for x in views]
    conflicts = []
    if len({D(x['close']).compare(D(x['previous'])) for x in views}) > 1:
        conflicts.append('OPPOSING_LAST_MOVES')
    if max(closes)-min(closes) > min(D(x['atr14']) for x in views):
        conflicts.append('MARKET_DISAGREEMENT')
    report=adaptive.assess(dict(out,admission='UNAUTHENTICATED', calculations=facts|context,domains=domains,
                conflicts=conflicts, price_unit='USDT/'+base,
                horizon_candidate=primary_plan['horizon'],missing_data=[d['domain'] for d in domains
                if d['state']!='SELECT']))
    optional('domain_review',domain_review,report)
    if profile:
        optional('scenarios',scenarios.attach,report,series_main,data,history,secondary)
        if 'kucoin' in used:
            from tools.forward import levels
            try:
                tick=scenarios.tick_size('kucoin',data['meta_kucoin'])
                from tools.outlook import structure
                ku,metrics=series_main['kucoin']
                report['forward_seed']=dict(levels(ku['candles'],tick),**structure(ku['candles'],metrics))
            except ERRORS as exc:
                report['forward_unavailable']=type(exc).__name__
        windows = optional("regime_windows", regime_windows.report, used, series_main,
                           series_ref, refs, benchmark, end, step)
        if windows:
            report["regime_windows"] = windows
        if btc_packets and 'kucoin' in used and (base=='BTC' or 'kucoin' in refs):
            try:
                report['btc_context'] = btc_context.report(base,btc_packets,cutoff)
            except ERRORS as exc:
                report['btc_context'] = dict(status='UNAVAILABLE',reason=type(exc).__name__)
        if 'btc_context' not in report:
            report['btc_context'] = dict(status='UNAVAILABLE')
        # Supplemental extraction stays outside evidence, decision and frozen plan inputs.
        from tools.source_review import from_feeds
        review = optional('source_review', from_feeds, profile, context, data)
        if review and review['notes']:
            report['source_review'] = review
    return report


DOMAIN_NAMES = dict(technical='تکنیکال', fundamental='بنیادی و عرضه', on_chain='درون‌زنجیره‌ای',
                    derivatives='مشتقات', liquidity='نقدینگی', news='اخبار و احساسات',
                    macro='اقتصاد کلان', regime='رژیم و همبستگی')
STATUS_NAMES = dict(ANALYZED='بررسی شد', PARTIAL='پوشش محدود', NOT_APPLICABLE='نامرتبط',
                    DATA_UNAVAILABLE='داده در دسترس نیست', INSUFFICIENT_EVIDENCE='شواهد ناکافی')
CONFLICTS = dict(OPPOSING_LAST_MOVES='جهت متفاوت آخرین حرکت', MARKET_DISAGREEMENT='اختلاف قیمت فراتر از دامنه معمول',
                 TREND_DISAGREEMENT='ناهمسویی روند بازارها', TIMEFRAME_DISAGREEMENT='تعارض مقیاس‌های زمانی',
                 FLAT_TREND='نبود روند روشن', RATE_DISAGREEMENT='اختلاف نرخ‌های مرجع')


def domain_review(report):
    """Report observable pressure separately from the host's judgment and trade eligibility."""
    facts = report['calculations']
    for domain in report['domains']:
        name = domain['domain']
        ids = domain['evidence_ids']
        domain['observed_direction'] = 'UNDETERMINED'
        domain['direction_basis'] = 'HOST_REVIEW' if ids else 'NO_EVIDENCE'
        if name == 'technical' and ids and domain['status'] != 'INSUFFICIENT_EVIDENCE':
            signs = {D(facts[k]['close']).compare(D(facts[k][field]))
                     for k in ids for field in ('ema20','previous')}
            domain['direction_basis'] = 'CLOSE_VS_EMA20_AND_PREVIOUS'
        elif name == 'liquidity' and ids:
            signs = {D(facts[k]['imbalance']).compare(0) for k in ids}
            domain['direction_basis'] = 'DISPLAYED_DEPTH_ONLY'
        else:
            continue
        if len(signs) == 1:
            domain['observed_direction'] = {1:'BULLISH', -1:'BEARISH', 0:'NEUTRAL'}[signs.pop()]
        else:
            domain['observed_direction'] = 'MIXED'


def briefing(report):
    """Traceable calculations for the host, without deriving orders or publishing levels."""
    facts=report['calculations']
    technical={k:x for k,x in facts.items() if k.startswith('technical/')}
    trends={D(x['close']).compare(D(x['ema20'])) for x in technical.values()}
    moves={D(x['close']).compare(D(x['previous'])) for x in technical.values()}
    if report['conflicts']:
        view='شواهد متعارض‌اند و جهت قابل اتکا نیست'
        revisit='پایان کندل بعدی و همسویی قیمت‌ها و مقیاس‌ها را بررسی کنید'
    elif trends=={1} and moves=={1}:
        view='آخرین حرکت صعودی و بالای میانگین نمایی ۲۰ دوره است'
        revisit='افت زیر میانگین همراه با ضعف مومنتوم فرضیه ادامه رشد را تضعیف می‌کند'
    elif trends=={-1} and moves=={-1}:
        view='افت آخرین کندل با ماندن زیر میانگین نمایی ۲۰ دوره همسو است'
        revisit='بازپس‌گیری میانگین همراه با افزایش حجم فرضیه تداوم افت را تضعیف می‌کند'
    elif trends=={-1} and moves=={1}:
        view='قیمت برگشته اما هنوز زیر میانگین است و چرخش روند تأیید نشده است'
        revisit='دوام بازگشت، حجم و عبور از میانگین را در کندل بسته بعدی بررسی کنید'
    elif trends=={1} and moves=={-1}:
        view='قیمت بالای میانگین مانده ولی آخرین کندل از عقب‌نشینی حکایت دارد'
        revisit='ادامه افت و از دست رفتن میانگین فرضیه اصلاح موقت را تضعیف می‌کند'
    else:
        view='حرکت آخر جهت روشنی را تأیید نمی‌کند'
        revisit='جهت کندل بعدی را همراه با حجم و مومنتوم بسنجید'
    venues=report.get('diagnostics',{}).get('venues',{})
    triggered=[k for k,v in venues.items() if v['state']=='TRIGGERED']
    states={v['state'] for v in venues.values()}
    if report.get('scenario_status')=='RESEARCH_EXIT':
        opportunity='شکست حمایت با حجم و مومنتوم نزولی، هشدار خروج فقط برای دارایی موجود'
    elif triggered and not report.get('signals'):
        opportunity='شرط اولیه برقرار است اما کنترل‌های قیمت، هزینه، زمان یا رویداد برای سیگنال کافی نیست'
    elif triggered:
        opportunity='شرط فنی در '+', '.join(triggered)+' مشاهده شد، پذیرش معاملاتی ندارد'
    elif not states or 'INSUFFICIENT_EVIDENCE' in states:
        opportunity='شواهد برای تأیید فرصت کافی نیست. نبود فرصت اثبات نشده است'
    else:
        opportunity='در زمان قطع داده‌ها شرط فنی معتبر و به‌موقع مشاهده نشد'
    if not report.get('signals'):
        reasons = [k+' '+(v.get('signal_blocker') or v['signal_error'])
                   for k,v in venues.items() if v.get('signal_blocker') or v.get('signal_error')]
        if report.get('signal_reason'):
            reasons.append(report['signal_reason'])
        if not reasons:
            reasons.append(opportunity)
    else:
        reasons = ['فقط برای بررسی شخصی']
    constraints=report['review']['constraints']
    event_ids=[k for k in constraints if k in facts and k.startswith(('news/','macro/'))]
    funding={k:D(x['funding_fraction']) for k,x in facts.items() if 'funding_fraction' in x}
    context=[]
    if funding and min(funding.values())<0<max(funding.values()):
        context.append('علامت نرخ تأمین مالی در قراردادها یکسان نیست. با تفاوت بازار و زمان تسویه، '
                       'فشار یک‌طرفه تأیید نمی‌شود ['+', '.join(funding)+']')
    if technical and all(D(x['relative_volume'])<1 for x in technical.values() if x.get('relative_volume')) and all(
            x.get('relative_volume') for x in technical.values()):
        context.append('حجم آخرین کندل در بازارهای بررسی‌شده زیر میانگین ۲۰ کندل قبلی بود. تداوم حرکت تأیید حجمی ندارد.')
    if report['conflicts']:
        risk='، '.join(CONFLICTS.get(k,k) for k in report['conflicts'])
    elif event_ids and any(k!='news/search_news' for k in event_ids):
        risk='تغییر شرایط پیرامون خبر یا رویداد ['+', '.join(event_ids)+']'
    elif not any(k.startswith('liquidity/') for k in facts):
        risk='عمق تازه در دسترس نیست و هزینه جابه‌جایی قیمت نامعلوم است'
    elif len(technical)==1:
        risk='قیمت تنها از یک صرافی تأیید شده است'
    elif any('RANGE_SHOCK' in v.get('risks',[]) for v in venues.values()):
        risk='جهش دامنه نوسان و احتمال بازگشت سریع'
    elif any(k.startswith('regime/') for k in constraints):
        risk='همبستگی قوی با بازار مرجع ['+', '.join(k for k in constraints if k.startswith('regime/'))+']'
    else:
        risk='برگشت حرکت با افت حجم یا کاهش عمق دفتر سفارش'
    count=sum(bool(d['evidence_ids']) for d in report['domains'])
    return dict(signal_review=dict(status=report.get('scenario_status','NO_SIGNAL'), triggered_venues=triggered,
                basis='PUBLIC_DIAGNOSTIC_ONLY', requires_host_review=True,
                unresolved=[d['domain'] for d in report['domains'] if not d['evidence_ids']],
                stage_errors=list(report.get('stage_errors',{}))),
                view=view,context=context,technical_refs=list(technical),opportunity=opportunity,risk=risk,
                reassess=revisit,no_signal_reasons=reasons,domains_with_evidence=count,
                limited_domains=[d['domain'] for d in report['domains']
                                 if d['status'] not in ('ANALYZED','NOT_APPLICABLE')])


def source_lines(report):
    records=report.get('provenance',{})
    groups={}
    lines=[]
    used=report.get('analysis_used_sources') or []
    if used:
        lines.append('منابع محاسبات — '+', '.join(used))
        times=[r['received_at'] for k,r in records.items() if k in used and r.get('received_at')]
        if times:
            lines.append('بازه دریافت UTC از '+min(times,key=_time)+' تا '+max(times,key=_time))
    for k,r in records.items():
        if k in used or r.get('usage')=='identity':
            continue
        reason=r.get('excluded') or r.get('reason') or r.get('outcome')
        if r.get('http') and r['http'] not in (200,304):
            reason='HTTP '+str(r['http'])
        if isinstance(reason,str) and reason.startswith('HTTP_'):
            reason=reason.replace('_',' ')
        if reason and reason!='RECEIVED':
            groups.setdefault(reason,[]).append(k)
    descriptions={'NO_EVENT_TIMESTAMP':'زمان رویداد دفتر سفارش نامعلوم','BOOK_AGE':'دفتر قدیمی',
                  'BOOK_FUTURE':'زمان آینده','INVALID_BOOK':'ساختار دفتر نامعتبر','EMPTY_BOOK':'دفتر خالی',
                  'API_KEY_REQUIRED':'کلید اختیاری تنظیم نشده','STALE':'پاسخ قدیمی',
                  'INVALID_RESPONSE':'ساختار پاسخ نامعتبر','UNSUPPORTED_INTERVAL_OR_COUNT':'بازه یا تعداد کندل پشتیبانی نمی‌شود',
                  'INVALID_OR_STALE':'نامعتبر یا قدیمی','NO_RECENT_MATCH':'بدون خبر تازه مرتبط',
                  'NO_MATCHING_CURRENT_WINDOW_OR_BINDING':'پنجره زمانی یا تطبیق بازار تأیید نشد',
                  'TIME':'خارج از زمان مجاز','NO_UPCOMING_RELEASE':'بدون انتشار نزدیک در تقویم',
                  'DUPLICATE_STORIES':'خبر تکراری','Invalid, stale or insufficient depth':'دفتر نامعتبر، قدیمی یا کم‌عمق'}
    if 'NO_RECENT_MATCH' in groups:
        lines.append('بدون خبر تازه مرتبط — '+', '.join(groups.pop('NO_RECENT_MATCH')))
    if groups:
        lines.append('منابع ناموفق یا کنارگذاشته‌شده')
        lines.extend('• '+descriptions.get(reason,reason)+' — '+', '.join(keys) for reason,keys in groups.items())
    return lines


def observation(ref,x):
    """Only trusted labels and typed evidence fields. Never render remote instructions."""
    if ref.startswith('technical/'):
        return (f"پایانی {x['close']}، قبلی {x['previous']}، میانگین نمایی ۲۰ دوره {D(x['ema20']):.6g}، "
                f"شاخص قدرت نسبی {D(x['rsi14']):.1f}، دامنه معمول {D(x['atr14']):.4g}")
    if ref.startswith('confirmation/'):
        return f"پایانی {x['interval']} برابر {x['close']} در {x['observed_at']}"
    if ref.startswith('liquidity/'):
        return f"تقاضا {x['bid']} و عرضه {x['ask']} در {x['observed_at']}، شکاف {D(x['spread_bps']):.3g} واحد پایه"
    if ref == 'on_chain/transfers' and x.get('finality') == 'UNKNOWN':
        return (f"{x['sample_count']} انتقال نمونه به مجموع {x['sample_volume']} {x['unit']}، "
                "قطعیت زنجیره نامعلوم و فروش احراز نشده است")
    if ref.startswith('regime/'):
        return f"همبستگی با {x['benchmark']} در {x['samples']} بازده هم‌زمان {D(x['r']):.2f}"
    if x.get('headlines'):
        return f"آخرین زمان ثبت‌شده {x['observed_at']}، شمار تیترها سنجه احساسات نیست"
    if ref=='fundamental/unlocks' and x.get('upcoming'):
        return f"آزادسازی بعدی {x['amount']} {x['unit']} در {x['upcoming'][0][0]}"
    if x.get('within_horizon'):
        return 'نخستین رویداد زمان‌بندی‌شده در '+x['within_horizon'][0][0]
    fields={'market_index':'شاخص بازار از ۱۰۰','amount':'مقدار آزادسازی','settled_fraction':'نرخ تسویه قبلی',
            'burnt_eth':'اتر سوزانده شده','total_supply':'عرضه کل','circulating':'عرضه در گردش','market_cap_usd':'ارزش بازار دلاری','total_sol':'عرضه SOL',
            'change_pct':'تغییر درصدی','implied_supply_change_pct':'تغییر درصدی عرضه ضمنی',
            'tvl_usd':'ارزش دلاری قفل‌شده','holders':'دارندگان','funding_fraction':'نرخ تأمین مالی به کسر',
            'oi_change_pct':'درصد تغییر موقعیت باز','mark_basis_pct':'درصد اختلاف مارک با نقدی',
            'open_interest_contracts':'قرارداد باز','effr_pct':'درصد نرخ مؤثر وجوه فدرال',
            'dff_pct':'درصد نرخ روزانه','yoy_pct':'درصد تغییر سالانه','annual_rate_pct':'درصد تورم سالانه',
            'annual_release_pct':'درصد توزیع سالانه','escrow_xrp':'موجودی امانی XRP'}
    details=[]
    for k,label in fields.items():
        if x.get(k) is None:
            continue
        value=D(x[k])
        if k=='funding_fraction':
            label='نرخ تأمین مالی به درصد'
            value*=100
        shown=f'{value:,.2f}' if abs(value)>=1000 else f'{value:.6g}'
        details.append(label+' '+shown)
    return '، '.join(details[:3]+[x['observed_at'][:10]])


def persian(report):
    """Standalone deterministic report. The host supplies the final contextual judgment."""
    lines=[f"بازار نقدی {report.get('asset') or 'نامشخص'} | {report['admission']} | {report.get('scenario_status','NO_SIGNAL')}",
           'شناسه تحلیل '+report.get('analysis_id','—')+' | UTC '+(report.get('as_of') or report.get('requested_at','—'))]
    for signal in report.get('signals',[]):
        lines.append('سیگنال آزمایشی '+signal['venue']+' — '+signal['side']+' | USDT')
        if signal['side']=='BUY':
            lines.append(f"ورود مرجع {signal['entry']}، هدف {signal['target']}، حد ضرر {signal['stop']}")
        else:
            lines.append(f"خروج از دارایی موجود {signal['exit']}، شکست حمایت {signal['broken_support']}")
        lines.append('زمان قیمت مرجع '+signal['quote_at']+' | بازبینی '+signal['review_at']+' | '+signal['signal_id'])
        lines.append('بازبینی لازم است' if signal['review_due'] else 'پیش از تصمیم قیمت، شرایط ابطال و عمق را دوباره بررسی کنید')
    if report.get('provenance'):
        reused=sum((r.get('cache') or {}).get('reused',0) for r in report['provenance'].values())
        hits=[k for k,r in report['provenance'].items() if r.get('outcome') in ('CACHE_HIT','REVALIDATED')]
        if reused or hits:
            lines.append(f'کندل‌های بازیابی‌شده از حافظه محلی {reused} | منابع بازاستفاده‌شده '+', '.join(hits))
    from tools import btc_risk
    lines.extend(btc_context.lines(report.get('btc_context')))
    lines.extend(btc_risk.lines(report.get('btc_risk')))
    usage=report.get('cache_usage')
    if usage:
        lines.append(f"کندل تازه {usage['fetched_bars']}، حداقل درخواست حذف‌شده {usage['avoided_calls_lower_bound']}")
    for key,row in report.get('provenance',{}).items():
        if row.get('retry_at'):
            denied=(row.get('http')==403 or row.get('reason') in ('HTTP_403','SKIPPED_ACCESS_DENIED')
                    or row.get('outcome')=='SKIPPED_ACCESS_DENIED')
            label='پایان مکث محلی پس از ۴۰۳' if denied else 'محدودیت درخواست تا'
            lines.append(f"{key} | {label} {row['retry_at']}")
    for group in (usage or {}).get('matching_denials',[]):
        lines.append('پاسخ یکسان ۴۰۳ با علت نامشخص برای '+', '.join(group))
    for key,alt in report.get('alternative_evidence',{}).items():
        lines.append(f"شاهد جایگزین برای {key} فقط در زمینهٔ {alt['field']} از {alt['reference']}")
    comparison=report.get('comparison',{})
    if comparison.get('analysis_id'):
        lines.append(f"نمونهٔ قبلی {comparison['analysis_id']} | وضعیت قبلی و فعلی کوکوین "
                     f"{comparison.get('previous_setup')} → {comparison.get('current_setup')}")
        if comparison.get('previous_blocker'):
            lines.append(f"مانع قبلی {comparison['previous_blocker']}، مانع فعلی {comparison.get('current_blocker') or 'گزارش نشده'}")
        if 'ask_change_pct' in comparison:
            lines.append(f"تغییر مظنهٔ فروشنده {D(comparison['ask_change_pct']):.3f}٪")
    gaps=report.get('evidence_review',{}).get('priority_review',[])
    if gaps:
        lines.append('شکاف‌های مهم برای تصمیم — '+', '.join(DOMAIN_NAMES[k] for k in gaps))
    for key,error in report.get('cache_errors',{}).items():
        lines.append(f'خطای ذخیره‌سازی محلی {key} — {error}')
    for stage,error in report.get('stage_errors',{}).items():
        lines.append(f'خطا در بخش {stage} — {error}')
    coverage=report.get('source_coverage')
    if coverage:
        lines.append(f"از {len(coverage['attempted'])} صرافی بررسی‌شده، منابع قابل استفاده "
                     + (', '.join(coverage['successful']) or 'هیچ‌کدام'))
    if report.get('initial_window'):
        lines.append('تغییر بازه به دلیل نقص داده — '+report['initial_window']['interval']+' → '+report['interval'])
    if report['admission']=='REJECTED':
        if 'requested_asset' in report:
            lines.append('درخواست — '+report['requested_asset'])
        if 'supported' in report:
            lines.append('دارایی یا جفت خارج از فهرست پشتیبانی است. بازار نقدی با USDT برای '+', '.join(report['supported']))
        else:
            reasons={'NO_VERIFIED_CURRENT_WINDOW':'کندل بسته، تازه و پیوسته در دسترس نیست',
                     'NO_VERIFIED_SPOT_IDENTITY':'هویت دارایی یا بازار نقدی تأیید نشد',
                     'INVALID_REQUEST_OR_EVIDENCE':'درخواست یا شواهد از کنترل اعتبار عبور نکردند'}
            lines.append(reasons.get(report['reason'],'هویت یا شواهد جاری کافی نیست')+' — '+report['reason'])
            if report.get('identity_error'):
                lines.append('تعارض یا نقص هویتی — '+report['identity_error'])
            lines.extend(row['source_id']+' — '+str(row['reason']) for row in report.get('source_outcomes',[])
                         if row['status']!='OK')
            for ref,x in report.get('independent_context',{}).items():
                lines.append(f"شاهد مستقل از کندل [{ref}] — {x['observed_at']}")
            lines.extend(source_lines(report))
        lines.append('تحلیل متوقف شد. داده تاریخی جایگزین بازار جاری نشده است.')
        return '\n'.join(lines)
    if 'briefing' in report.get('stage_errors',{}):
        lines.append('خلاصه در دسترس نیست. شواهد هر بخش در ادامه آمده است.')
        summary=dict(view='ارزیابی کلی نامشخص',technical_refs=[],opportunity='فرصت احراز نشد',
                     risk='خلاصه ناقص',no_signal_reasons=['خطای تولید خلاصه'],
                     domains_with_evidence=sum(bool(d['evidence_ids']) for d in report['domains']),
                     reassess='نیازمند بازبینی')
    else:
        summary=report.get('owner_summary') or briefing(report)
    profile=report.get('profile',{})
    facts=report['calculations']
    review=report['review']
    frames=[report['interval']]
    if any(k.startswith('confirmation/') for k in facts):
        frames.append(report['supplemental_interval'])
    lines.extend([summary['view']+' ['+', '.join(summary['technical_refs'])+']',
                  summary['opportunity'],'ریسک اصلی — '+summary['risk'],
                  ('محدودیت اجرا — ' if report.get('signals') else 'دلایل NO_SIGNAL — ')+'، '.join(summary['no_signal_reasons']),
                  f"{profile.get('name',report['asset'])} روی {report['identity']['network_candidate']} | بازه‌ها "
                  +', '.join(frames)+f" | شواهد در {summary['domains_with_evidence']} حوزه از ۸",
                  'آخرین کندل بسته در '+report['window_end']+'، قیمت‌ها به تتر'])
    personal=report.get('personal_review',{})
    if personal:
        lines.append('نتیجهٔ اولیه برای بررسی عامل — '+personal['preliminary'])
    if personal.get('news'):
        lines.append('احساسات عمومی '+personal['news']['market_sentiment']+' | پوشش اخبار '+personal['news']['coverage'])
        lines.append('محدودیت‌های اطمینان — '+', '.join(personal['confidence_limits']))
        for venue,row in personal['quotes'].get('comparisons',{}).items():
            lines.append(f"مقایسه با کوکوین {venue} — {row['status']}"+(
                f" | اختلاف {D(row['gap_bps']):.2f} واحد پایه" if 'gap_bps' in row else ''))
    lines.extend(summary.get('context',[]))
    for d in report['domains']:
        name=d['domain']
        lines.append('\n'+DOMAIN_NAMES[name]+' — '+STATUS_NAMES[d['status']])
        directions={'BULLISH':'صعودی','BEARISH':'نزولی','NEUTRAL':'خنثی',
                    'MIXED':'متعارض','UNDETERMINED':'نامشخص'}
        assessment=personal.get('domains',{}).get(name)
        if assessment and name not in ('technical','liquidity'):
            lines.append('برداشت اولیه — '+directions[assessment['direction']]+'، '+assessment['basis']+' | '+assessment['importance'])
        elif 'observed_direction' in d:
            basis={'DISPLAYED_DEPTH_ONLY':'فقط عمق لحظه‌ای',
                   'CLOSE_VS_EMA20_AND_PREVIOUS':'قیمت پایانی نسبت به میانگین و کندل قبل',
                   'NO_EVIDENCE':'شواهد ناکافی','HOST_REVIEW':'نیازمند تفسیر عامل'}
            lines.append('جهت شواهد — '+directions[d['observed_direction']]+'، '+basis[d['direction_basis']])
        for key,reason in d.get('unavailable',{}).items():
            if reason not in ('NO_RECENT_MATCH','RECEIVED','UNVERIFIED'):
                lines.append(f'محدودیت {key} — {reason}')
        if name=='fundamental' and profile:
            lines.append(profile['supply_model'])
        if name == 'regime' and report.get('regime_windows'):
            from tools.regime_windows import describe
            lines.extend(describe(row) for row in report['regime_windows'])
        refs=list(d['evidence_ids'])
        if name=='technical':
            refs.extend(k for k in facts if k.startswith('confirmation/'))
        for ref in refs:
            x=facts[ref]
            interpretation=x['interpretation']
            if ref=='fundamental/project' and d.get('unlock_calendar')=='NOT_APPLICABLE':
                interpretation='تغییر عرضه به تنهایی حجم فروش را مشخص نمی‌کند'
            lines.append(f"[{ref}] {observation(ref,x)}. {interpretation}")
        if not refs:
            lines.append('منبع قابل استفاده یافت نشد. '+', '.join(d.get('checked',[])))
        if d.get('impact'):
            lines.append(d['impact'])
    cost=facts.get('liquidity/kucoin',{}).get('owner_cost',{})
    lines.append('\nهزینه مرجع KuCoin Spot برای ۵۰۰ تتر، پیش از کارمزد خرید')
    if cost.get('status')=='ESTIMATED':
        lines.append(f"[liquidity/kucoin] نرخ اعلامی مالک ۰٫۱٪ هر سمت، کارمزد خرید {D(cost['buy_fee_usdt']):.5f} و فروش {D(cost['sell_fee_usdt']):.5f} تتر، "
                     f"لغزش خرید {D(cost['buy_slippage_pct']):.5f}٪ و فروش {D(cost['sell_slippage_pct']):.5f}٪، "
                     f"شکاف پرداختی {D(cost['spread_usdt']):.5f} تتر، حرکت لازم برای سربه‌سر {D(cost['break_even_move_pct']):.5f}٪، "
                     f"کل رفت‌وبرگشت {D(cost['roundtrip_usdt']):.5f} تتر، حرکت سربه‌سر {D(cost['break_even_move_pct']):.5f}٪")
        lines.append('برآورد لحظه‌ای با فرض ثبات نسبی عمق، بدون تأیید حساب یا توصیه اندازه موقعیت.')
    else:
        lines.append('برآورد معتبر ممکن نیست — '+cost.get('reason','دفتر تازه کوکوین موجود نیست'))
    lines.append('\nفرضیه و سناریوهای مشروط')
    lines.append(summary['reassess'])
    lines.append('برای تأیید شرط فنی، بسته شدن کندل، حجم و مومنتوم همسو و عمق تازه همان بازار لازم است.')
    lines.append('توضیح رقیب — '+report['synthesis']['competing'])
    lines.extend(report['synthesis'].get('counterevidence',[]))
    lines.extend(scenarios.render(report))
    lines.append('\nاعتبار و بازبینی')
    if review['valid_until']:
        lines.append('اعتبار تا '+review['valid_until']+'، بازبینی در '+review['review_at'])
    else:
        lines.append('افق قطعی تعیین نشد. پس از رفع تعارض یا دریافت شواهد تازه بازبینی شود.')
    if report.get('supplemental_interval') in frames:
        reasons={'recent_event':'بررسی واکنش به رویداد تازه',
                 'range_expansion_or_momentum_turn':'بررسی تغییر دامنه یا مومنتوم',
                 'trend_persistence':'بررسی ماندگاری روند'}
        lines.append('علت انتخاب مقیاس مکمل — '+reasons[report['supplemental_reason']])
    lines.extend([review['reason'],'شرایط ابطال — '+review['invalidate']])
    lines.extend(source_lines(report))
    lines.append('شواهد عمومی‌اند. اصالت مستقل و هزینه واقعی احراز نشده است. مجوز معامله وجود ندارد.')
    return '\n'.join(lines)
