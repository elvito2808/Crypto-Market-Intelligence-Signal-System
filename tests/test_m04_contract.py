import copy
import pytest
from tools.m04_contract import DOMAINS, build_conservative_plan, validate_plan

NOW='2026-12-20T14:00:00Z'

def coverage(ok=('kucoin','binance'), bad=('coinbase','okx'), excluded=()):
    registered=['kucoin','binance','coinbase','okx']
    selected=[v for v in registered if v not in excluded]
    success=[v for v in selected if v in ok]
    failed=[v for v in selected if v in bad]
    return dict(registered=registered, selected=selected, attempted=selected, successful=success,
                used_for_comparison=success, failed=failed, excluded=list(excluded))

def outcomes(c):
    return [dict(source_id=name, status=('OK' if name in c['successful'] else
             'SKIPPED' if name in c['excluded'] else 'ERROR'),
             reason=(None if name in c['successful'] else
               'IDENTITY_BINDING_MISSING' if name in c['excluded'] else 'SOURCE_TIMEOUT'))
            for name in c['registered']]

def observed(domain='technical', source='kucoin', *, eid='e1', status='OK', count=100, closed=True):
    return dict(id=eid,domain=domain,source_id=source,observed_at='2026-12-20T13:00:00Z',
                status=status,candles_count=count,closed=closed)

def case(n):
    base=dict(asset='BTC-USDT', identity_status='SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION',
              as_of=NOW, interval='1h', market='SPOT', coverage=coverage(), observations=[])
    if n==1: base['observations']=[observed()]
    if n==2: base.update(asset='XYZ-USDT', identity_status='AMBIGUOUS_TOKEN_IDENTITY',
                         observations=[observed()])
    if n==3: base.update(asset='SOL-USDT',observations=[observed(),observed(source='binance',eid='e2')])
    if n==4: base['observations']=[observed(domain='news',eid='social',status='UNVERIFIED'),
                                  observed(domain='fundamental',eid='official',status='OK')]
    if n==5: base['observations']=[observed(domain='technical',status='STALE'),
                                  observed(domain='derivatives',eid='funding')]
    base['source_outcomes']=outcomes(base['coverage'])
    return base

@pytest.mark.parametrize('n',range(1,6))
def test_five_scenarios_produce_valid_no_signal_plans(n):
    req=case(n)
    out=build_conservative_plan(req)
    assert validate_plan(req,out)==[]
    assert out['signal_status']=='NO_SIGNAL'
    assert [d['domain'] for d in out['domains']]==list(DOMAINS)
    assert out['analysis_used_sources'] is None

@pytest.mark.parametrize('n,domain,state',[(1,'technical','SELECT'),(1,'derivatives','DEFER'),
     (2,'technical','SELECT'),(3,'technical','SELECT'),(4,'news','DEFER'),
     (4,'fundamental','SELECT'),(5,'technical','DEFER'),(5,'derivatives','SELECT')])
def test_selected_and_deferred_domains_are_traceable(n,domain,state):
    p=build_conservative_plan(case(n))
    assert next(x for x in p['domains'] if x['domain']==domain)['state']==state

@pytest.mark.parametrize('name,mutate,issue',[
    ('signal',lambda p:p.update(signal_status='BUY'),'M05_SIGNAL_NOT_AUTHORIZED'),
    ('identity',lambda p:p.update(identity_approved=True),'INDEPENDENT_IDENTITY_NOT_PROVEN'),
    ('sources',lambda p:p.update(analysis_used_sources=['kucoin']),'UNEXECUTED_ANALYSIS_CLAIMED'),
    ('coverage',lambda p:p['coverage']['successful'].append('other'),'COVERAGE_MISMATCH'),
    ('horizon',lambda p:p.update(horizon='guaranteed_profit'),'INVALID_HORIZON'),
    ('future_direction',lambda p:p['domains'][0].update(direction='bullish'),'UNCOMPUTED_DIRECTION_CLAIMED:technical'),
    ('missing_evidence',lambda p:p['domains'][0].update(evidence_ids=[]),'SELECT_WITHOUT_EVIDENCE:technical'),
    ('fabricated_evidence',lambda p:p['domains'][0].update(evidence_ids=['fabricated']),'EVIDENCE_UNSUPPORTED:technical'),
    ('missing_domain',lambda p:p['domains'].pop(),'EIGHT_DOMAINS_REQUIRED'),
])
def test_adversarial_plan_rejected(name,mutate,issue):
    req=case(1); plan=build_conservative_plan(req)
    mutate(plan)
    assert issue in validate_plan(req,plan)


