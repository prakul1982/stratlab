"""mail188: the company engine's two emails, sent through the lifecycle emails. The results-day note goes to people who watch or hold the
company, once per company per results filing, only while the note is "ok", fresh and the company is on v2; the weekly Portfolio X-ray goes
once a week to people with holdings, its checks part only for COMPANY_FLAGS_AUDIENCE. Both respect tips and reminders, their own one-click
link, Admin's switch, one tips email a day and the site's daily cap; a re-run never sends twice. Fixtures only: no real mail, no network."""
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from app import alerts, db, email_previews as P, engine_mail as E, lifecycle, mail_tokens, plans, results
from app.company_engine import changes
from app.newsletter import write
from tests import world as W
from tests.fake_db import headers

IST = plans.IST
SAT = datetime(2026, 12, 19, 10, 30, tzinfo=IST).astimezone(timezone.utc)     # Saturday 19 Dec, 10:30 India time
WED = datetime(2026, 12, 16, 10, 30, tzinfo=IST).astimezone(timezone.utc)
FILED = "2026-12-15"


def note(sym="TCS", name="Tata Consultancy Services", day=FILED, state="ok", flags=True):
    lines = [f"Sales: ₹65,799 cr in Sep 2026 (+3.7% on Jun 2026; +2.4% on Sep 2025)", f"{sym} net profit: ₹12,075 cr in Sep 2026"]
    if flags:
        lines.append(f"{changes.FLAG_LINE}: Share count and new shares issued stands out now")
    card = {"schema": changes.SCHEMA, "region": "IN", "symbol": sym, "name": name, "kind": "results_day", "date": day, "since": "2026-11-02",
            "filing": {"date": day, "title": "Financial results", "url": f"https://www.bseindia.com/{sym}.pdf"},
            "flags": {"new": [{"id": "dilution", "name": "Share count and new shares issued"}] if flags else [], "cleared": []},
            "counts": {"results": 1, "flags_new": 1 if flags else 0, "flags_cleared": 0, "total": 2 if flags else 1}}
    return {"schema": changes.NOTE_SCHEMA, "date": day, "state": state, "filing": card["filing"], "card": card, "lines": lines}


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(lifecycle, "BACKGROUND", False)
    lifecycle._seen_today.clear()
    E.Pass._nothing.clear()
    plans._promo.update(read_at=0.0, until=None)
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    yield world
    world["close"]()


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "email_ready", lambda: True)
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html=None, headers=None:
                        sent.append({"to": to, "subject": subject, "text": text, "html": html, "headers": headers}))
    return sent


def user(uid, email=None, plan="free", **fields):
    db.get_profile(uid, email or f"{uid}@example.com")
    return db.update_profile(uid, created_at="2026-09-01T00:00:00+00:00", plan=plan,
                             plan_status="active" if plan != "free" else None, **fields)


@pytest.fixture
def notes(monkeypatch):
    """Two companies with a published version: TCS on v2 with an ok note, INFY on v2 with no note, KCP off v2 with a note stored. The real
    changes.latest_note decides (served only on v2, the checks part by audience)."""
    stored = {("IN", "TCS"): {"notes": [note()]}, ("IN", "KCP"): {"notes": [note("KCP", "KCP Ltd")]}, ("IN", "INFY"): {"notes": []}}
    monkeypatch.setattr(changes, "stored", lambda r, s, store=None: stored.get((r, s)))
    monkeypatch.setattr(changes, "_served", lambda r, s: s in ("TCS", "INFY", "WIPRO"))
    monkeypatch.setattr(E, "_kept", lambda: ["IN:TCS", "IN:INFY", "IN:KCP", "IN:WIPRO"])
    who = {("IN", "TCS"): ["u-watch", "u-off", "u-tipsoff", "u-noresults"], ("IN", "INFY"): ["u-infy"],
           ("IN", "KCP"): ["u-kcp"], ("IN", "WIPRO"): ["u-watch"]}
    monkeypatch.setattr(E, "_trackers", lambda now: who)
    return stored


def mine(outbox, uid):
    return [m for m in outbox if m["to"] == f"{uid}@example.com"]


# ---------- who gets the results-day note ----------
def test_the_note_goes_once_to_the_people_tracking_the_company_and_to_nobody_else(w, outbox, notes):
    for u in ("u-watch", "u-off", "u-tipsoff", "u-noresults", "u-infy", "u-kcp", "u-none"):
        user(u)
    E.set_wants("u-off", "results_note", False)          # pressed "Turn off results-day notes"
    lifecycle.set_tips("u-tipsoff", False)               # tips and reminders off
    results.set_alerts("u-noresults", False)             # the results-day messages off
    assert lifecycle.sweep(WED) == 1
    assert [m["to"] for m in outbox] == ["u-watch@example.com"]
    m = outbox[0]
    assert m["subject"] == "Tata Consultancy Services results: what changed since the last deck"
    assert "Sales: ₹65,799 cr in Sep 2026" in m["text"] and "https://www.bseindia.com/TCS.pdf" in m["text"]
    # nobody without the company (u-none), no note (INFY), off v2 (KCP), unsubscribed, tips off or results messages off
    assert lifecycle.sweep(WED + timedelta(hours=1)) == 0
    assert lifecycle.sweep(WED + timedelta(days=1)) == 0, "once per company per results filing, also the next day"
    assert len(outbox) == 1
    assert f"results_note:IN:TCS:{FILED}" in lifecycle.sent("u-watch")


