"""Public observation and access audit shared by the recorder and VPS probe."""
import json
import time
from urllib.parse import urlsplit, urlencode
from decimal import Decimal as D

from tools import current as live, providers, adaptive, domain_sources
from tools.m04_contract import _time
from tools.m05_domains import require
from tools.market_data import Query, normalize
from tools.kucoin import utc

SHARED={'macro','policy','fed','fred_cpi','calendar','bls_cpi','fomc','sentiment',*domain_sources.SERIES}
CADENCE={
    'bars':60,'book_kucoin':60,'meta_kucoin':240,
    'ku_oi':900,'stats':900,'perp':900,'gate_perp':900,'position':900,
    'settled':3600,'derivatives':3600,'oi':900,'cq_oi':86400,
    'release':1800,'project_updates':1800,'search_news':1800,'wire':1800,'secondary':1800,
    'status':1800,'sentiment':3600,'fed':1800,'calendar':21600,'fomc':21600,
    'network':21600,'fees':21600,'tvl':21600,'chain':21600,'epoch':21600,'tip':21600,
    'bsc_block':21600,'xrp_ledger':21600,'mempool':3600,'transfers':21600,'pools':21600,'helius':21600,'unlocks':21600,
    'macro':21600,'fred_cpi':86400}
BLOCKED={'Glassnode':'FREE_PLAN_UNAVAILABLE','CoinGlass':'FREE_PLAN_UNAVAILABLE',
         'Tokenomist':'FREE_PLAN_UNAVAILABLE'}


def plan(profile,now,previous=None,probe=False):
    base=profile['symbol']
    end=int(now)//60*60
    start=max(end-300*60,min(end-60,int(previous or end-60)))
    q=Query(base,'USDT','1m',start,end,int(now))
    urls,_=live.public_sources(q,profile['coingecko'],profile,int(now))
    urls['bars']=live.REGISTRY[0].endpoint+'?'+urlencode(dict(symbol=profile['spot'],type='1min',startAt=start,endAt=end-1))
    urls['book_kucoin']=live.SOURCES['book_kucoin'].replace('SOL-USDT',profile['spot'])
    if profile['contract']:
        urls['explorer']='https://eth.blockscout.com/api/v2/tokens/'+profile['contract']
    if probe:
        urls['book_gate']=live.GATE+'order_book?currency_pair='+base+'_USDT&limit=20'
        urls.update({k:v.replace('SOL-USDT',profile['spot']).replace('SOLUSDT',base+'USDT')
                     .replace('SOL_USDT',base+'_USDT') for k,v in live.SOURCES.items()
                     if k.startswith('book_') and k!='book_kucoin'})
    if not probe:
        urls={k:v for k,v in urls.items() if not k.startswith('meta_') or k=='meta_kucoin'}
    return q,urls


def public_url(url):
    return url[0] if isinstance(url,tuple) else url


def service(url):
    host=urlsplit(public_url(url)).hostname
    return next((s for s in ('kucoin','coingecko','coinmarketcap','etherscan','helius','cryptoquant',
                   'binance','coinbase','gateio','okx','llama','coinmetrics','stlouisfed','solana','ethplorer')
                 if s in host),host)


