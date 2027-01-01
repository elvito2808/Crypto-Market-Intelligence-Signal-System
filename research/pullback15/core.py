"""Fixed P01-07 research only. No network, order or operational registry dependencies."""
from dataclasses import dataclass
from decimal import Decimal as D, localcontext, Context
from collections import Counter, defaultdict

CTX = Context(prec=34)
ZERO, ONE = D(0), D(1)
STEP, DAY = 900, 86400
START, EVAL = 1758412800, 1767052800
DEV_END = EVAL + 219*DAY
VAL_END = DEV_END + 73*DAY
SYMBOLS = ('BTC','ETH','BNB')
VARIANTS = ('A','B','C')
COSTS = (ONE,D('1.5'),D(2))
CASH = D(10000)

@dataclass(frozen=True)
class Bar:
    end: int
    o: D
    h: D
    l: D
    c: D
    v: D
    def __post_init__(self):
        if type(self.end) is not int or self.end % STEP or not all(
            isinstance(x,D) and x.is_finite() for x in (self.o,self.h,self.l,self.c,self.v)):
            raise ValueError('BAR_INVALID')
        if not ZERO<self.l<=min(self.o,self.c)<=max(self.o,self.c)<=self.h or self.v<0:
            raise ValueError('OHLCV_INVALID')

def phase_bounds(phase):
    if phase=='development': return EVAL, DEV_END
    if phase=='validation': return DEV_END, VAL_END
    raise ValueError('PHASE_NOT_AUTHORIZED')

def actionable(t,start,end):
    return start<t<end-12*3600 and t%STEP==0

def smooth(values,n,ema=False):
    out=[None]*len(values)
    if len(values)<n: return out
    x=sum(values[:n])/n
    out[n-1]=x
    a=D(2)/(n+1) if ema else ONE/n
    for i in range(n,len(values)):
        x=x+(values[i]-x)*a
        out[i]=x
    return out

def features(bars):
    """Single forward recursion, supplied prehistory only; no centered windows."""
    if any(y.end-x.end!=STEP for x,y in zip(bars,bars[1:])):
        raise ValueError('BAR_GRID')
    c=[b.c for b in bars]
    e9,e21,e50=[smooth(c,n,True) for n in (9,21,50)]
    tr=[]; plus=[]; minus=[]; gain=[]; loss=[]
    for p,b in zip(bars,bars[1:]):
        up=b.h-p.h; down=p.l-b.l; delta=b.c-p.c
        tr.append(max(b.h-b.l,abs(b.h-p.c),abs(b.l-p.c)))
        plus.append(up if up>max(ZERO,down) else ZERO)
        minus.append(down if down>max(ZERO,up) else ZERO)
        gain.append(max(ZERO,delta)); loss.append(max(ZERO,-delta))
    a,p,m,g,l=(smooth(v,14) for v in (tr,plus,minus,gain,loss))
    rsi=[None]+[None if x is None else 100*x/(x+y) if x+y else D(50)
                for x,y in zip(g,l)]
    dx=[100*abs(x-y)/(x+y) if x+y else ZERO for x,y in zip(p[13:],m[13:])]
    adx=([None]*14 + smooth(dx,14))[:len(bars)]
    atr=[None]+a
    return list(zip(e9,e21,e50,rsi,adx,atr))

def predicates(prev,bar,pf,f,variant,side,*,ignore_adx=False):
    if variant not in VARIANTS or side not in (1,-1): raise ValueError('RULE')
    if any(x is None for x in (*f,pf[0],pf[1])): return False
    a,b,c,r,d,atr=f
    if atr<=0 or (not ignore_adx and d<=25): return False
    if side==1:
        return (a>b>c and prev.l<=pf[1] and bar.c>a and r>50
                and (variant!='C' or prev.c<=pf[0]))
    return (a<b<c and prev.h>=pf[1] and bar.c<a and r<50
            and (variant!='C' or prev.c>=pf[0]))

