"""Offline cross-checks against Draft 2020-12 and owner workflow boundaries."""
import json
import sys
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

import local
from tools import contracts as c, forward_log, m07, recorder
from test_forward import KEY, T, plan


def review():
    return dict(analysis_id=KEY, decision="WAIT", watch=["range"], reasons=["NEWS"],
                forecast=dict.fromkeys(("1", "3", "6", "12"), "UNKNOWN"))


def share():
    return dict(schema_version=c.VERSION, protocol=m07.PROTOCOL, independent_proof=False,
                forward_summary=forward_log.summary([]),
                performance=dict(protocol=m07.PROTOCOL, production_authorized=False,
                                 independently_validated=False),
                samples=[dict(analysis_id=KEY, recorded_at="2026-01-01T00:00:00Z",
                              production_authorized=False, scenario_status="NO_SIGNAL",
                              sources={}, domains={}, observations={}, review={}, signals=[])])


def compare(schema, value, expected):
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(value) is expected
    check = c.validate_review if schema is c.REVIEW else c.validate_share
    if expected:
        check(value)
    else:
        with pytest.raises(c.ContractError) as err:
            check(value)
        assert "PRIVATE" not in str(err.value)


@pytest.mark.parametrize("edits", [
    {"analysis_id": "../PRIVATE"}, {"analysis_id": KEY+"\n"}, {"PRIVATE": "bad"},
    {"forecast": {"1": "UP"}}, {"forecast": dict(review()["forecast"], **{"6": []})},
    {"watch": ["range", "range"]}, {"watch": ["shadow"]}, {"watch": ["price_shadow"]},
    {"watch": [{}]}, {"decision": "SHORT"}, {"reasons": []}, {"reasons": ["NEWS", "NEWS"]},
    {"reasons": ["PRIVATE"]}, {"reasons": None}
])
def test_bad_review(edits):
    compare(c.REVIEW, dict(review(), **edits), False)


@pytest.mark.parametrize("path,value", [
    (("schema_version",), "unknown"), (("schema_version",), None),
    (("protocol",), "wrong"), (("independent_proof",), 0),
    (("performance", "production_authorized"), True),
    (("forward_summary", "descriptive_only"), False),
    (("samples", 0, "production_authorized"), True),
    (("samples", 0, "signals"), ["PRIVATE"]),
    (("samples", 0, "forward_plan"), dict(version="conditional-v3", status="FROZEN")),
    (("samples", 0, "PRIVATE"), 1), (("samples", 0, "domains"), []),
    (("samples", 0, "unmeasured_due"), True),
])
def test_bad_share(path, value):
    data = share()
    obj = data
    for part in path[:-1]:
        obj = obj[part]
    obj[path[-1]] = value
    compare(c.SHARE, data, False)
    with pytest.raises(c.ContractError):
        c.validate_share(data, allow_legacy=True)


def test_good_and_legacy(tmp_path, monkeypatch, capsys):
    compare(c.REVIEW, review(), True)
    data = share()
    compare(c.SHARE, data, True)
    del data["schema_version"]
    del data["forward_summary"]
    compare(c.SHARE, data, False)
    Draft202012Validator.check_schema(c.LEGACY)
    assert Draft202012Validator(c.LEGACY).is_valid(data)
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(data))
    before = path.read_bytes()
    monkeypatch.setattr(sys, "argv", ["local.py", "validate", "--file", str(path)])
    monkeypatch.setattr(local, "check", lambda *_: pytest.fail("private storage accessed"))
    assert local.main() == 0 and "legacy" in capsys.readouterr().out
    assert path.read_bytes() == before


def test_registration_gates(tmp_path, monkeypatch):
    p = plan()
    p["scenarios"].pop("breakout")
    recorder.write(tmp_path/(KEY+".json.gz"), dict(split="evaluation", analysis=dict(forward_plan=p)))
    f = tmp_path/"review.json"
    monkeypatch.setattr(forward_log.time, "time", lambda: T-1)
    for changes, reason in [({"watch": ["breakout"]}, "REVIEW_VALUES"),
                            ({"decision": "BUY"}, "UNSUPPORTED_ACTION"),
                            ({"forecast": {}}, "review.forecast.1")]:
        f.write_text(json.dumps(dict(review(), **changes)))
        with pytest.raises(ValueError, match=reason):
            forward_log.register(tmp_path, f)
    f.write_text(json.dumps(review()))
    with monkeypatch.context() as m:
        m.setattr(forward_log.time, "time", lambda: T)
        with pytest.raises(ValueError, match="CLOSED"):
            forward_log.register(tmp_path, f)
    assert not list(tmp_path.glob("host-*"))
    forward_log.register(tmp_path, f)
    with pytest.raises(FileExistsError):
        forward_log.register(tmp_path, f)


def test_export_before_write(tmp_path, monkeypatch):
    good = tmp_path/"good.json"
    local.export(tmp_path, good)
    data = json.loads(good.read_text())
    compare(c.SHARE, data, True)
    invalid = deepcopy(data["performance"])
    invalid["production_authorized"] = True
    bad = tmp_path/"bad.json"
    with pytest.raises(c.ContractError, match="share.performance.production_authorized"):
        local.export(tmp_path, bad, invalid)
    assert not bad.exists()


def test_registered_host_contract():
    data = share()
    sample = data["samples"][0]
    sample["host_review"] = dict(review(), registered_at=sample["recorded_at"], plan_hash="a"*64)
    compare(c.SHARE, data, True)
    del sample["host_review"]["forecast"]["12"]
    compare(c.SHARE, data, False)


@pytest.mark.parametrize("text", ['{"PRIVATE":1,"PRIVATE":2}', '{"PRIVATE":NaN}',
                                  '{"schema_version":"PRIVATE"}', '['*1500 + ']'*1500])
def test_cli_sanitizes_errors(text, tmp_path, monkeypatch, capsys):
    path = tmp_path / "input.json"
    path.write_text(text)
    monkeypatch.setattr(sys, "argv", ["local.py", "validate", "--file", str(path)])
    with pytest.raises(SystemExit) as exc:
        local.main()
    assert exc.value.code == 2
    assert "PRIVATE" not in capsys.readouterr().err


def test_wrong_plan_binding(tmp_path):
    p = plan()
    p["analysis_id"] = "CMISS-ffffffffffff"
    recorder.write(tmp_path/(KEY+".json.gz"), dict(split="evaluation", analysis=dict(forward_plan=p)))
    f = tmp_path/"review.json"
    f.write_text(json.dumps(review()))
    with pytest.raises(ValueError, match="NO_PLAN"):
        forward_log.register(tmp_path, f)
    assert not list(tmp_path.glob("host-*"))
