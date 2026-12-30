# V2-P04-02 | Development and validation replay

v2/development · IN_PROGRESS · production_authorized=false

Verified base 3831d860283f3dd02089f534aafee3fe317cffd2, replay code b305fa0e8075ff54b63fc52f9ff5b90f5df588c2 and final regression revision f4436b77e4fc4eb7fe1501188df1189f44b07196, protected main 4a43cc0849feccad298ccda38f138f08d1384c21, and AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c.

## Scope and reproducibility

The guarded job runs the fixed archived history through the [replay plan](p04-replay-plan.md). The archive, admitted manifest and consumed canonical artifacts are hash-verified. Only the canonical prefix through the current phase end is decoded. The runner admits development and validation and rejects the holdout before opening a dataset. The final gate executes only on synthetic vectors. The technical runner uses the accepted Decimal recurrences with exact 600-bar slices, caches identical windows and 20-bar bands, and calls the frozen alpha decision evaluator. Synthetic checks compare the cached outputs with uncached alpha, independent beta and P03. The 1h control uses the 1h trigger and preserved 1h and 4h confirmation. P03 B identities stay intact. Hourly variants and standalone controls have separate identities.

Development evaluates all 15 candidates on 10,487 eligible close slots. Validation evaluates the mechanically frozen variants and fixed comparators on 3,479 eligible close slots. Each phase has a 25-slot decision embargo. A candidate is rejected at entry when its latest possible executable exit falls outside that phase. Opening gaps and scheduled exits precede new entries. Intrabar exits are evaluated after opening fills. Execution uses the next-open midpoint proxy, modeled costs, and stop-first ambiguity. No candle is synthesized. The two higher-cost and two delayed scenarios each change one assumption from base. Delayed entries expire. Isolated opportunity proxies for capacity and cash skips are outside portfolio results. Exposure uses the number of open positions at each mark. Excursion estimates use complete observed bars before exit and the resolved exit reference for the exit bar, whose internal path is ambiguous. Buy and hold is descriptive equal-weight allocation at the partition open, with modeled bid/ask and fees.

Decision JSONL files contain cutoff, every evaluated reason and detailed triggered evidence. Separate files contain events, 30m marks and isolated opportunity proxies. Selection, metric definitions, validation outcomes and hashes are frozen outside Git. Model costs, price paths and timing are retrospective. The results characterize this historical sample and its assumptions. Actual fills, liquidity and latency remain unmeasured.

Recreate the guard wrappers from [P03-04](p03-04-evidence.md) and [P01-03](p01-evidence.md). From a clean tested checkout:

```bash
offline() {
  env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py "$@"
}
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
offline research/p01/verify.py >/workspace/p0402-p01.jsonl
cmp /workspace/p0402-p01.jsonl docs/v2/p01-04-results.jsonl
offline -m research.p04 --dataset /workspace/cmiss-p02-public --archive /workspace/shared/downloads/CMISS-V2-P02-KuCoin-30m.tar.xz --output /workspace/cmiss-p0402
```

Full pytest passed 836 tests (777 V1, 14 P02, 29 P03, 16 P04), with 41 additional successful subtests, 45 optional skips and zero failures. The 726 P01 records matched byte-for-byte, SHA-256 ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a. These checks exited 0. The final regression revision makes inclusive Decimal thresholds exact in the synthetic final gate. This function was outside the real replay path. Early synthetic probes corrected the hourly adapter's unused 30m warmup dependency and aligned the uncached reference test with the registered Decimal context.

## Results
Development completed with all 15 variants below zero mean daily net return. Four also failed the 100-trade floor and S02H exceeded the drawdown limit. The frozen selection is empty. Validation ran the eight registered portfolio controls for all 19 assets and recorded NO_DEVELOPMENT_SELECTION for all five candidate families. No validation fallback. The replay exited 0. [Frozen machine-readable outcomes](p04-02-selection.json)

