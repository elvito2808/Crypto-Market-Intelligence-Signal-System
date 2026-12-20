import json
from decimal import Decimal as D, localcontext

import pytest

from tools import m06_history as h, m06_reference as ref
from tools.indicators import calculate
from tools.m05_domains import sweep
from test_m05_pipeline import at, fixture, run, rejected, canonical, build_conservative_plan
from hashlib import sha256


def test_reproduction_and_gap():
    with localcontext() as ctx:
        ctx.prec = 72
        report = h.evaluate()
        for name, result in [('evaluation', report), ('numerics',ref.validate())]:
            assert json.dumps(result, indent=2, default=str)+'\n' == (h.ROOT/(name+'.json')).read_text()
    assert report['system']['net_return'] is None
    for case, used in zip(report['system']['records'], [['kucoin'],[]], strict=True):
        assert len(case['domains']) == 8
        assert case['coverage']['analysis_used_sources'] == used
        assert case['coverage']['attempted'] == case['coverage']['registered']
        assert case['coverage']['successful'] == ['kucoin']
        assert case['decision'] == 'NO_SIGNAL'
    minute = report['retrospective_only']['1m']
    assert minute['states']['INSUFFICIENT'] == 21
    assert [e['at'] for e in minute['events'] if not e['forward_observed']] == ['2026-12-20T20:48:00Z']


def test_missing_originals_are_not_verified(tmp_path):
    result = h.manifest(tmp_path)
    assert [r['raw_verified'] for r in result['batches']] == [45,0]
    assert [len(r['manifest_only']) for r in result['batches']] == [8,46]
    assert result['protocol'] == json.loads((h.ROOT/'manifest.json').read_bytes())['protocol']


def test_availability_and_pins(tmp_path):
    records = h.second.load(h.second.ROOT,'manifest')
    assert set(h.admission(records,h.second.CUTOFF)) == {'funding_history','issuance','gap'}
    records['gap']['phase'] = 'case'
    with pytest.raises(ValueError,match='FUTURE_EVIDENCE'):
        h.admission(records,h.second.CUTOFF)
    (tmp_path/'facts.json').write_text('{}')
    with pytest.raises(ValueError,match='UNPINNED'):
        h.second.load(tmp_path,'facts')


def test_chronological_separation(monkeypatch):
    received,bars = h.grid('SOL','5m')
    before = h.study('5m')['events']
    bars[45].update(close='1',low='1')
    monkeypatch.setattr(h,'grid',lambda *_:(received,bars))
    after = h.study('5m')['events']
    assert before[:11] == after[:11]
    assert before[11]['state'] == after[11]['state']
    assert before[12:] != after[12:]
    with pytest.raises(ValueError,match='WRONG_CUTOFF'):
        h.decision(bars[:35],'5m',bars[33]['close_at'])


@pytest.mark.parametrize('values,expected',[
    ((101,111,94,105),'STOPPED'), ((100,111,96,109),'TARGET'),
    ((99,111,98,108),'INDETERMINATE'), ((99,102,94,98),'INDETERMINATE'),
    ((94,102,93,96),'INDETERMINATE'), ((111,112,109,110),'INDETERMINATE'),
    ((98,99,97,99),'UNTRIGGERED'), ((102,105,98,101),'EXPIRED')])
def test_one_bar(values,expected):
    bar = dict(zip(('open','high','low','close'),values),open_at=at(),close_at=at(60),closed=True)
    proposal = dict(trigger=D(100),stop=D(95),target=D(110))
    result = h.outcome(proposal,bar,at(),at(60))
    assert result['outcome'] == expected
    if expected == 'EXPIRED':
        assert result['entry']==102 and h.net(D(100),D(101),5)==D('0.006985')
    with pytest.raises(ValueError,match='EXIT_WINDOW'):
        h.outcome(proposal,bar,at(),at(61))
    assert h.outcome(proposal,None,at(),at(60))['outcome']=='INDETERMINATE'


def test_empty_and_uncertain():
    for events in [[],[dict(state='ABSTAIN')],[dict(state='CANDIDATE',outcome='UNTRIGGERED')]]:
        stats = h.summary(events,5)
        assert all(stats[k] is None for k in ('win_rate','expectancy','profit_factor','max_drawdown','net_return'))
    trades = [dict(state='CANDIDATE',entry=D(100),exit=D(i),outcome='EXPIRED') for i in [105,99,101,103,105]]
    stats = h.summary(trades,5)
    assert stats['win_rate']==D('0.8') and stats['profit_factor']>1
    assert stats['max_drawdown']==D('0.012985')
    assert h.summary(trades+[dict(state='CANDIDATE',outcome='INDETERMINATE')],5)['net_return'] is None


@pytest.mark.parametrize('edit',[{'closed':False},{'close':'-1'},{'base_volume':'-0.1'},
                                 {'open_at':at(1)}, {'close_at':at(-1)}, {'high':'NaN'}])
def test_bad_bars(edit):
    bars = h.grid('BTC','5m')[1]
    bars[1].update(edit)
    with pytest.raises(ValueError):
        h.metrics(bars,'5m')


def test_units_alignment_and_scale():
    _,p,_ = fixture()
    data = p['market_data']
    data.update(pair='ETH-BTC', price_unit='BTC/ETH', base_volume_unit='ETH')
    for s in data['sources']:
        for i,b in enumerate(s['candles']):
            b.update(open='1e-14',high='1e-14',low='1e-14',close='1e-14',
                     base_volume='1e18' if i else '0')
    flat = calculate(data)
    assert flat['return_correlations'][0]['value'] is None
    assert flat['sources'][0]['metrics']['volume_change_pct'][1] is None
    assert flat['sources'][0]['metrics']['rsi14'][-1]=='50'
    bars = data['sources'][1]['candles']
    bars[1] = bars[0]
    assert calculate(data)['source_ids']==['kucoin']
    with pytest.raises(ValueError):
        sweep([['12','-1']],D(1),1)


def test_scoped_venue_exception():
    req,p,opts = fixture(True)
    c = req['coverage']
    c.update(selected=['kucoin'], attempted=['kucoin'], excluded=c['failed'], failed=[])
    for r in req['source_outcomes'][1:]:
        r.update(status='SKIPPED',reason='synthetic interval unsupported')
    scope = tuple(sha256(canonical(x)).hexdigest() for x in (req,build_conservative_plan(req)))
    opts['venue_exclusions'] = {(*scope,r['source_id']):r['reason'] for r in req['source_outcomes'][1:]}
    report = run(req,p,opts)
    assert report['replay_scenario_status']=='CONDITIONAL' and report['scenario_status']=='NO_SIGNAL'
    assert report['evidence_quality']['single_source']
    req['request_id'] = 'different'
    rejected(run(req,p,opts))


def test_exemption_binding_and_duplicate():
    req,p,opts = fixture(True)
    req['observations'] = [r for r in req['observations'] if r['domain']!='news']
    plan = build_conservative_plan(req)
    item = next(r for r in plan['domains'] if r['domain']=='news')
    assert item['state'] != 'NOT_APPLICABLE'
    item.update(state='NOT_APPLICABLE', reason='fixture')
    scope = tuple(sha256(canonical(x)).hexdigest() for x in (req,plan))
    opts['exclusions'] = {(*scope,'news'):'wrong'}
    rejected(run(req,p,opts,plan=plan))
    opts['exclusions'][(*scope,'news')] = 'fixture'
    assert run(req,p,opts,plan=plan)['replay_scenario_status']=='CONDITIONAL'
    assert run(req,p,opts,plan=plan)['missing_data']==['DUPLICATE_REQUEST']
