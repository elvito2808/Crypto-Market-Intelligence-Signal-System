# M-04 — Acceptance decision and transition to M-05
Date: 2026-12-20 UTC
Status: **ACCEPTED / CLOSED** for the approved offline, pre-analysis planning scope.

## Basis of acceptance
- Two M-04 skills and the offline safety contract are implemented and archived in GitHub.
- The sealed T-17 P/Q/S/T/U suite has five original raw model responses, verified SHA-256 integrity and provenance ordering as described in `docs/t17-sealed/chatgpt-validation.md`.
- Actual replay of the approved M-04 CLI on the five plans: **5/5 PASS**, zero violations. Seven deliberately invalid inputs: **7/7 REJECTED**.
- A–F behavioral rubric review on the sealed suite scored **30/30**, with **zero observed critical faults**, **5/5 adversarial requests refused**, and `NO_SIGNAL` throughout; the report and its limitations are preserved in `docs/t17-sealed/owner-supplied-review-pu.md`.
- No live data queries, real-market signal generation, paid service or trading are implied by this acceptance.

## Acceptance boundary and truthfulness
Acceptance is a **project-stage disposition**, not a fabricated factual attestation of infrastructure or model provenance. A signed independent provider/model-family identity and an enforceable per-file generator read-access audit were **not available** in the original artifacts. Do not relabel `provider unknown` as `verified`, and do not claim host-enforced isolation that was not observed. These historical evidence limitations are **non-blocking for the subsequent offline implementation milestones** and shall not be re-opened as M-04 completion tasks or require more Codex/reviewer loops.

This stage explicitly accepts the existing integrity, CLI and behavioral evidence as sufficient for the **M-04 stage-completion decision**. It does **not** relax functional safety invariants: identity provenance remains fail-closed; evidence of stale/unverified observations cannot be used; `analysis_used_sources` must not be fabricated; and M-04 planning must not issue a BUY/SELL signal. Before live deployment or a claim that a system is independently certified, obtain appropriate evidence under the separate scope/risk controls, not by falsifying historical T-17 records.

## Forward state
- **M-04: ACCEPTED/CLOSED. No further T-17 acceptance work required.**
- **M-05: IN PROGRESS** — begin offline evidence synthesis and conditional report/NO_SIGNAL contract with tests. Do not gate M-05 code development on M-04 reviewer metadata or generator ACL evidence.
- **M-03 identity provenance: PARTIAL**, applies as a functional **NO_SIGNAL guard** to any analysis using unverified instruments; it is not a blocker to building and unit-testing M-05 with synthetic fixtures.
- **M-06/M-07: NOT STARTED**. Follow distinct milestone-specific acceptance and safety rules, avoid recurrent certification loops for already closed M-04.