def test_the_unsubscribe_link_is_its_own_and_turns_off_only_these_notes(w, outbox, notes):
    user("u-watch")
    lifecycle.sweep(WED)
    m = outbox[0]
    link = re.search(r"Turn off results-day notes: (\S+)", m["text"]).group(1)
    token = link.split("t=", 1)[1]
    assert mail_tokens.read(token, "unsubscribe") == ("u-watch", "results_notes")
    assert m["headers"]["List-Unsubscribe"] == f"<{link}>" and "{unsubscribe_url}" not in m["html"]
    c = w["client"]
    page = c.get(f"/unsubscribe?t={token}")
    assert "the results-day notes on your stocks" in page.text and E.wants("u-watch", "results_note")      # asking changes nothing
    assert c.post(f"/unsubscribe?t={token}").status_code == 200
    assert not E.wants("u-watch", "results_note") and lifecycle.tips_on("u-watch") and E.wants("u-watch", "xray_weekly")
    lifecycle.set_tips("u-watch", True)                  # tips and reminders turned on in Settings: its emails are on again
    assert E.wants("u-watch", "results_note")


def test_a_note_waiting_or_stale_is_not_sent(w, outbox, notes):
    user("u-watch")
    notes[("IN", "TCS")] = {"notes": [note(state="waiting")]}
    assert lifecycle.sweep(WED) == 0
    notes[("IN", "TCS")] = {"notes": [note(day="2026-12-01")]}           # 15 days old
    assert lifecycle.sweep(WED + timedelta(hours=1)) == 0
    assert not outbox


def test_one_tips_email_a_day_and_the_sites_daily_cap(w, outbox, notes, monkeypatch):
    user("u-watch")
    db.set_setting(lifecycle.SENT + "u-watch", json.dumps({"inactive": (WED - timedelta(hours=3)).isoformat()}))
    assert lifecycle.sweep(WED) == 0, "a tips email went 3 hours ago"
    db.set_setting(lifecycle.SENT + "u-watch", json.dumps({"inactive": (WED - timedelta(days=2)).isoformat()}))
    db.set_setting(E.DAY, json.dumps({"2026-12-16": E.DAILY_MAX}))
    assert lifecycle.sweep(WED + timedelta(hours=1)) == 0, "the site's cap for today is used"
    db.set_setting(E.DAY, json.dumps({"2026-12-16": E.DAILY_MAX - 1}))
    monkeypatch.setattr(alerts, "brevo_quota", lambda fresh=False: {"left_today": E.RESERVE - 1})
    assert lifecycle.sweep(WED + timedelta(hours=2)) == 0, "Brevo's last sends of the day are kept for the rest"
    monkeypatch.setattr(alerts, "brevo_quota", lambda fresh=False: None)
    assert lifecycle.sweep(WED + timedelta(hours=3)) == 1
    assert db.json_value(db.get_setting(E.DAY), {}) == {"2026-12-16": E.DAILY_MAX}


def test_the_admin_switch_and_the_env_turn_a_kind_off_for_everyone(w, outbox, notes, monkeypatch):
    user("u-watch")
    assert E.switches() == {"results_note": True, "xray_weekly": True}, "on unless turned off"
    E.set_kind_on("results_note", False)
    assert lifecycle.sweep(WED) == 0
    assert not lifecycle.send_many(db.get_profile("u-watch"), "results_note", ["k"], {"notes": [{"key": "k", "note": note()}]}, WED)
    E.set_kind_on("results_note", True)
    from app.config import settings
    monkeypatch.setattr(settings, "LIFECYCLE_OFF", "results_note", raising=False)
    assert not E.kind_on("results_note") and E.kind_on("xray_weekly")
    assert lifecycle.sweep(WED + timedelta(hours=1)) == 0
    monkeypatch.setattr(settings, "LIFECYCLE_OFF", "", raising=False)
    assert lifecycle.sweep(WED + timedelta(hours=2)) == 1 and not lifecycle.sweep(WED + timedelta(hours=3))


