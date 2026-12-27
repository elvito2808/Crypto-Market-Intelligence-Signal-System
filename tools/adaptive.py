"""Bounded public context and review decisions. No execution authority."""
import re
from urllib.parse import urlencode
from decimal import Decimal as D
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from tools.kucoin import utc
from tools import domain_sources, selected
from tools.m04_contract import _time
from tools.m05_domains import require
from tools.m05_public import SOURCES, supplement
from tools.market_data import INTERVALS

FEEDS = {'project_updates','release','secondary', 'news', 'fed', 'wire', 'backup_wire', 'search_news'}
CHAINS = dict(XRP='XRPL',SOL='Solana', ETH='Ethereum', BTC='Bitcoin', ADA='Cardano',
              AVAX='Avalanche', BNB='BSC', TRX='Tron', DOGE='Dogecoin', LTC='Litecoin')


def rss(body):
    require(len(body)<2000000 and b'<!' + b'ENTITY' not in body.upper()
            and b'<!DOCTYPE' not in body.upper() and b'\0' not in body, 'UNSAFE_XML')
    try:
        root=ElementTree.fromstring(body.decode('utf8'))
        for el in root.iter():
            el.tag=el.tag.split('}')[-1]
            el.attrib.pop('cached_topics',None)
        return root.findall('.//item')+root.findall('.//entry')
    except ElementTree.ParseError as exc:
        raise ValueError('RSS') from exc


def extra(base, coin):
    result = dict(wire='https://cointelegraph.com/rss',secondary=SOURCES['secondary'], fed=SOURCES['macro'],
                  currency=supplement(0)['sol_currency'].replace('/SOL','/'+base),
                  policy=supplement(0)['policy'])
    if base in selected.REGISTRY:
        coin=selected.REGISTRY[base]['name']
        if base=='ETH':
            coin='Ethereum'
    result['search_news']='https://news.google.com/rss/search?'+urlencode(
        dict(q='"'+coin.replace('-',' ')+'" crypto when:1d',hl='en-US',gl='US',ceid='US:en'))
    if base=='SOL':
        result['news']=SOURCES['news']
    if base in CHAINS:
        result['tvl']=SOURCES['chain'].replace('Solana',CHAINS[base])
    for key in ('derivatives','oi'):
        result[key]=SOURCES[key].replace('SOL-',base+'-')
    return result


