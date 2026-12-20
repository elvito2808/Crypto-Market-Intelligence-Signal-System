# Offline verification log

Directory /workspace/Crypto-Market-Intelligence-Signal-System. Git 2.56.1, python3 and /workspace/.cmiss-venv/bin/python 3.12.14, venv pytest 9.0.2. Default python3 -m pytest --version exited 1 (pytest absent), so used the existing venv. Local work started clean at 1c501bc5d37839a9eedb3f11599c0c3a4e86d1ee. git ls-remote origin refs/heads/main returned b392026da676286aef7cf8dad7be53599689e316. git fetch origin main and git merge --ff-only FETCH_HEAD succeeded. git fsck --full exited 0. Framework clean at the pin. No market calls.

Baseline full suite at b392026 passed 240, 0 failed or skipped, exit 0. Targeted test_m05_pipeline.py::test_offline passed twice (single and multi) with conditional offline, operational NO_SIGNAL. All four M-05 commands exited 0 and three archived comparisons matched. A preliminary file probe guessed the wrong archive directory and exited 1. Manifest paths resolved every body. The additional Git-only simulation reports 45/53 and 0/46 available.

|Stage|Passed|Failed|Exit|Diagnosis|
|---|---:|---:|---:|---|
|Initial new safety cases|13|6|1|Omission, high, volume, return, age, two-leg floor|
|First expanded suite|245|14|1|Synthetic registry had four venues but fixture registered two. Corrected fixture to include both remaining failures|
|Repaired suite|259|0|0|Original positive assertions retained|
|Follow-up negative probes|0|3|1|Skipped venue, partial overlap, benchmark contradiction|
|Repaired suite|263|0|0|Scoped runtime exclusions and benchmark inputs, containment|
|Caller precision probe|0|1|1|72-digit context caused REPORT_DRIFT, isolated archived precision|
|History and reference suite|285|0|0|Reproduction including 72-digit caller|
|Final boundary and alignment suite|290|0|0|0 skipped. Final verification 2.17 s before documentation|

The 245/14 run was piped through tail. Exit 1 there is inferred from pytest failures, not measured separately from tail. Diagnostic commands included the following.

```bash
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_m05_pipeline.py::test_offline
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_m06_safety.py --tb=no
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_m06_safety.py -k 'followup and not late' --tb=no
python3 -B -c 'from decimal import getcontext; from tools.m06_history import evaluate; getcontext().prec=72; evaluate()'
```

Final reproducible checks, all exit 0. Capture check confirmed 46 with unavailable empty. Original planning inputs P/Q/S/T/U each PASS, zero violations, NO_SIGNAL. No new behavioral scoring.

```bash
set -eo pipefail
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider
python3 -B -m tools.m05_archive_audit | cmp - docs/m05-validation/archive-audit.json
python3 -B -m tools.m05_sol_case | cmp - docs/m05-sol/report.json
python3 -B -m tools.m05_capture_check
python3 -B -m tools.m05_validation | cmp - docs/m05-validation/report.json
python3 -B -m tools.m06_history --manifest | cmp - docs/m06-validation/manifest.json
python3 -B -m tools.m06_history | cmp - docs/m06-validation/evaluation.json
python3 -B -m tools.m06_reference | cmp - docs/m06-validation/numerics.json
git diff --exit-code b392026 -- tools/m04_contract.py tools/m04_eval.py docs/t17-sealed docs/m04-acceptance.md 'docs/m05*'
git diff --check b392026
for x in P Q S T U; do python3 -B -m tools.m04_eval --input docs/t17-sealed/$x/input.json; done
```

The two body audits and manifest byte comparison require the capture workspace. Other replays and numerical comparisons use Git files. Report hashes from sha256sum follow.

```
67638feffac60dc7ebe6c33e6bb4d87dee6b424b5cf255dd749ff738408672b7  evaluation.json
23c94e3f4cf4afb047aa5a001f23b875c8a039f0ae20c7ec5267acbd06b37043  manifest.json
4b506083863b61df8aed37c7f70212553ab94304c906143a692dbe0ea9426fc7  numerics.json
```
