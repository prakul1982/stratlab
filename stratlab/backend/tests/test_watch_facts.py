"""The watchlist's picture and columns (Release 246): the stored figures of each company, a year of stored closes and the dates ahead. No price source."""
from datetime import date

import pytest

from app import closes, corp_actions, results, screens, watch_facts
from tests import world
from tests.test_breadth import mem  # noqa: F401  (a fixture)

TODAY = date(2026, 9, 30)


@pytest.fixture(autouse=True)
def fresh(mem, monkeypatch):  # noqa: F811
    closes.clear()
    corp_actions.forget_cached()
    monkeypatch.setattr(screens, "load_index", lambda region: {"at": "x", "rows": [
        {"symbol": "TCS", "name": "TCS", "sector": "IT", "market_cap": 900000, "stage": 4, "red_flags": 1, "chg_1m": -2.5, "chg_1y": 11.0, "pe": 22.4, "from_high": -18.3, "price_at": "2026-09-29"},
        {"symbol": "OTHER", "pe": 1.0}]} if region == "IN" else {"rows": []})
    yield
    closes.clear()
    corp_actions.forget_cached()


def _calendars():
    results.save("IN", [results.row("IN", "TCS", date(2026, 10, 9), "Financial results"), results.row("IN", "TCS", date(2026, 7, 9), "Financial results"),
                        results.row("IN", "OTHER", date(2026, 10, 1), "Financial results")])
    div = {"kind": "dividend", "label": "Dividend", "text": "Dividend of ₹10 a share", "short": "₹10 dividend", "amount": 10.0}
    corp_actions.save("IN", [corp_actions.row("IN", "TCS", div, date(2026, 10, 2)), corp_actions.row("IN", "TCS", div, date(2026, 9, 1)),
                             corp_actions.row("IN", "ITC", div, TODAY)])


def test_each_company_has_its_stored_row_its_closes_and_what_is_ahead():
    k = closes.Keeper("2026-09-30")
    k.add("TCS", [{"t": "2026-09-28", "c": 100.0}, {"t": "2026-09-30", "c": 110.5}])
    k.add("OTHER", [{"t": "2026-09-29", "c": 5.0}, {"t": "2026-09-30", "c": 6.0}])
    closes.save("IN", k, "2026-09-30")
    _calendars()
    got = watch_facts.facts("IN", ["TCS", "ITC"], TODAY)
    assert got["facts"] == {"TCS": {"pe": 22.4, "from_high": -18.3, "price_at": "2026-09-29", "price": None, "name": "TCS", "sector": "IT", "industry": None, "market_cap": 900000, "stage": 4,
                                    "red_flags": 1, "chg_1m": -2.5, "chg_3m": None, "chg_1y": 11.0}}
    assert got["days"] == ["2026-09-28", "2026-09-29", "2026-09-30"] and got["closes"] == {"TCS": [100.0, None, 110.5]}
    # soonest first; what has gone by and other companies' dates are left out, today's own day is kept
    assert [(x["date"], x["kind"]) for x in got["ahead"]["TCS"]] == [("2026-10-02", "action"), ("2026-10-09", "results")]
    assert got["ahead"]["ITC"][0]["text"] == "₹10 dividend" and set(got["ahead"]) == {"TCS", "ITC"}


def test_a_store_that_cannot_be_read_leaves_its_part_out(monkeypatch):
    _calendars()
    monkeypatch.setattr(screens, "load_index", lambda region: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(closes, "load", lambda region: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(results, "load", lambda region: (_ for _ in ()).throw(RuntimeError("down")))
    got = watch_facts.facts("IN", ["TCS"], TODAY)
    assert (got["facts"], got["as_of"], got["days"], got["closes"]) == ({}, None, [], {})
    assert [x["kind"] for x in got["ahead"]["TCS"]] == ["action"]


def test_the_page_asks_for_a_hundred_at_most_and_needs_a_login(monkeypatch):
    built = world.build(monkeypatch)
    try:
        seen = []
        monkeypatch.setattr(watch_facts, "facts", lambda region, symbols, today: seen.append((region, symbols)) or {"facts": {}, "as_of": None, "days": [], "closes": {}, "ahead": {}})
        many = ",".join(f"S{n}" for n in range(120))
        assert built["client"].get(f"/research/watchlist/facts?region=us&symbols={many}", headers=world.headers("pro-token")).status_code == 200
        assert seen[0][0] == "US" and len(seen[0][1]) == 100
        assert built["client"].get("/research/watchlist/facts?region=IN&symbols=TCS").status_code == 401
    finally:
        built["close"]()
