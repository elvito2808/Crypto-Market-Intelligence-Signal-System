# Historical candle experiment

199,760 distinct bars. SOL and BTC Spot against USDT separately. Half-open UTC ranges ending 2026-12-17 00:00. From 2025-12-17 all three venues 8,760 hourly each. From 2026-09-18 all 4,320 half-hourly each, KuCoin and Binance 25,920 five-minute each. Gate 5m from Nov 16 10:40, 8,800 each. Missing first 17,120 each at Gate retained as uncovered, no internal gaps. No interpolation. See source-eligibility.md.

Chronological halves, first 34 bars excluded after each reset. No fitted parameters. Second half unexamined in this cycle at registration, no guarantee the public history was unknown elsewhere. Previous M-06 windows excluded. Historical prices are retrospective, availability at close assumed only in this study. Each event uses preceding 34 completed bars, next bar for exit only, no overlapping positions within each run. Candle highs and lows do not establish order flow, historical news, books or fills.

|Evaluation SOL|Decisions|Candidates|Resolved|Wins|Ambiguous|Mean net % resolved|Hold %|
|---|---:|---:|---:|---:|---:|---:|---:|
|KuCoin hourly|4346|774|736|161|24|−0.29490|−22.31|
|Binance hourly|4346|772|735|166|29|−0.29779|−22.33|
|Gate hourly|4346|762|727|166|27|−0.29173|−22.33|
|KuCoin 30m|2126|311|292|57|11|−0.26843|−42.20|
|Binance 30m|2126|316|307|61|8|−0.26420|−42.21|
|Gate 30m|2126|315|299|61|13|−0.27010|−42.21|
|KuCoin 5m|12926|2130|1833|149|91|−0.28512|−43.20|
|Binance 5m|12926|2128|1983|159|81|−0.29381|−43.22|
|Gate 5m partial|8766|1431|1293|110|58|−0.29404|−23.85|

Hold is a whole-window return with identical per-leg costs. Never subtract it from per-trade means. Cash zero. Every path has unresolved ordering, preventing reliable aggregate return, exposure, activation, total turnover, drawdown or benchmark excess. No aggregation across overlapping windows. Gate partial has no development segment.

KuCoin hourly reference 17.81% candidate and 82.19% abstention, 14 untriggered, 650 expiry, 65 stop, 21 target, 24 indeterminate. Resolved legs 1472. Mean gross +0.00511%, mean gain +0.49801%, mean loss −0.51691%, win rate 21.875%, profit factor 0.26976. Epoch-week clustered score interval for resolved mean −0.34393% to −0.24587% across 26 active weeks. Approximate, conditional on resolution, sensitive to across-week dependence. Wilson fields from prior summary are descriptive only. Full results by phase, regime and cost in evaluation.json.
