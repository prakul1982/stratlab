"""rev140 (LIVE24 B, 6 Dec: a company page's breadcrumb links were 17 px tall on a phone): each is a 24 px tap target."""
from app import stock_pages


def test_breadcrumb_links_have_room_to_tap():
    assert "[data-crumbs] a{color:var(--muted);display:inline-block;padding:4px 0}" in stock_pages.STYLE


def test_with_no_live_price_the_app_takes_the_public_pages_value_or_leaves_it_out(monkeypatch):
    """Before: on a weekend (no quote) WBHC's app page kept the source's $2.48 bn while its public page left the value out."""
    from app.intel import routes
    from app import stock_pages
    page = {"price": 550.0, "market_cap": 2484.14, "pe": None}
    monkeypatch.setattr(routes, "public_facts", lambda region, sym: page)
    monkeypatch.setattr(stock_pages, "shown_cap", lambda f: None)            # the public page's checks refuse its value
    monkeypatch.setattr(stock_pages, "shown_pe", lambda f: None)
    c = {"symbol": "WBHC", "quote": None, "market_cap": 2484140000.0, "metrics": []}
    assert routes.with_public_eps("US", c)["market_cap"] is None
    monkeypatch.setattr(stock_pages, "shown_cap", lambda f: 2484.14)
    assert routes.with_public_eps("US", c)["market_cap"] == 2484.14 * 1e6      # the page's own value at its own close
