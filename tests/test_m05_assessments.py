"""M-05 offline contract and negative controls; no live data."""
import copy
import unittest
from tools.m04_contract import DOMAINS, build_conservative_plan
from tools.m05_assessments import build_assessed_report


def fixture():
    sources = ['a', 'b']
    obs = []
    for domain in ('technical', 'liquidity'):
        for source in sources:
            obs.append({'id': domain+'_'+source, 'domain': domain, 'source_id': source,
                        'status': 'OK', 'observed_at': '2026-12-20T12:00:00Z',
                        'closed': True, 'candles_count': 64,
                        'source_locator': 'fixture://'+source+'/'+domain})
    return {'asset': 'SYN-USDT', 'market': 'SPOT', 'as_of': '2026-12-20T12:30:00Z',
            'identity_status': 'REQUIRE_EXTERNAL_VERIFICATION', 'interval': '1h',
            'max_age_seconds': 3600,
            'coverage': {'registered': sources, 'selected': sources, 'attempted': sources,
                         'successful': sources, 'used_for_comparison': sources,
                         'failed': [], 'excluded': []},
            'source_outcomes': [{'source_id': s, 'status': 'OK', 'reason': None} for s in sources],
            'observations': obs}


def assessments():
    out = []
    for domain in DOMAINS:
        selected = domain in ('technical', 'liquidity')
        out.append({'domain': domain, 'applicability': 'applicable' if selected else 'unknown',
                    'status': 'ASSESSED' if selected else 'NOT_EXECUTED',
                    'direction': 'bullish' if domain == 'technical' else 'neutral' if selected else 'unknown',
                    'relevance': 'high' if selected else 'unknown',
                    'evidence_ids': [domain+'_a', domain+'_b'] if selected else [],
                    'rationale': 'Fixture-derived interpretation' if selected else 'No evidence',
                    'limitations': ['Synthetic test evidence'],
                    'source_directions': ({domain+'_a': 'bullish' if domain == 'technical' else 'neutral',
                                           domain+'_b': 'bullish' if domain == 'technical' else 'neutral'} if selected else {}),
                    'uncertainty': 'low' if selected else 'unknown'})
    return out


def scenario():
    return {'direction':'BUY', 'entry_condition':'Price closes above fixture level',
            'invalidation':'Close below support', 'trigger_price':'100', 'stop':'90', 'target':'120',
            'fee_pct':'0.1','slippage_pct':'0.1',
            'expiry':'2026-12-20T14:00:00Z','evidence_ids':['technical_a','liquidity_b']}


def evaluate(req=None, domain_rows=None, **kw):
    req = fixture() if req is None else req
    kw.setdefault('evaluation_as_of', req['as_of'])
    kw.setdefault('scenario_verifier', lambda *_: True)  # synthetic only
    return build_assessed_report(req, build_conservative_plan(req),
                                 assessments() if domain_rows is None else domain_rows, **kw)


