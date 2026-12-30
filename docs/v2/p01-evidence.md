# V2-P01-03 | Independent conformance evidence

2026-12-30 UTC · IN_PROGRESS · submitted for Agent 0 review · production_authorized=false

## Scope and provenance

The clean v2/development checkout fast-forwarded from 48e18ca to verified remote 2e2121b443d2add554a90058fa8a2da0c9aaf29d. This includes Agent 0's P00 acceptance and P01 preregistration. Protected main observed at 4a43cc0849feccad298ccda38f138f08d1384c21. AAF v0.2 pinned and checked at 04e86fcba71291d4d1d14edb77787f9f9b35404c.

Two separate Codex agents (alpha and beta) started without parent conversation history. Each received the same data and function contract, [cards](p01-strategy-cards.md), [protocol](p01-evaluation-protocol.md) and [plan](p01-conformance-tests.md), with explicit instructions against inspecting the peer or preliminary evaluator. Each authored and maintained only its own module. Neither imports the other, production code, a common indicator library or a shared rule engine. A uses explicit required fields and clause expressions. B builds parsed columns and a separate trigger dispatcher. Both independently use Decimal recurrences. The coordinating context authored the fixtures, checks and report. This is separate authorship in isolated conversation contexts on the same model and shared filesystem. No filesystem access barrier or independent human review. Shared assumptions and correlated errors remain possible.

The driver supplies registered symbols, strategy, variant and aligned cutoff. It uses only fixture and case fields from the old predicate JSON. The old evaluator is never executed. IDs use literal v1.0-rc2, BTC-USDT for golden cases and UTC seconds. The record envelope is the case key, fixture metadata, input features and decision. The method determines holding horizon. No material rule ambiguity required changing the frozen criteria. E11 treats a delayed fill as a quote event with uneventful containing bar. A touched level in that partial bar would have unknown ordering. OHLC-only entries remain at the next open.

## Reproduction and integrity

Fixture freeze eb74a68070c115586a3562b9a95864bdf78dac07 preceded comparison. The subsequent symbol ordering correction matches tools/selected.py and changed no OHLCV digest. Tested code f0d307a6ff986bb4655967f141ffd80d5f085ad2. Linux, Python 3.12.14, pytest 9.0.2, jsonschema 4.26.0. From the clean detached code worktree, use the existing dev environment. The two wrappers below use the [P00 seccomp filter](p00-baseline.md) with socket creation checks before exec. Run without Python optimization.

