"""The switch-over (release 3, builder C; plan 9): which engine serves each theme, the grades that decide it, automatic promotion and rollback.

Modes (serve.MODES): "v1" (the default everywhere), "shadow" (v1 is served exactly as before; the engine builds behind the page and is
graded), "v2data" and "v2". Where a theme's mode comes from, first match wins:
1. a global rollback the owner pressed (stored): "v1" for every theme, whatever else says;
2. the theme's own mode, stored by the owner (PUT /admin/theme-engine/mode, scope "theme");
3. the theme's mode in the environment (THEME_ENGINE_THEMES, serve.overrides);
4. a global mode stored by the owner (PUT /admin/theme-engine/mode, scope "all");
5. the environment's global mode (THEME_ENGINE), else "v1".
Then automatic promotion: a theme whose mode is "shadow" is served "v2" when the rule is on (its own switch, off by default) and its last
PROMOTE_N counted builds each passed (`judge`) and it is not held.

Each shadow build (serve.shadow, within the background builds' hourly budget) is graded here (`after_build`):
- v2: the whole gate, the model's (M, F) with its three documents' (web page at both widths, analysis deck and guide laid out page by page:
  C, P, N, L1-L9), one grade (gates/run.combined);
- v1: the reviewer's deterministic pass on v1's deck PDF (v1_grade.py);
- passed: v2 has no P0, every check ran (data-coverage caveats aside: CAVEATS), its grade is B or better and at least v1's. A build of a
  model already counted adds nothing.
- A build that fails gets one stricter rebuild (strict.py: industry layers only). If that passes, the theme is built strictly from then on;
  if it fails too, the theme is held on v1 (never promoted) and the admins are told once (alerts.tell_admins), until a build passes again.

Stored as JSON in the settings table, like the owner's membership overrides: SETTING (the owner's choices), STATE (each theme's grades, its
recent builds and its streak; bounded) and AUDIT (who changed what, when and why; the newest AUDIT_KEEP). Reads are cached in the process
for TTL seconds, so serving a theme costs at most one settings read a TTL. Every change is the owner's (admin_profile) and audited."""
from __future__ import annotations

import functools
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

SETTING = "theme_engine:modes"
STATE = "theme_engine:switch"
AUDIT = "theme_engine:modes:audit"
AUDIT_KEEP = 200
BUILDS_KEPT = 10
LISTED_FINDINGS = 8               # findings each side kept in the state for Admin's list (the full list is in the store)
STORED_FINDINGS = 60
STATE_MAX = 400                   # themes the state keeps (the oldest not promoted dropped first)
TTL = 30.0
TTL_FAILED = 5.0
PROMOTE_N = 3
MIN_GRADE = "B"
RANK = {"A": 5, "B": 4, "C": 3, "D": 2, "F": 1}
REGIONS = ("IN", "US")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


# ---------- stored settings ----------
def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(key: str) -> str | None:
    from .. import db
    return db.get_setting(key)


def _update(key: str, fn) -> str | None:
    """fn(current text or None) -> new text (or None to leave it): db.update_setting's compare-and-set."""
    from .. import db
    return db.update_setting(key, fn)


def _load(key: str, default):
    from .. import db
    return db.json_value(_get(key), default)


def _cached(key: str) -> dict:
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    try:
        got, ttl = _load(key, {}), TTL
    except Exception as e:
        print("theme engine: switch settings not read:", type(e).__name__, str(e)[:100])
        got, ttl = {}, TTL_FAILED
    with _cache_lock:
        _cache[key] = (now + ttl, got)
    return got


def forget() -> None:
    """Drop the cached settings (after a change here; tests)."""
    with _cache_lock:
        _cache.clear()


def stored() -> dict:
    """The owner's choices: {"all": {"mode", "by", "at", "reason"}, "rollback_all": {...}, "themes": {"<R>:<id>": {...}},
    "auto": {"on", "n", "by", "at"}} (each part only when set)."""
    return _cached(SETTING)


def states() -> dict:
    """{"<R>:<id>": the theme's switch record} (see after_build)."""
    return _cached(STATE)


