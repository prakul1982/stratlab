"""speed260: the first open of a page after a restart (live, 31 Dec 2026: a stored theme of 87 companies answered after 12 seconds)."""
import json
import sys
import threading
import time

import pytest

from app import db, engine_door, leader, memguard, screens
from app.intel import theme_routes
from app.theme_engine import served
from tests.test_r66e_fixes import keep, payload, w  # noqa: F401 (the stored-library fixture)
from tests.test_us211_speed import _ready, slow  # noqa: F401


def _done(kind):
    for k, j in list(theme_routes._jobs.items()):
        if k[0] == kind:
            assert j["done"].wait(20), k


@pytest.fixture()
def older(slow, monkeypatch):  # noqa: F811
    """A theme's page kept under an earlier release's checks; today's take as long as `look` is shut and answer `passes`."""
    from app.theme_engine import serve
    build = serve.dives_for
    monkeypatch.setattr(serve, "dives_for", lambda *a: {k: d and {**d, "docspec_web": {"sections": []}, "engine_plan": "all"} for k, d in build(*a).items()})
    slow["gate"].set()
    theme_routes.page_dive("IN", "ships", slow["m"], None, wait=10)
    _ready()
    tid = next(k[2] for k in theme_routes._jobs if k[0] == "theme-page")
    entry = served.get("IN", tid, True)
    real_put = served.Store().backend.put
    real_put(served.KIND, served._key("IN", tid, "all"), served._pack({**entry, "check": "an earlier release's"}), label=tid, region="IN")
    look, state, looked = threading.Event(), {"passes": True}, []
    served._unfit.clear()

    def fit(r, t, e, ok=True, store=None):
        if e.get("check") == engine_door.check_key():
            return True
        look.wait(20)
        looked.append(threading.current_thread().name)
        if state["passes"]:
            e["check"] = engine_door.check_key()
            real_put(served.KIND, served._key(r, t, "all"), served._pack(e), label=t, region=r)
            return True
        served._unfit[(r, t, "all")] = (e.get("built"), engine_door.check_key())
        return False
    monkeypatch.setattr(served, "fit", fit)
    yield {**slow, "look": look, "state": state, "looked": looked, "tid": tid, "see": lambda **k: theme_routes.page_dive("IN", "ships", slow["m"], None, **k)}
    look.set()
    _done("theme-check")
    served._unfit.clear()


def test_a_page_kept_under_earlier_checks_is_shown_at_once_and_looked_at_behind(older):
    began = time.monotonic()
    got = older["see"]()
    assert got["mark"] == "build 1" and got["checking"] is True and time.monotonic() - began < 2 and older["looked"] == []
    older["see"]()                                             # a second reader joins the look at work
    older["look"].set()
    _done("theme-check")
    assert older["looked"] == ["theme-ai"]                     # once, never on a request's thread
    got = older["see"]()
    assert got["mark"] == "build 1" and "checking" not in got and older["made"] == [1]


def test_a_kept_page_that_fails_todays_checks_is_made_again_and_never_shown_after(older):
    older["state"]["passes"] = False
    older["gate"].clear()
    older["see"]()
    older["look"].set()
    _done("theme-check")
    with pytest.raises(theme_routes.Preparing):                # the kept one, of the same figures, is not what is shown meanwhile
        older["see"]()
    older["gate"].set()
    _done("theme-page")
    assert older["see"]()["mark"] == "build 2" and older["made"] == [1, 1]


def test_a_file_asked_for_waits_for_todays_checks(older):
    older["look"].set()
    assert "checking" not in older["see"](asked=True) and older["looked"] == [threading.current_thread().name]


def test_a_page_still_being_looked_at_is_not_kept_as_a_ready_answer(older, monkeypatch):
    kept = []
    monkeypatch.setattr(theme_routes, "_keep_ready", lambda *a: kept.append(1))
    monkeypatch.setattr(theme_routes, "_ready_key", lambda *a: ("k",) * 7)
    monkeypatch.setattr(theme_routes, "checked", lambda r, t, m: m)
    monkeypatch.setattr(theme_routes, "with_descriptions", lambda r, m: m)
    ask = lambda: json.loads(theme_routes.theme_dive("ships", "IN", profile={"id": "p", "_plan": "pro"}).body)       # noqa: E731
    assert ask()["checking"] is True and kept == []
    older["look"].set()
    _done("theme-check")
    assert "checking" not in ask() and kept == [1]


def test_the_kept_pages_are_looked_at_once_a_set_of_checks(older, monkeypatch):
    older["look"].set()
    monkeypatch.setattr(leader, "leading", lambda: False)
    assert theme_routes.check_kept_pages(pause=0) == 0 and older["looked"] == []       # another process has the jobs
    monkeypatch.setattr(leader, "leading", lambda: True)
    assert theme_routes.check_kept_pages(pause=0) == 1 and len(older["looked"]) == 1
    monkeypatch.setattr(served, "get", lambda *a, **k: pytest.fail("read again"))
    assert theme_routes.check_kept_pages(pause=0) == 0


def test_the_first_readers_of_an_index_share_one_read(w, monkeypatch):  # noqa: F811
    db.set_setting(screens.INDEX_KEY + "US", json.dumps({"region": "US", "at": None, "rows": [{"symbol": "AAA", "name": "A", "market_cap": 1.0}]}))
    with screens._mem_lock:
        screens._mem.pop("US", None)
    reads, real, go = [], screens._read_index_now, threading.Event()
    monkeypatch.setattr(screens, "_read_index_now", lambda r: (reads.append(r), go.wait(5), real(r))[2])
    got = []
    ts = [threading.Thread(target=lambda: got.append(screens.load_index("US"))) for _ in range(4)]
    [t.start() for t in ts]
    time.sleep(0.2)
    go.set()
    [t.join(10) for t in ts]
    assert reads == ["US"] and len(got) == 4 and all(g is got[0] for g in got) and got[0]["rows"][0]["symbol"] == "AAA"


def test_a_page_waits_little_for_the_interpreter(monkeypatch):
    was = sys.getswitchinterval()
    try:
        assert was == pytest.approx(memguard.SWITCH_EVERY)          # set as the app is loaded
        monkeypatch.setenv("SWITCH_TUNE", "0")
        assert memguard.tune_switching() is False
    finally:
        sys.setswitchinterval(was)
