"""follow211, part A: a company followed by email. Opt-in only, one email a morning at most, each event once, one-click stops for one company
and for all, each plan's number, Admin's switch and cap, the mail service's own limit, and what a mail may say. No real mail, no network."""
import json
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from app import alerts, corp_actions, db, deals, engine_mail as E, follow_mail as F, lifecycle, mail_tokens, plans, redflags, results, shareholders
from app.company_engine import changes
from app.plans import IST, PLANS
from tests import world as W
from tests.fake_db import headers

D = date(2026, 12, 16)                                                       # a Wednesday


def at(day: date = D, hour: int = 8) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 5, tzinfo=IST).astimezone(timezone.utc)


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(lifecycle, "BACKGROUND", False)
    F._nothing.clear()
    plans._promo.update(read_at=0.0, until=None)
    yield world
    world["close"]()


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "email_ready", lambda: True)
    monkeypatch.setattr(alerts, "brevo_quota", lambda fresh=False: None)
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html=None, headers=None:
                        sent.append({"to": to, "subject": subject, "text": text, "html": html, "headers": headers}))
    return sent


@pytest.fixture
def feed(monkeypatch):
    """What the app has stored, by company: each part of events() answers from here."""
    data = {"results": {}, "actions": {}, "deals": {}, "ratings": [], "card": {}, "facts": {}, "note": {}, "shp": {}}
    monkeypatch.setattr(results, "load", lambda r: {"rows": data["results"].get(r, [])})
    monkeypatch.setattr(corp_actions, "load_cached", lambda r: {"rows": data["actions"].get(r, [])})
    monkeypatch.setattr(deals, "recent_for", lambda s, since, today=None: [d for d in data["deals"].get(s, []) if d["filed"] >= since])
    monkeypatch.setattr(redflags.flags, "between", lambda r, a, b: [x for x in data["ratings"] if a.isoformat() <= x["at"][:10] <= b.isoformat()])
    monkeypatch.setattr(redflags.holds, "between", lambda r, a, b: [])
    monkeypatch.setattr(shareholders, "company", lambda s: {"q": data["shp"].get(s, {})})
    monkeypatch.setattr(F, "_card", lambda r, s: data["card"].get(s, (None, "")))
    monkeypatch.setattr(F, "_facts", lambda r, s: data["facts"].get(s))
    monkeypatch.setattr(E, "_note", lambda r, s, aud: data["note"].get(s))
    return data


def user(uid, plan="free"):
    db.get_profile(uid, f"{uid}@example.com")
    return db.update_profile(uid, created_at="2026-09-01T00:00:00+00:00", plan=plan, plan_status="active" if plan != "free" else None)


def facts(now=65799, ago=64259, q="Sep 2026", qa="Sep 2025"):
    return {"region": "IN", "unit": "₹ crore", "quarters": [{"quarter": qa, "sales": ago, "profit": 11909}, {"quarter": "Jun 2026", "sales": 63437, "profit": 11000},
                                                            {"quarter": q, "sales": now, "profit": 12075}]}


def filed(sym="TCS", day=D, numbers=()):
    return {"region": "IN", "symbol": sym, "date": day.isoformat(), "purpose": "Financial results",
            "out": {"at": f"{day.isoformat()} 16:10", "title": "Financial results", "url": f"https://www.bseindia.com/{sym}.pdf", "numbers": list(numbers)}}


def dividend(sym="TCS", ex=D + timedelta(days=9)):
    return corp_actions.row("IN", sym, {"kind": "dividend", "label": "Interim dividend", "text": "Interim dividend ₹11 a share"}, ex, record=ex)


def deal(i=1, sym="TCS", rel="promoter", day=D, **more):
    return {"id": f"d{i}", "kind": "insider", "label": "Insider trade", "symbol": sym, "date": day.isoformat(), "filed": day.isoformat(), "who": f"A Holdings {i}",
            "relation": rel, "side": "bought", "mode": "market", "qty": 1000, "price": 100, "value": 100000, "pct_after": None, "url": "https://www.nseindia.com/x", **more}


