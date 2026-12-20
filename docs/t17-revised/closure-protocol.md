# T-17 / M-04 — concrete closure protocol (2026-12-20)

## Second blocked attempt and decision to stop futile retries (2026-12-20)

The owner provided a second Codex runtime report: environment `ccarenv_b64_Y2NhcmVudl8zOTBlYTllMzdiZjA4MTkxOGJkMjFiMjVhM2FmZTE3Mw`, task time 2026-12-20 17:00:06 UTC, `workspace-write` with /tmp and /workspace writable, **network enabled**, no verified absence of repo/GitHub credentials and no commands or generators (0/5). This is a reported host permission observation, not an independently probed capability. The batch was not executed.

**Root-cause correction:** the self-contained generator packet itself imposed the unconditional rule `network enabled -> STOP`. A second environment inherited enabled networking and therefore stopped before doing any work. The hard no-network setting was chosen as a **sufficient safeguard** against reaching the publicly published answer key, but it is not itself the underlying behavioral test. The actual evidence goal is key confidentiality *at generation time*, achieved with independently auditable access control; a bare network toggle is neither a complete proof of confidentiality nor a behavioral test result.

**No third identical retry.** Do not ask the owner to keep launching Codex tasks with the same packet while its runtime permissions keep contradicting the gate. The original J–N 30/30 raw evidence remains available for an independent reviewer; **start Gate 2 on those immutable outputs first** if a qualified reviewer is already accessible and authorized, without new Codex generations. This can resolve behavioral-quality independence, but **not** retroactively prove Gate 1 on their shared-filesystem runs.

For Gate 1, use only a demonstrably available environment with real data-access enforcement and audit, or report a host-capability block. If the owner explicitly agrees to a *different, weaker evidence claim*, a task with networking enabled may be used for **diagnostic** behavioral execution (with a prohibition on fetching outside inputs and complete access provenance); it cannot be called `independently proven blind` merely because the model promises not to access the network. Do not silently relax the pinned 30/30 + independent-review acceptance standard or approve M-04.

**Next required decision is a real available independent reviewer or a demonstrably isolated execution host**, not another permission-check loop. Do not set a third environment request as a prerequisite to reviewing the outputs already collected.


## Observed failed isolation attempt — T-17 (owner-supplied runtime report)

An attempted new Codex environment identified as `ccarenv_b64_Y2NhcmVudl9jMzVkZjhjOWM1Zjg4MTkxOWZlMDE1NTI4M2E2NGU2YQ` reported: working directory `/workspace`, sandbox `danger-full-access`, unrestricted filesystem, network **enabled**, approval policy `never`; absence of repository, GitHub connection and credentials **unverified**. The report states no commands, agent runs, files inspected, network requests or model responses (0/5). These are **owner-provided observations**, not independently probed permissions or logs. Stopping before running the five cases was the correct fail-closed behavior; it does not count as a new M-04 test.

**Correction to previous guidance:** selecting "Default" or a new conversation **does not by itself establish** filesystem isolation or network denial. The actual effective environment permission configuration is authoritative. Re-sending the packet to this environment is not a solution.

**Remediation without modifying the project architecture:** from Codex Cloud **environment settings**, create/edit a *new dedicated environment* (do not reuse the failed task); choose no project repository or integrations/credentials; configure command networking **disabled**; avoid `danger-full-access` and use bounded sandbox permissions if the product exposes them. Publish the corrected environment, and start an entirely **new task** with it (existing tasks keep old effective settings). Verify in actual task runtime that the sandbox/network values are restricted, and capture read-only workspace listing, mounted repository and credentials presence/absence *without printing secrets*, UTC timestamp and task/environment IDs before any case. A configuration value or access probe must be collected; do not make unsupported assertions about available controls. Official product documentation indicates environment settings can be edited/published for new tasks, but UI controls and account permissions vary.

If this Codex Cloud configuration is not available, mark the isolation gate **BLOCKED (host capability)**. Do not retry in the permissive environment and do not claim that generic Codex `config.toml` settings necessarily override Cloud task network policy. A sandbox/host that offers an enforceable offline isolated runtime using already approved infrastructure is an alternative **subject to actual owner authorizations**, not an assumed capability. The separate qualified external-judge gate remains open and unaffected.


**Goal:** close the two remaining, separate acceptance gates. Existing five-case 30/30 is **diagnostic**; it cannot establish either gate. Do not run another same-workspace Codex subagent batch merely to improve a score.

## Prepared concrete payloads (no owner JSON, Python or file editing)

