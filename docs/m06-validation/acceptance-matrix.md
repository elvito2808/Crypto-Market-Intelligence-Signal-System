# M-06 acceptance · IN PROGRESS

IDs map to the owner directive and earlier identifiers in requirements-traceability.md. Paths below refer to tools, tests or this directory. The scope of each PASS ends at the stated limitation.

|ID|Authority|Implementation|Verification and actual result|Evidence|Independence and limit|Disposition|
|---|---|---|---|---|---|---|
|V1a A1|§7.1|m05_archive_audit, m05_capture_check, m06_history|53+46 hashes and sizes, 3 late excluded|manifest.json|Shared host, 54 local-only bodies|PASS|
|V1b A2a|D-06/07 §7.2|identity, m05_sol_case, m05_validation|Four attempts twice, KuCoin active, network mappings consistent|provenance-report.md|Public cross-check, historic only|PASS|
|V1c A2b|§7.2 identity-metadata|same|Issuer 403 twice, second venue unavailable|provenance-report.md|No direct issuer confirmation|BLOCKED|
|V1d|§7.3|m05_replay|Tamper, binding, replay, expiry rejected|test_m06_safety, test_m05_pipeline|Synthetic runtime only|PASS|
|V1e A3|§7.3 domain-evidence|evaluate_snapshot|Local key or missing envelope|evaluation.json, provenance-report.md|No independent authenticated producer|BLOCKED|
|V2a|§8 level 3|indicators, m05_domains, m06_reference|6893 slots and 15 exact checks within bounds|numerics.json, numerical-validation.md|Alternate mathematics, common inputs|PASS|
|V2b|D-08|market_data, identity|Only one usable venue, T-05 raw absent|provenance-report.md|Independent real reference unavailable|BLOCKED|
|V3a B1|§9 skills D-07|m04_contract, m05_replay|Eight dispositions twice, scoped exclusions, no false use|evaluation.json, test_m06_history|Local replay and fixtures|PASS|
|V3b B2a/c|§9 domain-evidence|real adapters|Mixed, gap, material context insufficient|provenance-report.md|No complete admitted real case|BLOCKED|
|V3c B2b/B3|§§8–9|depth, hypothesis, replay|0.15029 USDT stress, positive synthetic only, production suppressed|numerics.json, test_m05_pipeline|Displayed sizes and fixtures only|PASS|
|V4a|§10.1–2|m06_history|Two byte matches, chronological prefixes and future rejection|evaluation.json, test_m06_history|Known cases, no prospective holdout|PASS|
|V4b|§10.3–4|outcome, summary|120 windows, 13 resolved, censored portfolio withheld|historical-evaluation-results.md|Independent recalculation, proxy only|PASS|
|V4c C2|§§10.5,12 transferred C2|policy and assessment|Sensitivity run, empirical validity inconclusive|policy-validation.md|No independently attributable external validation of policy and interpretations|BLOCKED|
|V5a C1|§11|full suite|240 → 290, P/Q/S/T/U preserved|test-results.md|Local regression|PASS|
|V5b|§12 AAF level 3|separate context and reference methods|Findings reproduced and corrected|independent-review.md|Shared host|PASS|
|Scope|§§4,14|production, trading, profitability threshold, M-07|No execution or acceptance test authorized for production|README.md|No readiness claim|NOT APPLICABLE|
|Closure|§14 Q-M05-ACCEPT A|handoff, status|V1c/e, V2b, V3b, V4c unresolved|This matrix|Owner scope preserved|BLOCKED|

Next eligible step is offline intake of timestamped original issuer and matched venue records, independently authenticated producer material with separately provisioned trust, complete timely evidence for applicable domains, and attributable policy review. A new approved sample must use its own cutoff. No new historical request can restore original availability. No new market access was needed for the recorded checks.
