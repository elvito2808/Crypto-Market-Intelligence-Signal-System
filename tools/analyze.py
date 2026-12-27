"""On-demand public Spot diagnostics; offline inputs remain supported."""
import argparse
import os
import json
from uuid import uuid4
from tools import current, incremental, scenarios, btc_risk
from pathlib import Path

from tools import indicators, m05_sol_case
from tools.m04_contract import _time, build_conservative_plan
from tools.m05_domains import require
from tools.m05_public import utc
from tools.m05_synthesis import build_report
from tools.m06_intake import _admit, digest
from tools.market_data import INTERVALS, REGISTRY, Query, pair

DOCS = Path(__file__).resolve().parents[1] / 'docs'
SKILLS = ['skills/analysis-planning/SKILL.md', 'skills/domain-evidence/SKILL.md']
SAFE = dict(scenario_status='NO_SIGNAL', production_authorized=False)


def decode(raw):
    def unique(items):
        require(len(items) == len(dict(items)), 'DUPLICATE_KEY')
        return dict(items)

    def invalid(_):
        raise ValueError('NONFINITE')

    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def assessed(report):
    """Allowlist analytical fields. Never expose the envelope or replay hypothesis."""
    require(report['scenario_status'] == 'NO_SIGNAL' and
            report['production_authorized'] is False, 'UNSAFE_REPORT')
    out = {k: report[k] for k in ('request_id', 'as_of', 'horizon', 'source_coverage',
                                   'source_counts', 'conflicts', 'missing_data', 'limitations')}
    out['source_outcomes'] = [{k: row.get(k) for k in ('source_id', 'status', 'reason')}
                              for row in report['source_outcomes']]
    out['domains'] = []
    for row in report['domain_assessments']:
        item = {k: row[k] for k in ('domain', 'status', 'direction', 'rationale',
                                     'uncertainty', 'limitations', 'evidence_ids')}
        item['references'] = [{k: obs[k] for k in ('id', 'source_id', 'observed_at', 'available_at')}
                              for obs in row['observations']]
        out['domains'].append(item)
    return out


def archive():
    # Bind the previous analyst's words to precisely the replay they reviewed.
    report = m05_sol_case.replay_case()
    original = m05_sol_case.ROOT / 'report.json'
    notes = DOCS / 'm062-validation/agent-assessments.json'
    saved = original.read_bytes()
    require(digest(saved) ==
            'eafeeafc786d9b852c307f7a4f5e99076a2618cea43f1743fe8daa0acdc1c772'
            and report == decode(saved), 'ARCHIVE_DRIFT')
    raw = notes.read_bytes()
    require(digest(raw) == '232cba213b13e6aa7cadb4f8c15b5330e89d37910bd685496f00d23af164cfe9',
            'ASSESSMENT_DRIFT')
    result = assessed(report)
    for domain, source in zip(result['domains'], report['domain_assessments'], strict=True):
        if 'partial_facts' in source:
            domain['excluded_context'] = dict(facts=source['partial_facts'],
                                              sources=[r['name'] for r in source['candidate_sources']])
    return dict(mode='HISTORICAL_ONLY', admission='UNAUTHENTICATED_ARCHIVE',
                assessment_origin='Archived M062/1 R1, no new model invocation',
                assessment=json.loads(raw)['records']['R1'], capture_sha256=report['capture_pin'],
                **result)


