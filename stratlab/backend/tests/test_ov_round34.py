"""ov r1, round 34: what a page-by-page reading found, one rule each."""
from app.intel.screener import checked_pe, summary


def _listed(cols, profit, eps, bal_cols, capital, price, cap, own=None):
    return {"region": "IN", "ratios": {"Current Price": str(price), "Market Cap": f"₹ {cap:,.0f} Cr.", "Face Value": "₹ 10", **({"Stock P/E": str(own)} if own else {})},
            "pl": {"cols": cols, "rows": {"Net Profit": profit, "EPS in Rs": eps}}, "balance": {"cols": bal_cols, "rows": {"Equity Capital": capital}}}


def test_a_pe_is_on_the_shares_in_issue_now():
    """Millworks Technologies, listed since its year ended: 27.5 beside a market value and a profit 38.9 times apart."""
    p = _listed(["Mar 2025", "Mar 2026"], [5.0, 37.0], [3.9, 29.06], ["Mar 2025", "Mar 2026", "Sep 2026"], [12.73, 12.73, 18.0], 800.1, 1440.18, own=27.5)
    assert checked_pe(p, 800.1, 1440.18) == (38.9, None)
    unread = _listed(["Mar 2025", "Mar 2026"], [5.0, 37.0], [3.9, 29.06], ["Mar 2025", "Mar 2026"], [12.73, 12.73], 800.1, 1440.18, own=27.5)
    assert checked_pe(unread, 800.1, 1440.18) == (38.9, None)          # listed since the last balance sheet
    s = summary(p)
    assert s["pe"] == 38.9 and s["pe_eps"] is None


def test_shares_issued_within_the_year_count_too():
    p = _listed(["Mar 2025", "Mar 2026", "TTM"], [20.0, 30.0, 30.0], [2.0, 2.4, 2.4], ["Mar 2025", "Mar 2026"], [100.0, 200.0], 60.0, 1200.0, own=25.0)
    assert checked_pe(p, 60.0, 1200.0) == (40.0, None)


def test_a_gap_no_new_share_explains_is_left():
    """The minority bears a part of the losses: the shareholders' profit is above the group's, and no share was issued."""
    p = _listed(["Mar 2025", "Mar 2026", "TTM"], [10.0, 30.0, 30.0], [1.0, 4.2, 4.2], ["Mar 2025", "Mar 2026"], [100.0, 100.0], 45.0, 450.0, own=10.7)
    assert checked_pe(p, 45.0, 450.0) == (10.7, None)
    year = _listed(["Mar 2025", "Mar 2026"], [10.0, 30.0], [1.0, 3.0], ["Mar 2025", "Mar 2026"], [100.0, 100.0], 45.0, 450.0)
    assert checked_pe(year, 45.0, 450.0) == (15.0, None)


def _reading(**kw):
    """What the definitions say of the figures, of Voltas with these parts of its model changed."""
    from app.company_engine.docs import deck
    from tests.company_engine import compare_fixtures as CF
    m = CF.golden("voltas")
    spec = deck.build(m.model_copy(update={"newest": m.newest.model_copy(update={k: v for k, v in kw.items() if k in ("at", "equity")}),
                                           "valuation": m.valuation.model_copy(update={k: v for k, v in kw.items() if k == "pe_on"})}))
    return next(r["cells"]["text"]["text"] for s in spec.sections for b in s.blocks if b.id == "definitions" for r in b.rows if r["key"] == "reading"), m


def test_a_multiple_on_a_later_figure_than_the_year_says_so():
    """Alector's P/B of 15.6x beside a market value and a year-end equity 6.1 times apart; Renasant's P/E of 9.1x beside a year's profit 16.6 times under it."""
    _t, m = _reading()
    worth, last = m.statements.lines["net_worth"][-1].value, m.statements.years[-1].label
    book, both = "P/B stands on the newest balance sheet filed, later than", "P/E stands on the last twelve months' earnings and P/B on the newest balance sheet filed, later than the full year's."
    assert book in _reading(at="Sep 2027", equity=worth * 0.4, pe_on="")[0]
    assert "P/B" not in _reading(at="Sep 2027", equity=worth * 1.02, pe_on="")[0] and "P/B" not in _reading(at=last, equity=worth * 0.4, pe_on="")[0]
    from app.company_engine.compare import doc as D
    from tests.company_engine import compare_fixtures as CF
    assert "P/E stands on the last twelve months' earnings, later than the full years'." in str(D.build(CF.compare_set("voltas", "maruti")))
    assert "later than the full years'" not in str(D.build(CF.compare_set("maruti", "hindunilvr")))
    assert both in _reading(at="Sep 2027", equity=worth * 0.4, pe_on="ttm")[0]          # 85.0x beside ₹39,739 cr and ₹370 cr: 107 times


def test_what_a_pe_is_on_is_read_from_the_page_or_from_its_own_sum():
    from app.company_engine.model.build import pe_on
    page = {"region": "IN", "pe": 20.0, "market_cap": 2000.0, "profit_ttm": 100.0, "years": [{"year": "Mar 2026", "profit": 80.0}]}
    assert pe_on({"page_facts": page}) == "ttm" and pe_on({"page_facts": {**page, "pe": 25.0}}) == ""
    assert pe_on({"page_facts": {**page, "pe_basis": "year"}}) == "" and pe_on({"page_facts": {"pe_basis": "ttm"}}) == "ttm" and pe_on({}) == ""
