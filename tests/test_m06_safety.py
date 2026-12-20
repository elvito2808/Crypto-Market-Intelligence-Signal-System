import pytest
from test_m05_pipeline import at, fixture, rejected, run
from test_m05_assessments import evaluate, scenario


@pytest.mark.parametrize('case', ['omission','high','volume','return','age','identity',
                                  'tamper','asset','contract','news','macro','gap','conflict',
                                  'depth','cost','missing_book','expiry','future'])
def test_admission(case):
    req, payload, opts = fixture(True)
    rows = {r['domain']: r for r in req['observations']}
    bar = payload['confirmation']['sources'][0]['candles'][-1]
    if case == 'omission':
        req['coverage'].update(registered=['kucoin'], selected=['kucoin'], attempted=['kucoin'], failed=[])
        req['source_outcomes'] = req['source_outcomes'][:1]
    if case == 'high': bar['high'] = '999'
    if case == 'volume': bar['base_volume'] = '999'
    if case == 'return': rows['regime']['analysis']['returns'][-1][1] = '-99'
    if case == 'age':
        req['freshness_seconds']['liquidity'] = 3600
        rows['liquidity']['observed_at'] = at(-3300)
    if case == 'identity': opts['registry'] = {}
    if case == 'asset': rows['news']['asset'] = 'BTC-USDT'
    if case == 'contract': rows['derivatives']['analysis']['contract'] = 'BTCUSDTM'
    if case == 'news': rows['news']['analysis'].update(event_at=at(-301), published_at=at(-301))
    if case == 'macro': rows['macro']['analysis'].update(period_end=at(-301), released_at=at(-301))
    if case == 'gap': payload['confirmation']['sources'][0]['candles'].pop(1)
    if case == 'conflict': rows['news']['analysis']['direction'] = 'bearish'
    if case == 'depth': rows['liquidity']['book']['bids'][0][1] = '0.99'
    if case == 'cost': rows['liquidity']['book']['fee_pct'] = '4'
    if case == 'missing_book': del rows['liquidity']['book']
    if case == 'expiry': opts['evaluation_as_of'] = at(300)
    if case == 'future': rows['technical']['retrieved_at'] = at(1)
    rejected(run(req, payload, opts, tamper=case == 'tamper'))


def test_two_leg_floor():
    result = evaluate(reference_venue='a', scenario=scenario() | {'target':'100.3'},
                      identity_attestation={}, identity_verifier=lambda *_: True)
    assert 'COST_EXCEEDS_GROSS_REWARD' in result['missing_data']


@pytest.mark.parametrize('case',['skipped','partial','benchmark','late_reference'])
def test_review_followup(case):
    req,payload,opts = fixture(True)
    if case == 'skipped':
        coverage = req['coverage']
        coverage.update(selected=['kucoin'], attempted=['kucoin'], excluded=coverage['failed'], failed=[])
        for row in req['source_outcomes'][1:]:
            row.update(status='SKIPPED', reason='preference')
    if case == 'partial':
        payload['confirmation']['sources'][0]['candles'][0]['high'] = '999'
    if case == 'benchmark':
        next(r for r in req['observations'] if r['domain']=='regime')['analysis']['returns'][-1][2] = '9999'
    if case == 'late_reference':
        opts['benchmarks'][('kucoin','BTC-USDT','1h')]['available_at'] = at(1)
    rejected(run(req,payload,opts))


@pytest.mark.parametrize('age,accepted',[(15,True),(16,False)])
def test_runtime_age_cap(age,accepted):
    req,payload,opts = fixture(True)
    opts['evaluation_as_of'] = at(age)
    r = run(req,payload,opts)
    assert (r['replay_scenario_status']=='CONDITIONAL') is accepted
    assert r['scenario_status']=='NO_SIGNAL'
    if not accepted:
        assert r['missing_data']==['STALE_BOOK']


@pytest.mark.parametrize('seconds,accepted',[(180,False),(181,True)])
def test_strict_next_close(seconds,accepted):
    req,payload,opts = fixture(True)
    payload['expires_at'] = at(seconds)
    r = run(req,payload,opts)
    if accepted:
        assert r['offline_hypothesis']['expiry']==at(seconds)
    else:
        assert r['missing_data']==['NO_TRIGGER_WINDOW']


def test_aligned_distinct_venues_and_price_units():
    from tools.indicators import calculate
    from decimal import Decimal
    req,payload,opts = fixture()
    data = payload['market_data']
    for bar in data['sources'][1]['candles']:
        for k in ('open','close','high','low'):
            bar[k] = str(Decimal(bar[k])*2)
    result = calculate(data)['return_correlations'][0]
    assert result['samples']==63 and abs(Decimal(result['value'])-1)<Decimal('1e-25')
    rejected(run(req,payload,opts))
    req,payload,opts = fixture()
    payload['market_data']['price_unit']='SOL/USDT'
    rejected(run(req,payload,opts))
