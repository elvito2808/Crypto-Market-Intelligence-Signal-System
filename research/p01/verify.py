"""Offline cross-check. Fail on any unmatched field, missing case or changed input."""
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal as D, localcontext
from pathlib import Path

import alpha
import beta
from fixtures import METHODS, STEPS, SYMBOLS, T, cases, digest

ROOT = Path(__file__).resolve().parent
GOLD = json.loads((ROOT/'../../docs/v2/p01-preliminary-check.json').read_text(),
                  parse_float=D)
PAIR = 'BTC-USDT'
ENGINES = (alpha, beta)
records = {}
errors = []


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def match(path, ref, actual, partial=False):
    if isinstance(ref, dict) and isinstance(actual, dict):
        if not partial and ref.keys() != actual.keys():
            errors.append((path, sorted(ref), sorted(actual)))
        for key in ref:
            if key not in actual:
                errors.append((path, key, 'missing'))
            else:
                match(f'{path}.{key}', ref[key], actual[key], partial)
        return
    if isinstance(ref, D) and isinstance(actual, D):
        if ref.is_finite() and actual.is_finite() and abs(ref-actual) <= D('1e-10')*max(1,abs(ref)):
            return
    elif ref == actual and type(ref) is type(actual):
        return
    errors.append((path, ref, actual))


def check(label, expected, pair):
    a,b = pair
    if label in records:
        raise ValueError(label)
    match(label, a, b)
    for engine, result in zip('AB', pair):
        match(label+engine, expected, result, True)
    records[label] = dict(expected=expected, A=a, B=b if a != b else '=A')


def base(s):
    return {k:D(v) if type(v) is int else v for k,v in GOLD['fixtures'][int(s[-1])-1].items()}


def oracle(s, v, result, entry=None, symbol=PAIR, geometry=False):
    if result == -1:
        return dict(status='INSUFFICIENT_DATA', reason='DATA_INVALID')
    if result == 0:
        return dict(status='NO_SETUP', reason='LEVEL_GEOMETRY' if geometry else 'CONDITIONS_FALSE')
    stop,target = map(D,result)
    hour = (19,23,15,19,17)[int(s[-1])-1]
    return dict(status='SIGNAL', reason='TRIGGERED', entry=entry, stop=stop,
                target=target, risk=entry-stop,
                id=digest([s,'v1.0-rc2','KuCoin Spot',symbol,iso(T),v]),
                review_at=iso(T+1800), valid_until=iso(T+1800),
                analysis_until=f'2026-01-01T{hour:02}:00:00Z')


def supplied(label,s,x,result,v='B',geometry=False):
    outputs = [m.decide(s,v,x.copy(),T,PAIR) for m in ENGINES]
    check(label,oracle(s,v,result,x.get('c'),geometry=geometry),outputs)
    return outputs


def golden():
    signals = {}
    for i,case in enumerate(GOLD['cases'],1):
        s = METHODS[case['n']-1]
        x = base(s)
        x.update({k:D(v) if type(v) is int else v for k,v in case['overrides'].items()})
        name = f'G{i:02}' if i<=25 else ('G26-'+s if i<=30 else 'G27')
        out = supplied(name,s,x,case['expected'],geometry=i==31)
        if not case['overrides']:
            signals[s] = out
            match(name+'.repeat',dict(enumerate(out)),dict(enumerate(
                m.decide(s,'B',x,T,PAIR) for m in ENGINES)))
    for s, failures in zip(METHODS, (
        dict(up=False,trend=False),
        dict(up=False,trend=False,ema=101),
        dict(c1=100),
        dict(c1=100,prev=101),
        dict(range=False,c=105),
    )):
        for field,value in failures.items():
            supplied('R11-false-'+s+field,s,base(s)|{field:D(value) if type(value) is int else value},0)
        supplied('missing-'+s,s,base(s)|{'atr':D('NaN')},-1)
        for key in base(s):
            x = base(s)
            del x[key]
            supplied('absent-'+s+key,s,x,-1)
    for s in METHODS:
        for i,v in enumerate('LBH'):
            x = base(s)
            if s=='S02':
                x['prev'] = D((45,50,55)[i])
                x['rsi'] = x['prev']+1
            if s=='S03':
                x['prev'] = D((5,10,15)[i])
                x['rsi'] = x['prev']-1
            label = 'E15-'+s+v
            supplied(label,s,x,GOLD['cases'][5*(int(s[-1])-1)]['expected'],v)
            if s in ('S02','S03'):
                x['rsi'] = x['prev']
            elif s=='S05':
                x['low'] = x['a']
            else:
                x['c'] = D(100)
            supplied(label+'-equal',s,x,0,v)
    return signals