def snapshot(asset, path, now):
    """Recalculate unsigned market_data 0.2. Only plan from complete eligible series."""
    raw = path.read_bytes()
    data = decode(raw)
    base, quote = asset.split('-')
    require(data['pair'] == asset and data['price_unit'] == quote+'/'+base
            and data['base_volume_unit'] == base, 'PAIR')
    cutoff = _time(data['as_of'])
    end = _time(data['window_end_exclusive'])
    step = INTERVALS[data['interval']]
    require(cutoff <= _time(now) and 0 <= (cutoff-end).total_seconds() < step, 'TIME')
    q = Query(base, quote, data['interval'], int(_time(data['window_start']).timestamp()),
              int(end.timestamp()), int(cutoff.timestamp()))
    require(1 <= q.count <= 300, 'WINDOW')
    providers = {p.name:p for p in REGISTRY}
    rows = data['sources']
    require({s['source_id'] for s in rows} == set(providers), 'REGISTRY')
    computed = indicators.calculate(data)
    observations, outcomes, metrics = [], [], {}
    for src, result in zip(rows, computed['sources'], strict=True):
        name = src['source_id']
        require(src['source_locator'] == providers[name].endpoint, 'LOCATOR')
        provider = providers[name]
        eligible = q.interval in provider.intervals and q.count <= provider.limit
        require(src.get('venue_symbol', provider.symbol(q)) == provider.symbol(q), 'SYMBOL')
        if src['attempted'] is False:
            require(src['status'] == 'SKIPPED' and src['reason'] == 'UNSUPPORTED_INTERVAL_OR_COUNT'
                    and not eligible,
                    'EXCLUSION')
            outcomes.append(dict(source_id=name, status='SKIPPED', reason=src['reason']))
            continue
        require(eligible and src['attempted'] is True, 'ATTEMPT')
        reason = None
        if result['status'] != 'OK':
            reason = src.get('reason') or 'INVALID_SERIES'
            require(isinstance(reason, str), 'REASON')
        elif not end <= _time(src['retrieved_at']) <= cutoff:
            reason = 'UNAVAILABLE_AT_CUTOFF'
        elif src['response_valid'] is not True or src['missing_intervals'] != [] or len(src['candles']) < 34:
            reason = 'INCOMPLETE_WINDOW'
        if reason:
            outcomes.append(dict(source_id=name, status='ERROR', reason=reason))
            continue
        require(src.get('reason') is None, 'INCONSISTENT_STATUS')
        ref = 'technical/'+name
        observations.append(dict(id=ref, domain='technical', source_id=name, status='OK',
                                 observed_at=data['window_end_exclusive'], closed=True,
                                 candles_count=len(src['candles']), available_at=src['retrieved_at']))
        metrics[ref] = dict(close=src['candles'][-1]['close'], available_at=src['retrieved_at'],
                            **{k:result['metrics'][k][-1] for k in
                               ('ema20','rsi14','macd_histogram','atr14','return_volatility20_pct')})
        outcomes.append(dict(source_id=name, status='OK', reason=None))
    attempted = [s['source_id'] for s in rows if s['attempted']]
    ok = [o['source_id'] for o in observations]
    coverage = dict(registered=list(providers), selected=attempted, attempted=attempted,
                    successful=ok, used_for_comparison=ok if len(ok)>1 else [],
                    failed=[s['source_id'] for s in outcomes if s['status']=='ERROR'],
                    excluded=[s['source_id'] for s in outcomes if s['status']=='SKIPPED'])
    for field in ('registered', 'attempted', 'selected', 'excluded'):
        require(data['coverage'][field] == coverage[field], 'COVERAGE')
    # A transport success may still be unusable. Never silently upgrade a failed feed.
    require(set(ok) <= set(data['coverage']['successful']) and
            not set(ok).intersection(data['coverage']['failed']), 'COVERAGE')
    request = dict(asset=asset, market='SPOT', interval=data['interval'], as_of=data['as_of'],
                   identity_status='SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION',
                   max_age_seconds=step, coverage=coverage, observations=observations,
                   source_outcomes=outcomes)
    plan = build_conservative_plan(request)
    draft = build_report(request, plan)
    return dict(mode='OFFLINE_TECHNICAL_ONLY', admission='UNAUTHENTICATED', request_id=digest(raw),
                as_of=data['as_of'], interval=data['interval'], horizon=plan['horizon'],
                window_end=data['window_end_exclusive'], price_unit=data['price_unit'],
                horizon_reason=plan['horizon_reason'], source_coverage=coverage,
                source_counts={k:len(v) for k,v in coverage.items()}, source_outcomes=outcomes,
                domains=plan['domains'], calculations=metrics, analysis_used_sources=None,
                identity_status=request['identity_status'],
                cross_venue_correlations=[c for c in computed['return_correlations']
                                          if c['a'] in ok and c['b'] in ok],
                assessment_origin='Pending host agent review', missing_data=draft['missing_data'])