def signals(bars,variant):
    f=features(bars); result={}
    for i in range(599,len(bars)):
        result[bars[i].end]=(tuple(s for s in (1,-1) if predicates(bars[i-1],bars[i],f[i-1],f[i],variant,s)),
                            tuple(s for s in (1,-1) if predicates(bars[i-1],bars[i],f[i-1],f[i],variant,s,ignore_adx=True)),
                            f[i][-1])
    return result

def fill(mid,side,cost):
    return mid*(ONE+side*D('.001')*cost)

def exit_cash_per_unit(ref,side,cost):
    x=fill(ref,-side,cost)
    return x-side*x*D('.001')*cost

def levels(entry,atr,variant,side):
    if atr<=0 or entry<=0: raise ValueError('LEVELS')
    dist=min(D('1.5')*atr,D('.02')*entry)
    reward=3*atr if variant=='A' else 2*dist
    return entry-side*dist,entry+side*reward

@dataclass
class Position:
    symbol:str; side:int; time:int; signal_at:int; atr:D; ref:D; entry:D
    qty:D; fee:D; collateral:D; stop:D; target:D; risk:D
    low:D; high:D; regime:str; pending:bool=False
    def observe(self,lo,hi):
        self.low=min(self.low,lo); self.high=max(self.high,hi)

def entry_calc(symbol,side,t,mid,atr,variant,cost,equity,regime):
    entry=fill(mid,side,cost)
    stop,target=levels(entry,atr,variant,side)
    if min(stop,target)<=0 or side*(mid-stop)<=0 or side*(target-mid)<=0:
        return 'LEVEL_GEOMETRY'
    # Cash settlement of a fully collateralized hypothetical short, not borrowing.
    initial=entry+side*entry*D('.001')*cost
    loss=side*(initial-exit_cash_per_unit(stop,side,cost))
    reward=side*(exit_cash_per_unit(target,side,cost)-initial)
    if loss<=0 or reward<=0 or reward<loss: return 'NET_RISK_REWARD'
    q=min(D(500)/entry,max(ZERO,equity)*D('.005')/loss)
    if q<=0: return 'RISK_BUDGET'
    fee=q*entry*D('.001')*cost
    return Position(symbol,side,t,t,atr,mid,entry,q,fee,q*entry,stop,target,q*loss,mid,mid,regime)

def gap_or_pending(p,mid):
    if p.side*(mid-p.stop)<=0: return mid,'GAP_STOP'
    if p.side*(mid-p.target)>=0: return p.target,'GAP_TARGET'
    if p.pending: return mid,'OPPOSITE'
    return None

def intrabar(p,b):
    stop=b.l<=p.stop if p.side==1 else b.h>=p.stop
    target=b.h>=p.target if p.side==1 else b.l<=p.target
    if stop: return p.stop,'BOTH_STOP' if target else 'STOP'
    if target: return p.target,'TARGET'
    return None

def settlement(p,ref,cost):
    price=fill(ref,-p.side,cost)
    fee=price*p.qty*D('.001')*cost
    gross=p.side*(ref-p.ref)*p.qty
    prefee=p.side*(price-p.entry)*p.qty
    fees=p.fee+fee
    friction=gross-prefee
    pnl=prefee-fees
    return dict(exit_ref=ref,exit_fill=price,exit_fee=fee,gross=gross,prefee=prefee,
                entry_fee=p.fee,fees=fees,friction=friction,spread=friction/2,
                slippage=friction/2,costs=fees+friction,net=pnl)

def post_stop(p,bars,index,end):
    # index is bar containing stop, excluded even if gap-at-open.
    res={}
    for n in (3,5):
        seq=bars[index+1:index+n+1]
        complete=len(seq)==n and seq[-1].end<=end
        res[f'post_stop_{n}']=None if not complete else any(
            b.h>=p.target if p.side==1 else b.l<=p.target for b in seq)
    return res

