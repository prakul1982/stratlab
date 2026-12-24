"""acc126: rules from the LIVE22 researcher A review."""
from app import main  # noqa: F401, I001
from app.intel import grounding, screener


def _quarters(net_last):
    cols = ["Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
    return {"cols": cols, "rows": {"Other Income": [100, 57595, 120, 110], "Profit before tax": [-6000, 50000, -5500, net_last],
                                   "Net Profit": [-6600, 49000, -5700, net_last]}}


def test_a_pe_resting_on_a_gain_with_a_loss_now_is_not_a_pe_N19():
    p = {"region": "IN", "quarters": _quarters(-5975)}
    assert "n/m, gain-driven" in screener.gain_driven_why(p, -4.09)
    assert "newest quarter is a net loss" in screener.gain_driven_why(p, 10.0)
    p2 = {"region": "IN", "quarters": _quarters(2000)}
    assert screener.gain_driven_why(p2, 10.0) is None            # profitable now with a positive book: the P/E stands
    assert "book value is negative" in screener.gain_driven_why(p2, -1.0)
    flat = {"cols": ["a", "b", "c", "d"], "rows": {"Other Income": [100, 110, 120, 105], "Profit before tax": [10, 20, 30, -5], "Net Profit": [10, 20, 30, -5]}}
    assert screener.gain_driven_why({"region": "IN", "quarters": flat}, 10.0) is None   # a loss, but no one-off lift behind the profit
    assert screener.gain_driven_why({"region": "US", "quarters": _quarters(-5)}, -1.0) is None


def test_a_price_move_in_a_clause_beside_growth_is_still_a_frozen_fact_N18():
    s = ("The Sep 2026 quarter's profit growth was +5.8% year on year, while the share price is down 19% over one year.")
    assert grounding.frozen_price_fact(s)
    assert not grounding.frozen_price_fact("Profit growth was 19% over one year.")


def test_a_banks_page_takes_the_filed_npa_cet1_and_nim_and_a_reit_its_p_ffo():
    from app.intel import company, sector_metrics as SM
    import pytest
    piece = {"metrics": {"gnpa_f": {"v": 1.4, "period": "Sep 2026"}, "nnpa_f": {"v": 0.4, "period": "Sep 2026"}, "cet1": {"v": 10.8, "period": "Sep 2026"},
                         "nim": {"v": 3.1, "period": "Sep 2026"}}}
    old = SM.stored
    SM.stored = lambda r, s: piece
    try:
        c = {"region": "IN", "symbol": "SBIN", "metrics": [{"title": "Banking", "items": [{"label": "Gross NPA", "value": 2.1, "unit": "%", "stale": "Sep 2024"}]}]}
        out = company.with_sector_panel(c)
        items = {i["label"]: i for g in out["metrics"] if g["title"] == "Banking" for i in g["items"]}
        assert items["Gross NPA"]["value"] == 1.4 and "stale" not in items["Gross NPA"] and items["CET1 ratio"]["value"] == 10.8 and items["NIM"]["value"] == 3.1
        piece2 = {"metrics": {"ffo": {"v": 1000.0, "period": "FY 2025", "basis": "reported"}, "ffo_share": {"v": 67.1, "period": "FY 2025"}}}
        SM.stored = lambda r, s: piece2
        out = company.with_sector_panel({"region": "US", "symbol": "O", "market_cap": 5.0e10, "metrics": []})
        reit = next(g for g in out["metrics"] if g["title"] == "Property owner")
        assert reit["items"][0]["label"] == "P/FFO" and reit["items"][0]["value"] == pytest.approx(50.0)
        SM.stored = lambda r, s: None
        assert company.with_sector_panel({"region": "US", "symbol": "O", "metrics": []})["metrics"] == []
    finally:
        SM.stored = old


def test_a_thin_share_has_no_ratios_and_a_zero_stated_yield_is_not_shown_N15_N16():
    from app.intel import company
    c = {"thin_trading": True, "region": "US", "metrics": [{"title": "V", "items": [{"label": "P/E", "value": 28.3}, {"label": "EPS TTM", "value": 7.12}, {"label": "Beta", "value": 5.3}]}]}
    got = {i["label"]: i["value"] for i in company.without_thin_ratios(c)["metrics"][0]["items"]}
    assert got == {"P/E": None, "EPS TTM": 7.12, "Beta": None}
    d = {"region": "US", "quote": {"price": 550.0}, "metrics": [{"title": "V", "items": [{"label": "Div yield", "value": 0.0, "unit": "%"}]}]}
    out = company.with_dividend_yield(d, [], "2026-12-04")
    assert out["metrics"][0]["items"][0]["value"] is None


def test_a_pass_of_the_checks_is_not_a_pass_beside_a_wide_shortfall_026():
    from app.engine import verdict
    checks = [{"id": "unseen", "status": "pass"}, {"id": "nearby", "status": "skip"}, {"id": "shuffle", "status": "pass"}, {"id": "sample", "status": "pass"}]
    assert "robustness" in verdict.fact_label("edge", checks, 80, gap=-98.0)
    assert "robustness" not in verdict.fact_label("edge", checks, 80, gap=-3.0)
    assert "robustness" not in verdict.fact_label("edge", checks, 80)
    assert "robustness checks run, all 3 passed" in verdict.fact_headline("edge", checks, 80, 20.0, 118.0)


def test_the_price_row_is_dated_by_its_own_price_N17():
    from app.intel import ai
    c = {"region": "US", "range52": {"low": 124.5, "high": 243.37}, "metrics": []}
    bars = [{"t": "2026-12-02T00:00:00Z", "c": 150.0}, {"t": "2026-12-03T00:00:00Z", "c": 151.0}]
    got = ai.live_price_facts(c, bars)
    assert got["as_of"] == "2026-12-03"


def test_research_post_checks_cell_never_holds_the_banned_words():
    """rel109 merging lane-acc126: a wide-shortfall label says "Trailed buy and hold by ..."; the blog's research post is left out if it holds "buy" or
    "hold", so its Checks cell keeps only the robustness words and the post still passes advice_words."""
    from app import blog_research
    lab = "Trailed buy and hold by 98.0 points; 3 of 4 robustness checks run, all 3 passed"
    assert blog_research.checks_words(lab) == "3 of 4 checks run · all 3 passed"
    assert blog_research.checks_words("Held up on unseen years") == "Held up on unseen years"
    # Release 225: the label for a rule set up on the unseen years but behind them; its words held the whole post back
    kept = blog_research.checks_words("Trailed buy and hold on the unseen years")
    assert kept == "Trailed the passive return on the unseen years"
    assert blog_research.advice_words({"title": "t", "summary": "s", "blocks": [{"t": "p", "text": kept}]}) is None
    assert blog_research.advice_words({"title": "t", "summary": "s", "blocks": [{"t": "p", "text": blog_research.checks_words(lab)}]}) is None
    assert blog_research.advice_words({"title": "t", "summary": "s", "blocks": [{"t": "p", "text": lab}]}) is not None
