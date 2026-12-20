# V1 and V3 · evidence custody

All times UTC on 2026-12-20. First request 21:00:11.332217, final receipt 21:01:39.684274. Second start 21:12:19.278074, decision 21:12:52.418334, diagnostics through 21:14:00.744853. See manifest.json and ../m05-{sol,validation}/manifest.json for row-level source, request, receipt, HTTP and SHA-256. Checked ordered times, first request constructors, second pinned manifest, extraction and decision-specific endpoint bindings.

|Batch|200|403|451|404|308|Body verification|At cutoff|
|---|---:|---:|---:|---:|---:|---|---:|
|First|33|13|2|1|4|45 Git bodies plus 8 local, 45 duplicate local copies equal|53|
|Second|38|6|1|1|0|46 local, stored facts re-extracted|43|

Zero manifest-only here. Without workspace originals 54 bodies are unavailable. A digest alone establishes no content. Errors and redirects count as responses. No future server dates observed. Secondary news server lag was 100303 and 101031 seconds. Excluded gap, issuance and funding_history diagnostics despite earlier effective times. Earlier null funding history remains missing. Hashes check retained bytes, never authorship, publication completeness or semantic truth.

KuCoin metadata SOL-USDT, SOL base, USDT quote, enableTrading true at retrieval 21:00:11.835315 and 21:12:19.769685. Only this venue had usable Spot binding. Binance SOLUSDT 451, Coinbase and OKX SOL-USDT 403 in both. All four attempted. The first uses KuCoin alone in analysis. The second uses zero admitted sources with KuCoin only for diagnostics. No cross-venue comparison. No inference of continued tradability.

Native Solana SOL has no token contract in the KuCoin network record. Both retained Solana sync-native pages identify the distinct wrapped token So11111111111111111111111111111111111111112. KuCoin SOL-network USDT contract, CoinGecko tether mapping and finalized Solana mint queries agree on Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB, six decimals, slots 483943709 and 483946727. Neither Spot matching nor RPC supply proves issuer control or a transfer route. https://tether.to/en/supported-protocols/ returned 403 twice. Aggregators can share upstream data.

m05_replay._run checks runtime keys separately from evidence, HMAC, producer ID, request/plan hashes, exact registry, venue metadata, source/time lineage, expiry and ledger consumption. A persistent ledger directory is needed across sessions. A local ephemeral key in case one authenticates replay under a shared trust domain. Case two rejects the absent envelope. Neither certifies external collection. Runtime exemptions and benchmark references must themselves be trustworthy.

|Domain|First|Second|
|---|---|---|
|Technical|Assessed, mixed 1h/30m|5m mixed, missing 20:48 1m confirmation|
|Liquidity|Partial snapshot|Displayed depth, fee assumption, no admitted book|
|Fundamental|Incomplete supply context|No complete unlock evidence|
|On-chain|Finalized slot, missing attributable flows|Daily stocks do not establish flows|
|Derivatives|Units and liquidation gaps|Funding and OI context only|
|News|Incomplete corroboration|Old secondary source|
|Macro|Dated context|No corroborated timely catalyst|
|Regime|Diagnostic BTC correlation|Same-venue diagnostic only|

All except first technical are INSUFFICIENT/unknown. See evaluation.json and original domain_assessments for actual reasons. Unavailable describes source failures, DEFER describes unperformed planning work, NOT_APPLICABLE needs specific runtime approval. Conflict blocks synthesis even with assessed evidence. Complete synthetic inputs exercise sufficient paths. No missing item becomes neutral or an automatic exemption.
