# V2 · independent arithmetic

Protocol §5 fixed 1e-25 absolute or relative for the archived scale. m06_reference.reference expands all geometric weights from the initial mean. RSI uses signed and absolute smoothed differences. True range spans extrema including prior close. Statistics.mean and pstdev supply windows, returns use direct differences. Pearson uses uncentered sums of products. Expected series use 70 Decimal digits independently of the 34-digit engine. Inputs and normalization are shared, formulas separate. Comparisons reject unequal masks and lengths.

Nine contiguous segments (SOL 1m split at gap, other seven intact) × 13 series plus four expanding correlations. 6,893 positions, 2,091 matching nulls, 4,802 numbers. Maximum absolute difference 2.11512e-29. numerics.json gives counts and worst expected, actual, absolute difference and zero-based index for each series. Recompute every position with tools.m06_reference. No bridge across the missing minute.

|SOL vs BTC, KuCoin|Pairs|r|
|---|---:|---:|
|1h|63|0.8306941783904822|
|30m|63|0.8719358209689655|
|5m|63|0.7432167854824072|
|1m diagnostic only|61|0.6629199820015540|

15 exact comparisons include 60.15/60.14 quotes, zero displayed impact at 1 SOL, 0.01 spread, 0.12029 fee and 0.02 reserve totaling 0.15029 USDT. Synthetic sweep 1×100 + 2×103 gives VWAP 102, impact 2%. Trigger 139.1, stop 135.1, target 147.1, cost 0.6724, risk 4.6724, reward 7.3276. Differences zero. Existing Fraction verifier checks ratio and cash flows. Strict 180/181-second expiry boundary and 15/16-second book freshness tested. See test_m06_history and test_m06_safety for gaps, units, invalid prices, flat data, extreme scales, alignment, zero base and depth.

D-08 remains open. BTC is a different asset on the same venue. The two-venue synthetic alignment test and earlier owner-reported T-05 summary cannot replace independently sourced matched real observations.
