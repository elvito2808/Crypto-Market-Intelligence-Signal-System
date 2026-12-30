# V2-P01-04 | Temporal boundary verification

2026-12-30 UTC · v2/development · IN_PROGRESS · production_authorized=false

Clean input fa420533ebad92002fa9204ba98f22623b76348c, protected main 4a43cc0849feccad298ccda38f138f08d1384c21. AAF 04e86fcba71291d4d1d14edb77787f9f9b35404c. Final tested code 99f36e1f2bfb7b989cea62f7409d8d544812826c. [Full results](p01-04-results.jsonl) use the [previous encoding](p01-evidence.md), including B "=A" for identical values.

## Findings

- Historical detached f0d307a6ff986bb4655967f141ffd80d5f085ad2 passed its 631 comparisons. At 10:30 UTC, appending a 10:15 one-hour row to the S01 vector reproduced the defect. Alpha filtered at 10:00 and returned SIGNAL, SIGNAL, NO_SETUP, SIGNAL, NO_SETUP in S01–05 order. Beta filtered at 10:30 and returned five INSUFFICIENT_DATA. This was an additional diagnostic outside the original suite.
- Reviewed dbe53f1, dccd4d5 and 8b92862. Both engines now validate integer timestamps through the decision instant before selecting the last 600 closed bars. At fa42053 both rejected the 10:15 row for all five methods. All 631 original and 80 new comparisons passed.
- A separate oldest-end probe at fa42053 failed the contract on all three frames for both engines. Inserting a copy of the first of exactly 600 bars left the last 600 rows apparently valid. The diagnostic command exited 0 but both prepare calls returned usable state. At 99f36e1 alpha rejects in-window ends in the discarded prefix and beta requires exactly 600 eligible ends in the interval. Added 15 duplicate-oldest comparisons. All returned INSUFFICIENT_DATA / DATA_INVALID. No change to formulas, grid, statistical criteria, warmup or V1.
- Final run 726 unique records, 0 differences, 0 failed, 0 skipped, 0 excluded. Of 95 temporal comparisons, 25 exercise 30m, 35 each exercise 1h and 4h, 19 per method (B). 65 invalid results and 30 future-row invariance checks. Valid ends at 10:30, 10:00 and 08:00 UTC respectively. R03/R04 retain short, gap and duplicate coverage. Future integer ends, aligned or off-grid, leave indicators and decisions intact. Noninteger timestamps cannot establish eligibility and are rejected.
- Complete guarded V1 pytest at fa42053 and 99f36e1 returned 777 passed plus 14 subtests, 45 skipped, 0 failures, 0 exclusions each (21.90 and 27.27 seconds). Missing optional cryptography, numpy, ccxt, pandas, trafilatura and fredapi. No observed regression in exercised coverage.
- All successful verification commands below returned 0. Both previous output sets were byte-identical after filtering only the added rows. This exceeds the registered price tolerance. The 50 original vector hashes regenerated unchanged. No operational or performance inference. The same coordinator applied both supplemental input guards. Original authorship limitations still apply. Agent 0 review pending, P02 gated.

## SHA-256

|Artifact|Digest|
|---|---|
|research/p01/frozen.json|fd8752ffc45b7d218e4d6dad41509419e44ed24731408cab391a26bc595df083|
|docs/v2/p01-results.jsonl · original 631|7374c200c02d88d68a6b6cb2fee90e762e2e523ca055c3ffa3a43348c6419484|
|711 rows recovered by excluding duplicate-oldest|0ae278385b4a110cbf949716c6d3c307fe7723e990a6cadf47822c321fc095e0|
|docs/v2/p01-04-results.jsonl · final 726|ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a|

## Reproduction

Use Python 3.12.14 and the existing dev environment. Recreate /tmp/p01guard.py and /tmp/p01offline.py exactly as in [P01-03](p01-evidence.md). The pytest wrapper was byte-checked against the [P00 guard](p00-baseline.md). It executes python -m pytest -q. Use separate detached worktrees via `git worktree add --detach <fresh-path> <SHA>` for f0d307a, fa42053 and 99f36e1. Run from each root. Paths below normalize the temporary output names.

```bash
set -e
offline() {
  env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin python /tmp/p01offline.py "$@"
}
rev=$(git rev-parse --short=7 HEAD)
offline research/p01/fixtures.py > /tmp/p04-fixtures.json
cmp research/p01/frozen.json /tmp/p04-fixtures.json
offline research/p01/verify.py >"/tmp/p04-$rev.jsonl"
offline - <<'PY'
import sys
sys.path.insert(0,'research/p01')
from verify import *
frames = dict(cases())['S01']
frames[3600].append([T-900,'900','901','899','900','90'])
for m in ENGINES:
    st=m.prepare(frames,T)
    print(m.__name__,[evaluate(m,st,s)['decision']['status'] for s in METHODS])
for step in STEPS:
    f=dict(cases())['S01']
    f[step].insert(0,f[step][0][:])
    print(step,[m.prepare(f,T) is None for m in ENGINES])
PY
if [ "$rev" != f0d307a ]; then
  env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS=-rs python /tmp/p01guard.py
fi
```

From the delivery checkout compare the three runs and retained artifacts.

```bash
set -e
cmp /tmp/p04-f0d307a.jsonl docs/v2/p01-results.jsonl
grep -v '"case":"P01-04-' /tmp/p04-fa42053.jsonl | cmp - docs/v2/p01-results.jsonl
grep -v 'duplicate-oldest' /tmp/p04-99f36e1.jsonl | cmp - /tmp/p04-fa42053.jsonl
cmp /tmp/p04-99f36e1.jsonl docs/v2/p01-04-results.jsonl
git diff --exit-code f0d307a 99f36e1 -- research/p01/{fixtures.py,frozen.json} docs/v2/p01-{evaluation-protocol,strategy-cards,conformance-tests}.md
```
