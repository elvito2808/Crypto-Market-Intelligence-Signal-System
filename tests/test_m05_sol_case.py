"""Network-free regressions on the pinned public capture."""
import json
from shutil import copytree

import pytest

from tools.m05_sol_case import ROOT, read_capture, replay_case
from test_m05_pipeline import at, fixture, rejected, run


def test_historical_readback():
    result = replay_case()
    assert result == json.loads((ROOT/'report.json').read_bytes())
    rejected(result)
    assert result['external_producer_verified'] is False
    assert result['analysis_used_sources'] == ['kucoin']
    assert result['source_counts']['failed'] == 3
    items = {x['domain']: x for x in result['domain_assessments']}
    assert items['technical']['direction'] == 'mixed'
    assert items['liquidity']['partial_facts']['spread_usdt'] == '0.01'
    assert items['on_chain']['partial_facts']['finalized_slot'] == 483943709
    assert items['regime']['partial_facts']['samples'] == 63
    assert all(x['direction'] == 'unknown' and x['candidate_sources'] and not x['evidence_ids']
               for name, x in items.items() if name != 'technical')


def test_capture_untrusted_adapter():
    result = replay_case(authenticate=False)
    rejected(result)
    assert result['missing_data'] == ['UNAUTHENTICATED_SNAPSHOT']


@pytest.mark.parametrize('path,reason', [
    ('manifest.json', 'UNPINNED_CAPTURE'), ('raw/kucoin.raw', 'RAW_INTEGRITY'),
    ('raw/SOL30min.raw', 'RAW_INTEGRITY')])
def test_archive_tamper(tmp_path, path, reason):
    copytree(ROOT, tmp_path/'case')
    (tmp_path/'case'/path).write_bytes(b'{}')
    with pytest.raises(ValueError, match=reason):
        read_capture(tmp_path/'case')


def test_separate_confirmation_cannot_look_ahead():
    req, payload, options = fixture()
    row = req['observations'][0]
    row['confirmation'] = dict(source_locator=row['source_locator'], available_at=at(1), retrieved_at=at(1))
    payload['confirmation']['sources'][0]['retrieved_at'] = at(1)
    result = run(req, payload, options)
    rejected(result)
    assert result['missing_data'] == ['CONFIRMATION_LINEAGE']


def test_missing_book_preserves_analysis_only():
    req, payload, options = fixture()
    req['observations'] = [r for r in req['observations'] if r['domain'] != 'liquidity']
    result = run(req, payload, options)
    rejected(result)
    assert 'MISSING:liquidity' in result['missing_data']
    assert result['domain_assessments'][0]['status'] == 'ASSESSED'


def test_benchmark_against_standard_library():
    from statistics import correlation
    _, raw = read_capture(ROOT)
    measured = replay_case()['benchmark_diagnostic']['correlations']
    for suffix, interval in [('1hour', '1h'), ('30min', '30m')]:
        changes = []
        for symbol in ['SOL', 'BTC']:
            rows = json.loads(raw[symbol+suffix])['data']
            closes = [float(row[2]) for row in sorted(rows, key=lambda x: int(x[0]))]
            changes.append([(b-a)/a for a, b in zip(closes, closes[1:])])
        assert correlation(*changes) == pytest.approx(float(measured[interval]), abs=1e-12)
