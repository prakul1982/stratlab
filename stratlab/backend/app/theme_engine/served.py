"""us211: what a theme's page and decks are served from (the live site, 23 Dec: GET /research/theme-dive for US software, and the decks of
semiconductors, regional banks and medical devices, gave no answer in 100 seconds: every view worked the whole engine build, its grade and
its page out again inside the request).

The dive a build ends with (serve.dives_for: the best version that passes, with its web page) is kept here, one entry a theme, market and
plan variant, written over in place: "all", and "gated" (plan_gate: without business updates and document reads) when the model holds such
figures. A request reads the entry (some hundred kilobytes, compressed) and never builds; the build is made behind it, one at a time in the
memory guard's turn (theme_routes.page_dive), when nothing is kept yet, when the theme's map or the engine's versions have moved, and at most
every LOOK_EVERY seconds to see whether anything else has. An entry made under earlier versions is still served until the new one is in: it
passed the checks of its day."""
from __future__ import annotations

import threading
import time

from .. import engine_door, engine_watch, refigured
from . import hashing, versions
from .store import Store, _pack, _unpack

KIND = "engine:served"
LOOK_EVERY = 15 * 60.0           # seconds between two looks, behind a page's view, at whether a kept page's inputs have moved
REBUILD_AFTER = 12 * 3600.0      # a kept page whose dive has not moved is built again after this long all the same: the figures an engine
#                                  build reads beside the dive (business updates, document reads, filed lines) are not in the dive


# ov252 (the live server near its monthly limit, its memory tight): a release that moves the engine's versions leaves every kept theme behind at
# once, and each was built again as soon as somebody opened its page. Now a page whose only news is the release waits for a turn, one theme every
# RELEASE_GAP seconds, and is served as it was kept meanwhile; a deck, guide or workbook someone asks for is built when it is asked for
RELEASE_GAP = 300.0
_release: dict = {"at": 0.0}


def release_turn(now: float | None = None) -> bool:
    """Whether a kept page made under an earlier release may be built again behind a view now; taking the turn starts the next wait."""
    now = time.time() if now is None else now
    if now - _release["at"] < RELEASE_GAP:
        return False
    _release["at"] = now
    return True


_due: set = set()                 # (market, theme id): a background build has kept something the next build reads (serve.shadow)


def mark_due(r: str, tid: str) -> None:
    if len(_due) < 500:
        _due.add((r, tid))


def code() -> str:
    """The versions an entry is made under."""
    return hashing.content_hash(versions.STAGE_VERSION)


def fingerprint(dive: dict, mode: str) -> str:
    """What a build is made from, as far as the page's dive says it."""
    return hashing.content_hash({"dive": dive, "mode": mode, "code": code()})


def _key(r: str, tid: str, variant: str) -> str:
    return f"{r}:{tid}:{variant}"


def _read(store, r: str, tid: str, variant: str) -> dict | None:
    got = _unpack(store.backend.get(KIND, _key(r, tid, variant)))
    return got if isinstance(got, dict) and isinstance(got.get("dive"), dict) else None


def get(r: str, tid: str, ok: bool, store=None) -> dict | None:
    """The entry for a viewer whose plan includes the gated figures (`ok`) or not: {"dive", "built", "of", "code", "map", "mode", "gated"}."""
    store = store if store is not None else Store()
    if not ok and (cut := _read(store, r, tid, "gated")) is not None:
        return None if refigured.old_dive(r, cut["dive"]) else cut
    got = _read(store, r, tid, "all")
    if got is not None and refigured.old_dive(r, got["dive"]):
        return None                        # Release 261: made from a company's figures that today's rules read otherwise: made again first, never shown meanwhile
    return got if got is not None and (ok or not got.get("gated")) else None


def put(r: str, tid: str, dives: dict, of: str, stamp, mode: str = "v2", store=None, now: float | None = None) -> None:
    store = store if store is not None else Store()
    now = time.time() if now is None else now
    for variant, dive in dives.items():
        if dive is None:                    # no gated figure in this build: every plan is served "all", and an older cut of it goes
            store.backend.drop(KIND, _key(r, tid, variant))
            continue
        entry = {"dive": dive, "built": now, "of": of, "code": code(), "check": engine_door.check_key(), "map": stamp, "mode": mode, "gated": dives.get("gated") is not None}
        store.backend.put(KIND, _key(r, tid, variant), _pack(entry), label=tid, region=r)
    _due.discard((r, tid))


