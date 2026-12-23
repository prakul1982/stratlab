"""feat207cal: the tax dates as a calendar (the rule for which dates, the .ics file, the Google links, the public routes) and the exit
survey ("What stopped you?": after a cancel, after a delete with its ticket, on leaving Plans; stored cleaned, limited, shown in Admin)."""
import re
from datetime import date, datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from app import exit_survey as ES, tax_calendar as TC, tax_due
from tests import world

FREE = world.headers("free-token")
BASIC = world.headers("basic-token")
ADMIN = world.headers("admin-token")


# ---------- which dates ----------
def dates(today):
    return [(e["kind"], e["date"].isoformat()) for e in TC.events(today)]


def test_the_next_four_instalments_and_the_return_in_date_order_after_15_december():
    # 23 Dec 2026: 15 Mar 2027 is next, then the next year's three; the FY 2026-27 return (31 Jul 2027) sits between June and September
    assert dates(date(2026, 12, 23)) == [("advance", "2027-03-15"), ("advance", "2027-06-15"), ("itr", "2027-07-31"),
                                         ("advance", "2027-09-15"), ("advance", "2027-12-15")]


def test_a_due_date_still_counts_on_its_own_day_and_drops_off_the_day_after():
    assert dates(date(2026, 12, 15))[0] == ("advance", "2026-12-15")
    assert dates(date(2026, 12, 16))[0] == ("advance", "2027-03-15")


def test_year_rollover_in_january_to_march_keeps_the_year_befores_march_instalment():
    got = dates(date(2027, 1, 2))
    assert got[0] == ("advance", "2027-03-15")
    assert [d for k, d in got if k == "advance"] == ["2027-03-15", "2027-06-15", "2027-09-15", "2027-12-15"]
    # FY of each: March 2027 is FY 2026-27's last, June 2027 FY 2027-28's first
    evs = TC.events(date(2027, 1, 2))
    assert evs[0]["fy"] == 2026 and "4th instalment, FY 2026-27" in evs[0]["title"]
    assert evs[1]["fy"] == 2027 and "1st instalment, FY 2027-28" in evs[1]["title"]


def test_15_march_comes_before_31_july_and_the_return_is_the_year_just_ended():
    got = dates(date(2027, 3, 1))
    assert got[:3] == [("advance", "2027-03-15"), ("advance", "2027-06-15"), ("itr", "2027-07-31")]
    assert TC.events(date(2027, 3, 1))[2]["fy"] == 2026


def test_after_31_july_the_return_moves_to_next_year_and_on_the_day_it_stays():
    assert ("itr", "2027-07-31") in dates(date(2027, 7, 31))
    assert ("itr", "2028-07-31") in dates(date(2027, 8, 1))
    assert len(dates(date(2027, 8, 1))) == 5


def test_an_extended_return_date_is_the_one_shown(monkeypatch):
    # FY 2024-25's return was extended to 16 Sep 2025 (tax_due's table): on 1 Aug 2025 that date is still ahead
    got = TC.events(date(2025, 8, 1))
    itr = next(e for e in got if e["kind"] == "itr")
    assert itr["date"] == date(2025, 9, 16) and itr["fy"] == 2024
    assert "extended from 31 July by CBDT Circulars 6/2025 and 12/2025" in itr["detail"]
    # and a new extension in the table moves it, with nothing else to change
    monkeypatch.setitem(tax_due.EXTENSIONS, 2026, {"no_business": (date(2027, 8, 31), "a test circular")})
    itr = next(e for e in TC.events(date(2027, 1, 2)) if e["kind"] == "itr")
    assert itr["date"] == date(2027, 8, 31) and "a test circular" in itr["detail"]


def test_every_day_of_two_years_gives_four_instalments_and_one_return_none_passed():
    d = date(2026, 1, 1)
    while d < date(2028, 1, 1):
        evs = TC.events(d)
        assert [e["kind"] for e in evs].count("advance") == 4 and [e["kind"] for e in evs].count("itr") == 1
        assert all(e["date"] >= d for e in evs) and [e["date"] for e in evs] == sorted(e["date"] for e in evs)
        assert all(e["date"].day == 15 and e["date"].month in (3, 6, 9, 12) for e in evs if e["kind"] == "advance")
        d = date.fromordinal(d.toordinal() + 1)


