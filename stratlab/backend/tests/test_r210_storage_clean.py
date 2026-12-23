"""R210 (the owner, 23 Dec: "set up an automator to remove useless stuff and keep the storage free for new stuff"): the nightly cleaner removes
what nobody can be served any more and nothing else: never a build a pointer names, never the newest of anything, never something kept today."""
import time
from datetime import datetime, timedelta, timezone

import pytest

from app import computed, db, storage_clean
from app.theme_engine.store import Store
from tests.fake_db import FakeSupabase

DAY = 86400


@pytest.fixture
def fake(monkeypatch):
    f = FakeSupabase()
    monkeypatch.setattr(db, "_client", f)
    computed.reset_for_tests()
    yield f


def keep(monkeypatch, kind, key, days, label="", region="IN", **meta):
    with monkeypatch.context() as m:
        at = time.time() - days * DAY
        m.setattr(computed, "_now", lambda: at)
        return computed.put(kind, key, {"v": str(key)}, label=label, region=region, meta=meta)["hk"]


def ids(kind):
    return set(computed.index(kind)["entries"])


def test_older_builds_go_and_the_ones_served_stay(fake, monkeypatch):
    s = Store()
    hks = [keep(monkeypatch, "engine:model", [f"k{d}"], d, label="hospitals") for d in (1, 5, 10, 20, 30)]
    co = [keep(monkeypatch, "engine:model", [f"c{d}"], d, label="TCS") for d in (5, 10, 20)]
    s.publish("IN", "hospitals", "k20", "h", "A")                       # the build people are served is an older one
    s.publish("IN", "company:TCS", "c20", "h", "A")
    got = storage_clean.run()
    assert ids("engine:model") == {hks[0], hks[1], hks[3], *co}
    assert got["removed"] == {"engine:model": 2} and got["bytes"] > 0 and not got["error"]
    assert computed.get("engine:model", ["k20"], count=False) and computed.get("engine:model", ["k30"], count=False) is None


def test_pointers_that_cant_be_read_remove_nothing(fake, monkeypatch):
    for d in (5, 10, 20, 30):
        keep(monkeypatch, "engine:model", [f"k{d}"], d, label="hospitals")
    monkeypatch.setattr(Store, "published", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    assert storage_clean.plan() == []


def test_a_themes_newest_figures_and_reads_stay(fake, monkeypatch):
    dives = [keep(monkeypatch, "theme:dive", [f"d{d}"], d, label="Hospitals", q="hospital") for d in (4, 6, 9)]
    other = keep(monkeypatch, "theme:dive", ["x"], 90, label="Cement", q="cement")
    old_rules = [keep(monkeypatch, "theme", ["r", r], d, label="Hospitals", q="hospital", rules=r) for r, d in ((80, 40), (81, 30), (82, 60))]
    storage_clean.run()
    assert ids("theme:dive") == {dives[0], dives[1], other}
    assert ids("theme") == {old_rules[1], old_rules[2]}                    # today's rules' read, and the newest older one


def test_unread_figures_and_retired_kinds_go_ai_reads_never(fake, monkeypatch):
    stale, read = (keep(monkeypatch, "theme:facts", ["IN", s], 60, label=s) for s in ("OLD", "READ"))
    computed.get("theme:facts", ["IN", "READ"])                             # someone opened it today
    computed.flush(force=True)
    keep(monkeypatch, "engine:figures", ["f"], 0)
    ai = keep(monkeypatch, "ai:company", ["IN", "TCS"], 400, label="TCS")
    storage_clean.run()
    assert ids("theme:facts") == {read} and ids("engine:figures") == set() and ids("ai:company") == {ai}
    assert stale not in ids("theme:facts")


def test_it_runs_once_a_night_from_four(fake):
    ist = timezone(timedelta(hours=5, minutes=30))
    assert not storage_clean.due(datetime(2026, 12, 24, 3, 59, tzinfo=ist))
    at = datetime(2026, 12, 24, 4, 5, tzinfo=ist)
    assert storage_clean.due(at)
    storage_clean.run(at)
    assert not storage_clean.due(at + timedelta(hours=10)) and storage_clean.due(at + timedelta(days=1))
    assert storage_clean.words() == "Nothing to remove on the last run."


def test_a_long_list_is_carried_to_the_next_night(fake, monkeypatch):
    for i in range(5):
        keep(monkeypatch, "engine:figures", [i], 1)
    monkeypatch.setattr(storage_clean, "MAX_ROWS", 3)
    got = storage_clean.run()
    assert got["removed"] == {"engine:figures": 3} and got["left"] == 2 and "2 more go on the next runs" in storage_clean.words(got)


def test_the_librarys_saved_searches_are_counted_as_the_feature_counts_them(fake):
    from app import library_admin, saved_searches
    got = library_admin.saved_counts()
    assert got is not None and {r["kind"] for r in got} == set(saved_searches.KINDS) and all(r["count"] == 0 for r in got)