# ---------- the served mode ----------
def auto_rule(env: dict | None = None, cfg: dict | None = None) -> tuple[bool, int, str]:
    """(on, N, from where): the owner's stored switch, else THEME_ENGINE_AUTO_PROMOTE / THEME_ENGINE_PROMOTE_N, else off and PROMOTE_N."""
    env = os.environ if env is None else env
    cfg = stored() if cfg is None else cfg
    a = cfg.get("auto") if isinstance(cfg.get("auto"), dict) else None
    try:
        n_env = max(1, int(env.get("THEME_ENGINE_PROMOTE_N") or PROMOTE_N))
    except ValueError:
        n_env = PROMOTE_N
    if a is not None:
        try:
            n = max(1, int(a.get("n") or n_env))
        except (TypeError, ValueError):
            n = n_env
        return bool(a.get("on")), n, "stored"
    on = str(env.get("THEME_ENGINE_AUTO_PROMOTE") or "").strip().lower() in ("1", "on", "true", "yes")
    return on, n_env, "env" if on else "default"


def base_mode(r: str, tid: str, env: dict | None = None, cfg: dict | None = None) -> tuple[str, str]:
    """(mode, where it came from) before promotion: "rollback_all" | "theme" | "env_theme" | "all" | "env" | "default"."""
    from .serve import MODES, overrides
    env = os.environ if env is None else env
    cfg = stored() if cfg is None else cfg
    if cfg.get("rollback_all"):
        return "v1", "rollback_all"
    t = stored_for(cfg.get("themes") or {}, r, tid)
    if isinstance(t, dict) and t.get("mode") in MODES:
        return t["mode"], "theme"
    e = overrides(env).get(f"{r}:{tid}")
    if e:
        return e, "env_theme"
    a = cfg.get("all")
    if isinstance(a, dict) and a.get("mode") in MODES:
        return a["mode"], "all"
    default = str(env.get("THEME_ENGINE") or "").strip()
    if default in MODES:
        return default, "env"
    return "v1", "default"


# ops20 (live 12 Dec 22:41 UTC: the owner put "IN:hospitals", "IN:private-banks" and "IN:it-services" in shadow; their pages' ids are the
# library's names, "hospital", "private-bank" and "it-service" (serve.theme_id), so no page was ever served in shadow and no build ran): a
# theme's id as the owner gives it is the library theme it names (`library_id`, when the choice is made), and a stored choice under another
# spelling of the same theme (plurals, filler and market words, the library's own spellings: theme_library.normalise) is that theme's
# (`stored_for`), the newest of them winning, so a choice already stored under such an id holds without being made again.
@functools.lru_cache(maxsize=1024)
def canon(r: str, tid: str) -> str:
    """A theme id as the library compares names: "hospitals", "hospital" and "india-hospitals" are one theme."""
    try:
        from ..intel import theme_data, theme_library
        return theme_data.slug(theme_library.normalise(str(tid or "").replace("-", " "), r)) or str(tid or "")
    except Exception:
        return str(tid or "")


def stored_for(themes: dict, r: str, tid: str) -> dict | None:
    """The owner's stored choice for a theme: under its id, or under another spelling of it (`canon`); the newest when there are several."""
    from .serve import MODES
    k = f"{r}:{tid}"
    t = themes.get(k)
    c = canon(r, tid)
    same = [v for x, v in themes.items() if x != k and isinstance(v, dict) and v.get("mode") in MODES and x.startswith(f"{r}:")
            and canon(r, x[len(r) + 1:]) == c]
    if not same:
        return t
    return max(([t] if isinstance(t, dict) and t.get("mode") in MODES else []) + same, key=lambda v: str(v.get("at") or ""))


def library_id(r: str, tid: str) -> str:
    """The id of the library theme an id or name given by the owner names (the id its pages are served under: serve.theme_id of the library
    entry's name), else the id as given."""
    try:
        from ..intel import theme_library
        from .serve import theme_id
        hit = theme_library.find(r, str(tid or "").replace("-", " "))
        if hit and hit.get("name"):
            got = theme_id(hit["name"], {"_library": hit["name"]})
            if _ID.match(got):
                return got
    except Exception as e:
        print("theme engine: theme id not looked up in the library:", type(e).__name__, str(e)[:100])
    return tid


def promoted(rec: dict | None, on: bool, n: int) -> bool:
    rec = rec or {}
    return bool(on) and int(rec.get("streak") or 0) >= n and not rec.get("held")


def resolve(r: str, tid: str, env: dict | None = None, cfg: dict | None = None, st: dict | None = None) -> tuple[str, str, str]:
    """(the mode served, where it came from, the mode before promotion)."""
    cfg = stored() if cfg is None else cfg
    base, why = base_mode(r, tid, env, cfg)
    if base == "shadow":
        on, n, _ = auto_rule(env, cfg)
        if on and promoted((states() if st is None else st).get(f"{r}:{tid}"), on, n):
            return "v2", "promoted", base
    return base, why, base


