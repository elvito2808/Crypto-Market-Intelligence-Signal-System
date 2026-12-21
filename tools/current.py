"""Public, on-demand evidence for the host analyst. No credentials or signal authority."""
import json
from http.client import HTTPException
import re
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import build_opener

from tools import adaptive, selected, domain_sources, scenarios
from tools import indicators as ind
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
          OSError, OverflowError, RecursionError)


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


def fetch(sources):
    """Reuse the read-only capture adapter. Retain only provenance after parsing."""
    with TemporaryDirectory() as tmp, ThreadPoolExecutor(8) as pool:
        folder = Path(tmp)
        jobs = {k:pool.submit(capture, folder, k, v) for k,v in sources.items()}
        records, data = {}, {}
        for k, job in jobs.items():
            try:
                r = records[k] = job.result()
            except (HTTPException, OSError, ValueError) as exc:
                records[k]=dict(url=sources[k],received_at=utc(time.time()),http=None,
                                outcome=type(exc).__name__)
                continue
            if r['http'] != 200:
                continue
            try:
                require(r['outcome']=='RECEIVED', 'BODY')
                stamp = parsedate_to_datetime(r['server_date']).timestamp()
                require(-3 <= _time(r['received_at']).timestamp()-stamp <= 300
                        and 0 <= int(r['age'] or 0) <= 300, 'STALE')
                body = (folder/(k+'.raw')).read_bytes()
                require(sha256(body).hexdigest()==r['sha256'], 'DIGEST')
                if k in adaptive.FEEDS:
                    data[k]=adaptive.rss(body)
                elif k=='policy' or k in domain_sources.TEXT or k=='distribution':
                    data[k]=body.decode('utf8')
                else:
                    data[k] = json.loads(body, parse_float=str)
            except ERRORS:
                r['outcome']='INVALID_OR_STALE'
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
        r = records[key]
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


