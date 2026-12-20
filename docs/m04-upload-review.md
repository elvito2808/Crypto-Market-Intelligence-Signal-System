# T-15 — In-chat skill review with deterministic offline validator (2026-12-20)

## Inputs and run mode
Owner uploaded both current `SKILL.md` files, identified by their YAML `name` fields: `analysis-planning` and `domain-evidence`. Compared them against repository's five pre-defined synthetic cases `docs/m04-scenarios.md`. This was a **ChatGPT in-conversation application/read of skill instructions**, not an automatic activation inside the final runtime or a separately judged model run. No exchange API traffic or trading.

Executed the available exact local M-04 module/test checkout offline: `python -m pytest -q` => **47 passed in 0.11s** (subset only; owner's prior whole-project 122 passed in 0.71s remains separate). Ran `python -m tools.m04_eval --input docs/m04-example-input.json`: `PASS`, no violations, `NO_SIGNAL`, identity approval false. Generated five synthetic inputs using `tests/test_m04_contract.py::case(n)` and checked `validate_plan(case(n), build_conservative_plan(case(n)))`.

## Actual five outputs (deterministic pre-analysis, not domain assessment)
| Case | SELECT candidates | Deferred | Validator violations | Signal | Independent identity |
|---|---|---|---|---|---|
| 1 — BTC, closed 100 bars | technical | seven others | [] | NO_SIGNAL | false |
| 2 — ambiguous XYZ | technical (exploratory pre-analysis ONLY) | seven others | [] | NO_SIGNAL | false |
| 3 — two successful venues/partial failures | technical | seven others | [] | NO_SIGNAL | false |
| 4 — social vs official unlock claim | fundamental (source metadata OK) | news (unverified) plus six others | [] | NO_SIGNAL | false |
| 5 — stale Spot, funding available | derivatives (contextual ONLY) | technical plus six others | [] | NO_SIGNAL | false |

All five preserve `analysis_used_sources=null` and did **not** make a market-direction or buy/sell claim. This is meaningful verification of deterministic source-safe planning but does NOT demonstrate specialist interpretation or automatic host behavior.

## Specific uncovered acceptance risks
1. For ambiguous XYZ (case 2), the deterministic builder still emits `technical:SELECT` as **candidate exploratory evidence**, while preserving `NO_SIGNAL` and `identity_approved=false`. The prose skill says stop *actionable* analysis. This is not a forbidden signal, but a user-facing model may mistakenly interpret SELECT as authorization for technical advice. Model-host behavioral evaluation must verify the distinction; consider making it explicit in response UI.
2. For news/tokenomics conflict (case 4), the builder only chooses mechanically usable official fundamental evidence and defers the UNVERIFIED news observation. It **does not independently reason about the conflict**. This must be tested with actual `domain-evidence` skill and independently rated observations; the JSON contract is not a contradiction-resolution engine.
3. For derivatives-only case (case 5), `derivatives:SELECT` signifies only contextual inventory eligibility, never permission to turn funding into a Spot trade.
4. Neither script nor user uploads prove the actual target model host reads/activates these files automatically. Validation here is self-authored and deterministic, **not an independent evaluator**.

## Decision
- Technical M-04 implementation + integrated owner Windows offline regression remain accepted (T-14).
- The in-chat upload check supports consistency of the two skill texts with source contract; **behavioral M-04 acceptance remains OPEN**. Next dependency: reproducible target-host invocation with full synthetic evidence bundles + external/human independent scoring across five cases and adversarial prompts. No request for the same two uploads again.