class AssessmentTests(unittest.TestCase):
    def test_analysis_is_not_retrieval(self):
        r = evaluate(reference_venue='a')
        self.assertEqual(r['scenario_status'], 'NO_SIGNAL')
        self.assertEqual(r['analysis_used_sources'], ['a','b'])
        self.assertEqual(len(r['domain_assessments']), 8)
        self.assertFalse(r['evidence_quality']['identity_attested'])
        self.assertIsNone(r['stop'])

    def test_positive_conditional_only_with_trusted_verifier(self):
        r = evaluate(reference_venue='a',scenario=scenario(),
                     identity_attestation={'verified_by':'synthetic'},
                     identity_verifier=lambda request, proof: proof['verified_by']=='synthetic')
        self.assertEqual(r['scenario_status'], 'CONDITIONAL')
        self.assertEqual(r['targets'], ['120'])
        self.assertEqual(r['missing_data'], [])

    def test_unverified_levels_fail_closed(self):
        r=evaluate(reference_venue='a',scenario=scenario(),
                   identity_attestation={},identity_verifier=lambda *_: True,scenario_verifier=None)
        self.assertIn('SCENARIO_MARKET_PROVENANCE_NOT_VERIFIED',r['missing_data'])
        self.assertEqual(r['scenario_status'],'NO_SIGNAL')

    def test_attestation_without_verifier_fails_closed(self):
        r = evaluate(reference_venue='a',scenario=scenario(),identity_attestation={'verified':True})
        self.assertEqual(r['scenario_status'], 'NO_SIGNAL')
        self.assertIn('CANONICAL_IDENTITY_NOT_VERIFIED',r['missing_data'])

    def test_verifier_exception_fails_closed(self):
        def fail(*args): raise RuntimeError('external unavailable')
        self.assertEqual(evaluate(reference_venue='a',scenario=scenario(),
                                  identity_attestation={'x':1},identity_verifier=fail)['scenario_status'],'NO_SIGNAL')

    def test_unselected_evidence_rejected(self):
        rows = assessments(); rows[0]['evidence_ids']=['liquidity_a']
        with self.assertRaisesRegex(ValueError,'UNSELECTED_ASSESSMENT_EVIDENCE'):
            evaluate(domain_rows=rows)

    def test_duplicate_assessment_rejected(self):
        rows=assessments();rows[1]=copy.deepcopy(rows[0])
        with self.assertRaisesRegex(ValueError,'INVALID_DOMAIN_ASSESSMENT'):
            evaluate(domain_rows=rows)

    def test_fake_unexecuted_direction_rejected(self):
        rows=assessments();rows[2]['direction']='bullish'
        with self.assertRaisesRegex(ValueError,'UNEXECUTED_ASSESSMENT_CLAIM'):
            evaluate(domain_rows=rows)

    def test_opposing_signals_block(self):
        rows=assessments();rows[4]['direction']='bearish'
        r=evaluate(domain_rows=rows, reference_venue='a',scenario=scenario(),
                   identity_attestation={'x':1},identity_verifier=lambda *_: True)
        self.assertEqual(r['scenario_status'],'NO_SIGNAL')
        self.assertIn('UNRESOLVED_DIRECTION_CONFLICT',r['missing_data'])

    def test_source_disagreement_blocks(self):
        rows=assessments();rows[0]['source_directions']['technical_b']='bearish'
        r=evaluate(domain_rows=rows,reference_venue='a',scenario=scenario(),
                   identity_attestation={},identity_verifier=lambda *_: True)
        self.assertIn('UNRESOLVED_SOURCE_CONFLICT:technical',r['missing_data'])
        self.assertIn('SOURCE_DISAGREEMENT:technical',r['conflicts'])

    def test_high_uncertainty_blocks(self):
        rows=assessments();rows[0]['uncertainty']='high'
        r=evaluate(domain_rows=rows,reference_venue='a',scenario=scenario(),
                   identity_attestation={},identity_verifier=lambda *_: True)
        self.assertIn('HIGH_ASSESSMENT_UNCERTAINTY:technical',r['missing_data'])

    def test_scenario_expired_at_actual_evaluation(self):
        with self.assertRaisesRegex(ValueError,'EXPIRED_SCENARIO'):
            evaluate(reference_venue='a',scenario=scenario(), evaluation_as_of='2026-12-20T14:00:00Z')

    def test_old_report_evidence_fails_closed(self):
        r=evaluate(reference_venue='a',scenario=scenario() | {'expiry':'2026-12-20T20:00:00Z'},
                   evaluation_as_of='2026-12-20T14:00:00Z', identity_attestation={},identity_verifier=lambda *_: True)
        self.assertEqual(r['scenario_status'],'NO_SIGNAL')
        self.assertIn('REPORT_EVIDENCE_EXPIRED_AT_EVALUATION',r['missing_data'])

    def test_missing_venue_blocks(self):
        r=evaluate(reference_venue=None,scenario=scenario(),identity_attestation={},identity_verifier=lambda *_: True)
        self.assertEqual(r['scenario_status'],'NO_SIGNAL')
        self.assertIn('REFERENCE_VENUE_NOT_VERIFIED',r['missing_data'])

    def test_quality_flagged_evidence_rejected(self):
        req=fixture();req['observations'][0]['quality_flags']=['UNRELIABLE']
        with self.assertRaisesRegex(ValueError,'INVALID_ASSESSMENT_LINEAGE'):
            evaluate(req=req)

    def test_future_available_evidence_rejected(self):
        req=fixture();req['observations'][0]['available_at']='2026-12-20T13:00:00Z'
        with self.assertRaisesRegex(ValueError,'INVALID_ASSESSMENT_LINEAGE'):
            evaluate(req=req)

    def test_expired_scenario_rejected(self):
        sc=scenario();sc['expiry']='2026-12-20T12:00:00Z'
        with self.assertRaisesRegex(ValueError,'EXPIRED_SCENARIO'):
            evaluate(scenario=sc)

    def test_invalid_nonfinite_price_rejected(self):
        sc=scenario();sc['stop']='NaN'
        with self.assertRaisesRegex(ValueError,'INVALID_PRICE'):
            evaluate(scenario=sc)

    def test_invalid_price_order_rejected(self):
        sc=scenario();sc['trigger_price']='80'
        with self.assertRaisesRegex(ValueError,'INVALID_STOP_TARGET_ORDER'):
            evaluate(scenario=sc)

    def test_high_cost_blocks(self):
        sc=scenario();sc['fee_pct']='20'
        r=evaluate(scenario=sc,reference_venue='a', identity_attestation={},identity_verifier=lambda *_: True)
        self.assertIn('COST_EXCEEDS_GROSS_REWARD',r['missing_data'])

    def test_single_source_conditional_labeled_without_fixed_minimum(self):
        req=fixture();req['coverage']['successful']=['a'];req['coverage']['failed']=['b'];req['coverage']['used_for_comparison']=['a']
        req['source_outcomes'][1]={'source_id':'b','status':'ERROR','reason':'TIMEOUT'}
        rows=assessments()
        for row in rows:
            if row['status']=='ASSESSED':
                row['evidence_ids']=[row['domain']+'_a']
                row['source_directions']={row['domain']+'_a': row['source_directions'][row['domain']+'_a']}
        r=evaluate(req=req,domain_rows=rows,reference_venue='a',scenario=scenario() | {'evidence_ids':['technical_a','liquidity_a']},
                   identity_attestation={},identity_verifier=lambda *_: True)
        self.assertEqual(r['scenario_status'],'CONDITIONAL')
        self.assertTrue(r['evidence_quality']['single_source'])
        self.assertTrue(any('Single-source analysis' in x for x in r['limitations']))

if __name__ == '__main__': unittest.main()
