"""Public observations for the selected Spot market, isolated by provider and time."""
from datetime import datetime, timezone
from decimal import Decimal as D
from urllib.parse import urlencode
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

from tools.kucoin import utc
from tools import providers
from tools.m04_contract import _time
from tools.m05_domains import require
from tools.m05_public import rpc

SERIES = {'dollar':('DTWEXBGS',10,'شاخص گسترده دلار'),
          'inflation':('CPIAUCSL',75,'شاخص قیمت مصرف‌کننده آمریکا'),
          'equities':('SP500',10,'شاخص سهام آمریکا'),
          'reserves':('WRESBAL',21,'ذخایر بانک‌ها نزد فدرال رزرو')}
TEXT = {*SERIES,'calendar','bls_cpi','fomc'}
METRICS = {'TxCnt':'تراکنش','AdrActCnt':'نشانی فعال','FeeTotNtv':'کارمزد بومی',
           'TxTfrValAdjNtv':'حجم انتقال تعدیل‌شده','SplyCur':'عرضه شبکه',
           'IssTotNtv':'انتشار روزانه','StakedNtv':'سهام قفل‌شده'}
FEES = dict(BTC='bitcoin',ETH='ethereum',SOL='solana',BNB='bsc',ADA='cardano',XRP='xrpl')
GROUPS = {'fundamental':('inflation_sol','supply_history','release','distribution'),
          'on_chain':('network','fees','transfers','ethplorer','pools','mempool','tip','epoch'),
          'derivatives':('stats','position','gate_perp'),
          'macro':tuple(TEXT), 'news':('release','project_updates')}


for domain,keys in providers.GROUPS.items():
    GROUPS[domain]+=keys


def new_york_zone():
    key = 'America/New_York'
    try:
        return ZoneInfo(key)
    except ZoneInfoNotFoundError as error:
        # IANA tzdb 2026c, public domain. Refresh from zoneinfo/America/New_York
        # when US DST rules change. Prefer the installed database when available.
        try:
            with (Path(__file__).parent / 'data' / 'America_New_York.tzif').open('rb') as f:
                return ZoneInfo.from_file(f, key=key)
        except FileNotFoundError:
            raise error


def sources(p):
    base=p['symbol']
    result={k:'https://fred.stlouisfed.org/graph/fredgraph.csv?id='+v[0] for k,v in SERIES.items()}
    result['bls_cpi']='https://www.bls.gov/news.release/cpi.nr0.htm'
    result['fomc']='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'
    result['calendar']='https://www.bls.gov/schedule/news_release/bls.ics'
    result['release']=p['official_feed']
    result['supply_history']='https://api.coingecko.com/api/v3/coins/'+p['coingecko']+'/market_chart?vs_currency=usd&days=7&interval=daily'
    gate='https://api.gateio.ws/api/v4/futures/usdt/'
    result['stats']=gate+'contract_stats?contract='+base+'_USDT&interval=5m&limit=5'
    result['gate_perp']=gate+'tickers?contract='+base+'_USDT'
    result['position']='https://fapi.binance.com/futures/data/openInterestHist?symbol='+base+'USDT&period=5m&limit=5'
    metrics=['AdrActCnt','TxTfrValAdjNtv','SplyCur']
    if not p['contract']:
        metrics+=['TxCnt','FeeTotNtv']
    if base in ('BTC','ETH','SOL','ADA'):
        metrics+=['IssTotNtv']
    if base in ('ETH','SOL','ADA','BNB'):
        metrics+=['StakedNtv']
    result['network']='https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?'+urlencode(
        dict(assets=p['coinmetrics'],metrics=','.join(metrics),frequency='1d',page_size=4,
             paging_from='end',ignore_unsupported_errors='true'))
    if base in FEES:
        result['fees']='https://api.llama.fi/summary/fees/'+FEES[base]
    if base=='SOL':
        result['epoch']=rpc('getEpochInfo',[{'commitment':'finalized'}])
        result['inflation_sol']=rpc('getInflationRate',[])
    releases={'BTC':'bitcoin/bitcoin','ETH':'ethereum/go-ethereum','BNB':'bnb-chain/bsc',
              'SOL':'anza-xyz/agave','LINK':'smartcontractkit/chainlink'}
    if base in releases:
        result['project_updates']='https://github.com/'+releases[base]+'/releases.atom'
    if base=='BTC':
        result['mempool']='https://mempool.space/api/v1/fees/recommended'
    if base=='ADA':
        result['tip']='https://api.koios.rest/api/v1/tip'
    if base=='XRP':
        result['distribution']='https://ripple.com/xrp/'
    if base=='LINK':
        result['distribution']='https://chain.link/circulating-supply'
    if p['platform']=='ethereum':
        result['ethplorer']='https://api.ethplorer.io/getTokenInfo/'+p['contract']+'?apiKey=freekey'
        result['pools']='https://api.geckoterminal.com/api/v2/networks/eth/tokens/'+p['contract'].lower()+'/pools'
        result['transfers']='https://eth.blockscout.com/api/v2/tokens/'+p['contract']+'/transfers'
    return result


