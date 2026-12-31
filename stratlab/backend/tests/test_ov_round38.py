"""Round 38 of reading the decks: a price-to-book on the book value of before a merger, and a split counted twice."""
import time

import pytest

from app import computed, stock_pages as SP
from app.intel import routes, sec, theme_routes as TR
from tests.test_dat57_data_accuracy import _split_facts

SPLIT = [{"date": "2026-08-27", "numerator": 1.0, "denominator": 3.0}]


def _covers(*rows):
    f = _split_facts("2025-12-31", "2025-01-01", "2026-03-10", -59.5e6, -0.50, 120_000_000, ("2026-08-13", 1.0), None)
    f["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"] = [
        {"end": e, "val": v, "filed": d, "form": "10-Q"} for e, v, d in rows]
    return sec.build(f)


def test_a_split_the_covers_count_has_in_it_is_not_counted_again():
    # GlobalTech: the 10-Q/A filed after its 1-for-3 split gives the count of 13 Aug, two weeks before it, on the new basis
    amended = _covers(("2026-08-13", 152_136_091, "2026-08-13"), ("2026-08-13", 50_712_030, "2026-10-21"))
    assert amended["shares"] == 50_712_030 and sec.split_since(amended, SPLIT, "2026-11-01")["shares"] == 50_712_030
    # the same when the count of before the split is an earlier day's
    later = _covers(("2026-05-15", 151_071_091, "2026-05-15"), ("2026-08-13", 50_712_030, "2026-08-28"))
    assert sec.split_since(later, SPLIT, "2026-11-01")["shares"] == 50_712_030


def test_a_split_after_the_count_is_still_counted_once():
    first = _covers(("2026-05-15", 151_071_091, "2026-05-15"), ("2026-08-13", 152_136_091, "2026-08-13"))
    assert sec.split_since(first, SPLIT, "2026-11-01")["shares"] == 50_712_030
    # filed after the split, on the old basis all the same: the count did not move by the split's ratio
    old = _covers(("2026-05-15", 151_071_091, "2026-05-15"), ("2026-08-13", 152_136_091, "2026-08-28"))
    assert sec.split_since(old, SPLIT, "2026-11-01")["shares"] == 50_712_030
    # a second split, after the report was filed
    both = _covers(("2026-08-13", 152_136_091, "2026-08-13"), ("2026-08-13", 50_712_030, "2026-10-21"))
    assert sec.split_since(both, SPLIT + [{"date": "2026-11-05", "numerator": 1.0, "denominator": 2.0}], "2026-12-01")["shares"] == 25_356_015


# Pinnacle Financial Partners as its page was kept on 21 Dec 2026: the book of Dec 2025 over the shares of after its merger
PNFP = {"region": "US", "symbol": "PNFP", "v": SP.FACTS_VERSION, "bank": True, "market_cap": 12895.25, "price": 85.33, "pb": 1.83, "pe_basis": "ttm",
        "eps_q": {"2026-06-30": 1.9, "2026-09-30": 2.0}, "eps_rule": sec.EPS_RULE, "revenue_basis": {}, "years": [{"year": "Dec 2025", "sales": 2054.85, "profit": 641.87}]}
BUILT = {**PNFP, "pb": 0.88, "book_rule": SP.BOOK_RULE, "book_as_of": "Sep 2026"}


def test_a_page_whose_book_value_is_the_years_is_built_again_once():
    assert SP.book_rule_behind(PNFP) and SP.book_rule_due(PNFP)
    assert not SP.book_rule_behind(BUILT) and not SP.book_rule_behind({**PNFP, "book_rule": SP.BOOK_RULE})    # built, no newer book filed: never again
    assert not SP.book_rule_behind({**PNFP, "eps_q": None}) and not SP.book_rule_behind({**PNFP, "region": "IN"}) and not SP.book_rule_behind({**PNFP, "pb": None})
    small = {**PNFP, "bank": False, "market_cap": 300.0}
    assert SP.book_rule_behind(small) and not SP.book_rule_due(small)             # at its next opening, not ahead of the others
    now = time.time()
    assert not SP.fresh({"ts": now - 2 * SP.UNREAD_FRESH, "facts": PNFP}, "US", now)


@pytest.fixture
def store(monkeypatch):
    kept = {}
    monkeypatch.setattr(computed, "get", lambda kind, key: kept.get((kind, *key)))
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **k: kept.setdefault((kind, *key), {}).update(value=value, at=1.0) or kept[(kind, *key)])


def test_a_themes_kept_piece_takes_the_new_book_value_with_its_page(store, monkeypatch):
    page = {"PNFP": PNFP}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: dict(page[s]))
    assert TR.facts_piece("US", "PNFP")[0]["pb"] == 1.83
    page["PNFP"] = BUILT
    assert TR.facts_piece("US", "PNFP")[0]["pb"] == 0.88