def parse(k,v,r,p,q,meta):
    received=r['received_at']
    now=_time(received).timestamp()
    def observation(stamp,values,ttl):
        require(0<=now-_time(stamp).timestamp()<=ttl,'STALE_OR_FUTURE')
        return dict(observed_at=stamp,values=values)
    if k.startswith('meta_'):
        venue=k[5:]
        provider=next(x for x in live.VENUES if x.name==venue)
        if venue=='gate':
            require(live.active(venue,q.base,v),'PAIR')
        else:
            live.verify_instrument_metadata(venue,dict(venue_symbol=provider.symbol(q)),q.base,'USDT',
                dict(source_url=r['url'],retrieved_at=received,payload=v),as_of=now,max_age_seconds=300)
        fields=('baseIncrement','priceIncrement','quoteIncrement','baseMinSize','baseMaxSize',
                'quoteMinSize','quoteMaxSize','minFunds')
        rules={field:str(domain_sources.number(v['data'][field])) for field in fields} if venue=='kucoin' else {}
        return observation(received,dict(pair=p['spot'],rules=rules),300)
    if k=='bars':
        require(v['code']=='200000' and isinstance(v['data'],list),'BAR_SCHEMA')
        rows=((int(t),o,h,l,c,b,a) for t,o,c,h,l,b,a in v['data'])
        status,candles,missing=normalize(rows,q)
        require(status=='OK' and not missing,'CANDLE_GAP')
        return observation(candles[-1]['close_at'],dict(candles=candles),120)
    if k=='book_kucoin':
        require(meta and meta['pair']==p['spot'],'NO_FRESH_RULES')
        stamp,values=live.book(v,'kucoin',now,meta['rules'])
        values.update(bids=v['data']['bids'],asks=v['data']['asks'])
        return observation(stamp,values,15)
    if k.startswith('book_'):
        stamp,values=live.book(v,k[5:],now)
        return observation(stamp,values,15)
    if k=='project':
        require(v['id']==p['coingecko'] and v['symbol'].upper()==q.base and
                v['asset_platform_id']==p['platform'],'PROJECT')
        if p['contract']:
            require(v['platforms'][p['platform']].lower()==p['contract'].lower(),'CONTRACT')
        fields={f:str(domain_sources.number(v['market_data'][f])) for f in
                ('circulating_supply','total_supply','max_supply') if v['market_data'].get(f) is not None}
        require(D(fields['circulating_supply'])>0,'SUPPLY')
        return observation(v['last_updated'],fields,3600)
    if k=='currency':
        require(v['code']=='200000' and v['data']['currency']==q.base,'CURRENCY')
        contracts=[c.get('contractAddress','').lower() for c in v['data']['chains'] if c.get('contractAddress')]
        if p['contract']:
            require(p['contract'].lower() in contracts,'CONTRACT')
        return observation(received,dict(symbol=q.base),300)
    if k=='explorer':
        require(v['type']=='ERC-20' and 0<=int(v['decimals'])<=255 and v['address_hash'].lower()==p['contract'].lower() and v['symbol'].upper()==q.base,'CONTRACT')
        return observation(received,dict(total_supply=str(domain_sources.number(v['total_supply'])/10**int(v['decimals']))),300)
    if k=='perp':
        x=v['data']
        require(v['code']=='200000' and x['symbol']==r['url'].split('/')[-1] and x['quoteCurrency']=='USDT'
                and x['status']=='Open','PERP')
        return observation(received,dict(open_interest=str(domain_sources.number(x['openInterest'])),
              funding=str(domain_sources.number(x['fundingFeeRate'],True)),time_basis='receipt'),60)
    if k=='chain':
        k='helius'
    if k=='status':
        x=v['incidents'][0]
        require(x['status'] in ('investigating','identified','monitoring','resolved','postmortem'),'INCIDENT')
        return observation(providers.timestamp(x['updated_at']),dict(status=x['status']),86400)
    if k=='macro':
        x=v['refRates'][0]
        require(x['type']=='EFFR','RATE')
        return observation(x['effectiveDate']+'T00:00:00Z',dict(effr=str(domain_sources.number(x['percentRate'],True))),604800)
    result=[]
    def include(domain,key,stamp,values,ttl):
        # Do not archive publisher text, headlines or credential-bearing external URLs.
        if 'headlines' in values:
            from hashlib import sha256
            values=dict(items=[(t,sha256(title.encode()).hexdigest()) for t,title in values['headlines']],
                        material_event=values['material_event'])
        result.append(observation(stamp,values,ttl))
    if k in providers.EXTRA:
        providers.parse(k,v,p,received,include)
    elif k in adaptive.FEEDS or k in ('policy','tvl','oi','derivatives'):
        adaptive.context(k,v,q.base,p['coingecko'],True,now,include)
    else:
        domain_sources.parse(k,v,p,received,include,{})
    require(len(result)==1,'SCHEMA')
    return result[0]


