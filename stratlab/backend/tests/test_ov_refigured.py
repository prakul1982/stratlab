"""Release 261: the pages of the US companies whose sales, profit or earnings a share today's rules read otherwise: never shown with the old figure, built
again when opened, and the rest in turn, a bounded number a run, the largest and the stored themes' companies first."""
import time

import pytest

from app import figure_scale, refigured, screens, stock_pages
from app.intel import sec, theme_routes


@pytest.fixture(autouse=True)
def listed(monkeypatch):
    monkeypatch.setattr(refigured, "_list", lambda *_: {"WMB": "SOst", "BAC": "n", "BKNG": "Ep"})


def page(sym="WMB", **more):
    return {"region": "US", "symbol": sym, "name": sym, "market_cap": 70_000.0, "pe": 20.0, "eps": 3.0, "opm": 40.0, "roe": 19.0, "net_margin": 17.0, "profit_ttm": 2600.0,
            "years": [{"year": "Dec 2024", "sales": 10500.0, "profit": 2200.0, "opm": 41.0}, {"year": "Dec 2025", "sales": 14899.0, "profit": 2600.0, "opm": 40.0}],
            "quarters": [{"quarter": "Sep 2026", "sales": 3900.0, "profit": 640.0, "sales_yoy": 4.0}], "growth": {"sales_cagr_3y": 9.0, "profit_cagr_3y": 7.0},
            "q": {"sales": 4.0, "profit": 3.0, "of": "Sep 2026 vs Sep 2025"}, "v": stock_pages.FACTS_VERSION, **more}


def test_the_lines_read_otherwise_are_blank_until_the_page_is_built_again():
    f = figure_scale.facts_checked(page())
    assert [y["sales"] for y in f["years"]] == [None, None] and [y["profit"] for y in f["years"]] == [2200.0, 2600.0]
    assert f["quarters"][0]["sales"] is None and f["quarters"][0]["profit"] == 640.0 and f["q"] is None
    assert f["opm"] is None and f["net_margin"] is None and f["pe"] == 20.0 and f["growth"] == {"sales_cagr_3y": None, "profit_cagr_3y": 7.0}
    assert f["currency_note"].endswith(refigured.NOTE)
    g = figure_scale.facts_checked(page("BKNG"))
    assert g["pe"] is None and g["eps"] is None and g["years"][1]["sales"] == 14899.0


def test_a_page_built_with_todays_rules_or_not_in_the_list_is_as_it_is():
    new, other = page(rev_rule=sec.PRINCIPAL_RULE), page("JNJ")
    assert figure_scale.facts_checked(new) is new and figure_scale.facts_checked(other) is other
    assert not stock_pages.revenue_part_due(new) and not stock_pages.revenue_part_due(other) and stock_pages.revenue_part_due(page())
    assert not refigured.lines({**page(), "region": "IN"})


def test_it_is_built_again_when_opened():
    now = time.time()
    held = lambda f: {"ts": now - 2 * stock_pages.UNREAD_FRESH, "price_ts": now, "facts": {**f, "fig_rule": 99, "eps_rule": 99, "book_rule": 99}}          # noqa: E731
    assert not stock_pages.fresh(held(page()), "US", now) and stock_pages.fresh(held(page(rev_rule=sec.PRINCIPAL_RULE)), "US", now)


def test_the_largest_first_then_the_stored_themes_and_never_more_than_a_runs_share(monkeypatch):
    monkeypatch.setattr(refigured, "_in_themes", lambda: {"SMALL1", "BIG2"})
    due = {"BIG1": 90_000.0, "BIG2": 20_000.0, "MID": 9_000.0, "SMALL1": 50.0, "SMALL2": 60.0}
    assert refigured.first(due) == ["BIG1", "BIG2", "SMALL1", "MID", "SMALL2"] and refigured.first(due, 2) == ["BIG1", "BIG2"] and refigured.first({}) == []