def context(key, raw, base, coin, native, cutoff, include):
    if key in FEEDS:
        items=[]
        texts={}
        links={}
        editions={}
        for item in raw:
            title=item.findtext('title','').strip()
            if not title:
                continue
            if key in ('wire','secondary','backup_wire','search_news') and base in ('LINK','ADA','SOL') and not re.search(
                    r'\b'+re.escape(coin)+r'\b|\$'+base+r'\b',title,re.I):
                continue
            if key in ('wire','secondary','backup_wire','search_news') and not re.search(
                    r'\b'+re.escape(coin.replace('-',' '))+r'\b',title,re.I) and not re.search(
                        r'(?<!\w)'+re.escape(base)+r'(?!\w)',title):
                continue
            try:
                date=item.findtext('published')
                updated=item.findtext('updated')
                if date:
                    t=_time(date.replace('+00:00','Z'))
                elif item.findtext('pubDate'):
                    t=parsedate_to_datetime(item.findtext('pubDate'))
                elif updated:
                    t=_time(updated.replace('+00:00','Z'))
                else:
                    continue
                if t.tzinfo and 0<=cutoff-t.timestamp()<=86400:
                    revision=_time(updated.replace('+00:00','Z')).timestamp() if updated else None
                    if revision and not t.timestamp()<=revision<=cutoff:
                        continue
                    editions[title[:240]]=dict(story_id=item.findtext('guid') or item.findtext('id'),
                        updated=utc(revision) if revision else None,
                        time_basis='update_only' if not date and not item.findtext('pubDate') else 'publication')
                    if key!='search_news' and item.get('cached_topics'):
                        editions[title[:240]]['cached_topics']=item.get('cached_topics').split(',')
                    items.append((utc(t.timestamp()),title[:240]))
                    link=item.find('link')
                    if link is not None:
                        target=link.get('href') or link.text or ''
                        if target.startswith('https://') and len(target)<=2048:
                            links[title[:240]]=target
                    if key!='search_news':
                        body=item.findtext('encoded') or item.findtext('content') or item.findtext('description','')
                        texts[title[:240]]=re.sub('<[^>]*>',' ',body)[:2000]
            except (TypeError, ValueError, OverflowError):
                continue
        require(items,'NO_RECENT_MATCH')
        include('macro' if key=='fed' else 'news',key,max(items)[0],
                dict(feed_text=texts,links=links,editions=editions,material_event=key=='fed' or any(re.search(
                         r'\b(hack|exploit|outage|delisting|halt|unlock|hard fork|upgrade|lawsuit)\b',t,re.I)
                         for _,t in items),headlines=sorted(set(items),reverse=True),corroborated=False,
                     positive_titles=sum(bool(re.search(r'\b(surges?|rallies|gains|approval)\b',t,re.I)) for _,t in set(items)),
                     negative_titles=sum(bool(re.search(r'\b(hack|exploit|drops?|outage|losses)\b',t,re.I)) for _,t in set(items))),86400)
    elif key=='token_supply':
        result=raw['result']
        v=result['value']
        require(result['context']['slot']>0 and v['amount'].isdigit() and 0<=v['decimals']<=255,'MINT')
        return dict(finalized_slot=result['context']['slot'],supply=str(D(v['amount']).scaleb(-v['decimals'])))
    elif key=='policy':
        rows=[line.split(',') for line in raw.splitlines()[1:] if not line.endswith(',.')]
        day, rate=rows[-1]
        require(raw.splitlines()[0].endswith(',DFF') and D(rate).is_finite(),'DFF')
        include('macro',key,day+'T00:00:00Z',dict(dff_pct=rate),7*86400)
    elif key=='tvl':
        prev,last=raw[-2:]
        require(last['date']-prev['date']==86400 and D(last['tvl'])>=0 and D(prev['tvl'])>0,'TVL')
        include('on_chain',key,utc(last['date']),dict(network=CHAINS[base],
                tvl_usd=str(last['tvl']),change_pct=str(100*(D(last['tvl'])/D(prev['tvl'])-1))),172800)
    elif key in ('oi','derivatives'):
        x=raw['data'][0]
        require((native or base in selected.REGISTRY) and raw['code']=='0' and x['instId']==base+'-USDT-SWAP'
                and x['instType']=='SWAP','SWAP_ID')
        metric='oi' if key=='oi' else 'fundingRate'
        value=D(x[metric])
        require(value.is_finite() and (key!='oi' or value>=0),'SWAP')
        include('derivatives',key,utc(int(x['ts'])/1000),
                dict(contract=x['instId'], **{'open_interest_contracts' if key=='oi'
                     else 'funding_fraction':str(value)}),300)


def activity(bars):
    volumes=[D(x['base_volume']) for x in bars[-21:]]
    return str(20*volumes[-1]/sum(volumes[:-1])) if sum(volumes[:-1]) else None


def choose(metrics, interval, event):
    # A range expansion or reversal needs finer observations. Check persistence otherwise.
    fast=event or any(D(m['atr14'][-1])>D(m['atr14'][-6]) or
                     D(m['macd_histogram'][-1])*D(m['macd_histogram'][-2])<=0
                     for m in metrics)
    options=('5m','15m','30m') if fast else ('1h','4h','6h')
    eligible=[k for k in options if (INTERVALS[k]<INTERVALS[interval] if fast
                                     else INTERVALS[k]>INTERVALS[interval])]
    if not eligible:
        return '5m' if fast else '6h'
    return eligible[-1] if fast else eligible[0]


