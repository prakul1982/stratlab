"""rel223, from the minute after the deploy of 24 Dec 2026, 17:11 UTC: every request took 6 to 30 seconds and nothing said why. What freezes the
process is watched from its first second, and Python's own collections are timed and treated like ours."""
import gc
import inspect

import pytest

from app import main, memguard


@pytest.fixture
def auto(monkeypatch):
    monkeypatch.setattr(memguard, "_auto", {"began": None, "n": 0, "total_s": 0.0, "slowest_s": 0.0, "due": False, "said_s": 0.0})
    monkeypatch.setattr(memguard, "_gc_state", {"frozen": False, "deep_at": 0.0, "full_s": 0.0, "slowest_s": 0.0, "deep_s": None})
    yield memguard._auto
    gc.unfreeze()


def _pass(monkeypatch, took, generation=2):
    """One collection as Python reports it, `took` seconds long."""
    t = iter([100.0, 100.0 + took])
    monkeypatch.setattr(memguard.time, "perf_counter", lambda: next(t))
    memguard._on_gc("start", {"generation": generation})
    memguard._on_gc("stop", {"generation": generation})
    monkeypatch.undo()


def test_pythons_own_slow_collection_sets_its_survivors_aside_and_a_quick_one_does_not(auto):
    with pytest.MonkeyPatch.context() as m:
        _pass(m, 0.05)
    assert auto["n"] == 1 and not auto["due"] and not memguard.settle_gc()
    before = gc.get_freeze_count()
    with pytest.MonkeyPatch.context() as m:
        _pass(m, 1.5)
    assert auto["due"] and memguard.settle_gc()
    assert gc.get_freeze_count() > before and memguard._gc_state["frozen"]
    assert not memguard.settle_gc()                      # once for each slow pass


def test_a_young_collection_is_not_timed(auto):
    with pytest.MonkeyPatch.context() as m:
        _pass(m, 5.0, generation=1)
    assert auto["n"] == 0 and not auto["due"]


def test_the_seconds_spent_collecting_are_said_as_they_grow(auto, capsys):
    for took in (1.2, 1.3, 0.4):
        with pytest.MonkeyPatch.context() as m:
            _pass(m, took)
        memguard.settle_gc()
    out = capsys.readouterr().out
    assert out.count("whole collections since the start") == 1 and "2.5s spent in 2" in out
    assert memguard.status()["collections"]["all"] == {"n": 3, "total_s": 2.9, "slowest_s": 1.3}


def test_a_real_collection_is_noted_once_the_watch_is_on(auto):
    had = memguard._on_gc in gc.callbacks
    memguard.watch_gc()
    memguard.watch_gc()
    try:
        assert gc.callbacks.count(memguard._on_gc) == 1
        n = auto["n"]
        gc.collect()
        assert auto["n"] >= n + 1 and auto["slowest_s"] > 0
    finally:
        if not had:
            gc.callbacks.remove(memguard._on_gc)


def test_the_freeze_watch_starts_before_anything_else_and_not_with_the_leaders_jobs():
    start = inspect.getsource(main.lifespan)
    assert 0 < start.index('"stall-watch"') < start.index("maindb.start()")
    assert "stall-watch" not in inspect.getsource(main.start_jobs)
