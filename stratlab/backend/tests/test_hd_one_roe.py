"""31 Dec: is a return on equity the same everywhere, and of the period it says? SBIN's is 15.4% on its page, its public page, its peers and
its full analysis (the shareholders' profit of the year to Mar 2026 over the average of the two year-ends' equity)."""
from app import main, screens, stock_pages as SP  # noqa: F401
from app.intel import routes
from app.intel.screener import return_on_equity


def test_every_place_gives_the_one_figure():
    want = round(return_on_equity(83299.7, 596131.0, 487036.0), 1)
    f = {"region": "IN", "bank": True, "price": 1082.0, "roe": 17.1, "book_value": 646.0,          # (17.1: a figure kept on its own by an older page)
         "years": [{"year": "Mar 2025", "roe": 17.2, "worth": 487036.0}, {"year": "Mar 2026", "roe": want, "worth": 596131.0}]}
    assert want == 15.4 == SP.shown_roe(f) == SP.kept_roe(f)
    row = screens.row("IN", "SBIN", {**f, "symbol": "SBIN", "name": "State Bank of India", "market_cap": 999000.0})
    assert row and row["roe"] == want


def test_a_us_page_s_yearly_figures_say_their_year(monkeypatch):
    """Live, Microsoft: 34.0% of the year to Jun 2026, marked "Last 12 months"."""
    page = {"symbol": "MSFT", "market_cap": 3e12, "quote": {"price": 400.0}, "metrics": [
        {"title": "Profitability", "items": [{"label": "ROE", "value": 33.1, "unit": "%", "period": "Last 12 months"},
                                             {"label": "ROA", "value": 15.0, "unit": "%", "period": "Last 12 months"}]},
        {"title": "Financial health", "items": [{"label": "Interest coverage", "value": 892.0, "unit": "x", "period": "Last 12 months"}]}]}
    facts = {"region": "US", "unit": "$ million", "price": 400.0, "interest_cover": 55.4, "growth": {}, "years": [{"year": "Jun 2026", "roe": 34.0}], "quarters": []}
    monkeypatch.setattr(routes, "public_facts", lambda *a: facts)
    monkeypatch.setattr(SP, "figures_stale", lambda f: False)
    got = {i["label"]: (i["value"], i.get("period")) for g in routes.with_filed_ratios("US", page)["metrics"] for i in g["items"]}
    assert got["ROE"] == (34.0, "Year to Jun 2026") and got["Interest coverage"] == (55.4, "Year to Jun 2026") and got["ROA"] == (15.0, "Last 12 months")
