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


# ---------- Admin -> Library: a kind that is no longer used ----------
def _figures(n: int):
    from app import computed
    ix = {"entries": {}, "hits": 0, "misses": 0, "refreshes": 0, "by": {}}
    for i in range(n):
        hk = computed.hkey([i])
        db.set_setting(computed._row("engine:figures", hk), '{"value": 1}')
        ix["entries"][hk] = {"label": f"S{i}", "region": "IN", "size": 12, "at": 1_000_000 + i}
    db.set_setting(computed.INDEX + "engine:figures", __import__("json").dumps(ix))


def _rows_left() -> int:
    return len(db.all_settings_with_prefix("cres:engine:figures:"))


def test_the_library_names_the_kind_no_longer_used_and_the_engines_kinds(w):
    from app import computed
    assert "engine:figures" not in {s["kind"] for s in computed.stats()}              # nothing kept: nothing to say
    _figures(3)
    computed.put("engine:model", ["k"], {"x": 1}, label="batteries", region="IN")
    rows = {s["kind"]: s for s in w["client"].get("/admin/stored", headers=A).json()["stores"]}
    old = rows["engine:figures"]
    assert old["entries"] == 3 and old["retired"].startswith("No longer used") and "engine:" not in old["label"]
    assert rows["engine:model"]["retired"] is None and rows["engine:model"]["counted"] is False and "engine:" not in rows["engine:model"]["label"]
    assert rows["theme"]["retired"] is None and rows["theme"]["counted"] is True


def test_every_kind_the_app_keeps_has_a_plain_name():
    from app import computed
    from app.theme_engine import store
    named = {**computed.LABELS, **computed.ENGINE_LABELS, **computed.RETIRED}
    assert store.PUBLISH_KIND in named and store.NOT_KEPT <= set(computed.RETIRED)
    from app import theme_intro
    from app.company_engine.figures import ratings
    assert {theme_intro.KIND, ratings.LETTERS_KIND} <= set(named)


def test_remove_all_goes_in_batches_with_one_index_write_each(w, monkeypatch):
    from app import computed
    _figures(5)
    computed.put("engine:model", ["k"], {"x": 1})
    monkeypatch.setattr(computed, "REMOVE_BATCH", 2)
    writes, deletes = [], []
    upd, rm = db.update_setting, db.delete_settings
    monkeypatch.setattr(db, "update_setting", lambda k, fn, **kw: writes.append(k) or upd(k, fn, **kw))
    monkeypatch.setattr(db, "delete_settings", lambda ks: deletes.append(len(ks)) or rm(ks))
    got = [w["client"].post("/admin/stored/remove-kind", json={"kind": "engine:figures"}, headers=A).json() for _ in range(4)]
    assert got == [{"removed": 2, "left": 3}, {"removed": 2, "left": 1}, {"removed": 1, "left": 0}, {"removed": 0, "left": 0}]
    assert deletes == [2, 2, 1] and [k for k in writes if k.endswith("engine:figures")] == ["cres:idx:engine:figures"] * 3
    assert _rows_left() == 0 and computed.index("engine:figures")["entries"] == {}
    assert computed.get("engine:model", ["k"])["value"] == {"x": 1}                      # nothing else is touched


def test_a_kind_in_use_cannot_be_removed_whole_and_a_failed_batch_says_so(w, monkeypatch):
    from app import computed
    _figures(2)
    for kind in ("theme", "engine:model", "engine:publish", "nothing"):
        assert w["client"].post("/admin/stored/remove-kind", json={"kind": kind}, headers=A).status_code == 400
    assert w["client"].post("/admin/stored/remove-kind", json={"kind": "engine:figures"}, headers=headers("user-token")).status_code in (401, 403, 404)

    def down(keys):
        raise RuntimeError("down")
    monkeypatch.setattr(db, "delete_settings", down)
    r = w["client"].post("/admin/stored/remove-kind", json={"kind": "engine:figures"}, headers=A)
    assert r.status_code == 503 and "press Remove all again" in r.text
    assert len(computed.index("engine:figures")["entries"]) == 2                         # still listed, so it can be tried again


# ---------- Admin -> Data and jobs: the holidays by year ----------
def test_holidays_by_year_say_how_many_and_none_for_a_year_not_out(monkeypatch):
    from datetime import date

    from app.data import calendar as C
    listed = ["2026-01-26", "2026-03-03", "2026-12-25"]
    monkeypatch.setattr(C, "auto_status", lambda market="IN": {"days": listed})
    C._holiday_cache.clear()
    this, nxt = C.years(date(2026, 12, 23))
    assert this["year"] == 2026 and this["shares"] >= 3 and this["currency"] >= this["shares"] and this["listed"] and not this["circular"]
    # 2027 from the exchange's circulars (hol207), before its own list has it: ten weekday holidays, the currency segment's four more
    assert (nxt["year"], nxt["shares"], nxt["currency"], nxt["listed"], nxt["circular"]) == (2027, 10, 14, False, True)
    monkeypatch.setattr(C, "CIRCULARS", {})
    monkeypatch.setattr(C, "covered_until", lambda m: date(2026, 12, 31))
    C._holiday_cache.clear()
    assert C.years(date(2026, 12, 23))[1] == {"year": 2027, "shares": None, "currency": None, "listed": False, "circular": False}
    C._holiday_cache.clear()


# ---------- Admin -> Decks and engines: the last background build ----------
def test_a_themes_row_says_what_its_last_background_build_took(monkeypatch):
    from app.theme_engine import serve, switch
    monkeypatch.setattr(serve, "_last", {})
    assert switch.row("IN:batteries", {}, {}, {}, {})["last_build"] is None
    serve._note("IN", "batteries", "built", "built in 94s (companies 61s, model 20s): model sha256:abc, graded B (88): passed; streak 2", 5.0)
    assert switch.row("IN:batteries", {}, {}, {}, {})["last_build"]["line"].startswith("built in 94s (companies 61s")


def test_decks_this_month_are_counted_by_kind_and_only_this_month(w):
    c = w["client"]
    before = c.get("/admin/decks", headers=A).json()
    for kind in ("deck", "deck:theme:IN:india-defence", "deck:IN:TCS", "deck:US:AAPL", "deck:compare:IN:INFY+TCS", "deckhand"):
        db.add_usage("u-free", kind)
    db.sb().table("usage_events").insert({"user_id": "u-free", "kind": "deck:IN:OLD", "created_at": "2020-01-01T00:00:00+00:00"}).execute()
    got = c.get("/admin/decks", headers=A).json()
    assert {k: got[k] - before[k] for k in ("theme", "company", "compare")} == {"theme": 1, "company": 2, "compare": 1}
    assert c.get("/admin/decks", headers=headers("user-token")).status_code in (401, 403, 404)