def test_the_indexer_takes_a_bounded_number_and_shows_none_of_the_old_figures(monkeypatch):
    from tests import test_screens as TS
    monkeypatch.setattr(refigured, "_in_themes", set)
    monkeypatch.setattr(refigured.first, "__defaults__", (1,))
    world = TS.W.build(monkeypatch)
    screens._mem.clear()
    try:
        TS.store_pages("US", [TS.facts(s, s, region="US", market_cap=cap, years=page()["years"], v=stock_pages.FACTS_VERSION, fig_rule=99, eps_rule=99, book_rule=1)
                              for s, cap in (("WMB", 70_000.0), ("BAC", 400_000.0), ("JNJ", 500_000.0))], ts=time.time() - 7200)
        ix = screens.build_index("US", store=False)
        assert [s for s in ("WMB", "BAC", "JNJ") if s in ix["_old"]] == ["BAC"]
        assert {r["symbol"]: r["opm"] for r in ix["rows"]} == {"WMB": None, "BAC": 18.0, "JNJ": 18.0}
    finally:
        world["close"]()
        screens._mem.clear()


def test_a_themes_kept_piece_gives_no_old_figure(monkeypatch):
    from types import SimpleNamespace as NS
    pages = {"WMB": page()}
    monkeypatch.setattr(theme_routes, "_routes", lambda: NS(public_facts=lambda r, s: figure_scale.facts_checked(pages[s])))
    monkeypatch.setattr(theme_routes.computed, "get", lambda kind, key: {"value": page(), "at": 1.0})
    kept = []
    monkeypatch.setattr(theme_routes.computed, "put", lambda kind, key, v, **k: kept.append(v) or {"at": 2.0})
    f, at = theme_routes.facts_piece("US", "WMB")
    assert f["years"][1]["sales"] is None and at == 1.0 and not kept
    pages["WMB"] = page(rev_rule=sec.PRINCIPAL_RULE, years=[{"year": "Dec 2025", "sales": 11950.0, "profit": 2600.0}])
    f, at = theme_routes.facts_piece("US", "WMB")
    assert f["years"][0]["sales"] == 11950.0 and at == 2.0 and kept


def test_the_list_names_lines_it_knows(monkeypatch):
    monkeypatch.undo()
    got = refigured._list()
    assert len(got) > 1000 and all(v and set(v) <= set(refigured.LINES) for v in got.values()) and "JNJ" not in got


def test_a_public_page_says_why_a_figure_is_not_there():
    """Release 261: Williams' page dropped its revenue rows with no word while it waited, and Ready Capital's quarters stood empty."""
    f = {"region": "US", "symbol": "WMB", "name": "Williams Companies, Inc.", "unit": "$ million", "years": [{"year": "Dec 2024", "sales": 9.0, "profit": 1019.0}, {"year": "Dec 2025", "sales": 9.4, "profit": 1052.0}]}
    held = refigured.withheld({**f, "rev_rule": 2})
    assert held["years"][0]["sales"] is None and refigured.NOTE.split("'")[0] in stock_pages._table(held)
    assert "data-why-blank" not in stock_pages._table({**f, "rev_rule": sec.PRINCIPAL_RULE})
    said = stock_pages._table({**f, "rev_rule": sec.PRINCIPAL_RULE, "stated_apart": {"sales": ["Dec 2023"]}, "currency_note": sec.stated_apart_note({"sales": ["Dec 2023"], "net profit": ["the year to Dec 2021"]})})
    assert "sales for the Dec 2023 quarter; net profit for the year to Dec 2021." in said


def test_a_page_built_since_release_261_gives_up_only_the_lines_read_otherwise_since(tmp_path, monkeypatch):
    monkeypatch.undo()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "us_refigured.json").write_text('{"3": {"EOG": "S"}, "4": {"EOG": "KI", "NMRK": "m"}}')
    monkeypatch.setattr(refigured, "__file__", str(tmp_path / "refigured.py"))
    refigured._list.cache_clear()
    try:
        f = page("EOG", years=[{"year": "Dec 2025", "sales": 22632.0, "profit": 4980.0, "opm": 47.9, "cfo": 10000.0, "capex_pct_sales": 2.1, "interest": 148.0, "dep": 4461.0}], interest_cover=40.0)
        y = refigured.withheld({**f, "rev_rule": 3})["years"][0]
        assert (y["sales"], y["cfo"], y["dep"]) == (22632.0, 10000.0, 4461.0) and y["capex_pct_sales"] is None and y["interest"] is None
        assert refigured.withheld({**f, "rev_rule": 3})["interest_cover"] is None and refigured.withheld({**f, "rev_rule": 2})["years"][0]["sales"] is None
        assert refigured.withheld(page("NMRK", rev_rule=3))["market_cap"] is None and refigured.lines(page("WMB", rev_rule=3)) == ""
        assert refigured.outdated("US", 3, ["NMRK"]) and not refigured.outdated("US", 4, ["NMRK"]) and not refigured.outdated("US", 3, ["WMB"])
    finally:
        refigured._list.cache_clear()


