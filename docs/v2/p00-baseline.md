# CMISS V2-P00-02 | Offline V1 baseline

2026-12-30 UTC · Codex Cloud · IN_PROGRESS · Agent 0 review pending · production_authorized=false

## Revisions and impact

Clean separate clone of https://github.com/elvito2808/Crypto-Market-Intelligence-Signal-System on v2/development. Existing work checkout at 54ca1db was left alone. AAF v0.2 checkout verified at 04e86fcba71291d4d1d14edb77787f9f9b35404c.

- P = 4cf730409e21d29ee61e94f9fd698ab58633254b (reported pilot code, detached worktree, installed state unverified)
- B = 4a43cc0849feccad298ccda38f138f08d1384c21 (original baseline and observed main)
- D = 9ae7ee087d81c86541d9cbc6fc57b6bca78d2f1d (verified development input)

Use the full hashes above for P, B and D. `git rev-list --left-right --count P...B` yielded 0/7. `git diff --stat P B` showed 18 files (+525/-5).

- tools/api_keys.py changes status from direct indexing to keys.get. Missing entries return MISSING instead of raising KeyError. Do not rely on this at P.
- tools/pair_vps.py adds SSH device pairing and packaged transfer via stdin. tests/test_pair_vps.py adds five mocked cases. deploy/check-drive.sh writes and reads back a Drive probe via rclone. Neither operational command was run.
- docs/vps-pilot-fa.md updates operations guidance. HANDOFF.md and .project/status.md record continuity. docs/v2/README.md, docs/v2/agent-0-fa.md and docs/v2/handoffs/P00.md through P08.md introduce the plan and handoffs.
- `git diff --name-only B D` lists only HANDOFF.md, .project/status.md and docs/v2/handoffs/P00.md. No indicator, selection, signal or trading rule diff across P to D. D covers B's code and test tree. B was not separately executed.

## V1 reuse map

Recommendations only. Keep the existing V1 interfaces and gates unchanged.

|Source and interface|Decision and boundary|
|---|---|
|cmiss.py → tools/analyze.py run_requests, analyze, snapshot|Adapt orchestration and per-asset rejection handling. Current requests can collect live data, so use explicit offline inputs for regression.|
|tools/selected.py REGISTRY, lookup, request_assets|Reuse the 19 owner assets, aliases and Spot USDT restrictions. No rank-based membership or substitute pairs.|
|tools/market_data.py collect, normalize and tools/incremental.py restore, remember|Adapt closed UTC boundaries, venue identity and cache checks. Default 1h, count 1–300, provider intervals differ. Cache reuse does not establish historical completeness.|
|tools/indicators.py validate, calculate, rsi, bands|Reuse Decimal series, SMA/EMA20, RSI14, MACD, ATR14 and bands20 with warm-up checks. Output signal is None. Period defaults alone do not define strategies.|
|tools/scenarios.py scan, evaluate, research_signal, decision|Preserve as V1 control. Replace selection in a separate future path. RESEARCH_BUY/EXIT and NO_SIGNAL incorporate admission and review constraints. EXIT assumes existing Spot holdings.|
|tools/scenarios.py friction, economics, first_touch, replay and tools/forward.py plan, evaluate|Adapt cost, ambiguity and frozen horizon checks. Historical touches and hypothetical fees cannot establish fills or independent returns.|
|tools/btc_context.py regime, beta, report and tools/btc_validation.py replay, prospective|Reuse descriptive 1h/4h context. Keep paired proxy studies separate from linked samples. No causal inference or signal override.|
|tools/btc_risk.py shocks, attach, portfolio and tools/spot_cost.py reference|Adapt conditional stress and reference costs. No inferred holdings, sizing or account fees.|
|tools/opportunities.py ranking, screen and tools/vps.py screen_view, report, cycle, flush|Keep hourly top-two alt selection as a comparator only. Replace that limit for future full-list coverage. Preserve slot checks and interrupted reports. Queue delivery does not prove receipt or timely judgment.|

## Offline reproduction