def test_today_is_india_time():
    # 18:31 UTC on 15 Dec is 00:01 on 16 Dec in India: 15 Dec has passed there
    assert TC.today_ist(datetime(2026, 12, 15, 18, 31, tzinfo=timezone.utc)) == date(2026, 12, 16)
    assert TC.today_ist(datetime(2026, 12, 15, 18, 29, tzinfo=timezone.utc)) == date(2026, 12, 15)


# ---------- the file ----------
def unfold(text):
    return text.replace("\r\n ", "")


def test_the_ics_file_is_a_valid_calendar_with_all_day_events_alarms_and_stable_ids():
    now = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
    text = TC.to_ics(TC.events(date(2026, 12, 23)), now)
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    lines = unfold(text).split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR"
    for need in ("VERSION:2.0", "PRODID:-//StratLab//Tax dates//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-TIMEZONE:Asia/Kolkata", "TZID:Asia/Kolkata"):
        assert need in lines
    assert lines.count("BEGIN:VEVENT") == 5 == lines.count("END:VEVENT") == lines.count("BEGIN:VALARM") == lines.count("END:VALARM")
    assert lines.count("TRIGGER:-P2DT15H") == 5 and lines.count("ACTION:DISPLAY") == 5
    assert lines.count("DTSTAMP:20261223T060000Z") == 5
    assert "DTSTART;VALUE=DATE:20270315" in lines and "DTEND;VALUE=DATE:20270316" in lines
    assert "DTSTART;VALUE=DATE:20270731" in lines and "DTEND;VALUE=DATE:20270801" in lines
    uids = [l for l in lines if l.startswith("UID:")]
    assert uids == ["UID:advance-tax-2027-03-15@stratlab.studio", "UID:advance-tax-2027-06-15@stratlab.studio", "UID:itr-due-fy2026@stratlab.studio",
                    "UID:advance-tax-2027-09-15@stratlab.studio", "UID:advance-tax-2027-12-15@stratlab.studio"]
    # the same dates on another day keep their ids (an import updates them)
    again = unfold(TC.to_ics(TC.events(date(2027, 1, 5)), now))
    assert "UID:advance-tax-2027-06-15@stratlab.studio" in again and "UID:itr-due-fy2026@stratlab.studio" in again
    # each links back to the calculator; commas and semicolons in text are escaped; no buy/sell words
    assert lines.count("URL:https://stratlab.studio/tax/advance-tax?utm_source=calendar&utm_medium=ics&utm_campaign=advance") == 4
    summary = next(l for l in lines if l.startswith("SUMMARY:Advance tax due: 4th"))
    assert summary == r"SUMMARY:Advance tax due: 4th instalment\, FY 2026-27"
    assert not re.search(r"\b(buy|sell)\b", text, re.I)


def test_google_links_are_one_all_day_date_each_in_india_time():
    e = TC.events(date(2026, 12, 23))[0]
    q = parse_qs(urlparse(TC.google_link(e)).query)
    assert urlparse(TC.google_link(e)).netloc == "calendar.google.com"
    assert q["action"] == ["TEMPLATE"] and q["dates"] == ["20270315/20270316"] and q["ctz"] == ["Asia/Kolkata"]
    assert q["text"] == ["Advance tax due: 4th instalment, FY 2026-27"]
    assert "https://stratlab.studio/tax/advance-tax?utm_source=calendar&utm_medium=google&utm_campaign=advance" in q["details"][0]


# ---------- the routes ----------
@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    ES._day.update(day="", n=0)
    ES._used.clear()
    yield built
    built["close"]()


