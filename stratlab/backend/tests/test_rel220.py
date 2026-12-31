"""rel220, from the scheduled checks of 24 Dec 2026: the clean-up that stopped the site for seconds, the alert mailed again after every
restart, and the "market data is offline" mail an hour before the morning's login."""
import gc
from datetime import datetime, timedelta, timezone

import pytest

from app import autofix, main, memguard

T0 = datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)
IPO = "1 filing with the regulators has no exchange listing yet; looked for again each day."


@pytest.fixture
def fresh(monkeypatch):
    monkeypatch.setattr(memguard, "_gc_state", {"frozen": False, "deep_at": 0.0, "full_s": 0.0, "slowest_s": 0.0, "deep_s": None})
    # a test that starts the app leaves its watcher thread running: with SLOW_COLLECT_S at 0 here it would set the heap aside at its own moment
    monkeypatch.setattr(memguard, "_auto", {**memguard._auto, "due": False})
    # nor by the memory of the run it is part of: late in a long run the process is past the mark that brings the pass forward (31 Dec 2026)
    monkeypatch.setattr(memguard, "rss_mb", lambda: 500.0)
    monkeypatch.setattr(memguard, "market_hours", lambda at=None: False)      # mem253: in India's market hours the pass waits (test_mem253); not by the clock of the machine here
    watched = memguard._on_gc in gc.callbacks
    if watched:
        gc.callbacks.remove(memguard._on_gc)           # in place: the interpreter keeps this very list
    yield memguard._gc_state
    gc.unfreeze()
    if watched:
        memguard.watch_gc()


def test_a_slow_collection_sets_what_outlives_it_aside_and_the_next_walks_only_the_new(fresh, monkeypatch):
    monkeypatch.setattr(memguard, "SLOW_COLLECT_S", 0.0)
    kept = [{"row": i, "cells": [i, str(i)]} for i in range(400_000)]
    first = memguard.collect()
    assert fresh["frozen"] and gc.get_freeze_count() > 400_000
    again = min(memguard.collect() for _ in range(3))
    assert again < first / 5, f"{first:.3f}s, then {again:.3f}s"
    assert len(kept) == 400_000


def test_a_quick_collection_sets_nothing_aside(fresh, monkeypatch):
    monkeypatch.setattr(memguard, "SLOW_COLLECT_S", 60.0)
    before = gc.get_freeze_count()
    memguard.collect()
    assert not fresh["frozen"] and gc.get_freeze_count() == before


def test_a_cycle_set_aside_is_freed_by_the_whole_pass_when_nobody_is_on_the_site(fresh, monkeypatch):
    import weakref

    class Node:
        pass
    monkeypatch.setattr(memguard, "SLOW_COLLECT_S", 0.0)
    a, b = Node(), Node()
    a.other, b.other = b, a
    gone = weakref.ref(a)
    memguard.collect()
    del a, b
    memguard.collect()
    assert gone() is not None                                              # set aside: a cycle waits for the whole pass
    due = memguard.DEEP_EVERY + 1
    monkeypatch.setattr(memguard, "_last_person", [due - 10])
    assert memguard.deep_collect(due) is None                              # someone is on the site
    monkeypatch.setattr(memguard, "_last_person", [due - memguard.PEOPLE_FOR - 1])
    assert memguard.deep_collect(due - 10) is None                         # not due yet
    assert memguard.deep_collect(due) is not None and gone() is None
    assert memguard.deep_collect(due + 60) is None                         # and not again until the next is due


def test_the_whole_pass_runs_within_a_day_however_busy_the_site(fresh, monkeypatch):
    fresh["frozen"] = True
    now = memguard.DEEP_LATEST + 1
    monkeypatch.setattr(memguard, "_last_person", [now])
    assert memguard.deep_collect(now) is not None


def test_memory_that_has_grown_brings_the_whole_pass_forward(fresh, monkeypatch):
    """Release 242: 0.9 GB to 2.2 GB in 2 h 15 min, a run too short for the pass that comes every 6 hours."""
    m = memguard
    fresh["frozen"] = True
    grown, now = m.SOFT_MB + m.GROWN_MB + 1, m.GROWN_EVERY + 1
    monkeypatch.setattr(m, "_last_person", [now - m.PEOPLE_FOR - 1])
    assert not m.deep_due(now, m.SOFT_MB + m.GROWN_MB)                      # not grown enough
    assert not m.deep_due(m.GROWN_EVERY - 1, grown)                         # one was just taken
    assert m.deep_due(now, grown)
    monkeypatch.setattr(m, "_last_person", [now])
    assert not m.deep_due(now, grown)                                       # someone is on the site
    monkeypatch.setattr(m, "_last_person", [m.GROWN_LATEST])
    assert m.deep_due(m.GROWN_LATEST, grown)                                # but not for ever
    monkeypatch.setattr(m, "rss_mb", lambda: 1700.0)
    assert m.deep_collect(m.GROWN_LATEST, grown) is not None
    fresh["frozen"], later = True, 2 * m.GROWN_LATEST
    assert not m.deep_due(later, 1700.0 + m.GROWN_MB) and m.deep_due(later, 1700.0 + m.GROWN_MB + 1)      # what stays is the new measure


