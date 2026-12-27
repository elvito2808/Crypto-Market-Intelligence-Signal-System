"""Descriptive stress scenarios only. No account access, orders or stop revisions."""
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path
from time import time

from tools import indicators as ind, incremental, selected
from tools.btc_context import beta
from tools.kucoin import utc
from tools.market_data import Query, normalize

SHOCKS = tuple(map(D, ('-0.5','-1','-2','-3','-5')))
BEAR = ('BEARISH','STRONG_BEARISH')


def shocks(slope, distance=None):
    if slope is None:
        return []
    # Never assume a hedge from a negative estimate in the adverse scenario.
    rows=[]
    for move in SHOCKS:
        loss=min(D(100),-move*max(slope,D(0)))
        rows.append(dict(btc_pct=str(move),adverse_pct=str(-loss),
                         reaches_stop=None if distance is None else loss>=distance))
    return rows


def review(report):
    ctx=report.get('btc_context',{})
    if (ctx.get('version')!='btc-context-v1' or ctx.get('venue')!='kucoin'
            or ctx.get('benchmark')!='BTC-USDT' or ctx.get('asset')!=report.get('asset')
            or ctx.get('as_of')!=report.get('as_of') or report.get('admission')!='UNAUTHENTICATED'):
        return dict(status='UNAVAILABLE')
    w=next((x for x in ctx['windows'] if x['hours']==168 and x['pairs']==168),{})
    if w and (ind.stamp(w['end'])-ind.stamp(w['start'])!=168*3600 or
              not 0<=ind.stamp(ctx['as_of'])-ind.stamp(w['end'])<3600):
        return dict(status='UNAVAILABLE')
    down=w.get('downside',{})
    slope=D(1) if report['asset']=='BTC-USDT' else (
        ind.number(down['value']) if down.get('status')=='OK' and down['n']>=10 else None)
    price=report.get('calculations',{}).get('technical/kucoin',{})
    confirm=report.get('calculations',{}).get('confirmation/kucoin',{})
    weak=bool(price and confirm and all(D(row['close'])<D(row['ema20']) for row in (price,confirm)))
    bear=ctx['regime'] in BEAR
    volatile=ctx['frames']['1h'].get('volatility')=='HIGH'
    status='UNCONFIRMED' if ctx['regime']=='UNCERTAIN' or not price or not confirm else (
        'PRIORITY_REVIEW' if bear and weak else 'WATCH' if bear or weak or volatile else 'NO_ALERT')
    signal=next((s for s in report.get('signals',[]) if s['venue']=='kucoin' and
                 s.get('scope')=='RESEARCH_ONLY' and s['side']=='BUY'),None)
    stop_status='NO_RECORDED_BUY'
    distance=None
    if signal and report.get('scenario_status')=='RESEARCH_BUY':
        entry,stop,target=(ind.number(signal[k]) for k in ('entry','stop','target'))
        t=ind.stamp(report['as_of'])
        if signal.get('review_due') or t>=min(ind.stamp(signal['review_at']),ind.stamp(signal['analysis_until'])):
            stop_status='REVIEW_DUE'
        elif not (0<stop<entry<target and 0<=t-ind.stamp(signal['quote_at'])<=15):
            stop_status='INVALID_REFERENCE'
        else:
            distance=100*(entry-stop)/entry
            stop_status='COMPARED' if slope is not None else 'MISSING_BETA'
    return dict(status='OK' if slope is not None else 'MISSING_BETA',scope='REVIEW_ONLY',
                downside_beta=str(slope) if slope is not None else None,negative_hours=down.get('n'),
                stop_status=stop_status,stop_distance_pct=str(distance) if distance is not None else None,
                scenarios=shocks(slope,distance),existing_holding_review=status,
                btc_bearish=bear,weak_both_frames=weak,high_volatility=volatile)


def attach(report):
    try:
        report['btc_risk']=review(report)
    except incremental.ERRORS:
        report['btc_risk']=dict(status='UNAVAILABLE')


def lines(risk):
    if not risk or risk['status']=='UNAVAILABLE':
        return []
    result=['بازبینی ریسک دارایی موجود در کوکوین '+risk['existing_holding_review']]
    if risk['scenarios']:
        result.append('شوک بیت‌کوین و اثر سناریویی بر دارایی به درصد '+
                      ' | '.join(f"{r['btc_pct']} → {D(r['adverse_pct']):.2f}" for r in risk['scenarios']))
    else:
        result.append('بتای نزولی معتبر برای سنجش شوک در دسترس نیست')
    hits=[r['btc_pct'] for r in risk['scenarios'] if r['reaches_stop']]
    if hits:
        result.append('نخستین شوک آزموده‌شده در محدودهٔ فاصلهٔ حد ضرر '+hits[0]+'٪')
    result.append('وضعیت مقایسهٔ حد ضرر '+risk['stop_status']+' | بدون تغییر سیگنال یا حد ضرر')
    return result


