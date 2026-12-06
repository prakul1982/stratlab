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


def test_the_cover_tile_says_how_many_have_no_value_in_a_few_words():
    from app import deck
    size = {"no_value_n": 3, "no_value": [{"name": "A"}, {"name": "B"}, {"name": "C"}]}
    assert deck.no_value_words(size, short=True) == "; 3 more have none"
    assert "A, B, C" in deck.no_value_words(size)                      # the size slide still names them


def test_the_market_audit_slows_down_while_people_use_the_site(monkeypatch):
    from app import audit, memguard
    a = audit.MarketAudit(lambda: [], lambda s: {})
    monkeypatch.setattr(memguard, "_last_person", [0.0])
    monkeypatch.setattr(memguard.time, "monotonic", lambda: 10_000.0)
    assert a.wait_after(True) == a.pause and a.wait_after(None) == 60.0            # nobody on the site: its own pace
    memguard.note_person()
    assert a.wait_after(True) == audit.MarketAudit.BUSY_PAUSE                       # a person in the last two minutes
    monkeypatch.setattr(memguard.time, "monotonic", lambda: 10_000.0 + memguard.PEOPLE_FOR + 1)
    assert a.wait_after(True) == a.pause


def test_a_signed_in_request_counts_as_a_person(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main, memguard
    monkeypatch.setattr(memguard, "_last_person", [0.0])
    TestClient(main.app).get("/health")
    assert memguard._last_person[0] == 0.0                                          # a health check is no person
    TestClient(main.app).get("/me", headers={"Authorization": "Bearer x"})
    assert memguard._last_person[0] > 0
