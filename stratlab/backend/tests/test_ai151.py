"""ai151 (7 Dec, WBHC): a kept company read never states a dividend yield the page doesn't show. The read of 2 Dec said "The dividend
yield is 0.0%" beside its 25.9% payout ratio, while the page (acc126) holds back a stated 0% that no dividend list backs."""
from datetime import date

from app import main  # noqa: F401, I001  (first: the app loads the newsletter job before the modules built on it)
from app.intel import ai as A
from tests.test_review_r6o import _aapl


def _with_yield(c, value, note=None):
    groups = [{**g, "items": [i for i in g["items"] if i["label"] != "Div yield"]} for g in c.get("metrics") or []]
    groups.append({"title": "Per share and returns", "items": [{"label": "Div yield", "value": value, "unit": "%", **({"note": note} if note else {})}]})
    return {**c, "metrics": groups}


READ = {"summary": "Apple makes phones.", "valuation_note": "", "position": "", "watch": [], "ideas": [],
        "bull": ["The payout ratio is 25.9%, with EPS (TTM) of 7.12."], "bear": ["The dividend yield is 0.0%.", "Net income fell."]}


def test_a_yield_the_page_holds_back_is_left_out_of_a_kept_read():
    c = _with_yield(_aapl(), None, "Not shown: the page's dividend list wasn't read, so a stated 0% isn't taken as the yield")
    assert not A.yield_shown(c)
    got = A.without_clauses(READ, A.YIELD_WORDS)
    assert got["bear"] == ["Net income fell."] and got["bull"] == READ["bull"]
    kept = A.regrounded(READ, c, date(2026, 12, 7))
    assert not any("yield" in x.lower() for x in kept.get("bear") or [])


def test_a_yield_the_page_shows_is_not_touched_by_this_rule():
    c = _with_yield(_aapl(), 0.45)
    assert A.yield_shown(c)
    assert not A.yield_shown(None) and not A.yield_shown({"metrics": []})


def test_a_clause_keeps_the_rest_of_its_sentence():
    read = {**READ, "bear": ["Net income fell 3%, and the dividend yield is 0.0%."]}
    assert A.without_clauses(read, A.YIELD_WORDS)["bear"] == ["Net income fell 3%."]