_fit_lock = threading.Lock()
_unfit: dict = {}                 # (market, theme id, plan variant) -> (the entry's time, today's checks) found not to pass (bounded)


def fit(r: str, tid: str, entry: dict, ok: bool = True, store=None) -> bool:
    """ov252 (one door): whether a kept page passes today's checks. One kept since they last changed did when it was made. An older one is checked
    once, on the model it was made from (its totals and medians worked out again, its page's words and figures; under a second, one at a time), and then
    says so; one that fails, or whose model can't be read any more, is not served: it is built again. Never raises."""
    now, dive = engine_door.check_key(), entry.get("dive") or {}
    if entry.get("check") == now or not dive.get("docspec_web"):
        return True
    variant = "gated" if dive.get("engine_plan") == "gated" else "all"
    k, at = (r, tid, variant), (entry.get("built"), now)
    with _fit_lock:
        if _unfit.get(k) == at:
            return False
        store = store if store is not None else Store()
        try:
            from . import plan_gate
            from .contracts import model_from_json
            from .gates import figures as F
            from .gates.run import run_docs
            raw = store.get_model(dive.get("engine_key") or "")
            if raw is None:
                raise LookupError("its model is not kept any more")
            model = plan_gate.for_viewer(model_from_json(raw), variant == "all", store)
            docs = {"web": dive["docspec_web"]}
            bad = [f for f in F.check(model, {}) + run_docs(model, docs, scenes=dive.get("scenes")).findings + engine_door.spec_faults("web", docs["web"])
                   if engine_door.blocks(f)]
            if not bad:
                entry["check"] = now
                store.backend.put(KIND, _key(r, tid, variant), _pack(entry), label=tid, region=r)
                engine_watch.passed("theme", r, tid, part="kept page")
                return True
            # Release 261 ("prints '$5 m', the model gives '$4.5 m'", 26 lines of one theme): the page passed C1 on this very model when it was made, so a C1
            # now is a figure this release prints another way (docs/fmt.py, one rule for the page, the deck and the workbook), not a wrong one: the page is
            # built again without a word to Admin
            # Release 266: nor with any other finding. The rules grew since it was made, and the new build's own checks say what is wrong with it, if anything is
            if wrong := [f for f in bad if f.code != "C1"]:
                print("theme engine: kept page built again:", r, tid, ", ".join(sorted({f.code for f in wrong})), str(wrong[0].message)[:160])
            engine_watch.passed("theme", r, tid, part="kept page")
        except Exception as e:
            print("theme engine: kept page not checked, it is built again:", r, tid, type(e).__name__, str(e)[:120])
        if len(_unfit) > 300:
            _unfit.clear()
        _unfit[k] = at
        return False


def stamp(r: str, tid: str) -> tuple:
    """When a theme's kept entries were written, from the kind's index alone (Release 236): the entries, megabytes, are not read to learn that
    they are the ones already answered from. () when none is known."""
    from .. import computed
    es = computed.index(KIND).get("entries") or {}
    at = tuple((es.get(computed.hkey([_key(r, tid, v)])) or {}).get("at") for v in ("all", "gated"))
    return at if any(at) else ()


def current(r: str, tid: str, entry: dict | None, of: str, now: float | None = None) -> bool:
    """Whether a kept entry is made from the same dive under today's code and lately enough; one that serves no engine version never is."""
    now = time.time() if now is None else now
    return bool(entry) and (r, tid) not in _due and entry.get("of") == of and now - float(entry.get("built") or 0) < REBUILD_AFTER \
        and entry["dive"].get("engine_fallback") != "not_ready"


def behind(entry: dict, stamp) -> bool:
    """Whether an entry is known to be older than what the theme is now: another map, or other versions of the engine."""
    return entry.get("map") != stamp or entry.get("code") != code()