# ---------- opt-in ----------
def test_nobody_is_followed_for_them_and_a_watchlist_is_not_a_follow(w, outbox, feed):
    c = w["client"]
    c.put("/watchlist", headers=headers("free-token"), json={"items": [{"region": "IN", "symbol": "TCS", "name": "TCS"}]})
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    assert F.run(at(D + timedelta(days=1))) == 0 and outbox == []
    got = c.get("/me/follows", headers=headers("free-token")).json()
    assert got["items"] == [] and got["limits"] == {"free": 3, "basic": 25, "pro": 100} and got["available"] is True


def test_a_follow_is_made_by_the_person_for_a_company_with_a_page_under_its_stored_name(w, outbox, feed):
    c, h = w["client"], headers("free-token")
    got = c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "TCS", "name": "<b>mine</b>"}).json()
    assert [(i["symbol"], i["mailed"]) for i in got["items"]] == [("TCS", True)] and "<b>" not in got["items"][0]["name"]
    assert c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "NOPESYMBOL"}).status_code == 404
    assert c.post("/me/follows", headers=h, json={"region": "XX", "symbol": "TCS"}).status_code == 400
    assert c.post("/me/follows", json={"region": "IN", "symbol": "TCS"}).status_code == 401
    again = c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "TCS"}).json()
    assert again["used"] == 1                                              # following twice is one follow
    assert c.delete("/me/follows/IN/TCS", headers=h).json()["items"] == []
    F.set_conf(on=False)
    assert c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "TCS"}).status_code == 503       # not offered while nothing would be sent


# ---------- each plan's number ----------
def test_each_plan_follows_its_own_number_and_a_plan_that_ended_mails_the_first_ones(w, outbox, feed):
    p = user("u-f")
    for s in ("AAA", "BBB", "CCC"):
        F.follow(p, "IN", s, s, at())
    with pytest.raises(F.FollowError) as e:
        F.follow(p, "IN", "DDD", "DDD", at())
    assert e.value.limit and "3 companies" in str(e.value) and "Basic follows up to 25" in str(e.value)
    b = user("u-b", "basic")
    for i in range(5):
        F.follow(b, "IN", f"S{i}", f"S{i}", at())
    b = user("u-b", "free")
    assert [i["mailed"] for i in F.view(b)["items"]] == [True, True, True, False, False]
    feed["results"]["IN"] = [filed(f"S{i}") for i in range(5)]
    feed["facts"].update({f"S{i}": facts() for i in range(5)})
    assert F.run(at(D + timedelta(days=1))) == 1
    text = outbox[0]["text"]
    # its names are read outside its links: the unsubscribe link's random letters can hold "S3" (Release 229's first run)
    assert "S2.pdf" in text and "S3.pdf" not in text and "S3" not in re.sub(r"https?://\S+", "", text)
    assert [PLANS[x]["follows"] for x in ("free", "basic", "pro")] == [3, 25, 100]


def test_the_route_answers_the_limit_as_the_other_plan_limits(w, outbox, feed, monkeypatch):
    monkeypatch.setitem(PLANS["free"], "follows", 0)
    r = w["client"].post("/me/follows", headers=headers("free-token"), json={"region": "IN", "symbol": "TCS"})
    assert r.status_code == 402 and r.json()["detail"]["code"] == "follow_limit"


# ---------- one email a morning, each event once ----------
def test_one_email_holds_every_company_once_a_day_and_an_event_never_goes_twice(w, outbox, feed):
    p = user("u-1")
    F.follow(p, "IN", "TCS", "Tata Consultancy Services", at())
    F.follow(p, "IN", "INFY", "Infosys", at())
    assert F.run(at(hour=9)) == 0 and outbox == []                         # nothing new: nothing sent
    F._nothing.clear()
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    feed["actions"]["IN"] = [dividend("INFY")]
    nxt = D + timedelta(days=1)
    assert F.run(at(nxt)) == 1
    m = outbox[0]
    assert m["to"] == "u-1@example.com" and m["subject"] == "New filings from 2 companies you follow"
    assert "Revenue: ₹65,799 cr in Sep 2026, against ₹64,259 cr in Sep 2025 (▲ 2.4%)" in m["text"] and "https://www.bseindia.com/TCS.pdf" in m["text"]
    assert "Interim dividend ₹11 a share" in m["text"]
    assert "stored figures: Tata Consultancy Services and Infosys." in m["text"]
    feed["actions"]["IN"].append(dividend("TCS"))                          # something else arrives later the same morning: tomorrow's
    F._nothing.clear()
    assert F.run(at(nxt, 10)) == 0 and len(outbox) == 1
    F._nothing.clear()
    assert F.run(at(nxt + timedelta(days=1))) == 1
    assert outbox[1]["subject"] == "Tata Consultancy Services: a corporate action" and "Revenue" not in outbox[1]["text"]
    for k in range(2, 9):                                                  # and nothing again, however often it runs
        F._nothing.clear()
        assert F.run(at(nxt + timedelta(days=k))) == 0
    assert len(outbox) == 2


