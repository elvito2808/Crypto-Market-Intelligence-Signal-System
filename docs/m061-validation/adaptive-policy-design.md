# Design and adaptability validation

[Protocol](research-protocol.md) fixes the sole new hypothesis. In tools/m061_research.py, screen reads only closed bars before t. The last close must exceed both its previous value and the close 24 hours earlier. The BTC comparison uses the same lag. Relative venue deviations use local close as denominator. Recovery above range midpoint with room to the old high tests retracement rather than chasing a new high. The minimum low is a proxy for invalidation. Median range estimates movement scale, without assuming a directional forecast. Duration is the smallest allowed bucket covering distance. The opportunity check uses base net at the proposed trigger. An adverse open below target can erode this margin. No retrospective filtering on realized costs.

Controlled assess consumes eight dispositions with references. Technical and liquidity remain material. Missing material support or any conflict vetoes a proposal. Nonmaterial missing news stays missing. The fixture requires a quote aged 0–15 seconds, one unit displayed on both sides and positive total cost fraction below target upside. These synthetic assertions cannot authenticate a quote or grant admission. In history only SOL technical and limited BTC regime proxies are observed. Fundamental, on-chain, derivatives, news, macro and executable liquidity are unavailable throughout. No exception inferred. Actual runtime remains separate.

|Controlled perturbation in test_m061_research|Observed|
|---|---|
|Same 100 trigger, 99 stop, 104 target, median width 4 / 2 / 1 / 0.5|1h / 2h / 4h / unresolved|
|Future close changed to 200|Unchanged proposal|
|Peer 102, unclosed bar, missing bar|Conflict, unclosed, missing respectively|
|Stale/future quote, missing depth, negative size or 4% friction|Research suppressed|
|Material news absent, explicitly nonmaterial missing, then conflict|Blocked, permitted research, blocked|
|Valid fixture|Research parameters only, NO_SIGNAL and production_authorized false|

This demonstrates duration adaptation and contextual vetoes. It does not learn domain relevance, validate support/resistance or estimate a fill probability.