def check(k,record,body,p,q,meta):
    code=record.get('http')
    url=urlsplit(record['url'])
    where=url.netloc+url.path
    out=dict(service=service(record['url']),endpoint=where,source=k,asset=q.base,market=p['spot'],
             http=code,connected=code is not None,key=providers.key_status(k),engineering='IMPLEMENTED',
             key_variable=providers.AUTH[k][0] if k in providers.AUTH else None,
             checked_at=record['received_at'],schema=None,extracted=False,fresh=None,
             reason=record.get('outcome'),status='PENDING_VPS_TEST')
    if k in ('ku_oi','settled','perp','gate_perp','position','stats','oi','derivatives','cq_oi','cq_liq'):
        out['market']='DERIVATIVES_CONTEXT'
    elif k!='bars' and not k.startswith(('meta_','book_')):
        out['market']='CONTEXT'
    for field in ('validation_stage','redirect_http','cache_age_seconds','date_lag_seconds','retry_seconds'):
        if field in record:
            out[field]=record[field]
    if record.get('outcome')=='SKIPPED_RATE_LIMIT':
        out.update(status='NOT_RUN',connected=None)
        if k=='book_kucoin':
            out.update(reference_cost_status='NOT_RUN',reference_cost_reason=out['reason'])
    elif code in (403,451,401):
        out['status']='ACCESS_RESTRICTED'
    elif code==429:
        out['status']='RATE_LIMITED'
    elif out['key']=='API_KEY_REQUIRED' and code is None:
        out['status']='API_KEY_REQUIRED'
    elif code==200:
        try:
            if body is None:
                cause=record.get('outcome')
                if cause in ('STALE','MISSING_HTTP_DATE'):
                    out.update(status='DATA_UNAVAILABLE',fresh=False if cause=='STALE' else None)
                else:
                    out.update(status='INVALID_RESPONSE',reason=cause if cause in
                               ('TOO_LARGE','INVALID_RESPONSE','DIGEST','UNSAFE_RESPONSE') else 'MISSING_BODY')
                return out
            if isinstance(body,dict) and (body.get('code') in ('429000',429) or
                    'rate limit' in str(body.get('result',''))[:100].lower()):
                out.update(status='RATE_LIMITED',reason='API_LIMIT')
                return out
            result=parse(k,body,record,p,q,meta)
            out.update(status='ONLINE_VERIFIED',reason=None,schema=True,extracted=True,fresh=True,
                       observed_at=result['observed_at'],values=result['values'],digest=record.get('sha256'))
        except live.ERRORS as exc:
            known={'STALE_OR_FUTURE','BOOK_AGE','TIME','NO_RECENT_MATCH','NO_UPCOMING_RELEASE',
                   'NO_NEAR_MEETING','NO_FRESH_RULES','CANDLE_GAP','NO_EVENT_TIMESTAMP','SAMPLES','OI_GAP','PAST_UNLOCK','CONTRACT'}
            known.update({'XRPL_UNVALIDATED','XRPL_STATUS'})
            invalid={'XRPL_RESULT','XRPL_LEDGER','XRPL_INDEX','XRPL_CLOSE','XRPL_SUPPLY'}
            reason=str(exc) if type(exc)==ValueError and str(exc) in known|invalid else type(exc).__name__
            if reason in known:
                out.update(status='DATA_UNAVAILABLE',reason=reason,
                           fresh=False if reason in ('STALE_OR_FUTURE','BOOK_AGE','TIME','PAST_UNLOCK') else None)
            else:
                out.update(status='INVALID_RESPONSE',reason=reason,schema=False)
    return out


def probe(profiles,allowed=None,recheck=False):
    rows=[]
    seen=set()
    limited=set()
    for profile in profiles:
        q,urls=plan(profile,time.time(),probe=True)
        requested={}
        for k,url in urls.items():
            if recheck and not (k in ('xrp_ledger','meta_kucoin','bars','book_kucoin','project',
                                       'supply_history','fees') or
                                k=='release' and q.base in ('BNB','XRP')):
                continue
            token=(k,public_url(url).split('?')[0]) if k in ('network','project','stats','position','ku_oi',
                'settled','search_news','gate_perp','derivatives','oi','cmc_supply',
                'unlocks','supply_history','currency','perp','tvl','fees') or k.startswith('meta_') else (k,public_url(url))
            if k in ('bars','book_kucoin'):
                token=(k,q.base)
            if token in seen or allowed and service(url) not in allowed:
                continue
            seen.add(token)
            if service(url) in limited:
                skipped=dict(url=public_url(url),http=None,received_at=utc(time.time()),outcome='SKIPPED_RATE_LIMIT')
                rows.append(check(k,skipped,None,profile,q,None))
                continue
            requested[k]=url
        records,data=live.fetch(requested)
        meta=None
        for k in sorted(records,key=lambda x:x!='meta_kucoin'):
            r=records[k]
            row=check(k,r,data.get(k),profile,q,meta)
            values=row.pop('values',None)
            if k=='meta_kucoin' and values:
                meta=values
            if k=='book_kucoin':
                cost=values['owner_cost'] if values else {}
                row.update(reference_cost_status=cost.get('status','NOT_RUN'),
                           reference_cost_reason=cost.get('reason') if values else row['reason'],
                           reference_usdt=cost.get('reference_usdt'),
                           roundtrip_usdt=cost.get('roundtrip_usdt'))
            if row['status']=='RATE_LIMITED':
                limited.add(row['service'])
            rows.append(row)
    for name,status in BLOCKED.items():
        if recheck or allowed and name.lower() not in allowed:
            continue
        rows.append(dict(service=name,status=status,engineering='NOT_USED',checked_at=utc(time.time()),
                         endpoint=None,key=None,http=None,connected=None,schema=None,extracted=None,fresh=None,
                         reason='NO_SUITABLE_RECURRING_FREE_API'))
    return dict(test_at=utc(time.time()),checks=rows)
