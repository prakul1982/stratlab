"""acc131 (LIVE23 review A): one basis for each figure, and a figure that fails its own arithmetic is held out with the reason."""
from app import main  # noqa: F401, I001
from app import company_tables
from app.intel import company, routes, screener


def test_the_surprise_is_worked_out_from_the_printed_figures_A006():
    # NVDA: the table's 1.62 against 1.56 is +3.8%, never the source's own unrounded 3.62%
    assert company.surprise_shown(1.62, 1.56) == 3.8
    assert company.surprise_shown(1.87, 1.79) == 4.5
    assert company.surprise_shown(2.22, 2.14) == 3.7
    assert company.surprise_shown(1.0, 0) is None and company.surprise_shown(None, 1.0) is None
    assert company.surprise_shown(-0.5, -1.0) == 50.0                   # a smaller loss than expected is a beat


def _metrics(price, pe, eps):
    return {"region": "US", "quote": {"price": price},
            "metrics": [{"group": "Valuation", "items": [{"label": "P/E", "value": pe}, {"label": "EPS TTM", "value": eps},
                                                         {"label": "P/B", "value": 4.14}]}]}


def test_a_price_its_own_pe_and_eps_do_not_fit_is_not_priced_on_A003():
    out = company.without_thin_ratios(routes.per_share_checked(_metrics(550.0, 28.3, 7.12)))   # WBHC: P/E x EPS is about $201
    assert out.get("thin_trading") and "$550.00" in out["thin_why"] and "$201" in out["thin_why"]
    pe = routes._metric(out, "P/E")
    assert pe["value"] is None and "not the one" in pe["note"]
    fine = routes.per_share_checked(_metrics(210.0, 28.3, 7.12))
    assert not fine.get("thin_trading") and routes._metric(fine, "P/E")["value"] == 28.3


def test_a_years_profit_that_is_mostly_other_income_is_gain_driven_A004():
    p = {"region": "IN", "pl": {"rows": {"Other Income": [100, 57595], "Profit before tax": [-500, 34600]}},
         "quarters": {"rows": {"Net Profit": [-1000, -2000, 500, -3000]}}}
    assert "other income" in screener.gain_driven_profit(p, 1)
    p["pl"]["rows"]["Other Income"] = [100, 200]
    assert "four reported quarters" in screener.gain_driven_profit(p, 1)  # still a loss over the last four quarters
    p["quarters"]["rows"]["Net Profit"] = [100, 200, 300, 400]
    assert screener.gain_driven_profit(p, 1) is None
    assert screener.gain_driven_profit({**p, "region": "US"}, 1) is None


def test_a_gain_driven_figure_reads_not_meaningful_with_the_reason_A004():
    item = company._gain({"label": "Net margin", "value": 77.0, "unit": "%"}, "other income is over half the year's profit before tax")
    assert item["value"] is None and item["text"] == "n/m (gain-driven)" and "other income" in item["note"]
    assert company._gain({"label": "Net margin", "value": 12.0}, None)["value"] == 12.0


def test_a_peers_median_needs_three_figures_A011():
    rows = [{"pe": 9.6}, {"pe": None}, {"pe": None}]
    assert company_tables.median_row(rows)["pe"] is None                 # one bank's P/E is not a median
    assert company_tables.median_row([{"pe": 9.6}, {"pe": 11.0}, {"pe": 14.0}])["pe"] == 11.0


def test_robust_but_behind_says_so_and_the_blog_cell_stays_clean_A014():
    from app import blog_research
    lab = "Trailed buy and hold by 81.7 points; robust, but behind just holding: 3 of 4 robustness checks run, all 3 passed"
    assert blog_research.checks_words(lab) == "3 of 4 checks run · all 3 passed"
    assert blog_research.advice_words({"title": "t", "summary": "s", "blocks": [{"t": "p", "text": blog_research.checks_words(lab)}]}) is None