def test_following_again_after_stopping_repeats_nothing_and_what_was_known_at_the_start_is_not_news(w, outbox, feed):
    feed["actions"]["IN"] = [dividend()]
    p = user("u-2")
    F.follow(p, "IN", "TCS", "TCS", at())
    assert F.run(at(D + timedelta(days=1))) == 0                           # the dividend was already announced
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed("TCS", D)], facts()
    F._nothing.clear()
    assert F.run(at(D + timedelta(days=1))) == 1
    F.unfollow("u-2", "IN", "TCS")
    F.follow(p, "IN", "TCS", "TCS", at())
    assert F.run(at(D + timedelta(days=2))) == 0
    old = user("u-3")                                                      # filed before the follow: not news either
    F.follow(old, "IN", "TCS", "TCS", at(D + timedelta(days=1)))
    assert F.run(at(D + timedelta(days=2))) == 0 and len(outbox) == 1


def test_only_in_the_morning_and_only_from_the_lifecycle_jobs_pass(w, outbox, feed):
    p = user("u-4")
    F.follow(p, "IN", "TCS", "TCS", at())
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    for h in (7, 12, 18):
        assert F.run(at(D + timedelta(days=1), h)) == 0
    lifecycle.Job().tick(at(D + timedelta(days=1), 9))
    assert [m["to"] for m in outbox if "Results filed" in m["text"]] == ["u-4@example.com"]


def test_a_failed_send_gives_the_events_back_and_stops_after_three_tries(w, outbox, feed, monkeypatch):
    p = user("u-5")
    F.follow(p, "IN", "TCS", "TCS", at())
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    good = alerts.send_email
    calls = []

    def bad(*a, **k):
        calls.append(1)
        raise RuntimeError("down")
    monkeypatch.setattr(alerts, "send_email", bad)
    nxt = D + timedelta(days=1)
    for h in (8, 9, 10, 11):
        assert F.run(at(nxt, h)) == 0
    assert len(calls) == F.TRIES
    v = F.admin_view(at(nxt, 11))
    assert v["today"]["errors"] == 3 and v["today"]["sent"] == 0
    monkeypatch.setattr(alerts, "send_email", good)
    assert F.run(at(nxt + timedelta(days=1))) == 1 and len(outbox) == 1


def test_two_servers_cannot_both_claim_a_persons_morning(w, outbox, feed):
    p = user("u-6")
    F.follow(p, "IN", "TCS", "TCS", at())
    assert F._claim("u-6", D, ["IN:TCS:res:1"]) and not F._claim("u-6", D, ["IN:TCS:res:2"])
    assert not F._claim("u-6", D + timedelta(days=1), ["IN:TCS:res:1"])    # an event already recorded
    assert not F._claim("u-6", D + timedelta(days=1), ["IN:INFY:res:1"])   # a company stopped a moment ago


