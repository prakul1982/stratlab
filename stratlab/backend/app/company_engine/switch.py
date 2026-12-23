"""The company deck's switch (company plan 6.4; the theme engine's switch.py pattern, keys "cswitch:"): which version of the engine's deck a
company's download is, the grades kept for Admin, and rollback.

rm199 (the owner: "scrap the old one fully and let the new one take over everything"): today's deck (v1) is gone, and with it the "v1" and
"shadow" modes, the automatic promotion out of shadow and the grading against v1 (v1_grade.py). Modes (MODES):
- "v2" (the default everywhere): the better of the click's new build and the last good build (serve.py, best.py with subject "company");
- "last_good": the last passing build only, no new build served (the rollback).
A mode stored or set in the environment before (a company's row, the global mode, COMPANY_ENGINE or COMPANY_ENGINE_COMPANIES) of "v1" or
"shadow" reads as "v2" (`norm`), so nothing stored needs changing. Where a company's mode comes from, first match wins:
1. a global rollback the owner pressed (stored): "last_good" for every company, whatever else says;
2. the company's own mode, stored by the owner (PUT /admin/company-engine/mode, scope "company"; POST /admin/company-engine/rollback, scope
   "company", stores "last_good");
3. the company's mode in the environment (COMPANY_ENGINE_COMPANIES, "IN:TCS=last_good");
4. a global mode stored by the owner (PUT /admin/company-engine/mode, scope "all");
5. the environment's global mode (COMPANY_ENGINE), else "v2".

Each click build is graded here once (`after_build`, called by serve.py): the whole gate (gates/run.whole: the model's K report with the
deck's C, L, D, N and S checks), kept on the company's row with its recent builds and its streak of passing builds, for Admin. A build
passes when it has no P0, every check ran and its grade is B or better (`judge`); only a build with no P0 is ever served (best.choose).
The automatic-promotion switch (PUT /admin/company-engine/auto) is kept and shown, but there is no shadow to promote from: it serves
nothing.

Stored as JSON in the settings table: SETTING (the owner's choices), STATE (each company's grades, recent builds and streak; bounded) and
AUDIT (who changed what, when and why). Reads are cached TTL seconds in the process, so a download costs at most one settings read a TTL,
and none at all under the environment's default when nothing is stored (the cache holds the empty dict)."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

SETTING = "cswitch:modes"
STATE = "cswitch:state"
AUDIT = "cswitch:audit"
MODES = ("v2", "last_good")
RETIRED = ("v1", "shadow", "v2data")       # rm199: read as "v2" wherever they are still stored
AUDIT_KEEP = 200
BUILDS_KEPT = 10
LISTED_FINDINGS = 8
STORED_FINDINGS = 60
STATE_MAX = 600                  # companies the state keeps (the oldest dropped first)
TTL = 30.0
TTL_FAILED = 5.0
PROMOTE_N = 3                    # phase 2 (plan 6.4): three clean builds in a row
PROMOTE_GRADE = "A"              # a clean build: no P0, grade A, at least today's deck's
MIN_GRADE = "B"
# the golden set (tests/golden_company/companies.json; plan 8): automatic promotion waits until every one has passed its last build
GOLDEN = ("IN:HDFCBANK", "IN:BAJFINANCE", "IN:HDFCLIFE", "IN:APOLLOHOSP", "IN:ULTRACEMCO", "IN:MARUTI", "IN:TCS", "IN:SUNPHARMA",
          "IN:HINDUNILVR", "IN:ITC", "IN:TATAPOWER", "IN:BHARTIARTL", "IN:VOLTAS", "IN:GENSOL", "US:MSFT")
RANK = {"A": 5, "B": 4, "C": 3, "D": 2, "F": 1}
SUBJECT = "company"

_cache: dict[str, tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- stored settings ----------
def _get(key: str) -> str | None:
    from .. import db
    return db.get_setting(key)


def _update(key: str, fn) -> str | None:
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
        print("company engine: switch settings not read:", type(e).__name__, str(e)[:100])
        got, ttl = {}, TTL_FAILED
    if not isinstance(got, dict):
        got = {}
    with _cache_lock:
        _cache[key] = (now + ttl, got)
    return got


def forget() -> None:
    with _cache_lock:
        _cache.clear()


def stored() -> dict:
    """The owner's choices: {"all": {"mode", "by", "at", "reason"}, "rollback_all": {...}, "companies": {"<R>:<SYM>": {...}}}."""
    return _cached(SETTING)