def served_mode(r: str, tid: str, env: dict | None = None) -> str:
    return resolve(r, tid, env)[0]


def is_strict(r: str, tid: str) -> bool:
    """Whether the theme is built with industry layers only (its stricter rebuild passed and nothing has rolled it back)."""
    try:
        return bool((states().get(f"{r}:{tid}") or {}).get("strict"))
    except Exception:
        return False


def any_on_engine(env: dict | None = None) -> tuple[bool, set[str]]:
    """(every market, the markets with a theme) the stored choices put on the engine (for the nightly index; serve's env is read there)."""
    cfg = stored()
    if cfg.get("rollback_all"):
        return False, set()
    a = cfg.get("all")
    if isinstance(a, dict) and a.get("mode") in ("v2data", "shadow", "v2"):
        return True, set()
    return False, {k.split(":", 1)[0] for k, v in (cfg.get("themes") or {}).items() if isinstance(v, dict) and v.get("mode") not in (None, "v1")}


# ---------- the owner's changes, audited ----------
def audit(line: dict) -> dict:
    line = {"at": _now_iso(), **line}

    def fn(cur):
        from .. import db
        log = db.json_value(cur, [])
        return json.dumps(([x for x in log if isinstance(x, dict)] + [line])[-AUDIT_KEEP:], ensure_ascii=False)
    try:
        _update(AUDIT, fn)
    except Exception as e:
        print("theme engine: switch change not logged:", type(e).__name__, str(e)[:100])
    print("admin: theme engine switch:", json.dumps(line, ensure_ascii=False))
    return line


def audit_log(limit: int = 50) -> list[dict]:
    try:
        got = _load(AUDIT, [])
    except Exception:
        got = []
    return [x for x in got if isinstance(x, dict)][-limit:][::-1]


def _check_theme(region: str, theme_id: str) -> tuple[str, str]:
    r, tid = str(region or "").strip().upper(), str(theme_id or "").strip().lower()
    if r not in REGIONS or not _ID.match(tid):
        raise ValueError("give the market (IN or US) and the theme's id")
    return r, tid


def _change(key: str, fn) -> Any:
    """Apply fn(dict) -> result to a stored JSON dict atomically; returns fn's result from the run that was written."""
    out: dict = {}

    def text(cur):
        from .. import db
        d = db.json_value(cur, {})
        out["result"] = fn(d)
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    _update(key, text)
    forget()
    return out.get("result")


def set_mode(scope: str, mode: str, region: str = "", theme_id: str = "", by: str = "", reason: str = "", action: str = "mode") -> dict:
    """The owner's mode for one theme (scope "theme") or every theme (scope "all"); mode "default" clears it. Choosing a global mode also
    lifts a global rollback. ValueError when refused."""
    from .serve import MODES
    if mode not in MODES + ("default",):
        raise ValueError(f"mode must be one of {', '.join(MODES)} or default")
    reason = " ".join(str(reason or "").split())[:300]
    entry = {"mode": mode, "by": by, "at": _now_iso(), "reason": reason}
    if scope == "theme":
        r, asked = _check_theme(region, theme_id)
        tid = library_id(r, asked)
        k = f"{r}:{tid}"

        def fn(d):
            themes = d.setdefault("themes", {})
            was = (stored_for(themes, r, tid) or {}).get("mode")
            for x in [x for x in themes if x != k and x.startswith(f"{r}:") and canon(r, x[len(r) + 1:]) == canon(r, tid)]:
                themes.pop(x, None)             # ops20: a choice stored under another spelling of the theme is replaced by this one
            if mode == "default":
                themes.pop(k, None)
            else:
                themes[k] = entry
            return was
        was = _change(SETTING, fn)
        if mode in ("default", "v1", "v2data", "v2"):
            reset(r, tid)                       # a theme taken out of shadow by hand starts its streak again when it comes back
        return audit({"by": by, "action": action, "scope": "theme", "region": r, "theme_id": tid, "from": was, "to": mode, "reason": reason,
                      **({"asked": asked} if asked != tid else {})})
    if scope == "all":
        def fn(d):
            was = (d.get("all") or {}).get("mode")
            if mode == "default":
                d.pop("all", None)
            else:
                d["all"] = entry
            lifted = d.pop("rollback_all", None) is not None
            return was, lifted
        was, lifted = _change(SETTING, fn)
        return audit({"by": by, "action": "mode", "scope": "all", "from": was, "to": mode, "rollback_lifted": lifted, "reason": reason})
    raise ValueError("scope must be theme or all")


