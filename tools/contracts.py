"""Fixed local Draft 2020-12 contracts. No user schemas or remote resolution."""
import re

DRAFT = "https://json-schema.org/draft/2020-12/schema"
VERSION = "cmiss-share-v1"
PROTOCOL = "spot-forward-v1"
TEXT = {"type": "string", "minLength": 1}
ID = {**TEXT, "pattern": "^CMISS-[0-9a-f]{12}$", "maxLength": 18}
OBJECT = {"type": "object"}
FALSE = {"const": False}


def record(fields, required=None, *, closed=True):
    return {"type": "object", "properties": fields,
            "required": list(fields) if required is None else required.split(),
            "additionalProperties": not closed}


def array(item, **rules):
    return {"type": "array", "items": item, **rules}


REVIEW = {"$schema": DRAFT, **record({
    "analysis_id": ID,
    "decision": {"enum": ["WAIT", "INSUFFICIENT_DATA", "BUY", "EXIT"]},
    "forecast": record({h: {"enum": ["UP", "DOWN", "RANGE", "UNKNOWN"]}
                        for h in ("1", "3", "6", "12")}),
    "watch": array({"enum": ["breakout", "breakdown", "pullback", "range"]},
                   uniqueItems=True),
    "reasons": array({"enum": "TREND VOLUME SUPPORT MOMENTUM LIQUIDITY NEWS MACRO DERIVATIVES SUPPLY NETWORK RISK GAPS".split()},
                     minItems=1, uniqueItems=True)
})}

HOST = record({**REVIEW["properties"], "registered_at": TEXT,
               "plan_hash": {**TEXT, "pattern": "^[0-9a-f]{64}$", "maxLength": 64}})
HOST["type"] = ["object", "null"]
PLAN = record({"version": {"enum": ["conditional-v1", "conditional-v2"]},
               "status": {"enum": ["FROZEN", "INSUFFICIENT_DATA"]},
               "analysis_id": ID, "baseline": record({"version": {"const": "conditional-v1"}},
                                                     closed=False)},
              "version status", closed=False)
SIGNAL = record({"signal_id": TEXT, "side": {"enum": ["BUY", "EXIT"]},
                 "scope": {"const": "RESEARCH_ONLY"}, "venue": TEXT}, closed=False)
