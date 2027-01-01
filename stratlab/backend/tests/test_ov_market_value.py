"""ov252 (AgomAb Therapeutics: a market value of $2.4 million beside EUR 160 million of equity, a $5.37 share on a count from before its listing): a market value
that its company's own equity says can't be right is not shown, ranked or added up, on a page or in a deck."""
from app import stock_pages as SP

AGMB = {"region": "US", "symbol": "AGMB", "name": "AgomAb Therapeutics NV", "market_cap": 2.35, "price": 5.37, "pb": 0.0, "currency": "USD", "unit": "EUR million",
        "report_currency": "EUR", "fx": {"rate": 1.0678}, "foreign": False, "v": 99, "years": [{"year": "Dec 2025", "sales": 1.07, "profit": -62.55, "worth": 159.6}]}


def test_a_value_under_a_twentieth_of_the_equity_is_not_shown():
    assert SP.cap_problem(AGMB) == SP.UNDER_BOOK and SP.shown_cap(AGMB) is None and SP.shown_pe({**AGMB, "pe": 3.0}) is None
    assert SP.shown_cap({**AGMB, "market_cap": 250.0}) == 250.0
    # the equity in yen is brought to dollars first: 40,000 million yen is $248 million
    yen = {**AGMB, "unit": "JPY million", "report_currency": "JPY", "fx": {"rate": 0.0062}, "years": [{"year": "Mar 2026", "sales": 90000.0, "profit": 100.0, "worth": 40000.0}]}
    assert SP.shown_cap({**yen, "market_cap": 30.0}) == 30.0 and SP.shown_cap({**yen, "market_cap": 10.0}) is None


def test_a_cheap_company_and_one_with_no_equity_keep_their_value():
    page = {"region": "IN", "currency": "INR", "unit": "\u20b9 crore", "market_cap": 2236.85, "price": 54.72, "pb": 0.1,
            "years": [{"year": "Mar 2026", "sales": 21151.0, "profit": 4838.0, "worth": 33832.0}]}
    assert SP.shown_cap(page) == 2236.85                                                        # Reliance Infrastructure at 0.07 times its book
    assert SP.shown_cap({**page, "years": [{"year": "Mar 2026", "sales": 21151.0, "profit": -40.0, "worth": -900.0}], "pb": None}) == 2236.85
    assert SP.shown_cap({**page, "market_cap": 1200.0}) is None
    assert SP.cap_problem({k: v for k, v in page.items() if k != "years"}) is None and SP.cap_problem({**page, "years": [], "pb": 0.02}) == SP.UNDER_BOOK


def test_the_decks_leave_it_out_too():
    from app.theme_engine.figures import company as C
    from app.theme_engine.figures.facts import Piece
    got = C.company_figures("US", "AGMB", Piece(symbol="AGMB", region="US", facts=AGMB, hash="x"), "").figures
    assert got["cap"].state == "check" and got["cap"].value is None and not got["pb"].usable()


def test_a_themes_piece_of_a_small_company_takes_the_page_built_under_todays_ebitda_rule(monkeypatch):
    """BOX in a captured theme: 9.9% of EBITDA, its operating profit alone, from before Release 236, whatever its page said since."""
    from app import data_rules
    from app.intel import sec, theme_routes as TR
    old = {"region": "US", "symbol": "BOX", "rev_rule": sec.PRINCIPAL_RULE, "v": SP.FACTS_VERSION, "market_cap": 900.0, "years": [{"year": "Jan 2026", "sales": 1177.25, "profit": 115.0, "opm": 9.9}]}
    new = {**old, "fig_rule": data_rules.FIGURE_RULE, "years": [{**old["years"][0], "opm": None}]}
    page = {"now": old}
    monkeypatch.setattr(TR.computed, "get", lambda *a, **k: {"value": old, "at": 1.0})
    monkeypatch.setattr(TR.computed, "put", lambda *a, **k: {"at": 2.0})
    monkeypatch.setattr(TR._routes(), "public_facts", lambda r, s: page["now"])
    monkeypatch.setattr(TR, "restated_since", lambda *a, **k: False)
    assert TR.facts_piece("US", "BOX") == (old, 1.0)                                              # its page not built again yet: the piece stays
    page["now"] = new
    assert TR.facts_piece("US", "BOX") == (new, 2.0)
