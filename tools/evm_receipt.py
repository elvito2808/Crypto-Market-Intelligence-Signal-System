"""Offline U-03 verifier for projected public JSON-RPC evidence, never a network client."""
import re

from tools import selected
from tools.kucoin import utc
from tools.m04_contract import _time
from tools.m05_domains import require

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def quantity(raw):
    require(isinstance(raw, str) and re.fullmatch(r"0x(?:0|[1-9a-fA-F][0-9a-fA-F]{0,63})", raw),
            "RPC_QUANTITY")
    return int(raw, 16)


def review_rpc(asset, tx_hash, log_index, data, as_of):
    from tools.blockscout_review import CHAINS, NATIVE, hex_id, uint, units
    profile = selected.REGISTRY[asset]
    chain = CHAINS.get(profile["platform"]) if profile["contract"] else NATIVE.get(asset)
    require(chain and quantity(data["chainId"]) == chain, "CHAIN")
    tx_hash = hex_id(tx_hash)
    block, final = data["blockByNumber"], data["finalized"]
    height, anchor = quantity(block["number"]), quantity(final["number"])
    block_hash, final_hash = hex_id(block["hash"]), hex_id(final["hash"])
    require((height == anchor) == (block_hash == final_hash), "FINALIZED_HASH")
    t, ft = quantity(block["timestamp"]), quantity(final["timestamp"])
    require((t > ft) - (t < ft) == (height > anchor) - (height < anchor), "BLOCK_ORDER")
    require(max(t, ft) <= _time(data["retrieved_at"]).timestamp() <= _time(as_of).timestamp(), "TIME")
    tx, receipt = data["transaction"], data["receipt"]
    require(quantity(tx["chainId"]) == chain, "CHAIN")
    require(hex_id(tx["hash"]) == hex_id(receipt["transactionHash"]) == tx_hash, "TRANSACTION")
    require(quantity(receipt["status"]) == 1, "UNSUCCESSFUL_OR_PENDING")
    index = quantity(tx["transactionIndex"])

    def same_block(row):
        require(hex_id(row["blockHash"]) == block_hash and quantity(row["blockNumber"]) == height
                and quantity(row["transactionIndex"]) == index, "BLOCK_BINDING")

    same_block(tx)
    same_block(receipt)
    result = dict(asset=asset, chain_id=chain, transaction_hash=tx_hash, block=height, block_hash=block_hash,
                  observed_at=utc(t), retrieved_at=data["retrieved_at"], as_of=as_of,
                  finalized_height=anchor, finalized_hash=final_hash, scope="HOST_REVIEW_ONLY",
                  independent_proof=False, production_authorized=False, source="PUBLIC_RPC")
    if profile["contract"]:
        idx = uint(log_index)
        logs = [x for x in receipt["logs"] if quantity(x["logIndex"]) == idx]
        require(len(logs) == 1, "LOG_ID")
        event = logs[0]
        same_block(event)
        require(hex_id(event["transactionHash"]) == tx_hash and event["removed"] is False, "LOG")
        contract = profile["contract"].lower()
        require(hex_id(event["address"], 40) == contract, "ADDRESS")
        topics = event["topics"]
        require(len(topics) == 3 and hex_id(topics[0]) == TRANSFER and
                all(hex_id(x)[2:26] == "0"*24 for x in topics[1:]), "TRANSFER_TOPICS")
        amount = int(hex_id(event["data"]), 16)
        getter = data["getter"]
        require(quantity(getter["chainId"]) == chain and hex_id(getter["to"], 40) == contract
                and getter["data"] == "0x313ce567", "GETTER_BINDING")
        tag = getter["block"]
        if isinstance(tag, dict):
            require(hex_id(tag["blockHash"]) == block_hash and tag["requireCanonical"] is True,
                    "GETTER_HASH")
            binding = "CANONICAL_HASH"
        else:
            require(quantity(tag) == height and hex_id(getter["before"]) == block_hash
                    and hex_id(getter["after"]) == block_hash, "GETTER_HEIGHT")
            binding = "HEIGHT_HASH_RECHECK"
        decimals = uint(int(hex_id(getter["result"]), 16), 255)
        result.update(kind="ERC20_LOG", contract=profile["contract"], log_index=idx,
                      precision_source="RPC_GETTER", getter_binding=binding)
    else:
        require(log_index is None and "getter" not in data, "NATIVE_ONLY")
        amount, decimals = quantity(tx["value"]), 18
        result.update(kind="NATIVE_TX_VALUE", precision_source="WEI")
    if height > anchor:
        return dict(result, status="AWAITING_FINALITY", finality="PENDING")
    return dict(result, status="CONSISTENT_REPORTED_FINALITY", finality="FINALIZED",
                raw=str(amount), decimals=decimals, amount=units(amount, decimals))