def test_public_routes_need_no_account_and_are_cacheable(w):
    c = w["client"]
    r = c.get("/public/tax-calendar")
    assert r.status_code == 200 and r.headers["cache-control"].startswith("public, max-age=")
    body = r.json()
    assert len(body["events"]) == 5 and body["ics"] == "/public/tax-calendar.ics" and body["remind_days"] == 3
    assert [e["kind"] for e in body["events"]].count("itr") == 1
    assert all(e["google"].startswith("https://calendar.google.com/calendar/render?") for e in body["events"])
    f = c.get("/public/tax-calendar.ics")
    assert f.status_code == 200 and f.headers["content-type"].startswith("text/calendar")
    assert 'attachment; filename="stratlab-tax-dates.ics"' == f.headers["content-disposition"]
    assert f.headers["cache-control"].startswith("public, max-age=") and f.text.startswith("BEGIN:VCALENDAR\r\n")
    # the file and the list name the same dates
    starts = re.findall(r"DTSTART;VALUE=DATE:(\d{8})", f.text)
    assert starts == [e["date"].replace("-", "") for e in body["events"]]


def test_cache_lasts_at_most_an_hour_and_ends_by_midnight_in_india():
    assert TC.seconds_to_midnight(datetime(2026, 12, 23, 18, 20, tzinfo=timezone.utc)) == 600      # 23:50 IST
    assert TC.seconds_to_midnight(datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)) == 3600


# ---------- the exit survey ----------
def rows(w):
    return w["db"].tables.get("exit_survey", [])


def test_a_signed_in_answer_is_kept_cleaned_with_the_account_id_only(w):
    c = w["client"]
    r = c.post("/me/exit-survey", headers=BASIC, json={"reason": "feature", "where": "cancel",
                                                       "text": "Options\x00 chain for me@mail.com, call +91 98765 43210 https://x.y/z " + "a" * 400})
    assert r.status_code == 200 and r.json() == {"ok": True, "kept": True}
    [row] = rows(w)
    assert row["user_id"] == "u-basic" and row["where_asked"] == "cancel" and row["reason"] == "feature" and row["plan"] == "basic"
    assert row["detail"].startswith("Options chain for [email], call [number] [link] a") and len(row["detail"]) == ES.TEXT_MAX
    assert "@" not in row["detail"] and "\x00" not in row["detail"] and row["internal"] is False
    assert set(row) <= {"id", "user_id", "where_asked", "reason", "detail", "plan", "internal", "created_at"}


def test_words_are_kept_only_for_missing_a_feature_and_other(w):
    c = w["client"]
    c.post("/me/exit-survey", headers=FREE, json={"reason": "price", "where": "plans", "text": "should be dropped"})
    assert rows(w)[0]["detail"] is None and rows(w)[0]["plan"] == "free"
    c.post("/me/exit-survey", headers=FREE, json={"reason": "other", "where": "plans", "text": "  just   looking \n around "})
    assert rows(w)[1]["detail"] == "just looking around"


def test_bad_answers_are_refused_and_a_visitor_cannot_answer(w):
    c = w["client"]
    assert c.post("/me/exit-survey", json={"reason": "price", "where": "plans"}).status_code == 401
    assert c.post("/me/exit-survey", headers=FREE, json={"reason": "angry", "where": "plans"}).status_code == 422
    assert c.post("/me/exit-survey", headers=FREE, json={"reason": "price", "where": "delete"}).status_code == 422
    assert rows(w) == []


def test_answers_are_limited_per_account_and_for_the_site(w, monkeypatch):
    c = w["client"]
    for _ in range(ES.ACCOUNT_HOUR):
        assert c.post("/me/exit-survey", headers=FREE, json={"reason": "price", "where": "plans"}).status_code == 200
    assert c.post("/me/exit-survey", headers=FREE, json={"reason": "price", "where": "plans"}).status_code == 429
    monkeypatch.setattr(ES, "MAX_PER_DAY", ES._day["n"])
    assert c.post("/me/exit-survey", headers=BASIC, json={"reason": "price", "where": "cancel"}).status_code == 429
    assert len(rows(w)) == ES.ACCOUNT_HOUR


def test_stratlab_own_accounts_are_kept_apart_and_left_out_of_the_counts(w):
    c = w["client"]
    c.post("/me/exit-survey", headers=ADMIN, json={"reason": "trust", "where": "plans"})
    c.post("/me/exit-survey", headers=FREE, json={"reason": "trust", "where": "plans"})
    assert [r["internal"] for r in rows(w)] == [True, False]
    rep = c.get("/admin/exit-survey", headers=ADMIN).json()
    assert rep["total"] == 1 and rep["own_left_out"] == 1 and rep["totals"]["trust"] == 1


