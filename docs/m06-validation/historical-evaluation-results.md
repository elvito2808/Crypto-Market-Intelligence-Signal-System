# V4 · two different samples

The receipt-time sample covers both authorized snapshots, 2/2 NO_SIGNAL, 0/2 conditional, no entries. No scenario, realized outcome, trade return, win rate, expectancy, profit factor, drawdown or cost sensitivity is inferable. Modeled exposure zero, cash 0%. Both decisions share a venue and date. No forecast inference.

The separate price-only proxy uses retrospective batch bars. The first 34 bars initialize indicators and each later open starts one test interval. No fitted model or independent prospective holdout. evaluation.json records timestamps, receipt time per grid, eligibility, parameters, forward availability, outcomes, and fractional metrics. Other domains are unavailable for this proxy. No claim that these prices could have been traded.

|Grid|First forward UTC|Observed slots|Usable decisions|Abstain|Candidates|Outcomes|
|---|---|---:|---:|---:|---:|---|
|1h|Dec 19 15:00|64/64|30|29|1|1 stopped|
|30m|Dec 20 06:00|64/64|30|22|8|6 expired, 1 stopped, 1 indeterminate|
|5m|Dec 20 18:40|64/64|30|23|7|5 expired, 2 untriggered|
|1m|Dec 20 20:40|63/64|9|9|0|21 insufficient prefixes|

All dates 2026. 99/120 prefixes usable. The 20:48 abstention used history through 20:47, its next bar is unavailable. No interpolation. Thirteen resolved proxy outcomes across overlapping grids, none positive after modeled costs. No aggregate portfolio. No target reached.

|Grid|Activation|Bar exposure|Net % at 0 / 5 / 10 bp slip per leg|Base max drawdown|Buy and hold % at same three costs|
|---|---:|---:|---|---:|---|
|1h|100%|3.33%|−1.0552 / −1.1548 / −1.2544|1.1548%|−0.8775 / −0.9771 / −1.0768|
|30m|unknown|unknown|unknown|unknown|+0.9953 / +0.8947 / +0.7941|
|5m|71.43%|16.67%|−1.1596 / −1.6539 / −2.1462|1.6539%|+0.0664 / −0.0337 / −0.1338|
|1m|undefined|unknown|unknown|unknown|unknown|

Fee always 10 bp per leg. Five bp base slippage per leg. Reported net per entry equals exit/entry × (1 − rate) − (1 + rate). Full paths compound. On 30m and 5m respectively, resolved mean loss equals expectancy −0.42413% and −0.33298%, profit factor 0 and no mean gain. Wins 0/7 and 0/5, descriptive Wilson ranges 0–35.43% and 0–43.45%. Dependence, censoring and very small samples prevent population inference. At 0/10 bp slip the corresponding resolved expectations are −0.32419/−0.52407% and −0.23299/−0.43296%. Distribution estimates withheld for 1h and 1m. The two complete paths lagged buy and hold and cash. These proxy results cannot validate full-system profitability.
