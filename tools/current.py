"""Public, on-demand evidence for the host analyst. No credentials or signal authority."""
import json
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

from tools import indicators as ind
from tools.identity import verify_instrument_metadata
from tools.instrument_metadata import endpoint
from tools.kucoin import utc
from tools.m04_contract import _time, build_conservative_plan
from tools.m05_domains import require, sweep
from tools.m05_public import SOURCES, CHAIN, NoRedirect, capture, supplement
from tools.m06_expand import GATE, STEPS, active
from tools.m06_study import decode
from tools.m05_synthesis import build_report
from tools.market_data import INTERVALS, REGISTRY, Query, collect, get, pair

# Known native assets. No chain or mint inference from a venue ticker.
NATIVE = {'SOL':'solana', 'BTC':'bitcoin', 'ETH':'ethereum', 'ADA':'cardano',
          'DOGE':'dogecoin', 'LTC':'litecoin', 'AVAX':'avalanche-2', 'DOT':'polkadot'}
ALIASES = {'بیتکوین':'BTC', 'دوج‌کوین':'DOGE', 'سولانا':'SOL','بیت کوین':'BTC','بیت‌کوین':'BTC','اتریوم':'ETH',
           'کاردانو':'ADA','دوج کوین':'DOGE', 'avalanche':'AVAX'}
COINS = 'https://api.coingecko.com/api/v3/'
ERRORS = (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, IndexError,
          OSError, OverflowError, RecursionError)


class Gate:
    name = 'gate'
    endpoint = GATE+'candlesticks'
    intervals = STEPS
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
            r = records[k] = job.result()
            if r['http'] != 200:
                continue
            try:
                require(r['outcome']=='RECEIVED', 'BODY')
                stamp = parsedate_to_datetime(r['server_date']).timestamp()
                require(-3 <= _time(r['received_at']).timestamp()-stamp <= 300
                        and 0 <= int(r['age'] or 0) <= 300, 'STALE')
                body = (folder/(k+'.raw')).read_bytes()
                require(sha256(body).hexdigest()==r['sha256'], 'DIGEST')
                data[k] = json.loads(body, parse_float=str)
            except ERRORS:
                r['outcome']='INVALID_OR_STALE'
    return records, data


def resolve(asset):
    name = asset.strip().casefold()
    known = {**{v:k for k,v in NATIVE.items()}, **ALIASES}
    token, sep, quote = name.replace('/', '-').partition('-')
    if name in known:
        token, sep, quote = known[name], '', ''
    token = known.get(token, token)
    if sep:
        require(quote=='usdt', 'QUOTE')
    require(token.upper() != 'USDT', 'PAIR')
    if token.upper() in NATIVE:
        return token.upper(), NATIVE[token.upper()], {}
    require(re.fullmatch(r'[a-z0-9 ]{1,48}', token), 'NAME')
    records, data = fetch({'lookup':COINS+'search?'+urlencode({'query':token})})
    candidates = [x for x in data['lookup']['coins']
                  if token in (x['name'].casefold(), x['symbol'].casefold())]
    require(len(candidates)==1, 'AMBIGUOUS')
    coin = candidates[0]
    require(re.fullmatch('[a-z0-9-]+',coin['id']), 'ID')
    base, _ = pair(coin['symbol'])
    require(base == coin['symbol'].upper() and base not in NATIVE, 'SYMBOL')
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
    elif venue=='gate':
        stamp = raw['update']
    else:
        raise ValueError('NO_EVENT_TIMESTAMP')
    stamp = int(stamp)/1000
    require(0 <= cutoff-stamp <= 15, 'BOOK_AGE')
    bid, ask = [[row[:2] for row in raw[k]] for k in ('bids','asks')]
    require(D(ask[0][0]) > D(bid[0][0]) > 0, 'CROSSED')
    buy, sell = sweep(ask,D(1),1)[0], sweep(bid,D(1),-1)[0]
    return utc(stamp), dict(bid=bid[0][0],ask=ask[0][0],unit='USDT',
                             one_base_buy_vwap=str(buy),one_base_sell_vwap=str(sell))


