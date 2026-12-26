"""Public-data shapes synthesized offline. No RPC, explorer or plugin calls."""
from copy import deepcopy
from decimal import localcontext
from fractions import Fraction
import json
import socket
import sys
import pytest

import local
from tools import analyze, blockscout_review as bs, current, recorder, selected
from test_current import at, live

TX = "0x" + "ab"*32
BLOCK = "0x" + "12"*32


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args):
        pytest.fail("unexpected network")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def evidence(asset="LINK"):
    p = selected.REGISTRY[asset]
    chain = 42161 if asset == "ARB" else 56 if asset == "BNB" else 1
    tx = dict(chain_id=chain, hash=TX, status="ok", block_hash=BLOCK,
              block_number=100, value="1000000000000000001")
    block = dict(chain_id=chain, height=100, hash=BLOCK, timestamp=at(-30),
                 canonical=True, finality="FINALIZED")
    packet = dict(schema_version="blockscout-review-v1", retrieved_at=at(-1),
                  transaction=tx, block=block)
    if p["contract"]:
        token = dict(address_hash=p["contract"], symbol=asset, type="ERC-20", decimals="18")
        packet["transfer"] = dict(chain_id=chain, event="Transfer", transaction_hash=TX,
                                  block_hash=BLOCK, log_index=2, timestamp=at(-30), removed=False,
                                  token=token, total=dict(value="500000000000000000000", decimals=18))
        packet["getter"] = dict(chain_id=chain, contract=p["contract"], block_hash=BLOCK,
                                method="decimals()", result=18)
    return packet


@pytest.mark.parametrize("asset", ["LINK", "UNI", "ARB", "ETH", "BNB"])
def test_profile(asset):
    packet = evidence(asset)
    native = asset in ("ETH", "BNB")
    r = bs.review(asset, TX, None if native else 2, packet, at())
    assert r["amount"] == ("1.000000000000000001" if native else "500")
    assert r["status"] == "CONSISTENT_REPORTED_FINALITY"
    assert not r["independent_proof"] and not r["production_authorized"]
    assert r["chain_id"] == (42161 if asset == "ARB" else 56 if asset == "BNB" else 1)


@pytest.mark.parametrize("n", [0, 6, 18, 255])
@pytest.mark.parametrize("amount", [0, 1234567, 2**256-1])
def test_exact_units(amount, n):
    with localcontext() as ctx:
        ctx.prec = 5
        assert Fraction(bs.units(amount, n)) == Fraction(amount, 10**n)


@pytest.mark.parametrize("value", [True, -1, 256, "1.5", 18.0, "", None, "1e2"])
def test_bad_precision(value):
    with pytest.raises(ValueError):
        bs.units(1, value)


@pytest.mark.parametrize("path,value", [
    ("transaction.chain_id", 42161), ("block.chain_id", 56), ("transaction.hash", BLOCK),
    ("transaction.status", "error"), ("block.hash", TX), ("block.height", 99),
    ("block.canonical", False), ("block.finality", "100 confirmations"),
    ("transfer.chain_id", 56), ("transfer.event", "Approval"), ("transfer.removed", True),
    ("transfer.token.symbol", "UNI"), ("transfer.token.address_hash", "0x"+"33"*20),
    ("transfer.transaction_hash", BLOCK), ("transfer.timestamp", at()), ("transfer.log_index", 3),
    ("transfer.total.decimals", 6), ("transfer.total.value", str(2**256)),
    ("getter.contract", "0x"+"ab"*20), ("getter.chain_id", 42161),
    ("getter.block_hash", TX), ("getter.result", 6), ("getter.method", "symbol()"),
    ("retrieved_at", at(1)), ("retrieved_at", at(-60))
])
def test_mismatch(path, value):
    data = evidence()
    obj = data
    for part in path.split(".")[:-1]:
        obj = obj[part]
    obj[path.split(".")[-1]] = value
    with pytest.raises(ValueError):
        bs.review("LINK", TX, 2, data, at())


