"""ux128: the investor page's quarter summary, the investor pages' script that never fetches, the footer's wording."""
from tests import door_kit
import re
import pytest

from app import main  # noqa: F401, I001  (first: the app loads its jobs before the modules built on it)
from tests import world


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def _row(sym, change, pct, d=None, name=None):
    return {"symbol": sym, "company": name or sym.title(), "change": change, "pct": pct, "prev_pct": None, "pct_change": d,
            "status": "", "quarter": "2026-09-30", "filed": "2026-11-07"}


def test_the_person_page_leads_with_what_changed_this_quarter():
    from app import investors
    rows = [_row("AAA", "new", 1.2), _row("BBB", "up", 3.0, 0.5), _row("CCC", "down", 2.0, -0.4), _row("DDD", "dropped", None), _row("EEE", "same", 5.0, 0.0)]
    changes = {k: [r for r in rows if r["change"] == c] for k, c in (("new", "new"), ("raised", "up"), ("cut", "down"), ("exited", "dropped"))}
    html = investors._summary({"changes": changes})
    assert "What changed this quarter" in html
    for label in ("New above 1% (1)", "Raised (1)", "Cut (1)", "No longer above 1% (1)"):
        assert label in html
    assert "▲ 0.50 pts" in html and "▼ 0.40 pts" in html and "chg-up" in html and "chg-down" in html
    assert "Eee" not in html, "an unchanged line is not a change"
    assert investors._summary({"changes": {"new": [], "raised": [], "cut": [], "exited": []}}) == "", "nothing changed: no card"
    assert investors._summary({}) == ""


def test_the_investor_pages_script_asks_for_nothing():
    from app import investors
    js = investors.SORT_JS
    for word in ("fetch(", "XMLHttpRequest", "setInterval", "WebSocket", "EventSource", "sendBeacon"):
        assert word not in js, f"the sort script must not use {word}: the investor pages go quiet after first paint"


def test_the_footer_says_what_paper_trading_is_not_what_is_missing():
    from app import stock_pages
    foot = stock_pages._foot()
    assert "on simulated money." in foot
    assert "No real orders are placed" not in foot


def test_a_company_page_has_a_last_quarters_table_from_stored_quarters():
    from app import stock_pages
    qs = [{"quarter": f"{m} 202{y}", "sales": 1000.0 + i * 10, "profit": 100.0 + i, "sales_yoy": 5.5 if i > 3 else None}
          for i, (m, y) in enumerate([("Mar", 4), ("Jun", 4), ("Sep", 4), ("Dec", 4), ("Mar", 5), ("Jun", 5), ("Sep", 5), ("Dec", 5), ("Mar", 6)])]
    f = stock_pages.facts("IN", "ACME", {"name": "Acme"}, {"years": [], "quarters": qs}, {}, None, None, [], "NSE")
    assert len(f["quarters"]) == stock_pages.QUARTERS_SHOWN and f["quarters"][-1]["quarter"] == "Mar 2026"
    html = stock_pages._quarters(f)
    assert "<h2>Last quarters</h2>" in html and "Jun 2025" in html and "Mar 2024" not in html, "the last eight, newest on the right"
    assert "Revenue against the same quarter a year before" in html and "5.5%" in html
    none = stock_pages.facts("IN", "ACME", {"name": "Acme"}, {"years": []}, {}, None, None, [], "NSE")
    assert "quarters" not in none and stock_pages._quarters(none) == "", "a page stored before has none: no table"
    assert stock_pages._quarters({**f, "quarters": f["quarters"][:1]}) == "", "one quarter is not a table"


def test_the_peer_table_shows_market_value_and_pe_from_the_index(monkeypatch):
    from app import stock_pages
    rows = [{"symbol": "AAA", "market_cap": 50000.0, "pe": 20.0, "price": 100.0}, {"symbol": "BBB", "market_cap": 30000.0, "pe": 12.5, "price": 50.0},
            {"symbol": "CCC", "market_cap": 20000.0, "pe": None, "price": 10.0}]
    monkeypatch.setattr(stock_pages, "_sized", lambda region: rows)
    monkeypatch.setattr(stock_pages, "_row_cap", lambda region, r: r["market_cap"])
    f = {"region": "IN", "name": "Me", "market_cap": 40000.0, "pe": 18.0, "market_cap_unit": "₹ crore"}
    sec = {"title": "Same industry", "caption": "The largest, by market value.", "rows": [("AAA", "Aaa Ltd"), ("BBB", "Bbb Ltd"), ("ZZZ", "No row"), ("CCC", "Ccc Ltd")]}
    html = stock_pages._peer_table(f, "IN", "ME", sec)
    assert "data-peer-table" in html and "Aaa Ltd" in html and "12.5" in html and "No row" not in html
    # (30 Dec 2026, on purpose: the approved picture 110: the largest market value first, its own row among them in blue, each value a bar)
    assert html.index("Aaa Ltd") < html.index("<strong>Me</strong>") < html.index("Bbb Ltd") < html.index("Ccc Ltd") and html.count("class=self") == 1
    assert [float(x) for x in re.findall(r"--v:([\d.]+)%", html)] == [100.0, 80.0, 60.0, 40.0]
    assert stock_pages._peer_table(f, "IN", "ME", {**sec, "rows": [("AAA", "Aaa Ltd")]}) == "", "one peer is not a comparison"


def test_the_sample_deck_page_is_drawn_once_and_the_edge_may_serve_it_stale(w, monkeypatch):
    from app import sample_deck
    row = {"id": "deck-1", "label": "India defence (PDF, 2026-11-20)", "region": "IN", "meta": {}}
    calls = []
    monkeypatch.setattr(sample_deck, "chosen", lambda deck_id=None: calls.append(1) or row)
    monkeypatch.setattr(sample_deck.computed, "get_hk", lambda kind, hk: door_kit.kept(b"%PDF-1.4\n"))
    c = w["client"]
    a, b = c.get("/sample-deck"), c.get("/sample-deck")
    assert a.status_code == b.status_code == 200 and a.text == b.text
    assert len(calls) == 1, "the second visitor is served the page drawn for the first"
    assert "stale-while-revalidate=86400" in a.headers["cache-control"] and "s-maxage=21600" in a.headers["cache-control"]
