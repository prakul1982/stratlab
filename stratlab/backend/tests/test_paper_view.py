"""The paper trading page's picture: a row for every session, running or stopped, with its value day by day and what holding the share would have been worth."""
import types

import pytest

from app import closes, db, main, paper_view, risk
from tests import world

PRO = world.headers("pro-token")
TODAY = "2026-10-28"


def snap(**kw):
    return {"id": "s1", "name": "Dip buyer", "kind": "single", "status": "running", "instrument": {"symbol": "ACME", "market": "IN"}, "strategy": {"tf": "1d"},
            "started_at": "2026-10-20T09:20:00+05:30", "last_price": 110.0, "entered": "2026-10-21T09:15:00", "charges": 42.5,
            "equity_curve": [{"t": "2026-10-20T15:30:00", "eq": 100000}, {"t": "2026-10-21T15:30:00", "eq": 101000}, {"t": "2026-10-27T15:30:00", "eq": 103000}],
            "account": {"capital": 100000, "equity": 104000, "qty": 100, "side": "long", "entry": 100.0, "stop": 95.0, "target": None, "unrealised": 1000, "realised": 3000,
                        "trades": 2, "wins": 1}, **kw}


BARS = [{"t": f"2026-10-{d}T09:15:00+05:30", "c": c} for d, c in ((19, 98), (20, 100), (21, 101), (27, 108), (28, 110))]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    paper_view._stopped.clear() if hasattr(paper_view._stopped, "clear") else paper_view._stopped._d.clear()


def test_a_row_has_each_days_value_and_the_shares_closes_from_its_first_day():
    r = paper_view.row(snap(), BARS, TODAY)
    assert r["days"] == [["2026-10-20", 100000.0], ["2026-10-21", 101000.0], ["2026-10-27", 103000.0], ["2026-10-28", 104000.0]]
    assert r["hold"][0] == ["2026-10-20", 100.0] and r["hold"][-1] == ["2026-10-28", 110.0]
    assert (r["pnl"], r["open_value"], r["holding"], r["stop"], r["charges"]) == (4000.0, 11000.0, True, 95.0, 42.5)
    assert r["currency"] == "INR" and r["since"] == "2026-10-21T09:15:00"


def test_the_stored_closes_fill_the_days_before_the_sessions_own_candles(monkeypatch):
    monkeypatch.setattr(closes, "series", lambda region, sym, through, n: [("2026-10-17", 96.0), ("2026-10-21", 99.0)] if (region, sym) == ("IN", "ACME") else [])
    late = [b for b in BARS if b["t"][:10] >= "2026-10-27"]
    assert paper_view.held(snap(), late, TODAY) == [["2026-10-20", 96.0], ["2026-10-21", 99.0], ["2026-10-27", 108.0], ["2026-10-28", 110.0]]


def test_no_holding_line_is_made_up(monkeypatch):
    monkeypatch.setattr(closes, "series", lambda *a: [])
    late = [b for b in BARS if b["t"][:10] >= "2026-10-27"]
    assert paper_view.held(snap(), late, TODAY) == []                                       # no close from its first day
    assert paper_view.held(snap(kind="group"), BARS, TODAY) == [] and paper_view.held(snap(kind="options"), BARS, TODAY) == []


def test_a_long_curve_is_thinned_and_keeps_both_ends():
    pts = [{"t": f"2026-10-28T09:{i // 60:02d}:{i % 60:02d}", "eq": i} for i in range(1000)]
    out = paper_view.thinned(pts)
    assert len(out) == paper_view.RECENT and out[0][1] == 0 and out[-1][1] == 999 and paper_view.thinned(None) == []


def test_stopped_sessions_are_read_once_and_a_broken_one_leaves_the_others():
    reads = []

    def read(ids):
        reads.append(list(ids))
        return [{"id": i, "stopped_at": "2026-10-22T10:00:00+05:30"} for i in ids]

    def shot(r):
        if r["id"] == "bad":
            raise KeyError("state")
        return snap(id=r["id"], status="stopped", bars=BARS)

    ids = [("a", "2026-10-22T10:00:00+05:30"), ("bad", "x")]
    first = paper_view.rows([(snap(), BARS), ({"id": "broken", "account": {"capital": "x"}}, None)], ids, read, shot, TODAY)
    assert [r["id"] for r in first] == ["s1", "a"]
    assert first[1]["stopped_at"] == ids[0][1] and first[1]["hold"][-1][0] == "2026-10-21"      # held only while the session ran
    paper_view.rows([], ids[:1], read, shot, TODAY)
    assert reads == [["a", "bad"]]
    # stopped again later (it was run once more in between): read again
    paper_view.rows([], [("a", "2026-10-27T10:00:00+05:30")], read, shot, TODAY)
    assert reads[-1] == ["a"]


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def test_the_overview_gives_the_rows_only_when_asked_and_only_the_persons_own(w):
    rule = {"tf": "1d", "risk": {"capital": 100000}}
    kept = {"equity_curve": [{"t": "2026-03-02T15:30:00", "eq": 99000}], "cost_items": {"brokerage": 20.0, "slippage": 50.0}, "trades": [], "bars": [], "cash": 99000.0, "totals": {"realised": -1000.0, "count": 1, "wins": 0}}
    base = {"strategy": rule, "instrument": {"symbol": "ACME", "market": "IN"}, "status": "stopped", "started_at": "2026-03-01T10:00:00+00:00",
            "stopped_at": "2026-03-03T10:00:00+00:00", "state": kept}
    mine = db.create_session({"user_id": "u-pro", "name": "Mine", **base})
    db.create_session({"user_id": "u-basic", "name": "Someone else's", **base})
    c = w["client"]
    assert "rows" not in c.get("/live/overview", headers=PRO).json()
    rows = c.get("/live/overview?rows=true", headers=PRO).json()["rows"]
    assert [r["id"] for r in rows] == [mine["id"]]
    assert rows[0]["charges"] == 20.0 and rows[0]["pnl"] == -1000.0       # slippage is in the prices, not a charge
    assert db.session_rows("u-basic", [mine["id"]]) == [] and db.session_rows("u-pro", []) == []


def test_day_values_start_at_the_capital():
    assert risk.day_values(snap(equity_curve=[]), TODAY)[0] == ["2026-10-20", 100000.0]
