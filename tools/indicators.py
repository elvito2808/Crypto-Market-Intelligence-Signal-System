"""Deterministic per-venue indicators; no network or signal generation."""
import argparse
import json
from decimal import Decimal, localcontext
from datetime import datetime
from tools.market_data import INTERVALS

D=Decimal
def mean(xs): return sum(xs,D(0))/len(xs)
def sma(xs,n):
    return [None if i+1<n else mean(xs[i-n+1:i+1]) for i in range(len(xs))]
def ema(xs,n):
    out=[None]*len(xs)
    if len(xs)>=n:
        out[n-1]=mean(xs[:n])
        a=D(2)/(n+1)
        for i in range(n,len(xs)): out[i]=out[i-1]+a*(xs[i]-out[i-1])
    return out
def wilder(xs,n):
    out=[None]*len(xs)
    if len(xs)>=n:
        out[n-1]=mean(xs[:n])
        for i in range(n,len(xs)): out[i]=(out[i-1]*(n-1)+xs[i])/n
    return out
def rsi(xs,n=14):
    changes=[b-a for a,b in zip(xs,xs[1:])]
    g=wilder([max(x,D(0)) for x in changes],n)
    l=wilder([max(-x,D(0)) for x in changes],n)
    return [None]+[None if a is None else D(50) if a==b==0 else D(100) if b==0 else D(100)-D(100)/(1+a/b) for a,b in zip(g,l)] if xs else []
def macd(xs):
    a,b=ema(xs,12),ema(xs,26)
    line=[None if y is None else x-y for x,y in zip(a,b)]
    valid=[x for x in line if x is not None]
    signal=[None]*(len(xs)-len(valid))+ema(valid,9)
    return line,signal,[None if y is None else x-y for x,y in zip(line,signal)]
def atr(h,l,c,n=14):
    tr=[hi-lo if i==0 else max(hi-lo,abs(hi-c[i-1]),abs(lo-c[i-1])) for i,(hi,lo) in enumerate(zip(h,l))]
    return wilder(tr,n)
def bands(xs,n=20):
    mid=sma(xs,n); upper=[]; lower=[]
    for i,m in enumerate(mid):
        sd=None if m is None else mean([(x-m)**2 for x in xs[i-n+1:i+1]]).sqrt()
        upper.append(None if sd is None else m+2*sd)
        lower.append(None if sd is None else m-2*sd)
    return mid,upper,lower
def returns(xs):
    return [None]+[(b/a-1)*100 for a,b in zip(xs,xs[1:])] if xs else []
def corr(a,b):
    if len(a)!=len(b) or len(a)<2 or min(a)==max(a) or min(b)==max(b): return None
    x,y=mean(a),mean(b)
    u=[v-x for v in a]; w=[v-y for v in b]
    den=(sum(v*v for v in u)*sum(v*v for v in w)).sqrt()
    return None if den==0 else sum(v*z for v,z in zip(u,w))/den
def stamp(s):
    if not isinstance(s,str) or not s.endswith('Z'): raise ValueError('UTC_REQUIRED')
    return datetime.fromisoformat(s[:-1]+'+00:00').timestamp()
def number(x):
    if not isinstance(x,str): raise ValueError('DECIMAL_STRING_REQUIRED')
    v=D(x)
    if not v.is_finite(): raise ValueError('NONFINITE')
    return v
def validate(rows,step,start,end):
    if not rows or len(rows)*step!=end-start: raise ValueError('INCOMPLETE_WINDOW')
    h=[];l=[];c=[];v=[]
    for i,r in enumerate(rows):
        if r['closed'] is not True or stamp(r['open_at'])!=start+i*step or stamp(r['close_at'])!=start+(i+1)*step: raise ValueError('TIME_ALIGNMENT')
        o,hi,lo,cl,vol=map(number,(r['open'],r['high'],r['low'],r['close'],r['base_volume']))
        if not 0<lo<=min(o,cl)<=max(o,cl)<=hi or vol<0: raise ValueError('OHLCV')
        h.append(hi);l.append(lo);c.append(cl);v.append(vol)
    return h,l,c,v
def calculate(data):
    with localcontext() as ctx:
        ctx.prec=34
        if data['schema_version']!='0.2' or data['market']!='spot': raise ValueError('SCHEMA')
        step=INTERVALS[data['interval']]
        start,end=map(stamp,(data['window_start'],data['window_end_exclusive']))
        if start%step or end%step or not start<end<=stamp(data['as_of']): raise ValueError('WINDOW')
        results=[]; series={}
        ids=[s['source_id'] for s in data['sources']]
        if len(set(ids))!=len(ids): raise ValueError('DUPLICATE_SOURCE')
        for s in data['sources']:
            item={'source_id':s['source_id'],'status':s['status'],'reason':s.get('reason'),'metrics':None}
            results.append(item)
            if s['status']!='OK': continue
            try:
                h,l,c,v=validate(s['candles'],step,start,end)
                m,sg,hist=macd(c); mid,up,lo=bands(c)
                ret=returns(c)
                volret=[None]+[None if a==0 else (b/a-1)*100 for a,b in zip(v,v[1:])]
                volatility=[None if i<20 else mean([(x-mean(ret[i-19:i+1]))**2 for x in ret[i-19:i+1]]).sqrt() for i in range(len(c))]
                metrics={'sma20':sma(c,20),'ema20':ema(c,20),'rsi14':rsi(c),'macd':m,'macd_signal':sg,'macd_histogram':hist,'atr14':atr(h,l,c),'bb_middle20':mid,'bb_upper20':up,'bb_lower20':lo,'price_change_pct':ret,'volume_change_pct':volret,'return_volatility20_pct':volatility}
                item['metrics']={k:[None if x is None else str(x) for x in vals] for k,vals in metrics.items()}
                item['latest_status']={k:'INSUFFICIENT_DATA' if vals[-1] is None else 'OK' for k,vals in metrics.items()}
                if v and len(v)>1 and v[-2]==0: item['latest_status']['volume_change_pct']='ZERO_BASE'
                item['open_at']=[r['open_at'] for r in s['candles']]
                series[s['source_id']]=ret[1:]
            except (ValueError,KeyError,TypeError,ArithmeticError) as e:
                item.update(status='INVALID',reason=type(e).__name__,metrics=None)
        correlations=[]
        for i,a in enumerate(series):
            for b in list(series)[i+1:]:
                val=corr(series[a],series[b])
                correlations.append(dict(a=a,b=b,samples=len(series[a]),value=None if val is None else str(val),status='UNDEFINED_OR_INSUFFICIENT' if val is None else 'OK'))
        return dict(schema_version='0.1',algorithm_version='1',pair=data['pair'],interval=data['interval'],as_of=data['as_of'],identity_status=data['identity_status'],price_unit=data['price_unit'],source_ids=list(series),sources=results,return_correlations=correlations,signal=None)
def main():
    p=argparse.ArgumentParser(); p.add_argument('input'); a=p.parse_args()
    with open(a.input,encoding='utf-8-sig') as f: data=json.load(f)
    print(json.dumps(calculate(data),indent=2))
if __name__=='__main__': main()
