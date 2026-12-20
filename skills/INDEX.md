# CMISS domain skill catalog — M-04

AAF v0.2 is authoritative (commit `04e86fcba71291d4d1d14edb77787f9f9b35404c`). These are **project-specific** skills, not new agents or permissions.

| Skill | Activate only when | File |
|---|---|---|
| `analysis-planning` | Owner requests analysis of a specified Spot asset; resolve identity, evidence sufficiency, horizon and relevant domains | [SKILL.md](analysis-planning/SKILL.md) |
| `domain-evidence` | Interpreting relevant selected domains using timestamped, source-qualified data and validated tool outputs | [SKILL.md](domain-evidence/SKILL.md) |

Use AAF's original `exchange-api-research`, `market-data-prototype`, `silent-failure-review` or `change-impact` for their own matching needs; do not duplicate them. Never assume these skills execute code or fetch data themselves.

## Offline evaluation and gate

`tools/m04_contract.py` / `tools/m04_eval.py` implement repeatable, *pre-analysis-only* selection validation. Run `python -m tools.m04_eval --input docs/m04-example-input.json` on synthetic data; see `docs/m04-evaluation.md` for adversarial regression evidence and outstanding independent model-host behavioral acceptance. A `PASS` means structural contract success, not authenticated identity or a completed specialist assessment. M-05 signal generation remains separate.
