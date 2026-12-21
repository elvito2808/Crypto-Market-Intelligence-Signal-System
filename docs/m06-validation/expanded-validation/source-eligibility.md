# Eligibility under D-06/07

All market_data.REGISTRY metadata endpoints via m05_public.SOURCES plus Gate Spot for documented range access. The three accessible providers form this study cohort only. No USD substitution. Five SOL candidates, BTC benchmark at eligible venues.

|Venue|SOL / BTC symbol|SOL tick and base step|BTC tick and base step|Decision|
|---|---|---|---|---|
|KuCoin|SOL-USDT / BTC-USDT|0.01 / 0.001|0.1 / 1e-8|Trading enabled|
|Binance|SOLUSDT / BTCUSDT|0.01 / 0.001|0.01 / 1e-5|TRADING, Spot allowed|
|Gate|SOL_USDT / BTC_USDT|0.01 / 0.001|0.1 / 1e-6|tradable, limited 5m history|
|Coinbase|SOL-USDT|unknown|unknown|403 excluded|
|OKX|SOL-USDT|unknown|unknown|403 excluded|

257 requests including repeated metadata, 249 HTTP 200. HTTP 403 for Coinbase, OKX, Tether, Federal Reserve feed and Gate fee page. Unlocks 404, KuCoin VIP page 302. Binance fee page 200, no personal rate inferred. Gate 5m first request 400 expressly limited history to 10,000 recent points. Coverage amendment after denial used final 8,800 bars before frozen end, allowing for elapsed days since Dec 17. Ten 880-bar pages per asset. No threshold change or outcome selection. No extra 1m series required by protocol.

Other successes include Solana docs, status, staking, news and finalized RPC, CoinGecko, DefiLlama, CoinDesk, BLS calendar/CPI, NY Fed, KuCoin currencies, futures, funding and public ticker, all three Spot books. Exact locators, parameters, timestamps, HTTP and digests for every attempt in historical-dataset-manifest.json. No redirects followed or denied routes bypassed.
