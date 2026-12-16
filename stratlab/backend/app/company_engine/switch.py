"""The company deck's switch-over (company plan 6.4; the theme engine's switch.py pattern, keys "cswitch:"): which deck a company's
download is, the grades that decide it, and rollback.

Modes: "v1" (today's deck, the default everywhere), "shadow" (today's deck is served exactly as now; the engine builds the company's deck
behind it and grades it beside today's) and "v2" (the best graded version, best.py with subject "company"). Where a company's mode comes
from, first match wins:
1. a global rollback the owner pressed (stored): "v1" for every company, whatever else says;
2. the company's own mode, stored by the owner (PUT /admin/company-engine/mode, scope "company");
3. the company's mode in the environment (COMPANY_ENGINE_COMPANIES, "IN:TCS=shadow,US:MSFT=v2");
4. a global mode stored by the owner (PUT /admin/company-engine/mode, scope "all");
5. the environment's global mode (COMPANY_ENGINE), else "v1".
Rollback is one click per company or for all of them (the mode flip); the automatic switch to v2 (3 passing builds in a row) is phase 2's,
so a passing streak is counted and shown here but never acts.

Each shadow build is graded here (`after_build`): v2 is the whole gate (gates/run.whole: the model's K report with the deck's C, L, D, N
and S checks); v1 is today's deck as v1_grade.py graded it. It passes when v2 has no P0, every check ran, its grade is B or better and at
least v1's (`judge`). Under shadow the version that WOULD be served (best.choose over the new build, the last good build and v1) is
recorded on the company's row, so Admin can compare before anything is switched.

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
MODES = ("v1", "shadow", "v2")
AUDIT_KEEP = 200
BUILDS_KEPT = 10
LISTED_FINDINGS = 8
STORED_FINDINGS = 60
STATE_MAX = 600                  # companies the state keeps (the oldest dropped first)
TTL = 30.0
TTL_FAILED = 5.0
PROMOTE_N = 3                    # phase 2's rule: shown, never acted on in phase 1
MIN_GRADE = "B"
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
def overrides(env: dict | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    out = {}
    for part in str(env.get("COMPANY_ENGINE_COMPANIES") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k and v.strip() in MODES:
            r, _, s = k.strip().partition(":")
            out[f"{r.upper()}:{s.upper()}"] = v.strip()
    return out


def env_mode(r: str, sym: str, env: dict | None = None) -> str:
    """The environment's mode alone (no stored choice read)."""
    env = os.environ if env is None else env
    default = str(env.get("COMPANY_ENGINE") or "v1").strip()
    return overrides(env).get(f"{r}:{sym}") or (default if default in MODES else "v1")


