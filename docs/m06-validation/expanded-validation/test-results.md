# Verification log

Python 3.12.14, pytest 9.0.2. Repository root. Baseline 290 passed in 2.31s. New file first 17 passed, then 19 including binding and intersection tests. Full 309 passed in 4.11s, zero failures or skips. Commands below all exit 0. Prior frozen reports matched including 99 bodies, 6893 positions, 15 exact checks, 120 windows, 99 usable prefixes, 13 resolved, two real NO_SIGNAL. P/Q/S/T/U retained in full suite.

~~~bash
set -eo pipefail
/workspace/.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider
for pair in m05_archive_audit:m05-validation/archive-audit m05_sol_case:m05-sol/report m05_validation:m05-validation/report m06_history:m06-validation/evaluation m06_reference:m06-validation/numerics; do python3 -B -m tools.${pair%:*} | cmp - docs/${pair#*:}.json; done
python3 -B -m tools.m05_capture_check
python3 -B -m tools.m06_history --manifest | cmp - docs/m06-validation/manifest.json
~~~

First metadata construction passed provider object instead of name and exited 1 before network. Corrected with SOURCES[v.name]. Public acquisition used m05_public.collect, python3 -B -m tools.m06_expand and python3 -B -m tools.m06_live. Gate HTTP 400 captured and range reduced via separate gate_tail routine. Denials retained. Do not recapture over originals.

Offline generation on capture host with retained directories. All four outputs rechecked byte for byte via inventory(), cases(records), run(records) using JSON indent 2, default=str and trailing newline.

~~~bash
python3 -B -m tools.m06_inventory
python3 -B -m tools.m06_cases > docs/m06-validation/expanded-validation/cases.json
python3 -B -m tools.m06_study
~~~

The generators write reports. Use a disposable checkout for regeneration. No third-party bodies in Git.