def evaluate(m,state,s,v='B',symbol=PAIR):
    x = m.features(state,s,v)
    return dict(features=x,decision=m.decide(s,v,x,T,symbol))


def raw():
    frozen = json.loads((ROOT/'frozen.json').read_text())
    seen = {}
    cache = {}
    for name,frames in cases():
        seen[name] = digest(frames)
        states = [m.prepare(frames,T) for m in ENGINES]
        invalid = name.startswith(('R03','R04'))
        if not invalid:
            for step in STEPS:
                want = dict(end=T-T%step)
                if name=='R01':
                    want.update({k:D(100) for k in 'sma5 sma20 sma200 ema20 ema50'.split()})
                    want.update(atr=D(2),rsi2=D(50),rsi14=D(50),adx=D(0),bw=D(0),rv=D(1))
                if name=='R02':
                    want['atr'] = D(0)
                if name in ('R06','R07'):
                    r = D(100 if name=='R06' else 0)
                    want.update(atr=D(2),adx=D(100),rsi2=r,rsi14=r)
                if name=='R06':
                    sd = D('33.25').sqrt()
                    want.update(sma20=D('689.5'),ema20=D('689.5'),ema50=D('674.5'),
                                sd=sd,bw=4*sd/D('689.5'))
                if name=='R08':
                    want.update(plus_dm=D(0),minus_dm=D(0))
                label = name+'-'+str(step)
                check(label,want,[m.inspect(state,step) for m,state in zip(ENGINES,states)])
        for s in METHODS:
            for v in ('BLH' if name in METHODS or name=='R10' or name.startswith('R05') else 'B'):
                pair = [evaluate(m,state,s,v) for m,state in zip(ENGINES,states)]
                label = name+'-'+s+v
                want = {}
                if invalid or name=='R02' or (name=='R09' and s=='S01'):
                    want['decision'] = oracle(s,v,-1)
                if name=='R01':
                    want['decision'] = oracle(s,v,0)
                if name==s and v=='B':
                    want = positive(s)
                check(label,want,pair)
        if name.startswith('R05'):
            for key in list(records):
                if key.startswith(name+'-'):
                    for engine in 'AB':
                        match(key+'-future',records[key[4:]][engine],records[key][engine])
        if name in ('S01','R10','R03-1800-short'):
            cache[name] = states
        match(name+'-immutable',seen[name],digest(frames))
    match('hashes',frozen,seen)
    return cache


def positive(s):
    # Closed-form checks on the final deviations from flat price 100.
    q = D(13)/14
    if s=='S01':
        a = D(2)+D(3)/14
        x = dict(h=D(101),hprev=D(101),rv=D('1.5'),atr=a,up=True,trend=True)
        e = D(104)
        levels = (e-D('1.5')*a,e+3*a)
    elif s=='S02':
        gain, loss = q*q, q/2+D('.4')
        x = dict(touch=True,above=True,up=True,trend=True,low=D('99.1'),atr=D(2),
                 prev=100*gain/(gain+loss),rsi=100*(gain*q+D('.9'))/((gain+loss)*q+D('.9')))
        e,levels = D(101),('98.6','105.8')
    elif s=='S03':
        a = D(2)+D(5)/14
        x = dict(prev=D(50),rsi=D(0),ma5=D('98.8'),atr=a,ma4=D('100.005'))
        e,levels = D(94),(94-D('1.5')*a,'98.8')
    elif s=='S04':
        e,a = D(104),D(2)+D(3)/14
        sd = D('.76').sqrt()
        x = dict(bwp=D(0),p=D(0),uprev=D(100),u=D('100.2')+2*sd,
                 bw=4*sd/D('100.2'),down=False,atr=a)
        levels = (e-D('1.5')*a,e+3*a)
    else:
        x = dict(range=True,adx=D(0),a=D(99),b=D(101),low=D('98.5'),atr=D(2))
        e,levels = D('99.5'),(98,100)
    return dict(features=x,decision=oracle(s,'B',levels,e))