def resolve(r: str, sym: str, env: dict | None = None, cfg: dict | None = None) -> tuple[str, str]:
    """(the mode served, where it came from): "rollback_all" | "company" | "env_company" | "all" | "env" | "default"."""
    env = os.environ if env is None else env
    cfg = stored() if cfg is None else cfg
    if cfg.get("rollback_all"):
        return "v1", "rollback_all"
    c = (cfg.get("companies") or {}).get(f"{r}:{sym}")
    if isinstance(c, dict) and c.get("mode") in MODES:
        return c["mode"], "company"
    e = overrides(env).get(f"{r}:{sym}")
    if e:
        return e, "env_company"
    a = cfg.get("all")
    if isinstance(a, dict) and a.get("mode") in MODES:
        return a["mode"], "all"
    default = str(env.get("COMPANY_ENGINE") or "").strip()
    if default in MODES:
        return default, "env"
    return "v1", "default"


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
    mode also lifts a global rollback. ValueError when refused."""
    if mode not in MODES + ("default",):
        raise ValueError(f"mode must be one of {', '.join(MODES)} or default")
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
        if mode != "shadow":
            reset(r, s)                         # a company taken out of shadow by hand starts its streak again when it comes back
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
                rec.update(streak=0, counted_key="")
    try:
        _change(STATE, fn)
    except Exception as e:
        print("company engine: streak not cleared:", type(e).__name__, str(e)[:100])


def rollback(scope: str, region: str = "", symbol: str = "", by: str = "", reason: str = "") -> dict:
    """One click back to today's deck: one company (its stored mode set to "v1"), or every company (a stored rollback that wins over every
    other setting). Lifted by `lift` or by choosing a global mode."""
    reason = " ".join(str(reason or "").split())[:300] or "rollback"
    if scope == "company":
        return set_mode("company", "v1", region, symbol, by, reason, action="rollback")
    if scope == "all":
        entry = {"by": by, "at": _now_iso(), "reason": reason}
        _change(SETTING, lambda d: d.__setitem__("rollback_all", entry))
        reset("", None)
        return audit({"by": by, "action": "rollback", "scope": "all", "reason": reason})
    raise ValueError("scope must be company or all")


def lift(by: str = "", reason: str = "") -> dict:
    lifted = _change(SETTING, lambda d: d.pop("rollback_all", None) is not None)
    return audit({"by": by, "action": "lift_rollback", "scope": "all", "lifted": bool(lifted), "reason": " ".join(str(reason or "").split())[:300]})


# ---------- grading a build ----------
def letter(score: int) -> str:
    return "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"


def summary(report, findings_max: int = STORED_FINDINGS) -> dict:
    """A GateReport (or v1_grade's dict) as the switch keeps it (the theme switch's shape, which best.py and known_issues.py read)."""
    if isinstance(report, dict):
        return {k: report.get(k) for k in ("grade", "score", "counts", "source", "made_at", "key", "pages")} | {
            "passed": not (report.get("counts") or {}).get("P0"), "incomplete": [], "findings": list(report.get("findings") or [])[:findings_max]}
    order = {"P0": 0, "P1": 1, "P2": 2}
    fs = sorted(report.findings, key=lambda f: order.get(f.severity, 3))
    return {"grade": report.grade, "score": report.score, "counts": dict(report.counts), "passed": report.passed,
            "incomplete": list(report.incomplete)[:10],
            "findings": [{"code": f.code, "severity": f.severity, "subject": f.subject, "message": str(f.message)[:240]} for f in fs[:findings_max]]}


def whole_gate(built, words=None, gate=None):
    """The whole gate of one build (gates/run.whole), or `gate(built)` when given (tests). best.py calls it as the theme's."""
    if gate is not None:
        return gate(built)
    from .gates.run import whole
    return whole(built, getattr(built, "spec", None))


def judge(v1: dict | None, v2: dict) -> tuple[bool | None, str]:
    """(True: passes; False: fails; None: undecided, why). Passes when v2 has no P0, every check ran, its grade is B or better and at
    least v1's."""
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
    """Grade one engine build of a company against today's deck (`v1`: v1_grade's grade, or None) and record it; returns the company's
    record. Never raises."""
    try:
        return _after_build(r, sym, built, store, v1, name, env, gate)
    except Exception as e:
        print("company engine: switch build not graded:", type(e).__name__, str(e)[:160])
        return None


def _after_build(r, sym, built, store, v1, name, env, gate):
    from ..theme_engine import best
    k = f"{r}:{sym}"
    v1s = summary(v1) if v1 else None
    v2s = summary(whole_gate(built, None, gate))
    best.remember(store, r, sym, built.model_key, v2s, SUBJECT)
    best.note_good(store, r, sym, built.model_key, v2s, SUBJECT)
    ok, why = judge(v1s, v2s)
    _keep_findings(store, r, sym, "v1", v1s)
    _keep_findings(store, r, sym, "v2", v2s)
    mode = resolve(r, sym, env)[0]

    def fn(d):
        rec = d.get(k) if isinstance(d.get(k), dict) else {}
        counts = ok is True and built.model_key != rec.get("counted_key")
        entry = {"at": _now_iso(), "model_key": built.model_key, "v1_key": (v1s or {}).get("key"), "v1": (v1s or {}).get("grade"),
                 "v2": v2s.get("grade"), "score": v2s.get("score"), "ok": ok, "why": why}
        streak = int(rec.get("streak") or 0)
        streak = (streak + 1 if counts else streak) if ok is True else 0 if ok is False else streak
        rec = {**rec, "region": r, "symbol": sym, "name": name or rec.get("name") or sym, "at": entry["at"], "mode": mode,
               "v1": _listed(v1s) or rec.get("v1"), "v2": _listed(v2s), "streak": streak, "need": PROMOTE_N,
               "builds": (list(rec.get("builds") or []) + [entry])[-BUILDS_KEPT:], "last_ok": ok, "last_why": why,
               "counted_key": built.model_key if counts else rec.get("counted_key", "")}
        d[k] = rec
        if len(d) > STATE_MAX:
            for old in sorted((x for x in d if x != k), key=lambda x: str((d[x] or {}).get("at") or ""))[:len(d) - STATE_MAX]:
                d.pop(old, None)
        return rec
    rec = _change(STATE, fn)
    _would_serve(r, sym, built, store, v1s, v2s, mode, name)
    forget()
    got = states().get(k)                    # with the would-be choice recorded on it
    return got if isinstance(got, dict) else rec


