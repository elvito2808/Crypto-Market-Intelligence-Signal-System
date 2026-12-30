# V2-P04-03 — Agent 0 independent evidence acceptance (negative result)

2026-12-31. Reviewed continuity HEAD 8d9229b8d995b1b4e62f8e4f6d5f7633a3f530d9; main 4a43cc0849feccad298ccda38f138f08d1384c21. Replay b305fa0e8075ff54b63fc52f9ff5b90f5df588c2; tested f4436b77e4fc4eb7fe1501188df1189f44b07196. See [P04-02](p04-02-evidence.md) and [frozen selection](p04-02-selection.json).

Q-V2-005 resolved: the owner provided a private owner-controlled Drive folder containing the extracted original evidence. Listed all 49 files (48 artifacts plus manifest), downloaded without changing sharing, verified exact artifact set and all SHA-256 values against the accepted manifest. Manifest 9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537; results 39d4b1fd9dbd133f7c104d6b692f270b4eba7952104ab47a21b08dcad1ac2586; selection 153d96ddeeb185afbcbb20b2a65788b8476b41620893cb42d9c746a67df016c7. The outer tar.gz was not provided, so its original byte hash was not independently verified; identical authenticated extracted payload suffices for retention and review. No private link or ledger published.

## Independent guarded verification

Verifier: [tools/verify_p04_evidence.py](../../tools/verify_p04_evidence.py), 759b7587b7b30c70924c8c4d61cce63f765003c2. Python stdlib only. Run under the previously established P00 offline network-denying seccomp wrapper: `python /path/to/offline.py tools/verify_p04_evidence.py /path/to/extracted/cmiss-p0402 /path/to/extracted/cmiss-p02-public`. P02 manifest and each 30m canonical file hash verified before using only the allowed phase prefix; no final holdout rows decoded/scored. Exit 0. Independent Decimal accounting checked all logged entry/exit/nonfill keys, trigger coverage, position/cash/risk/notional caps, execution price proxies, fees, realized P&L, and every marked net-liquidation value against phase OHLCV; exit stop/target/gap conditions, daily returns, drawdown, turnover/exposure, opportunity rows and aggregates; no unresolved positions/marks. Recomputed all selection rejections and validation no-selection decisions without calling P04 portfolio/metric functions.

|Measure|Development|Validation|
|---|---:|---:|
|Eligible cutoffs per symbol (19)|10487|3479|
|Triggers|32606|4414|
|Portfolio/scenarios|115|40|
|Entries and exits each|14502|3420|
|Nonfills|148528|18650|
|Marked equity values|1208880|140160|
|Opportunity rows|5634|1387|

Earlier Agent 0 review: 90 synthetic and 135 actual-development-only cached/uncached feature comparisons, cutoff/partition guard, negative selection and final holdout denial, exit 0. Codex evidence: 836 tests +41 subtests, 45 optional skips, 726 P01 byte-identical; full pytest and independent end-to-end strategy signal generation were not repeated. The new verifier independently reconciles stored decisions/ledgers/accounting, not every candidate indicator from raw bars, nor every counterfactual exit path or missing-event nonfill reason. It verifies proxy OHLCV costs/fills, not actual market execution. Historical availability/latency remains unmeasured.

## Decision

P04 DONE for the negative research branch, not strategy qualification. All 15 variants fail positive mean; four also fail trade floor and S02H drawdown. No candidates qualified for validation; 8 registered controls run, all five families NO_DEVELOPMENT_SELECTION. Final Holdout denied/untouched by scoring, no fallback, no final OOS claim or statistical pass. P05 remains gated; production_authorized=false. Preserve all frozen cards, protocol, data and outcomes. Refer to V2-P01-05 for versioned redesign: diagnose Development-only net-cost, frequency, risk, regimes and mechanism overlap; define new independently justified hypotheses with explicit version and preregister future assessment before testing. Do not select or tune by observed Validation or untouched Final Holdout, relax gates, or rebrand a reused Development/Validation sample as unseen. No new acquisition, online test, costs, deployment, scheduler or orders without applicable authorization.
