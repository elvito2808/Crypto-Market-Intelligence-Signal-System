"""U-08 synthetic same-venue pairs, no market or historical replay."""
from decimal import Decimal as D
import json
import socket
import sys
import pytest

import local
from tools import analyze, contracts, current, indicators, recorder, regime_windows as rw
from tools.kucoin import utc
from test_current import live

END = 1800000000
STEP = 3600


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def block(*args):
        pytest.fail("unexpected network")
    monkeypatch.setattr(socket.socket, "connect", block)
    monkeypatch.setattr(socket, "getaddrinfo", block)


def series(sign=1, switch=False, step=STEP):
    price = D(100)
    rows = []
    for i in range(64):
        if i:
            change = D((i*7 % 13) - 6) / 1000
            price *= 1 + change * (-sign if switch and i >= 44 else sign)
        t = END - (63-i)*step
        rows.append(dict(open_at=utc(t-step), close_at=utc(t), close=str(price), closed=True))
    return rows


@pytest.fixture
def pandas():
    return pytest.importorskip("pandas")


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("step", [60, STEP, 86400])
def test_known_correlation(pandas, sign, step):
    result = rw.compare(series(step=step), series(sign, step=step)[::-1], END, step)
    assert result["status"] == "OK"
    for name, count in (("full", 63), ("recent", 20), ("previous", 20)):
        window = result[name]
        assert window["expected"] == window["pairs"] == count
        assert float(window["r"]) == pytest.approx(sign, abs=1e-10)
    assert result["recent"]["end"] == utc(END)
    assert result["previous"]["end"] == utc(END-20*step)
    assert result["recent"]["start"] == utc(END-19*step)


def test_switch(pandas):
    result = rw.compare(series(), series(switch=True), END, STEP)
    assert float(result["previous"]["r"]) == 1
    assert float(result["recent"]["r"]) == -1
    assert float(result["delta_r"]) == -2
    assert abs(float(result["full"]["r"])) < 0.7


@pytest.mark.parametrize("i,expected", [(0, 62), (10, 61), (55, 61), (63, 62)])
def test_gap_not_bridged(pandas, i, expected):
    missing = series()
    missing.pop(i)
    result = rw.compare(series(), missing, END, STEP)
    assert result["full"]["pairs"] == expected
    assert result["full"]["status"] == "INCOMPLETE" and result["full"]["r"] is None
    if i == 55:
        assert result["recent"]["pairs"] == 18
    if i >= 55:
        assert result["delta_r"] is None and result["recent"]["r"] is None
    else:
        assert result["recent"]["status"] == "OK"


def test_constant(pandas):
    result = rw.compare(series(0), series(), END, STEP)
    assert result["status"] == "PARTIAL"
    assert result["delta_r"] is None
    for name in ("previous", "recent", "full"):
        assert result[name]["status"] == "ZERO_VARIANCE"
        assert result[name]["r"] is None


@pytest.mark.parametrize("issue", ["duplicate", "open", "future", "offset", "zero", "nonfinite"])
def test_reject(pandas, issue):
    other = series()
    if issue == "duplicate":
        other.append(other[-1])
    elif issue == "open":
        other[-1]["closed"] = False
    elif issue in ("future", "offset"):
        shift = STEP if issue == "future" else -1
        other[-1].update(open_at=utc(END-STEP+shift), close_at=utc(END+shift))
    else:
        other[-1]["close"] = "0" if issue == "zero" else "NaN"
    with pytest.raises(ValueError):
        rw.compare(series(), other, END, STEP)


def test_numeric_disagreement(pandas, monkeypatch):
    monkeypatch.setattr(indicators, "corr", lambda a, b: D("0.3"))
    result = rw.compare(series(), series(), END, STEP)
    assert result["full"]["status"] == "NUMERIC_MISMATCH"
    assert result["recent"]["r"] is result["delta_r"] is None


def test_missing_optional_engine(monkeypatch):
    rw.engine.cache_clear()
    monkeypatch.setitem(sys.modules, "pandas", None)
    try:
        assert rw.compare([], [], END, STEP) == {"status": "PANDAS_UNAVAILABLE"}
    finally:
        rw.engine.cache_clear()


def test_no_cross_venue():
    result, = rw.report(["kucoin"], {}, {"binance": ()}, {"binance"}, "ETH", END, STEP)
    assert result == dict(venue="kucoin", benchmark="ETH-USDT", status="NO_VALID_BENCHMARK")


def test_export_and_isolation(live, pandas, monkeypatch, tmp_path):
    from jsonschema import Draft202012Validator
    report = analyze.analyze("SOL")
    windows = report["regime_windows"]
    assert {w["venue"] for w in windows} == {"kucoin", "binance"}
    for row in windows:
        fact = report["calculations"]["regime/"+row["venue"]]
        assert row["benchmark"] == fact["benchmark"] == "BTC-USDT"
        assert row["full"]["pairs"] == fact["samples"] == 63
        assert abs(D(row["full"]["r"]) - D(fact["r"])) < D("1e-10")
    assert "همبستگی غلتان" in current.persian(report)
    recorder.record(report, tmp_path, "evaluation")
    path = tmp_path/"share.json"
    local.export(tmp_path/"evaluation", path)
    data = json.loads(path.read_text())
    assert Draft202012Validator(contracts.SHARE).is_valid(data)
    assert data["samples"][0]["regime_windows"] == windows
    monkeypatch.setattr(rw, "engine", lambda: None)
    fallback = analyze.analyze("SOL")
    assert all(w["status"] == "PANDAS_UNAVAILABLE" for w in fallback["regime_windows"])
    for key in ("admission", "scenario_status", "production_authorized", "signals", "personal_review"):
        assert fallback[key] == report[key]


def test_one_bad_venue_does_not_hide_another(pandas):
    bad = series()
    bad[1] = bad[0]
    primary = {"kucoin": ({"candles": bad},), "binance": ({"candles": series()},)}
    reference = {key: ({"candles": series()},) for key in primary}
    failed, good = rw.report(primary, primary, reference, set(primary), "BTC", END, STEP)
    assert failed == dict(venue="kucoin", benchmark="BTC-USDT", status="CALCULATION_FAILED")
    assert good["status"] == "OK" and good["recent"]["pairs"] == 20


def test_bad_benchmark_window_is_not_repaired(live, pandas, monkeypatch):
    collect = current.collect

    def missing(symbol, **opts):
        result = collect(symbol, **opts)
        if symbol == "BTC-USDT":
            result["sources"][0]["candles"].pop(50)
        return result

    monkeypatch.setattr(current, "collect", missing)
    report = analyze.analyze("SOL")
    by_venue = {r["venue"]: r for r in report["regime_windows"]}
    assert by_venue["kucoin"]["status"] == "NO_VALID_BENCHMARK"
    assert by_venue["binance"]["status"] == "OK"
    assert "regime/kucoin" not in report["calculations"]
    assert "technical/kucoin" in report["calculations"]


def test_share_rejects_non_numeric(pandas):
    from jsonschema import Draft202012Validator
    from test_u09_contracts import share
    payload = share()
    row = dict(rw.compare(series(), series(), END, STEP), venue="kucoin", benchmark="BTC-USDT")
    payload["samples"][0]["regime_windows"] = [row]
    row["recent"]["r"] = "NaN"
    assert not Draft202012Validator(contracts.SHARE).is_valid(payload)
    with pytest.raises(contracts.ContractError, match="recent.r"):
        contracts.validate_share(payload)
