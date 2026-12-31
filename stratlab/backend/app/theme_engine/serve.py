"""Serving a theme's dive, web page, deck and guide by the theme engine (plan 8, builder B item 5; plan 9; rm199).

rm199 (the owner: "scrap the old one fully and let the new one take over everything"): the engine serves every theme. The modes "v1",
"shadow" and "v2data" are gone (a mode of theirs still stored or set reads as "v2": `norm`); MODES:
- v2 (the default everywhere): the engine builds the theme on its page (from the theme's checked map and dive, which stay: the membership
  is built from them) and serves the best version that passes, the new build or the last passing one (`_best`, best.py): the engine's
  dive (compat.model_to_dive) with its web page, {"header", "docspec_web", "scenes"} (serve_web.py), and its own deck and guide
  (files.py). With no version that passes (a crash or a P0 in the new build, and no earlier passing build), the theme's own dive is shown,
  marked "engine_fallback": "not_ready", the decks and the guide answer "not ready" (theme_routes), and Admin is told (the switch row's
  "serve": served "none", urgent).
- last_good (the rollback): the last passing build only; nothing is built on a page view.

The environment: THEME_ENGINE (the default mode) and THEME_ENGINE_THEMES (per-theme modes, "IN:air-conditioners=last_good"; theme ids are
theme_data.slug of the library name). The mode served is `served_mode`: the owner's stored choices (switch.py: per theme and for all
themes, and a global rollback, set from Admin) over the environment's.

`shadow` is the engine's background build (no longer a mode): a page's build that left names for the lens's AI step asks for them behind
the page, at most SHADOW_PER_HOUR builds an hour, and the switch grades it (switch.after_build).
"""
from __future__ import annotations

import collections
import os
import threading
import time

from .. import engine_watch, refigured

MODES = ("v2", "last_good")
RETIRED = ("v1", "shadow", "v2data")       # rm199: read as "v2" wherever they are still stored or set
SHADOW_PER_HOUR = 6
_shadow_lock = threading.Lock()
_shadow_runs: list = []          # times of the shadow builds started this hour (bounded by SHADOW_PER_HOUR)


def theme_id(theme: str, m: dict | None = None) -> str:
    from ..intel import theme_data
    return theme_data.slug((m or {}).get("_library") or theme)


def norm(mode) -> str | None:
    """A mode as it is served: one of MODES, a retired one ("v1", "shadow", "v2data") as "v2" (rm199), anything else None."""
    m = str(mode or "").strip()
    return "v2" if m in RETIRED else m if m in MODES else None


