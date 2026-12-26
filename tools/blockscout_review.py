"""Read-only EVM observations. Validate normalized evidence locally, never fetch or sign."""
import argparse
import json
from pathlib import Path
import re

from tools import selected
from tools.m04_contract import _time
from tools.m05_domains import require

CHAINS = {"ethereum": 1, "arbitrum-one": 42161}
NATIVE = {"ETH": 1, "BNB": 56}
MAX_UINT = (1 << 256) - 1


def uint(value, limit=MAX_UINT):
    if isinstance(value, str):
        require(re.fullmatch(r"0|[1-9][0-9]{0,77}", value), "INVALID_INTEGER")
        value = int(value)
    require(type(value) is int and 0 <= value <= limit, "INVALID_INTEGER")
    return value


def units(amount, decimals):
    """Integer point placement also supports sums beyond the individual uint256 bound."""
    n = uint(decimals, 255)
    require(type(amount) is int and amount >= 0, "INVALID_AMOUNT")
    digits = str(amount).zfill(n + 1)
    if not n:
        return digits
    return (digits[:-n] + "." + digits[-n:]).rstrip("0").rstrip(".")


def hex_id(value, size=64):
    require(isinstance(value, str) and re.fullmatch("0x[0-9a-fA-F]{%d}" % size, value), "INVALID_HEX")
    return value.lower()


def token_event(item, profile):
    token, total = item["token"], item["total"]
    require(profile["contract"] and hex_id(token["address_hash"], 40) == profile["contract"].lower(), "ADDRESS")
    require(token["symbol"] == profile["symbol"] and token["type"] == "ERC-20", "TOKEN")
    precision = uint(total["decimals"], 255)
    require(precision == uint(token["decimals"], 255), "DECIMALS_CONFLICT")
    key = hex_id(item["transaction_hash"]), uint(item["log_index"])
    return key, uint(total["value"]), precision


def sample(items, profile, now):
    """Existing Ethereum feed. Explorer metadata only, not a finalized receipt."""
    require(profile["platform"] == "ethereum", "CHAIN")
    seen = {}
    precision = None
    for item in items:
        require(item.get("removed", False) is False and item.get("event", "Transfer") == "Transfer", "LOG")
        if "chain_id" in item:
            require(uint(item["chain_id"]) == 1, "CHAIN")
        key, amount, n = token_event(item, profile)
        require(precision in (None, n), "DECIMALS_CONFLICT")
        precision = n
        stamp = _time(item["timestamp"]).timestamp()
        require(stamp <= now, "FUTURE_TRANSFER")
        entry = (stamp, amount, item.get("block_hash"), item.get("from"), item.get("to"))
        require(key not in seen or seen[key] == entry, "CONFLICTING_LOG")
        seen[key] = entry
    valid = [row for row in seen.values() if now - row[0] <= 86400]
    require(valid, "NO_TRANSFERS")
    return max(row[0] for row in valid), dict(
        sample_count=len(valid), sample_volume=units(sum(row[1] for row in valid), precision),
        unit=profile["symbol"], chain_id=1, decimals=precision, finality="UNKNOWN",
        precision_source="EXPLORER_METADATA")


def review(asset, tx_hash, log_index, evidence, as_of):
    if evidence["schema_version"] == "evm-rpc-review-v1":
        from tools.evm_receipt import review_rpc
        return review_rpc(asset, tx_hash, log_index, evidence, as_of)
    profile = selected.REGISTRY[asset]
    chain = CHAINS.get(profile["platform"]) if profile["contract"] else NATIVE.get(asset)
    require(chain is not None, "UNSUPPORTED_CHAIN")
    require(evidence["schema_version"] == "blockscout-review-v1", "SCHEMA")
    tx, block = evidence["transaction"], evidence["block"]
    tx_hash = hex_id(tx_hash)
    require(uint(tx["chain_id"]) == uint(block["chain_id"]) == chain, "CHAIN")
    require(hex_id(tx["hash"]) == tx_hash, "TRANSACTION")
    require(tx["status"] == "ok", "UNSUCCESSFUL_OR_PENDING")
    height = uint(block["height"])
    block_hash = hex_id(block["hash"])
    require(uint(tx["block_number"]) == height and hex_id(tx["block_hash"]) == block_hash, "BLOCK")
    require(block["canonical"] is True, "NONCANONICAL_OR_UNKNOWN")
    require(block["finality"] in ("FINALIZED", "PENDING", "UNKNOWN"), "FINALITY")
    require(_time(block["timestamp"]) <= _time(evidence["retrieved_at"]) <= _time(as_of), "TIME")
    result = dict(asset=asset, chain_id=chain, block=height, block_hash=block_hash,
                  transaction_hash=tx_hash, observed_at=block["timestamp"], as_of=as_of,
                  retrieved_at=evidence["retrieved_at"], finality=block["finality"],
                  scope="HOST_REVIEW_ONLY", independent_proof=False, production_authorized=False)
    if profile["contract"]:
        event, getter = evidence["transfer"], evidence["getter"]
        require(event["event"] == "Transfer" and event["removed"] is False, "LOG")
        require(uint(event["chain_id"]) == chain and hex_id(event["block_hash"]) == block_hash, "LOG_BLOCK")
        require(_time(event["timestamp"]) == _time(block["timestamp"]), "LOG_TIME")
        key, amount, decimals = token_event(event, profile)
        require(key == (tx_hash, uint(log_index)), "LOG_ID")
        require(getter["method"] == "decimals()" and uint(getter["chain_id"]) == chain
                and hex_id(getter["contract"], 40) == profile["contract"].lower()
                and hex_id(getter["block_hash"]) == block_hash, "GETTER_BINDING")
        require(uint(getter["result"], 255) == decimals, "DECIMALS_CONFLICT")
        result.update(kind="ERC20_LOG", contract=profile["contract"], log_index=key[1],
                      precision_source="REPORTED_GETTER")
    else:
        require(log_index is None and "transfer" not in evidence and "getter" not in evidence, "NATIVE_ONLY")
        amount, decimals = uint(tx["value"]), 18
        result.update(kind="NATIVE_TX_VALUE", precision_source="WEI")
    if block["finality"] != "FINALIZED":
        return dict(result, status="AWAITING_FINALITY")
    return dict(result, status="CONSISTENT_REPORTED_FINALITY", raw=str(amount),
                decimals=decimals, amount=units(amount, decimals))


def main():
    from tools.analyze import decode
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", choices=sorted(selected.REGISTRY), required=True)
    parser.add_argument("--tx", required=True)
    parser.add_argument("--log-index")
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as stream:
            raw = stream.read(65537)
        require(len(raw) <= 65536, "SIZE")
        evidence = decode(raw.decode("utf-8-sig"))
        result = review(args.asset, args.tx, args.log_index, evidence, args.as_of)
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, RecursionError, IndexError) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_]{1,48}", str(exc)) else "INVALID_INPUT"
        print(json.dumps(dict(status="REJECTED", reason=reason)))
        return 2
    print(json.dumps(result))
    return 0 if result["status"] == "CONSISTENT_REPORTED_FINALITY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
