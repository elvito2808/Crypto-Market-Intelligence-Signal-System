"""Offline M-05 provenance-aware assessment synthesis; no market access or orders.

External identity attestation cannot be inferred from user-supplied plan fields.
The optional identity_verifier is a trusted integration boundary, not a shortcut.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re

from tools.m04_contract import DOMAINS, ALLOWED_DIRECTIONS, _time
from tools.m05_synthesis import build_report


def _decimal(value):
    if not isinstance(value, str):
        raise ValueError('DECIMAL_STRING_REQUIRED')
    if not re.fullmatch(r'[0-9]{1,20}(?:[.][0-9]{1,40})?(?:[eE][+-]?[0-9]{1,2})?', value):
        raise ValueError('INVALID_PRICE')
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('INVALID_PRICE') from exc
    if not result.is_finite() or result <= 0 or result.as_tuple().exponent < -40 or result.adjusted() > 19:
        raise ValueError('INVALID_PRICE')
    return result


def build_assessed_report(request: dict, plan: dict, assessments: list[dict], *,
                          identity_attestation: dict | None = None,
                          identity_verifier=None, scenario_verifier=None,
                          scenario: dict | None = None,
                          reference_venue: str | None = None,
                          evaluation_as_of: str | None = None) -> dict:
    """Validate performed assessments, then produce NO_SIGNAL or a gated Spot scenario.

    Directions and scenario are externally calculated/interpreted assertions; this
    function checks their lineage, not their predictive correctness. Only a trusted
    verifier supplied by the calling runtime can attest canonical identity.
    """
    report = build_report(request, plan, reference_venue=reference_venue)
    evaluated = _time(evaluation_as_of) if evaluation_as_of is not None else datetime.now(timezone.utc)
    report['evaluated_at'] = evaluated.isoformat().replace('+00:00', 'Z')
    if not isinstance(assessments, list) or len(assessments) != len(DOMAINS):
        raise ValueError('EIGHT_ASSESSMENTS_REQUIRED')
    inventory = {row['id']: row for row in request['observations']}
    selection = {row['domain']: row for row in plan['domains']}
    used = set()
    accepted = []
    seen = set()
    blockers = list(report['missing_data'])
    blockers.remove('DOMAIN_ASSESSMENTS_NOT_EXECUTED')
    for item in assessments:
        if not isinstance(item, dict) or item.get('domain') not in DOMAINS or item['domain'] in seen:
            raise ValueError('INVALID_DOMAIN_ASSESSMENT')
        domain = item['domain']
        seen.add(domain)
        state = item.get('status')
        direction = item.get('direction')
        applicability = item.get('applicability')
        relevance = item.get('relevance')
        refs = item.get('evidence_ids')
        rationale = item.get('rationale')
        limits = item.get('limitations')
        source_directions = item.get('source_directions')
        uncertainty = item.get('uncertainty')
        if (state not in ('ASSESSED', 'NOT_EXECUTED', 'INSUFFICIENT') or
                direction not in ALLOWED_DIRECTIONS or applicability not in ('applicable', 'not_applicable', 'unknown') or
                relevance not in ('high', 'medium', 'low', 'unknown') or
                not isinstance(refs, list) or len(refs) != len(set(map(str, refs))) or
                not isinstance(limits, list) or not all(isinstance(s, str) and s.strip() for s in limits) or
                not isinstance(rationale, str) or not rationale.strip() or
                uncertainty not in ('low', 'moderate', 'high', 'unknown') or
                not isinstance(source_directions, dict)):
            raise ValueError('INVALID_DOMAIN_ASSESSMENT')
        if any(not isinstance(ref, str) or ref not in selection[domain]['evidence_ids'] for ref in refs):
            raise ValueError('UNSELECTED_ASSESSMENT_EVIDENCE')
        if state != 'ASSESSED' and (direction != 'unknown' or refs or source_directions):
            raise ValueError('UNEXECUTED_ASSESSMENT_CLAIM')
        if state == 'ASSESSED':
            if selection[domain]['state'] != 'SELECT' or not refs or applicability != 'applicable':
                raise ValueError('UNSUPPORTED_ASSESSMENT')
            if direction == 'unknown':
                blockers.append('UNKNOWN_DIRECTION:'+domain)
            if set(source_directions) != set(refs) or any(v not in ALLOWED_DIRECTIONS for v in source_directions.values()):
                raise ValueError('SOURCE_DIRECTION_EVIDENCE_MISMATCH')
            views = set(source_directions.values())
            if set(refs) != set(selection[domain]['evidence_ids']):
                blockers.append('PARTIAL_COVERAGE:'+domain)
            if relevance in ('unknown', 'low') or views != {direction} or direction == 'mixed':
                blockers.append('UNRESOLVED_ASSESSMENT:'+domain)
            if len(views) > 1:
                report['conflicts'].append('SOURCE_DISAGREEMENT:'+domain)
            if 'bullish' in views and 'bearish' in views:
                blockers.append('UNRESOLVED_SOURCE_CONFLICT:'+domain)
            if uncertainty in ('high', 'unknown'):
                blockers.append('HIGH_ASSESSMENT_UNCERTAINTY:'+domain)
            for ref in refs:
                row = inventory[ref]
                if (row['domain'] != domain or row['status'] != 'OK' or
                        row['source_id'] not in report['source_coverage']['successful'] or
                        not isinstance(row.get('source_locator'), str) or not row['source_locator'].strip() or
                        row.get('quality_flags', []) not in ([], None) or
                        (row.get('available_at') is not None and
                         _time(row['available_at']) > _time(request['as_of'])) or
                        (_time(request['as_of'])-_time(row['observed_at'])).total_seconds() > request.get('max_age_seconds', 86400)):
                    raise ValueError('INVALID_ASSESSMENT_LINEAGE')
                observed = _time(row['observed_at'])
                if evaluated < _time(request['as_of']) or (evaluated-observed).total_seconds() > request.get('max_age_seconds', 86400):
                    blockers.append('STALE_OR_FUTURE:'+ref)
                if row.get('available_at') and _time(row['available_at']) < observed:
                    raise ValueError('INVALID_ASSESSMENT_LINEAGE')
                used.add(row['source_id'])
        elif selection[domain]['state'] == 'SELECT':
            blockers.append('DOMAIN_NOT_ASSESSED:'+domain)
        accepted.append({key: item[key] for key in ('domain','status','direction','applicability','relevance','evidence_ids','rationale','limitations','source_directions','uncertainty')})
    if seen != set(DOMAINS):
        raise ValueError('EIGHT_ASSESSMENTS_REQUIRED')
    report['production_authorized'] = False
    report['schema_version'] = 'm05-assessed-v0.2'
    report['domain_assessments'] = sorted(accepted, key=lambda a: DOMAINS.index(a['domain']))
    report['analysis_used_sources'] = sorted(used)
    report['source_coverage'] = dict(report['source_coverage'], analysis_used_sources=sorted(used))
    # Corroboration is source-count based, never inferred from two rows of one venue.
    report['evidence_quality'] = {'distinct_used_sources': len(used),
                                  'single_source': len(used) == 1,
                                  'identity_attested': False}
    active = [a for a in accepted if a['status'] == 'ASSESSED' and a['direction'] != 'unknown']
    directions = {a['direction'] for a in active if a['direction'] != 'neutral'}
    if 'bullish' in directions and 'bearish' in directions:
        report['conflicts'].append('OPPOSING_DOMAIN_DIRECTIONS')
        blockers.append('UNRESOLVED_DIRECTION_CONFLICT')
    if not used:
        blockers.append('NO_ANALYSIS_SOURCE')
    if len(used) == 1:
        report['limitations'].append('Single-source analysis; no independent venue corroboration. Other selected sources were attempted.')
    if evaluated > _time(request['as_of']) + timedelta(seconds=request.get('max_age_seconds', 86400)):
        blockers.append('REPORT_EVIDENCE_EXPIRED_AT_EVALUATION')
    # No self-asserted identity approval. A verifier is responsible for authenticating
    # provenance and venue binding, not merely checking an attestation's shape.
    verified = False
    if identity_attestation is not None and callable(identity_verifier):
        try:
            verified = identity_verifier(request, identity_attestation) is True
        except Exception:
            verified = False
    if verified:
        blockers = [b for b in blockers if b != 'CANONICAL_IDENTITY_NOT_VERIFIED']
        report['evidence_quality']['identity_attested'] = True
    if scenario is None:
        blockers.append('CONDITIONAL_SCENARIO_NOT_SUPPLIED')
    elif not isinstance(scenario, dict):
        raise ValueError('INVALID_SCENARIO')
    else:
        # Validated scenario must be backed by selected, actually assessed Spot evidence.
        needed = ('direction','entry_condition','invalidation','trigger_price','stop','target','fee_pct','slippage_pct','expiry','evidence_ids')
        if any(k not in scenario for k in needed):
            raise ValueError('INVALID_SCENARIO')
        if (scenario['direction'] != 'BUY' or
                not isinstance(scenario['entry_condition'], str) or not scenario['entry_condition'].strip() or
                not isinstance(scenario['invalidation'], str) or not scenario['invalidation'].strip() or
                not isinstance(scenario['evidence_ids'], list) or not scenario['evidence_ids']):
            raise ValueError('INVALID_SCENARIO')
        backing = {ref for a in active for ref in a['evidence_ids']}
        if any(not isinstance(ref, str) or ref not in backing for ref in scenario['evidence_ids']):
            raise ValueError('UNSUPPORTED_SCENARIO_EVIDENCE')
        trigger, stop, target = (_decimal(scenario[k]) for k in ('trigger_price', 'stop', 'target'))
        fee, slippage = _decimal(scenario['fee_pct']), _decimal(scenario['slippage_pct'])
        # Expiry must be later than as_of, not a date already elapsed.
        if not (max(_time(request['as_of']), evaluated) < _time(scenario['expiry']) <= _time(request['as_of']) + timedelta(days=7)):
            raise ValueError('EXPIRED_SCENARIO')
        technical = next(a for a in accepted if a['domain'] == 'technical')
        liquidity = next(a for a in accepted if a['domain'] == 'liquidity')
        if technical['direction'] != 'bullish' or liquidity['status'] != 'ASSESSED':
            blockers.append('SPOT_ENTRY_EVIDENCE_INSUFFICIENT')
        for assessment in (technical, liquidity):
            if not any(inventory[r]['source_id'] == reference_venue for r in
                       set(assessment['evidence_ids']).intersection(scenario['evidence_ids'])):
                blockers.append('REFERENCE_EVIDENCE_MISSING')
        if len(set(scenario['evidence_ids'])) != len(scenario['evidence_ids']):
            raise ValueError('INVALID_SCENARIO')
        if reference_venue is None or reference_venue not in used:
            blockers.append('REFERENCE_VENUE_NOT_VERIFIED')
        # Data-driven price entry must be independently checked by execution-side
        # market validator; this contract does not claim actionable execution.
        if not (stop < trigger < target):
            raise ValueError('INVALID_STOP_TARGET_ORDER')
        spread = _decimal(scenario['spread']) if 'spread' in scenario else Decimal(0)
        if target-trigger <= spread + (target+trigger)*(fee+slippage)/100:
            blockers.append('COST_EXCEEDS_GROSS_REWARD')
        # The contract cannot derive scenario prices or venue fee/slippage from
        # planning observations. An independently supplied runtime validator must
        # bind every level, cost and tradability claim to verified data.
        scenario_valid = False
        if callable(scenario_verifier):
            try:
                scenario_valid = scenario_verifier(request, plan, accepted, scenario, reference_venue) is True
            except Exception:
                scenario_valid = False
        if not scenario_valid:
            blockers.append('SCENARIO_MARKET_PROVENANCE_NOT_VERIFIED')
    report['missing_data'] = sorted(set(blockers))
    if not blockers:
        report.update(scenario_status='CONDITIONAL', entry_condition=scenario['entry_condition'],
                      invalidation=scenario['invalidation'], stop=scenario['stop'],
                      targets=[scenario['target']], expiry=scenario['expiry'],
                      risk_assumptions={'trigger_price': scenario['trigger_price'], 'fee_pct': scenario['fee_pct'],
                                        'slippage_pct': scenario['slippage_pct'],
                                        'execution': 'NOT_AUTHORIZED_OR_VERIFIED'},
                      limitations=report['limitations'] + ['Offline conditional hypothesis; not an executable order or independently verified market forecast.'])
    return report
