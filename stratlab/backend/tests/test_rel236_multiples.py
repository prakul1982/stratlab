"""Release 236 (the Defence theme's appendix defined P/E on "net profit of the latest year" while its P/Es are on the last four quarters): a
multiple's definition says what its figure is worked out on, from the one place (metric_registry.MULTIPLE_MEANS), wherever it is defined."""
import re
from pathlib import Path

import app
from app.intel import metric_registry as MR
from app.theme_engine.lens import library as LIB

ROOT = Path(app.__file__).parent
KEYS = ("pe", "pb", "ev_ebitda")


def test_every_lens_of_both_markets_defines_its_multiples_from_the_shared_words():
    seen = set()
    for region in ("IN", "US"):
        for fam in (LIB.load() if region == "IN" else LIB.load_us()):
            for k in LIB.get(fam, region).kpis:
                key = k.figure[0].key if k.figure and k.figure[0].bucket == "figures" else ""
                if key in KEYS:
                    seen.add((region, key))
                    assert k.definition.startswith(MR.MULTIPLE_MEANS[key]), (region, fam, k.id, k.definition)
    assert {("IN", k) for k in KEYS} <= seen and ("US", "pe") in seen
    assert "four quarters" in MR.MULTIPLE_MEANS["pe"] and "full year" in MR.MULTIPLE_MEANS["ev_ebitda"]


def test_a_stored_theme_s_old_definition_is_read_again():
    old = {"id": "pe", "definition": "Market value over net profit of the latest year (the valuation basis)", "figure": [{"bucket": "figures", "key": "pe"}]}
    assert LIB.means(old) == MR.MULTIPLE_MEANS["pe"] + "; the valuation basis"
    other = {"id": "roce", "definition": "Operating profit over capital employed", "figure": [{"bucket": "figures", "key": "roce"}]}
    assert LIB.means(other) == other["definition"]


def test_no_page_deck_or_workbook_writes_its_own_definition_of_the_p_e():
    from app.theme_engine.docs import workbook
    words = {k: w for k, _label, w in workbook.GLOSSARY}
    assert all(words[k] == MR.MULTIPLE_MEANS[k] + "." for k in KEYS)
    wrong = re.compile(r"(?:price|market value) over (?:its |the |a )?(?:latest )?(?:year'?s? |net profit of the latest)[\w ]*", re.I)
    for place in ("company_engine", "theme_engine"):
        for f in (ROOT / place).rglob("*.py"):
            for line in f.read_text().splitlines():
                if not line.strip().startswith("#"):
                    assert not wrong.search(line), (f.name, line.strip()[:160])
