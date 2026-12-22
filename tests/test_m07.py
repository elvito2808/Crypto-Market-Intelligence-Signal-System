from decimal import Decimal as D

from tools import analyze, m07, recorder, selected
from test_current import live
from test_m05_pipeline import at


def test_review(live):
    r=analyze.analyze('SOL')
    a=r['evidence_review']
    assert len(a['impact'])==8 and a['impact']['liquidity']['importance']=='HIGH'
    assert a['V1e']=='PUBLIC_UNAUTHENTICATED'
    assert a['source_grades']['bars_kucoin']=='DIRECT_PUBLIC'
    assert a['source_grades']['bars_okx']=='EXCLUDED'
    assert a['V3b']=='MATERIAL_REVIEW_REQUIRED'
    assert a['V4c']=='INDEPENDENT_EVALUATION_PENDING'


def test_identity_conflict():
    p=selected.lookup('ARB')
    bad=dict(cmc_supply=dict(data={str(p['cmc_id']):dict(symbol='ARB',id=p['cmc_id'],
             contract_address=[dict(platform=dict(name='Arbitrum'),contract_address='0x00')])}),
             project=[dict(id=p['coingecko'],symbol='OTHER')])
    row=m07.identity_report([p],{},bad)['assets'][0]
    assert row['contract_check']==row['gecko']=='CONFLICT'
    assert row['cmc']=='MATCH' and not row['issuer_verified']


def test_ambiguous_gap_and_exit():
    bar=dict(open='100',high='110',low='90',close='95')
    signal=dict(side='BUY',stop='92',target='108')
    assert m07.score(signal,[bar])['status']=='AMBIGUOUS'
    assert m07.score(signal,[dict(bar,open='91')])['status']=='OUTSIDE_PLAN'
    assert D(m07.score(dict(side='EXIT'),[bar])['avoided_loss_pct'])==D('4.85')
    loss=m07.score(signal,[dict(bar,high='101')])
    assert loss['hit']=='stop' and D(loss['return_pct'])<-8
    win=m07.score(signal,[dict(bar,low='98')])
    stats=m07.metrics([dict(win,start=0),dict(loss,start=60)])
    assert stats['win_pct']=='50' and D(stats['expectancy_pct'])<0
    assert D(stats['nonoverlap_drawdown_pct'])>8


def test_trial_and_idempotent_forward_measurement(live,tmp_path,monkeypatch):
    report=analyze.analyze('SOL')
    report.update(scenario_status='RESEARCH_BUY',signals=[dict(venue='kucoin',signal_id='unique',
                  side='BUY',scope='RESEARCH_ONLY',analysis_until=at(600),quote_at=at(),review_at=at(300),
                  review_due=False,entry='100',target='107',stop='93')])
    for i in range(2):
        recorder.record(dict(report,analysis_id=f'CMISS-{i:012d}'),tmp_path,'evaluation')
    recorder.record(report,tmp_path,'development')
    path=tmp_path/'evaluation'
    calls=[]
    def read(base,venue,start,end,now):
        assert base=='SOL' and venue=='kucoin'
        assert start==m07.stamp(at(240)) and end==m07.stamp(at(600))
        calls.append(start)
        return [dict(open='100',high='109',low='97',close='101')]*6
    monkeypatch.setattr(m07,'forward_bars',read)
    key='SOL-USDT/kucoin/1h'
    def run(t):
        return m07.evaluate(path,retrieve=True,now=m07.stamp(at(t)))
    assert run(500)['markets'][key]['status_counts']=={'PENDING':1} and not calls
    assert run(605)['markets'][key]['n']==1
    assert run(700)['reports']['DUPLICATE']==1 and len(calls)==1
    assert not run(700)['independently_validated']
    assert not m07.evaluate(tmp_path/'development')['markets']


def test_capture_command_isolated(live,monkeypatch,tmp_path,capsys):
    import json
    import os
    import sys
    monkeypatch.setenv('CMISS_SPLIT','development')
    monkeypatch.setattr(sys,'argv',['m07','capture','--assets','SOL','--dir',str(tmp_path)])
    assert m07.main()==0
    report=json.loads(capsys.readouterr().out)
    assert report['journal']['split']=='evaluation' and report['journal']['status']=='RECORDED'
    assert os.environ['CMISS_SPLIT']=='development'
    assert m07.evaluate(tmp_path/'evaluation')['reports']['NO_SIGNAL']==1
