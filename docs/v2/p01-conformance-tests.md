# P01 independent conformance test plan v1.0
2026-12-30. Card rc2; protocol v1.0 at 9caa37b514a73d502cab4c59a073a863f5d85a44. Offline synthetic cases only. These are expected results, not executed results.

## Independence and outputs
Implementation A and B separately derived from cards, no importing or copying each other's logic, shared only data/contract/fixtures. B may use independent mathematical algorithms and standard library only. Run on same frozen inputs, retain full expected and actual decisions and numerical output. Exact decision and cutoff agreement, price tolerance 1e-10*max(1,abs(reference)). Report each discrepancy, do not edit expected outputs to fit. No independent agent is implied by two implementations authored in the same context. Prefer isolated Codex contexts for independent authorship, Agent 0 reviews evidence.
Reason comparison: INSUFFICIENT_DATA precedes NO_SETUP precedes LEVEL_GEOMETRY (only after all triggers true); use DATA_INVALID, CONDITIONS_FALSE, LEVEL_GEOMETRY, TRIGGERED as coarse reason codes. Additional diagnostic reasons optional and ordered by card clause. No production imports, no API calls.
## Frozen indicator-level golden cases
Each row supplies overrides on a fully valid baseline. Positive baselines: S01 UP4=true, Trend1=true, C=101,Hprior=100,Cprev=99,Hprev=100,RV=1.5,ATR=2. S02 UP4=true,Trend1=true, prior touch=true,all prior closes>=EMA50=true,C=101,EMA20=100,RSIprev=50,RSI=51,minL=98,ATR=2. S03 C4=105,SMA200=100,C1=102,EMA50=100,RSIprev=10,RSI=9,C=100,SMA5=104,ATR=2. S04 DOWN4=false,C1=101,EMA20_1=100,BWprev=.02,P20=.02,Cprev=99,Uprev=100,C=101,U=100,BW=.03,ATR=2. S05 RANGE4=true,ADX1=19,A=98,B=110,L=97,C=100,ATR=2.
|ID|Method|Override (none means baseline)|Expected|Stop|Target|
|---|---|---|---|---|---|
|01|S01|none|SIGNAL|98|107|
|02|S01|C=100|NO_SETUP|-|-|
|03|S01|RV=1.499|NO_SETUP|-|-|
|04|S01|Cprev=101|NO_SETUP|-|-|
|05|S01|RV missing, UP4=false|INSUFFICIENT_DATA|-|-|
|06|S02|none|SIGNAL|97.5|108|
|07|S02|RSI=50|NO_SETUP|-|-|
|08|S02|RSIprev=50.01|NO_SETUP|-|-|
|09|S02|prior touch=false|NO_SETUP|-|-|
|10|S02|one prior close below EMA50|NO_SETUP|-|-|
|11|S03|none|SIGNAL|97|104|
|12|S03|RSI=10|NO_SETUP|-|-|
|13|S03|RSIprev=9|NO_SETUP|-|-|
|14|S03|C4=SMA200|NO_SETUP|-|-|
|15|S03|SMA5=C|NO_SETUP|-|-|
|16|S04|none|SIGNAL|98|107|
|17|S04|C=U|NO_SETUP|-|-|
|18|S04|BWprev=.02001|NO_SETUP|-|-|
|19|S04|BW=BWprev|NO_SETUP|-|-|
|20|S04|DOWN4=true|NO_SETUP|-|-|
|21|S05|none|SIGNAL|96.5|104|
|22|S05|L=A|NO_SETUP|-|-|
|23|S05|C=A|NO_SETUP|-|-|
|24|S05|C=104|NO_SETUP|-|-|
|25|S05|ADX1=20|NO_SETUP|-|-|
|26|ALL|ATR=0|INSUFFICIENT_DATA|-|-|
|27|S01|ATR=100|NO_SETUP LEVEL_GEOMETRY|-|-|
All positive fixtures at t=2026-01-01T10:30:00Z, BTC-USDT, B. review_at and valid_until=11:00Z; analysis_until respectively 19:00,23:00,15:00,19:00,17:00Z. Repeat same input => same signal ID. Change parameter ID => different ID. No news/context input allowed.

## Raw OHLCV and execution cases (must implement)
R01 600 bars ending at cutoff per frame; constant close 100, O=100,H=101,L=99,V=10: SMA/EMA=100, ATR=2, RSI=50, ADX=0, BW=0, no setup all five. R02 all H=L=O=C=100 => ATR zero, all insufficient. R03 599 bars in any frame => insufficient. R04 duplicate, gap, reversed ordering, invalid H/L, negative volume, nonfinite value, misaligned timestamp separately => insufficient. R05 at 10:30 cutoff include complete 1h ending 10:00 and 4h ending 08:00 only; appended future data must not change result; future bars never accepted as current. R06 monotonic closes 100..699, H=C+1,L=C-1,O=C,V=10: ATR2, RSI100, ADX100 after warmup, EMA20=689.5 exactly to tolerance, EMA50=674.5; SMA20=689.5; population sd=sqrt(33.25); BW=4sqrt(33.25)/689.5. R07 monotonic descending positive closes 699..100 => RSI0, ADX100, ATR2. R08 tied directional movement outside bar => both DM=0. R09 S01 prior volume all zero => insufficient even if other clauses false. R10 compare raw indicators on deterministic oscillatory sequence (600 closes 100+(i%17)/10, H=C+.5,L=C-.5,O=C,V=10+i%5); no prespecified decisions, compare both independent outputs with recorded inputs. R11 create and freeze raw positive OHLCV case per strategy independently of evaluator, manually verify each derived indicator and trigger; require both evaluators SIGNAL; mutate each trigger to failure via raw case or supplied indicator fixture. R11 remains a required deliverable, not yet supplied.
E01 baseline S01 fill mid101 at t after decision; buy101.101, qty500/101.101, fee .5; stop mid98 sell97.902, exit fee on actual exit proceeds; net P&L = qty*97.902*(1-.001)-500.5. E02 next open<=breakout100 => cancel. E03 entry at exactly 11:00 => expired. E04 same bar high>=107,low<=98 => stop first. E05 gap open97 => sell reference97 not98. E06 target gap open108 => reference107. E07 missing path => unresolved. E08 cost-adjusted reward/risk<1 => no fill, preserve SIGNAL. E09 simultaneous repeated signal => one position per asset; no duplicated risk. E10 no holding => no exit. E11 max hold from fill, not signal; S03 later close above SMA5 => next-open exit if no prior stop/target. E12 30/60 minute latency expires; no clock extension. E13 95 statuses for 19x5, invalid one symbol => its five insufficient, remaining unchanged. E14 changing future price/news cannot change immutable record. E15 compare all parameter variants at indicator boundary. E16 no real order path.
## Acceptance
No skipped required cases; actual commands, exit codes, test counts, fixture hash and code commit recorded. Must compare independently derived raw indicator calculations and rule paths, not only duplicate boolean predicate checks. Synthetic evidence is not trading performance. P02 gated until Agent 0 verifies P01 requirements.