GAPS = {
    'technical': (('bars_','confirm_'), 'بدون کندل بسته روند قابل سنجش نیست'),
    'fundamental': (('project',), 'بدون برنامه آزادسازی، فشار عرضه نامعلوم است'),
    'on_chain': (('chain','tvl','token_supply','explorer'), 'جریان خالص صرافی‌ها قابل استنباط نیست'),
    'derivatives': (('perp','derivatives','oi'), 'تغییر اهرم و جهت موقعیت‌ها نامعلوم است'),
    'liquidity': (('book_',), 'دوام عمق و هزینه اجرای واقعی نامعلوم است'),
    'news': (('news','secondary','wire','backup_wire','search_news','status'), 'احساسات و اثر خبر تأیید مستقل ندارد'),
    'macro': (('macro','policy','fed'), 'اثر سیاست پولی بر قیمت اثبات نشده است'),
    'regime': (('benchmark_',), 'پایداری وابستگی به بازار نامعلوم است'),
}


def assess(out):
    facts=out['calculations']
    records=out['provenance']
    conflicts=out['conflicts']
    step=INTERVALS[out['interval']]
    now=_time(out['as_of']).timestamp()
    ends=[_time(out['window_end']).timestamp()+step]
    risk=[]
    trends=set()
    budgets=[]
    sources=set()
    for ref,x in facts.items():
        key=x['provenance']
        sources.update(key if isinstance(key,list) else [key])
        domain=ref.split('/')[0]
        if 'assessment' in x:
            note=x['assessment']
            if 'oi_change_pct' in x and D(x['oi_change_pct'] or 0)>0:
                risk.append(ref)
        elif domain=='technical':
            close=D(x['close'])
            trend=close.compare(D(x['ema20']))
            trends.add(trend)
            volume=D(x['relative_volume'] or 0)
            aligned=trend*D(x['macd_histogram'])>0 and trend*(D(x['rsi14'])-50)>0
            note='مومنتوم همسو با روند' if aligned else 'مومنتوم روند را تأیید نمی‌کند'
            note+='، حجم بالاتر از میانگین' if volume>1 else '، تأیید حجم نداریم'
            if not aligned or volume<1:
                risk.append(ref)
            atr=D(x['atr14'])
            vol=D(x['return_volatility20_pct'] or 0)
            if atr>0 and vol>0 and volume>0:
                # Time for one recent true range at the observed RMS diffusion scale.
                budgets.append(step*min(4,float((100*atr/close/vol)**2)))
        elif domain=='confirmation':
            ends.append(_time(x['observed_at']).timestamp()+INTERVALS[x['interval']])
            if D(x['close'])==D(x['ema20']):
                risk.append(ref)
            note='روند در مقیاس مکمل ' + ('صعودی' if D(x['close'])>D(x['ema20']) else 'غیرصعودی')
        elif domain=='liquidity':
            spread=D(x['ask'])-D(x['bid'])
            if spread>=D(facts['technical/'+ref.split('/')[1]]['atr14']):
                risk.append(ref)
                note='شکاف به اندازه دامنه معمول یا بزرگ‌تر است و حرکت کوتاه را می‌پوشاند'
            else:
                note='شکاف کمتر از دامنه معمول است، عمق فقط لحظه‌ای است'
            imbalance=D(x['imbalance'])
            note+='، '+('عمق خرید بیشتر' if imbalance>0 else 'عمق فروش بیشتر' if imbalance<0 else 'عمق برابر')
        elif domain=='regime':
            note='حرکت عمومی بازار توضیح رقیب است' if abs(D(x['r']))>=D('.7') else 'مرجع به تنهایی حرکت را توضیح نمی‌دهد'
            if abs(D(x['r']))>=D('.7'):
                risk.append(ref)
        elif domain=='derivatives':
            if 'funding_fraction' in x:
                f=D(x['funding_fraction'])
                if f and any(t*f>0 for t in trends):
                    risk.append(ref)
                note='هزینه نگهداری خرید' if f>0 else 'هزینه نگهداری فروش' if f<0 else 'بدون اختلاف نرخ'
            else:
                note='حجم قرارداد باز جهت معامله را تعیین نمی‌کند'
        elif domain=='fundamental':
            note='بخشی از عرضه خارج از گردش است' if x.get('outside') else 'عرضه جاری زمان آزادسازی را نشان نمی‌دهد'
            if x.get('outside') and D(x['outside'])>D(x['circulating']):
                risk.append(ref)
        elif domain=='on_chain':
            note='عرضه شاخص تقاضا نیست'
            if 'change_pct' in x:
                note=('رشد' if D(x['change_pct'])>0 else 'عدم رشد')+' ارزش قفل‌شده، تغییر قیمت هم می‌تواند علت باشد'
        elif domain=='macro':
            note='نرخ کوتاه‌مدت معیار هزینه پول دلاری است'
            if x.get('change_bp') is not None:
                delta=D(x['change_bp'])
                note+='، '+('هزینه بیشتر برای تأمین مالی' if delta>0 else 'هزینه کمتر برای تأمین مالی' if delta<0 else 'بدون تغییر نسبت به روز قبل')
                if delta:
                    risk.append(ref)
            if 'headlines' in x:
                note='اطلاعیه تازه بانک مرکزی، ریسک تغییر انتظارات'
                risk.append(ref)
        else:
            note=x.get('qualitative','خبر تازه نیازمند بررسی اثر بر بازار است')
            if x.get('negative_titles') or x.get('positive_titles'):
                note+='، واژه‌های مثبت یا منفی عنوان نماینده احساس کل بازار نیستند'
            if x.get('material_event') or x.get('incident_status') in ('investigating','identified','monitoring'):
                risk.append(ref)
        x['interpretation']=note
    if trends=={0}:
        conflicts.append('FLAT_TREND')
    if len(trends)>1:
        conflicts.append('TREND_DISAGREEMENT')
    for ref,x in facts.items():
        if not ref.startswith('confirmation/'):
            continue
        primary=facts['technical/'+ref.split('/')[1]]
        if D(x['close']).compare(D(x['ema20'])) != D(primary['close']).compare(D(primary['ema20'])):
            conflicts.append('TIMEFRAME_DISAGREEMENT')
            break
    rates=[(x['observed_at'],D(x.get('effr_pct',x.get('dff_pct')))) for x in facts.values()
           if 'effr_pct' in x or 'dff_pct' in x]
    if len(rates)>1 and rates[0][0]==rates[1][0] and rates[0][1]!=rates[1][1]:
        conflicts.append('RATE_DISAGREEMENT')
    out['analysis_used_sources']=sorted(sources)
    bindings={'ACTIVE_SPOT_PAIR','PUBLIC_PROJECT','EXCHANGE_NAME_ONLY','CONTRACT_MATCH','UNIQUE_LOOKUP'}
    for k,r in records.items():
        r['usage']='identity' if r.get('binding') in bindings else 'excluded'
        if k in sources:
            r['usage']='analysis'
        elif r['usage']=='excluded' and not r.get('excluded'):
            if r.get('status')=='OK':
                r['excluded']='NO_MATCHING_CURRENT_WINDOW_OR_BINDING'
            elif r.get('http') and r['http'] not in (200,304):
                r['excluded']='HTTP_'+str(r['http'])
    for d in out['domains']:
        name=d['domain']
        prefixes,gap=GAPS[name]
        keys=[k for k in records if (k.startswith(prefixes) and k!='project_updates') or k in domain_sources.GROUPS.get(name,())]
        present=bool(d['evidence_ids'])
        status='PARTIAL' if present else 'DATA_UNAVAILABLE'
        if present and name in ('technical','regime') and len(d['evidence_ids'])>=2:
            status='ANALYZED'
        if name=='technical' and any(c!='RATE_DISAGREEMENT' for c in conflicts):
            status='INSUFFICIENT_EVIDENCE'
        if name=='technical' and present:
            gap='اختلاف روند یا محدودیت تأیید بین صرافی‌ها'
        if name=='on_chain' and not keys:
            gap='اتصال معتبر شبکه یا قرارداد به منبع عمومی موجود نیست، جریان زنجیره نامعلوم است'
        if name=='fundamental' and any(v.get('outside') for k,v in facts.items() if k.startswith('fundamental/')):
            d['supply_risk']='Potential dilution, unlock timing unknown'
        d.update(status=status,checked=keys,impact=gap if status!='ANALYZED' else None,
                 unavailable={k:records[k].get('excluded') or records[k].get('reason')
                    or records[k].get('outcome') or 'UNVERIFIED' for k in keys if k not in sources},
                 priority='immediate' if name in ('technical','liquidity') or any(
                     r.startswith(name+'/') for r in risk) else 'context')
    remaining=min(ends)-now
    complete=any(k.startswith('confirmation/') for k in facts)
    if not any(k.startswith('liquidity/') for k in facts):
        risk.append('NO_BOOK')
    duration=0
    if not any(k.startswith('regime/') for k in facts):
        risk.append('NO_REFERENCE')
    if not any(k.startswith('news/') for k in facts):
        risk.append('EVENT_RISK_UNKNOWN')
    primary_count=sum(k.startswith('technical/') for k in facts)
    if not conflicts and complete and primary_count and len(budgets)==primary_count and remaining>0:
        duration=min(int(min(budgets)),remaining if risk else step*4)
        if duration<1:
            duration=0
    out['source_usage']={group:[k for k,r in records.items() if r['usage']==group]
                         for group in ('identity','analysis','excluded')}
    out['horizon_candidate']='intraday' if 0<duration<86400 else 'swing' if duration else 'undetermined'
    out['review']=dict(seconds_to_close=round(remaining,3),next_close=utc(min(ends)),
        supplemental_lookback_seconds=64*INTERVALS[out['supplemental_interval']] if complete else None,lookback_seconds=64*step,
        valid_until=utc(now+duration) if duration else None,
        review_at=utc(now+min(duration,remaining)) if duration else None,
        constraints=risk+conflicts,reason=('دامنه واقعی و نوسان بازده، با محدودیت ریسک تا بسته شدن کندل'
        if duration and risk else 'زمان تقریبی طی دامنه واقعی بر پایه نوسان بازده' if duration else
        'اختلاف شواهد یا نبود تأیید مقیاس مکمل، حجم یا نوسان معتبر'),
        invalidate='تغییر سمت قیمت نسبت به میانگین، جهش شکاف، خبر تازه یا اختلاف منابع')
    out['synthesis']=dict(
        assessment='اختلاف شواهد، جهت قابل اتکا نیست' if conflicts else
            'روند بین منابع سازگار است، شواهد تضعیف‌کننده را بررسی کنید' if len(budgets)>1 else 'تأیید محدود روند',
        competing='حرکت بازار مرجع یا نوسان موقت به جای تغییر بنیادی دارایی',
        evidence=list(facts),cautions=risk+conflicts)
    try:
        return domain_sources.synthesis(out)
    except (ValueError, TypeError, LookupError, ArithmeticError, AttributeError, RuntimeError, OSError) as exc:
        # Keep the verified observations, but withhold the time window if event review failed.
        out.setdefault('stage_errors', {})['synthesis'] = type(exc).__name__
        out['review'].update(valid_until=None, review_at=None, reason='ترکیب شواهد کامل نشد')
        out['horizon_candidate']='undetermined'
        return out
