"""Lane admin209 (owner, 23 Dec: "check the whole admin too and update everything to latest and remove old bs"): Overview's key numbers
(sign-ups by week in India's Monday-to-Sunday weeks, and Claude's spend this month against its credit) come from the rows they count,
leave the test accounts and stray rows out as every other count does, and an Overview whose extra figure fails still answers; the
engines' retired parts (the comparison with v1 and the automatic-promotion switches) answer no more."""
from datetime import datetime, timedelta, timezone

import pytest

from app import admin, ai_spend, db, main
from tests import world as W
from tests.fake_db import headers

A = headers("admin-token")
IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    main.forget_overview()
    monkeypatch.setattr(admin, "sign_ins", lambda fresh=False: ({}, None))
    yield world
    main.forget_overview()
    world["close"]()


def _profile(uid: str, at: datetime, email: str | None = None):
    db.sb().table("profiles").insert({"id": uid, "email": email or f"{uid}@example.com", "plan": "free",
                                      "created_at": at.astimezone(timezone.utc).isoformat()}).execute()


def test_sign_ups_are_counted_by_india_week_monday_to_sunday_oldest_first(w):
    now = datetime(2026, 12, 23, 12, 0, tzinfo=IST)               # a Wednesday: this week began Monday 21 Dec
    base = {r["week"]: r["count"] for r in admin.signups_by_week(8, now=now)}
    _profile("wk-a", datetime(2026, 12, 21, 0, 5, tzinfo=IST))    # this Monday just after midnight India time (Sunday evening UTC)
    _profile("wk-b", datetime(2026, 12, 20, 23, 55, tzinfo=IST))  # last Sunday, India time
    _profile("wk-c", datetime(2026, 11, 2, 10, 0, tzinfo=IST))    # the first of the eight weeks
    _profile("wk-d", datetime(2026, 10, 25, 10, 0, tzinfo=IST))   # before it: not counted
    got = admin.signups_by_week(8, now=now)
    assert [r["week"] for r in got] == ["2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21"]
    added = {r["week"]: r["count"] - base.get(r["week"], 0) for r in got}
    assert added == {"2026-11-02": 1, "2026-11-09": 0, "2026-11-16": 0, "2026-11-23": 0, "2026-11-30": 0, "2026-12-07": 0,
                     "2026-12-14": 1, "2026-12-21": 1}


def test_the_weeks_leave_out_stray_rows_and_test_accounts_unless_shown(w):
    now = datetime.now(timezone.utc)
    week = lambda test=False: admin.signups_by_week(2, include_test=test)[-1]["count"]   # noqa: E731
    before, before_shown = week(), week(True)
    _profile("files:u-x", now)                                                # a stray row is never a user
    owner = sorted(admin.admin_emails())[0]
    local, _, domain = owner.partition("@")
    _profile("wk-test", now, f"{local}+sl-free@{domain}")                    # a test account
    _profile("wk-real", now)
    assert week() == before + 1
    assert week(True) == before_shown + 2


def test_overview_sends_the_weeks_and_claudes_spend(w, monkeypatch):
    monkeypatch.setattr(ai_spend, "view", lambda: {"month": "2026-10", "budget_spent_usd": 12.5, "budget_usd": 200.0, "tier": "haiku"})
    st = w["client"].get("/admin/overview?fresh=1", headers=A).json()["stats"]
    assert len(st["signups_weeks"]) == 8 and all({"week", "count"} == set(r) for r in st["signups_weeks"])
    assert st["signups_weeks"][-1]["count"] <= st["new_7d"] + st["signups_today"] + 7     # this week so far: a count, not a total
    assert st["ai_spend"] == {"month": "2026-10", "usd": 12.5, "budget_usd": 200.0, "tier": "haiku"}


def test_an_extra_figure_that_fails_leaves_the_rest_of_overview(w, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("meter unreadable")
    monkeypatch.setattr(ai_spend, "view", boom)
    monkeypatch.setattr(admin, "signups_by_week", boom)
    r = w["client"].get("/admin/overview?fresh=1", headers=A)
    assert r.status_code == 200
    st = r.json()["stats"]
    assert st["ai_spend"] is None and st["signups_weeks"] is None and st["users"] >= 1


def test_the_retired_engine_routes_answer_no_more(w):
    c = w["client"]
    assert c.get("/admin/theme-engine/compare?region=IN&q=Batteries", headers=A).status_code in (404, 405)
    assert c.put("/admin/theme-engine/auto", headers=A, json={"on": True, "n": 2}).status_code in (404, 405)
    assert c.put("/admin/company-engine/auto", headers=A, json={"on": True, "n": 2}).status_code in (404, 405)
    modes = c.get("/admin/company-engine/modes", headers=A).json()
    assert "auto" not in modes and "queue" not in modes and "auto" not in c.get("/admin/theme-engine/modes", headers=A).json()
    # what stays answers: one company's grades, and the roll-up (which took the comparison's reader of the kept engine model)
    assert c.get("/admin/company-engine/compare?symbol=ACME&region=IN", headers=A).status_code == 200
    assert c.get("/admin/theme-engine/rollup?region=IN&q=Nothing kept", headers=A).json()["state"] == "no_model"
