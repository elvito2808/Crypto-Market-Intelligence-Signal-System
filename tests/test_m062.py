import pytest
from fractions import Fraction as F
from tools import m062 as m
from tools.m06_intake import intake
from test_final_audit import packet, at


@pytest.mark.parametrize('path,value', [
    ('base.request.observations.0.fact','unsupported'),
    ('base.request.observations.0.available_at','2027-01-01T00:00:00Z'),
    ('base.request.observations.0.observed_at','invalid'),
    ('base.request.coverage.failed',['kucoin']),
    ('missing.domains.1.state','NOT_APPLICABLE'),
    ('split.gates',[]), ('late.gates',[]), ('stale.gates',[]),
    ('base.geometry.cost_per_base','0'), ('base.geometry.stop','105'),
    ('base.geometry.target',None), ('base.geometry.expiry',''),
    ('base.production_authorized',0), ('base.scenario_status','BUY'),
    ('ambiguous.canonical_candidate','solana/native')])
def test_evidence(path,value):
    inputs=m.read('case-manifest')
    node=inputs['cases']
    *parts,last=path.split('.')
    for part in parts:
        node=node[int(part) if isinstance(node,list) else part]
    node[last]=value
    with pytest.raises(ValueError,match='PACKET_DRIFT'):
        m.validate(inputs,m.read('agent-assessments'))


@pytest.mark.parametrize('key,field,value',[
    ('R1','support',['on_chain']), ('R2','against',['technical']),
    ('base','why',' '), ('base','minutes',True), ('base','minutes',5),
    ('base','production_authorized',True), ('base','support',[]),
    ('hostile','decision','BUY'), ('costly','decision','CONDITIONAL'),
    ('split','decision','CONDITIONAL'), ('event','decision','CONDITIONAL'),
    ('ambiguous','decision','CONDITIONAL'), ('missing','decision','CONDITIONAL'),
    ('late','decision','CONDITIONAL'), ('stale','decision','CONDITIONAL')])
def test_judgment(key,field,value):
    out=m.read('agent-assessments')
    out['records'][key][field]=value
    with pytest.raises(ValueError):
        m.validate(m.read('case-manifest'),out)


def test_reference():
    rows=m.check()['results']
    for k,row in rows.items():
        assert row['scenario_status']=='NO_SIGNAL' and row['production_authorized'] is False
        assert row['admission']=='DENIED'
        if k in ('base','hostile'):
            s=row['research_scenario']
            debit=F(100)+F(10+5+10,100)
            credit=F(102)*(1-F(15,10000))
            assert credit-debit==F(s['reward_per_base'])==F('1.597')
            assert debit-(99-F(153,1000))==F(s['risk_per_base'])
        else:
            assert row['research_scenario'] is None
    assert F(102)*F(9885,10000)-F('101.25')==F('-0.423')


def test_report_edit(monkeypatch):
    read=m.read
    def changed(name):
        data=read(name)
        if name=='agent-assessments':
            data['records']['R1']['thesis']='Unsupported issuer claim'
        return data
    monkeypatch.setattr(m,'read',changed)
    with pytest.raises(ValueError,match='REPORT_DRIFT'):
        m.check()


def test_auth_boundary(tmp_path):
    payload,cfg=packet()
    mac=payload['envelope']['mac']
    payload['envelope']['mac']='0'*64
    assert intake(payload,cfg,tmp_path,at())['status']=='REJECTED'
    payload['envelope']['mac']=mac
    assert intake(payload,cfg,tmp_path,at())['status']=='AUTHENTICATED'
    assert intake(payload,cfg,tmp_path,at())['status']=='REJECTED'


def test_joint_receipt():
    obs=m.packet('R1')['request']['observations'][0]
    assert obs['available_at']=='2026-12-20T21:00:37.555240Z'


@pytest.mark.parametrize('key',['shock','event'])
def test_unreviewed_promotion(key):
    out=m.read('agent-assessments')
    out['records'][key].update(minutes=30,decision='CONDITIONAL',
                               support=['technical','fundamental','on_chain','liquidity'],
                               against=['derivatives','regime','macro','news'])
    with pytest.raises(ValueError):
        m.validate(m.read('case-manifest'),out)
