# Authority and traceability

Read with acceptance-matrix.md. Decision source is ../../.project/status.md under each original ID. The owner's M-06 directive §§1–16 sets this execution scope. AAF v0.2 04e86fcba71291d4d1d14edb77787f9f9b35404c governs authority, SCP, workflow, portability and level 3 verification. AUTH-03/04/17/18 cover local changes, testing and simulation. The owner's branch instruction covers Git. AUTH-01/08/09/11–15 remain bounded.

|Decision|Owner requirement or historical disposition|Implementation and M-06 evidence|
|---|---|---|
|D-01 Q-02–05|Owner request only, Spot, adaptive horizon, documented conditional report|m04_contract, m05_replay, V3/V5 production suppression|
|D-02 Q-06–07|Owner-selected asset and multiple sources/venues|SOL-USDT, no discovery, V1/V3|
|D-03 Q-08–09|Model interface, free-first, no unapproved costs|Local CLI, V5|
|D-04|Success criteria and M-02 architecture|../architecture.md, evidence contracts V1–V5|
|D-05|Python 3, Markdown skills, JSON, CLI, pytest|test-results.md, no dependency change|
|D-06|Dynamic selection, graceful degradation, no mandatory venue|market_data, identity, replay, V3|
|D-07|Every eligible attempt and separate use/outcomes|m04_contract plus runtime exclusions, evaluation.json|
|D-08|Concurrency, deadline, asset/interval breadth and identity tracked in M-03, actual sources M-05, independent venue reference M-06|V2b remains open. T-05 reported 100 candles each and r=0.998407720922, raw upload absent here|
|Q-M05-ACCEPT A|Scoped engineering, synthesis and safe replay accepted, validation transferred|../m05-acceptance.md and ../m05-validation/acceptance-basis-audit.md|

M-01 and M-02 complete. M-03 partial. ../m04-acceptance.md closed M-04 and T-17 for planning (historically 5/5, seven invalid rejected, 30/30 rubric). Host and provider attribution limits remain. M-05 progressed through fixtures, local authenticated replay, 53 responses and a second 46-response capture, review repairs and 240 passes at 1c501bc5d37839a9eedb3f11599c0c3a4e86d1ee. See ../m05-progress.md and ../m05-validation/acceptance-matrix.md. A1/A2a/B1/B2b/B3a/B3b/C1 remain scoped historical passes. A2b/A3/B2a/B2c/C2 and historical C3 retain their recorded BLOCKED results. Option A supersedes the stage disposition only.

The planning and domain-evidence skills require eight dispositions, time and identity lineage, no invented observations, technical and liquidity support, conflicts visible and fail-closed abstention. These are safety invariants. Formula settings are research choices in policy-validation.md. Independent reference and historical verification are validation gates. Live capital, deployment and operational controls belong to separately authorized level 4. No required profit, BUY, minimum two successful venues per decision or new hosted infrastructure is inferred.