def test_admin_lists_and_switches_the_engine_emails(w):
    c = w["client"]
    listed = c.get("/admin/lifecycle", headers=headers("admin-token")).json()["emails"]
    assert {e["kind"]: e.get("on") for e in listed if e["kind"] in E.KINDS} == {"results_note": True, "xray_weekly": True}
    r = c.post("/admin/lifecycle/xray_weekly/switch", json={"on": False}, headers=headers("admin-token"))
    assert r.json() == {"switches": {"results_note": True, "xray_weekly": False}}
    assert c.post("/admin/lifecycle/welcome/switch", json={"on": False}, headers=headers("admin-token")).status_code == 404
    assert c.post("/admin/lifecycle/xray_weekly/switch", json={"on": True}, headers=headers("pro-token")).status_code == 403


def test_several_companies_go_in_one_email_each_once(w, outbox, notes):
    user("u-watch")
    notes[("IN", "WIPRO")] = {"notes": [note("WIPRO", "Wipro Ltd", day="2026-12-16")]}
    assert lifecycle.sweep(WED) == 1 and len(outbox) == 1
    m = outbox[0]
    assert m["subject"] == "Results-day notes for 2 of your stocks"
    assert "TATA CONSULTANCY SERVICES (TCS)" in m["text"] and "WIPRO LTD (WIPRO)" in m["text"]
    rec = lifecycle.sent("u-watch")
    assert f"results_note:IN:TCS:{FILED}" in rec and "results_note:IN:WIPRO:2026-12-16" in rec
    assert lifecycle.sweep(WED + timedelta(days=1)) == 0


def test_a_failed_send_is_tried_again_and_never_doubles(w, notes, monkeypatch):
    user("u-watch")
    monkeypatch.setattr(alerts, "email_ready", lambda: True)
    calls = []

    def flaky(to, subject, text, html=None, headers=None):
        calls.append(subject)
        if len(calls) == 1:
            raise RuntimeError("mail service down")
    monkeypatch.setattr(alerts, "send_email", flaky)
    assert lifecycle.sweep(WED) == 0
    rec = lifecycle.sent("u-watch")
    assert f"results_note:IN:TCS:{FILED}" not in rec and rec[f"tries:results_note:IN:TCS:{FILED}"]["n"] == 1
    assert lifecycle.sweep(WED + timedelta(hours=1)) == 1 and lifecycle.sweep(WED + timedelta(hours=2)) == 0
    assert len(calls) == 2


def test_the_checks_part_of_a_note_follows_company_flags_audience(w, outbox, notes, monkeypatch):
    user("u-watch")
    user("u-p2", plan="pro")
    monkeypatch.setattr(E, "_trackers", lambda now: {("IN", "TCS"): ["u-watch", "u-p2"]})
    monkeypatch.setenv("COMPANY_FLAGS_AUDIENCE", "pro")
    lifecycle.sweep(WED)
    got = {m["to"]: m["text"] for m in outbox}
    assert changes.FLAG_LINE in got["u-p2@example.com"]
    assert changes.FLAG_LINE not in got["u-watch@example.com"], "a Free reader gets the note without the checks"


def test_holders_are_tracked_too():
    from app import holdings
    rows = [(holdings.KEY + "u-h", json.dumps({"items": [{"symbol": "TCS", "qty": 3, "avg": 10.0}]})),
            (holdings.KEY + "files:u-h", "[]")]
    import app.engine_mail as M
    orig_rows, orig_tr = M._holding_rows, results.trackers
    try:
        M._holding_rows = lambda: [r for r in rows if ":" not in r[0][len(holdings.KEY):]]
        results.trackers = lambda region=None, now=None: {("IN", "INFY"): ["u-w"]}
        assert M._trackers(WED) == {("IN", "INFY"): ["u-w"], ("IN", "TCS"): ["u-h"]}
    finally:
        M._holding_rows, results.trackers = orig_rows, orig_tr


# ---------- the weekly X-ray ----------
VIEW = {"usd_inr": 80.0, "rows": [{"symbol": "TCS", "market": "IN", "kind": "stock", "name": "Tata Consultancy", "value": 50000.0},
                                  {"symbol": "KCP", "market": "IN", "kind": "stock", "name": "KCP", "value": 10000.0}]}


@pytest.fixture
def xray_world(monkeypatch):
    from app import public_themes
    from app.company_engine import flagsets
    monkeypatch.setattr(E, "_kept", lambda: [])
    monkeypatch.setattr(E, "holders", lambda: {"u-h", "u-hpro"})
    monkeypatch.setattr(E, "_view", lambda profile: VIEW)
    monkeypatch.setattr(public_themes, "themes_of", lambda mk: {"TCS": [("/themes/in/it", "IT services", "Large")],
                                                                "KCP": [("/themes/in/cement", "Cement", "Larger")]})
    monkeypatch.setattr(flagsets, "stored", lambda r, s: {"built_at": "2026-12-10", "checks_run": 9, "positives": [], "flags": [
        {"id": "pledge", "name": "Promoter shares pledged", "stands_out": True, "period": "Sep 2026"}]} if s == "KCP" else None)
    monkeypatch.setattr(changes, "latest_card", lambda r, s, aud="": None)
    monkeypatch.setattr(changes, "latest_note", lambda r, s, aud="": None)