def number(v, signed=False):
    require(not isinstance(v,bool),'BOOLEAN')
    n=D(str(v))
    require(n.is_finite() and (signed or n>=0),'NUMBER')
    return n


def delta(a,b):
    return str((b/a-1)*100) if a else None


def direction(change):
    return 'افزایش' if change>0 else 'کاهش' if change<0 else 'ثبات'


def depth(bids,asks):
    bid,ask=number(bids[0][0]),number(asks[0][0])
    mid=(bid+ask)/2
    require(ask>bid>0,'CROSSED')
    sides=[]
    for levels,sign,top in ((bids,-1,bid),(asks,1,ask)):
        last=None
        amount=quote=band=D(0)
        for price,size in levels:
            p,q=number(price),number(size)
            require(p>0 and q>0 and (last is None or sign*(p-last)>0),'DEPTH_ORDER')
            last=p
            amount+=q
            quote+=p*q
            if abs(p/top-1)<=D('.005'):
                band+=p*q
        sides.append((amount,quote/amount,band))
    buy,sell=sides
    return dict(spread_bps=str(10000*(ask-bid)/mid),bid_depth_50bps_usdt=str(buy[2]),
                ask_depth_50bps_usdt=str(sell[2]),imbalance=str((buy[2]-sell[2])/(buy[2]+sell[2])),
                displayed_bid_vwap=str(buy[1]),displayed_ask_vwap=str(sell[1]),
                scope='displayed levels within 50 bps of each best quote, not durable liquidity')


def events(text,now):
    items=[]
    for block in text.split('BEGIN:VEVENT')[1:]:
        match=re.search(r'DTSTART([^:]*):(\d{8}T\d{6})(Z?)',block)
        label=re.search(r'SUMMARY:([^\r\n]+)',block)
        if not match or not label:
            continue
        if not match[3] and 'America/New_York' not in match[1] and 'Eastern' not in match[1]:
            continue
        zone=timezone.utc if match[3] else new_york_zone()
        stamp=datetime.strptime(match[2],'%Y%m%dT%H%M%S').replace(tzinfo=zone).timestamp()
        if now<stamp<=now+7*86400:
            items.append((utc(stamp),label[1][:160]))
    return sorted(set(items))


