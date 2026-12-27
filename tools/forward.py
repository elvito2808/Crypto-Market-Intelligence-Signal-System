"""Frozen KuCoin Spot hypotheses. No order placement or live decision overrides."""
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from math import ceil
from tools.indicators import stamp
from tools.kucoin import utc
from tools.market_data import INTERVALS

VERSION = 'conditional-v1'
HORIZONS = (1, 3, 6, 12)
TRIGGER, HOLD = 3, 6
COST = D('0.0015')  # fee + execution model, per leg
DIRECTIONS = ('UP','DOWN','RANGE','UNKNOWN')


def net(entry, exit_price):
    return 100 * (exit_price*(1-COST)/(entry*(1+COST))-1)


def economics(entry, stop, target):
    gain, loss = net(entry,target), -net(entry,stop)
    return dict(net_gain_pct=str(gain), net_loss_pct=str(loss),
                gain_500=str(5*gain), loss_500=str(5*loss),
                reward_risk=str(gain/loss) if gain>0 else None,
                break_even_win_pct=str(100*loss/(loss+gain)) if gain>0 else None)


def levels(rows, tick):
    """Only store market structure from already validated closed bars."""
    high=[D(b['high']) for b in rows]
    low=[D(b['low']) for b in rows]
    if len(rows)<35 or tick<=0:
        raise ValueError('HISTORY')
    return dict(tick=str(tick),support=str(min(low[-20:])),resistance=str(max(high[-20:])),
                mean_volume=str(sum(D(b['base_volume']) for b in rows[-20:])/20),
                highs=[str(high[i]) for i in range(2,len(rows)-2) if high[i]==max(high[i-2:i+3])],
                lows=[str(low[i]) for i in range(2,len(rows)-2) if low[i]==min(low[i-2:i+3])],
                closes=[b['close'] for b in rows[-20:]])


def review_start(recorded,step):
    return ceil((recorded+(1200 if step==3600 else 180))/step)*step


def plan(r, recorded):
    legacy=_plan(r,recorded)
    if legacy['status']=='FROZEN' and 'bands' in r['forward_seed']:
        from tools.outlook import build
        return build(r,recorded,legacy)
    return legacy


