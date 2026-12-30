# V2-P01-05 — Development failure diagnosis (Option C)

2026-12-31. Owner chose Option C: diagnose each family, then retain, redesign or replace on evidence. Prior P01 v1.0-rc2 frozen and engineering accepted; P04 negative outcome DONE, P05 GATED. Base HEAD fa2629a637425455cfd1a27c6b35c930599dab3f; main 4a43cc0849feccad298ccda38f138f08d1384c21. No rules/thresholds/data changed.

## Reproduction and scope

The independent P04 verifier previously authenticated all evidence. This diagnostic additionally verifies the known manifest SHA-256 `9b2ee9c1337911d7660eca2dccec162167638af5f4f7e122c19af528e548c537`, Development report and execution-ledger hashes before reading. Run the new stdlib [diagnostic](../../tools/diagnose_p0105_development.py) (d386b11408f407de35dd30a058a41f5d9aa5a6bf) through the existing P00 network-denying wrapper: `python /path/to/offline.py tools/diagnose_p0105_development.py /path/to/extracted/cmiss-p0402 /path/to/new-diagnostics.json`. Two independent invocations exited 0; output cmp identical, SHA-256 `d10c49d80234ee739be2e20bc7cea50188f49103beed3bcd66a81818dc6318e2`. Reconciled all 15 base-cost variant event counts, paired entry/exit, P&L, MFE/MAE, asset and regime aggregates. New output is reproducible from owner-retained existing evidence; no raw ledger or detailed nonpublic data transferred/published. Development 219 days, 19 symbols; no Validation outcomes or Final Holdout rows read by this diagnostic. No replay or new parameter testing.

Gross here = same executed quantity x (exit reference price - entry reference price). Net = original frozen modeled execution result. Difference = modeled fees plus execution-price friction. This is a fixed-trade accounting decomposition, **not** a new no-cost run: relaxing costs could change eligibility, fills, size and path. Each variant/scenario has its independent initial 10,000 USDT, not a pooled portfolio.

## Results (USDT, rounded; all Development)

|Variant|Resolved|Gross before modeled cost|Model fees|Modeled friction|Net|Max drawdown %|
|---|---:|---:|---:|---:|---:|---:|
|S01B|583|213.17|582.63|582.63|-952.09|10.56|
|S01L|622|71.58|621.45|621.45|-1171.32|12.70|
|S01H|528|69.85|527.54|527.54|-985.23|10.54|
|S02B|366|-213.66|365.42|365.42|-944.50|10.89|
|S02L|20|-58.16|19.92|19.92|-98.00|1.44|
|S02H|782|-529.27|780.69|780.69|-2090.65|22.03|
|S03B|23|-48.11|22.93|22.93|-93.97|1.29|
|S03L|19|-11.88|18.97|18.97|-49.82|0.90|
|S03H|19|-76.36|18.90|18.90|-114.17|1.45|
|S04B|331|-125.53|330.54|330.54|-786.62|8.27|
|S04L|198|-73.39|197.73|197.73|-468.85|5.15|
|S04H|435|-97.81|434.47|434.47|-966.74|9.74|
|S05B|240|190.38|239.95|239.95|-289.52|3.07|
|S05L|189|102.83|188.91|188.91|-275.00|3.05|
|S05H|287|248.02|286.96|286.96|-325.90|3.43|

Six of 15 fixed-trade gross positive, exclusively all S01 and S05 variants; no net-positive variant. Gross per base trade S01 +0.37, S02 -0.58, S03 -2.09, S04 -0.38, S05 +0.79 versus approximately 2 USDT modeled total cost per trade. Higher cost changes eligibility (e.g. S01B 583/307/112 fills at 1x/1.5x/2x), so decreased loss in some stresses does not establish improved edge from higher cost. Latency scenarios expire every signal and are flat by design, not robust returns.

### Family-level findings and preliminary direction, not selected trading rules

* **S01** (breakout): gross positive in all three variants but insufficient cost buffer. Base: UP4 385 trades gross +241.89/net -527.82; RANGE4 198 gross -28.72/net -424.27; 327 STOP, 173 TARGET, 79 TIME; average hold 3.39h; 568 of 1361 triggers failed net risk/reward. TIME exits gross +124.40/net -33.69. Retain the breakout mechanism as a research lead; redesign entry/exits and cost-efficiency, not direct selection of UP4 or a tuned threshold from these slices.
* **S05** (failed breakdown/reclaim): all three gross positive but insufficient net edge; base 240 trades, DOWN4 141 gross +62.52/net -219.32; RANGE4 99 gross +127.86/net -70.20; 873 of 1280 triggers failed net risk/reward; hold 2.56h. TIME exits gross +106.33/net +22.20, but outcome-conditioned exit categories cannot establish a predictive exit policy. Retain mechanism as research lead, review expected price excursion versus cost and invalidation/exit design.
* **S02** (trend pullback): all three gross negative, not explained solely by costs; B UP4 271 gross -105.83/net -647.07; RANGE4 95 gross -107.83/net -297.43. L 20 trades, H drawdown 22.03%. Suspend incumbent mechanism pending independent hypothesis redesign (not a single parameter adjustment).
* **S03** (RSI mean reversion): only 19–23 filled trades per variant, negative gross for each; B 2407 triggers, 2296 net risk/reward rejects (~95.4%), only 23 fills (~0.96%); all base regimes net negative; evidence inadequate for an edge conclusion. Prioritize a substantively different mean-reversion hypothesis or replacement, not lowering sample or cost gates.
* **S04** (volatility squeeze): all three gross negative, base UP4/RANGE4/OTHER gross and net negative; 198 STOP of 331 fills. Review economics of post-compression expansion vs generic breakout; substantively redesign or replace. No forced merger with S01: base Jaccard 0.104 and daily correlation 0.282; all 10 cross-family base overlap pairs below registered flags. Overlap not demonstrated primary cause.

All five base variants' 3 worst/best symbols and full category aggregates are reproducible by the script; no asset selection or balancing based on hindsight. Capacity skips' standalone base net is negative in aggregate for each family; these outcomes do not justify loosening caps or represent actual portfolio opportunities. The 1h benchmark portfolios are all negative (including only 1 S03-1h trade); simple net -4073.43, range net -1112.57, cash 0. Existing 30m/1h/4h contract remains. MFE/MAE and exit reasons describe realized paths; attributing failure causally to entry or exit requires separately frozen controlled hypotheses, not retrospective optimizations.

## Next: versioned hypothesis design, not automatic promotion

V2-P01-05 diagnostic completed; P01 redesign IN_PROGRESS / next V2-P01-06: (1) review independent evidence for 3–5 economically distinct 30m technical hypotheses consistent with 1h/4h context, (2) compare mechanisms and expected excursion relative to fees/friction, including S01/S05 as leads, and replace/redesign the others only with defensible mechanism, (3) define versioned cards and strict parameter budget, frozen costs, execution rules, risk/sample/drawdown and independent conformance plan; preserve previous cards/code and all negative evidence, (4) preregister development assessment and distinct unseen evaluation before candidate implementation; observed Development is exploratory, observed Validation/control information is not a new unseen sample, original Final Holdout remains sealed. Do not select variants or tune to these descriptive subgroups, lower thresholds, or claim profitability. Any future new data acquisition/online test needs specific authorization. No new acquisition, deployment, scheduler, cost or orders. production_authorized=false.
