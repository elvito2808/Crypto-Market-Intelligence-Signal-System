# Baseline, safety and reproducibility

Clean local 4880a9d23923186bd79a357a273d44b5f88e8648 advanced to remote main 4c73e22b6f2403da1a8c50500c58cc13fba66d0a before changes. Python 3.12.14, pytest 9.0.2. Run from repository root with original local archives.

~~~bash
sed -n '/^~~~bash$/,/^~~~$/p' docs/m06-validation/final-audit/test-results.md | sed '1d;$d' | bash
~~~

This executes the complete [archived command block](../m06-validation/final-audit/test-results.md) including ../.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider. Baseline 327 passed in 2.61s, final 341 passed in 2.54s, both zero failed or skipped, exit 0. Both runs matched M05 audit and replays, 46 capture confirmations, M06 manifest, history, numerics, expanded inventory, cases, evaluation, numerical and final paths, target and refine. Reproduced 199,760 candles, 14,976 expanded comparison positions, 342 initial ambiguities, 296 resolved and 46 remaining. All nine historical optimistic means negative. Five diagnostic real cases without admitted actionable synthesis. Archived bytes do not demonstrate independent authentication.

~~~bash
set -eo pipefail
d=docs/m061-validation
python3 -B -m tools.m061_research > $d/results.json
../.cmiss-venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_m061_research.py
python3 -B -m tools.m061_research | cmp - $d/results.json
git diff --exit-code 4c73e22 -- docs/m06-validation 'tools/m04*' 'tools/m05*' 'tools/m06_*'
~~~

All exit 0. Targeted 14 passed in 0.09s. No intermediate pytest failures. See independent-review.md for cost discrepancy and defensive changes. Original P/Q/S/T/U, identity, network, evidence, trust, ledger, nonce, binding, freshness, closed candles, conflict, source reporting, cost, depth, expiry and denial contracts retained with existing tests. No production module edited. No new market requests.
