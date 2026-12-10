"""deck162 (the owner, 10 Dec, the live "Non-bank lenders (NBFCs and housing finance companies)" deck and the Fans theme page): every deck and
theme, not just these: a theme name's "non" or "companies" never narrows its industries; a quarter change from a small base is said with its
base, never charted as a move; a "median" of one or two companies is never said; a shell with no revenue and nil profit has no figures; a
company its layer leaves out for earning another way is in no total; a theme page lists only funds whose own name says its work."""
from app import deck
from app.intel import theme_base as tb
from app.intel.theme_data import has_figures

NBFC = ["Non Banking Financial Company (NBFC)", "Housing Finance Company", "Microfinance Institutions", "Financial Institution"]


def test_non_and_companies_never_narrow_the_industries():
    assert tb.subset_pick("Non-bank lenders (NBFCs and housing finance companies)", NBFC)[0] == NBFC
    assert tb.subset_pick("Non-bank lenders", NBFC)[0] == NBFC
    # a word that names a part still narrows
    banks = ["Private Sector Bank", "Public Sector Bank", "Other Bank"]
    assert tb.subset_pick("Private banks", banks)[0] == ["Private Sector Bank"]
    assert tb.subset_pick("PSU banks", banks)[0] == ["Public Sector Bank"]


def test_a_change_from_a_small_base_is_said_apart_not_charted():
    rows = ([{"name": "Grand Oak", "sales": 349585.7, "sales_base": 0.01, "sales_now": 35.0}]
            + [{"name": f"C{i}", "sales": 10.0 + i, "sales_base": 100.0 + i, "sales_now": 110.0 + i} for i in range(6)]
            + [{"name": "Tiny", "sales": 40.0, "sales_base": 2.0, "sales_now": 2.8}, {"name": "Old page", "sales": 160.0}])
    apart, rest = deck.small_base_split(rows)
    assert [x["name"] for x in apart] == ["Grand Oak", "Tiny", "Old page"]
    assert "Grand Oak" not in [x["name"] for x in rest] and len(rest) == 6
    assert deck.small_base_words(apart[0], lambda v: f"₹{v:,.2f} cr") == "Grand Oak +349,585.7%, from ₹0.01 cr to ₹35.00 cr"
    assert deck.small_base_words(apart[2], lambda v: f"₹{v} cr") == "Old page +160.0%"


def test_a_median_of_one_or_two_companies_is_never_said():
    assert deck._med({"median": 7.6, "n": 1, "min": 7.6, "max": 7.6}) == "–"
    assert deck._med({"median": 7.6, "n": 2}) == "–"
    assert deck._med({"median": 7.6, "n": 3}) == deck._pc(7.6)
    assert deck._med(None) == "–"


def test_a_shell_with_no_revenue_and_nil_profit_has_no_figures():
    assert not has_figures({"revenue": None, "profit": 0})
    assert not has_figures({"revenue": 0, "profit": None})
    assert has_figures({"revenue": 12.0, "profit": None})
    assert has_figures({"revenue": None, "profit": -3.0})


def test_a_theme_lists_only_funds_whose_name_says_its_work():
    broad = [{"ticker": "CONSUMBEES", "name": "Nippon Nifty India Consumption ETF"},
             {"ticker": "MOMGF", "name": "Motilal Oswal Nifty India Manufacturing ETF"},
             {"ticker": "HDFCSML250", "name": "Hdfc Nifty Smallcap 250 ETF"}]
    assert deck.theme_funds(broad, "Fans (ceiling, table, pedestal, BLDC and industrial/exhaust fans)") == []
    fin = [{"ticker": "FINIETF", "name": "Nippon India Nifty Financial Services ETF"}]
    assert deck.theme_funds(fin, "Non-bank lenders (NBFCs and housing finance companies)") == fin


def test_the_page_serves_the_funds_through_the_same_rule(monkeypatch):
    from app.intel import routes
    monkeypatch.setattr(routes.theme_routes, "with_caps", lambda p, rows: p)
    monkeypatch.setattr(routes.theme_routes, "own_whats", lambda r, p: p)
    monkeypatch.setattr(routes, "index_rows", lambda r: [])
    out = routes.sector_served("IN", {"sector": "Fans", "etfs": [{"ticker": "CONSUMBEES", "name": "Nippon Nifty India Consumption ETF"}]})
    assert out["etfs"] == []


def test_one_singular_in_the_price_headline():
    src = open(deck.__file__).read()
    assert "'is' if nh.get('count', 0) == 1 else 'are'" in src
