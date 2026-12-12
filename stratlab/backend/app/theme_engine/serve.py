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

Release 3 (switch.py): the mode served is `served_mode`: the owner's stored choices (per theme and for all themes, and a global rollback,
set from Admin) over the environment's, and a theme in shadow promoted to v2 by the automatic rule when it is on. `mode` stays the
environment's alone. Each shadow build is graded against v1 there (switch.after_build).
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


def served_mode(r: str, tid: str, env: dict | None = None) -> str:
    """The mode a theme is served in (switch.resolve: the owner's stored choices, then the environment's, then promotion); the
    environment's alone (`mode`) when the switch's settings cannot be read."""
    try:
        from . import switch
        return switch.served_mode(r, tid, env)
    except Exception as e:
        print("theme engine: stored mode not read:", type(e).__name__, str(e)[:120])
        return mode(r, tid, env)


def _readers(r: str, theme: str):
    from ..intel import theme_routes
    from .figures.facts import production_readers
    from .figures.readers import attach
    page_facts, index_row = production_readers(r)
    # r3a: the stored business-update and document-read readers the sector KPIs come from (figures/readers; stored reads only)
    return attach(theme_routes.sources(r, theme), r), page_facts, index_row


LENS_BUDGET = 3        # live calls a lens mapping may make in one build (about one per family; the theme's AI calls are budgeted the same way)


def lens_asker(store, live: bool = False):
    """The lens's AI step's asker (lens/mapping.map_names; universe.answers.Asker, the call shape it takes): kept answers always (the store,
    so a name is asked about once), the provider (theme_routes._ask, the app's own AI path and its limits) only when `live`, and then at
    most LENS_BUDGET calls. A page's build is never live: the background build (`shadow`) asks, and the next build reads the answers."""
    from .universe.answers import Asker
    ask = None
    if live:
        from ..intel import theme_routes
        ask = theme_routes._ask
    return Asker(ask=ask, budget=LENS_BUDGET, store=store, model="ai:quick")


def build(r: str, theme: str, m: dict, dive: dict | None, store=None, readers=None, asker=None, strict: bool | None = None):
    """One engine build of the theme. `strict` (None: the switch's record says, switch.is_strict): industry layers only (strict.py), the
    stricter rebuild a theme gets after a failed build."""
    from . import pipeline
    from .store import Store
    store = store if store is not None else Store()
    src, page_facts, index_row = readers or _readers(r, theme)
    asker = asker if asker is not None else lens_asker(store)
    if strict is None:
        from . import switch
        strict = switch.is_strict(r, theme_id(theme, m))
    membership = None
    if strict:
        from .strict import industry_layers_only
        mem, comps = pipeline.membership_for(r, theme, m, dive, src)
        membership = (industry_layers_only(mem, comps), comps)
    return pipeline.run(r, theme, m, dive, src, page_facts, index_row, store, lens_asker=asker, membership=membership)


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
        rd = readers or _readers(r, theme)
        b = build(r, theme, m, dive, store, rd, asker=lens_asker(store, live=True))
        keep(b, store, r, tid)
        from .contracts import to_json
        store.put("gates", [f"shadow:{r}:{tid}"], {"report": to_json(b.report), "model_key": b.model_key}, label=tid, region=r)
        # release 3: the build graded against v1 (the whole gate, v1's deck reviewed), its streak towards v2, a stricter rebuild on a
        # failure and the admins told when that fails too (switch.py); never raises
        from . import switch
        switch.after_build(r, theme, m, dive, b, store, rd, base=switch.base_mode(r, tid)[0])
    theme_routes.later(("engine-shadow", r, tid, int(float(m.get("generated_at") or 0))), work, wait=wait)