# ---------- the site's cap, the switch, the service's limit ----------
def test_the_daily_cap_the_switch_and_the_mail_services_own_limit(w, outbox, feed, monkeypatch):
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    for i in range(4):
        F.follow(user(f"u-c{i}"), "IN", "TCS", "TCS", at())
    nxt = D + timedelta(days=1)
    F.set_conf(on=False)
    assert F.run(at(nxt)) == 0
    F.set_conf(on=True, daily_max=2)
    monkeypatch.setattr(alerts, "brevo_quota", lambda fresh=False: {"left_today": E.RESERVE - 1})
    assert F.run(at(nxt)) == 0                                             # the receipts and the newsletters keep their room
    monkeypatch.setattr(alerts, "brevo_quota", lambda fresh=False: {"left_today": 290})
    assert F.run(at(nxt)) == 2 and F.run(at(nxt, 9)) == 0
    assert F.run(at(nxt + timedelta(days=1))) == 2                         # the two who waited go next, nobody twice
    assert sorted(m["to"] for m in outbox) == [f"u-c{i}@example.com" for i in range(4)]
    assert F.set_conf(daily_max=10 ** 6)["daily_max"] == F.DAILY_CEILING


def test_a_choice_that_cannot_be_read_sends_nothing(monkeypatch):
    monkeypatch.setattr(db, "get_setting", lambda k: (_ for _ in ()).throw(RuntimeError("down")))
    assert F.conf()["on"] is False


# ---------- stopping ----------
def test_every_email_stops_one_company_or_all_in_one_click(w, outbox, feed):
    c = w["client"]
    p = user("u-7")
    F.follow(p, "IN", "TCS", "TCS", at())
    F.follow(p, "IN", "INFY", "Infosys", at())
    feed["results"]["IN"] = [filed(), filed("INFY")]
    feed["facts"].update(TCS=facts(), INFY=facts())
    F.run(at(D + timedelta(days=1)))
    m = outbox[0]
    links = re.findall(r"unsubscribe\?t=(\S+)", m["text"])
    what = {mail_tokens.read(t, "unsubscribe") for t in links}
    assert what == {("u-7", "follow:IN:TCS"), ("u-7", "follow:IN:INFY"), ("u-7", "follows")}
    assert all(t in m["html"] for t in links) and "{unsubscribe_url}" not in m["html"] + m["text"]
    assert m["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    head = re.search(r"t=([^>]+)>", m["headers"]["List-Unsubscribe"]).group(1)
    assert mail_tokens.read(head, "unsubscribe") == ("u-7", "follows")
    one = next(t for t in links if mail_tokens.read(t, "unsubscribe")[1] == "follow:IN:TCS")
    page = c.get(f"/unsubscribe?t={one}")
    assert "Unsubscribe from emails about TCS?" in page.text and F.view(p)["used"] == 2          # opening a link changes nothing
    assert c.post(f"/unsubscribe?t={one}").text == "Unsubscribed."
    assert [i["symbol"] for i in F.view(p)["items"]] == ["INFY"]
    assert c.post(f"/unsubscribe?t={head}").status_code == 200
    v = F.view(p)
    assert v["paused"] and v["used"] == 1                                  # the list stays; Settings turns it back on
    feed["actions"]["IN"] = [dividend("INFY")]
    F._nothing.clear()
    assert F.run(at(D + timedelta(days=2))) == 0
    assert F.admin_view(datetime.now(timezone.utc))["today"]["unsub"] == 2
    F.set_paused("u-7", False)
    assert F.run(at(D + timedelta(days=2))) == 1
    lifecycle.set_tips("u-7", False)                                       # tips and reminders off is another choice: these were asked for
    assert not F.view(p)["paused"]
    c.post(f"/unsubscribe?t={mail_tokens.make('u-7', 'unsubscribe', 'all')}")
    assert F.view(p)["paused"]


def test_settings_pauses_and_a_closed_account_leaves_nothing(w, outbox, feed):
    c, h = w["client"], headers("free-token")
    c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "TCS"})
    assert c.put("/me/follows", headers=h, json={"paused": True}).json()["paused"] is True
    assert c.post("/me/follows", headers=h, json={"region": "IN", "symbol": "INFY"}).json()["paused"] is False   # following is a yes to emails
    from app import user_data
    user_data._prefs("u-free")
    assert db.get_setting(F.KEY + "u-free") is None


