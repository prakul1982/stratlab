"""The IPO list and the filings page read what they need in one go (30 Dec 2026: the list's first open after a restart took about 7 s, the
filings' 3 to 5 s, a trip to the database for each day's closes and each month's filings)."""
import json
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
