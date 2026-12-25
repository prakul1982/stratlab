"""Release 242: the figures read only when somebody opened a page are read once a day, and the dollar rate for tax says when it stops."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app import admin_jobs, daily_reads as D, db, mf_portfolio, mf_schemes, money_fx, money_mf_ter, rbi_rates, universes
from tests import world as W
from tests.fake_db import headers

UTC = timezone.utc


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    money_fx.forget()
    yield world
    money_fx.forget()
    world["close"]()


def test_once_a_day_each_source_in_turn_and_one_failing_stops_no_other(w, monkeypatch):
    ran, going = [], {}

    def started(name, module):
        def start(force=False):
            assert not any(going.values()), "one source at a time"
            going[name] = 2
            ran.append(name)
            return True

        def status():
            going[name] = max(0, going.get(name, 0) - 1)
            return {"running": bool(going[name])}
        monkeypatch.setattr(module, "start", start)
        monkeypatch.setattr(module, "status", status)
    for n, mod in (("table", mf_schemes), ("costs", money_mf_ter), ("houses", mf_portfolio)):
        started(n, mod)
    monkeypatch.setattr(D.time, "sleep", lambda s: None)
    monkeypatch.setattr(money_fx, "ensure", lambda cur: ran.append("dollar"))

    monkeypatch.setattr(universes, "refresh_sp500", lambda: None)
    monkeypatch.setattr(D, "_liquid", lambda: None)

    def down():
        raise RuntimeError("the page is down")
    monkeypatch.setattr(rbi_rates, "current", down)
    assert D.tick(datetime(2026, 12, 25, 1, 59, tzinfo=UTC)) is False          # 7:29 AM IST
    assert D.tick(datetime(2026, 12, 25, 2, 0, tzinfo=UTC)) is True
    assert ran == ["dollar", "table", "costs", "houses"] and D.status["failed"] == {"the Reserve Bank's rates": "the page is down"}
    assert D.tick(datetime(2026, 12, 25, 12, 0, tzinfo=UTC)) is False           # once a day, a restart in between or not
    assert D.tick(datetime(2026, 12, 26, 2, 1, tzinfo=UTC)) is True and len(ran) == 8


def _store(days: dict, rbi: dict | None = None):
    money_fx.forget()
    db.set_setting("fxhist:USD", json.dumps({"sbi": days, "rbi": rbi or {}, "at": "2026-12-24T02:00:00+00:00"}))


def test_the_dollar_rate_older_than_its_normal_gap_is_a_problem_with_a_remedy(w, monkeypatch):
    _store({"2026-12-18": 88.1})
    assert D.dollar_rate(date(2026, 12, 25))["error"] is None                   # 7 days: a long weekend and a holiday
    late = D.dollar_rate(date(2026, 12, 26))
    assert "stops at 18 Dec 2026, 8 days ago" in late["error"] and "have no rate" in late["error"]
    _store({"2026-12-18": 88.1}, {"2026-12-24": 88.4})
    assert "Reserve Bank's rate, which runs to 24 Dec 2026" in D.dollar_rate(date(2026, 12, 26))["error"]
    old = (datetime.now(D.IST).date() - timedelta(days=12)).isoformat()
    _store({old: 88.1})
    row = next(r for r in admin_jobs.rows() if r["id"] == "dollar-rate")
    assert row["state"] == "bad" and row["run"][0]["path"] == "/admin/dollar-rate/refresh"
    asked = []
    monkeypatch.setattr(money_fx, "refresh", lambda cur: asked.append(cur) or False)
    c = next(c for c in admin_jobs.job_checks() if c.id == "job:dollar-rate")
    assert c.problem and c.mail and c.fix
    assert w["client"].post("/admin/dollar-rate/refresh", headers=headers("admin-token")).status_code == 502 and asked == ["USD"]


def test_nothing_stored_yet_is_not_a_problem(w):
    assert D.dollar_rate(date(2026, 12, 25))["error"] is None
