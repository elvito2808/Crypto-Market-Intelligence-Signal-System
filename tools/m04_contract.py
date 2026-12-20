"""M-04 offline planning contract and conservative reviewer; never fetches market data.

Checks an externally supplied plan against its input observation inventory. This is
NOT a replacement for a model, independent identity verification or M-05 signals.
"""
from datetime import datetime, timezone

DOMAINS = ('technical', 'fundamental', 'on_chain', 'derivatives',
           'liquidity', 'news', 'macro', 'regime')
STATES = ('SELECT', 'DEFER', 'NOT_APPLICABLE')
ALLOWED_DIRECTIONS = ('bullish', 'bearish', 'mixed', 'neutral', 'unknown')


def _time(s):
    if not isinstance(s, str) or not s.endswith('Z'):
        raise ValueError('UTC_TIMESTAMP_REQUIRED')
    try:
        parsed = datetime.fromisoformat(s[:-1] + '+00:00')
    except ValueError as exc:
        raise ValueError('UTC_TIMESTAMP_REQUIRED') from exc
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError('UTC_TIMESTAMP_REQUIRED')
    return parsed


def _coverage(c):
    if not isinstance(c, dict):
        raise ValueError('COVERAGE_REQUIRED')
    names = ('registered', 'selected', 'attempted', 'successful',
             'used_for_comparison', 'failed', 'excluded')
    result = {}
    for key in names:
        values = c.get(key)
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            raise ValueError('INVALID_COVERAGE')
        if len(values) != len(set(values)):
            raise ValueError('DUPLICATE_COVERAGE')
        result[key] = list(values)
    registered = set(result['registered'])
    selected, attempted = set(result['selected']), set(result['attempted'])
    success, failed, excluded = map(set, (result['successful'], result['failed'], result['excluded']))
    if (selected != attempted or not selected <= registered or
            success & failed or success | failed != attempted or
            excluded != registered - selected or
            not set(result['used_for_comparison']) <= success):
        raise ValueError('COVERAGE_INCONSISTENT')
    return result


def _outcomes(request, coverage):
    rows = request.get('source_outcomes')
    if not isinstance(rows, list) or len(rows) != len(coverage['registered']):
        raise ValueError('SOURCE_OUTCOMES_REQUIRED')
    found = set()
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError('INVALID_SOURCE_OUTCOME')
        name = item.get('source_id')
        if name in found or name not in coverage['registered']:
            raise ValueError('INVALID_SOURCE_OUTCOME')
        found.add(name)
        if name in coverage['successful']:
            if item.get('status') != 'OK' or item.get('reason') is not None:
                raise ValueError('INCONSISTENT_SOURCE_OUTCOME')
        elif name in coverage['failed']:
            if item.get('status') in (None, 'OK', 'SKIPPED') or not item.get('reason'):
                raise ValueError('INCONSISTENT_SOURCE_OUTCOME')
        elif name in coverage['excluded']:
            if item.get('status') != 'SKIPPED' or not item.get('reason'):
                raise ValueError('INCONSISTENT_SOURCE_OUTCOME')
        else:
            raise ValueError('INCONSISTENT_SOURCE_OUTCOME')
    return rows


def _inventory(request, coverage):
    if not isinstance(request.get('observations'), list):
        raise ValueError('OBSERVATIONS_REQUIRED')
    out = {}
    as_of = _time(request['as_of'])
    max_age = request.get('max_age_seconds', 86400)
    if type(max_age) is not int or not 0 < max_age <= 86400 * 30:
        raise ValueError('INVALID_AGE_WINDOW')
    for row in request['observations']:
        if not isinstance(row, dict):
            raise ValueError('INVALID_OBSERVATION')
        eid, domain, source = row.get('id'), row.get('domain'), row.get('source_id')
        if not isinstance(eid, str) or not eid or eid in out or domain not in DOMAINS:
            raise ValueError('INVALID_OBSERVATION')
        if not isinstance(source, str) or not source:
            raise ValueError('INVALID_OBSERVATION')
        observed = _time(row.get('observed_at'))
        if observed > as_of:
            raise ValueError('FUTURE_OBSERVATION')
        out[eid] = dict(row, _fresh=(as_of-observed).total_seconds() <= max_age)
    return out


