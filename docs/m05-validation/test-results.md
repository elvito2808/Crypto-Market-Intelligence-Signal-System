# Verification log

Working directory /workspace/Crypto-Market-Intelligence-Signal-System. No market access during these tests.

    /workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider
    /workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short
    python3 -B -m tools.m05_archive_audit | cmp - docs/m05-validation/archive-audit.json
    python3 -B -m tools.m05_sol_case | cmp - docs/m05-sol/report.json
    python3 -B -m tools.m05_capture_check
    python3 -B -m tools.m05_validation | cmp - docs/m05-validation/report.json
    git diff --exit-code 5f51fb4 -- tools/m04_contract.py tools/m04_eval.py docs/t17-sealed docs/m04-acceptance.md

| Stage | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Initial full | 215 | 0 | 0 |
| First expanded regression | 229 | 2 | 0 |
| Corrected contract binding and reused test request ID | 231 | 0 | 0 |
| Five planning inputs and two essential-domain cases added | 238 | 0 | 0 |
| Final full | 240 | 0 | 0 |

All byte comparisons and protected-path comparison passed. Original archive 53/53 available and verified on capture machine. New raw/extract check reported 46 confirmed and none missing. Local audit comparisons require the original workspace. New offline replay from Git needs only pinned extracts and manifest. P/Q/S/T/U input regressions check the existing deterministic planning interface only. No rescoring or reopening. Positive conditional tests use synthetic data. Historical and newly captured cases both returned NO_SIGNAL. No independent sign-off.
