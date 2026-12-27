"""Owner-authorized, read-only Spot trial and offline prospective scoring."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import time
from urllib.parse import urlencode

from tools import current, recorder, selected
from tools.kucoin import utc
from tools.indicators import stamp


def identities():
    profiles=selected.PROFILES
    sources={
        'cmc_supply':'https://pro-api.coinmarketcap.com/v2/cryptocurrency/info?'+urlencode(
            dict(id=','.join(str(p['cmc_id']) for p in profiles))),
        'project':'https://api.coingecko.com/api/v3/coins/markets?'+urlencode(
            dict(vs_currency='usd',ids=','.join(p['coingecko'] for p in profiles)))}
    records,data=current.fetch(sources)
    return identity_report(profiles,records,data)


def identity_report(profiles,records,data):
    cmc=data.get('cmc_supply',{})
    catalog=cmc.get('data') if isinstance(cmc,dict) else None
    gecko=data.get('project')
    out=[]
    for p in profiles:
        symbol=p['symbol']
        row=catalog.get(str(p['cmc_id'])) if isinstance(catalog,dict) else None
        matches=[v for v in gecko if isinstance(v,dict) and v.get('id')==p['coingecko']] if isinstance(gecko,list) else []
        cg='MISSING' if not matches else 'MATCH' if len(matches)==1 and str(matches[0].get('symbol')).upper()==symbol else 'CONFLICT'
        cm='MISSING'
        contract='UNVERIFIED' if p['contract'] else 'NATIVE_REFERENCE'
        if isinstance(row,dict):
            cm='MATCH' if row.get('id')==p['cmc_id'] and row.get('symbol')==symbol else 'CONFLICT'
            if p['contract']:
                for item in row.get('contract_address') or []:
                    if not isinstance(item,dict):
                        continue
                    network=item.get('platform') or {}
                    if isinstance(network,dict) and network.get('name') in (p['network'],p['network'].replace(' One','')):
                        contract='MATCH' if str(item.get('contract_address')).lower()==p['contract'].lower() else 'CONFLICT'
                        if contract=='CONFLICT':
                            break
        out.append(dict(symbol=symbol,spot=p['spot'],cmc_id=p['cmc_id'],coingecko=p['coingecko'],
                        network=p['network'],contract=p['contract'],official=p['official'],
                        cmc=cm,gecko=cg,contract_check=contract,issuer_verified=False))
    return dict(checked_at=utc(time.time()),sources={k:{f:v.get(f) for f in ('url','http','received_at','outcome','sha256')}
                for k,v in records.items()},assets=out,quote='USDT',transfer_network_verified=False)


def assess(report):
    """Measure live coverage separately from issuer, producer and independent approval."""
    provenance=report.get('provenance',{})
    grades={}
    for key,source in provenance.items():
        if source.get('usage') not in ('identity','analysis'):
            grade='EXCLUDED'
        elif key in ('search_news','secondary','wire','backup_wire'):
            grade='LEAD'
        elif key.startswith(('meta_','bars_','book_','benchmark_','confirm_','ref_meta_')) or key in (
                'release','project_updates','fed','bls_cpi','calendar','fomc','xrp_ledger','bsc_block'):
            grade='DIRECT_PUBLIC'
        else:
            grade='SECONDARY_PUBLIC'
        grades[key]=grade
    impact={}
    facts=report.get('calculations',{})
    for d in report.get('domains',[]):
        name=d['domain']
        reasons=[]
        if name in ('technical','liquidity'):
            reasons.append('PRICE_OR_EXECUTION')
        if name=='fundamental' and report.get('profile',{}).get('unlocks'):
            reasons.append('SUPPLY_WATCH')
        if d.get('priority')=='immediate':
            reasons.append('TIME_SENSITIVE')
        if any(facts.get(k,{}).get('material_event') or facts.get(k,{}).get('within_horizon')
               for k in d['evidence_ids']):
            reasons.append('MATERIAL_EVENT')
        if not d['evidence_ids'] and name in ('news','macro'):
            reasons.append('EVENT_COVERAGE_UNKNOWN')
        impact[name]=dict(status=d['status'],evidence=d['evidence_ids'],
            importance='HIGH' if reasons else 'CONTEXT',reasons=reasons or ['HORIZON_DEPENDENT'],
            gap=d.get('impact'),unavailable=d.get('unavailable',{}))
    missing=[k for k,d in impact.items() if d['importance']=='HIGH' and d['status']!='ANALYZED']
    profile=report.get('profile',{})
    identity=dict(symbol=profile.get('symbol'),network=profile.get('network'),contract=profile.get('contract'),
                  cmc_id=profile.get('cmc_id'),coingecko=profile.get('coingecko'),
                  venues=report.get('identity',{}).get('venues',[]),
                  observed_via=report.get('identity',{}).get('evidence'),
                  contract_match=provenance.get('currency',{}).get('binding')=='CONTRACT_MATCH',
                  issuer_verified=False,transfer_network_verified=False)
    return dict(source_grades=grades,impact=impact,priority_review=missing,identity=identity,
                V1c='ISSUER_AND_TRANSFER_NETWORK_UNVERIFIED',
                V3b='REJECTED' if report.get('admission')=='REJECTED' else
                     'MATERIAL_REVIEW_REQUIRED' if missing or report.get('stage_errors') or report.get('conflicts')
                     else 'HOST_REVIEW_REQUIRED',
                V4c='INDEPENDENT_EVALUATION_PENDING',production_authorized=False)


# Frozen forward protocol. Approximate reading delay, then use full minute bars only.
# Evaluate one hypothetical unit, no order placement, no reuse of development data.
PROTOCOL='spot-forward-v1'
DELAY=180
COST=D('0.0015')  # 10 bps fee and 5 bps modeled adverse execution per leg


def window(recorded,signal):
    from math import ceil
    start=ceil((stamp(recorded)+DELAY)/60)*60
    end=int(stamp(signal['analysis_until'])//60)*60
    return start,end


def score(signal,bars):
    from tools.scenarios import first_touch
    entry=D(bars[0]['open'])
    last=D(bars[-1]['close'])
    hold=last/entry-1
    if signal['side']=='EXIT':
        # Value of selling an existing unit vs keeping it through the horizon.
        return dict(status='EXIT_COMPARISON',exit=str(entry),hold_pct=str(100*hold),
                    avoided_loss_pct=str(100*(-COST-hold)))
    stop,target=D(signal['stop']),D(signal['target'])
    if not stop<entry<target:
        return dict(status='OUTSIDE_PLAN',open=str(entry))
    hit,price,n,ambiguous=first_touch(bars,stop,target)
    if ambiguous:
        return dict(status='AMBIGUOUS',minute=n)
    paid=entry*(1+COST)
    net=(price*(1-COST)/paid-1)*100
    benchmark=(last*(1-COST)/paid-1)*100
    return dict(status='MEASURED',entry=str(entry),exit=str(price),minute=n,hit=hit,
                return_pct=str(net),hold_pct=str(benchmark),excess_pct=str(net-benchmark))


def forward_bars(asset,venue,start,end,now):
    from tools.market_data import Query,normalize
    from urllib.request import build_opener
    from tools.m05_public import NoRedirect
    provider=next(p for p in current.VENUES if p.name==venue)
    q=Query(asset,'USDT','1m',start,end,now)
    if end>now or not 0<q.count<=provider.limit or '1m' not in provider.intervals:
        raise ValueError('WINDOW_UNAVAILABLE')
    if venue=='okx':
        # OKX adapter returns the latest N bars. Include elapsed time after the horizon.
        from dataclasses import replace
        q=replace(q,end=now//60*60)
        if q.count>provider.limit:
            raise ValueError('OUTSIDE_LATEST_WINDOW')
    status,bars,_=normalize(provider.rows(q,build_opener(NoRedirect).open),q)
    if status!='OK':
        raise ValueError('INCOMPLETE_WINDOW')
    return bars[:(end-start)//60]


def metrics(rows):
    measured=[x for x in rows if x['status']=='MEASURED']
    exits=[D(x['avoided_loss_pct']) for x in rows if x['status']=='EXIT_COMPARISON']
    values=[D(x['return_pct']) for x in measured]
    wins=[v for v in values if v>0]
    losses=[v for v in values if v<0]
    def mean(xs):
        return str(sum(xs)/len(xs)) if xs else None
    # Drawdown only for chronological non-overlapping trades within a single market.
    equity=peak=D(1)
    worst=D(0)
    next_open=0
    count=0
    for x in sorted(measured,key=lambda r:r['start']):
        if x['start']<next_open:
            continue
        next_open=x['start']+60*x['minute']
        equity*=1+D(x['return_pct'])/100
        peak=max(peak,equity)
        worst=max(worst,100*(1-equity/peak))
        count+=1
    return dict(status_counts=dict(Counter(x['status'] for x in rows)),n=len(values),
                win_pct=str(D(100)*len(wins)/len(values)) if values else None,
                average_win_pct=mean(wins),average_loss_pct=mean(losses),expectancy_pct=mean(values),
                payoff_ratio=str(-D(mean(wins))/D(mean(losses))) if wins and losses else None,
                nonoverlap_drawdown_pct=str(worst) if count else None,nonoverlap_n=count,
                average_excess_pct=mean([D(x['excess_pct']) for x in measured]),
                average_avoided_loss_pct=mean(exits))


def evaluate(path, *, retrieve=False, now=None):
    now=int(time.time() if now is None else now)
    grouped=defaultdict(list)
    regimes=defaultdict(list)
    by_method=defaultdict(list)
    seen=set()
    counts=Counter()
    blocked=set()
    reports=[]
    for f in path.glob('CMISS-*.json.gz'):
        saved=recorder.read(f)
        if saved['split']=='evaluation' and saved.get('protocol')==PROTOCOL:
            reports.append((saved['recorded_at'],f,saved['analysis']))
    for recorded,f,r in sorted(reports,key=lambda item:(stamp(item[0]),item[1])):
        counts[r['scenario_status']]+=1
        for signal in r.get('signals',[]):
            sid=signal['signal_id']
            if sid in seen:
                counts['DUPLICATE']+=1
                continue
            seen.add(sid)
            venue=signal['venue']
            market=r['asset']+'/'+venue+'/'+r['interval']
            start,end=window(recorded,signal)
            target=path/('forward-'+sha256((PROTOCOL+sid).encode()).hexdigest()+'.json.gz')
            digest=sha256(f.read_bytes()).hexdigest()
            if target.exists():
                result=recorder.read(target)
                if result['analysis_sha256']!=digest or result['signal_id']!=sid:
                    raise ValueError('UNLINKED_RESULT')
            elif end<=start:
                result=dict(status='INSUFFICIENT_FOLLOWUP_WINDOW')
            elif end>now:
                result=dict(status='PENDING')
            elif not retrieve or venue in blocked:
                result=dict(status='UNMEASURED')
            else:
                try:
                    bars=forward_bars(r['asset'].split('-')[0],venue,start,end,now)
                    value=score(signal,bars)
                except (OSError,ValueError,TypeError,ArithmeticError,LookupError,StopIteration) as exc:
                    blocked.add(venue)
                    result=dict(status='UNAVAILABLE',error=type(exc).__name__)
                else:
                    result=dict(value,analysis_sha256=digest,signal_id=sid,start=start,end=end,
                                protocol=PROTOCOL,measured_at=utc(time.time()),bars=bars)
                    recorder.write(target,result)
            grouped[market].append(result)
            regime=r['calculations']['technical/'+venue].get('prior_regime','UNKNOWN')
            regimes[market+'/'+regime].append(result)
            method=r.get('personal_review',{}).get('method','legacy')
            by_method['/'.join((method,market,regime,signal['side']))].append(result)
    return dict(protocol=PROTOCOL,delay_seconds=DELAY,cost_bps_per_side=15,
                by_method_regime_side={k:metrics(v) for k,v in by_method.items()},
                reports=dict(counts),markets={k:metrics(v) for k,v in grouped.items()},
                regimes={k:metrics(v) for k,v in regimes.items()},independently_validated=False,
                production_authorized=False)


def main():
    import os
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['identities','capture','summary','settle'])
    parser.add_argument('--assets',nargs='+',choices=selected.REGISTRY,default=['BTC'])
    parser.add_argument('--interval',choices=current.INTERVALS,default='1h')
    parser.add_argument('--dir',default=os.getenv('CMISS_DATA_DIR','/workspace/.cmiss-data' if
                          recorder.ROOT.parent==Path('/workspace') else str(recorder.DEFAULT)))
    args=parser.parse_args()
    path=recorder.location(args.dir,'evaluation')
    if args.action=='identities':
        report=identities()
        recorder.write(path/f'identities-{time.time_ns()}.json',report)
    elif args.action=='capture':
        from tools import analyze
        previous={k:os.environ.get(k) for k in ('CMISS_DATA_DIR','CMISS_SPLIT')}
        os.environ.update(CMISS_DATA_DIR=str(path.parent),CMISS_SPLIT='evaluation')
        token=current.batch_limits.set(set())
        try:
            return analyze.run_requests(list(dict.fromkeys(args.assets)),dict(interval=args.interval),True)
        finally:
            current.batch_limits.reset(token)
            for k,v in previous.items():
                if v is None:
                    os.environ.pop(k,None)
                else:
                    os.environ[k]=v
    else:
        with recorder.lock(path,'forward'):
            report=evaluate(path,retrieve=args.action=='settle')
    print(recorder.encode(report).decode())


if __name__=='__main__':
    raise SystemExit(main())