def reset(r: str, tid: str | None = None) -> None:
    """A theme's (or, with no id, every theme's) streak, hold and strict build cleared: it must pass PROMOTE_N builds again."""
    def fn(d):
        for k, rec in d.items():
            if isinstance(rec, dict) and (tid is None or k == f"{r}:{tid}"):
                rec.update(streak=0, held=None, strict=False, strict_tried=False, alerted=False, counted_key="")
    _change(STATE, fn)


def rollback(scope: str, region: str = "", theme_id: str = "", by: str = "", reason: str = "") -> dict:
    """One click back to v1: one theme (its stored mode set to "v1", its streak and strict build cleared), or every theme (a stored
    rollback that wins over every other setting, every streak cleared). Lifted by `lift` or by choosing a global mode."""
    reason = " ".join(str(reason or "").split())[:300] or "rollback"
    if scope == "theme":
        return set_mode("theme", "v1", region, theme_id, by, reason, action="rollback")
    if scope == "all":
        entry = {"by": by, "at": _now_iso(), "reason": reason}
        _change(SETTING, lambda d: d.__setitem__("rollback_all", entry))
        try:
            _change(STATE, lambda d: [rec.update(streak=0, held=None, strict=False, strict_tried=False, alerted=False, counted_key="")
                                      for rec in d.values() if isinstance(rec, dict)])
        except Exception as e:
            print("theme engine: streaks not cleared:", type(e).__name__, str(e)[:100])
        return audit({"by": by, "action": "rollback", "scope": "all", "reason": reason})
    raise ValueError("scope must be theme or all")


def lift(by: str = "", reason: str = "") -> dict:
    lifted = _change(SETTING, lambda d: d.pop("rollback_all", None) is not None)
    return audit({"by": by, "action": "lift_rollback", "scope": "all", "lifted": bool(lifted), "reason": " ".join(str(reason or "").split())[:300]})


def set_auto(on: bool, n: int | None = None, by: str = "", reason: str = "") -> dict:
    n = max(1, min(int(n or PROMOTE_N), 30))
    entry = {"on": bool(on), "n": n, "by": by, "at": _now_iso()}

    def fn(d):
        was = d.get("auto")
        d["auto"] = entry
        return was
    was = _change(SETTING, fn)
    return audit({"by": by, "action": "auto_promotion", "from": was, "to": {"on": bool(on), "n": n}, "reason": " ".join(str(reason or "").split())[:300]})


# ---------- grading a shadow build ----------
# What a build did not have that leaves no printed figure unchecked: no must-consider list was read (M7 tests nothing: recall, not
# correctness) and conglomerates with no stored segment (F5 then counts none of them: they are listed, in no total, the stricter way).
# A build whose only incomplete notes are these is graded by its score, the notes kept as caveats. Any other note (figures or revenue
# missing, a documents' build or a check that did not run) leaves the build undecided.
CAVEATS = ("must-lists:", "segments:")


def letter(score: int) -> str:
    return "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"


def summary(report, findings_max: int = STORED_FINDINGS) -> dict:
    """A GateReport (or v1_grade's dict) as the switch keeps it."""
    if isinstance(report, dict):
        return {k: report.get(k) for k in ("grade", "score", "counts", "source", "made_at", "key", "pages")} | {
            "passed": not (report.get("counts") or {}).get("P0"), "incomplete": [], "findings": list(report.get("findings") or [])[:findings_max]}
    order = {"P0": 0, "P1": 1, "P2": 2}
    fs = sorted(report.findings, key=lambda f: order.get(f.severity, 3))
    notes = list(report.incomplete)
    blocking = [n for n in notes if not n.startswith(CAVEATS)]
    grade = report.grade
    if grade == "incomplete" and not blocking:
        grade = letter(report.score)              # only data-coverage caveats: graded by its score, the caveats kept beside the grade
    return {"grade": grade, "score": report.score, "counts": dict(report.counts), "passed": report.passed,
            "incomplete": blocking[:10], "caveats": [n for n in notes if n.startswith(CAVEATS)][:10],
            "findings": [{"code": f.code, "severity": f.severity, "subject": f.subject, "message": str(f.message)[:240]} for f in fs[:findings_max]]}


