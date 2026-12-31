# V2-P01-06A — External optimized-parameter transfer result

2026-12-31. Owner requested comparison of empirically optimized vs research-chosen indicator parameters/combinations. The incumbent rc2 had only two single-factor alternatives per family to control data mining, not broad optimization. [Preregistration](p01-06a-external-parameter-plan.md) 0781e56346ca90f4b6cf7fd1ec813ac0011c5336. Code [comparator](../../tools/compare_p0106a_external_parameters.py) 4b104d5317c3be1e1c63716f4820b18a20f53f1e, blob d8284e06d05ef8cb441b047094941bc9845cadd9. [Machine-readable aggregate](p01-06a-results.json) 12f9495f3cb17d561cc16359d7ab2a81a605255c, SHA-256 deb7b997b7eb21191a1ad4a7ca6995ad8c3e6798794039524dc99d33e2e09137.

## Actual guarded execution

Recovered existing verified P02 private archive/prefix and P04 evidence; six local P04/P03/P01/tools dependency blobs matched GitHub at original base 40d3384. Reused existing P00 seccomp wrapper (IPv4/IPv6 socket denial checked); Python stdlib Decimal. P02 archive and manifest and all 57 canonical artifacts verified by accepted loader, decode Development prefix only. P04 manifest and Development summary/19 decision artifact hashes verified, no Validation/holdout outcomes decoded. 219 Development days, 10,487 eligible cutoffs, all 19 assets, same Portfolio, Metrics, capital, risk and timing rules. Two executions exit 0; synthetic prefix invariance for both settings, strictly confirmed fractal pivot and ties, undefined flat WR, WR and ATR known values passed. Five base incumbent replays exactly equal archived resolved counts, unresolved, missing marks, daily mean, max DD, net PnL, expectancy, PF, turnover, event counts; other ten incumbent metrics read from verified summary. Output bytes identical, SHA-256 e022c99f5d1143e71b7769e6b55a793be760b8abda62e958fe3af20765fad147. New indicator implementations exploratory, not independently accepted P01 cards; full pytest not rerun (unavailable here); no trade-ledger export or full final gate.

Run from repository root with approved offline wrapper and paths to existing private evidence:
`PYTHONPATH="$PWD" python /path/to/offline.py tools/compare_p0106a_external_parameters.py /path/to/cmiss-p02-public /path/to/P02-archive.tar.xz /path/to/extracted-P04-evidence /path/to/new-result.json`

## Base-cost results
Independent 10,000 USDT portfolios; net PnL after estimated fees and friction, not realized PnL. D = reference parameter tested in paper; O = source-reported optimized setting, transferred to 30m with CMISS confirmation/exit rules.

|Method|D fills|D net|O fills|O net|O expectancy|O PF|O DD %|
|---|---:|---:|---:|---:|---:|---:|---:|
|ST|366|-1155.81|788|-1313.66|-1.667|0.656|14.10|
|WR|904|-2040.01|195|-246.07|-1.262|0.698|3.23|
|WF|1898|-4418.61|1452|-3132.39|-2.157|0.554|31.32|
|ST-WF|1510|-3647.33|1048|-2323.36|-2.217|0.556|23.69|
|WR-WF|1799|-4215.16|1422|-3099.53|-2.180|0.548|31.00|

O improves mean per trade in all 5 paired methods and total net in 4 of 5; ST makes more trades and loses more overall. All 10 external configurations net-negative, PF<1, no Development pass. All 30 new cost scenarios net-negative. O at 1.5x costs (ST, WR, WF, ST-WF, WR-WF): -1122.55, -216.96, -2965.70, -2078.28, -2971.53; higher cost may reduce loss by reducing fills and is not robustness.

Incumbent B net/fills: S01 -952.09/583; S02 -944.50/366; S03 -93.97/23; S04 -786.62/331; S05 -289.52/240. WR-O is best external total net and favored by minimum sample threshold relative to S03, but S05B has better expectancy (-1.206 vs -1.262) and DD (3.07% vs 3.23%); WR-O loses less total because fewer fills; it is not unequivocally better. It loses 246.07 vs 2040.01 in its D twin (~87.94% lower aggregate loss), 195 vs 904 fills; expectation improves but stays negative. Compared to all old B/L/H: S03 and S02L have smaller losses but fail trade floor; S05L -275.00, S05B -289.52. None admitted under original positive mean/100 fills/15% DD/no unresolved rule. No selection, no promotion.

## Interpretation and next
Publication's parameter winners were optimized on daily BTC-USD, not proven optimal on 30m KuCoin across 19 assets; hybrid confirmation logic here is adaptation, not source replication. Original strategy exits, higher-frame confirmation and optimized combinations were not replicated exactly; comparisons relative to rc2 are strategy-level, not causal parameter-only attribution. Within each D/O pair only registered settings change. All results reuse seen Development, no unbiased claim. Source includes positive results for some unions but large drawdowns and multi-day hold. Use WR50 as a research lead only; do not substitute it as production signal. Next P01-06B: independently grounded candidate combinations and limited local optimization on chronological inner Development folds, parameter stability and cost-adjusted expectancy, compare to frozen incumbent and this comparator, preregister before new scoring; evaluate fresh untouched data only after acceptance plan/authorization. Preserve original Final Holdout, no gate relaxation; P05 GATED, production_authorized=false. No market acquisition, network tests, deployment, scheduler, charge, real order.