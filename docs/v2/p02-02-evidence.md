# CMISS V2-P02-02 | Historical data acquisition and audit

2026-12-30 UTC · v2/development · IN_PROGRESS · production_authorized=false

Owner authorization Q-V2-003 covers the fixed public KuCoin Spot history. Verified branch input 9e32695b0930c5fa8ba2fb3e470c9e012767445b, protected main 4a43cc0849feccad298ccda38f138f08d1384c21, and AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c. Code and regression revision 65ecc255ea078217213ac47b75d6cb0fe5870fa3. P00 and P01 acceptance records retained.

The workspace cache contained three files including a sentiment cache. It did not supply the required 19-pair history. Prior pilot summaries were excluded. The [fixed contract](p02-data-contract.md) uses open-time epoch [1758412800,1798588800), 30m bars, and 100 days of warmup. The collector performs one sequential request per planned window with up to 1000 requested candles and at least 250 ms between successful requests. It uses inclusive startAt and endAt one second before the exclusive bound. Response bodies are stored byte-for-byte as base64 in exclusive-create, hashed page envelopes. The first run used the same request and parsing logic before the final mocked-error test and interrupted-response handling edits landed.

KuCoin documents a 1500 maximum and says it may omit no-tick periods. The observed BTC sample returned 1000 rows of seven fields, strict descending timestamps from 1760211000 to 1758412800, HTTP 200 and code 200000. [KuCoin Get Klines](https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-klines)

## Validation and conventions

The audit treats close time as open time plus 1800. It records malformed rows, out-of-window timestamps and ordering, and quarantines all rows at duplicated timestamps across pages as well as within a page. Conflicts are distinct from identical duplicates. Missing intervals are half-open in open-time coordinates. Page-level missing windows and symbol-level canonical gaps are written in the archive under audit/. Failed responses and request metadata remain in raw/ and manifest.json. The file map hashes all raw, canonical and audit files. Retrieval timestamps are retrospective and cannot establish historical availability or ingestion latency.

The canonical six-field JSONL rows are directly consumable by P01. Quote turnover is in separate timestamp-keyed JSONL. UTC 1h and 4h aggregates require exactly 2 or 8 consecutive children, with first open, extrema, last close and exact Decimal volume/turnover sums. The independent fixture confirms latest closes of 10:30, 10:00 and 08:00 at the 10:30 UTC cutoff. Coverage uses the latest *expected* close of each frame and requires 600 uninterrupted bars in all three frames. The first evaluation close is 2025-12-30 00:30 UTC and the last is 2026-12-30 00:00 UTC, yielding 17,520 possible decisions per symbol.

## Commands and regression evidence

From the repository root with Python 3.12.14, reconstruct the P00 guard and the guarded Python wrapper as described in [P01-03](p01-evidence.md). Both validate socket denial before Python runs. The following commands were used with a scrubbed environment and the existing virtualenv for offline actions.

```bash
python -m research.p02.history acquire --root /workspace/cmiss-p02-public
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=tests/test_p02_history.py python /tmp/p01guard.py
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py research/p01/verify.py >/workspace/p02-p01-regression.jsonl
cmp /workspace/p02-p01-regression.jsonl docs/v2/p01-04-results.jsonl
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py -m research.p02.history audit --root /workspace/cmiss-p02-public
```

The focused tests returned 14 passed. Full pytest returned 791 passed (777 V1 + 14 P02), 14 additional subtests passed, 45 optional dependency skips, zero failures or exclusions. The skips cover cryptography, numpy, ccxt, pandas, trafilatura and fredapi. P01 returned 726 comparisons with zero differences or skips. Its output SHA-256 is ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a and cmp exited 0. No strategy, parameters or statistical criteria changed.

## Dataset export and verification

In Codex, open the linked CMISS-V2-P02-KuCoin-30m.tar.xz file and select **Save as…** on a supported desktop client. Store the downloaded archive in owner-controlled storage and verify SHA-256 against the digest below. Owner-side download persistence awaits confirmation. The archive was extracted separately and verified offline before delivery. From the repository root on any supported machine with the P00 guard available, run the following against the extracted folder outside the repository.

```bash
sha256sum CMISS-V2-P02-KuCoin-30m.tar.xz
tar -xJf CMISS-V2-P02-KuCoin-30m.tar.xz
python -m research.p02.history verify --root /absolute/path/to/cmiss-p02-public
```