def test_pages_set_aside_while_read_are_given_back(fresh, monkeypatch):
    """The leak itself: a slow pass that ends while a page is being read keeps the parsed page, all cycles, until the whole pass."""
    import weakref

    from bs4 import BeautifulSoup
    html, gone = "<table>" + "<tr><td><a href='x'>1</a></td></tr>" * 50 + "</table>", []
    for _ in range(5):
        page = BeautifulSoup(html, "html.parser")
        gone.append(weakref.ref(page.table))
        memguard._auto["due"] = True
        assert memguard.settle_gc()
        del page
    gc.collect()
    assert all(g() is not None for g in gone)
    monkeypatch.setattr(memguard, "_last_person", [0.0])
    assert memguard.deep_collect(memguard.GROWN_EVERY + memguard.PEOPLE_FOR, memguard.SOFT_MB + memguard.GROWN_MB + 1) is not None
    assert not any(g() is not None for g in gone)


def test_the_census_lists_what_was_set_aside_too(fresh, monkeypatch):
    class Held:
        pass
    monkeypatch.setattr(memguard, "SLOW_COLLECT_S", 0.0)
    held = [Held() for _ in range(5000)]
    memguard.collect()
    assert memguard.census(top=10_000)["objects"] >= len(held)
    assert not fresh["frozen"]
    assert set(memguard.status()["collections"]) == {"full_s", "slowest_s", "deep_s", "frozen", "all"}


def test_the_watcher_cannot_set_the_heap_aside_while_the_census_lists_it(fresh, monkeypatch):
    real, free = gc.get_objects, []
    monkeypatch.setattr(gc, "get_objects", lambda *a, **k: (free.append(memguard._gc_lock.acquire(blocking=False)), real(*a, **k))[1])
    fresh["frozen"] = True
    assert memguard.census()["objects"] > 0
    assert free == [False] and not memguard._gc_lock.locked()


def _sweeps():
    sent = []
    fix = lambda: None                                          # noqa: E731
    check = lambda problem, **kw: autofix.Check(id="job:ipo", name="IPOs", problem=problem, fix=None if kw.get("owner_only") else fix, **kw)      # noqa: E731
    return sent, check, (lambda s, t: sent.append(s) or True), (lambda c: (True, ""))


def _until_mailed(check, st, t, send, run, **kw):
    for _ in range(40):
        t += timedelta(minutes=10)
        st = autofix.sweep([check(IPO, **kw)], t, st, send, run)
    return st, t


def test_a_problem_that_a_restart_hid_for_a_while_is_mailed_once():
    sent, check, send, run = _sweeps()
    st, t = _until_mailed(check, autofix._empty(), T0, send, run)
    assert len(sent) == 1
    st = autofix.sweep([check(None)], t + timedelta(minutes=10), st, send, run)          # the server restarted: the job has no status yet
    assert not st["open"]
    st, t = _until_mailed(check, st, t + timedelta(hours=1), send, run)
    assert len(sent) == 1 and st["open"]["job:ipo"]["escalated"]                         # listed in Admin again, not mailed again
    st = autofix.sweep([check(None)], t + timedelta(minutes=10), st, send, run)
    st, t = _until_mailed(check, st, t + timedelta(hours=14), send, run)
    assert len(sent) == 2                                                                # gone for longer: it is a new problem


def test_a_check_only_the_owner_can_fix_is_mailed_each_time_it_comes_back():
    sent, check, send, run = _sweeps()
    st = autofix.sweep([check(IPO, owner_only=True)], T0, autofix._empty(), send, run)
    st = autofix.sweep([check(None, owner_only=True)], T0 + timedelta(hours=1), st, send, run)
    autofix.sweep([check(IPO, owner_only=True)], T0 + timedelta(hours=2), st, send, run)
    assert len(sent) == 2


def test_a_state_kept_before_this_release_still_loads():
    old = {"open": {}, "history": [], "mail": {"day": None, "sent": 0}}
    sent, check, send, run = _sweeps()
    st = autofix.sweep([check(IPO)], T0, old, send, run)
    assert not autofix.sweep([check(None)], T0 + timedelta(hours=1), st, send, run)["open"]


@pytest.mark.parametrize("at, mails", [("2026-12-24T01:31:00+00:00", False), ("2026-12-24T03:30:00+00:00", True), ("2026-12-24T11:20:00+00:00", True)])
def test_market_data_waiting_for_the_mornings_login_is_not_an_alert(at, mails):
    """7:01 IST is before the day's login (8:00 IST); at 9:00 and 16:50 the same line is a real fault."""
    line = "Error (KiteNotReady): Market data is offline. The admin needs to complete today's data login."
    out = {"at": at, "checks": [{"name": "Sector rotation: IN", "state": "fail", "detail": line}, {"name": "Fine", "state": "pass", "detail": "ok"}]}
    assert bool(main.platform_issue(out, ["Sector rotation: IN"]).problem) is mails