def dive_for(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, env: dict | None = None, profile: dict | None = None) -> dict:
    """The dive the flag serves (see the module's note). Under "v1" it returns `dive` itself, having done nothing else. Under v2data and
    v2 the model is the viewer's (plan_gate.for_viewer: no business-update or document-read figure unless their plan has business updates,
    as v1's rule; no `profile` is not allowed)."""
    tid = theme_id(theme, m)
    md = served_mode(r, tid, env)
    if md == "v1":
        return dive
    try:
        if md == "shadow":
            shadow(r, theme, m, dive, store, readers)
            return dive
        from . import compat, plan_gate
        from .contracts import ThemeModel
        from .store import Store
        store = store if store is not None else Store()
        readers = readers or _readers(r, theme)
        ok = plan_gate.allowed(profile)
        asker = lens_asker(store)
        b = build(r, theme, m, dive, store, readers, asker=asker)
        keep(b, store, r, tid)
        if asker.skipped and hasattr(readers[0], "pieces"):
            # names the lens rules left and no kept answer maps: asked behind the page (the app's own sources only, as universe/ does:
            # theme_routes.sources marks them with `pieces`), within the background builds' hourly budget and the lens's call budget
            shadow(r, theme, m, dive, store, readers)
        if b.report.passed:
            shown = plan_gate.for_viewer(b.model, ok, store)
            got = {**compat.model_to_dive(shown, r, dive), "engine_grade": b.report.grade, "engine_key": b.model_key,
                   **({"engine_plan": "gated"} if shown is not b.model else {})}
            return _web(md, got, shown, r, tid, store, theme, m, readers, gated=shown is not b.model)
        ptr = store.published(r, tid)
        kept = store.get_model(ptr["model_key"]) if ptr else None
        if kept is not None:
            model = ThemeModel.model_validate(kept)
            shown = plan_gate.for_viewer(model, ok, store)
            got = {**compat.model_to_dive(shown, r, dive), "engine_grade": ptr.get("grade"), "engine_key": ptr["model_key"],
                   "engine_fallback": "last_known_good", **({"engine_plan": "gated"} if shown is not model else {})}
            return _web(md, got, shown, r, tid, store, theme, m, readers, gated=shown is not model)
        return {**dive, "engine_fallback": "v1"}
    except Exception as e:                  # the engine never breaks a page: v1's dive
        print("theme engine: not served, v1's dive instead:", type(e).__name__, str(e)[:160])
        return {**dive, "engine_fallback": "v1"}


def words_for(r: str, theme: str, m: dict, model, readers) -> tuple[dict, dict | None]:
    """What the documents' words are made from: each company's stored description (the sources' `about`, the company's own words for its
    blurb) and the guide's primer as v1 keeps it (guide_primer.stored; never asked for here)."""
    src = readers[0] if readers else None
    about_of = getattr(src, "about", None)
    about = {}
    if callable(about_of):
        for s in model.companies:
            try:
                got = about_of(s)
            except Exception:
                got = None
            if got:
                about[s] = got
    primer = None
    try:
        from .. import guide_primer
        primer = guide_primer.stored(r, theme, m)
    except Exception as e:
        print("theme engine: no kept primer:", type(e).__name__, str(e)[:120])
    return about, primer


def _web(md: str, got: dict, model, r: str, tid: str, store, theme: str = "", m: dict | None = None, readers=None, gated: bool = False) -> dict:
    """Under "v2", the model's web page added to the engine's dive (serve_web.with_page), from the companies' stored words and the kept
    primer; under v2data the dive as it is."""
    if md != "v2":
        return got
    from . import serve_web
    about, primer = words_for(r, theme, m or {}, model, readers)
    return serve_web.with_page(got, model, r, tid, store, builders=serve_web.doc_builders(about, primer), variant="gated" if gated else "all")


def deck_key_part(r: str, theme: str, m: dict, dive: dict, env: dict | None = None) -> tuple:
    """What a theme's deck and guide keys (theme_routes.deck_file, guide_file) add for the engine: nothing under "v1" or "shadow" (the dive
    served is v1's, so v1's kept files stay good), else the mode and the model the dive was made from (or the fallback it fell to), so a
    theme flipped to v2data never gets a deck kept from v1's dive, and a new model is a new file."""
    md = served_mode(r, theme_id(theme, m), env)
    if md not in ("v2data", "v2"):
        return ()
    # r2c: a deck made from the plan-gated model is a file of its own (a viewer never gets one kept for a plan with more)
    plan = ("gated",) if dive.get("engine_plan") == "gated" else ()
    return ("engine", md, str(dive.get("engine_key") or f"fallback:{dive.get('engine_fallback') or ''}")) + plan