def judge(v1: dict | None, v2: dict) -> tuple[bool | None, str]:
    """(True: the build passes; False: it fails; None: undecided, why). Passes when v2 has no P0, every check ran, its grade is B or better
    and at least v1's."""
    p0 = int((v2.get("counts") or {}).get("P0") or 0)
    if p0 or v2.get("passed") is False:
        return False, f"the v2 build has {p0} P0 finding{'s' if p0 != 1 else ''}"
    if v2.get("grade") == "incomplete" or v2.get("incomplete"):
        return None, "some v2 checks could not run: " + "; ".join(v2.get("incomplete") or [])[:200]
    g2 = RANK.get(str(v2.get("grade")), 0)
    if g2 < RANK[MIN_GRADE]:
        return False, f"the v2 grade {v2.get('grade')} is below {MIN_GRADE}"
    if not v1 or v1.get("grade") not in RANK:
        return None, "no v1 grade yet"
    if g2 < RANK[v1["grade"]]:
        return False, f"the v2 grade {v2.get('grade')} is below v1's {v1['grade']}"
    return True, ""


def doc_gate(model, about: dict | None = None, primer: dict | None = None):
    """The documents' gates on what the model makes (serve_web: its three documents, the web page's scenes at both widths, the analysis
    deck and guide laid out page by page); serve_web.NotReady when docs/ is not in this build."""
    from . import serve_web
    from .gates.run import run_docs
    builders = serve_web.doc_builders(about, primer)
    if "web" not in builders:
        raise serve_web.NotReady("docs.web")
    docs = {k: serve_web._json(fn(model)) for k, fn in builders.items()}
    return run_docs(model, docs, scenes=serve_web.scenes_of(docs["web"]), paged=tuple(k for k in ("analysis", "guide") if k in docs))


def whole_gate(built, words=None, gate=None):
    """The whole gate of one build: its model's report with its documents' (gates/run.combined). A documents' build that fails is said as
    an incomplete check, never as a pass."""
    from .contracts import GateReport
    from .gates.run import combined
    gate = gate or doc_gate
    about, primer = words if words else (None, None)
    try:
        docs = gate(built.model, about, primer)
    except Exception as e:
        docs = GateReport(stage="docs", incomplete=[f"documents: not built ({type(e).__name__}: {str(e)[:120]})"], grade="incomplete")
    return combined(built.report, docs)


def strict_build(r: str, theme: str, m: dict, dive: dict | None, store, readers):
    from . import serve
    return serve.build(r, theme, m, dive, store, readers, asker=serve.lens_asker(store), strict=True)


def _alert(subject: str, text: str) -> int:
    from .. import alerts
    return alerts.tell_admins(subject, text, label="Theme engine", url="/admin")


def _keep_findings(store, r: str, tid: str, side: str, summ: dict | None) -> None:
    if summ is None:
        return
    try:
        store.put("gates", ["switch", r, tid, side], summ, label=tid, region=r)
    except Exception as e:
        print("theme engine: switch findings not kept:", type(e).__name__, str(e)[:100])


def kept_findings(store, r: str, tid: str, side: str) -> dict | None:
    try:
        return store.get("gates", ["switch", r, tid, side])
    except Exception:
        return None


def _listed(summ: dict | None) -> dict | None:
    if summ is None:
        return None
    return {**{k: v for k, v in summ.items() if k != "findings"}, "findings": list(summ.get("findings") or [])[:LISTED_FINDINGS]}


def after_build(r: str, theme: str, m: dict, dive: dict | None, built, store, readers=None, *, base: str | None = None, env: dict | None = None,
                gate=None, v1_grader=None, rebuild=None, words=None, alert=None, keep=None) -> dict | None:
    """Grade one engine build of a theme against v1 and record it (see the module's note); returns the theme's record. Never raises."""
    from . import serve
    tid = serve.theme_id(theme, m)
    try:
        return _after_build(r, tid, theme, m, dive, built, store, readers, base, env, gate, v1_grader, rebuild, words, alert, keep)
    except Exception as e:
        print("theme engine: switch build not graded:", type(e).__name__, str(e)[:160])
        return None


