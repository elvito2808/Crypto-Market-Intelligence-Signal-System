# M-05 — evidence synthesis and conditional report

**Current state: IN PROGRESS (initial offline implementation delivered 2026-12-20).**

M-04 is **ACCEPTED / CLOSED** per `docs/m04-acceptance.md`. Historical reviewer identity or Codex host access-trace limitations are not M-05 project-execution blockers. Functional evidence/identity quality protections remain mandatory for actual analysis and signals.

## First implemented increment

- `tools/m05_synthesis.py` provides `build_report(request, plan, reference_venue=None)`.
- Input is a genuine `M-04` pre-analysis plan plus the original observation inventory. The function reruns `tools.m04_contract.validate_plan` and **rejects** forged identity approval, stale or invalid selected evidence, illegal signal claims, inconsistent lineage, and claims that analysis was already executed.
- Output follows the proposed `docs/architecture.md` report shape: asset, UTC time, horizon, evidence refs, complete source coverage/outcomes, eight domain-assessment placeholders, missing requirements, limitations, and explicit `NO_SIGNAL`; no entry/invalidation/stop/targets, ungrounded indicators or market prediction.
- A requested, registered but unavailable reference venue is marked `REFERENCE_VENUE_UNAVAILABLE`; an unknown venue raises `UNKNOWN_REFERENCE_VENUE`. Retrieval is never represented as analysis or tradability.
- This function **does not** generate a conditional BUY/SELL report. That requires an additional independently implemented and tested synthesis path with authenticated instrument identity, complete actual domain assessments, dated/linked observations, conflicts, risk, transaction fees/slippage, and scenario expiry. This safety separation is a functional requirement, not a reinstated M-04 gate.

## Executed tests

- `tests/test_m05_synthesis.py`: **7 tests passed** in Python 3.13.5 using local exact GitHub blob contents (blob SHAs checked): `tools/m05_synthesis.py` `bd8f4e7cdc241d497dbcc16d1cafdc3115c1c17f`, `tests/test_m05_synthesis.py` `cc1c13cfe2a4320c2cc9a2371ca285551ab961c3`.
- Tests: correct NO_SIGNAL report; reference venue unavailable; invalid venue; false identity approval; injected BUY; unexecuted analysis use; stale selected technical observation.
- No live data queries, orders, financial sizing, cost, hosting, or market API usage. **Full repository regression is not claimed rerun.**

## Next M-05 increments

Implement an explicit validated `DomainAssessment` handoff with provenance-backed interpretation and unknown/conflict reconciliation; add a separate conditional-report eligibility gate with offline fixtures and failures. Reuse existing Python 3, JSON and pytest/unittest tools only. Preserve fail-closed output with unverified identity and missing market inputs, and never permit trading execution.
