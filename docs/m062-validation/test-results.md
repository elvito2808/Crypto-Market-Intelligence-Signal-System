# Offline reproduction

Clean work 9f933beee7add93a1a1ead1e8705c207d1d4a009 advanced 25 commits fast-forward to d863205f5f074ad302dd50b956601275d5e40c2c. Evidence ancestor 2cc95f1d3050a0b8745a53d77b18a35b28447e7a. AAF clean and remote at pin. Default Python lacked pytest. Existing venv Python 3.12.14, pytest 9.0.2. Baseline 341 passed twice, no failure or skip. Final 377 passed twice, no failure or skip. Test count is separate from 15 primary assessments.

From repository root with original M05 captures, run

~~~bash
set -eo pipefail
../.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider
python3 -B -m tools.m062 | cmp - docs/m062-validation/results.json
for x in P Q S T U; do python3 -B -m tools.m04_eval --input docs/t17-sealed/$x/input.json; done
sed -n '/^~~~bash$/,/^~~~$/p' docs/m06-validation/final-audit/test-results.md | sed '1d;$d' | bash
python3 -B -m tools.m061_research | cmp - docs/m061-validation/results.json
~~~

First three pass including five PASS/NO_SIGNAL with zero violations. Last two require missing archives. Archived block matched M05 audit, SOL, validation, 46 captures, M06 history, numerics and manifest before empty expanded inventory caused max() on no book records. Independently attempted paths, target, refine and M061. Missing expanded-history/binanceSOL.raw or audit-ident/manifest.json. See evidence-inventory. Negative M061 net means per resolved entry −0.24298%, −0.27705%, −0.46793% read from the stored report. Original nine negative optimistic means retained. No raw re-estimation claimed.

First geometry build failed CASH_FLOW at 34 digits. Isolated 72-digit arithmetic satisfies existing rational tolerance. New suite 33 passed, then 3 added probes failed on joint receipt and two structurally possible rewrites of event/shock. Fixed receipt and locked first judgments against reclassification. Final full suite includes all 36 additions. Old runtime and tests untouched.