def _after_build(r, tid, theme, m, dive, built, store, readers, base, env, gate, v1_grader, rebuild, words, alert, keep):
    from . import serve, v1_grade
    k = f"{r}:{tid}"
    base = base or base_mode(r, tid, env)[0]
    try:
        prev = _load(STATE, {}).get(k) or {}
    except Exception:
        prev = {}
    v1 = (v1_grader or v1_grade.grade)(r, theme, m, dive, store)
    v1s = summary(v1) if v1 else None
    last = (prev.get("builds") or [{}])[-1]
    if last.get("model_key") == built.model_key and last.get("v1_key") == (v1s or {}).get("key"):
        return prev                              # this model against this v1 deck is graded already
    if words is None and readers is not None:
        words = serve.words_for(r, theme, m, built.model, readers)
    v2s = summary(whole_gate(built, words, gate))
    _graded(store, r, tid, built.model_key, v2s)
    ok, why = judge(v1s, v2s)
    strict = bool(prev.get("strict"))
    tried = bool(prev.get("strict_tried"))
    held_now = False
    model_key = built.model_key
    if ok is False and base == "shadow":
        if not strict and not tried:
            tried = True
            try:
                b2 = (rebuild or strict_build)(r, theme, m, dive, store, readers)
                s2 = summary(whole_gate(b2, words, gate))
                ok2, why2 = judge(v1s, s2)
            except Exception as e:
                b2, s2, ok2, why2 = None, None, False, f"the stricter rebuild failed: {type(e).__name__}: {str(e)[:120]}"
            if b2 is not None and s2 is not None:
                _graded(store, r, tid, b2.model_key, s2)
            if ok2:
                ok, why, v2s, strict, model_key = True, "passed on its stricter rebuild (industry layers only)", s2, True, b2.model_key
                (keep or serve.keep)(b2, store, r, tid)
            else:
                why = f"{why}; its stricter rebuild (industry layers only) failed too: {why2}"
                held_now = True
        else:
            held_now = True
    _keep_findings(store, r, tid, "v1", v1s)
    _keep_findings(store, r, tid, "v2", v2s)
    _would_serve(r, tid, theme, m, built, store, v1s, v2s, model_key, words, gate, env)
    on, n, _ = auto_rule(env)
    out: dict = {}

    def fn(d):
        rec = d.get(k) if isinstance(d.get(k), dict) else {}
        before = promoted(rec, on, n)
        counts = ok is True and model_key != rec.get("counted_key")
        entry = {"at": _now_iso(), "model_key": built.model_key, "v1_key": (v1s or {}).get("key"), "v1": (v1s or {}).get("grade"),
                 "v2": v2s.get("grade"), "score": v2s.get("score"), "ok": ok, "why": why, "strict": strict}
        streak = int(rec.get("streak") or 0)
        if ok is True:
            streak, held, tried_ = (streak + 1 if counts else streak), None, False
        elif ok is False:
            streak, held, tried_ = 0, ({"at": entry["at"], "why": why} if held_now else rec.get("held")), tried
        else:
            held, tried_ = rec.get("held"), tried
        rec = {**rec, "region": r, "theme_id": tid, "theme": (m or {}).get("_library") or theme, "at": entry["at"], "base": base,
               "v1": _listed(v1s) or rec.get("v1"), "v2": _listed(v2s), "streak": streak, "need": n, "strict": strict, "strict_tried": tried_,
               "held": held, "builds": (list(rec.get("builds") or []) + [entry])[-BUILDS_KEPT:], "last_ok": ok, "last_why": why,
               "counted_key": model_key if counts else rec.get("counted_key", ""),
               "alerted": False if ok is True else bool(rec.get("alerted"))}
        d[k] = rec
        if len(d) > STATE_MAX:
            for old in sorted((x for x in d if x != k and not promoted(d[x], on, n)), key=lambda x: str(d[x].get("at") or ""))[:len(d) - STATE_MAX]:
                d.pop(old, None)
        out.update(rec=rec, before=before, after=promoted(rec, on, n))
        return rec
    _change(STATE, fn)
    rec = out["rec"]
    if base == "shadow" and out["after"] and not out["before"]:
        audit({"by": "auto", "action": "promoted", "scope": "theme", "region": r, "theme_id": tid, "from": "shadow", "to": "v2",
               "reason": f"{rec['streak']} builds in a row graded {v2s.get('grade')} with v1 at {(v1s or {}).get('grade')}"})
    if base == "shadow" and rec.get("held") and not rec.get("alerted"):
        name = rec.get("theme") or tid
        text = (f"The theme engine's build of {name} ({r}) failed its switch check and so did its stricter rebuild (industry layers only), "
                f"so the theme stays on v1. {why}. v2 grade {v2s.get('grade')} (score {v2s.get('score')}), v1 grade "
                f"{(v1s or {}).get('grade') or 'not known'}. Admin -> Library -> Engine comparison shows the findings.")
        try:
            (alert or _alert)(f"Theme engine: {name} ({r}) stays on v1", text)
        except Exception as e:
            print("theme engine: admin alert not sent:", type(e).__name__, str(e)[:100])
        _change(STATE, lambda d: (d.get(k) or {}).__setitem__("alerted", True) if isinstance(d.get(k), dict) else None)
        rec = {**rec, "alerted": True}
    return rec


