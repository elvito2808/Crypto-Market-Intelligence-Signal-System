# V2-P01-07B | Executed 15m pullback research

2027-01-02 Asia/Tehran · v2/development · Agent 0 review pending · production_authorized=false

Preregistration 9f82a5fd1f1723de4b62aeba5848db426aa6add6, unchanged implementation 8c46242d84abc7658f758e6ec5b7f9c3f8d2a998, tested and replayed checkout eaf3da6f3af0aa42e0df0def9d750d7b52cbae17. Independent output auditor ed488f4580b4ca62795cef4b26588c2dc155b6a5. Main 4a43cc0849feccad298ccda38f138f08d1384c21. AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c.

## Data and execution

One explicit acquisition invocation exited 0. 114 public KuCoin Spot GETs, 114 HTTP 200 responses and 112896 validated 15m candles. BTC/ETH/BNB each had 38 descending pages and 37632 contiguous rows, with zero rejections, retries, or missing bars. Manifest SHA-256 74dffc13e46c86e5deeb70d203ba49b6cf2e51aad03aad11c7808706451a57df. UTC open range [2025-09-21, 2026-10-18). All 56448 aggregated 30m bars exactly matched admitted P02 OHLCV. The P02 archive and manifest matched SHA-256 ff220f74984355489e20ee57f39be8fee21bd578f972bd8764864c1bf678a45e and 195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72. Safe extraction verified member paths/types and uniqueness. Holdout acquisition and replay remained gated.

Under the P00 guard, pytest returned 856 passed, 46 additional subtests passed, 45 optional skips and 0 failed. The isolated 20 unittest methods passed. P01 reproduced all 726 records byte-for-byte, SHA-256 ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a. Integrated regressions and cmp exited 0. Python 3.12.14 and the existing virtual environment.

Development 2025-12-30 to 2026-08-06 UTC and Validation to 2026-10-18 UTC each used 72 registered and six no-ADX diagnostic books. Validation verified the Development code, source, manifest and every listed artifact before scoring. The independently written auditor recomputed trend features, directional signal counts, exact logical event order, conservative path hits, fees, spread/slippage, sizing, cash, net marks on every 15m bar, daily means, drawdowns and the post-stop censor counts. It checked the hash of each of the 211 artifacts listed per phase. The alternative indicator recurrence and accounting recomputation are software checks on the same recorded source. Existing independent synthetic fixtures cover unresolved boundary positions. The detailed CSVs include entry and exit UTC epochs, fees, risk, regimes, MFE/MAE and post-stop outcomes. All research short outputs are separated and hypothetical.

## Reproduction

Recreate the P00 seccomp wrappers as documented in [P01-03](p01-evidence.md). Perform online acquisition only if a fresh public data pull has been authorized. To reproduce the recorded replay, use the retained raw pages and original P02 archive.

```bash
offline() {
  env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py "$@"
}
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
offline -m unittest discover -s tests -p 'test_pullback15*.py'
offline research/p01/verify.py >/workspace/p0107b-p01.jsonl
cmp /workspace/p0107b-p01.jsonl docs/v2/p01-04-results.jsonl
# The acquisition command used, separate from all offline verification
# python -m research.pullback15 collect --root /workspace/p0107b-15m
raw=/workspace/p0107b-15m
p02=/workspace/p0107b-p02/cmiss-p02-public
archive=/workspace/shared/downloads/CMISS-V2-P02-KuCoin-30m.tar.xz
dev=/workspace/p0107b-dev
val=/workspace/p0107b-val
offline -m research.pullback15 replay --root "$raw" --p02 "$p02" --archive "$archive" --out "$dev" --phase development
offline tools/audit_p0107b.py "$raw" "$dev"
offline -m research.pullback15 replay --root "$raw" --p02 "$p02" --archive "$archive" --out "$val" --phase validation --development-manifest "$dev/manifest.json"
offline tools/audit_p0107b.py "$raw" "$val"
offline -m research.pullback15 replay --root "$raw" --p02 "$p02" --archive "$archive" --out "$dev-repeat" --phase development
offline -m research.pullback15 replay --root "$raw" --p02 "$p02" --archive "$archive" --out "$val-repeat" --phase validation --development-manifest "$dev/manifest.json"
diff -qr "$dev" "$dev-repeat"
diff -qr "$val" "$val-repeat"
```

## Pooled base results