# ---------- the theme on steel: a title on the ten largest, and a line on a company's good works ----------
def test_the_ten_largest_are_said_to_be_those_with_both_figures_where_a_larger_company_has_none(monkeypatch):
    from app import adds_up as A
    from app.theme_engine.docs.sections import depth
    from tests.test_adds_up import _theme
    said = lambda spec: next(s["headline"] for s in spec["sections"] if s["id"] == "growth_margin")
    spec = _theme("us-software")
    top = max((p for s in spec["sections"] if s["id"] == "growth_margin" for b in s["blocks"] for p in b["meta"].get("points") or []), key=lambda p: p["size"])["key"]
    real = depth.usable
    monkeypatch.setattr(depth, "usable", lambda c, ref: ref != f"co:{top}:sales_3y" and real(c, ref))
    now = _theme("us-software")
    assert "ten largest by revenue with both figures, " in said(now)
    assert [f.what for f in A.faults("analysis", now)] == A.unproven("analysis", now) == []


def test_the_last_check_reads_the_companies_left_out_of_the_ten():
    from tests.test_adds_up import _cell, _doc, _title, _why
    meta = {"points": [{"key": s, "x": v, "size": 9.0 - i, "cells": {"x": _cell(f"co:{s}:sales_3y", f"{v:+}%", v, "chg")}} for i, (s, v) in enumerate((("A", 20.6), ("B", 19.9)))]}
    say = lambda more, size: _doc({"id": "g", "kind": "scatter", "title": "", "rows": [], "meta": {**meta, "dropped": [{"member": "C", "why": "", "size": size}]}},          # noqa: E731
                                  title=_title(f"Of the two largest by revenue{more}, ", {"name": "A"}, " grew fastest, at ", _cell("co:A:sales_3y", "+20.6%", 20.6, "chg"), " a year"))
    assert "a larger company has no growth figure" in _why("web", say("", 61.4))[0]
    assert _why("web", say(" with both figures", 61.4)) == _why("web", say("", 1.0)) == []


TERNIUM = ["Ternium is a leading steel producer in the Americas, providing advanced steel products to a broad range of manufacturing industries and the construction sector.",
           "Ternium also supports the development of its communities, especially through educational programs."]


def test_what_a_company_gives_is_not_what_it_does():
    from app import one_sentence as O
    assert O.why_not(TERNIUM[0], "Ternium S.A.", "TX") == ""
    assert O.why_not(TERNIUM[1], "Ternium S.A.", "TX") == "its good works"
    assert O.why_not("Brixmor Property Group owns grocery-anchored community and neighborhood shopping centers.", "Brixmor Property Group", "BRX") == ""


def test_a_line_that_adds_to_one_not_printed_is_not_the_cards_even_cut():
    from types import SimpleNamespace as N
    from app.theme_engine.docs.sections import chain
    ctx = N(model=N(companies={}), lines={"Acme": ["Acme is a leading steel producer in the Americas, providing advanced steel products to a broad range of manufacturing industries and the construction sector.",
                                                  "Acme also makes steel pipes."]}, blurbs={}, entries={})
    assert chain.does_line(ctx, "Acme") == ""


# ---------- what a document says of its own pages ----------
def test_a_comparison_of_unlike_statements_says_where_each_one_s_are_named():
    """CG Power, Hitachi Energy India and Bharat Electronics: "named so on every page's source line", and no source line named them."""
    from app.company_engine.compare import doc, refs as R
    from app.theme_engine.contracts import to_json
    from tests.company_engine import compare_fixtures as CF
    a, b = CF.golden("tcs"), CF.golden("itc")
    b = b.model_copy(update={"header": b.header.model_copy(update={"basis": "standalone"})})
    spec = to_json(doc.build(R.CompareSet({m.header.symbol: m for m in (a, b)}, [a.header.symbol, b.header.symbol])))
    blocks = [x for s in spec["sections"] for x in s["blocks"]]
    why = next(r["cells"]["why"]["text"] for x in blocks for r in x.get("rows") or [] if r["key"] == "basis" and "why" in r["cells"])
    assert "source line" not in why and "the table of the companies says" in why
    assert [r["cells"]["basis"]["text"] for x in blocks if x["id"] == "sources" for r in x["rows"]] == ["Consolidated", "Standalone"]


def test_a_workbooks_cover_lists_every_gap_and_sends_nobody_to_a_page_without_them():
    from app.company_engine.docs import workbook as W
    from tests.company_engine import compare_fixtures as CF
    m = CF.golden("gensoleng")
    b = W._Builder(m)
    b.build()
    told = [*b.left_out, *b.model_gaps()]
    on = {str(c.value) for c in b.book.get("Cover").cells.values()}
    assert len(told) > 8 and [t for t in told if t not in on] == []
    assert not any("method page" in t for t in on)


def test_the_list_of_companies_under_the_size_floor_says_so_in_its_heading():
    """"why is in the lists at the back": the appendix draws no table's title, so the heading says it."""
    from tests.test_adds_up import _theme
    floor = next(b for s in _theme("fmcg")["sections"] if s["id"] == "appendix" for b in s["blocks"] if b["id"] == "listed_floor")
    assert floor["columns"][0]["label"] == "Part, and under the size and quality floor"
