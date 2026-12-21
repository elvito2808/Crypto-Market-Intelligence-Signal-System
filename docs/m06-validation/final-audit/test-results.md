# Reproduction

Python 3.12.14, pytest 9.0.2. Baseline 19d6b6a 309 passed in 2.52s. Final 327 passed in 2.42s, zero skipped. 99 previous bodies, two original reports, prior numerical reports and both expanded cases reproduced. All four expanded files regenerated in memory and compared byte for byte including 257 records, 199760 bars and 14976 numerical positions. P/Q/S/T/U retained. Protected paths unchanged.

Initial targeted case KeyError 1m corrected by using history grid. First 14 new tests passed, then persistent ledger probe failed (14 passed, 1 failed, exit 1), fixed to require an existing directory and one ledger. 15 passed. Portfolio first run UnboundLocalError on fully minute-resolved venues, corrected by binding venue from event ID. Added tests for initial gaps, incomplete path suppression and actual admission denial. Final checks below exit 0 from repository root with original workspace data.

~~~bash
d=docs/m06-validation/final-audit
set -eo pipefail
python3 -V; ../.cmiss-venv/bin/python -m pytest --version
../.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider
for pair in m05_archive_audit:m05-validation/archive-audit m05_sol_case:m05-sol/report m05_validation:m05-validation/report m06_history:m06-validation/evaluation m06_reference:m06-validation/numerics; do python3 -B -m tools.${pair%:*} | cmp - docs/${pair#*:}.json; done
python3 -B -m tools.m05_capture_check
python3 -B -m tools.m06_history --manifest | cmp - docs/m06-validation/manifest.json
python3 -B - <<'PY'
from tools.m06_study import *
from tools.m06_inventory import inventory
from tools.m06_cases import cases
r=inventory()
for k,x in zip(['historical-dataset-manifest','cases','evaluation','numerical'],[r,cases(r['records']),*run(r['records'])]):
 assert json.dumps(x,default=str,indent=2)+'\n'==(OUT/(k+'.json')).read_text(),k
 print(k,'matched')
PY
python3 -B -m tools.m06_paths | cmp - $d/paths.json
python3 -B -m tools.m06_target | cmp - $d/target.json
python3 -B -m tools.m06_refine | cmp - $d/refine.json
git diff --exit-code 19d6b6a -- tools/m04_contract.py tools/m04_eval.py docs/t17-sealed docs/m06-validation/expanded-validation
~~~

Collection used m05_public.capture/collect and m06_paths.collect separately. Offline commands above never recapture. Do not redistribute raw bodies or include private runtime material.
