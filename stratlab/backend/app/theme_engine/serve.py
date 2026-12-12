"""Serving a theme's dive by its THEME_ENGINE flag (plan 8, builder B item 5; plan 9).

Flag, per theme, from the environment only (so the default costs nothing: no store or database read under "v1"):
- THEME_ENGINE: the default mode for every theme, "v1" unless set ("v1" | "v2data" | "shadow" | "v2");
- THEME_ENGINE_THEMES: per-theme modes, "IN:air-conditioners=v2data,US:reits=shadow" (theme ids are theme_data.slug of the library name).

Modes (theme_routes' one hook, `engine_dive`, calls `dive_for` with the dive v1 made):
- v1: that dive, untouched. Nothing else runs.
- shadow: that dive, untouched; the engine builds the theme behind the page (theme_routes.later, at most SHADOW_PER_HOUR builds an hour
  in the process) and keeps its gate report and the model (store stage "gates" under "shadow:<region>:<theme>", and "engine:model"), for compare_engines.
- v2data: the engine's dive (compat.model_to_dive) when its gates pass, and the publish pointer moves to it; when they fail, the
  last-known-good model's dive (the pointer's); with none, v1's dive, marked "engine_fallback": "v1" (release 1's stand-in for the 202
  "being rebuilt", since v1 is still live). An engine error never breaks the page: v1's dive is served.
- v2 (release 2): v2data's dive, plus the model's web page, {"header", "docspec_web", "scenes"} (serve_web.py), when the documents' gates
  pass (else the last page that passed, else none: the dive says why in "engine_web_fallback" and the page shows its v1 cards). The page
  switches to its DocSpecView only when the dive carries docspec_web, so nothing changes for a theme that is not on v2.
"""
from __future__ import annotations

import os
import threading
import time

MODES = ("v1", "v2data", "shadow", "v2")
SHADOW_PER_HOUR = 6
_shadow_lock = threading.Lock()
_shadow_runs: list = []          # times of the shadow builds started this hour (bounded by SHADOW_PER_HOUR)


def theme_id(theme: str, m: dict | None = None) -> str:
    from ..intel import theme_data
    return theme_data.slug((m or {}).get("_library") or theme)


def overrides(env: dict | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    out = {}
    for part in str(env.get("THEME_ENGINE_THEMES") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k and v.strip() in MODES:
            out[k.strip()] = v.strip()
    return out


def mode(region: str, tid: str, env: dict | None = None) -> str:
    env = os.environ if env is None else env
    default = str(env.get("THEME_ENGINE") or "v1").strip()
    return overrides(env).get(f"{region}:{tid}") or (default if default in MODES else "v1")


def _readers(r: str, theme: str):
    from ..intel import theme_routes
    from .figures.facts import production_readers
    from .figures.readers import attach
    page_facts, index_row = production_readers(r)
    # r3a: the stored business-update and document-read readers the sector KPIs come from (figures/readers; stored reads only)
    return attach(theme_routes.sources(r, theme), r), page_facts, index_row


def build(r: str, theme: str, m: dict, dive: dict | None, store=None, readers=None):
    from . import pipeline
    from .store import Store
    store = store if store is not None else Store()
    src, page_facts, index_row = readers or _readers(r, theme)
    return pipeline.run(r, theme, m, dive, src, page_facts, index_row, store)


def keep(built, store, r: str, tid: str) -> None:
    """Keep the model under its key, and move the publish pointer to it when its gates passed (the only place it moves)."""
    from . import hashing
    from .contracts import to_json
    store.put_model(built.model_key, to_json(built.model), label=tid, region=r)
    store.put("gates", [built.model_key], to_json(built.report), label=tid, region=r)
    if built.report.passed:
        store.publish(r, tid, built.model_key, hashing.model_hash(built.model), built.report.grade)


def _shadow_allowed(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _shadow_lock:
        _shadow_runs[:] = [t for t in _shadow_runs if now - t < 3600]
        if len(_shadow_runs) >= SHADOW_PER_HOUR:
            return False
        _shadow_runs.append(now)
        return True


def shadow(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, wait: float = 0.0) -> None:
    tid = theme_id(theme, m)
    if not _shadow_allowed():
        return
    from ..intel import theme_routes
    from .store import Store
    store = store if store is not None else Store()

    def work():
        b = build(r, theme, m, dive, store, readers)
        keep(b, store, r, tid)
        from .contracts import to_json
        store.put("gates", [f"shadow:{r}:{tid}"], {"report": to_json(b.report), "model_key": b.model_key}, label=tid, region=r)
    theme_routes.later(("engine-shadow", r, tid, int(float(m.get("generated_at") or 0))), work, wait=wait)


def dive_for(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, env: dict | None = None) -> dict:
    """The dive the flag serves (see the module's note). Under "v1" it returns `dive` itself, having done nothing else."""
    tid = theme_id(theme, m)
    md = mode(r, tid, env)
    if md == "v1":
        return dive
    try:
        if md == "shadow":
            shadow(r, theme, m, dive, store, readers)
            return dive
        from . import compat
        from .contracts import ThemeModel
        from .store import Store
        store = store if store is not None else Store()
        b = build(r, theme, m, dive, store, readers)
        keep(b, store, r, tid)
        if b.report.passed:
            got = {**compat.model_to_dive(b.model, r, dive), "engine_grade": b.report.grade, "engine_key": b.model_key}
            return _web(md, got, b.model, r, tid, store)
        ptr = store.published(r, tid)
        kept = store.get_model(ptr["model_key"]) if ptr else None
        if kept is not None:
            model = ThemeModel.model_validate(kept)
            got = {**compat.model_to_dive(model, r, dive), "engine_grade": ptr.get("grade"), "engine_key": ptr["model_key"],
                   "engine_fallback": "last_known_good"}
            return _web(md, got, model, r, tid, store)
        return {**dive, "engine_fallback": "v1"}
    except Exception as e:                  # the engine never breaks a page: v1's dive
        print("theme engine: not served, v1's dive instead:", type(e).__name__, str(e)[:160])
        return {**dive, "engine_fallback": "v1"}


def _web(md: str, got: dict, model, r: str, tid: str, store) -> dict:
    """Under "v2", the model's web page added to the engine's dive (serve_web.with_page); under v2data the dive as it is."""
    if md != "v2":
        return got
    from . import serve_web
    return serve_web.with_page(got, model, r, tid, store)


def deck_key_part(r: str, theme: str, m: dict, dive: dict, env: dict | None = None) -> tuple:
    """What a theme's deck and guide keys (theme_routes.deck_file, guide_file) add for the engine: nothing under "v1" or "shadow" (the dive
    served is v1's, so v1's kept files stay good), else the mode and the model the dive was made from (or the fallback it fell to), so a
    theme flipped to v2data never gets a deck kept from v1's dive, and a new model is a new file."""
    md = mode(r, theme_id(theme, m), env)
    if md not in ("v2data", "v2"):
        return ()
    return ("engine", md, str(dive.get("engine_key") or f"fallback:{dive.get('engine_fallback') or ''}"))