|Variant|Dev fills|Dev net USDT|Dev daily %|Dev DD15m / 30m %|Val fills|Val net USDT|Val daily %|Val DD15m / 30m %|Joint gate|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
|A-long|109|-301.68|-0.013976|3.0168 / 3.0168|34|-31.05|-0.004252|0.5062 / 0.5062|REJECT_DEVELOPMENT|
|A-short|158|-310.88|-0.014371|3.6481 / 3.6002|14|-56.81|-0.007801|0.6055 / 0.5971|REJECT_DEVELOPMENT|
|B-long|109|-301.68|-0.013976|3.0168 / 3.0168|34|-31.05|-0.004252|0.5062 / 0.5062|REJECT_DEVELOPMENT|
|B-short|158|-282.93|-0.013058|3.3545 / 3.3545|14|-56.81|-0.007801|0.6055 / 0.5971|REJECT_DEVELOPMENT|
|C-long|84|-235.65|-0.010881|2.3565 / 2.3565|25|-39.61|-0.005432|0.6420 / 0.6420|REJECT_DEVELOPMENT|
|C-short|118|-206.42|-0.009487|2.6221 / 2.6183|10|-20.84|-0.002855|0.3752 / 0.3676|REJECT_DEVELOPMENT|

Every Development base book failed the positive-mean gate. C-long also failed the 100-fill floor. All Validation base books failed the 50-fill floor and positive-mean gate. No base book exceeded 15% drawdown. Zero unresolved positions and missing marks across both phases, including sensitivities and diagnostics. At 2x costs A/B/C short Development had positive means with only 33/34/21 resolved fills. Cost eligibility changed the trade set. Every pooled Validation sensitivity had a nonpositive mean. The results do not justify advancing these fixed variants. Reused periods and three symbols limit inference, and the preregistered final coverage gate requires at least ten symbols.

Base pooled post-stop hits at 3 and 5 bars respectively, with eligible denominators and zero censored in these cases:

|Book|Development 3 / 5|Validation 3 / 5|
|---|---|---|
|A-long|0/83 · 2/83|0/21 · 0/21|
|A-short|0/115 · 2/115|0/12 · 0/12|
|B-long|0/83 · 2/83|0/21 · 0/21|
|B-short|0/114 · 2/114|0/12 · 0/12|
|C-long|0/64 · 1/64|0/17 · 0/17|
|C-short|0/85 · 1/85|0/7 · 0/7|

The [sanitized CSV](p01-07b-summary.csv) contains 156 rows across both phases. Standalone asset and pooled results, all 1x/1.5x/2x costs, counts and net by regime, post-stop denominators and fixed pooled no-ADX diagnostics are separate. S01B incumbent columns are joined by phase, symbol group and cost for long portfolios. The [full registered incumbent table](p01-07-incumbent-comparison.csv) also covers the other variants and controls. S01B pooled 1x was −95.71 USDT, −0.00438% mean daily, 1.106% DD in Development and −19.43 USDT, −0.00265% mean daily, 0.653% DD in Validation. All three 15m long base books were lower on daily mean in both phases. Incumbent execution and marks are native 30m. Research execution is native 15m with an additional common 30m drawdown. A matched short incumbent is unavailable. Actual fills, intrabar sequencing, funding and borrowing remain unmeasured.

## Integrity and delivery

Both guarded replay runs and both repetitions exited 0. Recursive byte comparison returned 0 for each phase, including all manifests. Validation refers to the same Development manifest hash on both runs. Extracted delivery archives compared byte-for-byte to original trees. Retrieval UTC 2027-01-01 21:13:44.962354 through 21:15:04.612034.

|Artifact|SHA-256|
|---|---|
|15m raw manifest|74dffc13e46c86e5deeb70d203ba49b6cf2e51aad03aad11c7808706451a57df|
|Development manifest|5057c8274685e67afeaf6e854ebe67001dbd3564f598da083d2c96f30a49bf00|
|Validation manifest|10885acf5399a7c3bf2185f6873765d8b3e3a78c12fc030bbfa4a11f443003d7|
|Development metrics|a63bdc6f0593a2476a57e0fad785c3de22ff450c04a3405032caa43bc986f04e|
|Validation metrics|e1f8f91445cc149c86313b35c12fc9697fbc9f760e44980d358422d191b3c817|
|CMISS-V2-P01-07B-15m.tar.gz|1b50b4a390ea22ffaa5e77c43df093e7c70b612be8b37872becd8cb3c3ca7b14|
|CMISS-V2-P01-07B-dev.tar.gz|4d42896ccaf003a33eb18a8d2ed54c2343e627682625d56e92e316497753a29b|
|CMISS-V2-P01-07B-val.tar.gz|5d0424586c49dc059da808b160eb707f4f837206a4f7ad9909546e7d53350d55|

The three .tar.gz files are in the Cloud workspace under shared/downloads for owner pickup. Download each via Save as, verify sha256sum and extract with tar -xzf. The 15m archive contains original public response bytes and retrieval manifest. The two replay archives each contain all 78 books, full trade and mark CSVs, metrics and manifest. Owner-side retention awaits confirmation. Agent 0 reviews the evidence before acceptance. Final Holdout and P05 remain gated.
