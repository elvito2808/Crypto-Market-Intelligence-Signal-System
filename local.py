"""Portable owner workflow. With no arguments this script never contacts the network."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
from zoneinfo import ZoneInfoNotFoundError

from tools import contracts

ROOT = Path(__file__).resolve().parent


def check(directory):
    from tools import analyze, current, recorder, selected
    from tools.domain_sources import new_york_zone
    new_york_zone()
    if len(selected.REGISTRY) != 19 or any(
            selected.lookup(p['spot']) != p for p in selected.PROFILES):
        raise ValueError('ASSET_REGISTRY')
    if analyze.analyze('BTC/ETH').get('admission') != 'REJECTED':
        raise ValueError('QUOTE_FILTER')
    path = recorder.location(directory, 'evaluation')
    with tempfile.TemporaryDirectory(dir=path) as tmp:
        folder = Path(tmp)
        f = folder / 'check.json.gz'
        with recorder.lock(folder):
            recorder.write(f, {'check': 1})
            if recorder.read(f) != {'check': 1}:
                raise ValueError('READBACK')
    if len(current.VENUES) != 5:
        raise ValueError('VENUE_REGISTRY')


def compact(saved):
    """Allowlist structured observations only. Never copy a response, URL, article or environment."""
    r = saved['analysis']
    fields = ('analysis_id','asset','interval','admission','reason','scenario_status','as_of',
              'window_end','source_counts','conflicts','production_authorized')
    out = {k:r[k] for k in fields if k in r}
    out['recorded_at'] = saved['recorded_at']
    if 'forward_plan' in r:
        out['forward_plan']=r['forward_plan']
    out['review'] = {k:r['review'][k] for k in ('review_at','valid_until') if k in r.get('review',{})}
    out['stages_with_errors'] = sorted(r.get('stage_errors',{}))
    out['sources'] = {k:{f:v[f] for f in ('http','usage','received_at','status','binding','outcome','excluded','reason','retry_at','depth_status','book_stage','book_error','new_or_changed_items') if f in v}
                      for k,v in r.get('provenance',{}).items()}
    review = r.get('evidence_review',{})
    out['gaps'] = review.get('priority_review',[])
    out['domains'] = {d['domain']:{k:d[k] for k in ('status','observed_direction','evidence_ids') if k in d}
                      for d in r.get('domains',[])}
    out['observations'] = {}
    for ref, row in r.get('calculations',{}).items():
        fields = ('observed_at','available_at','close','previous','ema20','atr14','rsi14','macd_histogram',
                  'relative_volume','bid','ask','spread_bps','market_index','funding_fraction','r',
                  'benchmark','benchmark_return','change_pct','implied_supply_change_pct','fees_usd','tvl_usd','imbalance',
                  'material_event','circulating','change_bp','oi_change_pct')
        out['observations'][ref] = {k:row[k] for k in fields if k in row}
        if ref == 'on_chain/transfers' and row.get('precision_source') == 'EXPLORER_METADATA':
            out['observations'][ref].update({k:row[k] for k in (
                'sample_count', 'sample_volume', 'unit', 'chain_id', 'decimals', 'finality', 'precision_source')})
        if ref == 'fundamental/unlocks' and row.get('upcoming') and row.get('unit') == r['asset'].split('-')[0]:
            from tools.source_review import unlock_snapshot
            snapshot = unlock_snapshot(row)
            if snapshot:
                out['observations'][ref]['unlock'] = snapshot
        if 'articles' in row:
            out['observations'][ref]['article_count'] = len(row['articles'])
    out['signals'] = [{k:s[k] for k in ('signal_id','venue','side','entry','stop','target','exit',
                      'quote_at','review_at','analysis_until','scope','review_due','basis','existing_holding_only') if k in s} for s in r.get('signals',[])]
    out['source_grades']=review.get('source_grades',{})

    out['decision_reason']=r.get('signal_reason') or r.get('reason')
    out['supplemental_interval']=r.get('supplemental_interval')
    out['review']['constraints']=r.get('review',{}).get('constraints',[])
    out['venues']={}
    def pick(obj, keys):
        return {key:obj[key] for key in keys.split() if key in obj}
    personal=r.get('personal_review',{})
    out['personal_review']=pick(personal,'method preliminary requires_host_review minimum_net_reward_risk review_reasons') if personal else dict(method='legacy',requires_host_review=True)
    out['personal_review']['domains']={k:pick(v,'direction basis importance')
                                      for k,v in personal.get('domains',{}).items()}
    cost=r.get('calculations',{}).get('liquidity/kucoin',{}).get('owner_cost',{})
    if r.get('btc_risk',{}).get('scope')=='REVIEW_ONLY':
        out['btc_risk']=r['btc_risk']
    btc = r.get('btc_context',{})
    if 'frames' in btc:
        summary = pick(btc,'version scope venue benchmark as_of dependency regime')
        summary['frames'] = list(btc['frames'].values())
        summary['windows'] = btc['windows']
        if btc.get('response'):
            summary['response'] = btc['response']
        out['btc_context'] = summary
    if 'regime_windows' in r:
        out['regime_windows'] = []
        for row in r['regime_windows']:
            summary = pick(row, 'venue benchmark status delta_r')
            for key in ('full', 'recent', 'previous'):
                if key in row:
                    summary[key] = pick(row[key], 'start end pairs expected r status')
            out['regime_windows'].append(summary)
    if 'source_review' in r:
        notes = r['source_review']
        out['source_review'] = pick(notes, 'asset cmc_id scope truncated')
        out['source_review']['notes'] = [
            pick(n, 'ref published updated retrieved_at status topics supply_check event_at '
                    'amount unit duplicate_of') for n in notes['notes']]
    out['kucoin_cost']=pick(cost,'status buy_fee_usdt sell_fee_usdt roundtrip_usdt break_even_move_pct spread_usdt buy_slippage_pct sell_slippage_pct')
    if cost.get('reason') in ('INVALID_RULES','INVALID_INCREMENT','INVALID_LEVEL','INSUFFICIENT_ASK_DEPTH',
                              'BASE_LIMIT','INSUFFICIENT_BID_DEPTH','DEPTH','BUDGET','QUOTE_LIMIT','INVALID_OR_MISSING_RULES'):
        out['kucoin_cost']['reason']=cost['reason']
    if r.get('alternative_evidence'):
        out['alternative_evidence']={k:pick(v,'reference field observed_at scope')
                                     for k,v in r['alternative_evidence'].items()}
    if 'cache_usage' in r:
        out['cache_usage']=pick(r['cache_usage'],'reused_bars fetched_bars full_windows snapshots avoided_calls_lower_bound revalidated rate_limited access_deferred')
        out['cache_windows']={key:pick(v['cache'],'reused fetched requested_from prior_received_at')
                              for key,v in r.get('provenance',{}).items() if v.get('cache')}
    if 'comparison' in r:
        out['comparison']=pick(r['comparison'],'status unreadable_records analysis_id as_of elapsed_seconds previous_status previous_method '
                                              'previous_setup current_setup prior_trigger close_change_pct ask_change_pct '
                                              'previous_blocker current_blocker previous_decision current_decision')
        if 'indicators' in r['comparison']:
            out['comparison']['indicators']={
                k:pick(v,'previous current') for k,v in r['comparison']['indicators'].items()
                if k in ('rsi14','relative_volume','ema20','imbalance','spread_bps','funding_fraction')}
    if 'quotes' in personal:
        view=out['personal_review']
        view.update(pick(personal,'confidence confidence_limits supply_floor_pct'))
        view['news']=pick(personal['news'],'market_sentiment coverage feeds no_recent_match unavailable material asset_direction confidence_effect')
        view['quotes']=pick(personal['quotes'],'status primary')
        view['quotes']['comparisons']={k:pick(q,'skew_seconds gap_bps threshold_bps status')
                                      for k,q in personal['quotes'].get('comparisons',{}).items()}
    case_fields=('assumed_fee_bps_each spread_factor impact_factor flat_roundtrip_bps '
                 'net_gain_pct net_loss_pct net_reward_risk break_even_fraction costs_erase_gain')
    for venue,v in r.get('diagnostics',{}).get('venues',{}).items():
        dest=out['venues'][venue]=pick(v,'state reason risks expires_at signal_blocker signal_error error candidate_side buy_check exit_missing exit_check setup')
        if 'pullback' in v:
            dest['pullback']=pick(v['pullback'],'level closed_since status distance_atr retreat_atr')
        risk=v.get('risk',{})
        dest['cost_cases']=[pick(case,case_fields) for case in risk.get('cases',[])]
        dest['entry_case']=pick(v.get('entry_case',{}),case_fields)
        dest['events']=[]
        for raw in v.get('events',[]):
            if not raw.get('material'):
                continue
            event=pick(raw,'ref kind topics material impact published updated time_basis relevance '
                           'age_seconds recent corroborated comparison prior_move_pct next_full_bar_pct')
            if raw.get('times'):
                event['scheduled_at']=[t for t,_ in raw['times']]
            dest['events'].append(event)
    for d in r.get('domains',[]):
        out['domains'][d['domain']]['unavailable']=d.get('unavailable',{})
    return out


def export(path, destination, performance=None, *, retrieve=False):
    from tools import recorder, m07
    samples = []
    for file in path.glob('CMISS-*.json.gz'):
        saved = recorder.read(file)
        if saved.get('protocol') == m07.PROTOCOL and saved['split']=='evaluation':
            samples.append(compact(saved))
    from tools import forward_log, forward_chart
    results,charts=forward_log.collect(path,samples,retrieve)
    payload = dict(schema_version=contracts.VERSION, protocol=m07.PROTOCOL, independent_proof=False,forward_summary=results,
                   samples=sorted(samples,key=lambda item:item['recorded_at']),
                   performance=performance if performance is not None else m07.evaluate(path))
    contracts.validate_share(payload)
    recorder.write(destination,payload)
    print('Share after review:', destination.name, '| samples:', len(samples))
    if charts:
        chart=destination.with_suffix('.html')
        forward_chart.write(chart,charts)
        print('Local chart:',chart.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',default='check',choices=['check','sample','followup','export','review','late-note','validate'])
    parser.add_argument('--file',type=Path,help='Offline review or share JSON')
    parser.add_argument('--keys',action='store_true',help='Privately prompt for optional free data API keys for one sample')
    parser.add_argument('--assets',nargs='+',default=['BTC'])
    parser.add_argument('--interval',default='1h')
    args=parser.parse_args()
    if sys.version_info < (3,12):
        print('Please select Python 3.12 or later in VS Code.')
        return 2
    if args.action == 'validate':
        if not args.file:
            parser.error('validate requires --file CMISS-share.json')
        from tools.analyze import decode
        try:
            payload = decode(args.file.read_text(encoding='utf-8-sig'))
            version = contracts.validate_share(payload, allow_legacy=True)
        except contracts.ContractError as exc:
            parser.error(str(exc))
        except (ValueError, RecursionError):
            parser.error('Invalid share JSON')
        print('OFFLINE SHARE STRUCTURE OK |', version)
        return 0
    from tools import analyze, current, m07, recorder, selected
    directory=os.getenv('CMISS_DATA_DIR') or recorder.DEFAULT
    try:
        check(directory)
    except ZoneInfoNotFoundError:
        print('Missing time zones. Run: python -m pip install tzdata')
        return 2
    if args.action=='check':
        print('OFFLINE CHECK PASSED | 19 assets | USDT | 5 venue adapters | private storage OK')
        return 0
    path=recorder.location(directory,'evaluation')
    totals=None
    if args.action in ('review','late-note'):
        from tools.forward_log import register
        if not args.file:
            parser.error('review requires --file review.json')
        with recorder.lock(path,'forward'):
            try:
                register(path,args.file,late_note=args.action=='late-note')
                if args.action=='late-note':
                    print('LATE_NOTE_ONLY')
                    return 0
            except FileNotFoundError:
                parser.error('REVIEW_FILE_OR_EVALUATION_ID_NOT_FOUND')
            except FileExistsError:
                parser.error('Review already recorded. Original kept.')
            except contracts.ContractError as exc:
                parser.error(str(exc))
            except ValueError as exc:
                code=str(exc).split(' ',1)[0]
                if code in ('NO_PLAN','ID','FORECAST','REVIEW_VALUES','UNSUPPORTED_ACTION','REVIEW_CLOSED','CLOCK_BEFORE_RECORD','STILL_OPEN'):
                    parser.error('Review rejected: '+str(exc))
                parser.error('Invalid or late review. Check analysis ID, fields and start UTC.')
    elif args.action=='sample':
        assets=list(dict.fromkeys(asset.upper() for asset in args.assets))
        if not set(assets)<=selected.REGISTRY.keys() or args.interval not in current.INTERVALS:
            parser.error('Use supported tickers and intervals, e.g. --assets BTC ETH --interval 1h')
        if args.keys:
            from getpass import getpass
            from tools.providers import AUTH, api_keys
            if not sys.stdin.isatty():
                parser.error('Use an interactive terminal for optional keys.')
            for name in sorted({v[0] for v in AUTH.values()}):
                if not api_keys.get(name):
                    key=getpass(name+' (Enter to skip): ').strip()
                    if key:
                        os.environ[name]=key
        os.environ.update(CMISS_DATA_DIR=str(path.parent),CMISS_SPLIT='evaluation')
        token=current.batch_limits.set(set())
        try:
            for asset in assets:
                result=analyze.analyze(asset,interval=args.interval)
                recorder.record(result,directory,'evaluation')
                plan=result['forward_plan']
                print('Forward:',plan['status'],result['analysis_id'])
                if plan.get('start'):
                    from tools.indicators import stamp
                    print('Review before',plan['start'],'| Seconds left',max(0,int(stamp(plan['start'])-time.time())),
                          '| Full followup after',plan['end'])
                print(asset,result['admission'],result['scenario_status'],result.get('personal_review',{}).get('preliminary','INSUFFICIENT_DATA'))
        finally:
            current.batch_limits.reset(token)
    elif args.action=='followup':
        with recorder.lock(path,'forward'):
            totals=m07.evaluate(path,retrieve=True)
            export(path,ROOT/f'CMISS-share-{time.time_ns()}.json',totals,retrieve=True)
        from tools import market_history
        try:
            print('BTC checkpoint',market_history.track()['checkpoint'])
        except (OSError,ValueError,TypeError,LookupError,ArithmeticError,EOFError) as exc:
            print('BTC_CHECKPOINT_FAILED',type(exc).__name__)
            return 1
        return 0
    export(path,ROOT/f'CMISS-share-{time.time_ns()}.json',totals)
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except contracts.ContractError as exc:
        print("Invalid structure:", exc)
        raise SystemExit(1)
    except (OSError,ValueError,TypeError,LookupError,ArithmeticError,RuntimeError) as exc:
        print('Local check or export failed:',type(exc).__name__)
        raise SystemExit(1)