# ---------- what goes in it ----------
def test_results_wait_for_their_year_before_figures_then_go_as_filed(w, outbox, feed):
    p = user("u-8")
    F.follow(p, "IN", "TCS", "TCS", at())
    feed["results"]["IN"] = [filed(numbers=[{"label": "Revenue from operations", "value": "₹65,799 crore"}])]
    feed["facts"]["TCS"] = facts(q="Jun 2026", qa="Jun 2025")               # the stored page still ends at the quarter before
    feed["facts"]["TCS"]["quarters"] = feed["facts"]["TCS"]["quarters"][:2]
    assert F.year_before_lines(feed["facts"]["TCS"], D.isoformat()) == []
    assert F.run(at(D + timedelta(days=1))) == 0
    F._nothing.clear()
    assert F.run(at(D + timedelta(days=2))) == 1
    assert "Revenue from operations: ₹65,799 crore" in outbox[0]["text"] and "isn't stored yet" in outbox[0]["text"]


def test_the_year_before_words_a_loss_without_a_percentage():
    f = {"region": "US", "unit": "$ million", "quarters": [{"quarter": "Sep 2025", "sales": 0, "profit": -30.5}, {"quarter": "Sep 2026", "sales": 1200, "profit": -12}]}
    assert F.year_before_lines(f, "2026-10-20") == ["Revenue: $1,200 million in Sep 2026, against $0.0 million in Sep 2025",
                                                    "Net profit: −$12.0 million in Sep 2026, against −$30.5 million in Sep 2025"]
    assert F.year_before_lines(f, "2027-02-20") == []                       # these figures are an older quarter's than the results filed
    assert F.year_before_lines({"quarters": [{"quarter": "Sep 2026", "sales": 5}]}, "2026-10-20") == []


def test_results_in_a_results_day_note_are_not_sent_again_and_a_followed_company_leaves_the_note(w, outbox, feed, monkeypatch):
    p = user("u-9")
    F.follow(p, "IN", "TCS", "TCS", at())
    feed["results"]["IN"], feed["facts"]["TCS"] = [filed()], facts()
    lifecycle._claim("u-9", E.note_key("IN", "TCS", D.isoformat()), at())
    assert F.run(at(D + timedelta(days=1))) == 0 and outbox == []
    # the note's side: someone who watches and follows it gets it in the follow email only
    note = {"state": "ok", "date": D.isoformat(), "lines": ["Sales: x"], "card": {"name": "TCS"}}
    monkeypatch.setattr(E, "_kept", lambda: ["IN:TCS"])
    monkeypatch.setattr(E, "_note", lambda r, s, aud: note)
    monkeypatch.setattr(E, "_trackers", lambda now: {("IN", "TCS"): ["u-9", "u-w"]})
    q = E.Pass(at())
    assert q.results_for(p, {}) is None and q.results_for(user("u-w"), {}) is not None
    F.set_paused("u-9", True)
    assert E.Pass(at()).results_for(p, {}) is not None


def test_holders_ratings_and_the_analysis_as_facts_with_their_filings(w, outbox, feed):
    p = user("u-10")
    F.follow(p, "IN", "TCS", "Tata Consultancy Services", at())
    feed["deals"]["TCS"] = [deal(i) for i in range(1, 8)] + [deal(20, rel="employee"), deal(21, mode="esop"), deal(22, who="XYZ Employees Trust")]
    feed["ratings"] = [{"id": "r", "symbol": "TCS", "at": f"{D.isoformat()} 18:00", "category": "rating_revised", "label": "Credit rating revised (direction not stated)",
                        "subject": "Credit Rating- Revision", "url": "https://www.bseindia.com/r.pdf"},
                       {"id": "q", "symbol": "TCS", "at": f"{D.isoformat()} 18:00", "category": "pledge", "label": "Pledge", "subject": "x", "url": "https://x"}]
    feed["shp"]["TCS"] = {"2026-06-30": {"ppct": 71.77}, "2026-09-30": {"ppct": 71.5, "filed": f"{D.isoformat()} 10:00", "url": "https://www.nseindia.com/s.xml"}}
    card = {"ratings": [{"date": D.isoformat(), "agency": "CARE", "action": "upgraded", "rating": "CARE AA+", "previous": "CARE AA", "url": "https://www.bseindia.com/r.pdf"}],
            "promises": [{"what": "Margin band of 26-28%", "said_on": "2026-07-10", "result": "met"}, {"what": "x", "result": "pending"}],
            "pledge": {"quarter": "Sep 2026", "since_quarter": "Jun 2026", "from": 1.0, "to": 2.5}, "flags": {"new": [{"id": "a", "name": "Share count"}]},
            "business": [{"id": "z", "name": "Attrition"}]}
    feed["card"]["TCS"] = (card, D.isoformat())
    assert F.run(at(D + timedelta(days=1))) == 1
    t = outbox[0]["text"]
    assert "Credit rating: CARE upgraded to CARE AA+" in t and "direction not stated" not in t       # one filing, said once, as it was read
    assert "Promoter holding: 71.50% in Sep 2026, 71.77% in Jun 2026" in t
    assert "Its management's target was met: Margin band of 26-28%" in t and "Promoters' shares pledged: 2.50% in Sep 2026, 1.00% in Jun 2026" in t
    assert t.count("Insider trade: Promoter A Holdings") == F.DEALS_SHOWN and "3 more disclosures of trades" in t
    assert "Employee" not in t and "Share count" not in t and "Attrition" not in t                # an audience's own checks stay on the page
    assert "Not investment advice" in t and not re.search(r"\b(should|recommend|target price|undervalued|opportunity)\b", t, re.I)
    F._nothing.clear()
    assert F.run(at(D + timedelta(days=2))) == 0                           # all seven trades are recorded, not only the four written out


