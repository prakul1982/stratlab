"""ops20: shadow mode recorded nothing (live 12 Dec 22:41 UTC, IN hospitals, private-banks and it-services in shadow, no build for hours).

- The owner's ids were not the pages' ids (the library's names: "hospital", "private-bank", "it-service"), so no page was served in shadow:
  a choice stored under another spelling of a theme is that theme's, and a choice made now is stored under the library theme's id.
- A shadow build was refused, silently, by theme_routes.later while JOBS_MAX of the people's AI parts ran, after taking an hourly slot:
  the shadow builds have a pool of their own, a slot is taken only for a build that starts, and every attempt says what came of it.
- The engine's description index (1.27 MB compressed) was not kept: the engine's large kinds keep up to their own bound.
Fakes only: a dict for the settings table, fake builds and gates."""
import contextlib
import io
import json
import threading
import time

import pytest

from app import computed, db
from app.intel import theme_library, theme_routes
from app.theme_engine import serve, store, switch
from tests.theme_engine.test_r3c_switch import M, V1_DIVE, gate_of, kept, setup_pages, v1  # noqa: F401  (kept: the fixture)


@pytest.fixture
def jobs(monkeypatch):
    """theme_routes' jobs and the shadow budget empty, and the shadow notes cleared."""
    monkeypatch.setattr(theme_routes, "_jobs", {})
    monkeypatch.setattr(serve, "_shadow_runs", [])
    monkeypatch.setattr(serve, "_said", {})
    monkeypatch.setattr(serve, "_last", {})
    yield theme_routes._jobs


def said(fn) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn()
    return out.getvalue()


# ---------- the theme's id ----------
def test_a_choice_stored_under_another_spelling_of_a_theme_is_that_themes(kept):
    # (changed on purpose, rm199: shadow and v1 are retired, read as v2; the spellings are shown with the rollback, last_good)
    kept[switch.SETTING] = json.dumps({"themes": {"IN:hospitals": {"mode": "last_good", "at": "2026-12-12T22:41:10+00:00"},
                                                  "IN:private-banks": {"mode": "last_good", "at": "2026-12-12T22:41:11+00:00"},
                                                  "IN:it-services": {"mode": "last_good", "at": "2026-12-12T22:41:11+00:00"}}})
    switch.forget()
    # the pages' ids: serve.theme_id of the library's names
    for name in ("hospital", "private bank", "it service"):
        tid = serve.theme_id(name, {"_library": name})
        assert switch.resolve("IN", tid, {})[:2] == ("last_good", "theme"), tid
    assert switch.resolve("US", "hospital", {})[0] == "v2"                      # another market's theme is not this one
    assert switch.resolve("IN", "hospital-chain", {})[0] == "v2"                # nor another theme
    # the newest choice among the spellings wins (the owner's v2 for "hospital" a second after "hospitals"; a stored "shadow" reads as v2)
    kept[switch.SETTING] = json.dumps({"themes": {"IN:hospitals": {"mode": "last_good", "at": "2026-12-12T22:41:10+00:00"},
                                                  "IN:hospital": {"mode": "shadow", "at": "2026-12-12T22:41:11+00:00"}}})
    switch.forget()
    assert switch.resolve("IN", "hospital", {})[0] == "v2" and switch.resolve("IN", "hospitals", {})[0] == "v2"


def test_a_choice_made_now_is_stored_under_the_library_themes_id_and_replaces_the_other_spellings(kept, monkeypatch):
    # (changed on purpose, rm199: the modes are v2 and last_good; a retired one is stored as v2)
    kept[switch.SETTING] = json.dumps({"themes": {"IN:private-banks": {"mode": "last_good", "at": "2026-12-12T22:41:11+00:00"}}})
    switch.forget()
    asked = []
    monkeypatch.setattr(theme_library, "find", lambda r, q: asked.append((r, q)) or ({"name": "private bank"} if "bank" in q else None))
    line = switch.set_mode("theme", "v2data", "IN", "private-banks", by="owner@example.com")
    assert asked == [("IN", "private banks")]
    assert line["theme_id"] == "private-bank" and line["asked"] == "private-banks" and line["from"] == "last_good" and line["to"] == "v2"
    assert set(json.loads(kept[switch.SETTING])["themes"]) == {"IN:private-bank"}
    assert switch.resolve("IN", "private-bank", {})[:2] == ("v2", "theme")
    # an id no library theme has is stored as given (and no "asked")
    line = switch.set_mode("theme", "shadow", "IN", "batteries")
    assert line["theme_id"] == "batteries" and "asked" not in line


# ---------- the shadow build: its own pool, its budget, its line ----------
def test_a_shadow_build_starts_while_the_peoples_ai_parts_fill_jobs_max_and_one_runs_at_a_time(jobs):
    for i in range(theme_routes.JOBS_MAX):
        jobs[("map", "IN", f"t{i}")] = {"state": "running", "message": "", "code": "", "at": time.time(), "done": threading.Event()}
    gate = threading.Event()
    ran = []
    j = theme_routes.later(("engine-shadow", "IN", "a", 1), lambda: ran.append("a") or gate.wait(10), wait=0)
    assert j["state"] == "running" and theme_routes.running("engine-shadow") == 1 and theme_routes.running() == theme_routes.JOBS_MAX
    second = theme_routes.later(("engine-shadow", "IN", "b", 1), lambda: ran.append("b"), wait=0)
    assert second["code"] == "busy" and ("engine-shadow", "IN", "b", 1) not in jobs        # refused: its pool is full
    assert theme_routes.later(("map", "IN", "new"), lambda: None, wait=0)["code"] == "busy"  # the people's parts still bounded by JOBS_MAX
    gate.set()
    j["done"].wait(10)
    assert ran == ["a"] and j["state"] == "done"