# ---------- serve170: the best version served (best.py) ----------
def _graded(store, r: str, tid: str, model_key: str, summ: dict) -> None:
    """A graded build's whole grade kept for serving (best.remember), and the build kept as the last good one when it has no P0."""
    from . import best
    try:
        best.remember(store, r, tid, model_key, summ)
        best.note_good(store, r, tid, model_key, summ)
    except Exception as e:
        print("theme engine: build grade not kept for serving:", type(e).__name__, str(e)[:100])


def _would_serve(r, tid, theme, m, built, store, v1s, v2s, model_key, words, gate, env) -> None:
    """Under shadow, the version that WOULD be served (best.choose over this build, the last good one and v1's deck), recorded on the switch
    row; what is served is unchanged (v1). A theme served by the engine records its own choice where it is served (serve._best)."""
    from . import best
    try:
        if resolve(r, tid, env)[0] != "shadow":
            return
        new = {**v2s, "id": "new", "model_key": model_key}
        good, _model = best.good_candidate(store, r, tid, model_key, words, gate)
        v1c = {**v1s, "id": "v1"} if v1s and v1s.get("grade") is not None else None
        cands = [c for c in (new, good, v1c) if c]
        pick = best.choose(cands)
        served = pick["served"]
        if served is None:
            ptr = store.published(r, tid)
            served = best.legacy(bool(getattr(built.report, "passed", False)) and model_key == built.model_key,
                                 bool(ptr and ptr.get("model_key") not in ("", model_key)))
        chosen = {"new": new, "good": good, "v1": v1c}.get(served)
        best.record(r, tid, best.decision(cands, pick, served, "shadow", True, chosen), (m or {}).get("_library") or theme)
    except Exception as e:
        print("theme engine: the version that would be served not recorded:", type(e).__name__, str(e)[:100])


def known_issues_list(env: dict | None = None) -> dict:
    """Admin: the themes served by the engine whose served version has known issues (or that no build passes), worst first (most P0, then
    the lowest score); and, apart, the shadow themes whose would-be version has them."""
    forget()
    cfg, st = stored(), states()
    served, would = [], []
    for k, rec in st.items():
        sv = (rec or {}).get("serve") if isinstance(rec, dict) else None
        if not isinstance(sv, dict) or ":" not in k or not (sv.get("known_issues") or sv.get("urgent")):
            continue
        r, _, tid = k.partition(":")
        mode = resolve(r, tid, env, cfg, st)[0]
        line = {"region": r, "theme_id": tid, "theme": rec.get("theme") or tid, "mode": mode, "served": sv.get("served"), "why": sv.get("why"),
                "urgent": bool(sv.get("urgent")), "known_issues": int(sv.get("known_issues") or 0), "grade": sv.get("grade"),
                "score": sv.get("score"), "at": sv.get("at"), "candidates": sv.get("candidates") or []}
        if mode in ("v2data", "v2") and not sv.get("would"):
            served.append(line)
        elif mode == "shadow" and sv.get("would"):
            would.append(line)

    def worst(x):
        try:
            sc = int(x.get("score") or 0)
        except (TypeError, ValueError):
            sc = 0
        return (-x["known_issues"], not x["urgent"], sc, x["region"], x["theme"].lower())
    return {"themes": sorted(served, key=worst), "shadow": sorted(would, key=worst)}


