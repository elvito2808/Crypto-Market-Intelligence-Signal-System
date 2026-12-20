# SOL/USDT second case

Decision cutoff 2026-12-20T21:12:52.418334Z. The preselected 5m primary and 1m confirmation end at 21:10 UTC. No post-cutoff diagnostic enters the report. Provider event time and collector receipt are separate. Receipt is the earliest assumed local availability. Look up evidence by the candidate IDs in report.json and manifest.json. The historical 1h/30m case at 21:01:39.684274Z remains unchanged and mixed. No search for a positive signal.

**Decision: NO_SIGNAL.** The authenticated adapter rejected absent external evidence. The exploratory M-04 plan and M-05 assessment path preserve incomplete observations without treating them as attested specialists. One successful venue, zero sources promoted to completed directional analysis. A numeric diagnostic is not an expert endorsement.

| Area | Evidence at cutoff | Applicability and limitation |
|---|---|---|
| Technical | SOL5 64 consecutive closed bars, close 60.15 after 60.08, EMA20 60.2802, RSI14 43.3063, MACD histogram −0.04665, ATR14 0.13625. SOL1 has 63 of 64 | Required. One-bar rebound amid weaker momentum. Missing 20:48 UTC opening bar prevents confirmation. No interpolation |
| Liquidity | latest_book sequence 22192739291. Bid 60.14 × 1.68 SOL, ask 60.15 × 31.726 SOL. ticker_fees 57 ms later shows matching prices, bid size 12.591 and ask size 7.8 | Required. Both cover test size 1 SOL. Different sizes indicate transient depth. No inference of fill probability |
| Fundamental | Finalized supply 639616623.258592902 SOL and circulating 595913308.566040471. CoinGecko total at 21:10:48 was 19.495914998 SOL higher. Dec 18 DefiLlama daily fees 268144 and revenue 20692 in provider USD series | Context. Snapshots differ in time and method. Preserve both, no average. Solana staking docs describe disinflation. No complete release schedule, no attribution of revenue to holders |
| On-chain | Finalized slot 483946727, epoch 1120. Chain TVL rose from 4028570539 to 4063043984. Change in USD-pegged circulating value from Dec 18 to 19 was −316248.74 USD | Context. Change in stock over a daily window measures neither gross bridge flow nor exchange selling. No labeled SOL exchange flows |
| Derivatives | KuCoin SOLUSDTM open, underlying SOL quote USDT. OI 9159716 raw, volume 393078.2 raw, multiplier 0.1. Funding observation 0.0001 at 16:00 UTC, 8h window | Context. Do not label volume or OI as base or quote without unit confirmation. No liquidation series. History null at cutoff, next scheduled funding excluded |
| News | Latest Solana RSS publication Dec 17 at 15:35 UTC. CoinDesk response server date Dec 19. Status feed provides operational context | No timely corroborated event identified in those feeds. Incomplete coverage cannot establish the absence of material news |
| Macro | BLS calendar and November CPI released Dec 10 at 13:30 UTC, 3.7% year over year. NY Fed and FRED EFFR 4.14% effective Dec 17 | Slow context still useful. Rate expectations could affect risk demand. BTC co-movement or venue-specific depth are competing explanations. No demonstrated intraday catalyst |
| Regime | SOL5 and BTC5 KuCoin 63 paired simple percentage returns. Pearson 0.743217, first 31 pairs 0.690574, remaining 32 pairs 0.831876. Population SD SOL 0.171430% per bar | Short sample on one venue. Co-movement varies by segment. No forecast or directional vote. BTC1 was not paired across the SOL gap |

## Time and cost assumptions

Primary age at cutoff about 172 s, within 300 s. Book and fee observations each under one second old, both constrained to 15 s. Metadata limit 600 s. Daily quantities and slower releases are dated descriptive context only. No common intraday TTL is imposed on monthly publication or daily inventory. No timed directional eligibility is granted to those observations.

The official public KuCoin allTickers response for SOL-USDT reported takerFeeRate 0.001 and coefficient 1. Public assumption 0.1% each way. No account tier or discount assumed. The fee documentation pages returned 403. The ordered depth sweep consumed only the best level on both sides for 1 SOL, so displayed impact beyond spread was zero. One tick of discretionary stress per leg gives 0.01 spread + 120.29 × 0.001 fees + 0.02 reserve = **0.15029 USDT** round trip. This immediate book diagnostic differs from the future trigger/target model. No execution or order.

Three subsequent diagnostics at 21:14 UTC are excluded. The gap probe returned 20:47 and 20:49 only. Solana getInflationRate returned epoch 1120, total 0.03503681936932053. The corrected funding history returned three observations with rate 0.0001. Their earlier effective times do not move their availability before the cutoff.