def execution(signals):
    def bar(i,o=101,h=102,lo=100,c=101,avg=101):
        return (T+1800*i, *map(D,(o,h,lo,c)), D(avg) if avg is not None else None)

    def test(name,status,path=(),s='S01',price=101,delay=0,held=False,custom=None,**extra):
        candidates = signals[s] if custom is None else custom
        before = digest(candidates)
        output = [m.simulate(s,signal,T,T+delay,D(price),path,held)
                  for m,signal in zip(ENGINES,candidates)]
        match(name+'.immutable',before,digest(candidates))
        check(name,dict(status=status,**extra),output)
        return output

    qty = 500/D('101.101')
    proceeds = qty*D('97.902')
    stop = [bar(0,lo=98)]
    test('E01','STOP',stop,buy=D('101.101'),qty=qty,fee=D('.5'),sell=D('97.902'),
         exit_fee=proceeds/1000,pnl=proceeds*D('.999')-D('500.5'))
    for s,price in zip(METHODS,(100,100,97,100,98)):
        test('E02-'+s,'CANCELLED',s=s,price=price)
    test('E02-buy-cross','CANCELLED',price='106.99')
    test('E03','EXPIRED',delay=1800)
    test('E04','STOP',[bar(0,h=107,lo=98)],reference=D(98))
    test('E05','STOP',[bar(0),bar(1,97,103,96)],reference=D(97))
    test('E06','TARGET',[bar(0),bar(1,108,109,96)],reference=D(107))
    test('E07','UNRESOLVED',[bar(0),bar(2,lo=97)])
    test('E07-missing-ma','UNRESOLVED',[bar(0,100,101,99,100,None)],s='S03',price=100)
    test('E07-nan-ma','UNRESOLVED',[bar(0,100,101,99,100,'NaN')],s='S03',price=100)
    test('E08','COST',price='102.4')
    first = test('E09-first','UNRESOLVED',[bar(0)])
    test('E09-repeat','DUPLICATE',held=all('qty' in item for item in first))
    test('E10','NO_POSITION',stop,custom=[dict(status='NO_SETUP')]*2)
    test('E11-time','TIME',[bar(i) for i in range(18)],delay=60,exit_at=T+17*1800)
    test('E11-s03','CLOSE',[bar(0,100,102,99,101,100),bar(1,102,103,99)],
         s='S03',price=100,reference=D(102),exit_at=T+1800)
    test('E11-priority','STOP',[bar(0,100,102,97,101,100)],s='S03',price=100)
    for minutes in (30,60):
        test(f'E12-{minutes}','EXPIRED',delay=minutes*60)


def coverage(cache):
    if len(set(SYMBOLS)) != 19 or len(set(METHODS)) != 5:
        raise ValueError('incomplete grid')
    for ticker in SYMBOLS:
        symbol = ticker+'-USDT'
        for s in METHODS:
            label = 'E13-'+ticker+s
            baseline = [evaluate(m,state,s,symbol=symbol)['decision']
                        for m,state in zip(ENGINES,cache['S01'])]
            states = cache['R03-1800-short' if ticker=='ETH' else 'S01']
            actual = [evaluate(m,state,s,symbol=symbol)['decision']
                      for m,state in zip(ENGINES,states)]
            check(label,oracle(s,'B',-1) if ticker=='ETH' else baseline[0],actual)
    check('unaligned',oracle('S01','B',-1),
          [m.decide('S01','B',base('S01'),T+1,PAIR) for m in ENGINES])
    # A single large initial displacement leaves a measurable seed residue.
    frames = dict(cases())['R01']
    frames[1800][0][1:] = [str(10**20)]*4 + ['10']
    # Poison outside the rolling window must not enter the seed.
    rows = frames[1800]
    rows.insert(0,[rows[0][0]-1800,'200','201','199','200','10'])
    states = [m.prepare(frames,T) for m in ENGINES]
    delta = D(10)**20-100
    check('seed-600',dict(ema50=100+delta/50*(D(49)/51)**550,
                          atr=2+(delta-1)/14*(D(13)/14)**585),
          [m.inspect(st,1800) for m,st in zip(ENGINES,states)])
    # News is outside the evaluator API. Change both future OHLCV and external text.
    for i,news in enumerate(('positive','negative')):
        packet = dict(news=news,frames=dict(cases())['R05-S01'])
        for rows in packet['frames'].values():
            rows[-1][1:] = [str(800+i)]*5
        outputs = [evaluate(m,m.prepare(packet['frames'],T),'S01') for m in ENGINES]
        check('E14-'+str(i),records['S01-S01B']['A'],outputs)
    # Rising bounds distinguish support lookbacks. Descending closes below
    # distinguish both prior channels and all bandwidth ranks.
    frames = dict(cases())['R07']
    for i,row in enumerate(frames[1800]):
        row[2],row[3] = str(800+i),str(10+D(i)/10)
    states = [m.prepare(frames,T) for m in ENGINES]
    for v,n in zip('LBH',(15,20,30)):
        for s in ('S01','S05'):
            want = (dict(h=D(1398),hprev=D(1397)) if s=='S01'
                    else dict(a=10+D(599-n)/10,b=D(1398)))
            check('E15-extremes-'+s+v,want,
                  [m.features(st,s,v) for m,st in zip(ENGINES,states)])
    frames = dict(cases())['R07']
    for i,row in enumerate(frames[1800]):
        row[5] = str(i+1)
    states = [m.prepare(frames,T) for m in ENGINES]
    for v,n,rank in zip('LBH',(15,20,30),(12,24,36)):
        for s,want in [('S01',dict(h=D(101+n),hprev=D(102+n),rv=600/D('589.5'))),
                       ('S05',dict(b=D(101+n))),
                       ('S04',dict(p=4*D('33.25').sqrt()/(D('231.5')-rank)))]:
            check('E15-rank-'+s+v,want,
                  [m.features(st,s,v) for m,st in zip(ENGINES,states)])