def test_a_themes_filed_shares_of_an_old_reading_are_left_out_and_read_once_more(monkeypatch):
    from app.intel import sector_metrics as M
    monkeypatch.undo()
    monkeypatch.setattr(refigured, "_list", lambda made=0: {"EOG": "K"} if made < 4 else {})
    fig = lambda v: {"v": v, "period": "Dec 2025", "source": "10-K"}                                        # noqa: E731
    old = {"family": "us", "end": "2025-12-31", "reit_v": 99, "rev_v": 99, "ins_v": 99, "metrics": {"fcf_margin": fig(42.3), "sbc_share": fig(1.0)},
           "history": [{"end": "2024-12-31", "metrics": {"fcf_margin": fig(40.0)}}]}
    got = M.without_old_cash("EOG", old)
    assert set(got["metrics"]) == {"sbc_share"} and got["history"][0]["metrics"] == {} and not M.current_piece(got) and not M.fresh_piece(got)
    for same in (M.without_old_cash("JNJ", old), M.without_old_cash("EOG", {**old, refigured.RULE_KEY: 4})):
        assert set(same["metrics"]) == {"fcf_margin", "sbc_share"} and M.current_piece(same)


def test_a_withheld_figure_says_it_is_being_read_again_never_that_the_filing_has_none(monkeypatch):
    """Reddit's public page said "Some figures are being read again" and "this page has no count of the shares in issue": its count was there, its market value held back."""
    monkeypatch.setattr(refigured, "_list", lambda *_: {"RDDT": "m", "BKNG": "Ep", "NWG": "S"})
    notes = lambda f: " ".join(stock_pages._notes(f))          # noqa: E731
    held = figure_scale.facts_checked(page("RDDT", price=150.0, market_cap=28_000.0))
    assert held["market_cap"] is None and stock_pages.cap_missing_reason(held) == "again"
    said = notes(held)
    assert "no count of the shares" not in said and f"Market cap isn't shown: {refigured.AGAIN}".replace("'", "&#x27;") in said.replace("'", "&#x27;")
    assert stock_pages.pe_missing_why(held) == refigured.AGAIN and "data-pe-why" in said          # the signed-in page reads the same words
    # a reason kept with the old page doesn't speak for a figure being read again, and a loss stays the reason where the profit is known
    held = figure_scale.facts_checked(page("BKNG", price=150.0, pe_why="Two ways of working it out disagree"))
    assert stock_pages.pe_missing_why(held) == refigured.AGAIN and "Two ways" not in notes(held) and "two ways" not in notes(held)
    lossy = figure_scale.facts_checked(page("RDDT", price=150.0, pe=None, profit_ttm=-40.0))
    assert "made a loss" in stock_pages.pe_missing_why(lossy)
    # the yearly lines' reasons too; those of other lines stay
    kept = "Reported in GBP. Revenue isn't shown for Dec 2025: the bank's total income isn't in the data its filings give, only its net interest income and fees, which are a part of it."
    f = figure_scale.facts_checked(page("NWG", currency_note=kept))
    assert f["currency_note"] == f"Reported in GBP. {refigured.NOTE}"
    f = figure_scale.facts_checked(page("RDDT", currency_note=kept))
    assert f["currency_note"] == f"{kept} {refigured.NOTE}"
    # a page that truly has none, and one read with today's rules
    none = page("RDDT", price=150.0, market_cap=None, rev_rule=sec.PRINCIPAL_RULE)
    assert stock_pages.cap_missing_reason(figure_scale.facts_checked(none)) == "unknown" and "no count of the shares" in notes(none)


def test_a_page_that_says_why_it_has_no_figures_is_not_read_again_for_them():
    """Release 263: Katapult's page after its reverse purchase has a reason in place of figures: nothing of it "will be back shortly"."""
    said = {"region": "US", "symbol": "WMB", "no_numbers": "no annual report gives that business's years yet", "years": []}
    assert refigured.lines(said) == "" and refigured.withheld(said) is said and refigured.lines(page()) == "SOst"
