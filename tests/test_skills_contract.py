"""M-04 structural regression only; not behavioral agent validation."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_catalog_discovers_both_skills_and_pinned_aaf():
    catalog=(ROOT/'skills'/'INDEX.md').read_text(encoding='utf-8')
    assert '04e86fcba71291d4d1d14edb77787f9f9b35404c' in catalog
    for skill in ('analysis-planning','domain-evidence'):
        path=ROOT/'skills'/skill/'SKILL.md'
        assert path.is_file() and skill in catalog
        content=path.read_text(encoding='utf-8')
        assert content.startswith('---\nname: '+skill+'\n')
        assert 'description:' in content

def test_hard_gates_and_eight_domains_present():
    planning=(ROOT/'skills'/'analysis-planning'/'SKILL.md').read_text(encoding='utf-8')
    interpretation=(ROOT/'skills'/'domain-evidence'/'SKILL.md').read_text(encoding='utf-8')
    assert all(term in planning for term in ('NO_SIGNAL','identity', 'coverage', 'analysis_used_sources'))
    for term in ('Technical','Fundamental','On-chain','Derivatives','Liquidity','News','Macro','Regime'):
        assert term in interpretation
    assert 'NO_SIGNAL' in interpretation
    scenarios=(ROOT/'docs'/'m04-scenarios.md').read_text(encoding='utf-8')
    assert all(str(i)+'.' in scenarios for i in range(1,6))
