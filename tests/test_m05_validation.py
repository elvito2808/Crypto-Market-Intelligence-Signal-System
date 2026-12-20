"""Offline case, scope, provenance, time and research safety regressions."""
from decimal import Decimal as D
import hashlib
import json
from shutil import copytree

import pytest

from tools.m04_contract import build_conservative_plan, _time
from tools.m05_archive_audit import audit
from tools.m05_domains import sweep
from tools.m05_replay import canonical
from tools.m05_validation import CUTOFF, ROOT, depth, load, replay
from test_m05_pipeline import fixture, at, run, rejected


def test_new_case_reproducible():
    result = replay()
    rejected(result)
    assert result == json.loads((ROOT/'report.json').read_bytes())
    assert result['admission'] == ['UNAUTHENTICATED_SNAPSHOT']
    assert 'INCOMPLETE_CONFIRMATION' in result['missing_data']
    assert result['source_coverage']['attempted'] == ['kucoin','binance','coinbase','okx']
    assert result['external_producer_verified'] is False
    assert len(result['domain_assessments']) == 8
    for item in result['domain_assessments']:
        assert _time(item['available_by']) <= _time(CUTOFF)
        assert not set(item['candidates']).intersection({'gap','issuance','funding_history'})
    assert result['domain_assessments'][0]['diagnostics']['SOL1']['missing'] == ['2026-12-20T20:48:00Z']


def test_missing_local_material_explicit(tmp_path):
    result = audit(tmp_path)
    assert len(result) == 53 and list(result.values()).count('UNAVAILABLE') == 8


@pytest.mark.parametrize('name', ['manifest','facts'])
def test_outside_pin(tmp_path, name):
    copytree(ROOT, tmp_path/'case')
    (tmp_path/'case'/(name+'.json')).write_text('{}')
    with pytest.raises(ValueError, match='UNPINNED'):
        replay(tmp_path/'case')


def test_fee_probe():
    f = load(ROOT, 'facts')
    book, fee = f['latest_book'], f['ticker_fees']
    result = depth(book, fee, _time(CUTOFF))
    assert result['stressed_round_trip_usdt'] == '0.15029'
    assert D(result['assumed_public_taker_pct']) == D('0.1') and not result['account_verified']
    for change in ({'symbol':'BTC-USDT'}, {'takerFeeRate':'NaN'}, {'time':0}):
        with pytest.raises((ValueError, ArithmeticError)):
            depth(book, fee | change, _time(CUTOFF))


def test_size_impact():
    assert sweep([['100','1'],['102','2']], D(2), 1) == (101, 1)
    assert sweep([['100','1'],['98','2']], D(2), -1) == (99, 1)
    with pytest.raises(ValueError, match='INSUFFICIENT_DEPTH'):
        sweep([['100','1']], D(2), 1)


def test_exclusion_requires_external_scope_and_reason():
    req, p, opts = fixture()
    req['observations'] = [r for r in req['observations'] if r['domain'] != 'macro']
    plan = build_conservative_plan(req)
    rejected(run(req, p, opts, plan=plan))
    req['request_id'] = 'offline-exclusion'
    item = next(x for x in plan['domains'] if x['domain'] == 'macro')
    item.update(state='NOT_APPLICABLE', reason='Synthetic isolated market without external macro transmission')
    rejected(run(req, p, opts, plan=plan))
    opts['exclusions'] = {(hashlib.sha256(canonical(req)).hexdigest(), hashlib.sha256(canonical(plan)).hexdigest(), 'macro'):item['reason']}
    result = run(req, p, opts, plan=plan)
    assert result['replay_scenario_status'] == 'CONDITIONAL' and result['scenario_status'] == 'NO_SIGNAL'
    assert not result['production_authorized'] and 'MISSING:macro' not in result['missing_data']
    assert next(x for x in result['domain_assessments'] if x['domain']=='macro')['applicability']=='not_applicable'
    req['request_id'] = 'another-request'
    assert run(req, p, opts, plan=plan)['missing_data'] == ['UNAPPROVED_EXCLUSION']


def test_slow_release_and_context_scope():
    req, p, opts = fixture()
    req['observations'] = [r for r in req['observations'] if r['id'] != 'macro_binance']
    row = next(r for r in req['observations'] if r['domain']=='macro')
    row['analysis'].update(period_end=at(-4000), released_at=at(-1200))
    opts['context_sources'] = {'macro':['kucoin']}
    rejected(run(req,p,opts))
    req['freshness_seconds']['macro'] = 1800
    assert run(req,p,opts)['replay_scenario_status'] == 'CONDITIONAL'


@pytest.mark.parametrize('case', ['derivative','news','macro','benchmark','return','bid','expiry','producer'])
def test_review_failures(case):
    req,p,opts = fixture()
    if case == 'producer':
        p['producer'] = 'unregistered'
    if case == 'expiry':
        p['expires_at'] = at(180)
    for row in req['observations']:
        x = row.get('analysis', {})
        if case == 'derivative' and row['domain']=='derivatives':
            x['contract'] = 'BTCUSDT-PERP'
        if case == 'news' and row['domain']=='news':
            x.update(event_at=at(-31536000), published_at=at(-31536000))
        if case == 'macro' and row['domain']=='macro':
            x.update(period_end=at(-31536000), released_at=at(-31536000))
        if case == 'return' and row['domain']=='regime':
            x['returns'][1][1] = '-200'
        if case == 'benchmark' and row['domain']=='regime':
            x['benchmark'] = 'SOL-USDT '
        if case == 'bid' and row['id']=='liquidity_binance':
            row['book']['bids'][0][0] = '1'
    rejected(run(req,p,opts))


@pytest.mark.parametrize('case', list('PQSTU'))
def test_preserved_planning_inputs(case):
    from tools.m04_contract import validate_plan
    req = json.loads((ROOT.parent/'t17-sealed'/case/'input.json').read_bytes())
    plan = build_conservative_plan(req)
    assert not validate_plan(req, plan)
    assert plan['signal_status'] == 'NO_SIGNAL' and plan['identity_approved'] is False


@pytest.mark.parametrize('domain', ['technical', 'liquidity'])
def test_essential_evidence_cannot_be_exempted(domain):
    req,p,opts = fixture()
    req['observations'] = [r for r in req['observations'] if r['domain'] != domain]
    plan = build_conservative_plan(req)
    item = next(x for x in plan['domains'] if x['domain']==domain)
    item.update(state='NOT_APPLICABLE', reason='Attempted omission')
    opts['exclusions'] = {(hashlib.sha256(canonical(req)).hexdigest(), hashlib.sha256(canonical(plan)).hexdigest(), domain):item['reason']}
    assert run(req,p,opts,plan=plan)['missing_data'] == ['UNAPPROVED_EXCLUSION']


def test_market_capture_no_redistribution_required(tmp_path):
    from tools.m05_capture_check import check
    result = check(tmp_path)
    assert result['confirmed'] == 0 and len(result['unavailable']) == 46
    assert replay()['source_counts']['attempted'] == 4


def test_indicative_depth_disagreement():
    f = load(ROOT,'facts')
    book, fee = f['latest_book'], f['ticker_fees']
    assert depth(book, fee, _time(CUTOFF))['top_sizes_differ']
    with pytest.raises(ValueError, match='TICKER_DEPTH_CONFLICT'):
        depth(book, fee | {'bestAskSize':'0.01'}, _time(CUTOFF))
