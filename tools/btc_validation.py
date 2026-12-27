"""Offline-only paired replay. Never fit a live rule or change a recorded signal."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from time import time

from tools import btc_risk, incremental, indicators as ind, m07, recorder, scenarios, selected
from tools.btc_context import beta
from tools.kucoin import utc

MIN=30
BLOCK=10
RULES=('baseline','trend','defensive')


def flags(direction, down):
    return dict(baseline=True,trend=direction!='DOWN',
                defensive=direction!='DOWN' and down<=1)


def metrics(rows, rule):
    taken=[r for r in rows if r[rule]]
    result=dict(n=len(taken),opportunities=len(rows),skipped=len(rows)-len(taken),
                missed_winners=sum(not r[rule] and r['net']>0 for r in rows),
                avoided_losses=sum(not r[rule] and r['net']<0 for r in rows))
    if len(taken)<MIN:
        return dict(result,status='INSUFFICIENT_SAMPLE')
    values=[r['net'] for r in taken]
    wins=[v for v in values if v>0]
    losses=[v for v in values if v<0]
    equity=peak=D(1)
    worst=D(0)
    for value in values:
        equity*=1+value/100
        peak=max(peak,equity)
        worst=max(worst,100*(1-equity/peak))
    result.update(status='DESCRIPTIVE_ONLY',win_pct=str(100*D(len(wins))/len(values)),
                  losing_pct=str(100*D(len(losses))/len(values)),
                  net_compounded_pct=str(100*(equity-1)),drawdown_pct=str(worst),
                  profit_factor=str(-sum(wins)/sum(losses)) if losses else None,
                  expectancy_pct=str(ind.mean(values)),per_opportunity_pct=str(sum(values)/len(rows)),
                  delta_vs_baseline_pp=str((sum(values)-sum(r['net'] for r in rows))/len(rows)))
    for field in ('mfe','mae','hold'):
        available=[r[field] for r in taken if r.get(field) is not None]
        if len(available)==len(taken):
            result[field+'_mean_pct']=str(ind.mean(available))
    return result


def choose(train):
    # Cash on a rejected opportunity earns zero. Break ties in favor of baseline.
    feasible=[k for k in RULES if sum(r[k] for r in train)>=MIN]
    return max(feasible,key=lambda k:sum(r['net'] for r in train if r[k]),default='baseline')


def walk(rows):
    ordered=[]
    for row in sorted(rows,key=lambda x:x['at']):
        if row['end']<=row['at'] or (ordered and row['at']<ordered[-1]['end']):
            continue
        ordered.append(row)
    folds=[]
    tests=[]
    for i in range(MIN,len(ordered),BLOCK):
        batch=ordered[i:i+BLOCK]
        # An outcome can become available much later than its last market bar.
        past=[r for r in ordered[:i] if r['known']<batch[0]['at']]
        if len(past)<MIN:
            continue
        rule=choose(past)
        folds.append(dict(train_n=len(past),known_through=utc(max(r['known'] for r in past)),
                          first_test=utc(batch[0]['at']),last_end=utc(batch[-1]['end']),
                          n=len(batch),selection=rule))
        tests.extend(dict(r,adaptive=r[rule]) for r in batch)
    states=Counter(r['direction'] for r in ordered)
    by_state={s:metrics([r for r in tests if r['direction']==s],'adaptive') for s in states}
    return dict(status='DESCRIPTIVE_ONLY' if len(tests)>=MIN else 'INSUFFICIENT_DATA',
                total=len(rows),nonoverlap=len(ordered),excluded_overlap=len(rows)-len(ordered),
                regime_counts=dict(states),folds=folds,test_n=len(tests),
                comparison={k:metrics(tests,k) for k in (*RULES,'adaptive')},
                adaptive_by_regime=by_state)


def replay(bars, btc):
    """Technical subset only. Order proxy starts one full bar after the decision."""
    if len(bars)!=len(btc) or len(bars)<171:
        return dict(walk([]),bars=len(bars),reason='REQUIRE_171_ALIGNED_BARS')
    start,end=ind.stamp(bars[0]['open_at']),ind.stamp(bars[-1]['close_at'])
    if start%3600:
        raise ValueError('ALIGNMENT')
    h,l,c,_=ind.validate(bars,3600,start,end)
    x=ind.validate(btc,3600,start,end)[2]
    bx,by=ind.returns(x),ind.returns(c)
    m=dict(ema20=ind.ema(c,20),rsi14=ind.rsi(c),macd_histogram=ind.macd(c)[2],
           atr14=ind.atr(h,l,c))
    rows=[]
    rejected=Counter()
    for i in range(168,len(c)-2):
        try:
            setup=scenarios.scan(bars,m,i)
        except scenarios.ERRORS:
            rejected['invalid_setup']+=1
            continue
        if not setup['confirmed']:
            rejected['not_confirmed']+=1
            continue
        down=beta([(bx[j],by[j]) for j in range(i-167,i+1) if bx[j]<0])
        if down['status']!='OK':
            rejected['missing_beta']+=1
            continue
        ema=ind.ema(x[i-63:i+1],20)
        direction='UP' if x[i]>ema[-1]>ema[-4] else 'DOWN' if x[i]<ema[-1]<ema[-4] else 'RANGE'
        j=i+2
        price=D(bars[j]['open'])
        net=100*(c[j]*(1-m07.COST)/(price*(1+m07.COST))-1)
        close=ind.stamp(bars[j]['close_at'])
        rows.append(dict(at=ind.stamp(bars[i]['close_at']),end=close,known=close,net=net,
                         direction=direction,mfe=100*(h[j]/price-1),mae=100*(l[j]/price-1),
                         **flags(direction,D(down['value']))))
    return dict(walk(rows),bars=len(bars),start=utc(start),end=utc(end),
                excluded=dict(rejected),basis='TECHNICAL_SCAN_ONLY_DELAYED_1H')


def linked(saved,path,report,signal,now):
    sid=signal['signal_id']
    start,end=m07.window(saved['recorded_at'],signal)
    if not start<end<=now:
        raise ValueError('PENDING_OR_INVALID')
    target=path.parent/('forward-'+sha256((m07.PROTOCOL+sid).encode()).hexdigest()+'.json.gz')
    result=recorder.read(target)
    measured=ind.stamp(result['measured_at'])
    if (result['analysis_sha256']!=sha256(path.read_bytes()).hexdigest() or
            result['protocol']!=m07.PROTOCOL or result['signal_id']!=sid or
            (result['start'],result['end'])!=(start,end) or not end<=measured<=now):
        raise ValueError('UNLINKED')
    if signal['side']=='EXIT' and signal.get('existing_holding_only') is not True:
        raise ValueError('EXIT_SCOPE')
    if signal['side']=='BUY' and not (0<ind.number(signal['stop'])<ind.number(signal['entry'])<ind.number(signal['target'])):
        raise ValueError('LEVELS')
    ind.validate(result['bars'],60,start,end)
    score=m07.score(signal,result['bars'])
    if any(result.get(key)!=value for key,value in score.items()):
        raise ValueError('SCORE_MISMATCH')
    if score['status']!='MEASURED':
        return None,score
    ctx=report['btc_context']
    risk=btc_risk.review(report)
    direction=ctx['frames']['1h']['direction']
    if risk['status']!='OK' or direction not in ('UP','DOWN','RANGE'):
        raise ValueError('INCOMPLETE')
    # Include only fully held minutes. The intrabar path on a touch minute is unknown.
    held=result['bars'][:score['minute']-int(score['hit']!='neither')]
    extras={}
    if held:
        price=D(score['entry'])
        extras.update(mfe=100*(max(D(x['high']) for x in held)/price-1),
                      mae=100*(min(D(x['low']) for x in held)/price-1))
    return dict(at=ind.stamp(saved['recorded_at']),end=end,known=measured,**extras,
                direction=direction,net=D(score['return_pct']),hold=D(score['hold_pct']),
                **flags(direction,D(risk['downside_beta']))),score


def prospective(symbol,now):
    path=incremental.data_root()/'evaluation'
    counts=Counter()
    packets=[]
    for file in path.glob('CMISS-*.json.gz'):
        try:
            saved=recorder.read(file)
            report=saved['analysis']
            if (saved['split']=='evaluation' and saved.get('protocol')==m07.PROTOCOL and
                    report.get('asset')==symbol+'-USDT' and report.get('interval')=='1h'):
                packets.append((ind.stamp(saved['recorded_at']),file,saved))
        except (*incremental.ERRORS,EOFError):
            counts['unreadable']+=1
    seen=set()
    rows=[]
    exits=[]
    for recorded,file,saved in sorted(packets):
        report=saved['analysis']
        try:
            if (not saved['eligible'] or report['admission']!='UNAUTHENTICATED' or
                    report['production_authorized'] is not False or
                    not ind.stamp(report['as_of'])<=recorded<=now):
                counts['ineligible']+=1
                continue
            signals=[s for s in report['signals'] if s['venue']=='kucoin']
            if len(signals)!=1:
                counts['no_unique_signal']+=1
                continue
            signal=signals[0]
            sid=signal['signal_id']
            if sid in seen:
                counts['duplicate']+=1
                continue
            seen.add(sid)
            if (signal['scope']!='RESEARCH_ONLY' or signal['side'] not in ('BUY','EXIT') or
                    report['scenario_status']!='RESEARCH_'+signal['side'] or
                    recorded>=ind.stamp(signal['review_at']) or signal.get('review_due') or
                    not 0<=recorded-ind.stamp(signal['quote_at'])<=15):
                counts['invalid_or_due']+=1
                continue
            row,score=linked(saved,file,report,signal,now)
            counts[score['status']]+=1
            if row:
                rows.append(row)
            elif score['status']=='EXIT_COMPARISON':
                _,end=m07.window(saved['recorded_at'],signal)
                if not exits or recorded>=exits[-1][0]:
                    exits.append((end,D(score['avoided_loss_pct'])))
                else:
                    counts['overlap_exit']+=1
        except FileNotFoundError:
            counts['unmeasured']+=1
        except (*incremental.ERRORS,EOFError):
            counts['invalid_or_incomplete']+=1
    result=walk(rows)
    result.update(counts=dict(counts),reports=len(packets),exit_n=len(exits),
                  exit_vs_hold_mean_pct=str(ind.mean([value for _,value in exits])) if len(exits)>=MIN else None)
    return result


def validate(symbol,now=None):
    if symbol not in selected.REGISTRY or symbol=='BTC':
        raise ValueError('ALT_REQUIRED')
    now=time() if now is None else now
    common,missing=btc_risk.paired([symbol],now)
    historical=replay(common.get(symbol,[]),common.get('BTC',[]))
    actual=prospective(symbol,now)
    states=actual['regime_counts']
    enough=actual['nonoverlap']>=500 and all(states.get(k,0)>=50 for k in ('UP','DOWN','RANGE'))
    return dict(version='btc-study-v1',asset=symbol+'-USDT',venue='kucoin',as_of=utc(now),
                scope='OFFLINE_ONLY',production_authorized=False,independently_validated=False,
                status=actual['status'],missing=missing,cost_bps_per_side=15,
                historical=historical,prospective=actual,
                ml_feasibility=dict(status='REVIEW_ONLY' if enough else 'DEFER',
                                    min_nonoverlap=500,min_per_regime=50,trained=False))


def universe(now=None):
    now=time() if now is None else now
    assets={}
    for symbol in selected.REGISTRY:
        if symbol=='BTC':
            continue
        try:
            assets[symbol]=validate(symbol,now)
        except incremental.ERRORS as exc:
            assets[symbol]=dict(status='INVALID_INPUT',reason=type(exc).__name__)
    covered=[b for b,r in assets.items() if r['status']=='DESCRIPTIVE_ONLY']
    return dict(version='btc-study-v1',scope='OFFLINE_ONLY',production_authorized=False,
                status='DESCRIPTIVE_ONLY' if len(covered)==len(assets) else
                'PARTIAL' if covered else 'INSUFFICIENT_DATA',
                as_of=utc(now),covered=covered,assets=assets)


def persian(result):
    reports=result['assets'] if 'assets' in result else {result['asset']:result}
    lines=['ارزیابی آفلاین یک‌ساعتهٔ کوکوین | '+result['as_of'],
           'هزینهٔ فرضی هر سمت ۰٫۱۵٪ است. نتیجهٔ بازپخش مجوز معامله نیست.']
    for symbol,r in reports.items():
        if 'historical' not in r:
            lines.append(symbol+' | ورودی نامعتبر')
            continue
        past,live=r['historical'],r['prospective']
        lines.append(f"{symbol} | کندل مشترک {past['bars']} | گزارش ارزیابی {live['reports']}")
        for label,study in [('بازپخش فنی',past),('سیگنال‌های پژوهشی ثبت‌شده',live)]:
            if study['status']=='INSUFFICIENT_DATA':
                lines.append(f"{label} | دادهٔ ناکافی، {study['test_n']} نمونهٔ خارج از آموزش")
                continue
            lines.append(f"{label} | {study['test_n']} فرصت خارج از آموزش")
            for key,method in [('baseline','مبنا'),('trend','روند'),('defensive','دفاعی'),('adaptive','تطبیقی')]:
                stats=study['comparison'][key]
                if stats['status']=='DESCRIPTIVE_ONLY':
                    lines.append(f"{method} | تعداد {stats['n']} | میانگین خالص هر فرصت "
                                 f"{D(stats['per_opportunity_pct']):.3f}٪ | افت {D(stats['drawdown_pct']):.3f}٪")
                else:
                    lines.append(method+' | نمونهٔ کافی وجود ندارد')
        lines.append('یادگیری ماشینی به تعویق افتاد' if r['ml_feasibility']['status']=='DEFER'
                     else 'فقط بررسی بیشتر امکان یادگیری ماشینی مجاز است')
    return '\n'.join(lines)
