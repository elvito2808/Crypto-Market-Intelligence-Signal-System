# SOL/USDT public evidence case • 2026-12-20 UTC

M-05 IN PROGRESS. Owner permission covered free public market reads for this validation only. No account access, orders, paid services or deployment. Historical capture only. Start from CMISS 02948e2d64e967e4c9727d8df10e80608def90e1 with AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c.

## Audit trail

[Manifest](manifest.json) records each GET or public read-only JSON-RPC POST, parameters, host-clock start and completion, HTTP status, server date, response size, SHA-256 and source outcome. 53 captures from 21:00:11 to 21:01:39 UTC. 33 HTTP 200, 13 HTTP 403, 2 HTTP 451, 4 HTTP 308 and 1 HTTP 404. One additional diagnostic HEAD on https://solana.com/docs/core/fees returned 308 pointing to /developers/docs/core/fees. The canonical developer documentation was retrieved directly. No restricted service was retried through alternative routes. HTTP success alone does not establish evidence quality.

All 53 bodies verified against manifest hashes. Git retains 45 raw bodies in raw/ including all four metadata outcomes. Eight complete HTML/RSS bodies (native_sol, wrapped_sol, token, inflation, news, secondary, cpi, macro_schedule) remain only on the capture machine under /workspace/<archive>/<name>.raw. Their hashes, URLs and timestamps remain in Git. These pages are not required for offline execution. News and CPI details in the report are manually transcribed from this capture. No availability earlier than receipt is assumed. The block time is an estimate, not the publication time of an RPC response.

## Identity and market

- [Solana native mint documentation](https://solana.com/developers/docs/tokens/basics/sync-native) distinguishes native SOL from SOL in a token account (classic wrapped mint So11111111111111111111111111111111111111112). [KuCoin SOL](https://api.kucoin.com/api/v3/currencies/SOL) identifies the Solana chain without a contract. CoinGecko solana identifies the native asset.
- [KuCoin USDT](https://api.kucoin.com/api/v3/currencies/USDT), [CoinGecko tether](https://api.coingecko.com/api/v3/coins/tether) and the Solana contract lookup agree on Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB. Solana mainnet finalized getTokenSupply confirms six decimals at slot 483943709. This differs from Ethereum USDT 0xdac17f958d2ee523a2206206994597c13d831ec7. A mint supply does not identify its issuer. Tether's supported-protocols page returned 403. No issuer attestation is claimed. A centralized exchange quote balance does not select a transfer network.
- [KuCoin Spot](https://api.kucoin.com/api/v2/symbols/SOL-USDT) returned SOL-USDT, base SOL, quote USDT and enableTrading true. The offline metadata validator passed for this historical response. Binance SOLUSDT 451 (restricted location), Coinbase SOL-USDT 403 and OKX SOL-USDT 403 are failed candidate bindings. Their books were also unavailable. No claim of delisting or corroboration. The example's trade-page locators are not API evidence. The archived registry uses the actual endpoint.

## Replay and findings

From the repository root run these offline commands.

    python3 -B -m tools.m05_sol_case
    /workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider

[Report](report.json) uses the final receipt time 21:01:39.684274Z, not the 21:00 bar close. No look-ahead from later data is allowed. The five-minute snapshot lifetime and ten-minute technical/metadata ceilings are conservative case assumptions. The report expired at 21:05 UTC. The adapter verifies the manifest against an out-of-payload constant and each retained body against that manifest. It builds the registry from separately captured currency, instrument, aggregator and finalized chain records. A random process-local key authenticates only the local archive adapter for a single run. Each run has an isolated replay ledger to permit historical reproduction. The same operator captured and pinned the files. Neither the pin nor HMAC establishes independent producer identity, market truth or independent review.

| Domain | Result and reason for gating |
|---|---|
| Technical | 64 consecutive closed KuCoin bars per interval, 1h and 30m. Both end at 60.05 USDT. Hourly close above EMA20 but falling, negative histogram and RSI 52.02. Half-hour close below EMA20, negative histogram and RSI 48.60. Mixed, one venue. |
| Fundamental | Finalized supply 639616626.163035408 SOL, circulating 595913311.470482977. Earlier CoinGecko snapshot differs. Inflation schedule and aggregate fees do not supply a dated unlock and revenue reconciliation. |
| On-chain | Finalized RPC supply, epoch and SPL supply share slot 483943709. TVL and supply cannot substitute for labeled finalized flows. |
| Derivatives | KuCoin SOLUSDTM, latest settled rate 0.0001, raw OI 9144807. No validated liquidation coverage or volume units. Future funding time excluded. |
| Liquidity | KuCoin sequence 22192706992, bid 60 for 23.282 SOL, ask 60.01 for 31.212 SOL. No valid size-specific costs, fee tier or slippage proof. Book is historical. |
| News | Latest Solana RSS item dated Dec 17. CoinDesk feed has older server date. No timely corroborated event. |
| Macro | BLS November CPI published Dec 10, 3.7% year over year. NY Fed and FRED EFFR 4.14% effective Dec 17. No timely causal evidence. |
| Regime | SOL and BTC quote USDT on KuCoin. 63 paired simple returns per interval. Pearson r 0.830694 hourly and 0.871936 half-hourly, checked against Python statistics. Overlapping samples do not establish persistent regime or direction. |

The adapter marks seven partial domains unknown and lists their rejected candidate sources separately. No inferred fees, neutral placeholders or invented analyst attestations. No conditional hypothesis. A separate negative replay with the local producer removed rejects the archive. Replay now handles independently timed confirmation bars and preserves valid technical analysis when no usable book exists. Neither change relaxes the scenario gate.

215 offline tests passed, zero failed or skipped, including eight new checks. No independent reviewer was available. Closing still requires trusted producer provenance independent of this capture, sufficient contemporaneous evidence and conflict handling for the complete pipeline, and independent validation of interpretations and scenario policy. No acceptance record. No M-04/T-17 changes or M-06/M-07 work.
