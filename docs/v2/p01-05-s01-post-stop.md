# V2-P01-05 — Supplemental S01B entry/exit and post-stop diagnostic

2026-12-31. Owner requested whether S01 entry/exit are correct, stop/target counts, target touches after stop within 3–5 bars, holding duration. Baseline cd0a6894966ff256dcb4baf77ff75e28a6e1f793; main 4a43cc0849feccad298ccda38f138f08d1384c21. No rules changed. Scope exclusively frozen S01B base-cost 583 resolved Development trades, 19 symbols; no Validation or Holdout candle/outcome decoded. SHA-verified P04 manifest, execution ledger and 19 decision grids; P02 manifest and canonical 30m hashes; only allowed Development prefix decoded.

Reproduce under P00 offline network guard: `python /path/to/offline.py tools/audit_s01_post_stop.py /path/to/cmiss-p0402 /path/to/cmiss-p02-public /path/to/new-output.json`. [Verifier](../../tools/audit_s01_post_stop.py) 1abf206182e4f6f12aaf88b0baf0195531e9057e, script SHA-256 26c8ce1ae76d40308c8cb316377f4f2a9d8338cf765a7d5a86e44c6bd11538cd. Two final guarded runs exit 0 and byte-identical result SHA-256 7a1c1b81186829a7dd170e980c23c765dccfdfcbdc1ae198fbc4c283fba7b8fa.

## Rule conformance and observed exits

All 583 matched trigger ID and stored conditions: fresh 20-bar high breakout, volume ratio >=1.5, 4h upward predicate and 1h trend predicate. Verified signal stop = reference signal price minus 1.5 ATR30, one target = reference signal price plus 2x risk; actual reference entry next bar open, pre-entry invalidation, modeled buy, positive cost-adjusted loss/reward ratio >=1 and exit price/time semantics. Previously audited P04 whole path. This tests compliance with fixed specification and reconciled OHLCV, not independent regeneration of all indicators and not actual exchange fills. Diagnostic regime labels have RANGE4 priority independent from the upward predicate, so overlap is possible.

|Exit type|Count|Share %|Mean duration min|Mean net P&L USDT|
|---|---:|---:|---:|---:|
|Stop (327 STOP + 3 GAP_STOP)|330|56.60|149.91|-8.4564|
|Target (173 TARGET + 1 GAP_TARGET)|174|29.85|179.14|10.7598|
|Time (8h)|79|13.55|480|-0.4265|
|All|583|100|203.36|-1.6331|

Median 150 min, min 30, max 480. Stops and targets can occur intrabar; OHLC only records resolution at close for intrabar exits, so duration is modeled, not measured order timestamp. 200 net-winning trades (174 target +26 time), 383 losers. Gross fixed-fill accounting +213.17/583 ~0.366 USDT, net -952.09. Mean stop distance from modeled buy 1.3882%, target distance 2.4646%; nominal signal reward/risk 2, actual cost-adjusted entry ratio mean 1.2464. Entry next-open reference relative to signal mean +0.00406%, median 0%; no evidence of a universal large next-open gap.

## Price path after stop

For regular stops, start with the first 30m candle after the stop candle closes; for gap stops at the open, count first full post-open candle. Compare each high against the *same* original single target frozen at signal; separately compare close. All 330 stopped trades have 5 complete subsequent candles within Development. No both-hit stop candle in S01B. Do not interpret touches as executions or an alternative wider-stop backtest. The OHLC path inside a bar is unknown.

|Post-stop interval|First high hit exactly in candle|Cumulative high hit|Cumulative close at/above target|
|---|---:|---:|---:|
|1 (30m)|1|1|0|
|2 (60m)|3|4|2|
|3 (90m)|3|7 (2.12%)|5|
|4 (120m)|4|11|8|
|5 (150m)|6|17 (5.15%)|11 (3.33%)|

313/330 did not touch target within five bars. 33/330 (10%) touched after stop but by original 8h entry deadline. All 17 five-bar touches were normal stop exits; of these, 6 had a completed preceding post-stop candle below original stop before the target-hit candle. This cannot determine whether a wider stop would survive within the target-hit candle, or how changed sizing, risk, entry/exit, portfolio/cost would affect results.

## Interpretation and route

Rules implemented as specified for these 583 observations, but economic quality not established. Stop counts, low eventual target-touch rate after stop, realized mean stop loss 8.46 vs target gain 10.76 and cost-reduced reward/risk suggest a simple blanket wider stop is not supported. Do not conclude entry/exit causation from this retrospective analysis. V2-P01-06 should separately preregister mechanism-level hypotheses for breakout quality/entry filtering and stop/target/time policy, with fixed risk and cost model, limited variants and new evaluation protocol; no tuning on observed Validation or Final Holdout. Preserve current evidence and criteria. No market acquisition, trading, server/schedule changes, or costs. P04 negative branch DONE, P01 redesign IN_PROGRESS, P05 GATED, production_authorized=false.
