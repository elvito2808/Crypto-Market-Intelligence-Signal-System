# V3b · two receipt-time diagnostic cases

Dec 20 2026 cutoffs 22:18:55.096094Z (1h/30m) and 22:18:57.553397Z (30m/5m). Common closed end 22:00 UTC. cases.json contains per-venue computations. Shared context, correlated observations. Only matching bars, book batch, earlier metadata and context included. Historical downloads never enter decisions. KuCoin, Binance and Gate used diagnostically, zero authenticated analysis sources. Coinbase/OKX excluded after 403. All domain dispositions below apply to both. No exemptions.

|Domain|Disposition and evidence|
|---|---|
|Technical|Sufficient for diagnostics. Each venue 64 closed bars per interval for both assets. All 12 SOL venue/interval case views abstain under the price rule|
|Fundamental|Insufficient. Finalized supply 639616605.281902860 SOL, circulating 595913290.330945919. CoinGecko 639616642.9668105 at 22:17:55, differing snapshot. Epoch 1120 inflation fraction 0.03503681936932053. Dec 19 provider fees/revenue 268144/20692 USD. Unlocks 404|
|On-chain|Insufficient. Finalized slot 483965136. TVL 4028570539 to 4060534949 USD, pegged stock up 205065.75 USD. No SOL-specific labeled transfer or exchange flows|
|Derivatives|Insufficient. Open KuCoin SOLUSDTM perpetual, OI 9060519, 24h volume 393332 in provider units, multiplier 0.1. Funding 0.0001 at 16 UTC for 8h. No liquidation series or independently reconciled volume units|
|Liquidity|Insufficient. KuCoin best bid size 0.083 SOL below 1 SOL. Sweep bid 59.48083, ask 59.50, spread 0.01, sell impact 0.015414%, public 0.001 per side plus 0.02 reserve gives 0.15815083 USDT. Book and ticker ages below 1 s. Gate top covers and age below 2 s, metadata fee field 0.2 unverified. Binance covers but event timestamp absent. No fill inference|
|News|Insufficient. Solana RSS first item Dec 17 15:35 UTC, secondary Dec 19 15 UTC, no timely event corroboration. Incident and announcement availability does not prove absence of risk|
|Macro|Insufficient. BLS Nov CPI 3.7% year-on-year released Dec 10 08:30 ET. NY Fed Dec 17 EFFR 4.14%, blank revision indicator. No complete revision vintage or intraday surprise. Rates could affect risk demand, market-wide co-movement also possible|
|Regime|Sufficient for diagnostics. 63 paired SOL/BTC returns per window, split correlations and volatility in cases.json. KuCoin r 0.8322 hourly, 0.8797 half-hour, 0.8438 five-minute. No causal claim|

Both NO_SIGNAL, production false. Fail-closed diagnostic dispositions, no signed end-to-end replay, no conditional outcomes. Unavailable details remain unknown. No deferred material finding was waived.
