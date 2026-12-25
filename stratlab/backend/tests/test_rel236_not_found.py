"""Release 236: a page says a figure was "not found in what we have read", never that the company "doesn't disclose" it: TCS's constant-currency
growth and its North America share were printed as "not disclosed", and TCS reports both every quarter. One pair of words (data_rules), and no
printed line of a page, deck, PDF, workbook or comparison has its own."""
import ast
import re
from pathlib import Path

import app
from app import data_rules

ROOT = Path(app.__file__).parent
PLACES = ("company_engine/docs", "company_engine/compare", "company_engine/narrative", "theme_engine/docs", "theme_engine/narrative", "theme_engine/viz")
CLAIMS = re.compile(r"\bnot disclosed\b|\b(?:does|do) ?n[o']t (?:disclose|report)\b|\bno company [\w ]*discloses?\b", re.I)
READS = {"not disclosed: "}                        # the engines' own flag, taken off before a line is printed (docs/sections/lens.PREFIXES)


def _printed(path: Path):
    """The string constants of a module, its docstrings aside."""
    tree = ast.parse(path.read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def test_no_printed_line_says_a_company_does_not_disclose_what_we_have_only_not_found():
    seen, bad = 0, []
    for place in PLACES:
        for f in sorted((ROOT / place).rglob("*.py")):
            for s in _printed(f):
                seen += 1
                if CLAIMS.search(s) and s not in READS:
                    bad.append((str(f.relative_to(ROOT)), s[:90]))
    assert seen > 1000 and not bad, bad


def test_the_decks_and_the_comparison_say_it_in_the_one_shared_way():
    from app.company_engine.docs.sections import closing, lens, segments
    from app.theme_engine.docs.sections import lens as theme_lens
    assert lens.NOT_DISCLOSED == data_rules.NOT_FOUND and theme_lens.NOT_DISCLOSED == data_rules.NOT_FOUND.lower()
    assert data_rules.NOT_FOUND_IN in closing.GAP_WORDS["not_disclosed"]
    assert data_rules.NOT_FOUND_IN.removeprefix("not ") in segments.OMIT_WHY["not_disclosed"]