def states() -> dict:
    """{"<R>:<SYM>": the company's switch record} (see after_build)."""
    return _cached(STATE)


def _change(key: str, fn) -> Any:
    """Apply fn(dict) -> result to a stored JSON dict atomically; returns fn's result from the run that was written."""
    out: dict = {}

    def text(cur):
        from .. import db
        d = db.json_value(cur, {})
        if not isinstance(d, dict):
            d = {}
        out["result"] = fn(d)
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    _update(key, text)
    forget()
    return out.get("result")


# ---------- the mode served ----------
def norm(mode) -> str | None:
    """A mode as it is served: one of MODES, a retired one ("v1", "shadow", "v2data") as "v2" (rm199), anything else None."""
    m = str(mode or "").strip()
    return "v2" if m in RETIRED else m if m in MODES else None


def overrides(env: dict | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    out = {}
    for part in str(env.get("COMPANY_ENGINE_COMPANIES") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k and norm(v):
            r, _, s = k.strip().partition(":")
            out[f"{r.upper()}:{s.upper()}"] = norm(v)
    return out


def env_mode(r: str, sym: str, env: dict | None = None) -> str:
    """The environment's mode alone (no stored choice read)."""
    env = os.environ if env is None else env
    return overrides(env).get(f"{r}:{sym}") or norm(env.get("COMPANY_ENGINE")) or "v2"


def auto_rule(env: dict | None = None, cfg: dict | None = None) -> tuple[bool, int, str]:
    """(on, N, from where): the owner's stored switch, else COMPANY_ENGINE_AUTO_PROMOTE / COMPANY_ENGINE_PROMOTE_N, else off and PROMOTE_N."""
    env = os.environ if env is None else env
    cfg = stored() if cfg is None else cfg
    a = cfg.get("auto") if isinstance(cfg.get("auto"), dict) else None
    try:
        n_env = max(1, int(env.get("COMPANY_ENGINE_PROMOTE_N") or PROMOTE_N))
    except ValueError:
        n_env = PROMOTE_N
    if a is not None:
        try:
            n = max(1, int(a.get("n") or n_env))
        except (TypeError, ValueError):
            n = n_env
        return bool(a.get("on")), n, "stored"
    on = str(env.get("COMPANY_ENGINE_AUTO_PROMOTE") or "").strip().lower() in ("1", "on", "true", "yes")
    return on, n_env, "env" if on else "default"


def golden_ready(st: dict | None = None, env: dict | None = None) -> tuple[bool, list[str]]:
    """(ready, the golden companies not passing yet): every golden company's last build passed. COMPANY_ENGINE_GOLDEN_GATE=off: ready."""
    env = os.environ if env is None else env
    if str(env.get("COMPANY_ENGINE_GOLDEN_GATE") or "").strip().lower() in ("0", "off", "false", "no"):
        return True, []
    st = states() if st is None else st
    waiting = [k for k in GOLDEN if not (isinstance(st.get(k), dict) and st[k].get("last_ok") is True)]
    return not waiting, waiting


def resolve(r: str, sym: str, env: dict | None = None, cfg: dict | None = None, st: dict | None = None) -> tuple[str, str]:
    """(the mode served, where it came from): "rollback_all" | "company" | "env_company" | "all" | "env" | "default"."""
    return base_mode(r, sym, env, cfg)


def base_mode(r: str, sym: str, env: dict | None = None, cfg: dict | None = None) -> tuple[str, str]:
    """(the mode, where it came from); a retired mode stored anywhere reads as "v2" (norm)."""
    env = os.environ if env is None else env
    cfg = stored() if cfg is None else cfg
    if cfg.get("rollback_all"):
        return "last_good", "rollback_all"
    c = (cfg.get("companies") or {}).get(f"{r}:{sym}")
    if isinstance(c, dict) and norm(c.get("mode")):
        return norm(c.get("mode")), "company"
    e = overrides(env).get(f"{r}:{sym}")
    if e:
        return e, "env_company"
    a = cfg.get("all")
    if isinstance(a, dict) and norm(a.get("mode")):
        return norm(a.get("mode")), "all"
    default = norm(env.get("COMPANY_ENGINE"))
    if default:
        return default, "env"
    return "v2", "default"


def served_mode(r: str, sym: str, env: dict | None = None) -> str:
    return resolve(r, sym, env)[0]


# ---------- the owner's changes, audited ----------
def audit(line: dict) -> dict:
    line = {"at": _now_iso(), **line}

    def fn(cur):
        from .. import db
        log = db.json_value(cur, [])
        log = log if isinstance(log, list) else []
        return json.dumps(([x for x in log if isinstance(x, dict)] + [line])[-AUDIT_KEEP:], ensure_ascii=False)
    try:
        _update(AUDIT, fn)
    except Exception as e:
        print("company engine: switch change not logged:", type(e).__name__, str(e)[:100])
    print("admin: company engine switch:", json.dumps(line, ensure_ascii=False))
    return line


def audit_log(limit: int = 50) -> list[dict]:
    try:
        got = _load(AUDIT, [])
    except Exception:
        got = []
    return [x for x in got if isinstance(x, dict)][-limit:][::-1] if isinstance(got, list) else []


def check_company(region: str, symbol: str) -> tuple[str, str]:
    from .inputs import REGIONS, SYMBOL
    r, s = str(region or "").strip().upper(), str(symbol or "").strip().upper()
    if r not in REGIONS or not SYMBOL.match(s):
        raise ValueError("give the market (IN or US) and the company's symbol")
    return r, s


def set_mode(scope: str, mode: str, region: str = "", symbol: str = "", by: str = "", reason: str = "", action: str = "mode") -> dict:
    """The owner's mode for one company (scope "company") or every company (scope "all"); mode "default" clears it. Choosing a global
    mode also lifts a global rollback. A retired mode ("v1", "shadow") is stored as "v2" (rm199). ValueError when refused."""
    if mode != "default" and not norm(mode):
        raise ValueError(f"mode must be one of {', '.join(MODES)} or default")
    mode = norm(mode) or mode
    reason = " ".join(str(reason or "").split())[:300]
    entry = {"mode": mode, "by": by, "at": _now_iso(), "reason": reason}
    if scope == "company":
        r, s = check_company(region, symbol)
        k = f"{r}:{s}"

        def fn(d):
            cs = d.setdefault("companies", {})
            was = (cs.get(k) or {}).get("mode")
            if mode == "default":
                cs.pop(k, None)
            else:
                cs[k] = entry
            return was
        was = _change(SETTING, fn)
        reset(r, s)                             # a company's mode changed by hand starts its streak of passing builds again
        return audit({"by": by, "action": action, "scope": "company", "region": r, "symbol": s, "from": was, "to": mode, "reason": reason})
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
    raise ValueError("scope must be company or all")


def reset(r: str, sym: str | None = None) -> None:
    """A company's (or, with no symbol, every company's) streak cleared."""
    def fn(d):
        for k, rec in d.items():
            if isinstance(rec, dict) and (sym is None or k == f"{r}:{sym}"):
                rec.update(streak=0, clean_streak=0, counted_key="")
    try:
        _change(STATE, fn)
    except Exception as e:
        print("company engine: streak not cleared:", type(e).__name__, str(e)[:100])


def rollback(scope: str, region: str = "", symbol: str = "", by: str = "", reason: str = "") -> dict:
    """One click to the last passing build only (rm199: no longer today's deck, which is gone): one company (its stored mode set to
    "last_good"), or every company (a stored rollback that wins over every other setting). Lifted by `lift` or by choosing a global mode."""
    reason = " ".join(str(reason or "").split())[:300] or "rollback"
    if scope == "company":
        return set_mode("company", "last_good", region, symbol, by, reason, action="rollback")
    if scope == "all":
        entry = {"by": by, "at": _now_iso(), "reason": reason}
        _change(SETTING, lambda d: d.__setitem__("rollback_all", entry))
        reset("", None)
        return audit({"by": by, "action": "rollback", "scope": "all", "reason": reason})
    raise ValueError("scope must be company or all")


def lift(by: str = "", reason: str = "") -> dict:
    lifted = _change(SETTING, lambda d: d.pop("rollback_all", None) is not None)
    return audit({"by": by, "action": "lift_rollback", "scope": "all", "lifted": bool(lifted), "reason": " ".join(str(reason or "").split())[:300]})


def set_auto(on: bool, n: int | None = None, by: str = "", reason: str = "") -> dict:
    """The owner's switch for automatic promotion (on or off, and N), audited."""
    n = max(1, min(int(n or PROMOTE_N), 30))
    entry = {"on": bool(on), "n": n, "by": by, "at": _now_iso()}

    def fn(d):
        was = d.get("auto")
        d["auto"] = entry
        return was
    was = _change(SETTING, fn)
    return audit({"by": by, "action": "auto_promotion", "from": was, "to": {"on": bool(on), "n": n},
                  "reason": " ".join(str(reason or "").split())[:300]})


# ---------- grading a build ----------
def letter(score: int) -> str:
    return "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"


def summary(report, findings_max: int = STORED_FINDINGS) -> dict:
    """A GateReport (or v1_grade's dict) as the switch keeps it (the theme switch's shape, which best.py and known_issues.py read)."""
    from . import versions
    if isinstance(report, dict):
        return {k: report.get(k) for k in ("grade", "score", "counts", "source", "made_at", "key", "pages")} | {
            "passed": not (report.get("counts") or {}).get("P0"), "incomplete": [], "findings": list(report.get("findings") or [])[:findings_max]}
    order = {"P0": 0, "P1": 1, "P2": 2}
    fs = sorted(report.findings, key=lambda f: order.get(f.severity, 3))
    return {"gates_v": versions.version("gates"), "grade": report.grade, "score": report.score, "counts": dict(report.counts), "passed": report.passed,
            "incomplete": list(report.incomplete)[:10],
            "findings": [{"code": f.code, "severity": f.severity, "subject": f.subject, "message": str(f.message)[:240]} for f in fs[:findings_max]]}


def whole_gate(built, words=None, gate=None):
    """The whole gate of one build (gates/run.whole), or `gate(built)` when given (tests). best.py calls it as the theme's."""
    if gate is not None:
        return gate(built)
    from .gates.run import whole
    return whole(built, getattr(built, "spec", None))


def judge(v2: dict) -> tuple[bool | None, str]:
    """(True: passes; False: fails; None: undecided, why). Passes when the build has no P0, every check ran and its grade is B or better
    (rm199: its own floor only; no comparison with today's deck, which is gone)."""
    p0 = int((v2.get("counts") or {}).get("P0") or 0)
    if p0 or v2.get("passed") is False:
        return False, f"the build has {p0} P0 finding{'s' if p0 != 1 else ''}"
    if v2.get("grade") == "incomplete" or v2.get("incomplete"):
        return None, "some checks could not run: " + "; ".join(v2.get("incomplete") or [])[:200]
    if RANK.get(str(v2.get("grade")), 0) < RANK[MIN_GRADE]:
        return False, f"the grade {v2.get('grade')} is below {MIN_GRADE}"
    return True, ""


def _keep_findings(store, r: str, sym: str, side: str, summ: dict | None) -> None:
    if summ is None:
        return
    try:
        store.put("gates", ["cswitch", r, sym, side], summ, label=sym, region=r)
    except Exception as e:
        print("company engine: switch findings not kept:", type(e).__name__, str(e)[:100])


def kept_findings(store, r: str, sym: str, side: str) -> dict | None:
    try:
        return store.get("gates", ["cswitch", r, sym, side])
    except Exception:
        return None


def _listed(summ: dict | None) -> dict | None:
    if summ is None:
        return None
    return {**{k: v for k, v in summ.items() if k != "findings"}, "findings": list(summ.get("findings") or [])[:LISTED_FINDINGS]}


def after_build(r: str, sym: str, built, store, v1: dict | None = None, *, name: str = "", env: dict | None = None, gate=None) -> dict | None:
    """Grade one engine build of a company (its whole gate; the grade best.py kept for it when there is one) and record it on the
    company's row; returns the record. `v1` is ignored (rm199: today's deck is gone; the argument stays for old callers). Never raises."""
    try:
        return _after_build(r, sym, built, store, name, env, gate)
    except Exception as e:
        print("company engine: switch build not graded:", type(e).__name__, str(e)[:160])
        return None


def _after_build(r, sym, built, store, name, env, gate):
    from ..theme_engine import best
    k = f"{r}:{sym}"
    v2s = best.graded(store, r, sym, built.model_key, SUBJECT) if gate is None else None
    if v2s is None:
        v2s = summary(whole_gate(built, None, gate))
        best.remember(store, r, sym, built.model_key, v2s, SUBJECT)
    best.note_good(store, r, sym, built.model_key, v2s, SUBJECT)
    ok, why = judge(v2s)
    _keep_findings(store, r, sym, "v2", v2s)
    mode = resolve(r, sym, env)[0]

    def fn(d):
        rec = d.get(k) if isinstance(d.get(k), dict) else {}
        if (list(rec.get("builds") or [{}]) or [{}])[-1].get("model_key") == built.model_key:
            return rec                           # this build is recorded already
        counts = ok is True and built.model_key != rec.get("counted_key")
        clean = ok is True and RANK.get(str(v2s.get("grade")), 0) >= RANK[PROMOTE_GRADE]
        entry = {"at": _now_iso(), "model_key": built.model_key, "v2": v2s.get("grade"), "score": v2s.get("score"), "ok": ok, "why": why,
                 "clean": clean}
        streak = int(rec.get("streak") or 0)
        streak = (streak + 1 if counts else streak) if ok is True else 0 if ok is False else streak
        clean_streak = int(rec.get("clean_streak") or 0)
        clean_streak = (clean_streak + 1 if counts else clean_streak) if clean else 0 if ok is not None else clean_streak
        rec = {**rec, "region": r, "symbol": sym, "name": name or rec.get("name") or sym, "at": entry["at"], "mode": mode,
               "v2": _listed(v2s), "streak": streak, "clean_streak": clean_streak,
               "builds": (list(rec.get("builds") or []) + [entry])[-BUILDS_KEPT:], "last_ok": ok, "last_why": why,
               "counted_key": built.model_key if counts else rec.get("counted_key", "")}
        rec.pop("v1", None)
        d[k] = rec
        if len(d) > STATE_MAX:
            keep = set(GOLDEN) | {k}
            for old in sorted((x for x in d if x not in keep), key=lambda x: str((d[x] or {}).get("at") or ""))[:len(d) - STATE_MAX]:
                d.pop(old, None)
        return rec
    rec = _change(STATE, fn)
    return rec


# ---------- Admin ----------
def row(k: str, rec: dict | None, cfg: dict, env: dict | None = None, st: dict | None = None) -> dict:
    r, _, sym = k.partition(":")
    mode, why = resolve(r, sym, env, cfg, st)
    rec = rec or {}
    _on, n, _src = auto_rule(env, cfg)
    return {"region": r, "symbol": sym, "name": rec.get("name") or sym, "mode": mode, "why": why,
            "stored": ((cfg.get("companies") or {}).get(k) or {}).get("mode"), "v1": None, "v2": rec.get("v2"),
            "streak": int(rec.get("streak") or 0), "clean_streak": int(rec.get("clean_streak") or 0), "need": n,
            "promoted": False, "golden": k in GOLDEN,
            "last_ok": rec.get("last_ok"), "last_why": rec.get("last_why") or "",
            "at": rec.get("at"), "builds": list(rec.get("builds") or [])[-5:], "serve": rec.get("serve"),
            "urgent": bool((rec.get("serve") or {}).get("urgent"))}


def overview(env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    forget()
    cfg, st = stored(), states()
    keys = set(cfg.get("companies") or {}) | set(overrides(env)) | {k for k, v in st.items() if isinstance(v, dict)}
    rows = sorted((row(k, st.get(k), cfg, env, st) for k in keys if ":" in k), key=lambda x: (x["region"], x["symbol"]))
    from . import serve
    on, n, src = auto_rule(env, cfg)
    ready, waiting = golden_ready(st, env)
    return {"env": {"default": norm(env.get("COMPANY_ENGINE")) or "v2", "companies": overrides(env)}, "all": cfg.get("all"),
            "rollback_all": cfg.get("rollback_all"), "auto": {"on": on, "n": n, "from": src, "grade": PROMOTE_GRADE, "golden_ready": ready,
                                                               "golden_waiting": waiting},
            "companies": rows, "audit": audit_log(50), "queue": serve.queue_status()}


def known_issues_list(env: dict | None = None) -> dict:
    """Admin: the companies whose served version has known issues or that have no version to serve (served "none", urgent), worst first.
    ("shadow" stays in the answer, empty: there is no shadow any more.)"""
    forget()
    cfg, st = stored(), states()
    served, would = [], []
    for k, rec in st.items():
        sv = (rec or {}).get("serve") if isinstance(rec, dict) else None
        if not isinstance(sv, dict) or ":" not in k or not (sv.get("known_issues") or sv.get("urgent")):
            continue
        r, _, sym = k.partition(":")
        mode = resolve(r, sym, env, cfg)[0]
        line = {"region": r, "symbol": sym, "name": rec.get("name") or sym, "mode": mode, "served": sv.get("served"), "why": sv.get("why"),
                "urgent": bool(sv.get("urgent")), "known_issues": int(sv.get("known_issues") or 0), "grade": sv.get("grade"),
                "score": sv.get("score"), "at": sv.get("at"), "candidates": sv.get("candidates") or []}
        if not sv.get("would"):
            served.append(line)

    def worst(x):
        try:
            sc = int(x.get("score") or 0)
        except (TypeError, ValueError):
            sc = 0
        return (-x["known_issues"], not x["urgent"], sc, x["region"], x["symbol"])
    return {"companies": sorted(served, key=worst), "shadow": sorted(would, key=worst)}


router = APIRouter(prefix="/admin/company-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


def _by(profile: dict) -> str:
    return str((profile or {}).get("email") or (profile or {}).get("id") or "")


class ModeBody(BaseModel):
    scope: Literal["company", "all"]
    mode: Literal["v2", "last_good", "default", "v1", "shadow"]          # rm199: "v1" and "shadow" are retired: stored as "v2"
    region: str = ""
    symbol: str = ""
    reason: str = ""


class AutoBody(BaseModel):
    on: bool
    n: int = PROMOTE_N
    reason: str = ""


class RollbackBody(BaseModel):
    scope: Literal["company", "all"]
    region: str = ""
    symbol: str = ""
    reason: str = ""


def _bad(e: ValueError):
    raise HTTPException(400, {"code": "bad_switch", "message": str(e)})


@router.get("/modes")
def modes_route(_=Depends(_admin())):
    return overview()


@router.put("/mode")
def mode_route(body: ModeBody, profile=Depends(_admin())):
    try:
        line = set_mode(body.scope, body.mode, body.region, body.symbol, _by(profile), body.reason)
    except ValueError as e:
        _bad(e)
    return {"ok": True, "change": line}


@router.post("/rollback")
def rollback_route(body: RollbackBody, profile=Depends(_admin())):
    try:
        line = rollback(body.scope, body.region, body.symbol, _by(profile), body.reason)
    except ValueError as e:
        _bad(e)
    return {"ok": True, "change": line}


@router.delete("/rollback")
def lift_route(reason: str = "", profile=Depends(_admin())):
    return {"ok": True, "change": lift(_by(profile), reason)}


@router.put("/auto")
def auto_route(body: AutoBody, profile=Depends(_admin())):
    """Automatic promotion on or off: stored and shown only (rm199: every company is on v2, so there is no shadow to promote from)."""
    return {"ok": True, "change": set_auto(body.on, body.n, _by(profile), body.reason)}


@router.get("/known-issues")
def known_issues_route(_=Depends(_admin())):
    return known_issues_list()


@router.get("/compare")
def compare_route(symbol: str, region: str = "IN", _=Depends(_admin())):
    """The engine's grades of one company: its findings, the version served and why, the builds (rm199: "v1" is always None)."""
    from ..theme_engine.store import Store
    try:
        r, s = check_company(region, symbol)
    except ValueError as e:
        _bad(e)
    forget()
    cfg, st = stored(), states()
    store = Store()
    from . import serve
    return {**row(f"{r}:{s}", st.get(f"{r}:{s}"), cfg, None, st), "findings": {"v1": None, "v2": kept_findings(store, r, s, "v2")},
            "shadow_last": serve.shadow_status(r, s)}
