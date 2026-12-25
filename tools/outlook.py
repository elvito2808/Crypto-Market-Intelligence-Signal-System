"""Prospective v2 policy. All inputs are frozen before the observation window."""
from decimal import Decimal as D

VERSION='conditional-v2'


def structure(rows,metrics):
    return dict(previous_macd=str(metrics['macd_histogram'][-2]),
                bands={key:dict(bars=n,support=str(min(D(x['low']) for x in rows[-n:])),
                                resistance=str(max(D(x['high']) for x in rows[-n:])))
                       for key,n in [('micro',5),('local',10),('major',20)]})


def grade(ratio):
    if ratio is None or D(ratio)<1:
        return 'BELOW_MIN'
    return 'WEAK' if D(ratio)<D('1.5') else 'FAIR' if D(ratio)<2 else 'GOOD' if D(ratio)<3 else 'HIGH'


def predict(r,p):
    facts=r['calculations']
    t=facts['technical/kucoin']
    price,ema,prev,macd=map(D,(t['close'],t['ema20'],t['previous'],t['macd_histogram']))
    old=D(r['forward_seed']['previous_macd'])
    volume=D(t.get('relative_volume') or 0)
    fading=0<macd<old
    weak=volume<D('.75')
    def sign(x):
        return int(x>0)-int(x<0)
    def bias(key):
        return {'BULLISH':1,'BEARISH':-1}.get(domains.get(key,{}).get('direction'),0)
    personal=r.get('personal_review',{})
    domains=personal.get('domains',{})
    closes=list(map(D,p['closes']))
    book=facts.get('liquidity/kucoin',{})
    imbalance=D(book.get('imbalance') or 0)
    factors={
        '1':dict(move=sign(price-prev),momentum=sign(macd-old),book=sign(imbalance)),
        '3':dict(local=sign(price-closes[-4]),momentum=sign(macd-old),
                 trend=sign(price-ema),structure=sign(price-(D(p['support'])+D(p['resistance']))/2)),
        '6':dict(trend=sign(price-ema),swing=sign(price-closes[-7]),
                 derivatives=bias('derivatives'),benchmark=bias('regime')),
        '12':dict(swing=sign(price-closes[-13]),macro=bias('macro'),
                  benchmark=bias('regime'),fundamental=bias('fundamental'))}
    for key,votes in factors.items():
        score=sum(votes.values())
        required=2+int(weak)+int(fading and score>0 and key in ('1','3'))
        label='UP' if score>=required else 'DOWN' if score<=-required else 'RANGE'
        if (volume<=0 or (key=='1' and not book) or
                (key=='12' and (not bias('macro') or
                 personal.get('news',{}).get('confidence_effect')=='REDUCED'))):
            label='UNKNOWN'
        p['forecast'][key].update(direction=label,votes=votes,threshold=required)
    p['momentum']=dict(previous=str(old),current=str(macd),positive_fading=fading,
                       relative_volume=str(volume),low_volume=weak)


def build(r,recorded,legacy):
    from tools.forward import _plan, TRIGGER, HOLD
    seed=r['forward_seed']
    atr=D(legacy['atr'])
    price=D(legacy['reference_close'])
    bands=seed['bands']
    # Prefer the ten-bar level if both boundaries are within the trigger budget.
    budget=atr*D(TRIGGER).sqrt()
    def distance(k):
        b=bands[k]
        return max(price-D(b['support']),D(b['resistance'])-price)
    selected=next((k for k in ('local','micro','major') if distance(k)<=budget and
                   D(bands[k]['resistance'])-D(bands[k]['support'])>=atr),'micro')
    if D(bands[selected]['resistance'])==D(bands[selected]['support']):
        selected='major'
    band=bands[selected]
    low,high=D(band['support']),D(band['resistance'])
    updated=dict(seed,support=str(low),resistance=str(high),
                 highs=seed['highs']+[b['resistance'] for b in bands.values()],
                 lows=seed['lows']+[b['support'] for b in bands.values()])
    p=_plan(dict(r,forward_seed=updated),recorded,extended=True)
    if p['status']!='FROZEN':
        return dict(p,version=VERSION)
    width=(high-low)/atr
    p.update(version=VERSION,bands=bands,selected_band=selected,trigger_budget=str(budget),
             target_budget=str(atr*D(HOLD).sqrt()),baseline=legacy,
             range_quality=dict(width_atr=str(width),width_pct=str((high-low)*100/price),
                                grade='WIDE' if width>2*D(TRIGGER).sqrt() else 'TIGHT' if width<1 else 'STANDARD'))
    scenarios=p['scenarios']
    why=p['omission_reasons']
    for name in ('breakout','breakdown','pullback'):
        if name in scenarios and abs(D(scenarios[name]['level'])-price)>budget:
            why[name]='OUTSIDE_TRIGGER_BUDGET'
            del scenarios[name]
    if p['decision']=='INSUFFICIENT_DATA':
        # No simulated fill, fee assumption or implied trade without a valid book.
        scenarios['price_shadow']=dict(condition='FIRST_OPEN_PATH',side='PRICE_ONLY')
    else:
        why['price_shadow']='REQUIRES_INSUFFICIENT_DATA'
    for name,spec in list(scenarios.items()):
        if 'targets' not in spec:
            continue
        a,b=map(D,spec['zone'])
        down=spec['side']=='DOWNSIDE_OBSERVATION'
        kept=[]
        for target in spec['targets']:
            gap=abs(D(target['price'])-(b if down else a))
            if gap>atr*D(HOLD).sqrt():
                continue
            target['distance_atr']=str(gap/atr)
            target['grade']='OBSERVE_ONLY' if down else grade(target['reward_risk'])
            kept.append(target)
        if not kept:
            why[name]='OUTSIDE_HOLD_BUDGET'
            del scenarios[name]
        else:
            spec['targets']=kept
    p['omitted']=sorted(why)
    predict(r,p)
    return p