|Family/variant|Resolved|Mean daily|Max drawdown|Selection|
|---|---:|---:|---:|---|
|S01B|583|-0.045523%|10.557213%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S01L|622|-0.056696%|12.695871%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S01H|528|-0.047198%|10.536882%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S02B|366|-0.045085%|10.885702%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S02L|20|-0.004493%|1.437734%|TRADE_FLOOR, NONPOSITIVE_OR_UNDEFINED_MEAN|
|S02H|782|-0.106513%|22.028885%|NONPOSITIVE_OR_UNDEFINED_MEAN, DRAWDOWN|
|S03B|23|-0.004299%|1.285982%|TRADE_FLOOR, NONPOSITIVE_OR_UNDEFINED_MEAN|
|S03L|19|-0.002272%|0.899784%|TRADE_FLOOR, NONPOSITIVE_OR_UNDEFINED_MEAN|
|S03H|19|-0.005231%|1.446581%|TRADE_FLOOR, NONPOSITIVE_OR_UNDEFINED_MEAN|
|S04B|331|-0.037299%|8.272861%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S04L|198|-0.021880%|5.151493%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S04H|435|-0.046275%|9.736520%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S05B|240|-0.013386%|3.071897%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S05L|189|-0.012708%|3.045219%|NONPOSITIVE_OR_UNDEFINED_MEAN|
|S05H|287|-0.015087%|3.432534%|NONPOSITIVE_OR_UNDEFINED_MEAN|

|Family|Frozen variant|Validation resolved|Mean daily|Max drawdown|Gate|
|---|---|---:|---:|---:|---|
|S01|—|—|—|—|NO_DEVELOPMENT_SELECTION|
|S02|—|—|—|—|NO_DEVELOPMENT_SELECTION|
|S03|—|—|—|—|NO_DEVELOPMENT_SELECTION|
|S04|—|—|—|—|NO_DEVELOPMENT_SELECTION|
|S05|—|—|—|—|NO_DEVELOPMENT_SELECTION|

|Comparator|Dev resolved|Dev mean daily|Validation resolved|Validation mean daily|
|---|---:|---:|---:|---:|
|S01-1h|480|-0.038274%|258|-0.046649%|
|S02-1h|297|-0.037959%|150|-0.066858%|
|S03-1h|1|-0.000058%|0|0.000000%|
|S04-1h|332|-0.033008%|152|-0.040864%|
|S05-1h|156|-0.008556%|43|-0.012772%|
|simple|1809|-0.237596%|814|-0.190370%|
|range|532|-0.053698%|138|-0.023495%|
|cash|0|0.000000%|0|0.000000%|

manifest.json 9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537
selection.json 153d96ddeeb185afbcbb20b2a65788b8476b41620893cb42d9c746a67df016c7
results.json 39d4b1fd9dbd133f7c104d6b692f270b4eba7952104ab47a21b08dcad1ac2586

## Archive and readback

CMISS-V2-P04-02-evidence.tar.gz, 16,515,291 bytes. SHA-256 fa6fd770d5f1fbe21162556e3a66ef341a24ac23af523969a40c06e955ae3baf. Before and after archive extraction, all 48 artifact hashes, all 19 per-phase decision grids, trade containment, risk and notional caps within Decimal rounding, and the frozen validation choices passed. Development recorded 14502 entries and resolved exits, 148528 nonfills. Validation recorded 3420 entries and resolved exits, 18650 nonfills. Totals include cost and latency scenarios across independent portfolios. Both phases had zero unresolved positions. The shell checks and archive manifest cmp returned 0.

The archive is available as a Cloud workspace artifact under shared/downloads. Save it to owner-controlled storage and verify SHA-256. Auto-review rejected Google Drive upload of nonpublic per-slot and execution evidence to an unverified destination. External retention remains pending explicit approval for this payload and a verified private destination. Git contains the compact summary and provenance only. P04 remains IN_PROGRESS for Agent 0 review. P05 and Final Holdout remain gated.
