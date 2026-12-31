"""Money calendar: the tax dates the law sets, holdings' results and corporate actions, other Money pages' dates
through optional hooks, the user's own events and their repeats, the private ICS feed (its format, amounts left
out unless asked, revoking and the rate limit), reminders and their plan gate, and deleting it all."""
import sys
import types
from datetime import date, datetime, timedelta, timezone

import pytest

from app import corp_actions, db, holdings, money_calendar as M, results
from app.config import settings
from tests import world

PRO, FREE = world.headers("pro-token"), world.headers("free-token")


@pytest.fixture
def w(monkeypatch):
    M._hits.clear()
    built = world.build(monkeypatch)
    yield built
    built["close"]()
    M._hits.clear()


@pytest.fixture
def paid(monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_x")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "secret")
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_BASIC", "plan_b")
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_PRO", "plan_p")


def days_of(evs, kind=None):
    return [e["date"] for e in evs if kind is None or e["kind"] == kind]


# ---------- tax dates ----------
def test_tax_dates_for_a_year_under_the_new_due_dates():
    evs = M.tax_dates(2025)                                          # FY 2025-26
    assert days_of(evs, "advance_tax") == ["2025-06-15", "2025-09-15", "2025-12-15", "2026-03-15"]
    assert [e["title"] for e in evs if e["kind"] == "advance_tax"][1] == "Advance tax, second instalment (45%)"
    assert days_of(evs, "tax_saving") == ["2026-03-31"] and "old regime" in evs[4]["title"]
    # ITR-1/2, business without audit, audit: the audit case as CBDT Circular 7/2026 extended it (DH-040), its report too
    assert days_of(evs, "itr") == ["2026-07-31", "2026-08-31", "2026-11-21"]
    assert days_of(evs, "audit_report") == ["2026-10-21"]
    assert days_of(evs, "itr_late") == ["2026-12-31"] and days_of(evs, "itr_revise") == ["2027-03-31"]


def test_an_instalment_names_its_own_day_never_today():
    # the owner's list, 29 Dec 2026: "paid by today" was read weeks before the day
    evs = [e for e in M.tax_dates(2026) if e["kind"] == "advance_tax"]
    assert len(evs) == 4
    for ev, by in zip(evs, ("15 June", "15 September", "15 December", "15 March")):
        assert f"paid by {by} (cumulative)" in ev["detail"] and "today" not in ev["detail"]


def test_tax_dates_before_the_finance_act_2026_changes():
    evs = M.tax_dates(2024)
    assert days_of(evs, "itr") == ["2025-09-16", "2025-12-10"]                       # as the CBDT extended them for AY 2025-26
    assert days_of(evs, "itr_late") == ["2025-12-31"] and "revised" in next(e for e in evs if e["kind"] == "itr_late")["title"]
    assert days_of(evs, "itr_revise") == []


def test_tax_dates_in_a_window_cover_every_year_it_touches():
    got = M.tax_between(date(2026, 6, 1), date(2027, 4, 30))
    assert "2026-06-15" in days_of(got) and "2027-03-15" in days_of(got)
    assert "2026-07-31" in days_of(got, "itr") and "2027-03-31" in days_of(got, "itr_revise")      # last year's return
    assert all("2026-06-01" <= d <= "2027-04-30" for d in days_of(got))


# ---------- the user's own events ----------
def test_repeats_fall_on_real_days():
    monthly = {"id": "a", "title": "EMI", "date": "2026-01-31", "repeat": "monthly"}
    assert [d.isoformat() for d in M.occurrences(monthly, date(2026, 2, 1), date(2026, 5, 31))] == \
        ["2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31"]
    yearly = {"id": "b", "title": "Policy", "date": "2024-02-29", "repeat": "yearly"}
    assert [d.isoformat() for d in M.occurrences(yearly, date(2024, 1, 1), date(2028, 12, 31))] == \
        ["2024-02-29", "2025-02-28", "2026-02-28", "2027-02-28", "2028-02-29"]
    once = {"id": "c", "title": "FD", "date": "2026-11-05", "repeat": "none"}
    assert M.occurrences(once, date(2026, 11, 6), date(2026, 12, 1)) == []
    assert M.occurrences({**monthly, "date": "2027-01-01"}, date(2026, 1, 1), date(2026, 12, 31)) == []      # starts later


def test_add_edit_delete_own_events(w):
    c = w["client"]
    r = c.post("/money/calendar/events", headers=PRO, json={"date": "2026-11-05", "title": "FD matures", "note": "Bank FD",
                                                            "amount": 250000, "repeat": "none"})
    assert r.status_code == 200, r.text
    own = r.json()["own"]
    assert [e["title"] for e in own] == ["FD matures"]
    eid = own[0]["id"]
    got = c.get("/money/calendar?start=2026-11-01&end=2026-11-30&cats=custom", headers=PRO).json()
    assert [(e["date"], e["title"], e["amount"]) for e in got["events"]] == [("2026-11-05", "FD matures", 250000)]
    r = c.put(f"/money/calendar/events/{eid}", headers=PRO, json={"date": "2026-11-10", "title": "  FD   matures ", "repeat": "yearly"})
    assert r.status_code == 200 and r.json()["own"][0]["title"] == "FD matures" and r.json()["own"][0]["repeat"] == "yearly"
    assert c.get("/money/calendar", headers=FREE).json()["own"] == []                       # each user's own
    assert c.put(f"/money/calendar/events/{eid}", headers=FREE, json={"date": "2026-11-10", "title": "x"}).status_code == 404
    assert c.delete(f"/money/calendar/events/{eid}", headers=PRO).json() == {"deleted": True}
    assert c.get("/money/calendar", headers=PRO).json()["own"] == []
    assert c.post("/money/calendar/events", headers=PRO, json={"date": "2026-02-30", "title": "x"}).status_code == 400
    assert c.post("/money/calendar/events", headers=PRO, json={"date": "2026-02-03", "title": ""}).status_code == 422
    assert c.get("/money/calendar?start=2026-01-01&end=2028-01-01", headers=PRO).status_code == 400            # too long
    assert c.get("/money/calendar?start=2026-02-01&end=2026-01-01", headers=PRO).status_code == 400
    assert c.get("/money/calendar").status_code == 401


# ---------- holdings, watchlist and other Money pages ----------
def seed(today: date):
    holdings.save("u-pro", [{"symbol": "ITC", "exchange": "NSE", "name": "ITC", "qty": 100, "avg": 400},
                            {"symbol": "SGBMAY29I-GB", "exchange": "NSE", "name": "SGB", "qty": 10, "avg": 4800, "kind": "sgb"}], "CSV")
    db.set_setting("watchlist:u-pro", '{"items": [{"region": "IN", "symbol": "TCS"}]}')
    ex = today + timedelta(days=10)
    div = corp_actions.row("IN", "ITC", corp_actions.parse_purpose("Annual General Meeting/Final Dividend - Rs 7.50 Per Share")[0],
                           ex, record=ex + timedelta(days=1), purpose="Annual General Meeting/Final Dividend - Rs 7.50 Per Share")
    split = corp_actions.row("IN", "TCS", corp_actions.parse_purpose("Bonus 1:1")[0], today + timedelta(days=20))
    other = corp_actions.row("IN", "INFY", corp_actions.parse_purpose("Bonus 1:1")[0], today + timedelta(days=20))
    corp_actions.save("IN", [div, split, other])
    results.save("IN", [results.row("IN", "ITC", today + timedelta(days=5), "Financial results"),
                        results.row("IN", "WIPRO", today + timedelta(days=5), "Financial results")])
    return ex


def test_holdings_and_watchlist_dates(w):
    today = M._today()
    ex = seed(today)
    got = w["client"].get(f"/money/calendar?start={today}&end={today + timedelta(days=60)}&cats=holdings", headers=PRO).json()
    titles = {e["title"]: e for e in got["events"]}
    assert "ITC: results" in titles and not any("WIPRO" in t or "INFY" in t for t in titles)   # only what's held or watched
    exd = titles["ITC: ex-date, Final dividend ₹7.50 a share"]
    assert exd["date"] == ex.isoformat() and exd["amount"] == 750                             # 100 shares × ₹7.50
    assert "ITC: record date, Final dividend ₹7.50 a share" in titles and "ITC: AGM record date" in titles
    assert titles["TCS: ex-date, 1:1 bonus"]["amount"] is None and "watchlist" in titles["TCS: ex-date, 1:1 bonus"]["detail"]
    wide = w["client"].get("/money/calendar?start=2029-04-01&end=2029-06-30&cats=holdings", headers=PRO).json()
    assert [e["title"] for e in wide["events"]] == ["SGBMAY29I-GB: gold bond matures this month"]


def test_other_money_pages_through_hooks(w, monkeypatch):
    today = M._today()
    assert M._hook("money_nothing_here", "upcoming_dates", "u") == []                          # a page that isn't there
    fake = types.ModuleType("app.money_networth")
    fake.upcoming_dates = lambda uid, days, frm=None: [
        {"date": (today + timedelta(days=3)).isoformat(), "title": "PPF matures", "amount": 512000.0, "kind": "maturity"},
        {"date": "not a date", "title": "bad"}, {"date": today.isoformat()}, "junk",
        {"date": (today + timedelta(days=4)).isoformat(), "title": "Premium", "amount": float("nan")}]
    broken = types.ModuleType("app.money_mf")
    broken.upcoming_dates = lambda uid, days, frm=None: 1 / 0                                           # a page that fails
    tax = types.ModuleType("app.money_advance_tax")
    jun = date(today.year + (1 if today.month > 6 else 0), 6, 15)
    tax.upcoming_dates = lambda uid, days, frm=None: [{"date": jun.isoformat(), "title": "Advance tax: ₹12,000 due", "amount": 12000, "kind": "advance_due"}]
    for name, mod in (("app.money_networth", fake), ("app.money_mf", broken), ("app.money_advance_tax", tax)):
        monkeypatch.setitem(sys.modules, name, mod)
    # only the pages that have the function are named; money_routes gives the user's own tax items (DH-040, DH-043)
    # (updated on purpose, f5: the earnings calls of the user's stocks come through a hook too, concalls.calendar_dates)
    assert M.HOOKS == [("money_networth", "upcoming_dates", "money"), ("money_routes", "calendar_dates", "tax"),
                       ("concalls", "calendar_dates", "holdings")]
    monkeypatch.setattr(M, "HOOKS", M.HOOKS + [("money_mf", "upcoming_dates", "money"), ("money_advance_tax", "upcoming_dates", "tax")])
    got = M.events("u-pro", today, today + timedelta(days=400))
    money = [(e["title"], e["amount"]) for e in got if e["cat"] == "money"]
    assert money == [("PPF matures", 512000.0), ("Premium", None)]
    on_jun = [e["title"] for e in got if e["date"] == jun.isoformat()]
    assert on_jun == ["Advance tax: ₹12,000 due"]                                             # the page's amount replaces the plain date


def test_a_window_before_today_lists_the_emis_premiums_and_maturities_already_past_in_it(w):
    import json
    import time_machine
    from app import money_networth as nw
    db.set_setting("networth:u-pro", json.dumps({"items": [
        {"id": "l", "kind": "loan", "name": "Home", "principal": 900000, "rate": 8.5, "tenure_months": 120, "start": "2026-04-05"},
        {"id": "p", "kind": "policy", "insurer": "Star", "policy_type": "health", "premium": 2000, "frequency": "monthly", "due": "2026-07-20"},
        {"id": "f", "kind": "fd", "name": "Bank FD", "principal": 100000, "rate": 7, "start": "2025-09-25", "maturity": "2026-09-25"}]}))
    frm, to = date(2026, 7, 1), date(2026, 11, 5)
    with time_machine.travel(datetime(2026, 10, 5, 5, 0, tzinfo=timezone.utc)):                  # Monday 5 October, IST
        assert [e["date"] for e in nw.upcoming_dates("u-pro", 31) if e["date"] < "2026-10-05"] == []      # from today, as it was
        got = nw.upcoming_dates("u-pro", 31, frm=frm)
        past = sorted((e["kind"], e["date"]) for e in got if e["date"] < "2026-10-05")
        assert past == [("emi", "2026-07-05"), ("emi", "2026-08-05"), ("emi", "2026-09-05"), ("fd_maturity", "2026-09-25"),
                        ("premium", "2026-07-20"), ("premium", "2026-08-20"), ("premium", "2026-09-20")]
        assert {(e["kind"], e["date"]) for e in nw.upcoming_dates("u-pro", 31)} <= {(e["kind"], e["date"]) for e in got}
        shown = [(e["title"], e["date"]) for e in M.events("u-pro", frm, to, {"money"})]               # the calendar passes the window start
        assert ("Home: EMI", "2026-07-05") in shown and ("Star: premium due", "2026-08-20") in shown and ("Bank FD matures", "2026-09-25") in shown
        assert ("Home: EMI", "2026-11-05") in shown


def test_the_since_day_of_a_saved_holdings_file_is_the_india_day():
    from app import corp_actions
    today = date(2026, 10, 14)
    assert corp_actions.saved_day("2026-10-13T20:30:00+00:00", today) == "2026-10-14"           # 02:00 IST on the 14th
    assert corp_actions.saved_day("2026-10-14T05:00:00+00:00", today) == "2026-10-14"
    assert corp_actions.saved_day("2026-10-13T18:29:59+00:00", today) == "2026-10-13"
    assert corp_actions.saved_day("2026-10-12", today) == "2026-10-12" and corp_actions.saved_day(None, today) == "2026-10-14"
    assert corp_actions.saved_day("garbage that is long", today) == "garbage th"


# ---------- the feed ----------
def test_ics_format_escaping_folding_and_amounts():
    evs = [M._ev(date(2026, 11, 5), "FD, matures; bank\\x", "custom", "custom", "Line one\nline two " + "long " * 40, amount=250000, ref="a"),
           M._ev(date(2026, 6, 15), "Advance tax, first instalment (15%)", "tax", "advance_tax")]
    ics = M.to_ics(evs, amounts=False, now=datetime(2026, 10, 4, tzinfo=timezone.utc))
    assert ics.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "\n" not in ics.replace("\r\n", "")
    lines = ics.split("\r\n")
    assert all(len(x.encode()) <= 75 for x in lines)
    unfolded = ics.replace("\r\n ", "")
    assert "SUMMARY:FD\\, matures\\; bank\\\\x" in unfolded and "DESCRIPTION:Line one\\nline two" in unfolded
    assert "DTSTART;VALUE=DATE:20261105" in unfolded and "DTEND;VALUE=DATE:20261106" in unfolded
    assert unfolded.count("BEGIN:VEVENT") == 2 and "DTSTAMP:20261004T000000Z" in unfolded
    assert "250" not in unfolded                                                              # no amounts unless asked
    assert "Amount: ₹2\\,50\\,000" in M.to_ics(evs, amounts=True).replace("\r\n ", "")
    again = M.to_ics(evs, amounts=False, now=datetime(2026, 10, 5, tzinfo=timezone.utc))
    uid = [x for x in lines if x.startswith("UID:")]
    assert uid == [x for x in again.split("\r\n") if x.startswith("UID:")]                    # stable, so apps update in place


def test_feed_link_amounts_and_revoke(w):
    c = w["client"]
    today = M._today()
    seed(today)
    c.post("/money/calendar/events", headers=PRO, json={"date": (today + timedelta(days=2)).isoformat(), "title": "Rent", "amount": 45000})
    assert c.get("/money/calendar", headers=PRO).json()["feed"] is None
    made = c.post("/money/calendar/feed", headers=PRO, json={"amounts": False}).json()
    path = made["path"]
    assert path.startswith("/money/calendar/feed/") and len(path.split("/")[-1]) > 40 and not made["amounts"]
    r = c.get(path)                                                                          # no sign-in: the token is the key
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    body = r.text.replace("\r\n ", "")
    assert "SUMMARY:Rent" in body and "SUMMARY:Advance tax" in body and "ITC: ex-date" in body
    assert "45,000" not in body and "Amount:" not in body
    assert c.put("/money/calendar/feed", headers=PRO, json={"amounts": True}).json()["path"] == path
    assert "Amount: ₹45\\,000" in c.get(path).text.replace("\r\n ", "")
    new = c.post("/money/calendar/feed", headers=PRO, json={"amounts": False}).json()["path"]      # a new link: the old one stops
    assert new != path and c.get(path).status_code == 404 and c.get(new).status_code == 200
    assert c.delete("/money/calendar/feed", headers=PRO).json() == {"deleted": True}
    assert c.get(new).status_code == 404 and c.get("/money/calendar", headers=PRO).json()["feed"] is None
    assert c.get("/money/calendar/feed/" + "a" * 43 + ".ics").status_code == 404                # a made-up token
    assert c.get("/money/calendar/feed/short.ics").status_code == 404
    assert c.put("/money/calendar/feed", headers=PRO, json={"amounts": True}).status_code == 404


def test_feed_is_rate_limited_per_link(w, monkeypatch):
    c = w["client"]
    monkeypatch.setattr(M, "FEED_RATE", (3, 3600))
    path = c.post("/money/calendar/feed", headers=PRO, json={}).json()["path"]
    assert [c.get(path).status_code for _ in range(4)] == [200, 200, 200, 429]


# ---------- reminders ----------
def test_reminders_are_basic_and_up(w, paid):
    c = w["client"]
    r = c.put("/money/calendar/reminders", headers=FREE, json={"on": True, "days": 3, "channel": "email", "cats": ["tax"]})
    assert r.status_code == 402 and "Basic" in r.json()["detail"]["message"]
    assert c.get("/money/calendar", headers=FREE).json()["reminders_allowed"] is False
    assert c.put("/money/calendar/reminders", headers=FREE, json={"on": False}).status_code == 200      # turning off is fine
    basic = c.put("/money/calendar/reminders", headers=world.headers("basic-token"),
                  json={"on": True, "days": 7, "channel": "push", "cats": ["tax", "holdings", "nope"]})
    assert basic.status_code == 200 and basic.json()["reminders"] == {"on": True, "days": 7, "channel": "push", "cats": ["tax", "holdings"]}
    assert c.put("/money/calendar/reminders", headers=PRO, json={"on": True, "days": 5}).status_code == 400


def test_reminders_go_out_once_a_day_for_the_chosen_categories(w, paid):
    sent = []
    send = lambda profile, channel, subject, text: sent.append((profile["id"], channel, subject, text)) or [channel]  # noqa: E731
    today = date(2026, 6, 12)                                                     # 3 days before the June instalment
    for uid, cats in (("u-basic", ["tax"]), ("u-free", ["tax"]), ("u-pro", ["custom"])):
        data = M.load(uid)
        data["reminders"] = M.clean_reminders({"on": True, "days": 3, "channel": "email", "cats": cats})
        M.save(uid, data)
    assert M.send_reminders(today, send) == 1                                     # free isn't on a plan with reminders; pro has no event that day
    uid, channel, subject, text = sent[0]
    assert (uid, channel) == ("u-basic", "email") and "Advance tax, first instalment" in text and "in 3 days" in text
    job = M.Job(send)
    at = datetime(2026, 6, 12, 3, 20, tzinfo=timezone.utc)                        # 08:50 India time
    assert job.tick(at - timedelta(hours=1)) == 0                                  # before 08:40
    assert job.tick(at) == 1 and job.tick(at + timedelta(minutes=5)) == 0          # once a day
    assert M.Job(send).tick(at + timedelta(minutes=10)) == 0                       # not again after a restart


def test_reminder_channels_are_only_the_ones_picked(monkeypatch):
    from app import alerts
    calls = []
    monkeypatch.setattr(alerts, "jobs_for", lambda p, s, t, url: [("push", lambda: calls.append("push")), ("telegram", lambda: calls.append("tg")),
                                                                  ("email", lambda: calls.append("email"))])
    assert M._send({"id": "u"}, "push", "s", "t") == ["push"] and calls == ["push"]
    assert M._send({"id": "u"}, "both", "s", "t") == ["push", "email"]


# ---------- privacy ----------
def test_delete_everything(w):
    c = w["client"]
    c.post("/money/calendar/events", headers=PRO, json={"date": "2026-11-05", "title": "FD"})
    path = c.post("/money/calendar/feed", headers=PRO, json={}).json()["path"]
    assert c.delete("/money/calendar", headers=PRO).json() == {"deleted": True}
    assert db.get_setting("moneycal:u-pro") is None and c.get(path).status_code == 404
    assert not [k for k, _ in db.all_settings_with_prefix(M.FEED_KEY)]


def test_a_reminder_run_killed_mid_way_resumes_with_the_readers_left(w, paid, monkeypatch):
    from types import SimpleNamespace
    from app import run_marks
    clock = [1000.0]
    monkeypatch.setattr(run_marks, "time", SimpleNamespace(time=lambda: clock[0]))
    for uid in ("u-basic", "u-pro"):
        data = M.load(uid)
        data["reminders"] = M.clean_reminders({"on": True, "days": 3, "channel": "email", "cats": ["tax"]})
        M.save(uid, data)
    sent, kill, real = [], [True], db.get_profile

    def profile(uid, *a, **k):
        if sent and kill[0]:
            kill[0] = False
            raise KeyboardInterrupt                                               # the deploy's SIGTERM, before the 2nd reader
        return real(uid, *a, **k)
    monkeypatch.setattr(db, "get_profile", profile)
    send = lambda p, channel, subject, text: sent.append(p["id"]) or [channel]    # noqa: E731
    at = datetime(2026, 6, 12, 3, 20, tzinfo=timezone.utc)
    with pytest.raises(KeyboardInterrupt):
        M.Job(send).tick(at)
    assert M.Job(send).tick(at) == 0 and len(sent) == 1                           # still beating: not resumed
    clock[0] += run_marks.STALE + 1
    assert M.Job(send).tick(at) == 1                                              # the reader the run never reached
    assert sorted(sent) == ["u-basic", "u-pro"]
    clock[0] += run_marks.STALE + 1
    assert M.Job(send).tick(at) == 0 and len(sent) == 2


def test_reminder_email_falls_back_to_the_sign_in_address(monkeypatch):
    from app import alerts
    got = []
    monkeypatch.setattr(alerts, "email_ready", lambda: True)
    monkeypatch.setattr(alerts, "email_confirmed", lambda p: True)
    monkeypatch.setattr(alerts, "alert_emails_on", lambda uid: True)             # (no database here: an unreadable setting now reads as off)
    monkeypatch.setattr(alerts, "send_message", lambda to, *a, **k: got.append(to))
    assert M._send({"id": "u", "email": "Me@Example.com"}, "email", "s", "t") == ["email"] and got == ["me@example.com"]
    assert M._send({"id": "u", "email": "Me@Example.com", "alert_email": "other@example.com"}, "email", "s", "t") == ["email"]
    assert got[-1] == "other@example.com"


def test_a_reminder_is_recorded_only_after_it_went(w, paid):
    data = M.load("u-basic")
    data["reminders"] = M.clean_reminders({"on": True, "days": 3, "channel": "email", "cats": ["tax"]})
    M.save("u-basic", data)

    class Run:
        seen = lambda self, uid: False  # noqa: E731
        recorded = []
        record = lambda self, uid: self.recorded.append(uid)  # noqa: E731
    run, today = Run(), date(2026, 6, 12)
    assert M.send_reminders(today, lambda *a: [], run) == 0 and run.recorded == []        # no usable channel: not marked
    assert M.send_reminders(today, lambda p, c, s, t: [c], run) == 1 and run.recorded == ["u-basic"]


def test_a_repeating_dates_note_ends_before_it_says_it_repeats():
    """"Second term Repeats every year." read as one sentence: the note is closed first, and one already closed is left alone."""
    from datetime import date

    from app import money_calendar as mc
    ev = lambda note: {"events": [{"id": "a", "title": "School fees", "date": "2026-11-20", "note": note, "repeat": "yearly", "amount": None}]}
    said = lambda note: mc.custom_events(ev(note), date(2026, 11, 1), date(2026, 12, 1))[0]["detail"]
    assert said("Second term") == "Second term. Repeats every year."
    assert said("Second term.") == "Second term. Repeats every year."
    assert said("") == "Repeats every year."


def test_the_feed_without_amounts_names_none_of_the_users_figures(monkeypatch):
    """(lane T, 31 Dec 2026) With "Include my amounts" off the private link still said "tax still unpaid: ₹5,09,610" in an event's title and the
    year's estimated tax in its words: the figure lives in the words, not in `amount`. Every tax item names them only when asked."""
    from app import money_routes as R
    monkeypatch.setattr(R, "_advance_year", lambda profile, fy, i: {
        "label": f"FY {fy}-{(fy + 1) % 100}", "tds_ask": None, "empty": False,
        "schedule": {"due": True, "net": 1026731, "threshold": 10000, "instalments": [{"n": 2, "status": "next", "date": "2026-12-15", "pct": .75,
                     "label": "15 Dec 2026", "to_pay": 750048, "required": 770048, "paid": 20000}]},
        "payable": {"total": 509610, "past_due": False, "due": "2026-11-21", "label": f"FY {fy}-{(fy + 1) % 100}"}})
    items = R._instalment_dates({}, 2026, {}) + R._unpaid_date({}, 2026, {}, date(2026, 10, 28))
    monkeypatch.setattr(M, "HOOKS", [("money_routes", "calendar_dates", "tax")])
    monkeypatch.setattr(M, "_hook", lambda *a, **k: items)
    evs = M.hook_events("u", date(2026, 10, 1), date(2027, 1, 1))
    assert len(evs) == 2
    bare, full = (M.to_ics(evs, amounts=a).replace("\r\n ", "") for a in (False, True))
    for figure in ("5\\,09\\,610", "7\\,50\\,048", "7\\,70\\,048", "20\\,000"):
        assert figure in full and figure not in bare, figure
    assert "SUMMARY:FY 2025-26 tax still unpaid\r\n" in bare and "SUMMARY:Advance tax\\, third instalment (75%): still due\r\n" in bare
    # under the threshold: the estimate itself is a figure too
    monkeypatch.setattr(R, "_advance_year", lambda *a: {"label": "FY 2026-27", "schedule": {"due": False, "net": 4321, "threshold": 10000,
                        "instalments": [{"n": 2, "status": "next", "date": "2026-12-15", "pct": .75, "label": "15 Dec 2026", "to_pay": 0, "required": 0, "paid": 0}]}})
    items[:] = R._instalment_dates({}, 2026, {})
    evs = M.hook_events("u", date(2026, 10, 1), date(2027, 1, 1))
    assert "4\\,321" in M.to_ics(evs, True) and "4\\,321" not in M.to_ics(evs, False)
