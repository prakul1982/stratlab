"""Live 13 Dec 08:07 UTC: three shadow themes opened together, only the first built; the others' attempts said "another shadow build is
running" and were dropped, so their grades stayed hours old. A theme asked for while a build runs now waits in a short queue (one entry a
theme, at most PENDING_MAX) and starts when the running build ends: still one build at a time, and none lost. Fakes only."""
import threading
import time

import pytest

from app.intel import theme_routes
from app.theme_engine import serve


@pytest.fixture
def clean(monkeypatch):
    monkeypatch.setattr(theme_routes, "_jobs", {})
    monkeypatch.setattr(serve, "_shadow_runs", [])
    monkeypatch.setattr(serve, "_said", {})
    monkeypatch.setattr(serve, "_last", {})
    monkeypatch.setattr(serve, "_pending", serve.collections.OrderedDict())
    yield


def m_of(name):
    return {"_library": name, "generated_at": 1}


def test_a_theme_asked_for_while_another_builds_is_queued_and_starts_after_it(clean, monkeypatch):
    started = []
    busy = {"n": 1}
    monkeypatch.setattr(theme_routes, "running", lambda pool: busy["n"])
    monkeypatch.setattr(theme_routes, "later", lambda key, work, wait=None: started.append(key) or {"state": "running"})
    for name in ("private bank", "it service", "private bank"):           # asked twice: one entry, the newest read
        serve.shadow("IN", name, m_of(name), {}, store=object())
    assert started == [] and [k[1] for k in serve._pending] == ["it-service", "private-bank"]
    busy["n"] = 0                                                           # the running build ended
    serve._drain()
    assert started == [("engine-shadow", "IN", "it-service", 1)] and list(serve._pending) == [("IN", "private-bank")]
    serve._drain()
    assert started[-1] == ("engine-shadow", "IN", "private-bank", 1) and not serve._pending


def test_the_queue_keeps_at_most_its_bound_the_oldest_dropped(clean, monkeypatch):
    monkeypatch.setattr(theme_routes, "running", lambda pool: 1)
    monkeypatch.setattr(theme_routes, "later", lambda *a, **k: pytest.fail("nothing starts while the pool is busy"))
    names = [f"theme {i}" for i in range(serve.PENDING_MAX + 2)]
    for n in names:
        serve.shadow("IN", n, m_of(n), {}, store=object())
    assert len(serve._pending) == serve.PENDING_MAX
    assert [k[1] for k in serve._pending] == [serve.theme_id(n, m_of(n)) for n in names[-serve.PENDING_MAX:]]


def test_a_finished_build_starts_the_next_queued_one(clean, monkeypatch):
    ran = []
    calls = []
    monkeypatch.setattr(theme_routes, "running", lambda pool: 0)

    threads = []

    def later(key, work, wait=None):
        calls.append(key)

        def run():
            try:
                work()
            except Exception:
                pass                                    # the fake build stops each one; only the order matters here
        t = threading.Thread(target=run, daemon=True)
        t.start()                                       # started before it is listed: the drain timer's thread can add one while
        threads.append(t)                               # the test joins the list, and an unstarted thread can't be joined
        return {"state": "running"}
    monkeypatch.setattr(theme_routes, "later", later)
    monkeypatch.setattr(serve, "build", lambda *a, **k: ran.append(a[1]) or (_ for _ in ()).throw(RuntimeError("stop here")))
    serve._queue("IN", "it service", m_of("it service"), {}, object(), None)
    serve.shadow("IN", "hospital", m_of("hospital"), {}, store=object(), readers=[object()])
    deadline = time.time() + 10
    while len(calls) < 2 and time.time() < deadline:
        time.sleep(0.05)
    for t in threads:
        t.join(10)
    time.sleep(1.5)                                     # the last build's drain timer: nothing left to start
    assert [c[2] for c in calls] == ["hospital", "it-service"] and not serve._pending