def temporal_boundary():
    """P01-04: independently specified cutoff boundary cases."""
    for step in STEPS:
        for name, offset, invalid in (
            ('before', -1, True),
            ('duplicate', 0, True),
            ('duplicate-oldest', -599 * step, True),
            ('future-off-grid', step+1, False),
            ('future-aligned', step, False),
            *([('between-boundaries', 1, True),
               ('at-cutoff', T % step, True)] if T % step else []),
        ):
            frames = dict(cases())['S01']
            end = T - T % step
            baseline = [m.prepare(frames, T) for m in ENGINES]
            rows = frames[step]
            extra = [end+offset, '900', '901', '899', '900', '90']
            if name == 'duplicate-oldest':
                rows.insert(0, rows[0].copy())
            elif offset < 0:
                rows.insert(len(rows)-1, extra)
            else:
                rows.append(extra)
            states = [m.prepare(frames, T) for m in ENGINES]
            for s in METHODS:
                actual = [evaluate(m, st, s) for m, st in zip(ENGINES, states)]
                expected = (dict(features=None, decision=oracle(s,'B',-1)) if invalid
                            else evaluate(ENGINES[0], baseline[0], s))
                check(f'P01-04-{step}-{name}-{s}', expected, actual)
                if not invalid:
                    for m, st, prior in zip(ENGINES, states, baseline):
                        for frame in STEPS:
                            match(f'P01-04-{step}-{name}-{s}-{m.__name__}-{frame}',
                                  m.inspect(prior, frame), m.inspect(st, frame))


def imports():
    import ast
    for m in ENGINES:
        tree = ast.parse(Path(m.__file__).read_text())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node,ast.ImportFrom):
                names.add(node.module)
            elif isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
                if node.func.id in ('__import__','eval','exec','open','compile'):
                    raise ValueError(node.func.id)
        match('E16-'+m.__name__,['datetime','decimal','hashlib','json'],sorted(names))
    check('E16',dict(order_interface=False),[dict(order_interface=hasattr(m,'order')) for m in ENGINES])


if __name__ == '__main__':
    with localcontext() as ctx:
        ctx.prec = 34
        signals = golden()
        cache = raw()
        execution(signals)
        coverage(cache)
        temporal_boundary()
        imports()
    print(len(records),'checks',len(errors),'differences',file=sys.stderr)
    for error in errors[:20]:
        print(error,file=sys.stderr)
    # Emit one record per line. Persist only by explicit shell redirection.
    if errors:
        raise SystemExit(1)
    for name,row in records.items():
        print(json.dumps(dict(case=name,**row),default=str,sort_keys=True,separators=(',',':')),
              file=sys.stdout)
