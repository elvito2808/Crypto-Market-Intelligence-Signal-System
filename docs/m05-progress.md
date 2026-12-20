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

## Second implemented increment — offline assessments (2026-12-20 UTC)

- Added `tools/m05_assessments.py` with `build_assessed_report`. It validates eight `DomainAssessment` handoffs against selected M-04 evidence, actual recorded source outcomes, provenance locators, UTC freshness, applicability, relevance, direction, per-observation source views, uncertainty and explicit limitations. Used-in-analysis sources are distinct from successfully retrieved sources. Opposing source/domain views are recorded as conflicts and block conditional status; high/unknown uncertainty blocks it as well.
- Preserved `tools/m05_synthesis.py` as its legacy NO_SIGNAL-only interface. The new function never fetches live data, places orders, or assumes that M-04 selection constitutes analysis.
- A conditional Spot BUY **hypothesis** is produced only when the caller provides performed, evidence-linked technical and liquidity assessments, complete synthetic scenario levels/trigger/stop/target/cost/expiry, a successful and actually used reference venue, and a **trusted runtime-supplied identity_verifier** that authenticates a supplied attestation. Bare identity flags/attestations do not pass. A missing verifier and any actual provenance gap yield NO_SIGNAL. A verifier is an interface boundary; **no production verifier is implemented or attested**, and the tests use an explicitly synthetic stub.
- Each scenario checks positive finite Decimal strings, ordering `stop < trigger < target`, estimated fee+slippage against gross reward, and expiry bounded by both evaluation time and 7 days after request as-of. Source evidence also expires relative to evaluation time. This is not a pricing, execution, or risk-model accuracy validation. Zero or single-source situations remain explicit; single-source cases are labeled rather than hidden, in line with D-06/D-07. Independent evidence sufficiency is not inferred solely from venue count.
- Offline execution (local Python/pytest): **25 passed** in 0.06s across the original 7 baseline tests and 18 additional assessment/negative-control tests using a local source copy of the M-04 contract and M-05 synthesis. SHA of local `tools/m04_contract.py` and `tools/m05_synthesis.py` matched GitHub blobs `9a3727533a46062d19e7ad706d40978c006d9fe2` and `bd8f4e7cdc241d497dbcc16d1cafdc3115c1c17f`; SHA of local assessment implementation matched published blob `eb5b68e0aa6535232d11164853b1dc948f457348`. The new test file was also independently constructed/run locally; do not claim a byte-identical GitHub test file or a complete repository regression. No remote CI run is claimed.
- Open M-05 issues: performed domain interpretation is still supplied by the caller, not auto-generated from authenticated live observations; authentic identity-verifier integration, source-locator authenticity, instrument tradability, indicator/risk reference validation, and end-to-end offline reconciliation require separate acceptance. **M-05 remains IN PROGRESS**, M-06 NOT STARTED; no acceptance closure yet. M-04 remains ACCEPTED/CLOSED. No assistant-run online test, live trading, deployment, or new cost.
