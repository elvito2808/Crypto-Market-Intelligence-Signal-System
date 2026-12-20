"""Offline authenticated evidence replay. Trust keys are runtime configuration, never input.
HMAC authenticates an authorized evidence producer, not the truth of market claims.
No network, orders or production key provisioning.
"""
import hashlib
import hmac
import json
from datetime import timedelta
from tools.m04_contract import DOMAINS, _time, validate_plan
from tools.m05_assessments import build_assessed_report, _decimal
from tools.indicators import calculate


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def replay(request, plan, envelope, *, trusted_keys, evaluation_as_of, reference_venue):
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
    metrics = calculate(data)
    by_source = {r['source_id']: r for r in metrics['sources']}
    raw = {r['source_id']: r for r in data['sources']}
    rows = []
    levels = {}
    for selection in plan['domains']:
        domain = selection['domain']
        views = {}
        for ref in selection['evidence_ids'] if selection['state'] == 'SELECT' else []:
            obs = observations[ref]
            source = obs['source_id']
            if (obs.get('quality_flags') or not obs.get('source_locator')
                    or _time(obs['observed_at']) > now
                    or now - _time(obs['observed_at']) > timedelta(seconds=request.get('max_age_seconds',86400))
                    or _time(obs.get('available_at',obs['observed_at'])) > as_of):
                continue
            if domain == 'technical':
                result = by_source.get(source, {})
                candles = raw.get(source, {}).get('candles', [])
                if (result.get('status') != 'OK' or len(candles) != obs.get('candles_count')
                        or not candles or candles[-1]['close_at'] != obs['observed_at']):
                    continue
                m = result['metrics']
                if any(m[k][-1] is None for k in ('ema20','macd_histogram','atr14')):
                    continue
                close = _decimal(candles[-1]['close'])
                ema = _decimal(m['ema20'][-1])
                from decimal import Decimal
                hist = Decimal(m['macd_histogram'][-1])
                views[ref] = 'bullish' if close > ema and hist > 0 else 'bearish' if close < ema and hist < 0 else 'mixed'
                levels[ref] = (close, _decimal(m['atr14'][-1]))
            elif domain == 'liquidity' and source == reference_venue:
                book = payload.get('liquidity', {})
                if book.get('evidence_id') != ref or book.get('observed_at') != obs['observed_at']:
                    continue
                bid, ask, depth, size = (_decimal(book[k]) for k in ('bid','ask','depth_quote','size_quote'))
                if bid > ask or depth < size:
                    continue
                views[ref] = 'neutral'
        direction = next(iter(set(views.values()))) if len(set(views.values())) == 1 else 'mixed' if views else 'unknown'
        rows.append(dict(domain=domain, status='ASSESSED' if views else 'INSUFFICIENT' if selection['state']=='SELECT' else 'NOT_EXECUTED',
                         direction=direction, applicability='applicable' if views else 'unknown',
                         relevance='high' if views else 'unknown', evidence_ids=list(views),
                         source_directions=views, uncertainty='moderate' if views and direction!='mixed' else 'high',
                         rationale='Deterministic authenticated snapshot interpretation' if views else 'No supported verified adapter evidence',
                         limitations=['Offline replay; producer authenticity is not independent market truth.']))
    technical = next(r for r in rows if r['domain']=='technical')
    liquidity = next(r for r in rows if r['domain']=='liquidity')
    scenario = None
    refs = [r for r in technical['evidence_ids'] if observations[r]['source_id']==reference_venue]
    if technical['direction']=='bullish' and len(refs)==1 and len(liquidity['evidence_ids'])==1:
        ref=refs[0]
        close, atr=levels[ref]
        book=payload['liquidity']
        trigger=max(close,_decimal(book['ask']))
        if trigger>atr:
            scenario=dict(direction='BUY',entry_condition='Closed price above '+str(trigger),
                          invalidation='Price below '+str(trigger-atr),trigger_price=str(trigger),
                          stop=str(trigger-atr),target=str(trigger+2*atr),fee_pct=str(_decimal(book['fee_pct'])),
                          slippage_pct=str(_decimal(book['slippage_pct'])),expiry=payload['expires_at'],
                          evidence_ids=[ref,liquidity['evidence_ids'][0]])
    report=build_assessed_report(request,plan,rows,reference_venue=reference_venue,
        evaluation_as_of=evaluation_as_of,identity_attestation=identity,
        identity_verifier=lambda r,a: r==request and a==identity,
        scenario=scenario,scenario_verifier=lambda r,p,a,s,v: r==request and p==plan and s==scenario and v==reference_venue)
    # Replay is not an authorized production signal path.
    report['replay_scenario_status']=report['scenario_status']
    report['scenario_status']='NO_SIGNAL'
    for field in ('entry_condition','invalidation','stop','targets','risk_assumptions','expiry'):
        report[field]=None
    report['missing_data'].append('OFFLINE_REPLAY_NOT_PRODUCTION_AUTHORIZED')
    return report