def parse(k,v,p,received,include,facts):
    now=_time(received).timestamp()
    base=p['symbol']
    def emit(domain,stamp,ttl,note,**values):
        include(domain,k,stamp,dict(values,assessment=note),ttl)
    if k in SERIES:
        code,days,label=SERIES[k]
        lines=v.splitlines()
        require(lines[0].split(',')[-1]==code,'SERIES')
        rows=[r.split(',') for r in lines[1:] if r and not r.endswith(',.')]
        (t,a),(u,b)=rows[-2:]
        a,b=number(a),number(b)
        require(t<u and a>0,'ORDER')
        note=direction(b-a)+' '+label
        if b!=a:
            tighter=(b>a)==(k in ('dollar','inflation'))
            note+='، زمینه احتمالی '+('فشار بر تقاضای ریسک' if tighter else 'بهبود تقاضای ریسک')
        emit('macro',u+'T00:00:00Z',days*86400,note+'، علیت مشخص نیست',
             series=code,value=str(b),previous_date=t,change_pct=delta(a,b))
    elif k=='calendar':
        upcoming=events(v,now)
        require(upcoming,'NO_UPCOMING_RELEASE')
        emit('macro',received,300,'انتشار آمار می‌تواند نوسان را تغییر دهد',upcoming=upcoming)
    elif k=='inflation_sol':
        rate=number(v['result']['total'])
        require(rate<=1,'RATE')
        emit('fundamental',received,60,'انتشار پروتکل می‌تواند سهم دارنده بدون سهام‌گذاری را کاهش دهد',
             annual_rate_pct=str(rate*100),epoch=int(v['result']['epoch']),time_basis='RPC receipt')
    elif k=='supply_history':
        prices=dict(v['prices'])
        samples=[(t,number(cap)/number(prices[t])) for t,cap in v['market_caps']
                 if t in prices and number(prices[t])>0 and number(cap)>0]
        t,a=samples[0]
        u,b=samples[-1]
        require(5*86400000<=u-t<=9*86400000,'HISTORY')
        change=delta(a,b)
        if abs(D(change))<D('1e-10'):
            change='0'
        emit('fundamental',utc(u/1000),172800,'عرضه ضمنی از ارزش بازار تقسیم بر قیمت، برآورد تقریبی و فاقد اثبات آزادسازی',
             start=utc(t/1000),implied_supply_change_pct=change,unit=base)
    elif k=='network':
        rows=sorted(v['data'],key=lambda x:x['time'])
        require(all(r['asset']==p['coinmetrics'] for r in rows),'ASSET')
        rows=[r for r in rows if _time(r['time']).timestamp()+86400<=now]
        a,b=rows[-2:]
        end=_time(b['time']).timestamp()+86400
        require(end-_time(a['time']).timestamp()==172800,'DAILY_GAP')
        metrics={}
        notes=[]
        for key,label in METRICS.items():
            if b.get(key) is None or (p['contract'] and key not in ('AdrActCnt','TxTfrValAdjNtv','SplyCur')):
                continue
            latest=number(b[key])
            metrics[key]=dict(value=str(latest),unit=base if not key.endswith('Cnt') else 'count')
            if a.get(key) is not None:
                prior=number(a[key])
                metrics[key]['change_pct']=delta(prior,latest)
                notes.append(direction(latest-prior)+' '+label)
        require(metrics,'EMPTY_NETWORK')
        emit('on_chain',utc(end),3*86400,'، '.join(notes or ['تنها یک مشاهده شبکه'])+'، بدون انتساب به صرافی',metrics=metrics)
    elif k=='fees':
        a,b=v['totalDataChart'][-2:]
        if b[0]+86400>now:
            a,b=v['totalDataChart'][-3:-1]
        require(b[0]-a[0]==86400,'GAP')
        before,after=number(a[1]),number(b[1])
        emit('on_chain',utc(b[0]+86400),172800,direction(after-before)+' کارمزد دلاری، تغییر قیمت یا ازدحام نیز محتمل است',
             fees_usd=str(after),change_pct=delta(before,after))
    elif k=='epoch':
        state=v['result']
        progress=number(state['slotIndex'])/number(state['slotsInEpoch'])
        require(progress<=1,'EPOCH')
        emit('on_chain',received,60,'پیشرفت دوره شبکه، شمار تراکنش تجمعی شامل رأی اعتبارسنج است',
             epoch=int(state['epoch']),progress_pct=str(100*progress),
             cumulative_transactions=int(state['transactionCount']),time_basis='finalized RPC receipt')
    elif k=='tip':
        tip,=v
        emit('on_chain',utc(tip['block_time']),300,'وجود بلوک اخیر، بدون اثبات مشارکت تمام اعتبارسنج‌ها',
             epoch=int(tip['epoch_no']),block=int(tip['block_height']))
    elif k=='mempool':
        high,low=number(v['fastestFee']),number(v['hourFee'])
        require(high>=low,'FEE')
        emit('on_chain',received,120,'هزینه بیشتر برای اولویت سریع' if high>low else 'نبود اختلاف هزینه سریع و یک‌ساعته',
             fastest_sat_vbyte=str(high),hour_sat_vbyte=str(low))
    elif k=='ethplorer':
        require(v['address'].lower()==p['contract'].lower() and v['symbol']==base and int(v['decimals'])==18,'TOKEN')
        emit('on_chain',utc(v['lastUpdated']),86400,'تعداد دارندگان با کاربر فعال یکسان نیست و شمار انتقال تجمعی است',
             holders=int(v['holdersCount']),transfers=int(v['transfersCount']),contract=v['address'],
             total_supply=str(number(v['totalSupply'])/10**18))
    elif k=='pools':
        pools={}
        for pool in v['data']:
            rel=pool['relationships']
            if rel['base_token']['data']['id'].lower()!='eth_'+p['contract'].lower():
                continue
            x=pool['attributes']
            tx=x['transactions']['h24']
            pools[pool['id']]=dict(buys=int(tx['buys']),sells=int(tx['sells']),
                                   volume_usd=str(number(x['volume_usd']['h24'])))
        require(pools,'NO_BOUND_POOLS')
        buys=sum(t['buys'] for t in pools.values())
        sells=sum(t['sells'] for t in pools.values())
        emit('on_chain',received,300,'تعداد خرید در نمونه استخرها '+('بیشتر' if buys>sells else 'کمتر یا برابر')+
             ' از فروش است، جهت خالص سرمایه نامعلوم است',pools=pools,time_basis='24h at receipt')
    elif k in ('distribution','bls_cpi','fomc'):
        text=' '.join(re.sub('<[^>]*>',' ',v).split())
        if k=='bls_cpi':
            date=re.search(r'embargoed until .{1,55}?, ([A-Za-z]+ \d+, \d{4})',text,re.I)
            cpi=re.search(r'All Urban Consumers \(CPI-U\) (increased|decreased) ([\d.]+) percent over the last 12 months',text)
            require(date and cpi,'CPI')
            t=datetime.strptime(date[1],'%B %d, %Y').replace(tzinfo=timezone.utc)
            rate=number(cpi[2])*(1 if cpi[1]=='increased' else -1)
            emit('macro',utc(t.timestamp()),45*86400,direction(rate)+' سالانه قیمت مصرف‌کننده، واکنش سیاست پولی قطعی نیست',
                 yoy_pct=str(rate),time_basis='release date')
        elif k=='fomc':
            meetings=[]
            for year,section in re.findall(r'(20\d{2}) FOMC Meetings(.*?)(?=20\d{2} FOMC Meetings|$)',text):
                for month,day in re.findall(r'([A-Z][a-z]+) \d{1,2}-(\d{1,2})',section):
                    try:
                        t=datetime.strptime(year+month+day,'%Y%B%d').replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
                    if 0<=t.timestamp()-now<=31*86400:
                        meetings.append((utc(t.timestamp()),'FOMC decision day, exact time unknown'))
            require(meetings,'NO_NEAR_MEETING')
            emit('macro',received,300,'روز تصمیم بانک مرکزی، ساعت دقیق نامعلوم',upcoming=sorted(set(meetings)))
        elif base=='LINK':
            m=re.search(r'Token release schedule is currently ([\d.]+)% of the total supply per year',text)
            require(m and number(m[1])<=100,'RELEASE_SCHEDULE')
            emit('fundamental',received,300,'نرخ سالانه اعلامی توزیع ذخایر، بدون اثبات زمان فروش',annual_release_pct=m[1])
        elif base=='XRP':
            m=re.search(r'TOTAL XRP PLACED IN ESCROW ([0-9,]+) As of ([0-9/]+)',text)
            require(m,'ESCROW')
            t=datetime.strptime(m[2],'%m/%d/%Y').replace(tzinfo=timezone.utc)
            emit('fundamental',utc(t.timestamp()),120*86400,'موجودی امانی گزارش‌شده در پایان دوره، آزادسازی معادل فروش نیست',
                 escrow_xrp=int(m[1].replace(',','')))
    elif k=='transfers':
        transfers={}
        for x in v['items']:
            require(x['token']['address_hash'].lower()==p['contract'].lower(),'ADDRESS')
            t=_time(x['timestamp']).timestamp()
            if 0<=now-t<=86400:
                transfers[(x['transaction_hash'],x['log_index'])]=(t,number(x['total']['value'])/
                    (D(10)**int(x['total']['decimals'])))
        require(transfers,'NO_TRANSFERS')
        emit('on_chain',utc(max(t for t,_ in transfers.values())),86400,
             'نمونه انتقال توکن، نه حجم کل روز یا جریان صرافی',sample_count=len(transfers),
             sample_volume=str(sum(q for _,q in transfers.values())),unit=base)
    elif k in ('stats','position'):
        gate=k=='stats'
        timefield,field=('time','open_interest') if gate else ('timestamp','sumOpenInterest')
        rows=sorted(v,key=lambda x:int(x[timefield]))
        a,b=rows[-2:]
        scale=1 if gate else 1000
        stamp=int(b[timefield])/scale
        require(stamp-int(a[timefield])/scale==300,'INTERVAL')
        contract=base+'_USDT' if gate else base+'USDT'
        require(all(r.get('contract' if gate else 'symbol',contract if gate else None)==contract for r in (a,b)),'PAIR')
        prior,oi=number(a[field]),number(b[field])
        extra={name:str(number(b[name])) for name in ('lsr_account','long_liq_usd','short_liq_usd','taker_buy_size','taker_sell_size')
               if b.get(name) is not None}
        note=direction(oi-prior)+' موقعیت باز در پنج دقیقه'
        note+='، احتمال افزایش اهرم بدون تعیین جهت' if oi>prior else '، رشد اهرم تأیید نمی‌شود'
        if 'long_liq_usd' in extra and 'short_liq_usd' in extra:
            net=D(extra['long_liq_usd'])-D(extra['short_liq_usd'])
            if net:
                note+='، تسویه اجباری بیشتر در سمت '+('خرید' if net>0 else 'فروش')
        if 'lsr_account' in extra:
            note+='، '+('تعداد حساب خرید بیشتر است' if D(extra['lsr_account'])>1 else 'غلبه حساب خرید دیده نمی‌شود')
        emit('derivatives',utc(stamp),900,note,contract=contract,oi_change_pct=delta(prior,oi),
             open_interest=str(oi),unit='contracts' if gate else base,**extra)
    elif k=='gate_perp':
        x,=v
        require(x['contract']==base+'_USDT','PAIR')
        mark=number(x['mark_price'])
        funding=number(x['funding_rate'],True)
        values=dict(contract=x['contract'],mark=str(mark),funding_fraction=str(funding),
                    volume_usdt_24h=str(number(x['volume_24h_quote'])),time_basis='venue clock')
        note='هزینه سمت خرید' if funding>0 else 'هزینه سمت فروش' if funding<0 else 'نرخ تأمین مالی صفر'
        stamp=int(x['cur_time'])/1000
        spot=facts.get('liquidity/gate')
        if spot and abs(stamp-_time(spot['observed_at']).timestamp())<=15:
            basis=mark/((D(spot['ask'])+D(spot['bid']))/2)-1
            values['mark_basis_pct']=str(100*basis)
            note+='، '+direction(basis)+' نسبی قیمت مارک نسبت به میانه نقدی همان صرافی'
        emit('derivatives',utc(stamp),30,note,**values)