verify checks hashes, regenerates derived artifacts in temporary storage and compares the deterministic manifest. Both audit and verify are network-free. A matching archive SHA-256 verifies the transferred archive against this delivery. The included page envelopes preserve the origin metadata for review.

## Observed coverage and hashes

437 API requests and 437 responses. All returned HTTP 200 / KuCoin 200000, all 437 in descending order. Retrieval UTC 2026-12-30 17:55:26.546734 through 18:01:37.980706. Zero retries, failed responses, incomplete windows, quarantined records or missing intervals. 424080 expected, 424080 received and valid. 212040 1h and 53010 4h aggregates. 17520 common usable evaluation slots. Collector, audit, archive extraction, guarded verification, fixture and regression commands all exited 0. Archive creation used XZ_OPT=-3 tar -C /workspace -cJf /workspace/shared/downloads/CMISS-V2-P02-KuCoin-30m.tar.xz cmiss-p02-public. Verification regenerated the manifest from the extracted archive and matched it byte-for-byte, with 570 artifacts indexed.

|Artifact|SHA-256|
|---|---|
|Archive manifest.json, schema cmiss-p02-1|195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72|
|CMISS-V2-P02-KuCoin-30m.tar.xz|ff220f74984355489e20ee57f39be8fee21bd578f972bd8764864c1bf678a45e|

|Symbol|Expected|Received|Valid|Missing|Rejected|Longest 30m run|Warmup ready|Usable slots|1h|4h|
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
|BTC|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|ETH|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|SOL|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|BNB|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|ADA|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|LINK|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|XRP|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|TRX|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|DOGE|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|LTC|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|SUI|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|HBAR|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|UNI|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|ICP|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|ARB|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|FIL|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|VET|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|SEI|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|
|TIA|22320|22320|22320|0|0|22320|Yes|17520|11160|2790|

## Real-data cutoff check

The verified dataset was loaded into both accepted P01 implementations at 2025-12-30 10:30 UTC. All 19 symbols prepared successfully in both engines. In each engine the three summaries, all 15 feature dictionaries and all 15 decisions were identical with the whole dataset and a prefix containing only rows closed by the decision instant. Each latest end matched the expected UTC grid. The guarded command exited 0. To reproduce, save the following as /workspace/p02-cutoff-check.py and run it from the repo root.

```bash
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py /workspace/p02-cutoff-check.py /workspace/cmiss-p02-public
```

```python
import json
from pathlib import Path
import sys
from datetime import datetime

sys.path.insert(0,str(Path.cwd()))
from research.p01 import alpha, beta
from research.p02.history import SYMBOLS

root = Path(sys.argv[1])
t = int(datetime.fromisoformat('2025-12-30T10:30:00+00:00').timestamp())
checked = {}
for symbol in SYMBOLS:
    frames = {frame: [json.loads(row) for row in (root/'canonical'/symbol/(name+'.jsonl')).read_text().splitlines()]
              for frame,name in ((1800,'30m'),(3600,'1h'),(14400,'4h'))}
    prefix = {frame:[row for row in rows if row[0]<=t] for frame,rows in frames.items()}
    for engine in (alpha,beta):
        actual = engine.prepare(frames,t)
        expected = engine.prepare(prefix,t)
        assert bool(actual) == bool(expected)
        if actual:
            for frame in frames:
                summary = engine.inspect(actual,frame)
                assert summary['end'] == t-t%frame
                assert summary == engine.inspect(expected,frame)
            for strategy in ('S01','S02','S03','S04','S05'):
                for variant in ('B','L','H'):
                    live = engine.features(actual,strategy,variant)
                    prior = engine.features(expected,strategy,variant)
                    assert live == prior
                    assert (engine.decide(strategy,variant,live,t,symbol+'-USDT') ==
                            engine.decide(strategy,variant,prior,t,symbol+'-USDT'))
        checked.setdefault(symbol,{})[engine.__name__] = bool(actual)
print(json.dumps(checked,sort_keys=True))
```

## Acceptance

Engineering evidence ready for Agent 0 review. Owner-side retention of the exported archive awaits confirmation. Historical data is limited to this KuCoin public source and acquisition time. The audit establishes coverage and consistency, and results measure data readiness. P02 remains IN_PROGRESS and P03 gated.
