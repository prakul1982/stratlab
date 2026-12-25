"""Release 240: an alert on a person's own rules, set from a notebook and checked at each day's close."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import rule_alerts as ra, stock_alerts as sa
from app.models import Strategy

CROSS = {"tf": "1d", "side": "long", "entry": [{"l": {"t": "price"}, "op": "gt", "r": {"t": "sma", "p": 3}}],
         "exit": [{"l": {"t": "price"}, "op": "lt", "r": {"t": "sma", "p": 3}}]}
DAYS = ["2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]


def candles(closes, days=DAYS):
    return [{"t": f"{d}T00:00:00+05:30", "o": c, "h": c + 1, "l": c - 1, "c": c, "v": 1000} for d, c in zip(days, closes)]


def notebook(**kw):
    return {"id": "nb1", "name": "Golden cross", "strategy": CROSS,
            "instrument": {"id": "IN:738561", "symbol": "RELIANCE", "market": "IN", "type": "EQ"}, **kw}


def alert(on="either", repeat=True, day="2026-12-23", **kw):
    return {**ra.build(notebook(**kw), on, repeat), "id": "a1", "status": "active", "rev": 1, "created_at": "2026-12-20T00:00:00+00:00", "state": {"day": day}}


# ---------- setting one ----------
def test_the_alert_keeps_the_rules_and_nothing_about_money():
    a = ra.build(notebook(strategy={**CROSS, "risk": {"capital": 900000, "sl": 5}, "text": "my secret idea"}), "either", True)
    assert a["kind"] == "rule" and a["symbol"] == "RELIANCE" and a["op"] == "either"
    assert "risk" not in a["rule"]["strategy"] and "text" not in a["rule"]["strategy"]
    assert [c.op for c in ra.rules_of(a).entry] == ["gt"]


@pytest.mark.parametrize("nb, on, why", [
    (dict(group={"members": [{"symbol": "A"}]}), "entry", "group"),
    (dict(instrument=None), "entry", "Choose what"),
    (dict(instrument={"id": "CRYPTO:BTC-USD", "symbol": "BTC", "market": "CRYPTO"}), "entry", "Indian and US"),
    (dict(instrument={"id": "IN:1", "symbol": "NIFTY26DECFUT", "market": "IN", "fno": True}), "entry", "Indian and US"),
    (dict(strategy={**CROSS, "tf": "15m"}), "entry", "daily candles"),
    (dict(strategy={**CROSS, "exit": []}), "exit", "no sell rules"),
    (dict(strategy={**CROSS, "entry": [], "exit": []}), "either", "at least one buy rule"),
])
def test_what_cannot_be_watched_is_refused_with_its_reason(nb, on, why):
    with pytest.raises(sa.AlertError, match=why):
        ra.build(notebook(**nb), on, True)


def test_both_with_no_sell_rules_watches_the_buy_rules_and_says_so():
    a = ra.build(notebook(strategy={**CROSS, "exit": []}), "either", True)
    assert a["op"] == "entry" and ra.describe(a) == 'The buy rule of "Golden cross" is met at a day\'s close'


def test_the_words_follow_the_side():
    assert ra.describe(alert()) == 'The buy or sell rule of "Golden cross" is met at a day\'s close'
    assert ra.words(Strategy(**{**CROSS, "side": "short"}), "either") == "short or cover"
    both = Strategy(**{**CROSS, "side": "both", "shortEntry": CROSS["exit"], "shortExit": CROSS["entry"]})
    assert ra.words(both, "either") == "buy, sell, short or cover"
    v = ra.view(alert())
    assert v["notebook"] == "nb1" and [x["side"] for x in v["lines"]] == ["buy", "sell"] and v["lines"][0]["rules"] == ["Price is above SMA 3"]


# ---------- the check ----------
def test_it_fires_on_the_day_the_rule_goes_from_not_met_to_met():
    up = candles([10, 10, 10, 10, 10, 10, 10, 12.5])
    text, st = ra.evaluate(alert(), up, "2026-12-24")
    assert text == 'RELIANCE: the buy rule of "Golden cross" was met at the close of 24 Dec, ₹12.50 (Price is above SMA 3)'
    assert st == {"day": "2026-12-24"}
    # met the day before too: nothing new
    assert ra.evaluate(alert(), candles([10, 10, 10, 10, 10, 10, 12, 14]), "2026-12-24")[0] is None
    # and never again for a day it has already looked at
    assert ra.evaluate(alert(day="2026-12-24"), up, "2026-12-24")[0] is None


def test_the_sell_rule_and_a_choice_of_one_side():
    down = candles([10, 10, 10, 10, 10, 10, 10, 8])
    assert "the sell rule of" in ra.evaluate(alert(), down, "2026-12-24")[0]
    assert ra.evaluate(alert(on="entry"), down, "2026-12-24")[0] is None


def test_a_missed_day_is_looked_back_at_and_named():
    bars = candles([10, 10, 10, 10, 10, 13, 10, 8])         # met on 22 Dec, sold on 23 Dec
    text, _ = ra.evaluate(alert(day="2026-12-21"), bars, "2026-12-24")
    assert "buy rule" in text and "22 Dec" in text and "sell rule" in text and "23 Dec" in text
    once, _ = ra.evaluate(alert(day="2026-12-21", repeat=False), bars, "2026-12-24")
    assert "22 Dec" in once and "23 Dec" not in once          # one that goes off once names its first day


def test_a_day_whose_candle_is_not_in_yet_is_never_read_as_not_met():
    with pytest.raises(ra.NotYet):
        ra.evaluate(alert(), candles([10] * 7), "2026-12-24")
    # nor a candle of a later, still open day read as that day's close
    later = candles([10] * 7 + [12.5]) + candles([20], ["2026-12-28"])
    assert "24 Dec" in ra.evaluate(alert(), later, "2026-12-24")[0]


def test_an_evening_figure_that_is_not_in_yet_is_waited_for():
    s = {**CROSS, "entry": [{"l": {"t": "oi_change_pct"}, "op": "gt", "r": {"t": "num", "v": 5}}], "exit": []}
    bars = [{**b, "fo_oi": o} for b, o in zip(candles([10] * 8), [100] * 7 + [None])]
    a = {**alert(on="entry"), "rule": {**alert()["rule"], "strategy": ra.slim(Strategy(**s))}}
    with pytest.raises(ra.NotYet):
        ra.evaluate(a, bars, "2026-12-24")
    bars[-1]["fo_oi"] = 120
    assert "OI change %" in ra.evaluate(a, bars, "2026-12-24")[0]


def test_an_index_is_in_points_not_rupees():
    a = alert(instrument={"id": "IN:256265", "symbol": "NIFTY 50", "market": "IN", "type": "INDEX"})
    assert "24 Dec, 12.50 (" in ra.evaluate(a, candles([10] * 7 + [12.5]), "2026-12-24")[0]


def test_a_long_list_of_rules_is_cut_with_its_count():
    s = {**CROSS, "exit": [], "entry": [{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": v}} for v in (11, 11.1, 11.2, 11.3, 11.4)]}
    assert "; and 2 more)" in ra.evaluate(alert(strategy=s), candles([10] * 7 + [12.5]), "2026-12-24")[0]


def test_how_the_rules_stand_is_said_when_it_is_set():
    assert ra.now_line(alert(on="entry"), candles([10] * 7 + [12.5])).startswith("The buy rule was already met at the last close, 24 Dec.")
    assert ra.now_line(alert(on="entry"), candles([10] * 8)) == "The buy rule wasn't met at the last close, 24 Dec."


# ---------- the store and the daily job ----------
@pytest.fixture
def store(monkeypatch):
    """The settings table as a dict, with the calendar's 24 Dec (a Thursday) as India's last session."""
    rows = {}
    monkeypatch.setattr(sa.db, "get_setting", lambda k: rows.get(k))
    monkeypatch.setattr(sa.db, "all_settings_with_prefix", lambda p: sorted((k, v) for k, v in rows.items() if k.startswith(p)))

    def update(k, fn):
        new = fn(rows.get(k))
        if new is not None:
            rows[k] = new
        return new
    monkeypatch.setattr(sa.db, "update_setting", update)
    return rows


AFTER = datetime(2026, 12, 24, 13, 30, tzinfo=timezone.utc)          # 19:00 in India: the official close is in


def job(load, sent, limit=3, allowed=None, clock=None):
    t = clock or [0.0]
    return ra.Job(load, lambda p: limit, allowed=allowed, send=lambda p, subj, body: sent.append(subj) or ["email"], profile=lambda u: {"id": u}, clock=lambda: t[0])


def put(uid="u1", **kw):
    return ra.save(uid, ra.build(notebook(**kw), "either", True), 3, "2026-12-23")


def test_set_again_it_is_changed_not_doubled_and_counts_on_the_plan(store):
    a = put()
    b = put(strategy={**CROSS, "exit": []})
    assert a["id"] == b["id"] and b["rev"] == 2 and len(sa.items("u1")) == 1 and b["op"] == "entry"
    put(id="nb2"), put(id="nb3")
    with pytest.raises(sa.LimitReached):
        put(id="nb4")
    put()                                                            # a change to one that is on is never refused by the count
    with pytest.raises(sa.LimitReached):
        sa.create("u1", {"region": "IN", "symbol": "TCS", "kind": "high52"}, 3)      # one count with the other alerts


def test_the_job_sends_once_after_the_close_and_stays_on(store):
    put()
    sent, reads = [], []
    j = job(lambda s, iid: reads.append(iid) or candles([10] * 7 + [12.5]), sent)
    j.tick(datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc))        # market open: nothing
    assert not reads
    for m in range(3):
        j.tick(AFTER + timedelta(minutes=m))
    assert reads == ["IN:738561"] and len(sent) == 1 and "Golden cross" in sent[0]
    a = sa.items("u1")[0]
    assert a["status"] == "active" and a["fired"] == 1 and a["state"]["day"] == "2026-12-24"
    # a restart the same evening reads nothing again
    job(lambda s, iid: reads.append(iid) or [], sent).tick(AFTER)
    assert len(reads) == 1 and len(sent) == 1


def test_a_late_candle_is_asked_for_again_and_one_failure_never_stops_the_others(store):
    put("u1"), put("u2", id="nb9", instrument={"id": "IN:1", "symbol": "TCS", "market": "IN", "type": "EQ"})
    sent, reads, clock, ready = [], [], [0.0], [False]

    def load(s, iid):
        reads.append(iid)
        if iid == "IN:738561" and not ready[0]:
            raise RuntimeError("source down")
        return candles([10] * 7 + [12.5])
    j = job(load, sent, clock=clock)
    j.tick(AFTER)
    assert len(sent) == 1 and j.done == {} and "source down" in j.status["last_error"]
    j.tick(AFTER + timedelta(minutes=1))
    assert reads.count("IN:738561") == 1                             # not hammered every minute
    ready[0], clock[0] = True, ra.TRY_EVERY + 1
    j.tick(AFTER + timedelta(minutes=11))
    assert len(sent) == 2 and j.done["IN"] == "2026-12-24"


def test_rules_above_the_plan_and_alerts_over_its_count_wait(store):
    put(), put(id="nb2")
    sent, reads = [], []
    job(lambda s, iid: reads.append(iid) or candles([10] * 7 + [12.5]), sent, limit=1).tick(AFTER)
    assert len(reads) == 1
    job(lambda s, iid: reads.append(iid) or [], sent, allowed=lambda p, s: False).tick(AFTER)
    assert len(reads) == 1


def test_the_price_checker_and_the_alert_form_leave_it_alone(store, monkeypatch):
    a = put()
    asked = []
    monkeypatch.setattr(sa, "market_open", lambda r, now: "2026-12-24" if r == "IN" else None)
    sa.Checker(lambda r, s: asked.append(s) or {}, lambda r, s: [], lambda p: 9, profile=lambda u: {"id": u}).tick(AFTER)
    assert not asked
    with pytest.raises(sa.AlertError, match="Change it in the notebook"):
        sa.update("u1", a["id"], {"region": "IN", "symbol": "TCS", "kind": "high52"}, 9)
    with pytest.raises(sa.AlertError):
        sa.clean({"region": "IN", "symbol": "TCS", "kind": "rule"})
    assert sa.delete("u1", a["id"]) == 1


def test_a_notebook_edited_since_is_said_to_have_changed(store):
    a = put()
    assert not ra.changed(a, notebook())
    assert not ra.changed(a, notebook(strategy={**CROSS, "risk": {"sl": 7}}))        # money isn't a rule
    assert ra.changed(a, notebook(strategy={**CROSS, "exit": []}))
    assert ra.for_notebook("u1", notebook())["id"] == a["id"] and ra.for_notebook("u1", notebook(id="x")) is None


# ---------- the endpoints ----------
def test_set_from_a_notebook_through_the_site(monkeypatch):
    from tests import world as W
    from tests.fake_db import headers
    w = W.build(monkeypatch)
    c, h = w["client"], headers("free-token")
    found = c.get("/instruments/search?q=RELIANCE&market=IN", headers=h).json()
    assert isinstance(found, list), found
    iid = next(x["id"] for x in found if x["symbol"] == "RELIANCE" and not x.get("fno"))
    nb = c.post("/notebooks", headers=h, json={"name": "Above its average", "strategy": CROSS, "instrument": iid}).json()
    assert c.get(f"/alerts/rule?notebook={nb['id']}", headers=h).json() == {"alert": None, "changed": False}
    r = c.post("/alerts/rule", headers=h, json={"notebook": nb["id"]})
    assert r.status_code == 200, r.text
    got = r.json()
    a = got["alert"]
    assert a["kind"] == "rule" and a["symbol"] == "RELIANCE" and a["repeat"] and a["op"] == "either"
    assert a["rule"]["notebook"] == nb["id"] and a["rule"]["lines"][0]["rules"] == ["Price is above SMA 3"]
    assert "last close" in got["note"] and got["next"] and "strategy" not in json.dumps(a) and "state" not in a
    page = c.get("/alerts", headers=h).json()
    assert page["count"] == 1 and page["active"][0]["text"].startswith("The buy or sell rule of")
    # the generic form can't turn it into something else, nor make one from rules sent to it
    assert c.put(f"/alerts/{a['id']}", headers=h, json={"region": "IN", "symbol": "TCS", "kind": "high52"}).status_code == 400
    assert c.post("/alerts", headers=h, json={"region": "IN", "symbol": "TCS", "kind": "rule"}).status_code == 422
    # the notebook's rules change: said, and set again takes the new ones
    c.put(f"/notebooks/{nb['id']}", headers=h, json={"strategy": {**CROSS, "exit": []}})
    assert c.get(f"/alerts/rule?notebook={nb['id']}", headers=h).json()["changed"] is True
    again = c.post("/alerts/rule", headers=h, json={"notebook": nb["id"], "on": "entry", "repeat": False}).json()["alert"]
    assert again["id"] == a["id"] and not again["repeat"]
    # nobody else's notebook, and a paid indicator is the plan's to give
    assert c.post("/alerts/rule", headers=headers("pro-token"), json={"notebook": nb["id"]}).status_code == 404
    c.put(f"/notebooks/{nb['id']}", headers=h, json={"strategy": {**CROSS, "entry": [{"l": {"t": "macd"}, "op": "xa", "r": {"t": "macd_signal"}}]}})
    assert c.post("/alerts/rule", headers=h, json={"notebook": nb["id"]}).status_code == 402
    c.put(f"/notebooks/{nb['id']}", headers=h, json={"strategy": {**CROSS, "tf": "15m"}})
    r = c.post("/alerts/rule", headers=h, json={"notebook": nb["id"]})
    assert r.status_code == 400 and "daily candles" in r.json()["detail"]["message"]
    assert c.delete(f"/alerts/{a['id']}", headers=h).json()["count"] == 0
    assert c.post("/alerts/rule", json={"notebook": nb["id"]}).status_code == 401
