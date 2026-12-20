"""M-05 offline evidence handoff (initial increment, NO_SIGNAL-safe).

No market calls, trading actions, synthetic confidence or conditional trade advice.
M-04 plan selection is not evidence that domain interpretation was performed.
"""
from __future__ import annotations

from tools.m04_contract import DOMAINS, validate_plan


def build_report(request: dict, plan: dict, *, reference_venue: str | None = None) -> dict:
    """Return a fail-closed M-05 draft report from a validated M-04 plan.

    The initial M-05 increment implements the NO_SIGNAL path only. A future
    conditional scenario needs separate authenticated identity, real completed
    assessments, risk/cost checks and tests; no part of this function bypasses
    those gates.
    """
    violations = validate_plan(request, plan)
    if violations:
        raise ValueError("M04_PLAN_REJECTED:" + ",".join(violations))

    coverage = plan["coverage"]
    known = set(coverage["registered"])
    if reference_venue is not None and reference_venue not in known:
        raise ValueError("UNKNOWN_REFERENCE_VENUE")
    if reference_venue is not None and reference_venue not in coverage["successful"]:
        # Record the desired venue, but never claim execution readiness.
        venue_issue = "REFERENCE_VENUE_UNAVAILABLE"
    else:
        venue_issue = None

    selected = [x for x in plan["domains"] if x["state"] == "SELECT"]
    missing = ["CANONICAL_IDENTITY_NOT_VERIFIED", "DOMAIN_ASSESSMENTS_NOT_EXECUTED"]
    if not selected:
        missing.append("NO_ELIGIBLE_DOMAIN_EVIDENCE")
    if venue_issue:
        missing.append(venue_issue)

    return {
        "schema_version": "m05-draft-v0.1",
        "asset": plan["asset"],
        "market": plan["market"],
        "as_of": plan["as_of"],
        "horizon": plan["horizon"],
        "reference_venue": reference_venue,
        "source_coverage": coverage,
        "source_outcomes": plan["source_outcomes"],
        "evidence_refs": [
            {"domain": d["domain"], "observation_id": eid}
            for d in selected for eid in d["evidence_ids"]
        ],
        "domain_assessments": [
            {"domain": d, "direction": "unknown", "status": "NOT_EXECUTED",
             "evidence_ids": [], "rationale": "M-04 selected candidates; no M-05 domain interpretation has run."}
            for d in DOMAINS
        ],
        "conflicts": [],
        "missing_data": missing,
        "scenario_status": "NO_SIGNAL",
        "entry_condition": None,
        "invalidation": None,
        "stop": None,
        "targets": None,
        "risk_assumptions": None,
        "expiry": None,
        "limitations": [
            "M-04 pre-analysis candidate evidence is not a completed assessment.",
            "No authenticated identity, actionable market data or trade risk calculation was established.",
            "NO_SIGNAL is not a bearish recommendation.",
        ],
    }
