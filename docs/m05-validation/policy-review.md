# Policy review and limited technical review

Authorities are the owner's integrated directive, docs/architecture.md, skills/analysis-planning and domain-evidence, and AAF quality policy. No assumption below has demonstrated predictive performance.

| Rule | Classification | Decision |
|---|---|---|
| Account for eight domains | Authoritative | Keep explicit status, reason and evidence for every domain |
| All eight must always have a direction | Defect against adaptive selection | Replace with explicit runtime-approved NOT_APPLICABLE tied to request digest, plan digest, domain and reason. Missing or deferred material domains still block. Technical and liquidity cannot be exempted |
| Same context evidence on every venue | Defect | Permit runtime-specified context source sets within M-04 successful inventory. Keep full technical and book coverage. Separate outside sources stay exploratory unless properly mapped |
| Multiple closed intervals | Authoritative skill, exact count research assumption | Retain primary and one shorter confirmation. Independent timestamps, full alignment and a realizable future close required |
| EMA20, MACD histogram, RSI14, ATR14 | Configurable research assumptions | Keep deterministic baseline, no single crossover. Mixed readings block |
| Stop 1 ATR, target 2 ATR | Empirically unsupported | Research only. Revalidate at trigger after confirmation. No assumption of execution on a gap |
| 20 benchmark pairs | Research assumption | Minimum for calculation only. Check explicit percent unit, exact time grid, distinct base, common quote and returns above −100% |
| One primary interval maximum | Research assumption | Keep earlier of valid evidence horizon and configured deadline. Require next confirmation close strictly before expiry |
| Freshness | Safety constraint, thresholds research assumptions | Validate publication time as well as availability for releases. Per-domain limits within request ceiling. See domain report for numeric bounds |
| Single venue | Conditional authority D-06/07 | Only after other eligible attempts, record reasons and reduced coverage. No fabricated corroboration |
| Fees and size impact | Necessary safety constraint | Distinguish public estimate, observed depth and stress. Synthetic scenario retains top-level size requirement and reserves full spread plus costs on trigger and target notionals |
| Conflict and uncertainty gates | Safety constraint | Preserve high uncertainty, cross-source and opposing-domain blocks, check bid as well as ask |
| Reference venue | Research selection subject to authority | KuCoin preselected for continuity. Reject unverified or unavailable venue |
| Replay, producer and identity | Necessary safety constraint | HMAC, separate registry, expiration, digest and ledger checks retained. No claim of independent origin from local keys |

## Reviewer and findings

Codex task /root/review, launched with separate context and read-only review instructions on the shared machine, examined baseline 5f51fb4 and later the working changes. Host identity, model-family separation and institutional independence were not independently attested. No external acceptance. The reviewer reported direct reproduction of the following issues using tests/test_m05_pipeline fixtures. The implementation agent performed the repairs.

- High. A BTC perpetual could support SOL. Require the exact venue contract from the runtime identity record. Synthetic bindings only.
- High. Stale publication could be relabeled with a fresh observation. Enforce release TTL through expiry. Reject self benchmarks and impossible percentage returns.
- High. A 30m confirmation could not close inside the fixture's five-minute lifetime. Preserve expiry, change positive fixture to a 3m confirmation and reject expired trigger opportunities. Verify costs at the hypothetical trigger only.
- Medium. A wildly inconsistent non-reference bid was ignored. Bound both sides against local prices. Reject crossed or inadequate depth.
- Medium. Initially an exclusion could survive a different request sharing the plan. Add the request digest and a replay test with changed ID.
- Medium. Local registry comparison was ambiguous. Preserve the byte-identical archived output and explicitly distinguish local identity_attested from external_producer_verified. New report includes request ID, source counts and transient book size disagreement.

The reviewer separately recalculated historical and new indicator and benchmark results from raw observations, checked 53 + 46 hashes, the 20:48 gap, null history and cost arithmetic, and reran eight finding regressions. The reviewer did not independently verify external producer control or approve policy. Final request-binding and reporting fixes were tested by the implementation agent. B3 remains open for external validation of evidence sufficiency, timing, safety, interpretations and uncalibrated scenario choices.