# ---------- Admin -> Library ----------
def row(k: str, rec: dict | None, cfg: dict, env: dict | None = None, st: dict | None = None) -> dict:
    r, _, tid = k.partition(":")
    mode, why, base = resolve(r, tid, env, cfg, st)
    rec = rec or {}
    on, n, _ = auto_rule(env, cfg)
    return {"region": r, "theme_id": tid, "theme": rec.get("theme") or tid, "mode": mode, "why": why, "base": base,
            "stored": ((cfg.get("themes") or {}).get(k) or {}).get("mode"), "v1": rec.get("v1"), "v2": rec.get("v2"),
            "streak": int(rec.get("streak") or 0), "need": n, "strict": bool(rec.get("strict")), "held": rec.get("held"),
            "last_ok": rec.get("last_ok"), "last_why": rec.get("last_why") or "", "at": rec.get("at"), "builds": list(rec.get("builds") or [])[-5:],
            "promoted": mode == "v2" and why == "promoted",
            # serve170: the version served (or, under shadow, the one that would be) and why, and whether no candidate passes
            "serve": rec.get("serve"), "urgent": bool((rec.get("serve") or {}).get("urgent"))}


def overview(env: dict | None = None) -> dict:
    from .serve import overrides
    env = os.environ if env is None else env
    forget()
    cfg, st = stored(), states()
    keys = set((cfg.get("themes") or {})) | set(overrides(env)) | {k for k, v in st.items() if isinstance(v, dict)}
    on, n, src = auto_rule(env, cfg)
    rows = [row(k, st.get(k), cfg, env, st) for k in keys if ":" in k]
    rows.sort(key=lambda x: (x["region"], x["theme"].lower()))
    return {"env": {"default": str(env.get("THEME_ENGINE") or "v1"), "themes": overrides(env)}, "all": cfg.get("all"),
            "rollback_all": cfg.get("rollback_all"), "auto": {"on": on, "n": n, "from": src}, "themes": rows, "audit": audit_log(50)}


router = APIRouter(prefix="/admin/theme-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


def _by(profile: dict) -> str:
    return str((profile or {}).get("email") or (profile or {}).get("id") or "")


class ModeBody(BaseModel):
    scope: Literal["theme", "all"]
    mode: Literal["v1", "shadow", "v2data", "v2", "default"]
    region: str = ""
    theme_id: str = ""
    q: str = ""                     # the library theme's name, when the theme's id is not given (serve.theme_id makes it)
    reason: str = ""


class RollbackBody(BaseModel):
    scope: Literal["theme", "all"]
    region: str = ""
    theme_id: str = ""
    q: str = ""
    reason: str = ""


def _tid(body) -> str:
    if body.theme_id or not body.q:
        return body.theme_id
    from .serve import theme_id
    return theme_id(body.q, {"_library": body.q})


class AutoBody(BaseModel):
    on: bool
    n: int = PROMOTE_N
    reason: str = ""


def _bad(e: ValueError):
    raise HTTPException(400, {"code": "bad_switch", "message": str(e)})


@router.get("/modes")
def modes_route(_=Depends(_admin())):
    return overview()


@router.put("/mode")
def mode_route(body: ModeBody, profile=Depends(_admin())):
    try:
        line = set_mode(body.scope, body.mode, body.region, _tid(body), _by(profile), body.reason)
    except ValueError as e:
        _bad(e)
    return {"ok": True, "change": line}


@router.post("/rollback")
def rollback_route(body: RollbackBody, profile=Depends(_admin())):
    try:
        line = rollback(body.scope, body.region, _tid(body), _by(profile), body.reason)
    except ValueError as e:
        _bad(e)
    return {"ok": True, "change": line}


@router.delete("/rollback")
def lift_route(reason: str = "", profile=Depends(_admin())):
    return {"ok": True, "change": lift(_by(profile), reason)}


@router.put("/auto")
def auto_route(body: AutoBody, profile=Depends(_admin())):
    return {"ok": True, "change": set_auto(body.on, body.n, _by(profile), body.reason)}


@router.get("/switch/{region}/{theme_id}")
def switch_route(region: str, theme_id: str, _=Depends(_admin())):
    from .store import Store
    try:
        r, tid = _check_theme(region, theme_id)
    except ValueError as e:
        _bad(e)
    tid = library_id(r, tid)
    forget()
    cfg, st = stored(), states()
    st_ = Store()
    from .serve import shadow_status
    return {**row(f"{r}:{tid}", st.get(f"{r}:{tid}"), cfg, None, st), "findings": {"v1": kept_findings(st_, r, tid, "v1"),
                                                                                "v2": kept_findings(st_, r, tid, "v2")},
            "shadow_last": shadow_status(r, tid)}         # ops20: this process's last shadow attempt for the theme, and what came of it