def trade(p,t,ref,reason,cost,bars,index,end):
    p.observe(ref,ref)
    favorable=p.high if p.side==1 else p.low
    adverse=p.low if p.side==1 else p.high
    res=dict(symbol=p.symbol,direction='long' if p.side==1 else 'short',
             signal_at=p.signal_at,entry_at=p.time,exit_at=t,entry_ref=p.ref,entry_fill=p.entry,
             atr_signal=p.atr,quantity=p.qty,stop=p.stop,target=p.target,risk=p.risk,
             regime=p.regime,exit_reason=reason,holding_minutes=(t-p.time)//60,
             mfe=max(ZERO,p.side*(favorable/p.entry-1)),mae=min(ZERO,p.side*(adverse/p.entry-1)))
    res.update(settlement(p,ref,cost))
    res['risk_units']=res['net']/p.risk
    if 'STOP' in reason: res.update(post_stop(p,bars,index,end))
    return res

def avg(x): return sum(x)/len(x) if x else None

def summarize(trades,marks,raw,filtered,skips,unresolved):
    net=[t['net'] for t in trades]
    pos=[x for x in net if x>0]; neg=[x for x in net if x<0]
    gross=[t['gross'] for t in trades]
    gp=sum((x for x in gross if x>0),ZERO); gl=-sum((x for x in gross if x<0),ZERO)
    peak=peak30=CASH; dd=dd30=ZERO; prev=CASH; daily=[]
    for stamp,e in marks:
        peak=max(peak,e); dd=max(dd,(peak-e)/peak)
        if stamp%1800==0:
            peak30=max(peak30,e); dd30=max(dd30,(peak30-e)/peak30)
        if stamp%DAY==0:
            daily.append(e/prev-1 if prev>0 else None); prev=e
    streak=longest=0
    for x in net:
        streak=streak+1 if x<0 else 0; longest=max(longest,streak)
    costs=sum((t['costs'] for t in trades),ZERO)
    stops=[t for t in trades if 'STOP' in t['exit_reason']]
    post={}
    for n in (3,5):
        key=f'post_stop_{n}'; known=[t[key] for t in stops if t[key] is not None]
        post[str(n)]=dict(eligible=len(known),hits=sum(known),censored=len(stops)-len(known))
    exits=Counter(t['exit_reason'] for t in trades)
    return dict(signals=raw,signals_without_adx=filtered,nonfills=dict(skips),resolved=len(trades),
        wins=len(pos),losses=len(neg),breakeven=len(net)-len(pos)-len(neg),win_rate=D(len(pos))/len(net) if net else None,
        gross_profit=gp,gross_loss=gl,gross_pnl=sum(gross,ZERO),prefee_pnl=sum((t['prefee'] for t in trades),ZERO),
        net_profit=sum(net,ZERO),costs=costs,fees=sum((t['fees'] for t in trades),ZERO),
        spread=sum((t['spread'] for t in trades),ZERO),slippage=sum((t['slippage'] for t in trades),ZERO),
        cost_share_gross_profit=costs/gp if gp else None,profit_factor=sum(pos)/(-sum(neg)) if neg else None,
        expectancy=avg(net),average_net_profit_per_trade=avg(net),expectancy_r=avg([t['risk_units'] for t in trades]),
        daily_mean=avg(daily) if all(x is not None for x in daily) else None,
        final_mark=marks[-1][1] if marks else CASH,drawdown=dd,drawdown_30m=dd30,
        average_holding_minutes=avg([D(t['holding_minutes']) for t in trades]),
        max_consecutive_losses=longest,exit_counts=dict(exits),stop_exits=len(stops),
        target_exits=exits['TARGET']+exits['GAP_TARGET'],opposite_exits=exits['OPPOSITE'],
        average_win_loss_ratio=avg(pos)/(-avg(neg)) if pos and neg else None,
        mfe=avg([t['mfe'] for t in trades]),mae=avg([t['mae'] for t in trades]),post_stop=post,
        unresolved=len(unresolved),unresolved_positions=unresolved)

