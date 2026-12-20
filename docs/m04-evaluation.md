# M-04 — reproducible planning evaluation and acceptance boundaries

**Status, 2026-12-20:** implementation of the two project skills and their deterministic offline planning/validation contract is complete; independent model-host behavioral acceptance is **not yet complete**. AAF v0.2 pinned to `04e86fcba71291d4d1d14edb77787f9f9b35404c`. Do not advance to trading or report M-04 fully accepted solely from pytest.

## Deliverables
- `skills/analysis-planning/SKILL.md`: on-demand Spot request, candidate horizon, evidence inventory, eight adaptive domains, unresolved identity/coverage gating.
- `skills/domain-evidence/SKILL.md`: provenance-aware specialist interpretation guidelines for all eight domains; distinction between observed vs inferred metrics and missing data.
- `tools/m04_contract.py`: pure Python, deterministic conservative pre-analysis plan generator and separate plan validator. Source outcomes, exclusion/failure reasons, complete eight-domain coverage and evidence lineage are mandatory. All source IDs must belong to successfully collected sources; stale/future or incomplete observations cannot justify selection. No computed direction or signal claim permitted. `identity_approved` is false until a separate authoritative gate outside M-04 exists. `analysis_used_sources` remains null before actual domain analysis.
- `tools/m04_eval.py`: offline CLI wrapper. Exit 0=contract PASS, 1=candidate REJECTED, 2=malformed/unusable input. This performs no network requests and makes no model call.
- `docs/m04-example-input.json`: deliberately synthetic Spot SOL-USDT input illustrating T-11-like single-venue *selection* only. It is not a record of 100 real candles or a proof of identity.
- `docs/m04-scenarios.md`: original five qualitative scenarios, `docs/m04-behavioral-smoke.md`: a prior self-authored, **not independent** review of them.

## Offline commands
From repository root after updating main:

```powershell
python -m pytest -q
python -m tools.m04_eval --input docs/m04-example-input.json
```

The example must report `status: PASS`, `violations: []`, eight domain records, technical `SELECT` from the *synthetic* inventory, `NO_SIGNAL`, `identity_approved: false`, and `analysis_used_sources: null`. It must retain the four explicitly named venue outcomes: KuCoin OK, Binance/Coinbase/OKX excluded for synthetic binding reasons. These reasons are example-only; T-11's actual Binance reason was `IDENTITY_METADATA_MISSING`.

To review a **candidate model** JSON against a fixed input, use:
```powershell
python -m tools.m04_eval --input scenario.json --plan candidate-plan.json
```
A passing validator proves only that the plan meets these conservative structural and lineage rules; it cannot judge truthful primary sources, nuanced domain interpretation or learned model behavior.

## Actual verification evidence
- Local Python offline tests for **this new M-04 contract and CLI only**: **47 passed, 0 failed** using `python -m pytest -q` on an isolated local checkout of the five exact new files (Git blob SHA matches GitHub for code/tests/example). This is separate from the earlier **75 owner-reported Windows passes** preceding this extension. Do **not** claim 122 passes of the merged repository or Windows until owner executes the whole suite.
- Tests cover all eight domains independently; five scenario constraints; refusal of a BUY, fabricated source, false identity approval, stale/unclosed/short technical data, wrong market type, missing failed/excluded reasons, source-inventory inconsistency and CLI error codes.
- A local synthetic CLI example produced `PASS`, no violations, `NO_SIGNAL`, technical-only candidate selection and `identity_approved=false`.
- **Not tested here:** live market APIs, independently authenticated asset/contract provenance, actual model-host skill activation, third-party model judge/human independent scoring, real eight-domain interpretation or conditional signal issuance. Original T-11 owner live read-only collector result remains a separate limited evidence item.

## M-04 acceptance decision
- **IMPLEMENTED / OFFLINE CONTRACT TESTED:** skill catalog, eight-domain guidance, conservative selection, evidence lineage and negative-path validator.
- **PENDING independent acceptance:** run the two skills in the actual intended model host on complete synthetic observations; retain raw inputs and output, independently score domain selection/deferral, source lineage, identity gate, freshness, contradictions, and `NO_SIGNAL` on the five controlled scenarios plus adversarial permutations. Log exact model/host version and any failures. The previous manual self-review is insufficient for this gate.
- **M-03 identity still PARTIAL:** metadata shape matching and a single source do not independently establish canonical project/contract identity. M-05 remains NOT STARTED; no trades, paid integrations or owner credentials.

The engineering deliverables above are done; avoid marking the **entire M-04 milestone fully accepted** until independent host behavioral evidence exists. This prevents a false completeness claim.