def public(asset, interval):
    try:
        base, coin, records = resolve(asset)
    except ERRORS:
        return dict(admission='REJECTED',reason='UNRESOLVED_OR_AMBIGUOUS_ASSET')
    symbol = base+'-USDT'
    step = INTERVALS[interval]
    start = int(time.time())
    end = start//step*step
    q = Query(base,'USDT',interval,end-64*step,end,start)
    benchmark = 'ETH' if base=='BTC' else 'BTC'
    bq = Query(benchmark,'USDT',interval,q.start,end,start)
    sources = {**metadata(q), **{'ref_'+k:v for k,v in metadata(bq).items()},
               'project':COINS+'coins/'+coin, 'macro':supplement(0)['bank'],
               'perp':supplement(0)['perp'].replace('SOLUSDTM',('XBT' if base=='BTC' else base)+'USDTM')}
    if base=='SOL':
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
    books = {'book_'+p.name:SOURCES['book_'+p.name].replace('SOL-USDT',symbol)
             for p in REGISTRY if p.name in ('kucoin','okx')}
    books['book_gate'] = GATE+'order_book?currency_pair='+base+'_USDT&limit=20'
    more, raw = fetch(books)
    records.update(more)
    data.update(raw)
    cutoff = time.time()
    as_of = utc(cutoff)
    out = dict(asset=symbol, mode='LIVE_PUBLIC_DIAGNOSTIC', as_of=as_of, interval=interval,
               window_end=utc(end), provenance=records, admission='REJECTED',
               assessment_origin='Public observations for host agent, no authenticated producer')
    good = matched(q,records,data,cutoff)
    refs = matched(bq,{k:records['ref_'+k] for k in metadata(bq)},
                   {k:data['ref_'+k] for k in metadata(bq) if 'ref_'+k in data},cutoff)
    try:
        project = data['project']
        require(project['id']==coin and project['symbol'].upper()==base, 'PROJECT')
        require(0 <= cutoff-_time(records['project']['received_at']).timestamp() <= 300,'PROJECT_AGE')
        platform = project['asset_platform_id']
        if base in NATIVE:
            require(platform is None, 'CHAIN')
        elif platform is not None:
            require(isinstance(platform,str) and platform and project['platforms'][platform], 'CHAIN')
        out['identity'] = dict(candidate='coingecko:'+coin, platform=platform,
                               contract=project['platforms'].get(platform) if platform else 'native',
                               approved=False, quote='exchange USDT, transfer network unresolved')
        if base not in NATIVE:
            # Require direct exchange association for names outside the curated native set.
            linked = {x['market']['identifier'] for x in project['tickers']
                      if x['base']==base and x['target']=='USDT' and not x['is_stale']
                      and not x['is_anomaly']}
            good &= {p.name for p in VENUES if {'gate':'gate','coinbase':'gdax',
                      'okx':'okex'}.get(p.name,p.name) in linked}
    except ERRORS:
        good.clear()
    rows, facts, outcomes = [], {}, []
    def add(domain, source, stamp, values, available, key):
        require(_time(stamp) <= _time(available) <= _time(as_of), 'TIME')
        eid = domain+'/'+source
        rows.append(dict(id=eid, domain=domain, source_id=source, status='OK', observed_at=stamp,
                         available_at=available, closed=True, candles_count=64))
        facts[eid] = dict(values, observed_at=stamp, available_at=available, provenance=key)

    def valid_series(market):
        if market['window_end_exclusive']!=utc(end) or not 0 <= cutoff-end < step:
            return {}
        calculated = ind.calculate(market)
        return {r['source_id']: (r, c['metrics']) for r,c in zip(market['sources'],calculated['sources'])
                if c['status']=='OK' and _time(utc(end)) <= _time(r['retrieved_at']) <= _time(as_of)}
    series_main, series_ref = valid_series(main), valid_series(ref)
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
            add('technical',v,utc(end),dict(close=candles[-1]['close'],previous=candles[-2]['close'],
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
        return dict(out,reason='NO_VERIFIED_CURRENT_WINDOW')
    context = {}
    def include(domain, key, stamp, values, ttl):
        received=records[key]['received_at']
        require(_time(stamp)<=_time(received)<=_time(as_of) and
                0 <= cutoff-_time(stamp).timestamp() <= ttl,'TIME')
        context[domain+'/'+key] = dict(values, observed_at=stamp,available_at=received,provenance=key)
    for k in ('project','perp','chain','macro','status'):
        if k not in data:
            continue
        try:
            value = data[k]
            if k=='project':
                supply=D(value['market_data']['circulating_supply'])
                require(supply.is_finite() and supply>0,'SUPPLY')
                include('fundamental', k, value['last_updated'], dict(circulating=str(supply),unit=base),3600)
            elif k=='perp':
                require(base in NATIVE, 'UNRESOLVED_DERIVATIVE')
                x=value['data']
                require(value['code']=='200000' and x['symbol']==sources[k].split('/')[-1]
                        and x['status']=='Open' and x['quoteCurrency']=='USDT','PERP')
                oi, funding = D(x['openInterest']), D(x['fundingFeeRate'])
                require(oi.is_finite() and oi>=0 and funding.is_finite(),'DERIVATIVES')
                include('derivatives',k,utc(parsedate_to_datetime(records[k]['server_date']).timestamp()),
                        dict(contract=x['symbol'],open_interest_contracts=str(oi),funding_fraction=str(funding),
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
                include('macro',k,x['effectiveDate']+'T00:00:00Z',
                        dict(effr_pct=str(x['percentRate']),time_basis='effective date only'),7*86400)
            else:
                incident=value['incidents'][0]
                require(incident['status'] in ('investigating','identified','monitoring','resolved','postmortem'),'STATUS')
                include('news',k,incident['updated_at'].replace('+00:00','Z'),
                        dict(incident_status=incident['status'],corroborated=False),86400)
        except ERRORS:
            records[k]['excluded']='Missing, invalid or outside freshness window'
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
    return dict(out,admission='UNAUTHENTICATED', calculations=facts|context,domains=domains,
                conflicts=conflicts, price_unit='USDT/'+base,
                horizon_candidate=primary_plan['horizon'],missing_data=[d['domain'] for d in domains
                if d['state']!='SELECT']+['INDEPENDENT_PRODUCER','EXECUTION_COSTS'])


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
        lines.append('هویت یا شواهد جاری کافی نیست. ' + report['reason'])
        if report['reason']=='UNRESOLVED_OR_AMBIGUOUS_ASSET':
            lines.append('نام دقیق پروژه و نماد را با شبکه یا قرارداد توکن بررسی کنید. ارز مقابل باید USDT باشد.')
        return '\n'.join(lines)
    facts = report['calculations']
    lines.append(f"آخرین کندل بستهٔ {report['interval']} در {report['window_end']}، قیمت به تتر")
    changes, trends, books = set(), set(), []
    for ref, x in facts.items():
        domain = ref.split('/')[0]
        if domain=='technical':
            price, ema = D(x['close']), D(x['ema20'])
            changes.add(price.compare(D(x['previous'])))
            trends.add(price.compare(ema))
            lines.append(f"[{ref}] پایانی {price}، قبلی {x['previous']}، میانگین نمایی ۲۰ "
                         f"{ema:.6g}، RSI برابر {D(x['rsi14']):.1f}، ATR برابر {D(x['atr14']):.5g}")
        elif domain=='liquidity':
            books.append(ref)
            lines.append(f"[{ref}] بهترین تقاضا {x['bid']} و عرضه {x['ask']} در {x['observed_at']}")
        elif domain=='regime':
            lines.append(f"[{ref}] همبستگی با {x['benchmark']} در {x['samples']} بازده هم‌زمان "
                         f"{D(x['r']):.2f} است. این رابطه علت حرکت را مشخص نمی‌کند.")
        elif domain=='fundamental':
            lines.append(f"[{ref}] عرضهٔ در گردش {x['circulating']} {x['unit']}")
        elif domain=='on_chain':
            lines.append(f"[{ref}] عرضهٔ کل {x['total_sol']} SOL در اسلات نهایی {x['finalized_slot']}، جریان صرافی نامعلوم است.")
        elif domain=='derivatives':
            lines.append(f"[{ref}] تعداد موقعیت‌های باز {x['open_interest_contracts']} قرارداد {x['contract']}، "
                         f"نرخ تأمین مالی {100*D(x['funding_fraction'])}٪، بدون شاهد تغییر موقعیت‌ها")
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
    lines.append('بازبینی پس از بسته‌شدن کندل بعدی ' + report['interval'] +
                 ' برای سنجش دوام حرکت مناسب است. دفتر سفارش فقط در لحظهٔ ثبت اعتبار دارد.')
    labels = dict(fundamental='بنیادی', on_chain='آن‌چین', derivatives='مشتقات',
                  liquidity='نقدشوندگی', news='خبر', macro='اقتصاد کلان', regime='رژیم بازار',
                  INDEPENDENT_PRODUCER='احراز مستقل منبع', EXECUTION_COSTS='هزینهٔ اجرا')
    lines.append('شواهد ناکافی یا غایب — ' + '، '.join(labels.get(k,k) for k in report['missing_data']))
    lines.append('این محاسبات عمومی‌اند. اصالت مستقل و هزینهٔ اجرای دوطرفه تأیید نشده و مجوز معامله وجود ندارد.')
    return '\n'.join(lines)
