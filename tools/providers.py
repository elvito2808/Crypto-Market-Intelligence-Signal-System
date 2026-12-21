"""Public data only. Transport credentials are resolved after URL construction."""
import os
from datetime import datetime, timezone
from decimal import Decimal as D
from urllib.parse import urlsplit, urlencode
from urllib.request import Request

from tools.kucoin import utc
from tools.m04_contract import _time
from tools.m05_domains import require

# Key, exact allowed host, header name (None for mandatory query authentication).
AUTH={
    'cmc_supply':('CMC_API_KEY','pro-api.coinmarketcap.com','X-CMC_PRO_API_KEY'),
    'unlocks':('CMC_API_KEY','pro-api.coinmarketcap.com','X-CMC_PRO_API_KEY'),
    'etherscan':('ETHERSCAN_API_KEY','api.etherscan.io',None),
    'helius':('HELIUS_API_KEY','mainnet.helius-rpc.com',None),
    'fred_cpi':('FRED_API_KEY','api.stlouisfed.org',None),
    'cq_oi':('CRYPTOQUANT_API_KEY','api.cryptoquant.com','Authorization'),
    'project':('COINGECKO_DEMO_API_KEY','api.coingecko.com','x-cg-demo-api-key'),
    'supply_history':('COINGECKO_DEMO_API_KEY','api.coingecko.com','x-cg-demo-api-key')}
AUTH['cq_liq']=AUTH['cq_oi']
for key in ('lookup','catalog'):
    AUTH[key]=AUTH['project']
OPTIONAL={'project','supply_history','lookup','catalog'}
GROUPS={'fundamental':('cmc_supply','unlocks'),'news':('sentiment',),
        'on_chain':('etherscan','helius','bsc_block','xrp_ledger'),'macro':('fred_cpi',),
        'derivatives':('ku_oi','settled','cq_oi','cq_liq')}
EXTRA={k for group in GROUPS.values() for k in group}


def key_status(k):
    if k not in AUTH:
        return 'NOT_REQUIRED'
    if os.environ.get(AUTH[k][0],'').strip():
        return 'PRESENT'
    return 'OPTIONAL_ABSENT' if k in OPTIONAL else 'API_KEY_REQUIRED'


def authorize(name,request):
    if name not in AUTH or key_status(name)=='OPTIONAL_ABSENT':
        return request
    env,host,header=AUTH[name]
    token=os.environ[env].strip()
    req=Request(request) if isinstance(request,str) else request
    parts=urlsplit(req.full_url)
    require(parts.scheme=='https' and parts.netloc==host and token and token.isascii()
            and token.isprintable(),'CREDENTIAL_DESTINATION')
    if header:
        req.add_unredirected_header(header,('Bearer ' if name in ('cq_oi','cq_liq') else '')+token)
    else:
        key={'helius':'api-key','etherscan':'apikey','fred_cpi':'api_key'}[name]
        req.full_url+=('?' if not parts.query else '&')+urlencode({key:token})
    return req


def ledger_request(key):
    if key=='bsc_block':
        return 'https://bsc-dataseed.bnbchain.org/',dict(jsonrpc='2.0',id=1,
            method='eth_getBlockByNumber',params=['latest',False])
    if key=='xrp_ledger':
        return 'https://s1.ripple.com:51234/',dict(method='ledger',
            params=[dict(ledger_index='validated',transactions=False,expand=False,api_version=2)])
    raise ValueError('READ_ONLY_ONLY')


def sources(p,now):
    base=p['symbol']
    cmc='https://pro-api.coinmarketcap.com/'
    symbol=('XBT' if base=='BTC' else base)+'USDTM'
    end=int(now)*1000
    urls=dict(
        ku_oi='https://api.kucoin.com/api/ua/v2/market/open-interest?'+urlencode(
            dict(symbol=symbol,interval='15min',pageSize=96)),
        settled='https://api-futures.kucoin.com/api/v1/contract/funding-rates?'+urlencode(
            {'symbol':symbol,'from':end-86400000,'to':end}),
        sentiment=cmc+'public-api/v3/fear-and-greed/latest',
        cmc_supply=cmc+'v3/cryptocurrency/quotes/latest?id='+str(p['cmc_id'])+'&convert=USD',
        fred_cpi='https://api.stlouisfed.org/fred/series/observations?series_id=CPIAUCSL&sort_order=desc&limit=2&file_type=json')
    if p['unlocks']:
        urls['unlocks']=cmc+'v5/cryptocurrency/token-unlocks/latest?crypto_id='+str(p['cmc_id'])+'&include_small_unlocks=true'
    if base in ('BTC','ETH','XRP'):
        urls['cq_oi']='https://api.cryptoquant.com/v1/'+base.lower()+'/market-data/open-interest?exchange=binance&window=day&limit=7'
        urls['cq_liq']=urls['cq_oi'].replace('/open-interest?', '/liquidations?')
    if base in ('ETH','LINK'):
        action='ethsupply2' if base=='ETH' else 'tokensupply&contractaddress='+p['contract']
        urls['etherscan']='https://api.etherscan.io/v2/api?chainid=1&module=stats&action='+action
    if base in ('BNB','XRP'):
        key='bsc_block' if base=='BNB' else 'xrp_ledger'
        urls[key]=ledger_request(key)
    if base=='SOL':
        urls['helius']=('https://mainnet.helius-rpc.com/',dict(jsonrpc='2.0',id=1,method='getSupply',
                          params=[dict(commitment='finalized',excludeNonCirculatingAccountsList=True)]))
    return urls