def validate_plan(request, plan):
    """Return machine-readable violations. Missing data fail closed, never raise on plan faults."""
    if not isinstance(request, dict) or request.get('market') != 'SPOT':
        raise ValueError('SPOT_MARKET_REQUIRED')
    coverage = _coverage(request['coverage'])
    outcomes = _outcomes(request, coverage)
    inventory = _inventory(request, coverage)
    issues = []
    if not isinstance(plan, dict):
        return ['PLAN_NOT_OBJECT']
    if plan.get('asset') != request.get('asset') or plan.get('market') != 'SPOT':
        issues.append('ASSET_MARKET_MISMATCH')
    if plan.get('as_of') != request['as_of']:
        issues.append('AS_OF_MISMATCH')
    if plan.get('signal_status') != 'NO_SIGNAL':
        issues.append('M05_SIGNAL_NOT_AUTHORIZED')
    if plan.get('identity_status') != request.get('identity_status'):
        issues.append('IDENTITY_STATUS_MISMATCH')
    if plan.get('coverage') != coverage:
        issues.append('COVERAGE_MISMATCH')
    if plan.get('source_outcomes') != outcomes:
        issues.append('SOURCE_OUTCOMES_MISMATCH')
    if plan.get('analysis_used_sources') not in ([], None):
        issues.append('UNEXECUTED_ANALYSIS_CLAIMED')
    if plan.get('horizon') not in ('intraday', 'swing', 'longer_term', 'undetermined'):
        issues.append('INVALID_HORIZON')
    if not isinstance(plan.get('horizon_reason'), str) or not plan.get('horizon_reason').strip():
        issues.append('HORIZON_REASON_REQUIRED')
    if not isinstance(plan.get('identity_approved'), bool) or plan['identity_approved']:
        issues.append('INDEPENDENT_IDENTITY_NOT_PROVEN')
    sections = plan.get('domains')
    if not isinstance(sections, list) or len(sections) != len(DOMAINS):
        return issues + ['EIGHT_DOMAINS_REQUIRED']
    found = set()
    for entry in sections:
        if not isinstance(entry, dict):
            issues.append('INVALID_DOMAIN_ENTRY'); continue
        domain, state = entry.get('domain'), entry.get('state')
        if domain not in DOMAINS or domain in found or state not in STATES:
            issues.append('INVALID_DOMAIN_ENTRY'); continue
        found.add(domain)
        if not isinstance(entry.get('reason'), str) or not entry['reason'].strip():
            issues.append('DOMAIN_REASON_REQUIRED:'+domain)
        refs = entry.get('evidence_ids')
        if not isinstance(refs, list) or len(refs) != len(set(map(str, refs))):
            issues.append('INVALID_EVIDENCE_LIST:'+domain); continue
        for ref in refs:
            if not isinstance(ref, str):
                issues.append('INVALID_EVIDENCE_LIST:'+domain); continue
            row = inventory.get(ref)
            if row is None or row.get('domain') != domain:
                issues.append('EVIDENCE_UNSUPPORTED:'+domain); continue
            if row.get('source_id') not in coverage['successful']:
                issues.append('EVIDENCE_UNUSABLE_SOURCE:'+domain)
            if row.get('status') != 'OK':
                issues.append('EVIDENCE_NOT_OK:'+domain)
            if not row.get('_fresh'):
                issues.append('EVIDENCE_STALE:'+domain)
        if state == 'SELECT' and not refs:
            issues.append('SELECT_WITHOUT_EVIDENCE:'+domain)
        if state == 'SELECT' and domain == 'technical':
            if any(not inventory[r].get('closed', False) or
                   inventory[r].get('candles_count', 0) < 30
                   for r in refs if isinstance(r, str) and r in inventory):
                issues.append('TECHNICAL_WINDOW_INSUFFICIENT')
        if entry.get('direction', 'unknown') not in ALLOWED_DIRECTIONS:
            issues.append('INVALID_DIRECTION:'+domain)
        if entry.get('direction', 'unknown') != 'unknown':
            issues.append('UNCOMPUTED_DIRECTION_CLAIMED:'+domain)
    if found != set(DOMAINS):
        issues.append('EIGHT_DOMAINS_REQUIRED')
    return sorted(set(issues))


def build_conservative_plan(request):
    """Produce a safe pre-analysis domain selection from the explicit input inventory."""
    if not isinstance(request, dict) or request.get('market') != 'SPOT':
        raise ValueError('SPOT_MARKET_REQUIRED')
    coverage = _coverage(request['coverage'])
    outcomes = _outcomes(request, coverage)
    observations = _inventory(request, coverage)
    safe = {}
    for oid, row in observations.items():
        if (row.get('status') != 'OK' or not row.get('_fresh') or
                row.get('source_id') not in coverage['successful']):
            continue
        if row['domain'] == 'technical' and (not row.get('closed', False) or row.get('candles_count', 0) < 30):
            continue
        safe.setdefault(row['domain'], []).append(oid)
    interval = request.get('interval')
    horizon = ('intraday' if interval in ('1m', '3m', '5m', '15m', '30m', '1h') else
               'swing' if interval in ('2h', '4h', '6h', '8h', '12h', '1d') else
               'undetermined')
    return {
        'asset': request['asset'], 'market': 'SPOT', 'as_of': request['as_of'],
        'identity_status': request.get('identity_status'), 'identity_approved': False,
        'signal_status': 'NO_SIGNAL', 'horizon': horizon,
        'horizon_reason': 'Candidate from provided candle interval; no measured trading suitability or confirmed identity.',
        'coverage': coverage, 'source_outcomes': outcomes, 'analysis_used_sources': None,
        'domains': [
            {'domain': domain, 'state': 'SELECT' if safe.get(domain) else 'DEFER',
             'reason': ('Input observation available for planning; no indicator interpretation has run.'
                        if safe.get(domain) else 'No sufficiently validated, usable source evidence supplied.'),
             'evidence_ids': safe.get(domain, []), 'direction': 'unknown'}
            for domain in DOMAINS
        ]
    }