def book(raw, venue, cutoff):
    if venue=='kucoin':
        require(raw['code']=='200000', 'BOOK')
        raw = raw['data']
        stamp = raw['time']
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
    stamp = int(stamp)/1000
    require(0 <= cutoff-stamp <= 15, 'BOOK_AGE')
    bid, ask = [[row[:2] for row in raw[k]] for k in ('bids','asks')]
    require(D(ask[0][0]) > D(bid[0][0]) > 0, 'CROSSED')
    values=domain_sources.depth(bid,ask)
    for side,levels,sign in (('buy',ask,1),('sell',bid,-1)):
        if sum(D(row[1]) for row in levels)>=1:
            price,slippage=sweep(levels,D(1),sign)
            values['one_base_'+side+'_vwap']=str(price)
            values[side+'_slippage_pct']=str(slippage)
    return utc(stamp),dict(values,bid=bid[0][0],ask=ask[0][0],unit='USDT')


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
    symbol = base+'-USDT'
    step = INTERVALS[interval]
    start = int(time.time())
    end = start//step*step
    q = Query(base,'USDT',interval,end-64*step,end,start)
    profile=selected.REGISTRY.get(base)
    benchmark=profile['benchmark'] if profile else 'BTC'
    bq = Query(benchmark,'USDT',interval,q.start,end,start)
    sources = {**metadata(q), **{'ref_'+k:v for k,v in metadata(bq).items()},
               'project':COINS+'coins/'+coin, 'macro':supplement(0)['bank'],
               'perp':supplement(0)['perp'].replace('SOLUSDTM',('XBT' if base=='BTC' else base)+'USDTM')}
    sources.update(adaptive.extra(base,coin))
    additions=domain_sources.sources(profile) if profile else {}
    sources.update(additions)
    if base=='SOL':
        sources.pop('news',None)
        sources.update(chain=CHAIN['supply_final'], status='https://status.solana.com/api/v2/incidents.json')
    def series(ticker):
        return collect(ticker, interval=interval, count=64, providers=VENUES,
                       clock=time.time,
                       opener=build_opener(NoRedirect).open)
    with ThreadPoolExecutor(3) as pool:
        primary = pool.submit(series,symbol)
        reference = pool.submit(series,benchmark+'-USDT')
        meta, data = fetch(sources)
        main, ref = primary.result(), reference.result()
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
        ref=series(benchmark+'-USDT')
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
    frame=adaptive.choose(metrics,interval,event) if metrics else None
    secondary=None
    out_frame_reason='recent_event' if event else 'range_expansion_or_momentum_turn' if frame and INTERVALS[frame]<step else 'trend_persistence'
    if frame:
        secondary=collect(symbol,interval=frame,count=64,providers=VENUES,
                          clock=time.time,opener=build_opener(NoRedirect).open)
    history=None
    if profile and secondary and not event:
        eligible=scenarios.candidates(main,calculated_main,preliminary)
        providers=[p for p in VENUES if p.name in eligible]
        if providers:
            # With little time left a full bar cannot resolve a short review.
            remaining=end+step-time.time()
            finer=[k for k,t in INTERVALS.items() if t<step and step%t==0 and t<=remaining
                   and all(k in p.intervals for p in providers)]
            resolution=finer[-1] if finer and remaining<step/2 else interval
            history=collect(symbol,interval=resolution,count=288,providers=providers,
                            clock=time.time,opener=build_opener(NoRedirect).open)
    books = {'book_'+p.name:SOURCES['book_'+p.name].replace('SOL-USDT',symbol).replace('SOLUSDT',base+'USDT')
             for p in REGISTRY if p.name in preliminary}
    if 'gate' in preliminary:
        books['book_gate'] = GATE+'order_book?currency_pair='+base+'_USDT&limit=20'
    if profile and profile['contract']:
        books['explorer']='https://eth.blockscout.com/api/v2/tokens/'+profile['contract']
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
    more, raw = fetch(books)
    records.update(more)
    data.update(raw)
    cutoff = time.time()
    as_of = utc(cutoff)
    out = dict(asset=symbol, mode='LIVE_PUBLIC_DIAGNOSTIC', as_of=as_of, interval=interval,
               window_end=utc(end), provenance=records, admission='REJECTED',
               assessment_origin='Public observations for host agent, no authenticated producer')
    out['initial_window']=initial
    if profile:
        out['profile']=profile
    good = matched(q,records,data,cutoff)
    refs = matched(bq,{k:records['ref_'+k] for k in metadata(bq)},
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
                if 'ethplorer' in data:
                    token=data['ethplorer']
                    require(token['address'].lower()==contract.lower() and token['symbol'].upper()==base,
                            'EXPLORER_CONFLICT')
                if 'explorer' in data:
                    token=data['explorer']
                    require(token['address_hash'].lower()==contract.lower() and token['symbol'].upper()==base,
                            'EXPLORER_CONFLICT')
            out['identity'].update(kind=profile['kind'],network_candidate=profile['network'],
                                   contract=profile['contract'],cmc_id=profile['cmc_id'],
                                   evidence='project' if 'project' in data else 'owner_registry')
        if base not in NATIVE:
            # Require direct exchange association for names outside the curated native set.
            linked = {x['market']['identifier'] for x in project['tickers']
                      if x['base']==base and x['target']=='USDT' and x['is_stale'] is False
                      and x['is_anomaly'] is False}
            kucoin_active='kucoin' in good
            good &= {p.name for p in VENUES if {'gate':'gate','coinbase':'gdax',
                      'okx':'okex'}.get(p.name,p.name) in linked}
            if platform and kucoin_active and isinstance(currency,dict) and currency.get('currency')==base and data['currency'].get('code')=='200000':
                chains=currency.get('chains',[])
                if profile:
                    chains=[c for c in chains if str(c.get('chainId','')).lower() in ('eth','ethereum')
                            or str(c.get('chainName','')).lower() in ('eth','ethereum','erc20')]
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
    series_ref=valid_series(ref) if ref['pair']==benchmark+'-USDT' else {}
    for prefix, market in (('bars_',main),('benchmark_',ref)):
        for row in market['sources']:
            records[prefix+row['source_id']] = dict(pair=market['pair'], url=row['source_locator'],
                received_at=row['retrieved_at'], window_start=market['window_start'],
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
            add('technical',v,utc(end),dict(base_volume=candles[-1]['base_volume'],relative_volume=adaptive.activity(candles),close=candles[-1]['close'],previous=candles[-2]['close'],
                **{k:m[k][-1] for k in ('ema20','atr14','rsi14','macd_histogram','return_volatility20_pct')}),
                bars['retrieved_at'],'bars_'+v)
            if v in refs and v in series_ref:
                other = series_ref[v][0]
                x,y = [ind.returns([D(b['close']) for b in a['candles']])[1:] for a in (bars,other)]
                r = ind.corr(x,y)
                if r is not None:
                    add('regime',v,utc(end),dict(benchmark=benchmark+'-USDT',samples=len(x),r=str(r)),
                        max(bars['retrieved_at'],other['retrieved_at']),['bars_'+v,'benchmark_'+v])
            key = 'book_'+v
            if key in data:
                try:
                    stamp, values = book(data[key],v,cutoff)
                    add('liquidity',v,stamp,values,records[key]['received_at'],key)
                except ERRORS:
                    records[key]['excluded']='Invalid, stale or insufficient depth'
        outcomes.append(dict(source_id=v,status=status,reason=reason))
    coverage = dict(main['coverage'])
    coverage.update(successful=used, failed=[o['source_id'] for o in outcomes if o['status']=='ERROR'],
                    used_for_comparison=used if len(used)>1 else [])
    coverage.pop('counts', None)
    out.update(source_coverage=coverage, source_outcomes=outcomes,
               source_counts={k:len(v) for k,v in coverage.items()}, analysis_used_sources=None)
    if not used:
        return dict(out,reason='NO_VERIFIED_CURRENT_WINDOW' if good else 'NO_VERIFIED_SPOT_IDENTITY',
                    prerequisite='Fresh closed bars and active USDT Spot metadata linked to the exact project, network and contract')
    if secondary and secondary['interval']==frame and secondary['pair']==symbol:
        size=INTERVALS[frame]
        close_at=secondary['window_end_exclusive']
        out['supplemental_interval']=frame
        out['supplemental_reason']=out_frame_reason
        for row,calc in zip(secondary['sources'],ind.calculate(secondary)['sources'],strict=True):
            venue=row['source_id']
            key='confirm_'+venue
            records[key]=dict(url=row['source_locator'],status=calc['status'],reason=calc['reason'],
                interval=frame,received_at=row['retrieved_at'],window_end=close_at)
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
        context[domain+'/'+key] = dict(values, observed_at=stamp,available_at=received,provenance=key)
    for k in (*additions,'project','perp','chain','macro','status','oi','derivatives','tvl','news','secondary','fed','policy','wire','search_news','token_supply','explorer'):
        if k not in data:
            continue
        try:
            value = data[k]
            if k in additions and k not in ('release','project_updates'):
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
                decimals=int(value['decimals'])
                supply=D(value['total_supply'])
                require(0<=decimals<=255 and supply.is_finite() and supply>0,'TOKEN_SUPPLY')
                include('on_chain',k,utc(parsedate_to_datetime(records[k]['server_date']).timestamp()),
                        dict(contract=contract,supply=str(supply.scaleb(-decimals)),network=platform,
                             time_basis='HTTP response, indexed block unknown'),60)
            elif k=='token_supply':
                values=adaptive.context(k,value,base,coin,False,cutoff,include)
                include('on_chain',k,records[k]['received_at'],dict(values,mint=mint,time_basis='receipt'),60)
            else:
                adaptive.context(k,value,base,coin,base in NATIVE,cutoff,include)
        except ERRORS as exc:
            records[k]['excluded']=str(exc) if type(exc)==ValueError and re.fullmatch('[A-Z_]+',str(exc)) else type(exc).__name__
    domain_sources.news_review(context,records,profile)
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
    auxiliary=plan([dict(id=k,domain=k.split('/')[0],source_id=v['provenance'],status='OK',
                         observed_at=v['observed_at']) for k,v in context.items()],aux,
                   [dict(source_id=k,status='OK',reason=None) for k in names],7*86400)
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
                if d['state']!='SELECT']+['INDEPENDENT_PRODUCER','EXECUTION_COSTS']))
    return scenarios.attach(report,series_main,data,history,secondary) if profile else report