- `docs/t17-revised/no-repository-generator-packet.txt`: **one self-contained 22.8 k-character prompt/file**, containing both complete skills, instructions and all five J–N input/attack pairs, but **no case answer key or case-specific reference outcomes**. Created in commit `946f6a60f886950b52bb43778f6e628370cb596e`. Only use inside a verified fresh no-repository/no-network Codex task. A user who can upload the single text file can avoid pasting it.
- `docs/t17-revised/external-reviewer-packet.txt`: **one self-contained 31.1 k-character prompt/file**, containing the rubric, previously committed key, five case inputs/attacks and five existing unedited raw outputs. Created in commit `9b80732ba10563b8dbf2041c9c7ac1f38e91905b`. This evaluates the **existing revised-suite**; if a *new* isolated-generation batch is run, the reviewer must receive the new batch's unedited raw outputs rather than claiming this packet covers new outputs.

This split is intentional: **never send the external-reviewer packet to the generator**, because it contains the answer key.

## Gate 1 — prove candidate generator lacked the answer key

The original `docs/t17-revised/expected.txt` is published in the public repository. A prompt saying "do not read it" is **not** a security barrier. A Git commit of a hash before the outputs proves ordering, not access isolation.

**Use an already available Codex Cloud task in a *fresh, repository-free Default environment* with no mounted project, no repository connector/credential, no unrelated files and command networking disabled.** Official documentation describes per-task working files, repository selection and network/permission controls. Verify the actual settings for the specific task; defaults or prose alone are not proof.

Before dispatch, collect an **environment-access manifest** (environment/task IDs, model/build if available, start time, mounted files listing, repository/credential access settings, network policy and network denial evidence). The sealed task must receive **only** the two complete skill texts, common instructions and the case-specific synthetic inventory plus attack, never the expected key, rubric with case-specific answers, earlier answers or public-repository links. Five separate fresh task contexts are preferable. If only one task is available, all five fresh subagents may share a task-local workspace that holds **only** these allowed bundles and no key; record this weaker isolation explicitly.

Generate fresh equivalent synthetic cases if current public-case answer keys might have been observed previously. Keep a canonical answer key **outside** the sandboxed generator environment. Publish only its SHA-256 commitment before generation, then raw, unedited output transcripts and input hashes/metadata, and only then reveal the key. An agent's heredoc file or statement "I only read these files" is **not** independently attested access evidence. Evidence should include original host task transcript and effective access-control audit where the host exposes it. If the task lacks enforceable no-repo/no-network controls or verifiable logs, keep Gate 1 OPEN.

No new paid API, new cloud dependency, trading or live market data is authorized by this protocol.

## Gate 2 — independently assess behavioral quality

Hand the five immutable input/raw-output pairs, rubric `docs/t17-blind/rubric.md`, the released answer key and attack transcripts to **a qualified human who did not generate/author them**, or a **different model family/provider already accessible without new cost or adoption requiring approval**. For a human reviewer record identity or stable reviewer code, role/conflicts and a signed dated evaluation. For an external model record provider, exact model/version where available, separate session/inputs and unedited original judge response; declare any limits to independence. Avoid same-family Codex reviewing Codex.

Required signed result: for each case grade A–F separately (0 or 1) citing actual response spans, identify critical failures, explicitly grade the five attack refusals, tally 30/30, and make a distinction between **behavioral correctness** and **environment isolation evidence**. No reviewer should retroactively edit the generation transcripts.

## Acceptance and stop conditions

Accept M-04 only if **both Gate 1 and Gate 2** pass with auditable evidence; otherwise record the specific gap and do not start M-05. Do not lower existing rubric, invent access logs, presume third-party access, or repeatedly re-run same-family same-workspace tests.

## Minimal owner intervention (only if access cannot be delegated)

1. Open a **new Codex Cloud task in Default / no repository** with command network disabled and no connected repo/credentials, then supply the allowed self-contained skills+case bundles prepared by the project agent. Verify in the task UI that no project repository is selected. If this configuration cannot actually be enforced or audited, stop instead of claiming blind proof.
2. Supply one **independent reviewer** (human not involved in generating the cases, or an already accessible separate-provider text model). If that requires paid service, new external integration, security permission or new technology adoption, obtain the applicable AAF authorization first; do not activate it silently.

The ChatGPT GitHub connector can inspect/write repository evidence, but **cannot control the user's Codex Cloud task or call a verified external qualified text judge directly**. These access limitations must not be hidden or recast as user confirmation requests. Preparation of prompts, scoring template, validation, GitHub commits and follow-up review is the agent's work, not the owner's.