TOPICS={
    'economic':(r'FOMC|rate cut|interest rates?|CPI|inflation','تغییر احتمالی شرایط تأمین مالی'),
    'security':(r'hack|exploit|outage|vulnerability|halt|breach','ریسک اختلال و افت اعتماد'),
    'legal':(r'lawsuit|court|settlement|injunction','تغییر احتمالی ریسک حقوقی'),
    'regulation':(r'SEC|CFTC|regulat\w*|approval|ban','تغییر احتمالی دسترسی بازار'),
    'supply':(r'escrow|unlock\w*|burn\w*|vesting|emission\w*|release of tokens','تغییر احتمالی عرضه قابل فروش'),
    'network':(r'upgrade|fork|mainnet|release|validator\w*|staking','تغییر احتمالی ظرفیت یا ریسک اجرا'),
    'adoption':(r'launch|integration|partnership|adoption|ETF','احتمال تغییر تقاضا، تحقق استفاده نامعلوم')
}


def news_review(context,records,profile):
    seen=set()
    for ref in sorted(context,key=lambda k:k not in ('news/release','news/project_updates')):
        x=context[ref]
        if not ref.startswith('news/') or 'headlines' not in x:
            continue
        official=ref in ('news/release','news/news','news/project_updates')
        topics=set()
        articles=[]
        for stamp,title in x['headlines']:
            key=re.sub(r'\W+',' ',title.rsplit(' - ',1)[0].casefold()).strip()
            edition=x.get('editions',{}).get(title,{})
            url=x.get('links',{}).get(title,'')
            keys={('title',stamp[:10],key)}
            if url:
                # Preserve article IDs in queries, strip common tracking parameters only.
                clean=re.sub(r'([?&])(?:utm_[^=]+|gclid|fbclid)=[^&#]*',r'\1',url.split('#')[0])
                keys.add(('url',clean.rstrip('?&')))
            if edition.get('story_id'):
                keys.add(('id',edition['story_id']))
            duplicate=bool(keys & seen)
            seen.update(keys)
            if duplicate:
                continue
            body=x.get('feed_text',{}).get(title,'')
            categories=[k for k,(pattern,_) in TOPICS.items()
                        if k in edition.get('cached_topics',[]) or re.search(r'\b(?:'+pattern+r')\b',title+' '+body,re.I)]
            topics.update(categories)
            rumor=bool(re.search(r'\b(rumou?r|alleged|unconfirmed|reportedly)\b',title,re.I))
            opinion=bool(re.search(r'\b(opinion|analysis|forecast|prediction|could|may)\b',title,re.I))
            names = [str((profile or {}).get(k) or '') for k in ('symbol','name')]
            direct = official or any(n and re.search(r'\b'+re.escape(n)+r'\b', title, re.I) for n in names)
            articles.append(dict(edition,published=stamp,title=title,topics=categories,
                                 relevance='ASSET' if direct else 'CONTEXT',
                                 locator=x.get('links',{}).get(title),
                                 attribution='rumor' if rumor else 'official_publication' if official
                                 else 'interpretation' if opinion else 'discovery_only' if ref=='news/search_news' else 'reported_claim'))
        if not articles:
            records[x['provenance']]['excluded']='DUPLICATE_STORIES'
            del context[ref]
            continue
        x['headlines']=[(article['published'],article['title']) for article in articles]
        x['positive_titles']=sum(bool(re.search(r'\b(surges?|rallies|gains|approval)\b',t,re.I)) for _,t in x['headlines'])
        x['negative_titles']=sum(bool(re.search(r'\b(hack|exploit|drops?|outage|losses)\b',t,re.I)) for _,t in x['headlines'])
        x['observed_at']=max(t for t,_ in x['headlines'])
        x.update(articles=articles,topics=sorted(topics),material_event=bool(topics),
                 qualitative='، '.join(TOPICS[k][1] for k in sorted(topics)) or
                 'ارتباط خبری به تنهایی شاهد تغییر تقاضا نیست')
        if profile and profile['unlocks'] and 'supply' in topics:
            x['supply_watch']=profile['unlocks']