def _plan(r, recorded, extended=False):
    seed=r.get('forward_seed')
    if not seed or r.get('admission')!='UNAUTHENTICATED':
        return dict(version=VERSION,status='INSUFFICIENT_DATA',
                    reason='NO_PRIMARY_STRUCTURE' if not seed else 'ADMISSION')
    step=INTERVALS[r['interval']]
    start=review_start(stamp(recorded),step)
    facts=r['calculations']
    t=facts['technical/kucoin']
    price,ema,atr,macd=map(D,(t['close'],t['ema20'],t['atr14'],t['macd_histogram']))
    low,high,tick,vol=map(D,(seed['support'],seed['resistance'],seed['tick'],seed['mean_volume']))
    width=high-low
    if min(atr,width,vol,low,tick)<=0 or stamp(recorded)>=stamp(r['window_end'])+step:
        return dict(version=VERSION,status='INSUFFICIENT_DATA',reason='INVALID_OR_STALE_STRUCTURE')
    def grid(x,up=False):
        return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    pad=max(tick,atr/4)
    scenarios={}
    omissions={}
    def add(name,pivot,lower,upper,stop,targets,condition,down=False):
        a,b=grid(lower,True),grid(upper)
        sl=grid(stop,down)
        if not (0<a<=b and (sl>b if down else 0<sl<a)):
            omissions[name]="INVALID_ZONE_OR_STOP"
            return
        items=[]
        for x in sorted(set(grid(v,down) for v in targets),reverse=down):
            if x<=0 or (x>=a if down else x<=b):
                continue
            if items and abs(x-D(items[-1]['price']))<pad:
                continue
            target=dict(price=str(x))
            if not down:
                target.update(economics(b,sl,x))
            items.append(target)
            if len(items)==3:
                break
        if not items:
            omissions[name]="NO_TARGET_WITHIN_REACH" if not targets else "NO_TARGET_BEYOND_ZONE"
        if items:
            scenarios[name]=dict(condition=condition,level=str(pivot),zone=[str(a),str(b)],
                                 invalidation=str(sl),targets=items,
                                 side='DOWNSIDE_OBSERVATION' if down else 'PAPER_LONG')
    highs=list(map(D,seed['highs']))
    lows=list(map(D,seed['lows']))
    # Prior pivots and measured half/full range projections within a volatility budget.
    reach=atr*D(HOLD).sqrt()
    upside=highs+[high+width/2,high+width]
    downside=lows+[low-width/2,low-width]
    add('breakout',high,high,high+pad,high-2*pad,
        [v for v in upside if v<=high+reach],'CLOSE_ABOVE_AND_VOLUME')
    add('pullback',low,low,low+2*pad,low-2*pad,
        [v for v in highs+[(high+low)/2,high] if low+2*pad<v<=min(high,low+reach)],
        'TOUCH_AND_BULLISH_RECLAIM')
    add('breakdown',low,low-pad,low,low+2*pad,
        [v for v in downside if v>=low-reach],'CLOSE_BELOW_AND_VOLUME',True)
    scenarios['range']=dict(condition='ALL_CLOSES_INSIDE',lower=str(low),upper=str(high))
    diag=r.get('diagnostics',{}).get('venues',{}).get('kucoin',{})
    personal=r.get('personal_review',{})
    action=personal.get('preliminary','INSUFFICIENT_DATA')
    quote=facts.get('liquidity/kucoin',{}).get('ask')
    if action=='WAIT' and quote:
        ref=D(quote)
        base=max([v for v in lows+[low] if v<ref] or [ref-atr])
        add('shadow',ref,ref-pad,ref+pad,min(base-pad,ref-2*pad),
            [v for v in upside+[high] if v<=ref+reach],'FIRST_OPEN_ONLY')
    if extended:
        if action!='WAIT' or not quote:
            omissions['shadow']='REQUIRES_WAIT' if action!='WAIT' else 'NO_VALID_ASK'
    omitted=[x for x in ('breakout','pullback','breakdown') if x not in scenarios]
    if action=='WAIT' and 'shadow' not in scenarios:
        omitted.append('shadow')
    forecast={}
    for n in HORIZONS:
        # Fixed, deliberately simple baseline. The host can register a distinct forecast.
        pivot=D(t['previous']) if n==1 else ema
        label=('UP' if price>pivot and macd>0 else 'DOWN' if price<pivot and macd<0
               else 'RANGE' if abs(price-pivot)<=atr/4 else 'UNKNOWN')
        forecast[str(n)]=dict(direction=label,neutral_pct=str(max(200*COST/(1-COST),25*atr*D(n).sqrt()/price)),
                              due=utc(start+n*step))
    return dict(**({'omission_reasons':omissions} if extended else {}),version=VERSION,status='FROZEN',venue='kucoin',asset=r['asset'],interval=r['interval'],
                analysis_id=r['analysis_id'],recorded_at=recorded,reference_close=str(price),
                start=utc(start),trigger_until=utc(start+TRIGGER*step),end=utc(start+max(HORIZONS)*step),
                review_at=r.get('review',{}).get('review_at'),hold_bars=HOLD,trigger_bars=TRIGGER,
                method=personal.get('method'),decision=action,regime=t.get('prior_regime','UNKNOWN'),
                controls=sorted(set(personal.get('confidence_limits',[])+diag.get('risks',[])+
                                    ([diag['signal_blocker']] if diag.get('signal_blocker') else []))),
                closes=seed['closes'],support=str(low),resistance=str(high),atr=str(atr),mean_volume=str(vol),
                min_volume=str(vol*D('1.5')),touch_limit=str(low+pad),cost_bps_each=15,
                forecast=forecast,scenarios=scenarios,omitted=omitted,scope='OBSERVATION_ONLY')


def excursions(entry,rows):
    return dict(window_bars=len(rows),mfe_pct=str(100*(max(D(x['high']) for x in rows)/entry-1)),
                mae_pct=str(100*(min(D(x['low']) for x in rows)/entry-1)))


def touch(row,stop,target,down):
    o,h,l=map(D,(row['open'],row['high'],row['low']))
    if (o>=stop if down else o<=stop):
        return 'STOP_HIT',o
    if (o<=target if down else o>=target):
        return 'TARGET',target
    loss,win=(h>=stop,l<=target) if down else (l<=stop,h>=target)
    if loss and win:
        return 'AMBIGUOUS',None
    return ('STOP_HIT',stop) if loss else ('TARGET',target) if win else (None,None)


