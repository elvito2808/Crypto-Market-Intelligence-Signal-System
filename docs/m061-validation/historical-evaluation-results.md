# Historical findings · exploratory

Both previously viewed halves contain 1,086 four-hour opportunities per venue. Reset June 17 2026 12:00 UTC, evaluation decisions June 19 00:00 through Dec 16 20:00. No fitting. Each block starts flat. All screens share the frozen next-open overlay. Earlier M-06 trigger semantics and full original reports remain separate.

|Evaluation|Candidates / abstentions / activated|Resolved / uncertain|Gross / net mean per resolved entry %|Net % per block including idle|Win count / profit factor|Compounded % / max drawdown %|
|---|---|---|---|---|---|---|
|KuCoin|79 / 1007 / 57|57 / 0|+0.05710 / −0.24298|−0.01275|22 / 0.420|−13.06 / 13.06|
|Binance|81 / 1005 / 60|60 / 0|+0.02299 / −0.27705|−0.01531|22 / 0.379|−15.45 / 15.45|
|Gate|79 / 1007 / 55|54 / 1|−0.16818 / −0.46793|−0.02258 to −0.02255|13 / 0.159|undefined|

|Venue|Frozen v1 / trend / cost reference net % per block|Structure at 0 / 10 bp extra each side, optimistic % per block|Continuous hold whole period net %|
|---|---|---|---|
|KuCoin|−0.04025 / −0.10240 / −0.02755|−0.00750 / −0.01800|−22.49|
|Binance|−0.04450 / −0.11956 to −0.11755 / −0.03416|−0.00978 / −0.02083|−22.51|
|Gate|−0.04235 / −0.11000 / −0.02872|−0.01749 / −0.02761|−22.49|

Cash earns zero. The new screen loses less per block than the technical references, with much less activity. This cannot isolate predictive skill. Hold stays exposed for the entire period, compared with about 3% hourly bucket exposure. KuCoin selected 4/41/34 one/two/four-hour candidates, activating 4/30/23. Mean duration 2.32 hourly buckets. Median net −0.446%. 551 lacked recovery, 205 weak structure, 175 invalid structure, 75 BTC stress, one unresolved duration. 22 further opens cancelled.

[Machine results](results.json) give development and evaluation, reasons, lag-defined regimes, coverage, exposure, losses via net bounds, and per-side stress keys 0/5/10 in fractional units. Every development upper mean was also negative. Gross and net averages, median, win fraction and profit factor exclude uncertain exits. Block means include every opportunity. Equal exit prices resolve monetary outcome even if timing differs. Exact touches allow exit or continuation. Gate at 1782129600 UTC epoch entered 74.18 with stop 73.58 and target 74.98. Two-hour expiry 74.96 versus touch 74.98 leaves both bounds negative in aggregate. No actual fills inferred.

For complete paths compound 1 + net per block on full starting notional with charges settled from P&L, idle multiplier one. Drawdown uses block-end peaks including initial equity. Holding buckets count the exit hour in full. Weekly intervals use epoch-aligned week sums of centered block returns, finite cluster correction and ±1.96 standard errors. All candidate samples fall below 100 activations. Adjacent lookbacks overlap, venues co-move and multiple screens/regimes are descriptive. No independent significance or best-subgroup selection.

**Unsupported in sample.** Friction exceeds primary gross movement even with fee alone. No benefit over cash demonstrated. Confirmatory fitness remains blocked.
