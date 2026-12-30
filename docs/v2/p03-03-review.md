# V2-P03-03 | Agent 0 review and first-write validation correction

2026-12-30 UTC. P03 IN_PROGRESS; P04 gated; production_authorized=false. AAF pinned 04e86fcba71291d4d1d14edb77787f9f9b35404c.

Reviewed actual delivery HEAD 630eab9138d414203dcf80303105301eaaca11bf, tested a8a8109ed46c7f97bc101415141704c2f7f419fc, starting 07c9a9b86d63e15a85af880add98c9b8cbf9b4ea, protected main 4a43cc0849feccad298ccda38f138f08d1384c21. Compare showed two commits, only four P03 code/test files, evidence and three continuity files. Copied exact relevant GitHub blobs to separate local scratch; checked git hash-object against returned blob IDs. No final evaluation data scored.

## Actual independent execution
Recreated the P00 seccomp filter with the P01 offline wrapper (socket creation checked AF_INET and AF_INET6). Python 3.12.16; neither Python runtime had pytest. Ran the frozen P01 verify.py under guard, 726 checks, 0 differences, exit 0; regenerated output SHA-256 ed7e0cae2df6b80976ce267d2fff519781fcc31c0746b2f146c1239c7d25745a, exactly matching accepted evidence. Independently exercised synthetic complete 95-key grid (57 SIGNAL, 38 NO_SETUP), missing LINK (five insufficient, other 90 identical), future mutation byte stability, all five B positive fixture IDs with beta reference, first-write/repeat and content conflict. All passed.

Additional independent probes on *fresh* ledger (not an already populated ledger) exposed a material contract defect: original ledger only validated presence of signal fields and shape of provenance, not semantic consistency. Every following malformed record was accepted and publication returned CREATED:
- negative entry
- expiry before cutoff
- SHORT direction
- absent features on otherwise valid SIGNAL
- conflicting 30m input digest between strategies of same symbol
- bogus strategy-card SHA-256 repeated across entire batch

The 23 focused and 814 combined pytest passes, 14 additional subtests, 45 optional skips and two P02 audits are prior Codex results at a8a8109, not an integrated rerun here. They are valid historical evidence but do not cover the demonstrated first-write defect. No P04 entry.

## Correction
Agent 0 changed only research/p03/ledger.py (986eb7e6f03ea5d1dad3216cc757c384171748a9) and added tests/test_p03_ledger_validation.py (f8444998f9d3fe7a7a17d4e8926af06d529df5b6). On accepted immutable P01 card version, validate actual frozen specification file digests, consistent frame reports across strategies for one symbol, expected timestamp type, typed canonical evidence fields and exact recomputation of stored status/reason and signal from frozen alpha.decide using recorded features. Undefined indicators preserve DATA_INVALID. Reject semantic inconsistency before creating a ledger file; no P01 or P02 logic change. This proves internal consistency, not authenticity of arbitrary caller-supplied features; actual data integrity continues to depend on P02 manifest and loader, and external filesystem writes remain outside ledger protection.

Actual same six probes on fixed code: REJECTED INVALID_SIGNAL (negative entry, expiry, direction), INVALID_RECORD (missing features), INCONSISTENT_SYMBOL_FRAMES (different digest), INVALID_SPECIFICATION_HASH (bogus hash). Existing synthetic baseline, repeat and conflict probes still passed. New standard-library suite: four unittest test methods passed (including 14 invalid signal-field subcases, forged decision/feature cases, provenance conflicts, valid no-setup, undefined-indicator cases R02/R09 and all five positive vectors), exit 0. No new dependency. Reproduction from clean checkout with P01 offline wrapper:
```sh
python /tmp/p01offline.py -m unittest discover -s tests -p test_p03_ledger_validation.py -v
python /tmp/p01offline.py research/p01/verify.py > /tmp/p03-review-p01.jsonl
cmp /tmp/p03-review-p01.jsonl docs/v2/p01-04-results.jsonl
```
First command actually run under local guard; second executed before ledger correction (P01 unchanged), SHA-256 verified against accepted evidence, not a local cmp to full JSONL. Locally tested fixed blobs match GitHub: ledger 5062a1b859bda0114d33e5b872176eeef51f99dc; new tests e6939ef42e53f89c25d6b9119404547ab9fab06b.

## Next gate
P03-04: rerun the original 23 focused P03 tests and new tests together, full guarded V1/P02/P03 suite, 726 P01 exact cmp, P02 audits and synthetic CLI smoke on corrected code in existing Codex environment; report actual pytest counts including subtests and skips, tested SHA and evidence. No expected test-count claim prior to execution. Agent 0 reviews final readback before accepting P03. Keep P04 gated; no live tests, server, scheduler, cost, order, AI, market requests or final historical evaluation. No new owner design decision required.
