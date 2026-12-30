"""Lane uspage211, item 1: US theme decks gave no answer in 100 seconds. Every view worked the whole build out inside the request; one word
pattern took minutes on a long line; a build read its companies' settings one round trip each and wrote the kind's index once a company."""
import json
import threading
import time

import pytest

from app import computed, db, memguard
from app.intel import sector_metrics, theme_library, theme_routes
from app.theme_engine import served
from app.theme_engine.narrative import blurbs
from tests.test_r66e_fixes import keep, payload, w  # noqa: F401 (the stored-library fixture)


def test_a_long_line_of_plain_words_is_read_at_once():
    line = "is one of the " + "leading independent global diversified " * 12 + "providers of software and services to customers"
    began = time.monotonic()
    blurbs._only_kind(line)
    blurbs._ONLY_KIND.fullmatch(line)
    assert time.monotonic() - began < 0.5


def test_a_builds_reads_are_made_together_and_each_once(w, monkeypatch):  # noqa: F811
    for i in range(30):
        db.set_setting(f"us211:{i}", str(i))
    trips = []
    real = db.sb
    monkeypatch.setattr(db, "sb", lambda: trips.append(1) or real())
    with db.reading():
        db.prefetch_settings([f"us211:{i}" for i in range(30)])
        for _again in range(3):
            assert [db.get_setting(f"us211:{i}") for i in range(30)] == [str(i) for i in range(30)]
        assert len(trips) == 1                                 # 90 reads, one round trip
        db.set_setting("us211:3", "new")                       # a write is never hidden by the copy
        assert db.get_setting("us211:3") == "new"
    assert db.get_setting("us211:3") == "new"
    assert db.get_settings([f"us211:{i}" for i in range(4)] + ["us211:none"]) == {"us211:0": "0", "us211:1": "1", "us211:2": "2", "us211:3": "new"}


def test_a_builds_results_write_their_index_once(w, monkeypatch):  # noqa: F811
    wrote = []
    real = db.update_setting
    monkeypatch.setattr(db, "update_setting", lambda k, fn, *a, **kw: wrote.append(k) or real(k, fn, *a, **kw))
    with computed.together("theme_facts"):
        for i in range(12):
            computed.put("theme_facts", ["US", f"S{i}"], {"v": i}, label=f"S{i}", region="US")
    assert wrote.count(computed.INDEX + "theme_facts") == 1
    assert all(computed.get("theme_facts", ["US", f"S{i}"])["value"] == {"v": i} for i in range(12))
    assert len(json.loads(db.get_setting(computed.INDEX + "theme_facts"))["entries"]) >= 12


def test_the_companies_a_theme_waits_for_are_looked_up_in_one_read_of_the_index(w, monkeypatch):
    reads = []
    monkeypatch.setattr(sector_metrics, "index_entries", lambda *a: reads.append(1) or {})
    theme_routes.pending_stored("US", {"metrics_pending": [f"S{i}" for i in range(200)]})
    assert len(reads) == 1
    theme_routes.pending_stored("US", {})
    assert len(reads) == 1


def test_work_a_person_waits_for_goes_before_the_jobs_in_the_queue():
    turns, order = memguard._Turns(), []
    assert turns.acquire("now", 1)

    def job(name, first):
        assert turns.acquire(name, 10, first)
        order.append(name)
        turns.release()
    ts = []
    for name, first in (("nightly", False), ("page", True)):
        ts.append(threading.Thread(target=job, args=(name, first)))
        ts[-1].start()
        end = time.monotonic() + 5
        while turns.waiting() < len(ts) and time.monotonic() < end:
            time.sleep(0.01)
    turns.release()
    [t.join(10) for t in ts]
    assert order == ["page", "nightly"]


# ---------- the page and the deck are never built inside the request ----------
@pytest.fixture()
def slow(w, monkeypatch):  # noqa: F811
    """A stored theme whose build takes as long as `gate` is shut, as it is on the live site (READ_BEHIND on)."""
    keep("ships", payload("Ships"))
    gate, made = threading.Event(), []

    def build(r, theme, m, dive):
        gate.wait(20)
        made.append(1)
        return {"all": {**dive, "mark": f"build {len(made)}"}, "gated": None}
    from app.theme_engine import serve
    monkeypatch.setattr(serve, "dives_for", build)
    monkeypatch.setattr(serve, "served_mode", lambda r, tid: "v2")
    monkeypatch.setattr(theme_routes, "dive_of", lambda r, theme, m, *a, **k: {"sector": "Ships", "layers": [], "as_of": "2026-12-18"})
    monkeypatch.setattr(theme_routes, "BEHIND_ON", True)
    monkeypatch.setattr(theme_routes, "PAGE_WAIT", 0.2)
    theme_routes._jobs.clear()
    theme_routes._looked.clear()
    served._due.clear()
    p = theme_library.stored("IN", "ship")["payload"]
    m = {**p, "_library": "ship"}
    yield {"gate": gate, "made": made, "m": m}
    gate.set()
    for k, j in list(theme_routes._jobs.items()):
        if k[0] == "theme-page":
            j["done"].wait(20)
    theme_routes._jobs.clear()


def _ready():
    for k, j in list(theme_routes._jobs.items()):
        if k[0] == "theme-page":
            assert j["done"].wait(20) and j["state"] == "done", j