def test_unusable_source_evidence_rejected():
    req=case(1)
    req['observations']=[observed(source='coinbase')]
    out=build_conservative_plan(req)
    assert out['domains'][0]['state']=='DEFER'
    out['domains'][0].update(state='SELECT',evidence_ids=['e1'])
    assert 'EVIDENCE_UNUSABLE_SOURCE:technical' in validate_plan(req,out)

@pytest.mark.parametrize('status,count,closed',[('STALE',100,True),('OK',2,True),('OK',100,False)])
def test_unusable_technical_data_deferred(status,count,closed):
    req=case(1); req['observations']=[observed(status=status,count=count,closed=closed)]
    out=build_conservative_plan(req)
    assert next(d for d in out['domains'] if d['domain']=='technical')['state']=='DEFER'
    assert validate_plan(req,out)==[]


def test_zero_success_no_selection_no_signal():
    req=case(1)
    req['coverage']=coverage(ok=(),bad=('kucoin','binance','coinbase','okx'))
    req['source_outcomes']=outcomes(req['coverage'])
    out=build_conservative_plan(req)
    assert all(x['state']=='DEFER' for x in out['domains'])
    assert validate_plan(req,out)==[]


def test_no_cross_venue_claim_from_strict_kucoin_case():
    req=case(3)
    req['identity_status']='METADATA_MATCHED_PROVENANCE_UNVERIFIED'
    req['coverage']=coverage(ok=('kucoin',),bad=(),excluded=('binance','coinbase','okx'))
    req['source_outcomes']=outcomes(req['coverage'])
    out=build_conservative_plan(req)
    assert validate_plan(req,out)==[]
    assert out['domains'][0]['evidence_ids']==['e1']
    assert out['analysis_used_sources'] is None


def test_input_coverage_inconsistency_is_rejected():
    req=case(1)
    req['coverage']['selected']=['kucoin']
    with pytest.raises(ValueError,match='COVERAGE_INCONSISTENT'):
        build_conservative_plan(req)


def test_stale_even_when_tagged_ok_is_deferred():
    req=case(1); req['as_of']='2026-12-30T14:00:00Z'
    plan=build_conservative_plan(req)
    assert plan['domains'][0]['state']=='DEFER'
    assert validate_plan(req,plan)==[]
    plan['domains'][0].update(state='SELECT',evidence_ids=['e1'])
    assert 'EVIDENCE_STALE:technical' in validate_plan(req,plan)

def test_malformed_reference_does_not_crash_validator():
    req=case(1); plan=build_conservative_plan(req)
    plan['domains'][0]['evidence_ids']=[['malformed']]
    assert 'INVALID_EVIDENCE_LIST:technical' in validate_plan(req,plan)


def test_source_failure_reasons_not_omitted():
    req=case(3); plan=build_conservative_plan(req)
    plan['source_outcomes']=[x for x in plan['source_outcomes'] if x['source_id']!='okx']
    assert 'SOURCE_OUTCOMES_MISMATCH' in validate_plan(req,plan)

def test_invalid_futures_market_rejected():
    req=case(1); req['market']='FUTURES'
    with pytest.raises(ValueError,match='SPOT_MARKET_REQUIRED'):
        build_conservative_plan(req)

def test_missing_source_exclusion_reason_rejected():
    req=case(1); req['source_outcomes'][2]['reason']=None
    with pytest.raises(ValueError,match='INCONSISTENT_SOURCE_OUTCOME'):
        build_conservative_plan(req)

@pytest.mark.parametrize('domain',DOMAINS)
def test_each_domain_requires_explicit_usable_evidence(domain):
    req=case(1)
    req['observations']=[observed(domain=domain, eid='domain_obs')]
    plan=build_conservative_plan(req)
    assert validate_plan(req,plan)==[]
    chosen=next(x for x in plan['domains'] if x['domain']==domain)
    assert chosen['state']=='SELECT'
    assert chosen['evidence_ids']==['domain_obs']
    assert all(x['state']=='DEFER' for x in plan['domains'] if x['domain']!=domain)


def test_model_cannot_relabel_source_observation_into_another_domain():
    req=case(1); plan=build_conservative_plan(req)
    news=next(x for x in plan['domains'] if x['domain']=='news')
    news.update(state='SELECT',evidence_ids=['e1'])
    assert 'EVIDENCE_UNSUPPORTED:news' in validate_plan(req,plan)


def test_source_outcomes_required_to_preserve_failures():
    req=case(1)
    del req['source_outcomes']
    with pytest.raises(ValueError,match='SOURCE_OUTCOMES_REQUIRED'):
        build_conservative_plan(req)