def analyze(asset, *, market=None, bundle=None, trust=None, live=False, historical=False, interval='1h'):
    out = dict(asset=None, market='SPOT', skills=SKILLS, **SAFE)
    stage = "input"
    try:
        if (bundle is None) != (trust is None) or sum(map(bool,(live, historical, bundle, market))) > 1:
            return dict(out, admission='REJECTED', reason='INVALID_INPUT_COMBINATION')
        if not (market or bundle or historical):
            out.update(analysis_id='CMISS-'+uuid4().hex[:12],requested_at=utc())
            labels=current.selected.request_assets(asset)
            if len(labels)!=1:
                return dict(out, admission='REJECTED', reason='USE_BATCH_CLI')
            profile=current.selected.lookup(labels[0])
            if not profile:
                return dict(out,admission='REJECTED',reason='UNSUPPORTED_OWNER_ASSET_OR_PAIR',
                            supported=list(current.selected.REGISTRY))
            out['asset']=profile['spot']
            stage = 'market_collection'
            cache=None
            try:
                cache=incremental.Cache(profile['symbol'])
            except incremental.ERRORS as exc:
                out['cache_errors']={'setup':type(exc).__name__}
            token=incremental.active.set(cache)
            try:
                public=current.public(profile['symbol'], interval)
            finally:
                incremental.active.reset(token)
            if cache and cache.errors:
                out['cache_errors']=dict(cache.errors)
            stage = 'identity_validation'
            require(public.get('asset',out['asset'])==profile['spot'],'PAIR')
            out.update(public)
            out.update(SAFE)
            if out['admission']!='REJECTED':
                require(out['admission']=='UNAUTHENTICATED' and out['identity']['approved'] is False
                        and out['identity']['cmc_id']==profile['cmc_id'],'PUBLIC_ONLY')
                scenarios.decision(out,current.time.time())
                btc_risk.attach(out)
                try:
                    out['owner_summary']=current.briefing(out)
                except current.ERRORS as exc:
                    out.setdefault('stage_errors',{})['briefing']=type(exc).__name__
            from tools.m07 import assess
            out['evidence_review']=assess(out)
            from tools.personal import assessment
            from tools.context_review import reuse, alternatives
            out['alternative_evidence']=alternatives(out)
            out['cache_usage']=reuse(out.get('provenance',{}))
            out['personal_review']=assessment(out)
            if out.get('source_counts', {}).get('successful') == 1:
                out['coverage_warning'] = 'Single usable venue. No cross-venue confirmation.'
            return out
        symbol = out['asset'] = '-'.join(pair(asset))
        if bundle is not None:
            packet = decode(bundle.read_bytes())
            require(packet['request']['asset'] == symbol, 'PAIR')
            receipt, report = _admit(packet, decode((trust/'registry.json').read_bytes()), trust/'ledger', utc())
            if report is None:
                return dict(out, admission='REJECTED', reason='INTAKE_REJECTED')
            out.update(assessed(report), mode='OFFLINE_BOUND_PACKET', admission=receipt['status'],
                       producer=receipt['producer'], snapshot_digest=receipt['digest'],
                       evidence_review=dict(packet_status='AUTHENTICATED_PACKET_ONLY',receipt=receipt,
                                            independent_provisioning_verified=False),
                       assessment_origin='Producer context and deterministic replay, no model attestation',
                       horizon_reason=packet['plan']['horizon_reason'])
        elif market is not None:
            out.update(snapshot(symbol, market, utc()))
        elif symbol == m05_sol_case.PAIR:
            out.update(archive())
        else:
            return dict(out, admission='REJECTED', reason='NO_OFFLINE_EVIDENCE')
        if out['source_counts']['successful'] == 1:
            out['coverage_warning'] = 'Single usable venue. No cross-venue confirmation.'
        return out
    except (ValueError, TypeError, LookupError, ArithmeticError, AttributeError, OSError, RuntimeError) as exc:
        rejected=dict(asset=out['asset'], admission='REJECTED', reason='INVALID_REQUEST_OR_EVIDENCE', **SAFE)
        if 'analysis_id' in out:
            rejected.update(analysis_id=out['analysis_id'],requested_at=out['requested_at'],
                            stage_errors={stage:type(exc).__name__})
        return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--portfolio',type=Path,help='ارزیابی آفلاین وزن‌های خصوصی سبد')
    parser.add_argument('--btc-study',action='store_true',help='بازپخش و مقایسهٔ آفلاین برای یک آلت‌کوین')
    parser.add_argument('--screen', action='store_true', help='غربالگری توصیفی همهٔ ارزهای منتخب در کوکوین')
    parser.add_argument('asset', nargs='?', help='Spot USDT, e.g. BTC or «تحلیل: BTC, ETH»')
    parser.add_argument('--market', type=Path, help='offline market_data 0.2 JSON')
    parser.add_argument('--bundle', type=Path, help='M06 offline producer packet')
    parser.add_argument('--trust', type=Path, help='verifier-controlled registry and ledger directory')
    parser.add_argument('--archive', dest='historical', action='store_true', help='historical SOL only')
    parser.add_argument('--json', action='store_true', help='structured evidence for the host agent')
    parser.add_argument('--live', action='store_true', help='on-demand free public read-only candles')
    parser.add_argument('--interval', choices=INTERVALS, default='1h')
    parser.add_argument('--history-90d',action='store_true',help='بررسی حافظهٔ ساعتی ۱۹ ارز؛ دریافت فقط با --live')
    parser.add_argument('--track-btc',action='store_true',help='ذخیرهٔ محلی مطالعهٔ آفلاین BTC')
    options = vars(parser.parse_args())
    evidence = options.pop('json')
    study=options.pop('btc_study')
    weights=options.pop('portfolio')
    history=options.pop('history_90d')
    track=options.pop('track_btc')
    if history or track:
        if (study or weights or (track and (history or options['live'])) or options['interval']!='1h'
                or any(options[k] for k in ('market','bundle','trust','historical','screen','asset'))):
            parser.error('مسیر تاریخچه یا ثبت مطالعه را جدا اجرا کنید')
        from tools import market_history
        try:
            result=market_history.track() if track else market_history.refresh(options['live'])
        except current.ERRORS as exc:
            parser.error(type(exc).__name__)
        if evidence:
            print(json.dumps(result,indent=2))
        else:
            market_history.summary(result)
        return int(result['status'] in ('PARTIAL','INSUFFICIENT_DATA'))
    if study or weights:
        if (any(options[k] for k in ('market','bundle','trust','historical','live','screen'))
                or options['interval']!='1h' or (weights and (study or options['asset']))):
            parser.error('مسیرهای آفلاین سبد و ارزیابی باید جدا اجرا شوند')
        try:
            if study:
                from tools import btc_validation
                profile=current.selected.lookup(options['asset'] or '')
                if options['asset']=='ALL':
                    result=btc_validation.universe()
                elif not profile or profile['symbol']=='BTC':
                    parser.error('نام یک آلت‌کوین منتخب یا ALL لازم است')
                else:
                    result=btc_validation.validate(profile['symbol'])
            else:
                result=btc_risk.portfolio(weights)
        except current.ERRORS as exc:
            result=dict(status='INVALID_INPUT',reason=type(exc).__name__,production_authorized=False)
        if evidence:
            print(json.dumps(result,indent=2,ensure_ascii=False))
        elif result['status']=='INVALID_INPUT':
            print('ورودی یا دسترسی به دادهٔ خصوصی معتبر نیست')
        else:
            print(btc_validation.persian(result) if study else btc_risk.portfolio_text(result))
        return int(result['status'] in ('INVALID_INPUT','INSUFFICIENT_DATA'))
    if options.pop('screen'):
        if any(options[k] for k in ('market','bundle','trust','historical','asset','live')) or options['interval']!='1h':
            parser.error('غربالگری مستقل است و بازهٔ اصلی آن یک ساعت است')
        from tools import opportunities
        result = opportunities.run()
        print(json.dumps(result, indent=2, ensure_ascii=False) if evidence else opportunities.persian(result))
        return int(not result['ranking'] or result.get('journal',{}).get('status')=='NOT_RECORDED')
    if not options['asset']:
        parser.error('نام دارایی یا --screen لازم است')
    if any(options[k] for k in ('market','bundle','trust','historical')):
        result = analyze(**options)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(result['admission']=='REJECTED' or result.get('calculations') == {})
    try:
        labels = current.selected.request_assets(options.pop('asset'))
    except ValueError:
        parser.error('Use 1–20 comma-separated Spot assets, e.g. تحلیل: BTC, ETH')
    token = current.batch_limits.set(set())
    try:
        return run_requests(labels, options, evidence)
    finally:
        current.batch_limits.reset(token)