@pytest.mark.parametrize("finality", ["UNKNOWN", "PENDING"])
def test_not_final(finality):
    data = evidence()
    data["block"]["finality"] = finality
    result = bs.review("LINK", TX, 2, data, at())
    assert result["status"] == "AWAITING_FINALITY"
    assert "amount" not in result and "raw" not in result


def test_reject_substitutions():
    with pytest.raises(ValueError, match="UNSUPPORTED_CHAIN"):
        bs.review("SOL", TX, None, evidence(), at())
    with pytest.raises(ValueError, match="NATIVE_ONLY"):
        bs.review("ETH", TX, 2, evidence(), at())


def test_exact_sample():
    first = evidence()["transfer"]
    second = deepcopy(first)
    second["log_index"] = "3"
    second["total"]["value"] = str(2**256-1)
    duplicate = dict(first, log_index="2")
    _, result = bs.sample([first, second, duplicate], selected.REGISTRY["LINK"], bs._time(at()).timestamp())
    assert result["sample_count"] == 2 and result["finality"] == "UNKNOWN"
    assert Fraction(result["sample_volume"]) == 500 + Fraction(2**256-1, 10**18)
    second["log_index"] = 2
    with pytest.raises(ValueError, match="CONFLICTING_LOG"):
        bs.sample([first, second], selected.REGISTRY["LINK"], bs._time(at()).timestamp())


def test_cli(tmp_path, monkeypatch, capsys):
    source = tmp_path/"packet.json"
    monkeypatch.setattr(sys, "argv", ["blockscout_review", "--tx", TX, "--asset", "LINK",
                                      "--as-of", at(), "--log-index", "2", "--file", str(source)])
    packet = evidence()
    source.write_text(json.dumps(packet))
    assert bs.main() == 0
    assert json.loads(capsys.readouterr().out)["amount"] == "500"
    del packet["getter"]
    source.write_text(json.dumps(packet))
    assert bs.main() == 2
    assert json.loads(capsys.readouterr().out)["status"] == "REJECTED"
    source.write_text('{"PRIVATE": 1, "PRIVATE": 2}')
    assert bs.main() == 2
    assert "PRIVATE" not in capsys.readouterr().out


@pytest.mark.parametrize("conflict", [False, True])
def test_transfer_to_share(live, tmp_path, monkeypatch, conflict):
    p = selected.REGISTRY["LINK"]
    fetch = current.fetch

    def adapter(urls):
        records, data = fetch(urls)
        data["project"].update(id="chainlink", symbol="link", asset_platform_id="ethereum",
                               platforms={"ethereum": p["contract"]},
                               tickers=[dict(base="LINK", target="USDT", market=dict(identifier="kucoin"),
                                             is_stale=False, is_anomaly=False)])
        data["meta_kucoin"]["data"].update(symbol="LINK-USDT", baseCurrency="LINK")
        if "transfers" in urls:
            data["transfers"] = dict(items=[evidence()["transfer"]])
        if "explorer" in urls:
            records["explorer"]["server_date"] = "Sun, 20 Dec 2026 12:00:00 GMT"
            data["explorer"] = dict(address_hash=p["contract"], symbol="LINK", type="ERC-20",
                                    decimals=6 if conflict else 18, total_supply=str(2**256-1))
        return records, data

    monkeypatch.setattr(current, "fetch", adapter)
    report = analyze.analyze("LINK")
    facts = report["calculations"]
    if conflict:
        for name in ("transfers", "explorer"):
            assert "on_chain/"+name not in facts
            assert report["provenance"][name]["excluded"] == "DECIMALS_CONFLICT"
        return
    assert Fraction(facts["on_chain/explorer"]["supply"]) == Fraction(2**256-1, 10**18)
    assert "فروش احراز نشده" in current.persian(report)
    recorder.record(report, tmp_path, "evaluation")
    path = tmp_path/"share.json"
    local.export(tmp_path/"evaluation", path)
    raw = path.read_text()
    row = json.loads(raw)["samples"][0]["observations"]["on_chain/transfers"]
    assert row["sample_volume"] == "500" and row["finality"] == "UNKNOWN"
    assert TX not in raw and BLOCK not in raw
