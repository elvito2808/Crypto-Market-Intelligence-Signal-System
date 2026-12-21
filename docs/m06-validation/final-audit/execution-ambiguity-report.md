# Price ordering audit

342 original single-rule ambiguities in expanded evaluation halves. All involved opening below trigger then touching it with stop or target inside the range. No initial invalidating gap. Historical entry inputs unchanged. paths.json joins each decision, levels, cause and minute windows to sources by id. UTC minute labels denote intervals. refine.json updates keyed by same id with print timestamps in milliseconds or sub-bar labels. Sources resolve to records there or historical-dataset-manifest.json in expanded-validation. Each has receipt time and URL. Raw originals at /workspace/path-audit and /workspace/audit-trades. Each filename is name plus .raw.

251 same-venue minute responses. Require full grid and parent OHLC agreement. 168 stops, 53 targets, 8 expirations identified. Remaining 22 ordering conflicts and 91 unavailable. Gate limits minutes to 10000 recent points. Used retained nested bars only when minutes unavailable. Another 16 resolved. 82 trade responses including Gate older-than-30-days denial, corrected boundary slices and Binance aggregate ID pagination. Sort by trade ID, verify monotone time and exact parent OHLC and base volume. 51 more resolved. No use of recent KuCoin prints for old events. No verified finer archive available here for remaining paths.

296 resolved, 46 remain (16 KuCoin, 30 Gate). Bounds include untriggered zero and charge both sides on triggered paths. For unknown intrabar touches use min(0, net at stop) and max(0, net at target) at trigger, then average over all candidates. Withhold on invalid initial gaps. These are bounds under idealized touches and finite slippage, not bounds on actual losses or fills. No portfolio for incomplete paths.

|Venue|1h bp|30m bp|5m bp|
|---|---|---|---|
|KuCoin|−29.891 to −29.076|−25.951 to −25.049|−26.403 to −25.833|
|Gate|−31.787 to −24.352|−28.490 to −25.129|−28.538 to −28.153|
|Binance|−30.224|−27.401|−28.893|

Complete Binance paths only. Separate fully compounded hypothetical series, no overlap within each, 15 bp each leg. Net / max drawdown / same-cost hold in percent. Hourly −90.485 / 90.628 / −22.334. Half-hour −58.171 / 58.171 / −42.209. Five-minute −99.789 / 99.789 / −43.220. Frequent full-capital turnover magnifies modeled friction. Cash 0. These are sensitivity results under frozen assumptions. Trade prints do not establish depth, queue priority or actual execution.
