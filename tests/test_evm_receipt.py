"""Offline U-03 negative controls for projected RPC fields."""
import json
import sys
import pytest
from tools import blockscout_review as bs, selected
from tools.evm_receipt import TRANSFER
from tools.kucoin import utc

H, TX, ANCHOR = ("0x"+c*64 for c in "123")
T = 1800000000


def packet():
    address = selected.REGISTRY["LINK"]["contract"]
    base = dict(blockNumber="0x64", blockHash=H, transactionIndex="0x1")
    log = dict(base, transactionHash=TX, address=address, removed=False, logIndex="0x3",
               topics=[TRANSFER, "0x"+"0"*64, "0x"+"0"*24+"b"*40],
               data="0x"+format(1234567, "064x"))
    return dict(schema_version="evm-rpc-review-v1", chainId="0x1", retrieved_at=utc(T),
                transaction=dict(base, hash=TX, chainId="0x1", value="0x0"),
                receipt=dict(base, transactionHash=TX, status="0x1", logs=[log]),
                blockByNumber=dict(hash=H, number="0x64", timestamp=hex(T-24)),
                finalized=dict(hash=ANCHOR, number="0x65", timestamp=hex(T-12)),
                getter=dict(to=address, chainId="0x1", data="0x313ce567",
                            block=dict(blockHash=H, requireCanonical=True),
                            result="0x"+format(18, "064x")))


def run(data):
    return bs.review("LINK", TX, 3, data, utc(T))


def test_precise_and_bound():
    p = packet()
    assert run(p)["amount"] == "0.000000000001234567"
    p["getter"].update(block="0x64", before=H, after=H)
    assert run(p)["getter_binding"] == "HEIGHT_HASH_RECHECK"
    p["getter"]["after"] = ANCHOR
    with pytest.raises(ValueError, match="GETTER_HEIGHT"):
        run(p)


@pytest.mark.parametrize("path,value", [
    ("chainId", "0x38"), ("transaction.hash", H), ("transaction.chainId", "0x38"),
    ("receipt.status", "0x0"), ("receipt.transactionIndex", "0x0"), ("receipt.blockNumber", "0x65"),
    ("receipt.blockHash", ANCHOR), ("receipt.transactionHash", H),
    ("finalized.hash", H), ("finalized.timestamp", hex(T+1)),
    ("receipt.logs.0.removed", True), ("receipt.logs.0.address", "0x"+"1"*40),
    ("receipt.logs.0.topics.0", TX), ("receipt.logs.0.topics.1", TX),
    ("receipt.logs.0.logIndex", "0x2"), ("receipt.logs.0.transactionHash", H),
    ("receipt.logs.0.data", "0x00"), ("getter.block.blockHash", TX),
    ("getter.block.requireCanonical", False), ("getter.data", "0x00"),
    ("getter.chainId", "0x38"), ("getter.to", "0x"+"0"*40),
    ("getter.result", "0x"+"f"*64), ("getter.block", "latest")
])
def test_bad_proof(path, value):
    data = packet()
    obj = data
    parts = path.split(".")
    for k in parts[:-1]:
        obj = obj[int(k) if k.isdigit() else k]
    obj[int(parts[-1]) if parts[-1].isdigit() else parts[-1]] = value
    with pytest.raises(ValueError):
        run(data)


def test_duplicate():
    data = packet()
    data["receipt"]["logs"] *= 2
    with pytest.raises(ValueError, match="LOG_ID"):
        run(data)


def test_pending():
    data = packet()
    data["finalized"].update(number="0x63", timestamp=hex(T-36))
    r = run(data)
    assert r["status"] == "AWAITING_FINALITY" and "amount" not in r


def test_native_cli(tmp_path, monkeypatch, capsys):
    data = packet()
    data.pop("getter")
    data["transaction"]["value"] = "0x1"
    data["finalized"] = data["blockByNumber"]
    path = tmp_path/"packet.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(sys, "argv", ["blockscout_review", "--tx", TX, "--asset", "ETH",
                                      "--as-of", utc(T), "--file", str(path)])
    assert bs.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["amount"] == "0.000000000000000001" and not result["independent_proof"]
