# Provenance and custody

## Historical audit

The original manifest SHA-256 is 701f3ccb838b246ff950790c6d67854f23c33d7c5c56239c6c84f2e06a0af166. The audit matched every URL and RPC parameter against the original endpoint constructors, checked recorded start/receipt order, HTTP outcome, length and SHA-256 and inspected format-specific fields. This tests schema and recorded metadata, not proof of remote origin. The historical adapter validates the selected payloads in greater depth. All 45 Git bodies plus the eight workspace originals matched. The local HTML/RSS files were native_sol, wrapped_sol, token, inflation, news, secondary, cpi and macro_schedule. They were read at /workspace/<archive>/<name>.raw using the original manifest. No replacement requests were used for that audit. On a host lacking these bodies the audit explicitly reports UNAVAILABLE.

## New collection

Manifest SHA-256 8ef53e57058b32178f0f1d6f05def6f977de3e28bb939153bb612550c29353a8. Each record contains method by presence of rpc (read-only POST, otherwise GET), exact URL, parameters, status, UTC request and receipt, server date, byte length and raw SHA-256. All 46 bodies matched on the capture host. Local paths follow /workspace/<archive>/<name>.raw. The epoch_recheck record was initially named inflation_rate but the RPC was getEpochInfo. The actual inflation request is issuance. No inference from filenames. Git includes factual extracts, not the new bulk responses or pages. Redistribution rights for full third-party responses were not established. Source text and the full capture require authorized local access. Reproduce the factual extraction comparison with tools.m05_capture_check. Neither first-party claims nor transcribed release details are independent analyst attestations.

43 pre-cutoff requests, then three diagnostics. Total 38 HTTP 200, six 403 (Coinbase, OKX, Tether, KuCoin fee guide, fee table and futures documentation), Binance 451 and unlocks 404. The first funding history call used seconds and returned HTTP 200 with null data. The corrected millisecond query, inflation and missing-minute check arrived after cutoff. No bypass or paid access. All four registered Spot endpoints were attempted. Only KuCoin passed. Binance SOLUSDT, Coinbase SOL-USDT and OKX SOL-USDT remain candidate symbols only.

## Six distinct properties

| Property | Actual evidence and limits |
|---|---|
| Data-source independence | Solana mainnet finalized RPC, Solana documentation, KuCoin metadata, CoinGecko and government data. Aggregators can reuse upstream sources. Two endpoints from one vendor are not two authorities |
| Collection-environment independence | Both runs in the same cloud workspace. No independently controlled capture service was identified |
| Integrity | SHA-256 of recorded bodies and separate code pins, all checked locally. A person controlling the checkout could replace both |
| Producer authentication | Earlier HMAC authenticates a local adapter only. Historical identity_attested means registry match only. New case has no external envelope, so admission is denied. No production trust root or issuer-attested archive available |
| Semantic accuracy | Identity, timestamp, price, depth, unit and arithmetic cross-checks are scoped. Missing, stale or unverifiable facts do not become neutral |
| Independent review | Separate Codex task with fresh context on shared infrastructure. No external organizational or provider independence established |

Native SOL is the Solana base asset, distinct from classic wrapped SOL So11111111111111111111111111111111111111112. KuCoin maps SOL to chain sol without a token contract. Its USDT mapping and CoinGecko tether and mint lookups match Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB. Finalized mint supply has six decimals at slot 483946727. Mint existence alone cannot establish Tether issuance. Ethereum USDT has a different contract. Spot trading does not choose a transfer network. KuCoin's SOL-USDT metadata at capture had base SOL, quote USDT and enableTrading true. No current tradability implied.

To satisfy A3 an independently operated producer must provide actual identity and custody evidence, UTC acquisition and availability logs, original responses or permitted inspectable equivalents, instrument bindings, nonce/request and plan digests, validity period and an authenticated manifest. Establish its trust material independently of the payload and demonstrate verification and replay rejection. The local collector must not vouch for itself. No keys belong in this repository.
