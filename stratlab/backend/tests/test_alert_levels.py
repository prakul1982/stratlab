"""The Alerts page's distances (Release 246): the stored closes and 52-week ranges of the companies a person's own alerts watch. No price source is asked."""
import pytest

from app import alert_levels, closes, screens
from tests.test_breadth import mem  # noqa: F401  (a fixture)

A = {"region": "IN", "symbol": "TCS", "status": "active", "kind": "ma"}


@pytest.fixture(autouse=True)
def fresh(mem, monkeypatch):  # noqa: F811
    closes.clear()
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": [{"symbol": "TCS", "name": "Tata Consultancy", "stage": 2, "price": 100.0, "price_at": "2026-09-30", "pe": 20},
                                                                        {"symbol": "OTHER", "name": "Other"}]} if region == "IN" else {"rows": []})
    k = closes.Keeper("2026-09-30")
    k.add("TCS", [{"t": "2026-09-28", "c": 100.0}, {"t": "2026-09-30", "c": 110.5}])
    k.add("OTHER", [{"t": "2026-09-29", "c": 5.0}, {"t": "2026-09-30", "c": 6.0}])
    closes.save("IN", k, "2026-09-30")
    yield
    closes.clear()


def _stored(region, symbol):
    return {"TCS": {"high52": 140.0, "low52": 90.5}, "INFY": {"high52": None, "low52": 0}}.get(symbol)


def test_only_the_companies_of_alerts_that_are_on():
    got = alert_levels.levels([A, {**A, "symbol": "OTHER", "status": "triggered"}, {**A, "symbol": "AAPL", "region": "US"}], _stored)
    assert set(got["IN"]["closes"]) == {"TCS"} and got["IN"]["closes"]["TCS"][-1] == 110.5
    assert got["IN"]["facts"] == {"TCS": {"name": "Tata Consultancy", "stage": 2, "price": 100.0, "price_at": "2026-09-30"}}
    assert got["US"] == {"days": [], "closes": {}, "facts": {}}


def test_the_52_week_range_is_read_only_for_an_alert_on_it():
    asked = []

    def stored(region, symbol):
        asked.append(symbol)
        return _stored(region, symbol)
    got = alert_levels.levels([A, {**A, "kind": "high52"}, {**A, "symbol": "INFY", "kind": "low52"}, {**A, "symbol": "ITC"}], stored)
    assert asked == ["INFY", "TCS"]
    assert got["IN"]["facts"]["TCS"]["high52"] == 140.0 and got["IN"]["facts"]["TCS"]["low52"] == 90.5
    assert "INFY" not in got["IN"]["facts"]                 # no range stored: left out, never a zero


def test_a_store_that_is_down_leaves_its_figures_out(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(screens, "load_index", down)
    monkeypatch.setattr(closes, "lines", down)
    assert alert_levels.levels([{**A, "kind": "high52"}], down) == {"IN": {"days": [], "closes": {}, "facts": {}}}
    assert alert_levels.levels([], down) == {}