def gate(m,minimum):
    reasons=[]
    if m['resolved']<minimum: reasons.append('TRADE_FLOOR')
    if m['daily_mean'] is None or m['daily_mean']<=0: reasons.append('NONPOSITIVE_OR_UNDEFINED_MEAN')
    if m['drawdown_30m']>D('.15') or m['drawdown']>D('.15'): reasons.append('DRAWDOWN')
    if m['unresolved']: reasons.append('UNRESOLVED')
    return reasons

def simulate(bars,features_by_symbol,regimes,start,end,variant,side,cost):
    """A book with a distinct direction and variant; end is never forced closed."""
    cash=CASH; positions={}; trades=[]; marks=[]; skips=Counter(); raw=filtered=0
    regime_counts=defaultdict(Counter); event_counts=defaultdict(Counter)
    idx={s:{b.end:i for i,b in enumerate(seq)} for s,seq in bars.items()}
    def equity(prices):
        return cash+sum(p.collateral+settlement(p,prices[s],cost)['net']+p.fee
                        for s,p in positions.items())
    def close(s,t,ref,reason,i):
        nonlocal cash
        p=positions.pop(s); tr=trade(p,t,ref,reason,cost,bars[s],i,end)
        # Fee previously deducted at entry, thus add it back once on settlement.
        cash+=p.collateral+tr['net']+p.fee
        trades.append(tr)
    for t in range(start,end,STEP):
        indices={s:idx[s][t+STEP] for s in bars}
        current={s:bars[s][i] for s,i in indices.items()}
        opens={s:b.o for s,b in current.items()}
        for s in tuple(positions):
            x=gap_or_pending(positions[s],opens[s])
            if x: close(s,t,*x,indices[s])
        if actionable(t,start,end):
            for s in bars:
                hit,without,atr=features_by_symbol[s][t]
                reg=regimes[s][t]
                if side in without:
                    filtered+=1; regime_counts[reg]['without_adx']+=1
                if side not in hit: continue
                raw+=1; regime_counts[reg]['with_adx']+=1
                event_counts[s]['signals']+=1
                if s in positions: skips['SYMBOL_CAP']+=1; continue
                if len(positions)>=5: skips['POSITION_CAP']+=1; continue
                p=entry_calc(s,side,t,opens[s],atr,variant,cost,equity(opens),reg)
                if isinstance(p,str): skips[p]+=1; continue
                if cash<p.collateral+p.fee: skips['CASH']+=1; continue
                positions[s]=p; cash-=p.collateral+p.fee
        for s in tuple(positions):
            p=positions[s]; b=current[s]; x=intrabar(p,b)
            if x: close(s,t+STEP,*x,indices[s])
            else:
                p.observe(b.l,b.h)
                p.pending=-side in features_by_symbol[s][t+STEP][0]
        marks.append((t+STEP,equity({s:b.c for s,b in current.items()})))
    unresolved=[dict(symbol=s,entry_at=p.time,signal_at=p.signal_at,entry_fill=p.entry,
                     atr=p.atr,quantity=p.qty,stop=p.stop,target=p.target,
                     pending_opposite=p.pending,mark_net=settlement(p,current[s].c,cost)['net'])
                for s,p in sorted(positions.items())]
    metrics=summarize(trades,marks,raw,filtered,skips,unresolved)
    metrics['signal_regimes']={k:dict(v) for k,v in regime_counts.items()}
    metrics['per_symbol_signal_counts']={k:dict(v) for k,v in event_counts.items()}
    metrics['trade_regimes']={r:dict(resolved=len(ts),net=sum((x['net'] for x in ts),ZERO),
        expectancy=avg([x['net'] for x in ts])) for r in sorted({x['regime'] for x in trades})
        for ts in [[x for x in trades if x['regime']==r]]}
    return metrics,trades,marks
