"""Indexed exact rolling indicators and frozen technical decisions."""
from decimal import Decimal as D, localcontext
from functools import lru_cache

from research.p01 import alpha
from research.p03 import engine

METHODS = engine.STRATEGIES
VARIANTS = ('B','L','H')
CANDIDATES = tuple(s+v for s in METHODS for v in VARIANTS)
HOURLY = tuple(s+'-1h' for s in METHODS)
PORTFOLIOS = (*CANDIDATES,*HOURLY,'simple','range','cash')


class Calculations:
    def __init__(self,bars):
        self.bars = bars
        self.band = lru_cache(140)(self.band)
        self.frame = lru_cache(3)(self.frame)
        self.c, self.h, self.l = bars.c,bars.h,bars.l
        self.tr, self.plus, self.minus, self.gain, self.loss = [],[],[],[],[]
        with localcontext(alpha._CTX):
            for i in range(1,len(self.c)):
                delta = self.c[i]-self.c[i-1]
                up,down = self.h[i]-self.h[i-1],self.l[i-1]-self.l[i]
                self.tr.append(max(self.h[i]-self.l[i],abs(self.h[i]-self.c[i-1]),
                                   abs(self.l[i]-self.c[i-1])))
                self.gain.append(max(D(0),delta))
                self.loss.append(max(D(0),-delta))
                self.plus.append(up if up>max(0,down) else D(0))
                self.minus.append(down if down>max(0,up) else D(0))

    def band(self, i):
        return alpha._bands(self.c[i-19:i+1])

    def frame(self, i, trigger=True):
        if i < 599:
            raise ValueError('WARMUP')
        a = i-599
        c,h,low = self.c[a:i+1],self.h[a:i+1],self.l[a:i+1]
        with localcontext(alpha._CTX):
            mean = alpha._mean
            fast,slow = alpha._smooth(c,20,True),alpha._smooth(c,50,True)
            atr = alpha._smooth(self.tr[a:i],14)
            info = dict(end=self.bars.rows[i][0],c=c[-1],ema20=fast[-1],ema50=slow[-1],
                        atr=atr[-1],sma200=mean(c[-200:]),sma5=mean(c[-5:]))
            if self.bars.step != 1800:
                dx = []
                for r,p,m in zip(atr,alpha._smooth(self.plus[a:i],14),alpha._smooth(self.minus[a:i],14)):
                    plus,minus = (100*p/r,100*m/r) if r else (D(0),D(0))
                    dx.append(100*abs(plus-minus)/(plus+minus) if plus+minus else D(0))
                info['adx'] = alpha._smooth(dx,14)[-1]
            if not trigger:
                return info, None
            def rsi(n):
                gs = alpha._smooth(self.gain[a:i],n)[-2:]
                ls = alpha._smooth(self.loss[a:i],n)[-2:]
                return [100*g/(g+l) if g+l else D(50) for g,l in zip(gs,ls)]
            bands = [self.band(j) for j in range(i-121,i+1)]
            avg = mean(self.bars.v[i-20:i])
            _,u,_,bw = bands[-1]
            info.update(u=u,bw=bw,rv=self.bars.v[i]/avg if avg else None)
            return info,(h,low,c,fast,slow,rsi(2),rsi(14),bands)


def state_at(calcs,t,base=1800):
    frames = {}
    for step,calc in calcs.items():
        if base == 3600 and step == 1800:
            continue
        end = t-t%step
        i = calc.bars.index(end)
        if i is None or i < 599:
            return None
        frames[step] = calc.frame(i,step != 14400)
    if base == 3600:
        frames[1800] = frames[3600]
    return frames


def regime(state):
    with localcontext(alpha._CTX):
        four = state[14400][0]
        if max(four['c'],four['ema20']) < four['ema50']:
            return 'DOWN4'
        if four['adx']<20 and abs(four['ema20']-four['ema50'])<=four['atr']:
            return 'RANGE4'
        return 'UP4' if four['c']>four['ema50'] else 'OTHER'


def control(name,state,t,symbol):
    info, (high, low, close, *_rest) = state[1800]
    c,prev = close[-1],close[-2]
    h, hp = max(high[-21:-1]),max(high[-22:-2])
    if name == 'simple':
        line = h
        hit = c>h and prev<=hp
        hours = 8
    else:
        line = (h+min(low[-21:-1]))/2
        prior = (hp+min(low[-22:-2]))/2
        four = state[14400][0]
        range4 = four['adx']<20 and abs(four['ema20']-four['ema50'])<=four['atr']
        hit = range4 and state[3600][0]['adx']<20 and prev<=prior and c>prior
        hours = 6
    if info['atr'] <= 0:
        return None,'INSUFFICIENT_DATA','DATA_INVALID'
    if not hit:
        return None,'NO_SETUP','CONDITIONS_FALSE'
    stop = c-D('1.5')*info['atr']
    if stop <= 0 or stop >= c:
        return None,'NO_SETUP','LEVEL_GEOMETRY'
    return dict(id=engine.sha(engine.serialize(['p04-control-v1',name,symbol,t])),
                entry=c,stop=stop,target=c+2*(c-stop),invalidate=line,hours=hours,regime=regime(state)), 'SIGNAL','TRIGGERED'


def evaluate(state,t,symbol,*,hourly=False,allowed=None):
    if state is None:
        names = HOURLY if hourly else (*CANDIDATES,'simple','range')
        return {name:(None,'INSUFFICIENT_DATA','DATA_INVALID') for name in names}
    result = {}
    with localcontext(alpha._CTX):
        market = regime(state)
        for method in METHODS:
            for variant in ('B',) if hourly else VARIANTS:
                name = method+'-1h' if hourly else method+variant
                if allowed is not None and name not in allowed:
                    continue
                feature = alpha.features(state,method,variant)
                value = alpha.decide(method,variant,feature,t,symbol+'-USDT')
                decision = None
                if value['status']=='SIGNAL':
                    decision = value | dict(hours=engine.MAX_HOURS[method],regime=market)
                    if hourly:
                        decision['id'] = engine.sha(engine.serialize(['p04-hourly-v1',value['id']]))
                result[name] = decision,value['status'],value['reason']
        if not hourly:
            for name in ('simple','range'):
                result[name] = control(name,state,t,symbol)
    return result