def test_after_a_delete_the_ticket_takes_one_answer_without_the_account(w):
    c = w["client"]
    h = world.headers("cal207-0")
    gone = c.post("/me/delete-account", headers=h, json={"confirm": "cal2070@example.com"})
    assert gone.status_code == 200 and gone.json()["closed"] is True
    ticket = gone.json()["survey"]
    assert ticket
    assert c.post("/me/exit-survey", headers=h, json={"reason": "price", "where": "cancel"}).status_code == 401      # the account is gone
    r = c.post("/public/exit-survey", json={"ticket": ticket, "reason": "trust", "text": "ignored for this reason"})
    assert r.status_code == 200
    [row] = rows(w)
    assert row["user_id"] is None and row["where_asked"] == "delete" and row["reason"] == "trust" and row["detail"] is None
    assert c.post("/public/exit-survey", json={"ticket": ticket, "reason": "price"}).status_code == 409        # once
    assert c.post("/public/exit-survey", json={"ticket": ticket[:-3] + "abc", "reason": "price"}).status_code == 400
    assert len(rows(w)) == 1


def test_a_ticket_expires_after_an_hour(w, monkeypatch):
    import time as _t
    from types import SimpleNamespace
    from app import mail_tokens
    with monkeypatch.context() as m:              # a ticket made an hour and a second ago
        m.setattr(mail_tokens, "time", SimpleNamespace(time=lambda: _t.time() - 3601))
        t = ES.ticket_for("u-x")
    assert w["client"].post("/public/exit-survey", json={"ticket": t, "reason": "price"}).status_code == 400


def test_deleting_data_or_the_account_removes_the_id_from_earlier_answers_and_export_has_them(w):
    c = w["client"]
    h = world.headers("cal207-1")
    c.post("/me/exit-survey", headers=h, json={"reason": "feature", "where": "plans", "text": "F&O screener"})
    mine = c.get("/me/export", headers=h).json()["exit_survey"]
    assert mine == [{"at": mine[0]["at"], "where": "plans", "reason": "Missing a feature", "words": "F&O screener"}]
    out = c.post("/me/delete-data", headers=h, json={"confirm": "cal2071@example.com"}).json()
    assert "exit_survey" in [d["key"] for d in out["done"]]
    assert rows(w)[0]["user_id"] is None and rows(w)[0]["detail"] == "F&O screener"


def test_admin_sees_counts_by_reason_by_week_and_the_recent_words(w):
    c = w["client"]
    w["db"].tables["exit_survey"] = [
        {"id": "a", "user_id": None, "where_asked": "delete", "reason": "price", "detail": None, "plan": "free", "internal": False,
         "created_at": datetime.now(timezone.utc).isoformat()},
        {"id": "b", "user_id": "u1", "where_asked": "plans", "reason": "feature", "detail": "Mutual fund overlap", "plan": "free", "internal": False,
         "created_at": datetime.now(timezone.utc).isoformat()},
        {"id": "c", "user_id": "u2", "where_asked": "cancel", "reason": "price", "detail": None, "plan": "pro", "internal": False,
         "created_at": "2020-01-01T00:00:00+00:00"},                  # older than the 12 weeks: not counted
    ]
    assert c.get("/admin/exit-survey", headers=FREE).status_code == 403
    rep = c.get("/admin/exit-survey", headers=ADMIN).json()
    assert len(rep["weeks"]) == ES.WEEKS and rep["weeks"][0]["counts"] == {"price": 1, "feature": 1, "trust": 0, "exploring": 0, "other": 0}
    assert rep["total"] == 2 and rep["by_where"]["delete"]["price"] == 1 and rep["by_where"]["plans"]["feature"] == 1
    assert rep["recent"] == [{"at": rep["recent"][0]["at"], "where": "plans", "reason": "feature", "plan": "free", "text": "Mutual fund overlap"}]
    assert "user_id" not in str(rep) and "u1" not in str(rep)


def test_week_of_is_the_monday_in_india():
    assert ES.week_of("2026-12-20T19:00:00+00:00") == "2026-12-21"        # 00:30 IST on Monday 21 Dec
    assert ES.week_of("2026-12-27T10:00:00Z") == "2026-12-21"
