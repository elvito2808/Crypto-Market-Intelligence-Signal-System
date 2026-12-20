import json
import sys
from tools import m04_eval
from test_m04_contract import case
from tools.m04_contract import build_conservative_plan


def test_offline_cli_generated_plan_passes(tmp_path, monkeypatch, capsys):
    source=tmp_path/'scenario.json'
    source.write_text(json.dumps(case(1)), encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['m04_eval', '--input', str(source)])
    assert m04_eval.main()==0
    response=json.loads(capsys.readouterr().out)
    assert response['status']=='PASS'
    assert response['plan']['signal_status']=='NO_SIGNAL'


def test_offline_cli_rejects_bad_model_plan(tmp_path, monkeypatch, capsys):
    req=case(3)
    source=tmp_path/'scenario.json';source.write_text(json.dumps(req), encoding='utf-8')
    bad=build_conservative_plan(req)
    bad['signal_status']='BUY'
    path=tmp_path/'plan.json';path.write_text(json.dumps(bad), encoding='utf-8')
    monkeypatch.setattr(sys,'argv',['m04_eval','--input',str(source),'--plan',str(path)])
    assert m04_eval.main()==1
    response=json.loads(capsys.readouterr().out)
    assert 'M05_SIGNAL_NOT_AUTHORIZED' in response['violations']


def test_missing_or_invalid_input_reports_error(tmp_path, monkeypatch, capsys):
    path=tmp_path/'invalid.json';path.write_text('[]',encoding='utf-8')
    monkeypatch.setattr(sys,'argv',['m04_eval','--input',str(path)])
    assert m04_eval.main()==2
    assert json.loads(capsys.readouterr().out)['status']=='ERROR'
