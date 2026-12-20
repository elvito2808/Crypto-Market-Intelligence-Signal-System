"""Offline authenticated evidence replay. Trust keys are runtime configuration, never input.
HMAC authenticates an authorized evidence producer, not the truth of market claims.
No network, orders or production key provisioning.
"""
import hashlib
import hmac
import json
from datetime import timedelta
from tools.m04_contract import DOMAINS, _time, validate_plan
from tools.m05_assessments import build_assessed_report
from decimal import Context, localcontext
from threading import Lock
from pathlib import Path
from tools.market_data import INTERVALS
from tools.identity import validate_identity, verify_instrument_metadata
from tools.m05_domains import book_metrics, context, hypothesis, require, technical, text, verify_economics


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _run(request, plan, envelope, *, trusted_keys, evaluation_as_of, reference_venue,
         registry=None, ledger=None, exclusions=None, context_sources=None):
    """Only authenticated, request-bound snapshots enter the deterministic adapter."""
    if validate_plan(request, plan):
        raise ValueError('M04_PLAN_REJECTED')
    payload = envelope.get('payload', {})
    key = trusted_keys.get(envelope.get('key_id'))
    if not isinstance(key, bytes) or len(key) < 32 or not hmac.compare_digest(
            hmac.new(key, canonical(payload), hashlib.sha256).hexdigest(),
            str(envelope.get('mac', ''))):
        raise ValueError('UNAUTHENTICATED_SNAPSHOT')
    now = _time(evaluation_as_of)
    as_of = _time(request['as_of'])
    if now < as_of or payload.get('request_digest') != hashlib.sha256(canonical(request)).hexdigest():
        raise ValueError('SNAPSHOT_REQUEST_MISMATCH')
    if not as_of <= _time(payload['expires_at']) or now >= _time(payload['expires_at']):
        raise ValueError('SNAPSHOT_EXPIRED')
    identity = payload['identity']
    if (identity.get('asset') != request['asset'] or identity.get('market') != 'SPOT'
            or not identity.get('canonical_id') or identity.get('venue') != reference_venue
            or identity.get('tradable') is not True):
        raise ValueError('IDENTITY_BINDING_MISMATCH')
    observations = {r['id']: r for r in request['observations']}
    data = payload['market_data']
    if (data['pair'] != request['asset'] or data['as_of'] != request['as_of']
            or data['interval'] != request['interval'] or data['market'] != 'spot'):
        raise ValueError('MARKET_BINDING_MISMATCH')
    require(payload['producer'] == envelope['key_id'] and text(payload['producer'])
            and payload['plan_digest'] == hashlib.sha256(canonical(plan)).hexdigest()
            and text(request['request_id']), 'PRODUCER_OR_PLAN_MISMATCH')
    require(plan['horizon'] in ('intraday', 'swing'), 'UNKNOWN_HORIZON')
    venues = set(request['coverage']['successful'])
    require(reference_venue in venues, 'REFERENCE_VENUE_UNAVAILABLE')
    require(request['identity_status'] == 'REQUIRE_EXTERNAL_VERIFICATION'
            and request.get('reference_venue', reference_venue) == reference_venue,
            'REQUEST_IDENTITY_MISMATCH')
    proof = registry[request['asset']]
    require(canonical(identity) == canonical(proof) and text(proof['network'])
            and text(proof['contract']) and identity['canonical_id'] == proof['canonical_asset_id'],
            'UNTRUSTED_IDENTITY')
    base, quote = request['asset'].split('-')
    bindings = validate_identity(base, quote, proof)['venues']
    expiry = _time(payload['expires_at'])
    age = request.get('max_age_seconds', 86400)
    step = INTERVALS[request['interval']]
    require(plan['horizon'] == ('intraday' if step <= 3600 else 'swing'), 'HORIZON_MISMATCH')
    require(expiry <= as_of + timedelta(seconds=step), 'EXPIRY_OUT_OF_RANGE')
    for venue in venues:
        metadata = proof['metadata'][venue]
        require(_time(metadata['retrieved_at']) <= as_of and
                metadata['source_url'] == bindings[venue]['evidence_locator'], 'METADATA_LINEAGE')
        verify_instrument_metadata(venue, bindings[venue], base, quote, metadata,
                                   as_of=expiry.timestamp(), max_age_seconds=min(age, 86400))

    # Applicability is an explicit runtime decision bound to this exact plan.
    # Neither a missing row nor a producer-provided explanation grants an exclusion.
    exempt = {}
    for entry in plan['domains']:
        domain = entry['domain']
        if entry['state'] == 'NOT_APPLICABLE':
            require(domain not in ('technical', 'liquidity') and not entry['evidence_ids']
                    and exclusions is not None
                    and exclusions.get((payload['request_digest'], payload['plan_digest'], domain)) == entry['reason'],
                    'UNAPPROVED_EXCLUSION')
            exempt[domain] = entry['reason']
    grouped = {d: [] for d in DOMAINS}
    selected = {ref for d in plan['domains'] if d['state'] == 'SELECT' for ref in d['evidence_ids']}
    require(selected == set(observations), 'UNASSESSED_INVENTORY')
    for obs in observations.values():
        source = obs['source_id']
        domain = obs['domain']
        ttl = request['freshness_seconds'][domain]
        require(type(ttl) is int and 0 < ttl <= age and
                _time(obs['observed_at']) <= _time(obs['available_at'])
                <= _time(obs['retrieved_at']) <= as_of and
                expiry <= _time(obs['observed_at']) + timedelta(seconds=ttl), 'EVIDENCE_TIME')
        require(obs['quality_flags'] == [] and text(obs['source_locator'])
                and obs['asset'] == request['asset'] and obs['market'] == 'SPOT'
                and obs['canonical_asset_id'] == proof['canonical_asset_id']
                and obs['instrument'] == bindings[source]['venue_symbol']
                and obs['horizon'] == plan['horizon']
                and obs['unit'] == (quote+'/'+base if domain in ('technical','liquidity') else 'context')
                and obs['applicability'] == 'applicable' and obs['relevance'] in ('high', 'medium')
                and obs['unresolved_conflicts'] == []
                and obs['interval'] == request['interval'], 'OBSERVATION_BINDING')
        event_key = {'fundamental': 'disclosed_at', 'news': 'published_at', 'macro': 'released_at'}.get(domain)
        if event_key:
            published = _time(obs['analysis'][event_key])
            require(published <= _time(obs['observed_at']) and
                    expiry <= published + timedelta(seconds=ttl), 'STALE_PUBLICATION')
        grouped[domain].append(obs)

    def index(domain):
        records = grouped[domain]
        indexed = {r['source_id']: r for r in records}
        require(set(indexed) == venues and len(records) == len(indexed), 'VENUE_COVERAGE')
        return indexed

    for domain, records in grouped.items():
        if records:
            expected = venues
            if domain not in ('technical', 'liquidity') and context_sources is not None:
                expected = set(context_sources.get(domain, venues))
            require({r['source_id'] for r in records} == expected, 'PARTIAL_DOMAIN:'+domain)
    primary = index('technical')
    levels = technical(data, primary, proof, request)
    secondary = payload['confirmation']
    require(0 < INTERVALS[secondary['interval']] < step, 'DUPLICATE_INTERVAL')
    confirmation = {}
    for venue, row in primary.items():
        # Legacy joint snapshots share one locator and retrieval timestamp.
        details = row.get('confirmation', row)
        require(text(details['source_locator'])
                and _time(row['observed_at']) <= _time(details['available_at'])
                <= _time(details['retrieved_at']) <= as_of, 'CONFIRMATION_LINEAGE')
        confirmation[venue] = dict(row, source_locator=details['source_locator'],
                                   retrieved_at=details['retrieved_at'])
    other = technical(secondary, confirmation, proof, request)
    # A missing usable book blocks every hypothesis but need not erase valid technical work.
    books = {}
    if grouped['liquidity']:
        books = {k: book_metrics(r) for k, r in index('liquidity').items()}
    ref_close, ref_atr = levels[reference_venue][1:3]
    for v in venues:
        require(levels[v][1] == other[v][1] and abs(levels[v][1]-ref_close) <= ref_atr,
                'MARKET_DISAGREEMENT')
        if books:
            require(abs(books[v][0]-levels[v][1]) <= levels[v][2]
                    and abs(books[v][1]-levels[v][1]) <= levels[v][2]
                    and books[v][2] == books[reference_venue][2], 'MARKET_DISAGREEMENT')
    rows = []
    for domain, records in grouped.items():
        views, reasons, limits = {}, [], ['Offline producer evidence, no independent market truth.']
        uncertainty = 'moderate'
        relevance = 'high'
        for row in records:
            if row['relevance'] == 'medium':
                relevance = 'medium'
            source, ref = row['source_id'], row['id']
            if domain == 'technical':
                direction, _, _, reason = levels[source]
                if direction != other[source][0]:
                    direction = 'mixed'
                reason += ' / ' + other[source][3]
            elif domain == 'liquidity':
                ask, bid, size, fee, slip = books[source]
                direction = 'neutral'
                reason = f'Both best levels cover {size} base, spread={ask-bid}, fee/slip %={fee}/{slip}'
            else:
                direction, reason = context(row, proof)
                limits.append(row['analysis']['limitations'])
                if row['analysis']['uncertainty'] == 'high':
                    uncertainty = 'high'
            views[ref] = direction
            reasons.append(f'{ref}: {reason}')
        directions = set(views.values())
        direction = next(iter(directions)) if len(directions) == 1 else 'mixed'
        rows.append(dict(domain=domain, status='ASSESSED' if views else 'INSUFFICIENT',
                         direction=direction if views else 'unknown', evidence_ids=list(views),
                         applicability='applicable' if views else 'unknown',
                         relevance=relevance if views else 'unknown', source_directions=views,
                         rationale='; '.join(reasons) or 'No evidence', limitations=limits,
                         uncertainty=uncertainty if views else 'unknown'))

    for row in rows:
        if row['domain'] in exempt:
            row.update(status='NOT_EXECUTED', applicability='not_applicable',
                       rationale=exempt[row['domain']])
    complete = all(r['status'] == 'ASSESSED' or r['domain'] in exempt for r in rows)
    scenario = None
    if complete and levels[reference_venue][0] == 'bullish':
        period = INTERVALS[secondary['interval']]
        next_close = (int(now.timestamp())//period+1)*period
        require(next_close < expiry.timestamp(), 'NO_TRIGGER_WINDOW')
        scenario = hypothesis(levels[reference_venue], books[reference_venue],
                              payload['expires_at'], sorted(selected), reference_venue)

    def verify_scenario(req, proposal, accepted, candidate, venue):
        refs = {ref for item in accepted for ref in item['evidence_ids']}
        return verify_economics(candidate, venue, levels[venue], books[venue],
                                payload['expires_at'], refs)

    report = build_assessed_report(
        request, plan, rows, reference_venue=reference_venue, evaluation_as_of=evaluation_as_of,
        identity_attestation=identity, identity_verifier=lambda r, a: a == registry[r['asset']],
        scenario=scenario, scenario_verifier=verify_scenario)
    for item in report['domain_assessments']:
        item['observations'] = grouped[item['domain']]
        item['producer'] = payload['producer']
        item['horizon'] = plan['horizon']
        item['conflicts'] = [c for c in report['conflicts'] if c.endswith(':'+item['domain'])
                             or c == 'OPPOSING_DOMAIN_DIRECTIONS']
        if not item['observations'] and item['domain'] not in exempt:
            report['missing_data'].append('MISSING:'+item['domain'])
        if 'mixed' in item['source_directions'].values():
            item['conflicts'].append('MIXED_VIEW:'+item['domain'])
            report['conflicts'].append('MIXED_VIEW:'+item['domain'])
    report['limitations'] = [s for s in report['limitations'] if not s.startswith(
        ('M-04 pre-analysis', 'No authenticated identity'))]
    report['limitations'].append('Runtime registry match only. No independent proof of market truth.')
    report.update(request_id=request['request_id'], producer=payload['producer'],
                  snapshot_digest=hashlib.sha256(canonical(payload)).hexdigest(),
                  source_counts={k: len(v) for k, v in report['source_coverage'].items()})
    report['replay_scenario_status'] = report['scenario_status']
    report['offline_hypothesis'] = scenario if report['scenario_status'] == 'CONDITIONAL' else None
    report['scenario_status'] = 'NO_SIGNAL'
    for field in ('entry_condition','invalidation','stop','targets','risk_assumptions','expiry'):
        report[field] = None
    report['missing_data'].append('OFFLINE_REPLAY_NOT_PRODUCTION_AUTHORIZED')
    require(isinstance(ledger, ReplayLedger), 'REPLAY_LEDGER_REQUIRED')
    ledger.consume(request['request_id'])
    return report


class ReplayLedger:
    """One trusted offline session. Keep this instance across all requests."""
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else None
        self.used = set()
        self.lock = Lock()

    def consume(self, request_id):
        with self.lock:
            require(request_id not in self.used, 'DUPLICATE_REQUEST')
            if self.directory is not None:
                marker = self.directory / hashlib.sha256(request_id.encode()).hexdigest()
                try:
                    marker.touch(mode=0o600, exist_ok=False)
                except FileExistsError as exc:
                    raise ValueError('DUPLICATE_REQUEST') from exc
                except OSError as exc:
                    raise ValueError('LEDGER_UNAVAILABLE') from exc
            self.used.add(request_id)


def replay(*args, **kwargs):
    """Strict compatibility API. Reject malformed or unauthenticated input."""
    with localcontext(Context(prec=64)):
        return _run(*args, **kwargs)


def evaluate_snapshot(*args, **kwargs):
    """Report boundary. Never return actionable fields on validation failure."""
    try:
        return replay(*args, **kwargs)
    except (ValueError, LookupError, TypeError, ArithmeticError, AttributeError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).split(':')[0].isupper() else 'INVALID_SNAPSHOT'
        return dict(scenario_status='NO_SIGNAL', replay_scenario_status='NO_SIGNAL',
                    production_authorized=False, offline_hypothesis=None, missing_data=[reason],
                    entry_condition=None, invalidation=None, stop=None, targets=None,
                    risk_assumptions=None, expiry=None)