def test_a_theme_with_nothing_kept_says_preparing_in_seconds_then_is_served(slow):
    began = time.monotonic()
    with pytest.raises(theme_routes.Preparing):
        theme_routes.page_dive("IN", "ships", slow["m"], None)
    assert time.monotonic() - began < 3 and slow["made"] == []
    with pytest.raises(theme_routes.Preparing):                # a second reader joins the build at work, never starts another
        theme_routes.page_dive("IN", "ships", slow["m"], None)
    slow["gate"].set()
    _ready()
    assert theme_routes.page_dive("IN", "ships", slow["m"], None)["mark"] == "build 1" and slow["made"] == [1]


def test_a_kept_page_is_served_at_once_while_a_newer_one_is_made_behind_it(slow):
    slow["gate"].set()
    try:
        theme_routes.page_dive("IN", "ships", slow["m"], None, wait=10)
    except theme_routes.Preparing:
        pass
    _ready()
    slow["gate"].clear()
    tid = next(k[2] for k in theme_routes._jobs if k[0] == "theme-page")
    served.mark_due("IN", tid)
    theme_routes.page_dive("IN", "ships", slow["m"], None)
    began = time.monotonic()
    got = theme_routes.page_dive("IN", "ships", {**slow["m"], "_older": True}, None)
    assert got["mark"] == "build 1" and got["updating"] is True and time.monotonic() - began < 2
    slow["gate"].set()
    _ready()
    assert theme_routes.page_dive("IN", "ships", slow["m"], None)["mark"] == "build 2"


def test_a_kept_page_of_the_same_figures_is_not_built_again(slow):
    slow["gate"].set()
    theme_routes.page_dive("IN", "ships", slow["m"], None, wait=10)
    _ready()
    theme_routes._looked.clear()
    theme_routes.page_dive("IN", "ships", slow["m"], None)     # looked at behind the page
    _ready()
    assert slow["made"] == [1]


def test_a_release_builds_no_page_again_in_a_burst(slow, monkeypatch):
    """ov252: after a release (the engine's versions moved, the figures not) the kept pages are served as they are and built again one a turn,
    or at once for a deck somebody asks for."""
    slow["gate"].set()
    names = ["ships", "boats", "ferries", "tugs"]
    see = lambda n, **k: theme_routes.page_dive("IN", n, {**slow["m"], "_library": n}, None, **k)       # noqa: E731
    for n in names:
        see(n, wait=10)
    _ready()
    assert len(slow["made"]) == 4
    monkeypatch.setattr(served, "code", lambda: "the next release")
    clock = [time.time() + 3600]
    monkeypatch.setattr(theme_routes.time, "time", lambda: clock[0])
    monkeypatch.setitem(served._release, "at", 0.0)
    for _ in range(3):                                        # every theme opened, again and again
        for n in names:
            assert see(n)["mark"].startswith("build")
            _ready()
    assert len(slow["made"]) == 5
    clock[0] += served.RELEASE_GAP + 1
    got = [see(n) for n in names]
    _ready()
    assert len(slow["made"]) == 6 and all(g["mark"] for g in got)
    # a deck asked for: its theme is built at once, and the kept one is served meanwhile
    left = next(n for n in names if served.get("IN", n, True)["code"] != "the next release")
    assert see(left, asked=True)["mark"].startswith("build")
    _ready()
    assert len(slow["made"]) == 7 and served.get("IN", left, True)["code"] == "the next release"


def test_a_deck_still_being_drawn_answers_preparing_and_is_kept_for_the_next_ask(monkeypatch):
    monkeypatch.setattr(theme_routes, "BEHIND_ON", True)
    gate, key = threading.Event(), ("us211", "deck")

    def draw():
        gate.wait(20)
        theme_routes.DECK_CACHE.set(key, b"%PDF", 60)
        return b"%PDF"
    with pytest.raises(theme_routes.Preparing):
        theme_routes._file_behind(key, draw, 0.1, "Ships")
    gate.set()
    assert theme_routes._jobs[("theme-file",) + key]["done"].wait(10)
    assert theme_routes._file_behind(key, draw, 0.1, "Ships") == b"%PDF"


def test_a_deck_that_could_not_be_drawn_says_its_own_error(monkeypatch):
    monkeypatch.setattr(theme_routes, "BEHIND_ON", True)

    def draw():
        raise ValueError("a page did not fit")
    with pytest.raises(ValueError):
        theme_routes._file_behind(("us211", "broken"), draw, 5, "Ships")


def test_preparing_is_a_202_with_when_to_ask_again():
    r = theme_routes.preparing("Preparing Ships.")
    assert r.status_code == 202 and json.loads(r.body) == {"preparing": True, "retry_after": theme_routes.PAGE_RETRY, "message": "Preparing Ships."}


def test_an_older_version_of_the_engine_is_served_until_the_new_one_is_in(w):  # noqa: F811
    served.put("US", "us211-t", {"all": {"mark": 1}, "gated": {"mark": 2}}, "f", "map", now=1000.0)
    a, b = served.get("US", "us211-t", True), served.get("US", "us211-t", False)
    assert (a["dive"]["mark"], b["dive"]["mark"]) == (1, 2)
    assert not served.behind(a, "map") and served.behind(a, "another map") and served.behind({**a, "code": "old"}, "map")
    assert served.current("US", "us211-t", a, "f", now=1100.0) and not served.current("US", "us211-t", a, "g", now=1100.0)
    served.put("US", "us211-t", {"all": {"mark": 3}, "gated": None}, "f", "map")
    assert served.get("US", "us211-t", False)["dive"]["mark"] == 3
