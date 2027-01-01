# V2-P01-07B — Agent 0 review and negative research decision

2027-01-02 Asia/Tehran · AAF pinned 04e86fcba71291d4d1d14edb77787f9f9b35404c · review base 6589f353f75cae041e2a3a761f264da7236d518a · main 4a43cc0849feccad298ccda38f138f08d1384c21 · production_authorized=false.

## Independent review of published evidence

GitHub HEAD and main directly verified. Diff from tested/replayed eaf3da6f3af0aa42e0df0def9d750d7b52cbae17 is exactly two commits, only the three handoffs, evidence report, sanitized CSV and independent auditor; original implementation, protocol, tests and incumbent data unchanged. Reviewed auditor ed488f4580b4ca62795cef4b26588c2dc155b6a5: alternate recurrence, entry/exit/path checks, cost/equity sizing, mark/drawdown and post-stop checks, artifact/source hash checks. It is an independent software method on the same recorded source; it is not independent exchange evidence or live fill verification.

Direct Agent 0 CSV review (deterministic JS parser; numeric tolerance 1e-8 USDT for arithmetic, 1e-10 for incumbent joins):
- 156 uniquely keyed rows; 72 registered and six diagnostic rows per phase, every base/phase/direction represented.
- All rows reconcile gross_profit−gross_loss=gross_pnl, gross_pnl−costs=net_profit, fees+spread+slippage=costs, prefee_pnl−fees=net_profit, expectancy×resolved=net_profit (zero-fill rows treated as zero for the identity); nonnegative/within-denominator post-stop counts and zero unresolved reported. Registered gate reasons independently recomputed from published fill counts, daily mean and drawdowns; zero differences.
- All 72 registered long comparator joins independently matched archived S01B by phase, group, cost: net, daily mean and common 30m drawdown. Frozen incumbent CSV 408 rows, blob d93cf93822d178f9caee7ac9166175c47af331db.
- Raw/source counts, 56,448 P02 exact aggregates, 856 pytest +46 subtests, 45 optional skips, 20 isolated unittest passes, 726 P01 parity, 78 audited books per phase, 211 hashed artifacts per phase and byte-identical repeat are **Codex reported and documented**, not freshly rerun or independently hash-verified by Agent 0 in this session. No market requests.
- Three private archive paths are not available in the present workspace; neither exact bundles in the project Drive folder nor Library title search yielded them. Archive retention and direct Agent 0 file/ledger/hash audit remain OPEN. No claim of archive deletion or data defect. Owner must retain original three bundles and provide them via existing private CMISS folder or upload. Preserve hashes in p01-07b-evidence.md; on receipt independently check safe extraction, file hashes, data/ledger provenance and auditor command. No need for new collection or replay to provide these files.

## Decision and mechanism-level diagnosis

All six base pooled books have negative daily mean in both phases. Five meet Development 100-fill floor; C-long only 84. All six miss Validation 50-fill floor. DD<=15% but this does not remediate negative expectancy. Every one of six has PF<1 in both phases. All six REJECT_DEVELOPMENT; Validation is only frozen retrospective comparator, also fails. No candidate selected, P05 GATED, Final Holdout DENIED, no promotion. **Research outcome REJECTED** at published-evidence level; archive acceptance remains pending. Not a claim that the strategy is universally invalid or live results are known.

|Book|Dev fills|Dev gross (reference)|Dev modeled costs|Dev net|Dev PF|Val fills|Val net|Val PF|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|A-long|109|-84.07|217.61|-301.68|0.351|34|-31.05|0.740|
|A-short|158|5.43|316.31|-310.88|0.550|14|-56.81|0.158|
|B-long|109|-84.07|217.61|-301.68|0.351|34|-31.05|0.740|
|B-short|158|33.32|316.25|-282.93|0.583|14|-56.81|0.158|
|C-long|84|-67.96|167.70|-235.65|0.344|25|-39.61|0.590|
|C-short|118|29.75|236.18|-206.42|0.587|10|-20.84|0.432|

- Long Development gross negative across variants; even cost-free fixed-trade accounting would not establish edge. A/B-long identical in observed books (not proof that variants always identical). B-short reduced Dev loss vs A, not Validation; C-short least-negative pooled, but 10 Validation fills and PF 0.432. C-long had fewer fills and lower aggregate Dev loss, but worse per-trade net (−2.81 vs −2.77) and worse Validation net than A/B. No robust entry confirmation benefit demonstrated.
- Short Dev gross positive but far smaller than modeled costs; cost sensitivity changes eligible trades (not fixed sample). Three 2x short Development books positive with 33/34/21 fills only; fail sample floor. All Validation pooled sensitivities nonpositive, including zero-trade cases.
- Every base pooled post-stop 3-bar hit count is zero; 5-bar hits are 2/83 A/B-long, 2/115 A-short, 2/114 B-short, 1/64 C-long, 1/85 C-short in Dev; zero in Val. Counts from different variants overlap; do not aggregate as independent trades. No evidence for blanket wider stop from these windows.
- No-ADX diagnostic worse net than registered counterpart for each variant/direction in both phases; more trades and negative net, no causal proof. Development all standalone base asset/variant/direction books negative. ETH A/B-long positive +33.87 on 17 Validation fills, too small and previously negative; no symbol selection on Validation.
- S01B pooled 30m −95.71 Dev, −19.43 Val, versus all 15m long base books worse net and daily means both phases. S01B also rejected on this subset; no inference of incumbent profitability. Resolution differs; no matched short incumbent. Hypothetical short borrowing/funding not modeled. Exact Vembit platform engine parity unverified.

## Next action

No further optimization or widening stops of these three fixed variants on reused Validation. Preserve all negative findings and the actual code. Next action is retention and direct archive audit, then mark the archival review complete; do not reopen this rejected strategy without a separately registered hypothesis and untouched evaluation. Existing P01-06B2 continuation retained; any separately requested new strategy is independent of this negative result. Main, VPS, scheduler and production unchanged; no cost or orders.