def overrides(env: dict | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    out = {}
    for part in str(env.get("THEME_ENGINE_THEMES") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k and norm(v):
            out[k.strip()] = norm(v)
    return out


def mode(region: str, tid: str, env: dict | None = None) -> str:
    env = os.environ if env is None else env
    return overrides(env).get(f"{region}:{tid}") or norm(env.get("THEME_ENGINE")) or "v2"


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
    from .figures.readers import attach, with_collected_segments
    page_facts, index_row = production_readers(r)
    # r3a: the stored business-update and document-read readers the sector KPIs come from (figures/readers; stored reads only); data lane:
    # the segments reader falls back to the collector's checked split (intel/kpi_collect), for the engine only (v1's reader is unchanged)
    return with_collected_segments(attach(theme_routes.sources(r, theme), r), r), page_facts, index_row


def note_opened(r: str, theme: str, built) -> None:
    """Data lane: a build of a theme someone opened puts its largest counted members on the sector-figure collector's list
    (intel/kpi_collect.note_theme, read in the theme re-check's idle turn). Production builds only; never raises."""
    try:
        from ..intel import kpi_collect
        kpi_collect.note_theme(r, theme, built)
    except Exception as e:
        print("theme engine: companies not noted for their sector figures:", type(e).__name__, str(e)[:120])
    try:                                        # Release 227: and every counted member for its filed lines, both markets (figures/members_filed)
        from .figures import members_filed
        members_filed.note_theme(r, built)
    except Exception as e:
        print("theme engine: companies not noted for their filed lines:", type(e).__name__, str(e)[:120])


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
    from .. import db
    from .store import Store
    store = store if store is not None else Store()
    with db.reading():                          # us211: each stored setting read once a build, a theme's companies' many in one call
        return _build(r, theme, m, dive, store, readers, asker, strict)


def _build(r: str, theme: str, m: dict, dive: dict | None, store, readers, asker, strict: bool | None):
    from . import pipeline
    src, page_facts, index_row = readers or _readers(r, theme)
    prime = getattr(src, "prime", None)
    if callable(prime):
        prime([c.get("ticker") for v in (m or {}).get("value_chain") or [] for c in v.get("companies") or []])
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
        store.publish(r, tid, built.model_key, built.report.input_hash or hashing.model_hash(built.model), built.report.grade)


# ops20 (live 12 Dec 22:41 UTC: IN hospitals, private-banks and it-services put in shadow, nothing recorded for hours): a shadow build was
# handed to theme_routes.later, which refused to start it, silently, while JOBS_MAX of the people's AI parts ran (the nightly re-check kept
# them busy), after an hourly slot had been taken for it; and a build that failed said only "theme: AI part failed". Now the shadow builds
# have a pool of their own (theme_routes.POOL_MAX: one at a time, in the memory guard's turn), a slot is taken only for a build that starts,
# a build that finished is not started again for the same map within SHADOW_AGAIN (one that failed, SHADOW_RETRY), and every attempt says
# in one line what came of it.
SHADOW_AGAIN = 3600.0           # seconds before a finished build of the same theme and map is started again
SHADOW_RETRY = 600.0            # seconds before a failed one is
SKIP_SAY = 600.0                # seconds between two lines saying a theme's build was not started for the same reason
LAST_KEPT = 100                 # themes whose last shadow attempt is kept in the process (Admin's switch row shows it)
_said: dict = {}                # (region, theme id, why) -> when it was last said
_last: dict = {}                # (region, theme id) -> {"at", "outcome", "line"}


def _shadow_allowed(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _shadow_lock:
        _shadow_runs[:] = [t for t in _shadow_runs if now - t < 3600]
        if len(_shadow_runs) >= SHADOW_PER_HOUR:
            return False
        _shadow_runs.append(now)
        return True


def _note(r: str, tid: str, outcome: str, line: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    with _shadow_lock:
        _last.pop((r, tid), None)
        _last[(r, tid)] = {"at": now, "outcome": outcome, "line": line}
        while len(_last) > LAST_KEPT:
            _last.pop(next(iter(_last)))


def shadow_status(r: str, tid: str) -> dict | None:
    """The theme's last shadow attempt in this process ({"at", "outcome", "line"}), or None."""
    got = _last.get((r, tid))
    return dict(got) if got else None


def _skip(r: str, tid: str, why: str, now: float | None = None) -> None:
    """A build not started: said once per SKIP_SAY for the same theme and reason (a page viewed often says it once)."""
    now = time.time() if now is None else now
    k = (r, tid, why)
    with _shadow_lock:
        if now - _said.get(k, 0.0) < SKIP_SAY:
            return
        if len(_said) > 500:
            _said.clear()
        _said[k] = now
    print(f"theme engine shadow: {r} {tid}: not started: {why}")
    _note(r, tid, "skipped", why, now)


def _outcome(rec: dict | None, b) -> str:
    """What a graded build came to, in words, from the switch's record (switch.after_build)."""
    key = str(getattr(b, "model_key", "") or "")[:19]
    if not rec:
        return f"model {key}, not graded (the switch's line says why)"
    v2 = rec.get("v2") or {}
    verdict = {True: "passed", False: "not passed"}.get(rec.get("last_ok"), "undecided")
    why = rec.get("last_why") or ""
    return (f"model {key}, graded {v2.get('grade') or '?'} ({v2.get('score')}): {verdict}"
            + (f" ({why})" if why else "") + f"; streak {rec.get('streak', 0)}")


def _where(e: BaseException) -> str:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    if not tb:
        return ""
    f = tb[-1]
    return f" at {os.path.basename(f.filename)}:{f.lineno}"


def shadow(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, wait: float = 0.0) -> None:
    tid = theme_id(theme, m)
    from ..intel import theme_routes
    key = ("engine-shadow", r, tid, int(float(m.get("generated_at") or 0)))
    now = time.time()
    j = theme_routes.job_of(key)
    if j is not None:
        if j["state"] == "running":
            return                                          # this build is under way: the page joins it
        if j["state"] == "done" and now - float(j.get("at") or 0) < SHADOW_AGAIN:
            return                                          # built from this map within the hour: nothing new to grade
        if j["state"] == "failed" and now - float(j.get("at") or 0) < SHADOW_RETRY:
            return
    pool_max = theme_routes.POOL_MAX.get("engine-shadow", 1)
    if theme_routes.running("engine-shadow") >= pool_max:
        _queue(r, theme, m, dive, store, readers)
        _skip(r, tid, "another background build is running (queued: it starts when that one ends)", now)
        return
    if not _shadow_allowed(now):
        _skip(r, tid, f"{SHADOW_PER_HOUR} background builds started this hour already", now)
        return
    from .store import Store
    store = store if store is not None else Store()

    def work():
        from .. import computed, memguard
        began = time.monotonic()
        unkept = {k: v for k, v in computed.last_unkept.items() if k.startswith("engine:")}
        try:
            with memguard.heavy(f"theme engine: background build {r} {tid}", force_release=True):
                rd = readers or _readers(r, theme)
                b = build(r, theme, m, dive, store, rd, asker=lens_asker(store, live=True))
                keep(b, store, r, tid)
                if readers is None:
                    note_opened(r, tid, b)
                from .contracts import to_json
                store.put("gates", [f"shadow:{r}:{tid}"], {"report": to_json(b.report), "model_key": b.model_key}, label=tid, region=r)
                # release 3: the build graded against v1 (the whole gate, v1's deck reviewed), its streak towards v2, a stricter rebuild on
                # a failure and the admins told when that fails too (switch.py); never raises
                from . import switch
                rec = switch.after_build(r, theme, m, dive, b, store, rd, base=switch.base_mode(r, tid)[0])
        except Exception as e:
            line = f"failed after {time.monotonic() - began:.0f}s: {type(e).__name__}: {str(e)[:160]}{_where(e)}"
            print(f"theme engine shadow: {r} {tid}: {line}")
            engine_watch.crashed("theme", r, tid, (m or {}).get("_library") or theme, e)
            _note(r, tid, "failed", line)
            raise theme_routes.Logged(line) from e
        spent = time.monotonic() - began
        stages = dict(getattr(b, "took", {}) or {})
        stages["waiting, saving and grading"] = spent - sum(stages.values())
        slow = ", ".join(f"{k} {v:.0f}s" for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v >= 1) if spent > SLOW_BUILD else ""
        big = [f"{k} {v:,} bytes" for k, v in computed.last_unkept.items() if k.startswith("engine:") and unkept.get(k) != v]
        line = f"built in {spent:.0f}s{f' ({slow})' if slow else ''}: {_outcome(rec, b)}" + (f"; not kept as too big: {', '.join(big)}" if big else "")
        print(f"theme engine shadow: {r} {tid}: {line}")
        _note(r, tid, "built", line)
        from . import served
        served.mark_due(r, tid)                 # us211: the kept page is made again with the answers this build kept
    def work_then_next():
        try:
            work()
        finally:
            # the next queued theme starts once this job is marked finished (later() marks it after work returns)
            t_ = threading.Timer(1.0, _drain)
            t_.daemon = True
            t_.start()

    j = theme_routes.later(key, work_then_next, wait=wait)
    if isinstance(j, dict) and j.get("code") == "busy":
        _queue(r, theme, m, dive, store, readers)
        _skip(r, tid, "another background build is running (queued: it starts when that one ends)", now)


# a shadow build asked for while another runs waits here (one entry a theme, the newest read; at most PENDING_MAX themes, the oldest
# dropped first) and starts when the running one ends: shadow builds stay one at a time, and a theme opened meanwhile is never lost
PENDING_MAX = 4
SLOW_BUILD = 60.0      # perf211: a build longer than this says in its log line how long each stage took
_pending: "collections.OrderedDict[tuple, tuple]" = collections.OrderedDict()


def _queue(r: str, theme: str, m: dict, dive: dict, store=None, readers=None) -> None:
    k = (r, theme_id(theme, m))
    with _shadow_lock:
        _pending.pop(k, None)
        _pending[k] = (r, theme, m, dive, store, readers)
        while len(_pending) > PENDING_MAX:
            _pending.popitem(last=False)


def _drain() -> None:
    """Start the oldest queued shadow build, if any (it re-queues itself if the pool is somehow still busy)."""
    with _shadow_lock:
        if not _pending:
            return
        _k, args = _pending.popitem(last=False)
    try:
        shadow(*args)
    except Exception as e:                  # never breaks the thread that drains
        print("theme engine shadow: queued build not started:", type(e).__name__, str(e)[:160])


def dive_for(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, env: dict | None = None, profile: dict | None = None) -> dict:
    """The dive served (see the module's note). The model is the viewer's (plan_gate.for_viewer: no business-update or document-read
    figure unless their plan has business updates, as v1's rule; no `profile` is not allowed)."""
    from . import plan_gate
    return _dives(r, theme, m, dive, store, readers, env, lambda model: [plan_gate.allowed(profile)])[0]


def dives_for(r: str, theme: str, m: dict, dive: dict, store=None, readers=None, env: dict | None = None) -> dict:
    """us211: one build served to every plan: {"all": the dive a plan with business updates is shown, "gated": the one without them, or None
    when the version served holds no such figure} (served.py keeps them; a request reads what is kept)."""
    from . import plan_gate
    got = _dives(r, theme, m, dive, store, readers, env, lambda model: [True] if model is not None and not plan_gate.has_gated(model) else [True, False])
    return {"all": got[0], "gated": got[1] if len(got) > 1 and got[1].get("engine_plan") == "gated" else None}


def _dives(r: str, theme: str, m: dict, dive: dict, store, readers, env: dict | None, plans) -> list[dict]:
    """One build, and the dive served from it for each of `plans(the new build's model, or None)`: whether the plan has business updates."""
    tid = theme_id(theme, m)
    md = served_mode(r, tid, env)
    try:
        from .. import db
        from .store import Store
        store = store if store is not None else Store()
        live = readers is None
        with db.reading():                          # us211: each stored setting read once, for the build and what is drawn from it
            readers = readers or _readers(r, theme)
            if md == "last_good":                   # the rollback: the last passing build only, nothing built
                return [_best(md, r, tid, theme, m, dive, None, store, readers, ok,
                              "the rollback serves the last passing build only, and none is kept") for ok in plans(None)]
            asker = lens_asker(store)
            b, crashed = None, ""
            try:
                b = build(r, theme, m, dive, store, readers, asker=asker)
                keep(b, store, r, tid)
            except Exception as e:              # rm199: a build that crashed gives way to the last passing build
                crashed = f"the newest build crashed ({type(e).__name__}: {str(e)[:120]})"
                engine_watch.crashed("theme", r, tid, (m or {}).get("_library") or theme, e)
                b = None
            if b is not None and live:
                note_opened(r, tid, b)
            if b is not None and asker.skipped and hasattr(readers[0], "pieces"):
                # names the lens rules left and no kept answer maps: asked behind the page (the app's own sources only, as universe/ does:
                # theme_routes.sources marks them with `pieces`), within the background builds' hourly budget and the lens's call budget
                shadow(r, theme, m, dive, store, readers)
            # serve170: the best version served (best.py): the new build and the last good one, graded with the same checks
            return [_best(md, r, tid, theme, m, dive, b, store, readers, ok, crashed) for ok in plans(b.model if b is not None else None)]
    except Exception as e:                  # the engine never breaks a page: the theme's own dive, said not ready (rm199)
        engine_watch.crashed("theme", r, tid, (m or {}).get("_library") or theme, e, part="page")
        return [not_ready(dive, r, tid, theme, m, md, f"not served: {type(e).__name__}: {str(e)[:120]}")]


def not_ready(dive: dict, r: str, tid: str, theme: str, m: dict | None, md: str, why: str, cands: list | None = None,
              new: dict | None = None) -> dict:
    """rm199: no engine version passes: the theme's own dive (its map and members; the page shows its cards), marked "engine_fallback":
    "not_ready", and the choice recorded on the switch row (served "none", urgent, with why and the new build's P0 count), where Admin
    lists the engine's problems. The decks and the guide then answer "not ready" (theme_routes), never v1's files. Never raises."""
    try:
        from . import best
        pick = {"served": None, "urgent": True, "legacy": False, "why": why}
        best.record(r, tid, best.decision(list(cands or []), pick, "none", md, False, new), (m or {}).get("_library") or theme)
    except Exception as e:
        print("theme engine: not-ready not recorded:", type(e).__name__, str(e)[:120])
    return {**dive, "engine_fallback": "not_ready", "engine_served": "none", "engine_not_ready": why}


def _best(md: str, r: str, tid: str, theme: str, m: dict, dive: dict, b, store, readers, ok: bool, crashed: str = "") -> dict:
    """serve170: the dive of the best version (best.py) and the choice recorded on the switch row. rm199: only a version that passes (no
    P0) is served, the new build's or the last passing one's; with none (or `b` None: the build crashed, `crashed` says how, and no
    earlier build passes), `not_ready`. Never raises."""
    try:
        from . import best, compat, known_issues, plan_gate
        words = builders = None
        new = None
        if b is not None:
            summ = best.graded(store, r, tid, b.model_key)
            if summ is None:                            # graded once a model: the words are read only then
                words = words_for(r, theme, m, b.model, readers)
                # us211: the documents graded are the ones the page is made from, built once
                from . import serve_web, switch
                builders = serve_web.doc_builders(*words)
                summ = best.grade_build(store, r, tid, b, words, gate=lambda model, a, p: switch.doc_gate(model, a, p, builders))
            new = {**summ, "id": "new", "model_key": b.model_key}
            best.note_good(store, r, tid, b.model_key, new)
            engine_watch.graded("theme", r, tid, (m or {}).get("_library") or theme, new)
            if not best.p0(new) and new.get("passed") is not False:
                from . import median_watch                  # ov r32: a median that moved since the last passing build is listed for Admin
                median_watch.note(store, r, tid, (m or {}).get("_library") or theme, b.model, b.model_key)
        good, good_model = best.good_candidate(store, r, tid, b.model_key if b is not None else "",
                                               lambda model: words_for(r, theme, m, model, readers), again=new is None or best.p0(new) > 0)
        cands = [c for c in (new, good) if c]
        pick = best.choose(cands)
        served = pick["served"]
        chosen = {"new": new, "good": good}.get(served or "")
        model = (b.model if served == "new" else good_model) if chosen is not None else None
        if model is None:
            return not_ready(dive, r, tid, theme, m, md, crashed or pick["why"], cands, new)
        best.record(r, tid, best.decision(cands, pick, served, md, False, chosen), (m or {}).get("_library") or theme)
        # polish171: under v2 the decks are the engine's own laid-out documents (files.py), so a finding on a page says that page
        note = known_issues.notice(chosen, known_issues.names_of(model), "v2", paged=True)      # rm199: the files are the engine's in every mode
        shown = plan_gate.for_viewer(model, ok, store)
        if served == "new":
            got = {**compat.model_to_dive(shown, r, dive), "engine_grade": chosen.get("grade"), "engine_key": b.model_key}      # (the whole grade it was chosen by, not the model's own half)
        else:
            got = {**compat.model_to_dive(shown, r, dive), "engine_grade": chosen.get("grade"), "engine_key": chosen["model_key"],
                   "engine_fallback": "last_known_good"}
        got = {**got, "engine_served": served, **({refigured.RULE_KEY: refigured.rule()} if r == "US" else {}), **({"engine_plan": "gated"} if shown is not model else {}), **({"known_issues": note} if note else {})}
        return _web(md, got, shown, r, tid, store, theme, m, readers, gated=shown is not model, words=words if served == "new" and words is not None else None,
                    builders=builders if served == "new" else None)
    except Exception as e:
        engine_watch.crashed("theme", r, tid, (m or {}).get("_library") or theme, e, part="page")
        return not_ready(dive, r, tid, theme, m, md, f"the version served could not be chosen: {type(e).__name__}: {str(e)[:120]}")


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
        from .. import what_it_does
        about = what_it_does.with_entries(about, r, {s: mc.company.name or s for s, mc in model.companies.items()})
    primer = None
    try:
        from ..deckkit import primer as guide_primer
        primer = guide_primer.stored(r, theme, m)
    except Exception as e:
        print("theme engine: no kept primer:", type(e).__name__, str(e)[:120])
    return about, primer


def _web(md: str, got: dict, model, r: str, tid: str, store, theme: str = "", m: dict | None = None, readers=None, gated: bool = False,
         words: tuple | None = None, builders: dict | None = None) -> dict:
    """The model's web page added to the engine's dive (serve_web.with_page), from the companies' stored words and the kept primer
    (`words`, when already read)."""
    from . import serve_web
    if builders is None:
        builders = serve_web.doc_builders(*(words if words is not None else words_for(r, theme, m or {}, model, readers)))
    return serve_web.with_page(got, model, r, tid, store, builders=builders, variant="gated" if gated else "all")


def deck_key_part(r: str, theme: str, m: dict, dive: dict, env: dict | None = None) -> tuple:
    """What a theme's deck and guide keys (theme_routes.deck_file, guide_file) add for the engine: the mode and the model the dive was
    made from (or the fallback it fell to), so a new model is a new file."""
    md = served_mode(r, theme_id(theme, m), env)
    # r2c: a deck made from the plan-gated model is a file of its own (a viewer never gets one kept for a plan with more)
    plan = ("gated",) if dive.get("engine_plan") == "gated" else ()
    # serve170: a file of a version with known issues carries their list (cover line, last page): its own key, so the list is never kept on
    # another version's file, and a file kept from before the rule is not served for a version with issues
    from .known_issues import digest
    issues = ("issues", digest(dive.get("known_issues"))) if dive.get("known_issues") else ()
    return ("engine", md, str(dive.get("engine_key") or f"fallback:{dive.get('engine_fallback') or ''}")) + plan + issues