Use a fresh Linux clone at D and `git worktree add --detach /tmp/pilot-p00 4cf730409e21d29ee61e94f9fd698ab58633254b`. Both runs used the existing Python 3.12.14 environment matching requirements-dev.txt (pytest 9.0.2 and jsonschema 4.26.0). Default Python lacked pytest. No installs. No separate pytest config found. tests/conftest.py isolates key sources and data paths and stubs BTC collection. This alone does not block sockets.

Save the following as /tmp/p00.py outside Git. Run without Python optimization. The inherited libseccomp filter returns EPERM and the IPv4/IPv6 creation checks run before pytest. Use a clean process without inherited network descriptors.

```python
import ctypes as c, os, socket
s=c.CDLL('libseccomp.so.2')
s.seccomp_init.restype=c.c_void_p
ctx=c.c_void_p(s.seccomp_init(0x7fff0000))
for name in b'socket connect sendto sendmsg sendmmsg io_uring_setup'.split():
    n=s.seccomp_syscall_resolve_name(name)
    assert n>=0 and s.seccomp_rule_add(ctx,0x50001,n,0)==0
assert s.seccomp_load(ctx)==0
for af in (socket.AF_INET,socket.AF_INET6):
    try: socket.socket(af)
    except PermissionError: continue
    raise RuntimeError
os.execlp('python','python','-m','pytest','-q')
```

From each checkout root, with the environment path adjusted if needed, the wrapper executes `python -m pytest -q`. No test filters or plugin autoload.

```sh
env -i HOME="$(mktemp -d)" PATH=/workspace/.cmiss-venv/bin:/usr/bin:/bin PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python /tmp/p00.py
```

|Tree|Passed|Failed|Skipped|Excluded|Additional subtests passed|Seconds|
|---|---:|---:|---:|---:|---:|---:|
|P|772|0|45|0|0|24.89|
|D|777|0|45|0|14|23.74|

D repeated with PYTEST_ADDOPTS=-rs before python, same counts in 23.58s. Missing optional imports accounted for all D skips (pandas 23, trafilatura 16, cryptography 3, numpy 1, ccxt 1, fredapi 1). Module-level skips can hide multiple cases. P skip reasons were not separately enumerated. The five added pairing tests include a subTest loop. No failure observed in either run. Coverage includes tests/test_indicators.py, test_scenarios.py, test_forward.py, test_btc_context.py, test_btc_risk.py and test_vps.py under tests/. No inference about provider availability, live service health or profitability.

## Private evidence gap

0/47 files verified. No CMISS-hour-*.json found in the workspace, inspected workspace ZIP listings or connected Drive search including direct listing of the matching CMISS folder. No VPS contact. This does not establish loss. Historical totals only per [plan](README.md) are 94 samples, 65 WAIT, 29 INSUFFICIENT_DATA and zero KuCoin BUY/EXIT. No timestamps, actual schema versions, uniqueness, gap count or SHA-256 values can be attested. No manifest fabricated.

Agent 0 needs an authorized private read-only copy or folder reference and expected UTC slot range. Outside Git, preserve originals and index each expected slot against all candidate files. Record filename epoch, slot_utc, screen.hour_end, schema (expected cmiss-vps-v1), commit, production_authorized=false check, pipeline, duplicate slots, analysis IDs and SHA-256 of original bytes. Flag malformed, interrupted, mismatched and missing slots separately. Reconcile adjacent 3600-second steps and range endpoints before counting coverage. Keep manifest private.

## Offline rollback procedure only

1. Preserve the current SHA, uncommitted changes and private stores separately. Stop if target identity or data compatibility is uncertain. Keep scheduling and deployment out of scope.
2. Verify the chosen commit with git rev-parse and compare it to the full hash above. Use B for original development, P for pilot parity or D to inspect the pre-documentation state. Use git worktree add --detach with a fresh empty destination and that full SHA. Verify HEAD and clean status there.
3. Use disposable storage, no credentials and the isolation above. Compare regression results and report schema against the selected revision. P lacks the newer pairing utility and key fallback. Never replay a missed live hour.
4. Discard no records. Return to the untouched checkout for normal development. Any shared-branch reversal requires a separate reviewed revert. No reset, force push, VPS change or service start. Actual VPS stop remains unverified. P01 remains gated.
