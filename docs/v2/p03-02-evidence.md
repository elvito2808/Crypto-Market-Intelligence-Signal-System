# V2-P03-02 | Offline technical signal engine

2026-12-30 UTC · v2/development · IN_PROGRESS · production_authorized=false

Verified base 07c9a9b86d63e15a85af880add98c9b8cbf9b4ea, tested code a8a8109ed46c7f97bc101415141704c2f7f419fc, protected main 4a43cc0849feccad298ccda38f138f08d1384c21, and AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c. P02 accepted by Agent 0. P03 integration follows the [engine contract](p03-engine-contract.md).

## Integration

|File|Responsibility|
|---|---|
|research/p03/engine.py|One explicit UTC cutoff, fixed registry order, B-only S01–S05, frame admission and provenance, frozen alpha decisions, coverage and overlap summary.|
|research/p03/ledger.py|Prevalidate an ordered 95-key batch, fingerprint canonical content, atomically link a complete file, reconcile existing bytes and reject conflicts.|
|research/p03/__main__.py|One-shot CLI for a named synthetic fixture or an explicit local accepted P02 directory. Labels source kind and records Git HEAD.|
|tests/test_p03_engine.py|Positive raw fixture and beta reference per method, all five equality boundaries, all-negative and missing-asset batches, cutoff and faults, source admission and publication recovery.|

Historical admission requires the independently accepted manifest SHA-256, full contracted coverage fields, and per-canonical-file hashes. A symbol with missing or rejected frames retains five frozen DATA_INVALID outcomes and per-frame source reasons. A noninteger timestamp cannot be classified by cutoff. Future integer rows are excluded before eligibility, calculation or evidence hashing. The eligible 600-row frame digests record which exact input windows reached the oracle. Source validity and technical insufficiency are separate. No final evaluation candles were scored. The P02 archive was used only for offline data verification.

Signal IDs use the accepted card formula. Non-signals receive the same stable decision key formula. Each record has the market, pair, immutable decision cutoff, code and specification hashes, dataset identity, frame reports, technical features and frozen status/reason. Signal records include exact Decimal-string levels, gross reward/risk, invalidation with both S03 boundaries, horizon and UTC validity times. Overlap groups are per symbol and cutoff, and carry all triggered IDs. No sizing or fills.

Generation time lives in the same immutable batch envelope and applies to all records. It is excluded from fingerprinting. Publication uses a same-directory staging file, sync and exclusive hard link. A reader sees the whole batch or no batch. A write failure after linking can leave a complete batch whose persistence was not confirmed to the caller. A retry verifies and reconciles it. A process killed during staging may leave an unreferenced .pending file. Publication assumes a Linux local filesystem supporting hard links and directory fsync. Integrity checks detect accidental corruption. External writes by an actor with filesystem access are outside the ledger's protection. A revision or provenance change may conflict with an existing key and is reported as such.

## Reproduction and output

Recreate /tmp/p01guard.py and /tmp/p01offline.py from [P01-03](p01-evidence.md). Both use the [P00 guard](p00-baseline.md) and its IPv4/IPv6 socket checks. Python 3.12.14 and the existing pytest environment. Run from the tested code checkout.

```bash
set -e
offline() {
  env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py "$@"
}
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=tests/test_p03_engine.py python /tmp/p01guard.py
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
offline research/p01/verify.py >/workspace/p03-p01.jsonl
cmp /workspace/p03-p01.jsonl docs/v2/p01-04-results.jsonl
offline research/p02/independent_audit.py /workspace/cmiss-p02-public
offline -m research.p02.history verify --root /workspace/cmiss-p02-public
mkdir -p /workspace/p03-synthetic
out=$(mktemp -d /workspace/p03-synthetic/run.XXXXXX)
offline -m research.p03 --cutoff 1767263400 --synthetic-fixture S01 --ledger "$out"
sha256sum "$out/"*.json
offline -m research.p03 --cutoff 1767263400 --synthetic-fixture S01 --ledger "$out"
sha256sum "$out/"*.json
```

The smoke fixture produced 57 SIGNAL, 38 NO_SETUP and 0 INSUFFICIENT_DATA, with 19 diagnostic overlap groups. First publication returned CREATED and repeat UNCHANGED. Fingerprint f15ab59ebe6ea13a57cf3a881264eddee329af6e61e31ddc2d3de6a2f58d5c6e. Both file SHA-256 readings were 4ce86ab90c1216322b3ed1a626d19f5036a9dedb77ed163b58b2f69e26d6b495. A new empty ledger uses a fresh generation time. The fingerprint reproduces at the same tested revision. The first focused test run had one failed test assertion about JSON frame-key order. Timeframe values and byte-invariance agreed. The assertion was corrected to compare named frames.

|Final verification|Result|Exit|
|---|---|---:|
|Focused P03 pytest|23 passed, 0 failed or skipped|0|
|Complete guarded pytest|814 passed (777 V1, 14 P02, 23 P03), 14 additional subtests passed, 45 optional skips, 0 failures|0|
|P01 runner plus cmp|726 records, zero differences, byte-identical to accepted P01-04|0|
|P02 independent audit|19 PASS, 437 pages, 570 artifacts, canonical 424080 / 212040 / 53010 rows|0|
|P02 original verify|Byte-identical manifest regeneration, 0 missing and 0 rejected|0|
|One-shot synthetic smoke and repeat|95 unique decisions, matching file hashes|0|

P01 result SHA-256 ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a. The pytest skips are existing optional dependency cases. No market data reacquired. Agent 0 reviews P03 acceptance. P04 remains gated.