def synthesis(out):
    profile=out.get('profile')
    if not profile:
        return out
    facts=out['calculations']
    risks=out['review']['constraints']
    horizon=out['review']['valid_until']
    notes={}
    for domain in out['domains']:
        name=domain['domain']
        ids=domain['evidence_ids']
        partial=[]
        if name=='fundamental':
            partial.append(profile['supply_model'])
            if profile['unlocks']:
                partial.append(profile['unlocks']+'، زمان‌بندی قطعی و فروش واقعی احراز نشده')
                domain['supply_events']=[k for k,v in facts.items() if v.get('supply_watch')]
            else:
                domain['unlock_calendar']='NOT_APPLICABLE'
                domain['impact']='اثر تغییر عرضه بر فروش واقعی نامعلوم است'
        # Evidence sufficiency concerns this request only. Never upgrade admission.
        if name=='fundamental' and 'fundamental/project' in facts:
            project=facts['fundamental/project']
            if (not profile['unlocks'] and project.get('total_supply') and project.get('market_cap_usd')
                    and 'fundamental/supply_history' in facts):
                domain['status']='ANALYZED'
        if name=='on_chain':
            if 'on_chain/network' in facts and len(facts['on_chain/network']['metrics'])>=3 and len(ids)>1:
                domain['status']='ANALYZED'
            partial.append(profile['focus'])
        if name=='derivatives' and 'derivatives/stats' in facts and 'derivatives/gate_perp' in facts:
            stats=facts['derivatives/stats']
            if stats.get('oi_change_pct') and 'mark_basis_pct' in facts['derivatives/gate_perp']:
                domain['status']='ANALYZED'
                domain['impact']='تغییر موقعیت باز فقط برای یک بازه و صرافی است'
        if name=='liquidity' and ids:
            spreads={k:D(facts[k]['spread_bps']) for k in ids}
            if len(spreads)>1:
                if all('buy_slippage_pct' in facts[k] and 'sell_slippage_pct' in facts[k] for k in ids):
                    domain['status']='ANALYZED'
                partial.append('کمترین شکاف نسبی در '+min(spreads,key=spreads.get)+'، عمق قابل مشاهده بین بازارها قابل انتقال نیست')
        if name=='macro' and any(k in facts for k in ('macro/bls_cpi','macro/inflation')) and any(
                k in facts for k in ('macro/macro','macro/policy')) and 'macro/equities' in facts:
            domain['status']='ANALYZED'
        for ref in ids:
            x=facts[ref]
            if x.get('upcoming'):
                x['within_horizon']=[row for row in x['upcoming'] if horizon and _time(row[0])<=_time(horizon)]
                if x['within_horizon']:
                    domain['priority']='immediate'
                    risks.append(ref)
                    partial.append('بازبینی پیش از '+x['within_horizon'][0][0])
                    out['review']['review_at']=min(out['review']['review_at'],x['within_horizon'][0][0])
            if x.get('articles'):
                x['age_at_cutoff_seconds']=int((_time(out['as_of'])-_time(x['observed_at'])).total_seconds())
            partial.append('['+ref+'] '+x['interpretation'])
        if domain['impact']:
            partial.append(domain['impact'])
        notes[name]='؛ '.join(partial)
    # Compare context without averaging venues or inferring causality.
    counter=[]
    books=[D(x['imbalance']) for k,x in facts.items() if k.startswith('liquidity/')]
    if books and min(books)<0<max(books):
        counter.append('عدم تعادل عمق بین صرافی‌ها مخالف است و تأیید همگانی ندارد')
    stats=facts.get('derivatives/stats',{})
    perp=facts.get('derivatives/gate_perp',{})
    if D(stats.get('oi_change_pct') or 0)>0 and perp:
        counter.append('افزایش قرارداد باز در کنار تأمین مالی می‌تواند پوشش ریسک باشد و جهت نقدی را ثابت نمی‌کند')
    if any(v.get('supply_watch') for v in facts.values()):
        counter.append('خبر عرضه بدون تطبیق با گردش واقعی شاهد فروش نیست')
    if any(v.get('articles') for v in facts.values()):
        counter.append('خبر منتشرشده ممکن است قبلاً در قیمت منعکس شده باشد')
    out['synthesis']['counterevidence']=counter
    out['synthesis']['domain_effects']=notes
    out['synthesis']['risk_context']=[k for k in risks if k in facts]
    return out
