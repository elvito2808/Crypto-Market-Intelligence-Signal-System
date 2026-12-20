# T-17 / M-04 — concrete closure protocol (2026-12-20)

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