def test_a_part_that_said_why_it_failed_is_marked_failed_without_the_generic_line(jobs):
    def work():
        raise theme_routes.Logged("failed after 3s: KeyError: 'x'")
    out = said(lambda: theme_routes.later(("engine-shadow", "IN", "a", 1), work, wait=5))
    j = jobs[("engine-shadow", "IN", "a", 1)]
    assert j["state"] == "failed" and "KeyError" in j["message"] and "AI part failed" not in out


def test_each_shadow_attempt_says_in_one_line_what_came_of_it(kept, jobs, monkeypatch):
    readers = setup_pages(monkeypatch)
    monkeypatch.setattr(switch, "doc_gate", gate_of(grade="A"))
    switch.set_mode("theme", "shadow", "IN", "batteries")
    st = store.Store(store.MemoryBackend())
    out = said(lambda: serve.shadow("IN", "Batteries", M, V1_DIVE, st, readers, wait=60))
    lines = [x for x in out.splitlines() if x.startswith("theme engine shadow:")]
    assert len(lines) == 1 and lines[0].startswith("theme engine shadow: IN batteries: built in ")
    # (changed on purpose, rm199: the build is graded on its own; no v1 grade beside it)
    assert "graded A" in lines[0] and ": passed" in lines[0] and "v1" not in lines[0] and "streak 1" in lines[0]
    assert serve.shadow_status("IN", "batteries")["outcome"] == "built"
    switch.forget()
    assert switch.states()["IN:batteries"]["builds"]
    # the same map built within the hour: not started again, and no slot taken for it
    n = len(serve._shadow_runs)
    assert said(lambda: serve.shadow("IN", "Batteries", M, V1_DIVE, st, readers, wait=60)) == "" and len(serve._shadow_runs) == n
    # a build that fails says why, where, once
    monkeypatch.setattr(serve, "build", lambda *a, **k: {}["boom"])
    out = said(lambda: serve.shadow("IN", "Batteries", {**M, "generated_at": 7}, V1_DIVE, st, readers, wait=60))
    # (changed on purpose, ov252: the engine's own line of every build that crashed, engine_watch, stands beside the shadow's)
    lines = [x for x in out.splitlines() if "batteries" in x and not x.startswith("engine: ")]
    assert len(lines) == 1 and "failed after" in lines[0] and "KeyError: 'boom'" in lines[0] and " at test_ops20_shadow.py:" in lines[0]
    assert "AI part failed" not in out and serve.shadow_status("IN", "batteries")["outcome"] == "failed"
    assert jobs[("engine-shadow", "IN", "batteries", 7)]["state"] == "failed"


def test_a_build_not_started_says_why_once_and_takes_no_slot(jobs, monkeypatch):
    started = []
    monkeypatch.setattr(theme_routes, "later", lambda key, work, wait=None: started.append(key) or {"state": "running"})
    jobs[("engine-shadow", "IN", "other", 1)] = {"state": "running", "message": "", "code": "", "at": time.time(), "done": threading.Event()}
    out = said(lambda: [serve.shadow("IN", "Batteries", M, V1_DIVE, store.Store(store.MemoryBackend())) for _ in range(3)])
    assert out.count("not started: another background build is running") == 1 and started == [] and serve._shadow_runs == []
    jobs.clear()
    serve._shadow_runs[:] = [time.time()] * serve.SHADOW_PER_HOUR
    out = said(lambda: serve.shadow("IN", "Batteries", M, V1_DIVE, store.Store(store.MemoryBackend())))
    assert f"not started: {serve.SHADOW_PER_HOUR} background builds started this hour already" in out and started == []      # (changed on purpose, admin209: Admin shows these words now; "shadow" named a mode rm199 removed)
    serve._shadow_runs[:] = []
    serve.shadow("IN", "Batteries", M, V1_DIVE, store.Store(store.MemoryBackend()))
    assert started == [("engine-shadow", "IN", "batteries", 0)] and len(serve._shadow_runs) == 1


# ---------- what the build keeps ----------
def test_the_engines_description_index_and_models_are_kept_up_to_their_own_bound(monkeypatch):
    d: dict = {}
    monkeypatch.setattr(db, "get_setting", d.get)
    monkeypatch.setattr(db, "set_setting", d.__setitem__)
    monkeypatch.setattr(db, "update_setting", lambda key, fn, tries=10: d.__setitem__(key, fn(d.get(key))) or d[key])
    computed.reset_for_tests()
    be = store.ComputedBackend()
    st = store.Store(be)
    import random
    rnd = random.Random(7)
    words = ["".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(8)) for _ in range(4000)]
    value = {"docs": {f"S{i}": " ".join(rnd.choice(words) for _ in range(60)) for i in range(2500)}}       # ~1 MB+ compressed
    st.put("universe", ["index", "IN"], value, label="description index IN", region="IN")
    kept_text = [v for k, v in d.items() if k.startswith("cres:engine:universe:")]
    assert kept_text and len(kept_text[0]) > computed.ENTRY_MAX and len(be.spill) == 0
    assert st.get("universe", ["index", "IN"]) == value
    assert computed.entry_max("engine:universe") == computed.entry_max("engine:model") == 4 * 1024 * 1024
    assert computed.entry_max("engine:gates") == computed.ENTRY_MAX
