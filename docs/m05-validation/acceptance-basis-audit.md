# M-05 acceptance basis audit — 2026-12-20

Baseline CMISS 1c501bc5d37839a9eedb3f11599c0c3a4e86d1ee; AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c. Documentary audit, not a new test execution or independent certification.

## Authority reconciliation
- AAF quality/quality-policy.md level 3 requires deterministic calculations, reference data/fixtures, boundary cases and independent method/review when needed. Separate context or independently derived arithmetic can support scoped verification. Different provider/environment is mandatory only where specifically required. Level 4 operational readiness is separate.
- AAF AGENTS.md and core/system-principles.md favor one agent and proportional verification; missing necessary independent evidence cannot be declared passed.
- CMISS docs/architecture.md D-01–D-07 and skills/analysis-planning/SKILL.md require adaptive relevance, all eight dispositions, all eligible exchange attempts, explicit reduced single-source coverage, identity and provenance, and NO_SIGNAL on insufficient material evidence. Neither a fixed two-venue success minimum nor eight directional assessments is required. D-08 in .project/status.md places independent venue reference validation in M-06.
- skills/domain-evidence/SKILL.md requires independent provenance checks before actionable synthesis. This is a functional safety condition, not proof that a separate collection organization is universally mandatory for software-stage acceptance.
- docs/m04-acceptance.md distinguishes scoped engineering acceptance from infrastructure attestation; M-04/T-17 remain closed.
- docs/m05-validation/acceptance-matrix.md A3/C2 and integrated execution directive explicitly introduced external producer/reviewer requirements. They remain current recorded criteria until the owner explicitly reconciles them; this audit does not silently waive them.

## Disposition recommendation (owner decision pending)
A1/A2a/B1/B2b/B3a/B3b/C1 retain reported scoped PASS. A2b/A3/B2a/B2c/C2/C3 retain recorded BLOCKED, not converted to PASS. 240 tests and two real NO_SIGNAL replays are reported by Codex; not rerun here. Missing candles or material context in a specific case are correct reasons to withhold a scenario, not by themselves a software defect. No complete authenticated real positive case established.

Q-M05-ACCEPT: owner may explicitly accept M-05 for offline synthesis engineering and safe real-evidence replay scope, carrying unresolved real-data identity/provenance, complete evidence and independent policy validation forward as explicit functional gates and M-06 validation dependencies, or retain the stricter integrated directive and provide external producer/reviewer evidence. Scoped acceptance must not imply real conditional signal readiness, empirical strategy validity, production readiness or independent certification. Preserve all runtime safety gates, M-03 PARTIAL and no trading/cost/deployment. M-05 remains IN PROGRESS pending decision; M-06/M-07 not started. No framework/code changes, no new market requests or tests. No further identical collection/reviewer loops without materially new evidence.