STAMP = {"type": ["string", "null"], "pattern": r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?Z$"}
REF = {"type": "string", "pattern": "^news/(release|project_updates|news|wire|secondary)#[0-9]+$"}
NOTE = record({
    "ref": REF, "duplicate_of": REF, "published": STAMP, "updated": STAMP,
    "retrieved_at": STAMP, "event_at": STAMP,
    "amount": {"type": "string", "pattern": "^[0-9]{1,22}([.][0-9]{1,18})?$"},
    "unit": {"type": "string", "pattern": "^[A-Z0-9]{2,10}$"},
    "topics": array({"enum": "economic security legal regulation supply network adoption".split()}),
    "supply_check": {"enum": "MATCH CONFLICT NO_API_MATCH MISSING_PUBLICATION INVALID_EVENT_TIME UNIT_OR_AMOUNT_MISMATCH AMBIGUOUS_OR_INCOMPLETE".split()},
    "status": {"enum": "NO_BODY TOO_LARGE EXTRACTOR_UNAVAILABLE EXTRACTION_FAILED NO_TEXT EXTRACTED DUPLICATE UNBOUND_ASSET INVALID_TIME".split()},
}, "ref published updated retrieved_at status")
SOURCE_REVIEW = record({"asset": {"type": "string", "pattern": "^[A-Z0-9]+-USDT$"},
                        "cmc_id": {"type": "integer"}, "scope": {"const": "HOST_REVIEW_ONLY"},
                        "truncated": {"type": "boolean"}, "notes": array(NOTE)})
CORRELATION = {"type": ["string", "null"], "pattern": r"^-?[0-9]+(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?$"}
WINDOW = record({"start": STAMP, "end": STAMP, "pairs": {"type": "integer"},
                 "expected": {"enum": [20, 63]}, "r": CORRELATION,
                 "status": {"enum": ["OK", "INCOMPLETE", "ZERO_VARIANCE", "NUMERIC_MISMATCH"]}})
REGIME = record({"venue": {"enum": ["kucoin", "binance", "okx", "gate", "coinbase"]},
                 "benchmark": {"enum": ["BTC-USDT", "ETH-USDT"]},
                 "status": {"enum": ["OK", "PARTIAL", "NO_VALID_BENCHMARK",
                                     "PANDAS_UNAVAILABLE", "CALCULATION_FAILED"]},
                 "delta_r": CORRELATION, "full": WINDOW, "recent": WINDOW, "previous": WINDOW},
                "venue benchmark status")
COUNT = {"type":"integer"}
BETA = record({"n":COUNT,"status":{"enum":["OK","INSUFFICIENT_SAMPLE","ZERO_VARIANCE"]},
               "value":CORRELATION})
BTC_WINDOW = record({"hours":{"enum":[6,12,24,72,168,720,2160]},"start":STAMP,"end":STAMP,
                     "pairs":COUNT,"status":{"enum":["OK","INCOMPLETE","ZERO_VARIANCE"]},
                     "previous_pairs":COUNT,
                     **dict.fromkeys("pearson previous_pearson delta_pearson spearman ratio relative_pct excess_pp".split(),CORRELATION),
                     **dict.fromkeys(("beta","upside","downside"),BETA)}, "hours start end pairs status")
BTC_FRAME = record({"interval":{"enum":"1m 5m 15m 1h 4h 1d 1w".split()},"start":STAMP,"end":STAMP,
                    "status":{"enum":["OK","INCOMPLETE"]},"direction":{"enum":["UP","DOWN","RANGE"]},
                    "strength":{"enum":["NORMAL","STRONG"]},"volatility":{"enum":["NORMAL","HIGH","UNKNOWN"]},
                    **dict.fromkeys("close adx14 return_volatility20_pct ema20 atr14 rsi14 macd_histogram return_pct relative_volume prior_high20 prior_low20".split(),CORRELATION)},
                   "interval start end status")
LAG_ROW = record({"minutes":{"enum":[0,1,5,15,30,60,120,240]},
                  "btc_leads":CORRELATION,"asset_leads":CORRELATION})
LAG_TABLE = record({"frame":{"enum":["1m","5m","1h"]},"pairs":COUNT,
                    "status":{"enum":["INCOMPLETE","OK","ZERO_VARIANCE"]},"rows":array(LAG_ROW)})
RESIDUAL = record({"status":{"enum":["INCOMPLETE","OK","ZERO_VARIANCE"]},
                   "participation":{"enum":["UNKNOWN","SUPPORTED","WEAK","MIXED"]},
                   "training_pairs":{"const":72},"lagging_rally":{"type":"boolean"},
                   **dict.fromkeys("alpha_pct beta btc_pct asset_pct fitted_pct residual_pp standardized".split(),
                                   CORRELATION)}, "status")
BTC_RESPONSE = record({"lags":array(LAG_TABLE),"residual":RESIDUAL})
BTC_CONTEXT = record({"version":{"const":"btc-context-v1"},"scope":{"const":"DESCRIPTIVE_ONLY"},
                      "venue":{"const":"kucoin"},"benchmark":{"const":"BTC-USDT"},"as_of":STAMP,
                      "dependency":{"enum":["SELF","PAIRED_HOURLY"]},
                      "regime":{"enum":"UNCERTAIN BULLISH BEARISH STRONG_BULLISH STRONG_BEARISH RANGE BULLISH_RECOVERY PULLBACK".split()},
                      "frames":array(BTC_FRAME),"windows":array(BTC_WINDOW),
                      "response":BTC_RESPONSE},
                     "version scope venue benchmark as_of dependency regime frames windows")
SHOCK = record({"btc_pct":{"enum":["-0.5","-1","-2","-3","-5"]},
                "adverse_pct":CORRELATION,"reaches_stop":{"type":["boolean","null"]}})
BTC_RISK = record({"status":{"enum":["OK","MISSING_BETA"]},"scope":{"const":"REVIEW_ONLY"},
                   "downside_beta":CORRELATION,"negative_hours":{"type":["integer","null"]},
                   "stop_status":{"enum":"NO_RECORDED_BUY REVIEW_DUE INVALID_REFERENCE COMPARED MISSING_BETA".split()},
                   "stop_distance_pct":CORRELATION,"scenarios":array(SHOCK),
                   "existing_holding_review":{"enum":"UNCONFIRMED PRIORITY_REVIEW WATCH NO_ALERT".split()},
                   **dict.fromkeys(("btc_bearish","weak_both_frames","high_volatility"),{"type":"boolean"})})
SAMPLE = record({
    "btc_risk":BTC_RISK,
    "btc_context": BTC_CONTEXT,
    "regime_windows": array(REGIME),
    "source_review": SOURCE_REVIEW,
    "analysis_id": ID, "recorded_at": TEXT, "asset": TEXT, "interval": TEXT,
    "production_authorized": FALSE,
    "scenario_status": {"enum": ["NO_SIGNAL", "RESEARCH_BUY", "RESEARCH_EXIT"]},
    "signals": array(SIGNAL), "forward_plan": PLAN,
    "host_review": HOST,
    "gaps": array({}), "conflicts": array({}), "source_counts": OBJECT, "source_grades": OBJECT, "stages_with_errors": array(TEXT),
    **dict.fromkeys("sources review domains observations venues personal_review forward_result "
                    "kucoin_cost cache_usage cache_windows comparison alternative_evidence".split(), OBJECT),
    **dict.fromkeys("admission reason as_of window_end decision_reason supplemental_interval".split(),
                    {"type": ["string", "null"]}),
    "unmeasured_due": {"type": ["integer", "null"]},
}, "analysis_id recorded_at scenario_status signals sources review domains observations")
SUMMARY = record({"descriptive_only": {"const": True}, "overlap_possible": {"const": True},
                  "groups": OBJECT, "direction": OBJECT, "paired_direction": OBJECT,
                  "paired_scenarios": OBJECT, "observations": OBJECT},
                 "descriptive_only overlap_possible groups direction", closed=False)
PERFORMANCE = record({"protocol": {"const": PROTOCOL}, "production_authorized": FALSE,
                      "independently_validated": FALSE}, closed=False)
FIELDS = {"protocol": {"const": PROTOCOL}, "independent_proof": FALSE,
          "samples": array(SAMPLE), "performance": PERFORMANCE, "forward_summary": SUMMARY}
LEGACY = {"$schema": DRAFT, **record(FIELDS, "protocol independent_proof samples performance")}
SHARE = {"$schema": DRAFT, **record({**FIELDS, "schema_version": {"const": VERSION}})}


class ContractError(ValueError):
    """Only trusted field names and array offsets can appear in diagnostics."""


_TYPES = {"array": list, "object": dict, "string": str, "null": type(None), "integer": int, "boolean": bool}
_RULES = {"$schema", "type", "properties", "required", "additionalProperties",
          "items", "minItems", "uniqueItems", "minLength", "maxLength", "pattern",
          "const", "enum"}


def _check(rule, value, path):
    # Fixed portable subset for the stdlib CLI, cross-checked by test_u09_contracts.
    if rule.keys() - _RULES:
        raise RuntimeError("UNSUPPORTED_LOCAL_SCHEMA")
    kinds = rule.get("type", [])
    if isinstance(kinds, str):
        kinds = [kinds]
    if kinds and not any(type(value) is _TYPES[k] or
                         (k == "integer" and isinstance(value, float) and value.is_integer())
                         for k in kinds):
        raise ContractError(path + " type")
    if "const" in rule and (type(value) is not type(rule["const"]) or value != rule["const"]):
        raise ContractError(path + " const")
    if "enum" in rule and value not in rule["enum"]:
        raise ContractError(path + " enum")
    if isinstance(value, dict):
        fields = rule.get("properties", {})
        for key in rule.get("required", []):
            if key not in value:
                raise ContractError(path + "." + key + " required")
        if rule.get("additionalProperties") is False and value.keys() - fields.keys():
            raise ContractError(path + " unexpected field")
        for key, child in fields.items():
            if key in value:
                _check(child, value[key], path + "." + key)
    elif isinstance(value, list) and "items" in rule:
        if len(value) < rule.get("minItems", 0):
            raise ContractError(path + " minItems")
        for i, item in enumerate(value):
            _check(rule["items"], item, f"{path}[{i}]")
        if rule.get("uniqueItems") and len(set(value)) != len(value):
            raise ContractError(path + " duplicate")
    elif isinstance(value, str):
        if not rule.get("minLength", 0) <= len(value) <= rule.get("maxLength", len(value)):
            raise ContractError(path + " length")
        if "pattern" in rule and not re.search(rule["pattern"], value):
            raise ContractError(path + " pattern")


def validate_review(value):
    _check(REVIEW, value, "REVIEW_VALUES review")


def validate_share(value, *, allow_legacy=False):
    legacy = allow_legacy and isinstance(value, dict) and "schema_version" not in value
    _check(LEGACY if legacy else SHARE, value, "share")
    return "legacy" if legacy else VERSION