def run_requests(labels, options, evidence):
    results = []
    for label in labels:
        try:
            result = analyze(label, **options)
        except Exception as exc:
            # Final per-asset boundary. Never echo upstream text or discard sibling results.
            result = dict(admission='REJECTED', reason='ANALYSIS_FAILED', asset=None,
                          analysis_id='CMISS-'+uuid4().hex[:12],requested_at=utc(),
                          stage_errors={'analysis':type(exc).__name__}, **SAFE)
        result['requested_asset'] = label
        results.append(result)
    for result in results:
        if result.get('signals'):
            scenarios.decision(result,current.time.time())
            btc_risk.attach(result)
        record_if_enabled(result)
        if not evidence:
            if result.get('forward_plan',{}).get('status')=='FROZEN':
                import time
                deadline=result['forward_plan']['start']
                print('مهلت ثبت نظر مستقل به UTC',deadline,'| ثانیه باقی‌مانده',
                      max(0,int(indicators.stamp(deadline)-time.time())))
            if 'journal' in result:
                print('ثبت محلی — '+result['journal']['status'])
            try:
                print(current.persian(result))
            except current.ERRORS as exc:
                result.setdefault('stage_errors',{})['render']=type(exc).__name__
                print(json.dumps(result, indent=2, ensure_ascii=False))
    if evidence:
        print(json.dumps(results[0] if len(results)==1 else results, indent=2, ensure_ascii=False))
    return int(any(r['admission']=='REJECTED' or r.get('calculations') == {}
                   or r.get('journal',{}).get('status')=='NOT_RECORDED' for r in results))


def record_if_enabled(result):
    if os.getenv('CMISS_JOURNAL','1')!='0' and 'analysis_id' in result:
        from tools import recorder
        try:
            result['journal']=recorder.record(result,incremental.data_root(),
                                               os.getenv('CMISS_SPLIT','development'))
        except current.ERRORS as exc:
            result['journal']=dict(status='NOT_RECORDED',reason=type(exc).__name__)


if __name__ == '__main__':
    raise SystemExit(main())