def history(symbol, now):
    """Read verified private hourly caches. Never download or mix venues."""
    cache=incremental.Cache(symbol)
    result=[]
    for n in (2161,169,64):
        saved=cache.load(symbol,f'USDT-kucoin-1h-{n}')
        if not saved:
            continue
        end=saved['end']
        if type(end)!=int or end%3600 or not end<=ind.stamp(saved['received'])<=now:
            continue
        q=Query(symbol,'USDT','1h',end-n*3600,end,int(now))
        status,rows,_=normalize(saved['rows'],q)
        if status=='OK':
            result.append((end,n,rows))
    return result


def paired(symbols, now, *, latest=False):
    """Longest common contiguous series, never bridging holes or future records."""
    windows={s:history(s,now) for s in set(symbols)|{'BTC'}}
    if any(not v for v in windows.values()):
        return {},[s for s in sorted(windows) if not windows[s]]
    best=(-1,-1)
    output={}
    for end in sorted({e for values in windows.values() for e,_,_ in values}):
        rows={}
        for s,values in windows.items():
            variants=[r[:n-(e-end)//3600] for e,n,r in values if e>=end>e-n*3600]
            if not variants:
                break
            rows[s]=max(variants,key=len)
        if len(rows)==len(windows):
            count=min(map(len,rows.values()))
            key=(end,count) if latest and count>=169 else (0,count) if latest else (count,end)
            if key>best:
                best=key
                output={s:r[-count:] for s,r in rows.items()}
    return output,[]


def portfolio(path, now=None):
    from tools.analyze import decode
    now=time() if now is None else now
    path=Path(path).expanduser().resolve()
    if path.is_relative_to(Path(__file__).resolve().parents[1]) or path.stat().st_size>8192:
        raise ValueError('PRIVATE_FILE_REQUIRED')
    raw=decode(path.read_bytes())
    if not isinstance(raw,dict) or not raw or set(raw)-set(selected.REGISTRY)-{'USDT'}:
        raise ValueError('INVALID_ASSET')
    weights={s:ind.number(str(v))/100 for s,v in raw.items()}
    if any(w<=0 or w>1 for w in weights.values()) or sum(weights.values())!=1:
        raise ValueError('INVALID_WEIGHTS')
    weights.pop('USDT',None)
    if not weights:
        raise ValueError('NO_EXPOSURE')
    bars,missing=paired(weights,now,latest=True)
    result=dict(scope='PRIVATE_HISTORICAL_ONLY',production_authorized=False,
                status='INSUFFICIENT_DATA',missing=missing,available_bars=len(bars.get('BTC',[])))
    if result['available_bars']<169:
        return result
    series={s:ind.returns([D(r['close']) for r in rows[-169:]])[1:] for s,rows in bars.items()}
    x=series['BTC']
    y=[sum(w*series[s][i] for s,w in weights.items()) for i in range(168)]
    down=beta([(a,b) for a,b in zip(x,y) if a<0])
    result['components']={}
    for symbol,weight in weights.items():
        subset=beta([(a,b) for a,b in zip(x,series[symbol]) if a<0])
        result['components'][symbol]=dict(downside_beta=subset['value'],
            beta_contribution=str(weight*D(subset['value'])) if subset['status']=='OK' else None)
    result.update(start=bars['BTC'][-169]['close_at'],end=bars['BTC'][-1]['close_at'],
                  age_seconds=int(now-ind.stamp(bars['BTC'][-1]['close_at'])),
                  pairs=168,beta=beta(list(zip(x,y))),downside=down,
                  btc_correlation=fmt_corr(x,y),concentration=str(sum(w*w for w in weights.values())),
                  correlations={a+'/'+b:fmt_corr(series[a],series[b]) for a,b in combinations(sorted(weights),2)})
    if down['status']=='OK':
        result.update(status='HISTORICAL_ONLY',scenarios=shocks(D(down['value'])))
    return result


def fmt_corr(x,y):
    value=ind.corr(x,y)
    return str(value) if value is not None else None


def portfolio_text(result):
    if result['status']=='INSUFFICIENT_DATA':
        return 'دادهٔ مشترک سبد کافی نیست | تعداد کندل '+str(result['available_bars'])
    lines=[f"ارزیابی تاریخی سبد از {result['start']} تا {result['end']} | ۱۶۸ بازده ساعتی",
           'همبستگی با بیت‌کوین '+str(result['btc_correlation'] or 'نامشخص'),
           'بتای نزولی '+str(result['downside']['value'] or 'نامشخص')]
    for row in result.get('scenarios',[]):
        lines.append(f"شوک {row['btc_pct']}٪ | اثر سناریویی {D(row['adverse_pct']):.3f}٪")
    return '\n'.join(lines+['مدل خطی بر مبنای وزن ثابت است و سقف زیان را نشان نمی‌دهد.'])
