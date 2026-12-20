# M-03 — Instrument identity: read-only provenance-aware metadata gate

AAF v0.2 pinned at `04e86fcba71291d4d1d14edb77787f9f9b35404c`. Follows CMISS D-02, D-06, D-07 and D-08. Metadata logic is **offline-testable** and **never proves authenticity of user-provided JSON**. No live API testing by the assistant, credentials, signing, order placement or auto-monitoring.

## Why this gate exists
`SOL` is a ticker, not a unique asset identity. A venue's symbol cannot establish a token's canonical project, blockchain or contract. Existing `docs/identity-sol-example.json` explicitly binds Solana/Tether to KuCoin SOL-USDT and Binance SOLUSDT with public market-page references. Such references need independent corroboration against official venue metadata; they are not an authentication mechanism.

## Official read-only instrument-metadata endpoints
Data source fields are enforced against these exact HTTPS hosts/paths and matching symbol parameters, based on the venues' own published API schemas:
- KuCoin Spot `GET https://api.kucoin.com/api/v2/symbols/SOL-USDT`; require code 200000, `data.symbol/baseCurrency/quoteCurrency/enableTrading`. Docs: https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-symbol
- Binance Spot `GET https://api.binance.com/api/v3/exchangeInfo?symbol=SOLUSDT`; require one matching symbol, `baseAsset/quoteAsset/status=TRADING/isSpotTradingAllowed=true`. Docs: https://developers.binance.com/docs/binance-spot-api-docs/rest-api/general-endpoints
- Coinbase Exchange `GET https://api.exchange.coinbase.com/products/SOL-USDT`; require matching `id/base_currency/quote_currency/status=online/trading_disabled=false`. Docs: https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproduct
- OKX public `GET https://www.okx.com/api/v5/public/instruments?instType=SPOT&instId=SOL-USDT`; require matching `instId/baseCcy/quoteCcy/instType=SPOT/state=live`. Docs: https://www.okx.com/docs-v5/en/#public-data-rest-api-get-instruments

These describe endpoints, **not claims of successful API requests**. Other formats, missing keys, mismatched base/quote/market, disabled markets and nonmatching URLs fail closed. Timestamped snapshots must be UTC, not future, and at most 24 hours old. Recorded raw responses and source URLs remain **untrusted supplied evidence**; network provenance and canonical token/chain identity require external verification. Contract/wrapped-asset distinctions still require human/agent review and authoritative chain sources.

## Running with the owner on Windows (optional; owner-only live read-only check)
Open VS Code Terminal inside the repository after `git pull origin main`. First run `python -m pytest -q`; only proceed if the offline suite passes.

1. `python -m tools.instrument_metadata --identity-file docs/identity-sol-example.json --output instrument-metadata.json`
2. Read the resulting per-venue `outcomes` printed in Terminal; `MATCHED_UNVERIFIED_PROVENANCE` means **structural match only**. In the example only KuCoin and Binance have bindings; other registered venues are explicitly excluded in strict mode until separate canonical mappings are confirmed. If access fails (403, timeout, etc.) do not bypass restrictions.
3. `python -m tools.market_data SOL --interval 1h --count 2 --deadline 12 --identity-file docs/identity-sol-example.json --metadata-file instrument-metadata.json --require-metadata`

This uses separate online metadata and candle requests **only when the owner executes them**. `instrument-metadata.json` contains public API responses; keep it local and do not commit snapshots routinely. The resulting collector response lists `metadata_matched_sources`, per-venue exclusions, comparison coverage, and an `identity_status` of `METADATA_MATCHED_PROVENANCE_UNVERIFIED` (some match), `METADATA_MISSING_OR_REJECTED` (none match), or `SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION` (bindings without metadata). None means final asset/project identity confirmed; not a valid trading signal. A `NO_DATA` result blocks data-dependent conclusions.

## Evidence & quality status
- Local Python fixture regression exercises four adapter metadata formats, disabled/suspended markets, source URL spoofing, mismatched base/quote, stale/future timestamps, zero evidence, partial failure, and owner helper flow; separate structural tests ensure M-04 skills are discoverable.
- Actual producer/consumer interfaces, source contracts and failure paths tested **offline**. No automatic live API calls by the assistant.
- M-03.7 originally passed offline and owner reported live KuCoin/Binance data on T-07; this extension has **new** acceptance gates and requires a fresh Windows owner run if full cross-environment acceptance is required. M-03 is not production-ready or closed until provenance and necessary validation are accepted.