def test_a_rebuilt_analysis_with_nothing_that_matters_is_not_news(feed):
    assert F._analysis("IN", "TCS", {"promises": [], "business": [{"id": "z"}], "results": {"quarter": "Sep 2026"}}, D.isoformat()) == []


def test_a_part_that_cannot_be_read_leaves_the_others(feed, monkeypatch):
    monkeypatch.setattr(results, "load", lambda r: (_ for _ in ()).throw(RuntimeError("down")))
    feed["actions"]["IN"] = [dividend()]
    assert [e["kind"] for e in F.events("IN", "TCS", D)] == ["action"]


# ---------- Admin ----------
def test_admin_sees_counts_and_no_persons_list(w, outbox, feed):
    c = w["client"]
    F.follow(user("u-a1"), "IN", "TCS", "TCS")
    F.follow(user("u-a2"), "IN", "TCS", "TCS")
    F.set_paused("u-a2", True)
    r = c.get("/admin/follows", headers=headers("admin-token"))
    v = r.json()
    assert (v["followers"], v["follows"], v["companies"], v["paused"], v["today"]["followed"]) == (1, 1, 1, 1, 2)
    assert "u-a1" not in r.text and "TCS" not in r.text and "example.com" not in r.text
    assert c.get("/admin/follows", headers=headers("free-token")).status_code in (403, 404)
    assert c.put("/admin/follows", headers=headers("free-token"), json={"on": False}).status_code in (403, 404)
    assert c.put("/admin/follows", headers=headers("admin-token"), json={"on": False, "daily_max": 40}).json()["settings"] == {"on": False, "daily_max": 40}
    assert c.put("/admin/follows", headers=headers("admin-token"), json={"daily_max": 5000}).status_code == 422


def test_admins_preview_is_the_real_email_with_made_up_details(w):
    d = w["client"].get("/admin/email-previews/lifecycle_company_follow", headers=headers("admin-token")).json()
    assert d["unsubscribe"] and "Stop emails about TCS" in d["html"] and "Stop all follow emails" in d["html"] and "t=preview" in d["html"]


def test_the_stored_row_stays_small(w, feed):
    p = user("u-s")
    F.follow(p, "IN", "TCS", "TCS", at())
    old = (D - timedelta(days=60)).isoformat()
    db.update_setting(F.KEY + "u-s", lambda raw: json.dumps({**json.loads(raw), "sent": {"IN:TCS:res:x": old, "IN:TCS:act:y": old, "IN:TCS:act:z": "2026-01-01"}}))
    assert F._claim("u-s", D, ["IN:TCS:res:new"])
    assert set(F.row_of("u-s")["sent"]) == {"IN:TCS:act:y", "IN:TCS:res:new"}      # a corporate action's row lives longer in the calendar
