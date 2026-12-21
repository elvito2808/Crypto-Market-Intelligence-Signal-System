# Offline inventory · UTC

All real observations were previously examined. No untouched evaluation period or independently admitted producer package. Receipt timestamps differ from market timestamps. SHA-256 integrity does not certify source custody.

|Source and permitted use|Coverage and limits|
|---|---|
|[Expanded manifest](../m06-validation/expanded-validation/historical-dataset-manifest.json), 257 receipts including metadata and snapshots|KuCoin, Binance, Gate SOL/USDT and BTC/USDT Spot. Each hourly series 8,760 from 2025-12-17 through 2026-12-16. Each 30m series 4,320 from Sep 18 2026. Each 5m series 25,920 over same 90 days except Gate 8,800 from Nov 16 10:40, missing 17,120 per asset. 199,760 total. Hourly decisions, finer SOL outcomes only.|
|[M05](../m05-validation/provenance-report.md), [expanded cases](../m06-validation/expanded-validation/cases.json), [target](../m06-validation/final-audit/target.json)|Dec 20–21 2026 SOL/USDT snapshots, 53+46 M05 responses, two expanded diagnostic cases and one final case. Five abstentions, including diagnostic reporting rather than five independent admission attempts. Earlier short candle windows and Dec 1–16 2025 extension already exposed. No backfill into decisions.|
|[Paths](../m06-validation/final-audit/paths.json), [trade refinement](../m06-validation/final-audit/refine.json)|251 minute-source and 82 trade-source records, plus 33 targeted records in final audit. Selected historical outcomes only. No same-venue minute/trade request start within any of this study's seven remaining ambiguous windows across all rules and halves.|
|Synthetic fixtures|Relative time, invented prices and references. Only behavior and arithmetic tests.|

Original manifests retain request URLs, event ranges, failures, timestamps and body hashes. Reproduction requires authorized workspace siblings including expanded-history, expanded-meta, path-audit and M05 archives. Of 99 M05 bodies 45 are in Git and 54 local. No raw redistribution. The CLI pins the expanded manifest, checks local hashes and venue metadata via series, rejects incomplete outcome grids and assumes simultaneous closed-bar visibility for the proxy. Actual collection occurred after historical close. Latency and next-open feasibility remain unobserved.