def _would_serve(r: str, sym: str, built, store, v1s: dict | None, v2s: dict, mode: str, name: str) -> None:
    """Under shadow, the version that WOULD be served (best.choose over this build, the last good one and today's deck), recorded on the
    company's row; what is served is unchanged (today's deck)."""
    from ..theme_engine import best
    if mode != "shadow":
        return
    try:
        new = {**v2s, "id": "new", "model_key": built.model_key}
        good, _m = best.good_candidate(store, r, sym, built.model_key, None, None, SUBJECT)
        v1c = {**v1s, "id": "v1"} if v1s and v1s.get("grade") is not None else None
        cands = [c for c in (new, good, v1c) if c]
        pick = best.choose(cands)
        served = pick["served"] or best.legacy(not best.p0(new), good is not None)
        chosen = {"new": new, "good": good, "v1": v1c}.get(served)
        best.record(r, sym, best.decision(cands, pick, served, "shadow", True, chosen), name or sym, SUBJECT)
    except Exception as e:
        print("company engine: the version that would be served not recorded:", type(e).__name__, str(e)[:100])


# ---------- Admin ----------
def row(k: str, rec: dict | None, cfg: dict, env: dict | None = None) -> dict:
    r, _, sym = k.partition(":")
    mode, why = resolve(r, sym, env, cfg)
    rec = rec or {}
    return {"region": r, "symbol": sym, "name": rec.get("name") or sym, "mode": mode, "why": why,
            "stored": ((cfg.get("companies") or {}).get(k) or {}).get("mode"), "v1": rec.get("v1"), "v2": rec.get("v2"),
            "streak": int(rec.get("streak") or 0), "need": PROMOTE_N, "last_ok": rec.get("last_ok"), "last_why": rec.get("last_why") or "",
            "at": rec.get("at"), "builds": list(rec.get("builds") or [])[-5:], "serve": rec.get("serve"),
            "urgent": bool((rec.get("serve") or {}).get("urgent"))}


def overview(env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    forget()
    cfg, st = stored(), states()
    keys = set(cfg.get("companies") or {}) | set(overrides(env)) | {k for k, v in st.items() if isinstance(v, dict)}
    rows = sorted((row(k, st.get(k), cfg, env) for k in keys if ":" in k), key=lambda x: (x["region"], x["symbol"]))
    from . import serve
    return {"env": {"default": str(env.get("COMPANY_ENGINE") or "v1"), "companies": overrides(env)}, "all": cfg.get("all"),
            "rollback_all": cfg.get("rollback_all"), "companies": rows, "audit": audit_log(50), "queue": serve.queue_status()}


def known_issues_list(env: dict | None = None) -> dict:
    """Admin: the companies served by the engine whose served version has known issues, worst first; and, apart, the shadow companies
    whose would-be version has them."""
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
        if mode == "v2" and not sv.get("would"):
            served.append(line)
        elif mode == "shadow" and sv.get("would"):
            would.append(line)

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
    mode: Literal["v1", "shadow", "v2", "default"]
    region: str = ""
    symbol: str = ""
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


@router.get("/known-issues")
def known_issues_route(_=Depends(_admin())):
    return known_issues_list()


@router.get("/compare")
def compare_route(symbol: str, region: str = "IN", _=Depends(_admin())):
    """Today's deck against the engine's for one company: both grades and their findings, the would-be choice, the builds."""
    from ..theme_engine.store import Store
    try:
        r, s = check_company(region, symbol)
    except ValueError as e:
        _bad(e)
    forget()
    cfg, st = stored(), states()
    store = Store()
    from . import serve
    return {**row(f"{r}:{s}", st.get(f"{r}:{s}"), cfg), "findings": {"v1": kept_findings(store, r, s, "v1"), "v2": kept_findings(store, r, s, "v2")},
            "shadow_last": serve.shadow_status(r, s)}