```sh
set -e
sed -n '/^```python$/,/^```$/p' docs/v2/p00-baseline.md | grep -v '^```' >/tmp/p01guard.py
sed '$d' /tmp/p01guard.py >/tmp/p01offline.py
echo "os.execvp('python',['python','-B',*os.sys.argv[1:]])" >>/tmp/p01offline.py
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py research/p01/fixtures.py >/tmp/regen.json
cmp /tmp/regen.json research/p01/frozen.json
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py research/p01/verify.py >/tmp/regen.jsonl
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
```

All commands exited 0. The guard executes `python -m pytest -q`. Initial `cd research/p01 && python -B verify.py >/tmp/p01-out` and clean rerun matched byte for byte (`cmp /tmp/regen.jsonl /tmp/p01-out`, exit 0). At the evidence commit compare /tmp/regen.jsonl with [p01-results.jsonl](p01-results.jsonl). Each line stores a comparison, expected constraints and both complete actual outputs. Decimal numbers are strings. B equal to "=A" references the same values. Empty expected objects denote parity-only comparisons. No performance inference.

|SHA-256 scope|Digest|
|---|---|
|50 expanded OHLCV hashes in [frozen.json](../../research/p01/frozen.json), compact JSON per vector|fd8752ffc45b7d218e4d6dad41509419e44ed24731408cab391a26bc595df083|
|fixtures.py|641f95858fe968da38752607a6a3254a9cf96caabea7cb00b227160b56da2b2f|
|p01-preliminary-check.json|38ac7f0687b6942c8b839ad761638b198cf7fa681a16bc17e5319c4678e8a2dc|
|p01-results.jsonl|7374c200c02d88d68a6b6cb2fee90e762e2e523ca055c3ffa3a43348c6419484|

## Observed results

631 comparison records passed, 0 failed, 0 skipped or excluded. These include expanded subcases and repeated frame/variant comparisons. Exact categorical, ID and timestamp checks, Decimal absolute difference bounded by 1e-10 × max(1, abs(reference)). No acceptance criteria changed.

- G01–27 produced 31 golden comparisons including the five G26 expansions. All positive, negative, equality and geometry outcomes matched. Repeated IDs stable. All 15 variant IDs checked against independently serialized inputs.
- R01–10 cover constant, flat, short, malformed and stale frames, future mutation, monotone and oscillatory series, tied DM and zero prior volume. Additional checks remove each required field, inject nonfinite inputs, reject an unaligned cutoff and test a large first observation with an extra older bar for seed sensitivity.
- R11 uses the five S01–S05 raw vector names. Each has three frame summaries and 15 decisions. All five intended B signals passed. Clause failures use the golden rows plus R11-false overrides. Synthetic frames are independently constructed and do not claim cross-frame aggregation consistency.
- E01–08 cover costs, cancellation at every method's invalidation, exclusive expiry, collision, gaps, missing path and net eligibility. E01 buy 101.101, entry fee 0.5, sell 97.902, exit fee about 0.48417919, P&L about −16.80499204 USDT. E08 mid 102.4 passes gross midpoint eligibility but fails after costs.
- E09–12 check a repeated candidate with occupied symbol, no holding, delayed time limit, S03 next-open exit and stop priority, 30/60 minute expiry. E13 checks 95 records against an intact batch with only ETH made short, giving five insufficient and 90 unaffected. E14 changes external text and future prices. News is excluded by interface. E15 checks variant boundaries, both channel windows, fixed RV denominator, percentile ranks and support/resistance. E16 checks imports and absence of an order interface alongside source review.
- V1 before final code and again at the clean code commit gave 777 passed, 14 additional subtests passed, 45 skipped, 0 failed, 0 excluded (exit 0 both). Skips correspond to unavailable optional cryptography, numpy, ccxt, pandas, trafilatura and fredapi imports. No observed regression in exercised coverage. V2 checks run separately from pytest.

## R11 hand checks

Except S05, higher frames finish one point above a flat 100. EMA20 and EMA50 become 100+2/21 and 100+2/51. SMA200 is 100.005. This satisfies the respective trend and price gates. S05 keeps both flat with ADX zero and equal EMAs.

|Method|Independent arithmetic on final 30m bars|
|---|---|
|S01|Both prior ceilings 101, prior close 100, close 104 and RV 15/10. ATR a=2+3/14. Stop 104−1.5a and target 104+3a.|
|S02|Last four closes 101, 100.5, 100.1, 101. Prior lows touch EMA20 and closes stay above EMA50 (maximum deviation below 0.063). For q=13/14 previous smoothed gain/loss scaled by 14 are q² and q/2+0.4. The latter is larger until the +0.9 move. Final close above EMA20. Minimum low 99.1 and ATR 2 give 98.6 and 105.8.|
|S03|Flat RSI2 50 drops to 0 at close 94. SMA5 98.8, ATR 2+5/14. Stop 94−1.5 ATR, target 98.8.|
|S04|Prior upper band and close 100, bandwidth and rank threshold zero. New mean 100.2, variance 0.76, upper band below 104, width positive. Same levels as S01.|
|S05|Range 99–101, low 98.5, close 99.5 below midpoint 100. ATR 2 gives stop 98, target 100. Technical status precedes any cost filter.|

## Discrepancies and limits

Initial diagnostic comparison exposed six representation differences (R02 all methods and R09 S01). A preserved valid fields, B suppressed the feature dictionary. Both decisions were already DATA_INVALID. B's author retained diagnostics. Additional guard checks addressed missing/nonfinite S03 moving average, nonfinite mid and cutoff alignment. No outstanding discrepancy in the final suite.

This is single-candidate synthetic execution with an explicit occupancy input, fixed initial equity and modeled costs. It does not validate portfolio scheduling, liquidity, observed quotes, real-world performance or a holdout. E16 is a source/interface check, not a general security proof. No provider, VPS, deployment, scheduled task or order activity. Historical evidence and source limitations remain as recorded. Agent 0 must independently review the code, rerun and assess phase acceptance. P02 remains gated.