def test_the_weekly_xray_goes_on_saturday_once_to_people_with_holdings(w, outbox, xray_world, monkeypatch):
    user("u-h")
    user("u-none")
    assert lifecycle.sweep(WED) == 0, "not on a Wednesday"
    assert lifecycle.sweep(SAT) == 1
    assert [m["to"] for m in outbox] == ["u-h@example.com"]
    m = outbox[0]
    assert m["subject"].startswith("Your holdings this week") and "Where your stocks sit: 83.3% in IT services" in m["text"]
    assert "/holdings?tab=xray" in m["text"] and "Turn off the weekly X-ray email: " in m["text"]
    assert mail_tokens.read(m["headers"]["List-Unsubscribe"].split("t=", 1)[1].rstrip(">"), "unsubscribe") == ("u-h", "xray_weekly")
    assert lifecycle.sweep(SAT + timedelta(hours=1)) == 0 and lifecycle.sweep(SAT + timedelta(days=1)) == 0, "once a week"
    assert lifecycle.sweep(SAT + timedelta(days=7)) == 1, "and again the next week"
    assert not write.banned(outbox[0]["text"].split("--")[0])


def test_the_xray_checks_part_follows_company_flags_audience(w, outbox, xray_world, monkeypatch):
    user("u-h")
    user("u-hpro", plan="pro")
    monkeypatch.setenv("COMPANY_FLAGS_AUDIENCE", "pro")
    lifecycle.sweep(SAT)
    got = {m["to"]: m["text"] for m in outbox}
    assert "carry a check of the filings that stands out" in got["u-hpro@example.com"] and "Promoter shares pledged" in got["u-hpro@example.com"]
    assert "Promoter shares pledged" not in got["u-h@example.com"] and "check of the filings" not in got["u-h@example.com"]


def test_a_week_with_nothing_to_say_sends_nothing(w, outbox, xray_world, monkeypatch):
    user("u-h")
    monkeypatch.setattr(E, "_view", lambda profile: {"rows": [], "usd_inr": None})
    assert lifecycle.sweep(SAT) == 0 and not outbox
    assert not any(k.startswith("xray_weekly") for k in lifecycle.sent("u-h"))


def test_a_results_note_comes_before_the_weekly_xray_and_the_xray_waits_for_sunday(w, outbox, xray_world, notes, monkeypatch):
    user("u-h")
    sat_note = note(day="2026-12-18")
    notes[("IN", "TCS")] = {"notes": [sat_note]}
    monkeypatch.setattr(E, "_kept", lambda: ["IN:TCS"])
    monkeypatch.setattr(E, "_trackers", lambda now: {("IN", "TCS"): ["u-h"]})
    monkeypatch.setattr(E, "_note", lambda r, s, aud: sat_note if s == "TCS" else None)      # the X-ray's cards are left out here
    assert lifecycle.sweep(SAT) == 1 and outbox[0]["subject"].endswith("what changed since the last deck")
    assert lifecycle.sweep(SAT + timedelta(hours=2)) == 0, "one tips email a day"
    assert lifecycle.sweep(SAT + timedelta(days=1)) == 1 and outbox[1]["subject"].startswith("Your holdings this week")


# ---------- previews ----------
@pytest.mark.parametrize("kind", ["results_note", "xray_weekly"])
def test_the_previews_render_with_their_unsubscribe(w, kind):
    d = P.describe(f"lifecycle_{kind}", True)
    assert d["unsubscribe"] is True and not d["transactional"]
    assert "unsubscribe?t=preview" in d["html"] and "unsubscribe?t=preview" in d["text"] and "Not investment advice" in d["text"]
    assert not write.banned(d["text"].replace("Not investment advice", ""))
    c = w["client"]
    r = c.get(f"/admin/email-previews/lifecycle_{kind}", headers=headers("admin-token"))
    assert r.status_code == 200 and r.json()["subject"] == d["subject"]
    assert c.get(f"/admin/email-previews/lifecycle_{kind}", headers=headers("pro-token")).status_code == 403
    p = c.post(f"/admin/lifecycle/{kind}/preview", headers=headers("admin-token")).json()
    assert p["subject"] and "{unsubscribe_url}" not in p["html"]


def test_erasing_data_keeps_the_choice_to_have_these_off(w):
    from app import user_data
    user("u-x")
    E.set_wants("u-x", "xray_weekly", False)
    user_data._prefs("u-x")
    assert not E.wants("u-x", "xray_weekly") and E.wants("u-x", "results_note")