def leg(path,stop,target,down,number,fine,complete):
    entry=D(path[0]['open'])
    for row in path:
        status,price=touch(row,stop,target,down)
        if status=='AMBIGUOUS' and fine:
            for minute in fine(row):
                status,price=touch(minute,stop,target,down)
                if status:
                    break
            if not status:
                status='AMBIGUOUS'
        if status:
            if status=='AMBIGUOUS':
                return dict(status=status,bar=row['open_at'])
            if status=='TARGET':
                status=f'TP{number}_HIT'
            break
    else:
        if not complete:
            return dict(status='TRIGGERED')
        row=path[-1]
        status,price='TIME_EXIT',D(row['close'])
    result=dict(status=status,price=str(price),bar=row['open_at'])
    if not down:
        result['net_pct']=str(net(entry,price))
    return result


def scenario(plan,name,rows,fine=None):
    spec=plan['scenarios'][name]
    checks=[]
    def done(**data):
        if 'baseline' in plan:
            data['checks']=checks
        return data

    if name=='price_shadow':
        path=rows[:HOLD]
        if not path:
            return done(status='PENDING')
        first=D(path[0]['open'])
        return done(status='PRICE_OBSERVED' if len(path)==HOLD else 'PENDING',
                    change_pct=str(100*(D(path[-1]['close'])/first-1)),**excursions(first,path))
    if name=='range':
        for b in rows[:TRIGGER]:
            inside=D(spec['lower'])<=D(b['close'])<=D(spec['upper'])
            checks.append(dict(at=b['close_at'],close=b['close'],inside=inside))
            if not inside:
                return done(status='INVALIDATED')
        return done(status='RANGE_HELD' if len(rows)>=TRIGGER else 'PENDING')
    down=name=='breakdown'
    stop,level=D(spec['invalidation']),D(spec['level'])
    offset=0
    if name!='shadow':
        for offset,b in enumerate(rows[:TRIGGER],1):
            c=D(b['close'])
            valid=c<D(plan['resistance']) if down else c>(stop if name=='pullback' else D(plan['support']))
            conditions=dict(valid=valid,close_pass=c<level if down else c>level,
                            volume_pass=D(b['base_volume'])>=D(plan['mean_volume' if name=='pullback' else 'min_volume']))
            if name=='pullback':
                conditions.update(touch=D(b['low'])<=D(plan['touch_limit']),bullish=c>D(b['open']))
            checks.append(dict(at=b['close_at'],close=b['close'],volume=b['base_volume'],**conditions))
            if not valid:
                return done(status='INVALIDATED',at=b['close_at'])
            if all(conditions.values()):
                break
        else:
            return done(status='EXPIRED' if len(rows)>=TRIGGER else 'PENDING')
    if offset>=len(rows):
        return done(status='AWAITING_OPEN',trigger_bar=offset)
    path=rows[offset:offset+HOLD]
    entry=D(path[0]['open'])
    inside=D(spec['zone'][0])<=entry<=D(spec['zone'][1])
    checks.append(dict(at=path[0]['open_at'],open=str(entry),in_zone=inside))
    if not inside:
        return done(status='OUTSIDE_ZONE',open=str(entry),trigger_bar=offset)
    results=[leg(path,stop,D(item['price']),down,i,fine,len(path)==HOLD)
             for i,item in enumerate(spec['targets'],1)]
    return done(status=results[0]['status'],trigger_bar=offset,entry=str(entry),
                entry_at=path[0]['open_at'],targets=results,**excursions(entry,path))


def evaluate(plan,rows,fine=None,host=None):
    result=dict(bars=len(rows),forecast={},scenarios={})
    for key,pred in plan['forecast'].items():
        n=int(key)
        if n>len(rows):
            continue
        change=100*(D(rows[n-1]['close'])/D(rows[0]['open'])-1)
        actual='RANGE' if abs(change)<=D(pred['neutral_pct']) else 'UP' if change>0 else 'DOWN'
        result['forecast'][key]=dict(actual=actual,change_pct=str(change),model=pred['direction'],
                                     host=host['forecast'][key] if host else 'UNKNOWN')
    for name in plan['scenarios']:
        result['scenarios'][name]=scenario(plan,name,rows,fine)
    if len(rows)>=HOLD:
        entry,last=D(rows[0]['open']),D(rows[HOLD-1]['close'])
        result['benchmark']=dict(buy_hold_net_pct=str(net(entry,last)),
                                 exit_advantage_pct=str(100*(1-COST-last/entry)),
                                 **excursions(entry,rows[:HOLD]))
    if 'baseline' in plan:
        result['baseline']=evaluate(plan['baseline'],rows,fine)
    return result
