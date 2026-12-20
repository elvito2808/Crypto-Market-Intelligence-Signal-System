# Level 3 review and change impact

Codex task /root/review started with separate context, read-only on the shared machine, examining b392026, M-05 reports, replay, domains, assessments and synthetic fixtures. A follow-up inspected new code and frozen protocol. This is separate reasoning with shared files and tools. Provider, model family, physical isolation, producer independence and institutional identity are unattested. No external acceptance or sign-off.

Reviewer reported SHA-256 checks on 99 bodies. Independent OHLCV aggregation matched 32 hourly windows per asset, 11 SOL and 12 BTC five-minute windows. Direct correlation agreed for 1h/30m/5m. A separate 72-digit computation checked 120 proxy states and 13 net returns within 1e-25. The reviewer found both real abstentions justified. Independently rerun main checks are in test-results.md. Reviewer-only computations are reported observations, not a second preserved implementation.

|Risk and reproduction in tests/test_m06_safety.py|Impact before repair|Repair|
|---|---|---|
|High, omission and skipped|Producer could omit registered bindings or excuse a venue by preference|m05_replay checks runtime bindings and approved exclusion keyed by request hash, plan hash, venue and exact reason|
|High, high/volume/partial|Same close hid impossible intrabar ranges or volume|reconcile checks contained bars and equality on complete nested windows|
|High, return/benchmark/late_reference|Misleading regime series could support a conditional hypothesis|Recompute both legs from matching primary bars and runtime reference closes, require availability and locator|
|High, age|55-minute book admitted by long requested TTL|15 s admission cap in addition to original TTL and future checks|
|High, two_leg_floor|Direct assessment with permissive synthetic verifiers accepted target 100.3 against 100 at 0.2% per leg|m05_assessments checks both notionals and supplied spread. Strict replay retains independent economic verification|
|Medium, high caller precision|Changing Decimal context caused REPORT_DRIFT|m06_history fixes replay precision 28 and study 40. Regression runs with caller precision 72|

Reproduce with the commands in test-results.md. Real production authorization remained false throughout. The generic assessment builder trusts its injected verifiers and supports partial assessments. It is not the final admission boundary. Only authenticated replay checks complete domain coverage or approved exemptions and suppresses operational fields. Never expose a direct builder result as an authorized signal.

Runtime integration change for regime rows requires benchmarks keyed by (venue, benchmark pair, interval), with source_locator, available_at and closes mapped by UTC close. Skipped venues require venue_exclusions keyed as above. Missing trust inputs fail closed. Return tolerance 1e-20 percentage points accommodates fixture rounding while rejecting material conflicts. Runtime references still depend on trusted provisioning. Historical reports use neither new conditional path and reproduce unchanged. The synthetic fixture now accounts for four registered venues, aggregates 3m volume into hourly, and uses consistent return and reference series. No prior assertion removed. No M-04 changes or changes to stored M-05 evidence.
