"""Offline-only. Synthetic outcomes never enter the owner's journal."""
from decimal import Decimal as D
from hashlib import sha256
import sys
import json
import pytest
from tools import analyze, btc_validation as v, recorder, m07, incremental
from tools.kucoin import utc
from test_btc_risk import sample
from test_btc_context import END,packet


def events(n):
    return [dict(at=END+100*i,end=END+100*i+60,known=END+100*i+70,
                 net=D('1') if i%2 else D('-2'),direction='UP' if i%2 else 'DOWN',
                 **v.flags('UP' if i%2 else 'DOWN',D('.9'))) for i in range(n)]


def test_purging_and_no_early_rates():
    rows=events(59)
    report=v.walk(rows+[rows[4]])
    assert report['excluded_overlap']==1 and report['test_n']==29
    assert 'win_pct' not in report['comparison']['baseline']
    for row in rows:
        row['known']=END+999999
    assert not v.walk(rows)['folds']


def test_walk_forward_no_future_leakage():
    rows=events(140)
    out=v.walk(rows)
    assert out['comparison']['baseline']['win_pct']=='50'
    assert out['comparison']['baseline']['profit_factor']=='0.5'
    assert out['comparison']['trend']['avoided_losses']==55
    assert out['folds'][3]['selection']=='trend'
    assert all(f['known_through']<f['first_test'] for f in out['folds'])
    for row in rows[60:]:
        row['net']=-row['net']
    assert v.walk(rows)['folds'][:4]==out['folds'][:4]


def test_simulated_history(monkeypatch):
    rows=packet('LINK','1h',401)[1]
    btc=packet('BTC','1h',401)[1]
    monkeypatch.setattr(v.scenarios,'scan',lambda *args:{'confirmed':True})
    out=v.replay(rows,btc)
    assert out['nonoverlap']>60 and out['excluded_overlap']>0
    m=out['comparison']['baseline']
    assert D(m['expectancy_pct'])<0 and D(m['mfe_mean_pct'])==0
    assert v.replay(rows[:64],btc[:64])['status']=='INSUFFICIENT_DATA'
    rows[10]['closed']=False
    with pytest.raises(ValueError):
        v.replay(rows,btc)


def test_real_record_binding_and_score(tmp_path):
    path=incremental.data_root()/'evaluation'
    path.mkdir(parents=True)
    file=path/'CMISS-123456abcdef.json.gz'
    r=sample()
    r['interval']='1h'
    sig=r['signals'][0]
    sig.update(signal_id='one')
    saved=dict(analysis=r,split='evaluation',eligible=True,protocol=m07.PROTOCOL,recorded_at=utc(END))
    recorder.write(file,saved)
    start,end=m07.window(utc(END),sig)
    bars=[dict(open_at=utc(t),close_at=utc(t+60),closed=True,open='100',close='101',
               high='101',low='99',base_volume='12') for t in range(start,end,60)]
    result=dict(m07.score(sig,bars),analysis_sha256=sha256(file.read_bytes()).hexdigest(),
                signal_id='one',protocol=m07.PROTOCOL,start=start,end=end,bars=bars,measured_at=utc(end+2))
    dest=path/('forward-'+sha256((m07.PROTOCOL+'one').encode()).hexdigest()+'.json.gz')
    recorder.write(dest,result)
    assert v.linked(saved,file,r,sig,end+3)[0]
    assert v.prospective('SOL',end+3)['total']==1
    assert v.prospective('SOL',end+1)['total']==0
    for field in ('return_pct','analysis_sha256','signal_id'):
        recorder.write(dest,dict(result,**{field:'invalid'}),replace=True)
        assert v.prospective('SOL',end+3)['total']==0


def test_offline_cli_empty_and_invalid(monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['cmiss','--btc-study','LINK','--json'])
    assert analyze.main()==1
    result=json.loads(capsys.readouterr().out)
    assert result['status']=='INSUFFICIENT_DATA' and result['ml_feasibility']['status']=='DEFER'
    for args in (['--screen','--btc-study','LINK'],['--btc-study','BTC'],['--portfolio','file','LINK']):
        monkeypatch.setattr(sys,'argv',['cmiss',*args])
        with pytest.raises(SystemExit):
            analyze.main()


def test_universe_offline(monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['cmiss','--btc-study','ALL'])
    assert analyze.main()==1
    text=capsys.readouterr().out
    assert text.count('کندل مشترک')==18 and 'دادهٔ ناکافی' in text


def test_incomplete_labels_never_select_future_rule():
    rows=events(100)
    for r in rows[:50]:
        r['known']=END+10**6
    out=v.walk(rows)
    assert out['folds'][0]['train_n']==30
    assert out['folds'][0]['selection']=='baseline'
    assert out['test_n']==20
