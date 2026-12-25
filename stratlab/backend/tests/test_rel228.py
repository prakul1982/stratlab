"""Release 228: what the live check of Release 227 found."""
from datetime import datetime, timedelta

import pytest

from app.intel import routes


@pytest.fixture
def page(monkeypatch):
    f = {"region": "US", "symbol": "NVDA", "price": 141.83, "price_basis": "close", "price_flat": 0, "price_at": (datetime.now(routes.IST).date() - timedelta(days=1)).isoformat()}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: f)
    return f


def test_a_quote_that_could_not_be_read_gives_the_public_pages_own_close(page):
    """NVIDIA a minute after the restart of 25 Dec 2026: "there is no current price for this share", at $3.4 trillion."""
    c = {"region": "US", "symbol": "NVDA", "quote": None, "metrics": [{"title": "Valuation", "items": [{"label": "P/B", "value": 12.1}]}]}
    q = routes.with_page_close("US", c)["quote"]
    assert q["price"] == 141.83 and q["change"] is None and q["at"].startswith(page["price_at"])
    assert not routes.per_share_checked(routes.with_page_close("US", c)).get("thin_trading")
    live = {**c, "quote": {"price": 142.0}}
    assert routes.with_page_close("US", live) is live and routes.with_page_close("IN", c) is c


def test_the_us_list_is_companies_the_app_has_a_page_for_largest_first(monkeypatch):
    """24 Dec 2026: "next week is mostly closed-end funds (AVK, ETG)" and shells whose link led to "Company not found"."""
    from datetime import date

    from app import concalls, results, stock_pages
    rows = [{"symbol": s, "date": "2026-12-28", "name": n} for s, n in (("AVK", None), ("CLRI", "Cleartronic, Inc."), ("TAYD", "TAYLOR DEVICES, INC."), ("NVDA", None))]
    monkeypatch.setattr(results, "between", lambda *a: rows)
    monkeypatch.setattr(results, "load", lambda r: {"at": "x"})
    monkeypatch.setattr(results, "_snap", lambda r: {"NVDA": {"name": "NVIDIA Corp", "market_cap": 3.4e6}, "TAYD": {"market_cap": 80.0}})
    monkeypatch.setattr(stock_pages, "companies", lambda r: {**{f"X{i}": {} for i in range(concalls.LISTED_MIN)}, "NVDA": {}, "TAYD": {}})
    got = concalls.view("US", today=date(2026, 12, 25))["rows"]
    assert [r["name"] for r in got] == ["NVIDIA Corp", "Taylor Devices, Inc."]
    monkeypatch.setattr(stock_pages, "companies", lambda r: {"NVDA": {}})        # the list not read: nothing is dropped
    assert len(concalls.view("US", today=date(2026, 12, 25))["rows"]) == 4


@pytest.mark.parametrize("odd", [{"thin_trading": True}, {"price_flat": 4}, {"price_basis": "live"}, {"price_at": "2026-01-02"}, {"price": None}, {"price_at": None}])
def test_never_for_a_share_that_hardly_trades_or_an_old_price(page, odd):
    page.update(odd)
    c = {"region": "US", "symbol": "WBHC", "quote": {}, "metrics": []}
    assert routes.with_page_close("US", c) is c


def test_a_themes_kept_headlines_are_read_again_once_old(monkeypatch):
    """24 Dec 2026: the US Semiconductors page's news ended on 12 Nov: kept once in a map's life."""
    from datetime import timezone

    from app import computed
    from app.intel import theme_routes as T
    now = datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc)
    assert T.news_old({"as_of": "2026-11-12T11:46+00:00"}, now.timestamp()) and T.news_old({"as_of": None}, now.timestamp())
    assert not T.news_old({"as_of": (now - timedelta(hours=7)).isoformat()}, now.timestamp())
    kept, news = {}, [{"headline": "Fresh", "at": "2026-12-24"}]
    monkeypatch.setattr(computed, "put", lambda kind, key, v, **k: kept.update({tuple(key): v}))
    monkeypatch.setattr(T, "theme_news", lambda *a: news)
    monkeypatch.setattr(T, "_headlines", lambda r: None)
    monkeypatch.setattr(routes, "public_facts", lambda r, s: None)
    m, was = {"value_chain": [], "sector": "Semiconductors"}, {"items": [{"headline": "Old"}], "as_of": "2026-11-12T11:46+00:00"}
    assert T._news_read("US", "Semiconductors", m, ["US", "semis", 1], was)["items"][0]["headline"] == "Fresh"
    news.clear()                                              # the source down: the list there was stays
    got = T._news_read("US", "Semiconductors", m, ["US", "semis", 1], was)
    assert got["items"][0]["headline"] == "Old" and got["as_of"] != was["as_of"] and kept[("US", "semis", 1)] == got


def test_a_corporate_action_says_which():
    from app.theme_engine.docs.sections.stories import action_name
    assert [action_name(x) for x in ("Dividend Dividend $0.26 a share", "Split Split 10 for 1", "Interim dividend \u20b95 a share", "Bonus issue 1:1", "Scheme 3")] \
        == ["Dividend", "Split", "Interim dividend", "Bonus issue", ""]
