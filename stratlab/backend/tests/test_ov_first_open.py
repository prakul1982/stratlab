"""The IPO list and the filings page read what they need in one go (30 Dec 2026: the list's first open after a restart took about 7 s, the
filings' 3 to 5 s, a trip to the database for each day's closes and each month's filings)."""
import json
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from app import db, ipo, official_close, redflags

NOW = datetime(2026, 10, 28, 6, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(monkeypatch):
    """A settings store that counts the trips made to it: one a key, or one for many keys asked together."""
    kept, trips = {}, []
    monkeypatch.setattr(db, "_read_setting", lambda k: trips.append([k]) or kept.get(k))

    def many(keys, one_by_one=False):
        keys = sorted(keys)
        if keys:
            trips.append(keys)
            yield {k: kept.get(k) for k in keys}, db._writes[0]
    monkeypatch.setattr(db, "_read_many", many)
    monkeypatch.setattr(official_close, "_mem", type(official_close._mem)(max_items=2000))
    monkeypatch.setattr(official_close, "_ex_dates", lambda: {})
    monkeypatch.setattr(redflags, "_mem", type(redflags._mem)(max_items=60))
    return kept, trips


def test_the_lists_closes_are_one_trip_however_many_issues_listed(store):
    kept, trips = store
    rows = []
    for n in range(60):
        day = (date(2026, 7, 1) + timedelta(days=n)).isoformat()
        kept[official_close.KEY + day] = json.dumps({f"CO{n}": 110.0})
        rows.append({"id": f"in-co{n}", "market": "IN", "symbol": f"CO{n}", "listing": day, "high": 100.0, "price": 100.0,
                     "perf": {"basis": "prices", "issue_price": 100.0, "listing_price": 105.0, "listed": day, "latest": 120.0, "latest_date": "2026-10-23", "day_close": 109.0}})
    kept[official_close.KEY + "2026-10-27"] = json.dumps({"CO0": 121.0})
    with db.reading():
        official_close.read_ahead(ipo.closes_wanted(rows, NOW))
        got = [ipo.official_perf(r, r["perf"], NOW) for r in rows]
    assert [g["day_close"] for g in got] == [110.0] * 60 and got[0]["latest"] == 121.0
    trips = [t for t in trips if t[0].startswith(official_close.KEY)]                       # (the holiday list is one more, kept for the day)
    assert len(trips) == 1, f"{len(trips)} trips: {trips[1:4]}"


def test_a_year_of_filings_is_one_trip_and_a_failed_read_is_tried_again_soon(store, monkeypatch):
    kept, trips = store
    months = [f"2025-{m:02d}" for m in range(11, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]
    for m in months:
        kept[redflags.flags.key("IN", m)] = json.dumps({"items": [{"id": m, "at": f"{m}-05T10:00:00", "symbol": "TCS"}]})
    with db.reading():
        got = redflags.flags.between("IN", date(2025, 11, 1), date(2026, 10, 28))
    assert [i["id"] for i in got] == months and len(trips) == 1
    held = []
    monkeypatch.setattr(redflags._mem, "set", lambda k, v, ttl: held.append(ttl))
    redflags.flags.load("US", "2026-10")
    monkeypatch.setattr(db, "get_setting", lambda k: (_ for _ in ()).throw(RuntimeError("busy")))
    redflags.flags.load("US", "2026-09")
    assert held == [redflags.KEEP, 60]


# ---- a stored row is read under the rules once, not on every open ----
def _flag(n: int, day: str) -> dict:
    return {"id": f"F{n}", "at": f"{day}T10:00:00", "symbol": f"CO{n}", "company": f"Company {n}", "subject": "Resignation of Statutory Auditor", "text": "The auditor resigned.",
            "category": "auditor_resign", "label": "Auditor resigned", "severity": "red", "url": f"https://nsearchives.nseindia.com/corporate/{n}.pdf"}


def test_a_month_read_under_todays_rules_is_not_read_again(store, monkeypatch):
    kept, _ = store
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    seen, classify = [], redflags.filings.classify
    monkeypatch.setattr(redflags.filings, "classify", lambda *a, **k: seen.append(a) or classify(*a, **k))
    rows = [_flag(n, "2026-10-12") for n in range(60)] + [{**_flag(99, "2026-10-13"), "subject": "Certificate under SEBI (Depositories and Participants) Regulations", "text": ""}]
    kept[redflags.flags.key("IN", "2026-10")] = json.dumps({"items": rows})                 # as the months were kept before: no word on their rules
    kept[redflags.STATE_KEY + "IN"] = json.dumps({"through": "2026-10-27", "classified": redflags.filings.RULES_VERSION})
    ask = lambda: redflags.listing("IN", frm="2026-10-01", to="2026-10-28", size=500, today=date(2026, 10, 28))
    first = ask()
    assert first["total"] == 60 and len(seen) == 61                                         # the routine one is left out, each row read once
    assert ask()["total"] == 60 and len(seen) == 61                                         # the next open reads none
    assert redflags.reclassify_stored("IN", date(2026, 10, 28)) == 1                        # the evening's job keeps the month so, once
    doc = json.loads(kept[redflags.flags.key("IN", "2026-10")])
    assert doc["rules"] == redflags.filings.RULES_VERSION and len(doc["items"]) == 60
    seen.clear()
    redflags._mem.clear() if hasattr(redflags._mem, "clear") else monkeypatch.setattr(redflags, "_mem", type(redflags._mem)(max_items=60))
    assert ask()["items"] == first["items"] and seen == []                                  # after a restart too
    assert redflags.reclassify_stored("IN", date(2026, 10, 28)) == 0
    redflags.flags.add("IN", redflags.todays([_flag(100, "2026-10-14")]))                   # the evening's rows keep the month marked
    assert json.loads(kept[redflags.flags.key("IN", "2026-10")])["rules"] == redflags.filings.RULES_VERSION
    monkeypatch.setattr(redflags.filings, "RULES_VERSION", redflags.filings.RULES_VERSION + 1)     # new rules: read again
    redflags._mem.set(redflags.flags.key("IN", "2026-10"), None, 0)
    seen.clear()
    assert ask()["total"] == 61 and len(seen) == 61


def test_the_us_list_and_the_holders_keep_their_rows_as_they_are(store, monkeypatch):
    kept, _ = store
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    row = {"id": "u1", "at": "2026-10-05T10:00:00", "symbol": "IBM", "category": "x"}
    redflags.flags.add("US", [row])
    redflags.holds.add("IN", [row])
    assert [json.loads(v) for v in kept.values()] == [{"items": [row]}] * 2


# ---- the page answers with what it has while the outside reads go on behind it ----
class _Feed:
    def __init__(self):
        self.gate, self.asked = threading.Event(), []

    def announcements(self, sym, days=365):
        self.asked.append(sym)
        self.gate.wait(5)
        return []


def test_the_watchlist_answers_from_the_evenings_read_and_finishes_every_company_behind(monkeypatch):
    from app.intel import filings
    feed, names = _Feed(), [f"CO{n}" for n in range(14)]
    try:
        t = time.perf_counter()
        out = filings.overview(feed, names, 0.2, finish=True)
        again = filings.overview(feed, names, 0.2, finish=True)                             # a second visitor joins the reads under way
        assert time.perf_counter() - t < 1.5
        assert out["rows"] == [] and out["reading"] == again["reading"] == names
    finally:
        feed.gate.set()
    done = filings.overview(feed, names, 5, finish=True)
    assert [r["symbol"] for r in done["rows"]] == sorted(names) and done["reading"] == [] and done["problems"] == []
    assert set(feed.asked) == set(names) and filings._overview_jobs == {}


def test_the_watchlist_waits_only_when_nothing_is_stored(monkeypatch):
    from app import main
    asked = []
    monkeypatch.setattr(main, "need", lambda *a: None)
    monkeypatch.setattr(main.filings, "followed_symbols", lambda uid: ["TCS"])
    monkeypatch.setattr(main.filings, "alert_state", lambda uid: {})
    monkeypatch.setattr(main.filings, "overview", lambda feed, syms, wait=None, finish=False: asked.append((wait, finish)) or {"rows": [], "problems": [], "days": 90, "reading": []})
    for through in ("2026-10-27", None):
        monkeypatch.setattr(main.redflags, "state", lambda region: {"through": through})
        main.filings_watchlist({"id": "u"})
    assert asked == [(main.filings.OVERVIEW_QUICK, True), (None, False)] and main.filings.OVERVIEW_QUICK <= 1.5


def test_the_ipo_list_waits_a_second_at_most_for_every_opening_price_together(monkeypatch):
    now = datetime(2026, 10, 28, 15, 0, tzinfo=timezone.utc)
    rows = [{"id": f"us-new{n}", "market": "US", "name": f"New {n}", "symbol": f"NEW{n}", "priced": "2026-10-27", "price": 10.0} for n in range(8)]
    gate, asked = threading.Event(), []

    def read(row, yahoo):
        asked.append(row["id"])
        if len(asked) > 1:
            gate.wait(10)
        return {"issue_price": 10.0, "listing_price": 12.5, "listing_change_pct": 25.0, "latest": 13.0}
    monkeypatch.setattr(ipo, "performance", read)
    monkeypatch.setitem(ipo._wire, "yahoo", lambda: None)
    monkeypatch.setattr(ipo, "_cache", type(ipo._cache)())
    monkeypatch.setattr(ipo, "FIRST_DAY_WAIT", 0.3)
    try:
        t = time.perf_counter()
        first = ipo.first_day_perfs(rows, now)
        assert time.perf_counter() - t < 1.5 and list(first) == ["us-new0"]                 # what is back is shown, the rest is on its way
        got = [ipo.list_row(r, now, first) for r in rows]
        assert got[0]["perf"]["listing_price"] == 12.5 and "perf" not in got[1] and len(asked) == 2    # the rows themselves read nothing
    finally:
        gate.set()
    for _ in range(100):
        first = ipo.first_day_perfs(rows, now)
        if len(first) == 8:
            break
        time.sleep(0.02)
    assert len(first) == 8 and asked == [r["id"] for r in rows]                             # one read each, for every visitor
    assert ipo.first_day_perfs([{**rows[0], "priced": "2026-09-01"}], now) == {}


def test_the_months_are_marked_a_slice_at_a_time_and_a_cut_run_goes_on_from_there(store, monkeypatch):
    kept, _ = store
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    for m in ("2026-10", "2026-09", "2026-08"):
        kept[redflags.flags.key("IN", m)] = json.dumps({"items": [_flag(n, f"{m}-05") for n in range(100)]})
    kept[redflags.STATE_KEY + "IN"] = json.dumps({"through": "2026-10-27"})
    rests, seen, reread = [], [], redflags.reread
    monkeypatch.setattr(redflags, "reread", lambda i: seen.append(i["at"][:7]) or reread(i))

    def cut(s):
        rests.append(s)
        if len(seen) == 140:
            raise RuntimeError("the process stops")
    monkeypatch.setattr(redflags, "_rest", cut)
    try:
        redflags.reclassify_stored("IN", date(2026, 10, 28))
    except RuntimeError:
        pass
    marked = lambda: [m for m in ("2026-10", "2026-09", "2026-08") if json.loads(kept[redflags.flags.key("IN", m)]).get("rules") == redflags.filings.RULES_VERSION]
    assert marked() == ["2026-10"] and rests[:4] == [redflags.MARK_REST] * 3 + [redflags.MONTH_REST]       # 40 rows, a rest, and a longer one after the month
    seen.clear()
    monkeypatch.setattr(redflags, "_rest", lambda s: None)
    redflags.reclassify_stored("IN", date(2026, 10, 28))
    assert marked() == ["2026-10", "2026-09", "2026-08"] and set(seen) == {"2026-09", "2026-08"}            # the marked month is not read again
    seen.clear()
    assert redflags.reclassify_stored("IN", date(2026, 10, 28)) == 0 and seen == []


# ---- 31 Dec: the first open after a restart, and the days whose closes are no longer kept ----
def test_a_listing_day_no_longer_kept_is_asked_for_once(store):
    kept, trips = store
    now = datetime.now(timezone.utc)
    ago = lambda n: (now.date() - timedelta(days=n)).isoformat()                            # noqa: E731
    rows = [{"id": f"in-co{n}", "market": "IN", "symbol": f"CO{n}", "listing": ago(n + 30), "high": 100.0, "price": 100.0,
             "perf": {"basis": "prices", "issue_price": 100.0, "listing_price": 105.0, "listed": ago(n + 30), "latest": 120.0, "latest_date": ago(2), "day_close": 109.0}} for n in range(60)]
    kept[official_close.KEY + ago(2)] = json.dumps({"CO0": 121.0})
    asked = []
    for _ in range(2):
        trips.clear()
        with db.reading():
            official_close.read_ahead(ipo.closes_wanted(rows, now))
            assert ipo.official_perf(rows[0], rows[0]["perf"], now)["latest"] == 121.0
        asked.append(sum(len(t) for t in trips if t[0].startswith(official_close.KEY)))
    assert asked[0] >= 60 and asked[1] <= official_close.KEEP_DAYS + 3                      # the next open asks for the days that may still come
    official_close._mem.pop(("gone", ago(40)))                                              # as save does when a day is stored after all
    kept[official_close.KEY + ago(40)] = json.dumps({"CO10": 111.0})
    assert official_close.stored(ago(40)) == {"CO10": 111.0}


def test_the_first_open_after_a_restart_finds_both_pages_rows_read(store, monkeypatch):
    kept, trips = store
    today = datetime.now(timezone.utc).date()
    day = (today - timedelta(days=3)).isoformat()
    kept[ipo.ROWS_KEY + "IN"] = json.dumps({"rows": [{"id": "in-a", "market": "IN", "name": "A Limited", "symbol": "AAA", "listing": day, "open": day, "close": day, "price": 100.0,
                                                     "perf": {"basis": "prices", "issue_price": 100.0, "listed": day, "latest": 101.0, "latest_date": day}}]})
    kept[official_close.KEY + day] = json.dumps({"AAA": 102.0})
    month = day[:7]
    for region in ("IN", "US"):
        kept[redflags.flags.key(region, month)] = json.dumps({"items": [{"id": "x", "at": f"{day}T10:00:00", "symbol": "TCS"}]})
    ipo.warm()
    redflags.warm(today)
    trips.clear()
    with db.reading():
        assert official_close.stored(day) == {"AAA": 102.0}
        for region in ("IN", "US"):
            redflags.flags.between(region, today - timedelta(days=90), today)
    assert trips == []


def test_the_start_s_one_warm_up_reads_both_pages():
    import inspect
    from app import main
    text = inspect.getsource(main.warm_caches)
    assert "ipo.warm()" in text and "redflags.warm()" in text


def test_the_ipo_list_is_made_once_for_everyone_and_again_when_its_data_changes(store, monkeypatch):
    """1 Jan 2027: every visit made the same list of some 280 issues again, 2 to 17 s on a busy server, and the Calendar waited for it."""
    kept, _ = store
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(ipo, "first_day_perfs", lambda rows, now: {})
    clock = [NOW]
    monkeypatch.setattr(ipo, "_now", lambda: clock[0])
    row = {"id": "in-a", "market": "IN", "name": "A Limited", "symbol": "A", "open": "2026-10-28", "close": "2026-10-30", "high": 100.0, "lot": 10, "seen": "x"}

    def put(**kw):
        kept[ipo.ROWS_KEY + "IN"] = json.dumps({"as_of": "2026-10-28T05:00:00+00:00", "rows": [{**row, **kw}], "checked": {}})
    put()
    made, real = [], ipo.make_list
    monkeypatch.setattr(ipo, "make_list", lambda *a: made.append(1) or real(*a))
    people = [{"id": "u1", "_plan": "free"}, {"id": "u2", "_plan": "free"}]
    kept[ipo.USER_KEY + "u2"] = json.dumps({"on": True})
    one, two = (json.loads(ipo.ipos_list("IN", p).body) for p in people)
    assert len(made) == 1 and one["tabs"] == two["tabs"] and len(one["tabs"]["open"]) == 1
    assert (one["prefs"]["on"], two["prefs"]["on"]) == (False, True)                    # each person's own settings, never the other's
    put(high=120.0)                                                                   # the stored issue changed
    assert json.loads(ipo.ipos_list("IN", people[0]).body)["tabs"]["open"][0]["high"] == 120.0 and len(made) == 2
    clock[0] = datetime(2026, 10, 30, 14, 0, tzinfo=timezone.utc)                       # bidding has closed: no longer under Open
    got = json.loads(ipo.ipos_list("IN", people[0]).body)
    assert not got["tabs"]["open"] and len(got["tabs"]["closed"]) == 1 and len(made) == 3
    official_close.save("2026-10-29", {"A": 101.0})                                     # a day's closes came in
    ipo.ipos_list("IN", people[0])
    assert len(made) == 4
