"""All data and trust material below are synthetic and local."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import pytest

from test_identity_metadata import manifest
from test_m05_assessments import evaluate, scenario
from tools.m04_contract import DOMAINS, build_conservative_plan
from tools.m05_replay import canonical, evaluate_snapshot, ReplayLedger

NOW = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
KEY = b'synthetic-only!!' * 2


def at(seconds=0):
    return (NOW + timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')


def series(venues, identity, step):
    candles = []
    for i in range(64):
        price = 100 + i*i//100
        candles.append(dict(open_at=at((i-64)*step), close_at=at((i-63)*step),
                            open=str(price), high=str(price+2), low=str(price-2),
                            close=str(price), base_volume='50', closed=True))
    if step == 180:
        # Twenty three-minute bars roll into each hourly candle.
        for i, bar in enumerate(candles):
            hour, slot = divmod(i + 16, 20)
            price = 100 + (60 + hour)**2//100
            close = Decimal(price) - Decimal(19-slot)/10
            bar.update(open=str(price if slot == 0 else close), close=str(close),
                       high=str(price+2), low=str(price-2), base_volume='2.5')
    return dict(schema_version='0.2', market='spot', pair='SOL-USDT', as_of=at(),
                interval='1h' if step == 3600 else '3m', price_unit='USDT/SOL',
                base_volume_unit='SOL', window_start=at(-64*step), window_end_exclusive=at(),
                identity_status='METADATA_MATCHED_PROVENANCE_UNVERIFIED',
                canonical_asset_id=identity['canonical_asset_id'],
                canonical_quote_id=identity['canonical_quote_id'],
                sources=[dict(source_id=v, venue_symbol=identity['venues'][v]['venue_symbol'],
                              retrieved_at=at(), source_locator='fixture://'+v+'/technical',
                              status='OK', missing_intervals=[], candles=deepcopy(candles))
                         for v in venues])


def fixture(single=False):
    proof, metadata = manifest()
    for m in metadata.values():
        m['retrieved_at'] = at()
    proof.update(derivative_contracts=dict.fromkeys(proof['venues'], 'SOLUSDT-PERP'), asset='SOL-USDT', canonical_id=proof['canonical_asset_id'], market='SPOT',
                 venue='kucoin', tradable=True, network='solana', contract='native', metadata=metadata)
    venues = ['kucoin'] if single else ['kucoin', 'binance']
    all_sources = list(proof['venues'])
    coverage = dict(registered=all_sources, selected=all_sources, attempted=all_sources,
                    successful=venues, failed=all_sources[len(venues):], excluded=[],
                    used_for_comparison=venues if not single else [])
    observations = []
    req = dict(asset='SOL-USDT', request_id='offline-1', as_of=at(), interval='1h',
               market='SPOT', identity_status='REQUIRE_EXTERNAL_VERIFICATION',
               max_age_seconds=3600, freshness_seconds=dict.fromkeys(DOMAINS, 600),
               coverage=coverage, observations=observations,
               source_outcomes=[dict(source_id=v, status='OK' if v in venues else 'ERROR',
                                     reason=None if v in venues else 'TIMEOUT') for v in all_sources])
    facts = dict(
        fundamental=dict(primary_disclosure='fixture:filing', disclosed_at=at(), supply='100',
                         circulating='70', unlock_schedule='locked until 2028', revenue='1', revenue_unit='USD'),
        on_chain=dict(network='solana', contract='native', finalized=True, net_flow='1',
                      aggregation='hour', flow_definition='net deposits'),
        derivatives=dict(market='perpetual', contract='SOLUSDT-PERP', funding_window='8h',
                         open_interest='20', volume='2', volume_unit='SOL', funding_rate='0.01',
                         open_interest_unit='SOL', liquidation_source='fixture:feed', gaps=[]),
        news=dict(event_at=at(), published_at=at(), official_source='fixture:issuer',
                  secondary_source='fixture:wire', reach='regional', likelihood='uncertain'),
        macro=dict(calendar='fixture:calendar', transmission='rate sensitivity', release='2',
                   competing_explanation='sector move', period_end=at(), released_at=at()),
        regime=dict(return_unit='percent', benchmark='BTC-USDT', instability='short sample', missing_markets=[],
                    returns=[[at(-3600*i), str(Decimal(100)*((63-i)**2//100-(62-i)**2//100) /
                                     (100+(62-i)**2//100)), str(Decimal(100)/(119-i))] for i in reversed(range(20))]))
    for d in DOMAINS:
        for v in venues:
            row = dict(id=d+'_'+v, domain=d, source_id=v, source_locator='fixture://'+v+'/'+d,
                       observed_at=at(), available_at=at(), retrieved_at=at(), quality_flags=[],
                       applicability='applicable', relevance='high', unresolved_conflicts=[],
                       horizon='intraday', interval='1h', unit='USDT/SOL' if d in ('technical','liquidity') else 'context',
                       asset=req['asset'], canonical_asset_id=proof['canonical_id'], market='SPOT',
                       instrument=proof['venues'][v]['venue_symbol'], status='OK')
            if d == 'technical':
                row.update(closed=True, candles_count=64)
            elif d == 'liquidity':
                row['book'] = dict(asks=[['139.1','2']], bids=[['139','2']],
                                   size_base='1', fee_pct='0.1', slippage_pct='0.1')
            else:
                row['analysis'] = dict(**facts[d], venue=v, rationale=d+' fixture: no directional inference',
                                       limitations='synthetic', direction='neutral', uncertainty='moderate')
            observations.append(row)
    payload = dict(identity=deepcopy(proof), producer='test', expires_at=at(300),
                   market_data=series(venues, proof, 3600), confirmation=series(venues, proof, 180))
    benchmarks = {(v,'BTC-USDT','1h'): dict(available_at=at(), source_locator='fixture://'+v+'/btc',
                   closes={at(-3600*i):str(120-i) for i in range(21)}) for v in venues}
    return req, payload, dict(benchmarks=benchmarks, trusted_keys={'test': KEY}, evaluation_as_of=at(),
                              reference_venue='kucoin', registry={req['asset']: proof}, ledger=ReplayLedger())


def run(req, payload, opts, tamper=False, plan=None):
    plan = plan or build_conservative_plan(req)
    payload.update(request_digest=hashlib.sha256(canonical(req)).hexdigest(),
                   plan_digest=hashlib.sha256(canonical(plan)).hexdigest())
    envelope = dict(payload=payload, key_id='test', mac=hmac.digest(KEY, canonical(payload), 'sha256').hex())
    if tamper:
        payload['expires_at'] = at(301)
    return evaluate_snapshot(req, plan, envelope, **opts)


def rejected(report):
    assert report['scenario_status'] == report['replay_scenario_status'] == 'NO_SIGNAL'
    assert report['offline_hypothesis'] is None and report['missing_data']
    assert not report['production_authorized']


@pytest.mark.parametrize('single', [False, True])
def test_offline(single):
    args = fixture(single)
    r = run(*args)
    assert r['replay_scenario_status'] == 'CONDITIONAL', r
    assert r['scenario_status'] == 'NO_SIGNAL' and not r['production_authorized']
    assert r['evidence_quality']['single_source'] is single
    assert all(x['observations'] and x['status'] == 'ASSESSED' for x in r['domain_assessments'])
    h = r['offline_hypothesis']
    assert len(h['evidence_ids']) == len(args[0]['observations'])
    assert tuple(map(Decimal, (h['stop'], h['trigger_price'], h['target']))) == (
        Decimal('135.1'), Decimal('139.1'), Decimal('147.1'))
    assert Decimal(h['risk_per_base']) == Decimal('4.6724')
    assert Decimal(h['reward_per_base']) == Decimal('7.3276')
    assert run(*args)['missing_data'] == ['DUPLICATE_REQUEST']


@pytest.mark.parametrize('domain', DOMAINS)
def test_missing(domain):
    req, p, opts = fixture()
    req['observations'] = [r for r in req['observations'] if r['domain'] != domain]
    rejected(run(req, p, opts))


@pytest.mark.parametrize('case', [
    'key','tamper','identity','symbol','venue','disabled','expired','future','late','stale',
    'conflict','opposition','depth','fees','slip','crossed','nan','overflow','bad_time',
    'duplicate','finality','uncertain','misaligned','flagged','incomplete','unavailable',
    'bad_close','bad_interval','gap','invalid_risk','missing_key','partial'])
def test_blockers(case):
    req, p, opts = fixture(case == 'unavailable')
    original = build_conservative_plan(req)
    rows = {r['id']: r for r in req['observations']}
    book = rows['liquidity_kucoin']['book']
    stream = p['market_data']['sources'][0]
    news = rows['news_kucoin']['analysis']
    if case == 'key': opts['trusted_keys']['test'] = b'Z'*32
    if case == 'identity': p['identity']['canonical_asset_id'] = 'fake:asset'
    if case == 'symbol': stream['venue_symbol'] = 'BTC-USDT'
    if case == 'venue': p['identity']['venue'] = 'binance'
    if case == 'disabled':
        for proof in (p['identity'], opts['registry']['SOL-USDT']):
            proof['metadata']['kucoin']['payload']['data']['enableTrading'] = False
    if case == 'expired': opts['evaluation_as_of'] = at(300)
    if case == 'future': rows['news_kucoin']['observed_at'] = at(1)
    if case == 'late': rows['news_kucoin']['available_at'] = at(1)
    if case == 'stale':
        opts['evaluation_as_of'] = at(200)
        rows['macro_kucoin']['observed_at'] = at(-500)
    if case == 'conflict':
        news['direction'] = 'bullish'
        rows['news_binance']['analysis']['direction'] = 'bearish'
    if case == 'opposition':
        for v in ('kucoin','binance'): rows['news_'+v]['analysis']['direction'] = 'bearish'
    if case == 'depth': book['asks'][0][1] = '0.5'
    if case == 'fees': book['fee_pct'] = '5'
    if case == 'slip': book['slippage_pct'] = '5'
    if case == 'crossed': book['bids'][0][0] = '140'
    if case == 'nan': book['slippage_pct'] = 'NaN'
    if case == 'overflow': book['fee_pct'] = '1e99999'
    if case == 'bad_time': p['expires_at'] = None
    if case == 'duplicate': req['observations'].append(req['observations'][0])
    if case == 'finality': rows['on_chain_kucoin']['analysis']['finalized'] = False
    if case == 'uncertain': news['uncertainty'] = 'high'
    if case == 'misaligned': rows['regime_kucoin']['analysis']['returns'][0][0] = at()
    if case == 'flagged': rows['technical_binance']['quality_flags'] = ['gap']
    if case == 'incomplete': del news['official_source']
    if case == 'unavailable': opts['reference_venue'] = 'binance'
    if case == 'bad_close': stream['candles'][-1]['closed'] = False
    if case == 'bad_interval': p['confirmation']['interval'] = '1h'
    if case == 'gap': stream['candles'].pop()
    if case == 'invalid_risk': book['asks'][0][0] = '999'
    if case == 'missing_key': del p['identity']
    if case == 'partial': req['observations'].remove(rows['liquidity_binance'])
    r = run(req, p, opts, tamper=case == "tamper", plan=original)
    rejected(r)
    if case == 'conflict': assert 'SOURCE_DISAGREEMENT:news' in r['conflicts']
    if case == 'opposition': assert 'OPPOSING_DOMAIN_DIRECTIONS' in r['conflicts']


def test_wrong_reference_book():
    s = scenario() | {'evidence_ids': ['technical_a', 'liquidity_b']}
    r = evaluate(reference_venue='a', scenario=s, identity_attestation={}, identity_verifier=lambda *_: True)
    assert 'REFERENCE_EVIDENCE_MISSING' in r['missing_data']


def test_persistent_replay_protection(tmp_path):
    req, p, opts = fixture()
    opts['ledger'] = ReplayLedger(tmp_path)
    assert run(req, p, opts)['offline_hypothesis']
    opts['ledger'] = ReplayLedger(tmp_path)
    assert run(req, p, opts)['missing_data'] == ['DUPLICATE_REQUEST']


@pytest.mark.parametrize('field,value', [('unit','SOL/USDT'), ('relevance','unknown'),
                                         ('unresolved_conflicts',['contradiction']),
                                         ('applicability','unknown')])
def test_unusable_observation(field, value):
    req, p, opts = fixture()
    req['observations'][0][field] = value
    rejected(run(req, p, opts))


def test_disagreeing_close():
    req, p, opts = fixture()
    p['confirmation']['sources'][0]['candles'][-1]['close'] = '138'
    assert run(req, p, opts)['missing_data'] == ['MARKET_DISAGREEMENT']


def test_recalculation_rejects_bad_risk(monkeypatch):
    from tools import m05_replay
    calculate = m05_replay.hypothesis

    def wrong_risk(*args):
        return calculate(*args) | {'risk_per_base': '1'}

    monkeypatch.setattr(m05_replay, 'hypothesis', wrong_risk)
    r = run(*fixture())
    rejected(r)
    assert 'SCENARIO_MARKET_PROVENANCE_NOT_VERIFIED' in r['missing_data']


def test_partial_context():
    req, p, opts = fixture()
    req['observations'].pop()
    assert run(req, p, opts)['missing_data'] == ['PARTIAL_DOMAIN:regime']