def timestamp(raw):
    require(isinstance(raw,str) and raw.endswith(('Z','+00:00','+0000')),'UTC')
    return utc(datetime.fromisoformat(raw.replace('Z','+00:00')).astimezone(timezone.utc).timestamp())


def parse(k,v,p,received,include):
    from tools.domain_sources import number, direction, delta
    base=p['symbol']
    now=_time(received).timestamp()
    symbol=('XBT' if base=='BTC' else base)+'USDTM'
    def emit(group,t,ttl,note,**values):
        include(group,k,t,dict(values,assessment=note),ttl)
    if k in ('sentiment','cmc_supply','unlocks'):
        require(str(v['status']['error_code'])=='0','CMC_ERROR')
    if k=='sentiment':
        x=v['data']
        value=number(x['value'])
        require(value<=100,'INDEX')
        emit('news',timestamp(x['update_time']),2*86400,
             'شاخص ترس و طمع کل بازار، نه احساس اختصاصی دارایی یا پیش‌بینی قیمت',market_index=str(value))
    elif k=='cmc_supply':
        x,=v['data']
        require(x['id']==p['cmc_id'] and x['symbol']==base,'CMC_ID')
        quote,=[q for q in x['quote'] if q['symbol']=='USD']
        supply=number(x['circulating_supply'])
        require(supply>0,'SUPPLY')
        emit('fundamental',timestamp(quote['last_updated']),3600,
             'برآورد دوم عرضه، زمان قیمت مرجع الزاماً زمان تغییر عرضه نیست',
             circulating=str(supply),market_cap_usd=str(number(quote['market_cap'])),unit=base)
    elif k=='unlocks':
        x,=v['data']['cryptocurrencies']
        require(x['crypto_id']==p['cmc_id'] and x['symbol']==base,'CMC_ID')
        stamp=timestamp(v['status']['timestamp'])
        schedule=timestamp(x['schedule_last_updated']) if x.get('schedule_last_updated') else None
        require(not schedule or _time(schedule)<=_time(stamp),'SCHEDULE_TIME')
        event=x['next_unlock']
        fields=dict(schedule_updated=schedule,upcoming=[])
        note='رویداد بعدی گزارش نشده است، این به معنی نبود آزادسازی نیست'
        if event:
            when=timestamp(event['date'])
            require(_time(when)>_time(received),'PAST_UNLOCK')
            fields.update(upcoming=[(when,'unlock')],amount=str(number(event['amount'])),unit=base)
            note='آزادسازی برنامه‌ریزی‌شده می‌تواند عرضه را تغییر دهد، فروش قطعی نیست'
        emit('fundamental',stamp,3600,note,**fields)
    elif k=='etherscan':
        require(v['status']=='1','SCAN_ERROR')
        if base=='ETH':
            x=v['result']
            fields=dict(burnt_eth=str(number(x['BurntFees'])/10**18),
                        staking_eth=str(number(x['Eth2Staking'])/10**18))
            note='سوزاندن و پاداش تجمعی اتریوم، نه تغییر خالص دوره'
        else:
            fields=dict(contract=p['contract'],total_supply=str(number(v['result'])/10**18))
            note='عرضه کل قرارداد با عرضه قابل فروش متفاوت است'
        emit('on_chain',received,300,note,time_basis='receipt, block unknown',**fields)
    elif k=='bsc_block':
        block=v['result']
        height=int(block['number'],16)
        require(base=='BNB' and height>0 and isinstance(block['transactions'],list),'BLOCK')
        emit('on_chain',utc(int(block['timestamp'],16)),120,
             'تعداد تراکنش بلوک اخیر BSC، امکان بازآرایی و نوسان نمونه وجود دارد',
             height=height,transactions=len(block['transactions']))
    elif k=='xrp_ledger':
        require(base=='XRP' and isinstance(v,dict) and isinstance(v.get('result'),dict),'XRPL_RESULT')
        x=v['result']
        require(x.get('status')=='success','XRPL_STATUS')
        require(x.get('validated') is True,'XRPL_UNVALIDATED')
        ledger=x.get('ledger')
        require(isinstance(ledger,dict) and ledger.get('closed',True) is True,'XRPL_LEDGER')
        def unsigned(value,reason):
            require(type(value) in (str,int) and str(value).isascii() and str(value).isdigit()
                    and len(str(value))<=20 and int(value)>0,reason)
            return int(value)
        index=unsigned(ledger.get('ledger_index',x.get('ledger_index')),'XRPL_INDEX')
        if 'ledger_index' in x:
            require(index==unsigned(x['ledger_index'],'XRPL_INDEX'),'XRPL_INDEX')
        close=unsigned(ledger.get('close_time'),'XRPL_CLOSE')
        require(close<=4294967295,'XRPL_CLOSE')
        drops=unsigned(ledger.get('total_coins'),'XRPL_SUPPLY')
        emit('on_chain',utc(close+946684800),120,
             'عرضه کل دفتر اعتبارسنجی‌شده شامل موجودی امانی است',
             ledger=index,total_xrp=str(D(drops)/10**6))
    elif k=='helius':
        x=v['result']
        y=x['value']
        require(x['context']['slot']>0 and y['total']==y['circulating']+y['nonCirculating']>0,'SUPPLY')
        emit('on_chain',received,60,'عرضه نهایی شبکه، بدون انتساب به صرافی',
             finalized_slot=x['context']['slot'],total_sol=str(D(y['total'])/10**9),time_basis='RPC receipt')
    elif k=='fred_cpi':
        b,a=v['observations']
        require(a['date']<b['date'],'DATE')
        before,after=number(a['value']),number(b['value'])
        emit('macro',b['date']+'T00:00:00Z',75*86400,
             direction(after-before)+' ماهانه شاخص قیمت مصرف‌کننده، واکنش نرخ قطعی نیست',
             change_pct=delta(before,after),series='CPIAUCSL',time_basis='period, not release')
    elif k=='settled':
        require(v['code']=='200000','KUCOIN')
        rows=sorted(v['data'],key=lambda x:int(x['timepoint']))
        require(rows and all(x['symbol']==symbol and 0<=now-int(x['timepoint'])/1000<=86460
                             for x in rows),'FUNDING')
        points=[(utc(int(x['timepoint'])/1000),str(number(x['fundingRate'],True))) for x in rows]
        emit('derivatives',points[-1][0],12*3600,'نرخ تسویه گذشته از نرخ جاری قرارداد جداست',
             contract=symbol,settlements=points,settled_fraction=points[-1][1])
    elif k=='cq_liq':
        require(v['result']['window']=='day','CQ')
        completed=[(_time(x['date']+'T00:00:00Z').timestamp()+86400,x) for x in v['result']['data']]
        t,x=max((t,x) for t,x in completed if t<=now)
        long=number(x['long_liquidations_usd'])
        short=number(x['short_liquidations_usd'])
        emit('derivatives',utc(t),2*86400,'تسویه اجباری روز بسته بایننس، بیانگر کل بازار نیست',
             venue='binance',long_usd=str(long),short_usd=str(short),net_long_usd=str(long-short))
    elif k in ('ku_oi','cq_oi'):
        ku=k=='ku_oi'
        if ku:
            require(v['code']=='200000','KUCOIN')
            require(all(x.get('symbol',symbol)==symbol for x in v['data']),'PAIR')
            pairs=[(int(x['ts'])/1000,number(x['openInterest'])) for x in v['data']]
        else:
            require(v['result']['window']=='day','CQ')
            pairs=[(_time(x['date']+'T00:00:00Z').timestamp()+86400,number(x['open_interest']))
                   for x in v['result']['data']]
            pairs=[x for x in pairs if x[0]<=now]
        pairs.sort()
        require(len(pairs)>=2 and len({t for t,_ in pairs})==len(pairs),'SAMPLES')
        (a,old),(b,new)=pairs[-2:]
        step=900 if ku else 86400
        require(b-a==step and old>0,'OI_GAP')
        emit('derivatives',utc(b),step*3,direction(new-old)+' موقعیت باز، جهت خالص معامله نامعلوم است',
             venue='kucoin' if ku else 'binance',contract=symbol if ku else base+' aggregate',
             period_seconds=step,oi_change_pct=delta(old,new),history=[(utc(t),str(n)) for t,n in pairs])