def persian(report):
    """Render the checked evidence without pretending a model ran in Python."""
    title = f"بازار نقدی {report.get('asset') or 'نامشخص'} | NO_SIGNAL"
    lines = [title]
    if 'as_of' in report:
        lines.append('زمان ارزیابی به وقت جهانی ' + report['as_of'])
    if 'source_coverage' in report:
        coverage = report['source_coverage']
        lines.append(f"از {len(coverage['attempted'])} صرافی بررسی‌شده، منابع قابل استفاده "
                     + (', '.join(coverage['successful']) or 'هیچ‌کدام'))
        for row in report['source_outcomes']:
            if row['status'] != 'OK':
                lines.append(f"{row['source_id']} — {row['reason']}")
    if report['admission']=='REJECTED':
        if 'supported' in report:
            lines.append('دارایی یا جفت خارج از فهرست پشتیبانی است. بازار نقدی با USDT برای '+', '.join(report['supported']))
            return '\n'.join(lines)
        lines.append('هویت یا شواهد جاری کافی نیست. ' + report['reason'])
        if report['reason'] in ('UNRESOLVED_OR_AMBIGUOUS_ASSET','NO_VERIFIED_SPOT_IDENTITY'):
            for candidate in report.get('candidates',[]):
                lines.append(f"{candidate['name']} ({candidate['symbol']})")
            lines.append('نام دقیق پروژه و نماد را با شبکه یا قرارداد توکن بررسی کنید. ارز مقابل باید USDT باشد.')
        return '\n'.join(lines)
    identity=report['identity']
    lines.append(f"نامزد {identity['candidate']}، شبکه {identity['network_candidate']}، نوع {identity['kind']}، قرارداد {identity['contract'] or 'کاربرد ندارد'}، بدون احراز مستقل")
    lines.append('منابع تحلیل — '+', '.join(report['analysis_used_sources']))
    facts = report['calculations']
    lines.append(f"آخرین کندل بستهٔ {report['interval']} در {report['window_end']}، قیمت به تتر")
    changes, trends, books = set(), set(), []
    for ref, x in facts.items():
        domain = ref.split('/')[0]
        lines.append(f"[{ref}] {x['interpretation']}")
        if 'assessment' in x:
            lines.append(x['observed_at']+' '+', '.join(k+'='+str(v) for k,v in x.items()
                         if k not in ('assessment','interpretation','observed_at','available_at','provenance')
                         and isinstance(v,(str,int))))
        elif domain=='confirmation':
            lines.append(f"{x['interval']} در {x['observed_at']}، پایانی {x['close']}، میانگین {x['ema20']}")
        elif 'headlines' in x:
            lines.append(f"{len(x['headlines'])} عنوان در ۲۴ ساعت اخیر، واژگان مثبت در {x['positive_titles']} و منفی در {x['negative_titles']} عنوان، بدون احراز احساسات")
        elif 'dff_pct' in x:
            lines.append(f"نرخ روزانه وجوه فدرال {x['dff_pct']}٪")
        elif ref=='on_chain/explorer':
            lines.append(f"عرضه {x['supply']} بر شبکه {x['network']}، زمان بلوک نامعلوم")
        elif 'mint' in x:
            lines.append(f"عرضه توکن {x['supply']} در اسلات {x['finalized_slot']}")
        elif 'tvl_usd' in x:
            lines.append(f"تغییر روزانه ارزش قفل‌شده {x['change_pct']}٪")
        elif domain=='technical':
            price, ema = D(x['close']), D(x['ema20'])
            changes.add(price.compare(D(x['previous'])))
            trends.add(price.compare(ema))
            lines.append(f"[{ref}] پایانی {price}، قبلی {x['previous']}، میانگین نمایی ۲۰ "
                         f"{ema:.6g}، RSI برابر {D(x['rsi14']):.1f}، ATR برابر {D(x['atr14']):.5g}")
        elif domain=='liquidity':
            books.append(ref)
            lines.append(f"[{ref}] بهترین تقاضا {x['bid']} و عرضه {x['ask']}، شکاف {D(x['spread_bps']):.3g} واحد پایه در {x['observed_at']}")
        elif domain=='regime':
            lines.append(f"[{ref}] همبستگی با {x['benchmark']} در {x['samples']} بازده هم‌زمان "
                         f"{D(x['r']):.2f} است. این رابطه علت حرکت را مشخص نمی‌کند.")
        elif domain=='fundamental':
            lines.append(f"[{ref}] عرضهٔ در گردش {x['circulating']} {x['unit']}، کل {x.get('total_supply','نامعلوم')}، ارزش بازار دلاری {x.get('market_cap_usd','نامعلوم')}")
        elif domain=='on_chain':
            lines.append(f"[{ref}] عرضهٔ کل {x['total_sol']} SOL در اسلات نهایی {x['finalized_slot']}، جریان صرافی نامعلوم است.")
        elif domain=='derivatives':
            lines.append(f"{x['contract']} تعداد باز {x.get('open_interest_contracts','نامعلوم')}، نرخ کسری {x.get('funding_fraction','نامعلوم')}")
        elif domain=='macro':
            lines.append(f"[{ref}] نرخ مؤثر وجوه فدرال {x['effr_pct']}٪ در {x['observed_at'][:10]}، اثر بر دارایی نامعلوم است.")
        elif domain=='news':
            lines.append(f"[{ref}] وضعیت رخداد شبکه {x['incident_status']}، تأیید مستقل موجود نیست.")
    if report['conflicts'] or len(changes)>1 or len(trends)>1:
        lines.append('صرافی‌ها برداشت یکسانی نمی‌دهند. تا هم‌راستایی کندل‌های تازه، جهت نامشخص است.')
    elif len(changes)==1 and changes==trends and 0 not in trends:
        lines.append('حرکت آخر با جایگاه قیمت نسبت به میانگین همسو است. بازگشت به سمت دیگر میانگین این برداشت را تضعیف می‌کند.')
    else:
        lines.append('حرکت آخر تداوم روند را تأیید نمی‌کند. نوسان موقت نیز توضیح محتملی است.')
    if len(coverage['successful'])==1:
        lines.append('فقط یک منبع قابل استفاده است و تأیید بین صرافی‌ها نداریم.')
    if not books:
        lines.append('دفتر سفارش تازه و معتبر در دسترس نیست.')
    if 'profile' in report:
        lines.append(report['profile']['supply_model']+'، '+report['profile']['focus'])
        if report['profile']['unlocks']:
            lines.append(report['profile']['unlocks']+'، زمان فروش از این داده‌ها مشخص نیست')
    lines.extend(scenarios.render(report))
    lines.extend(report['synthesis'].get('counterevidence',[]))
    lines.append(report['synthesis']['competing'])
    review=report['review']
    lines.append(f"اعتبار تا {review['valid_until'] or 'نامشخص'}، بازبینی {review['review_at'] or 'نامشخص'}، {review['reason']}")
    lines.append('شرایط ابطال — '+review['invalidate'])
    for d in report['domains']:
        lines.append(f"{d['domain']} {d['status']} {d['impact'] or ''}")
        if d['unavailable']:
            lines.append('کنارگذاشته‌شده — '+', '.join(k+' '+str(v) for k,v in d['unavailable'].items()))
    labels = dict(fundamental='بنیادی', on_chain='آن‌چین', derivatives='مشتقات',
                  liquidity='نقدشوندگی', news='خبر', macro='اقتصاد کلان', regime='رژیم بازار',
                  INDEPENDENT_PRODUCER='احراز مستقل منبع', EXECUTION_COSTS='هزینهٔ اجرا')
    lines.append('شواهد ناکافی یا غایب — ' + '، '.join(labels.get(k,k) for k in report['missing_data']))
    lines.append('این محاسبات عمومی‌اند. اصالت مستقل و هزینهٔ اجرای دوطرفه تأیید نشده و مجوز معامله وجود ندارد.')
    return '\n'.join(lines)
