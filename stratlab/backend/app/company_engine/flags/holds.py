"""D: the owner's holds on the checks (company plan 5.3 step 5, 9.2 "a correction path"; theme_engine/overrides.py's pattern): the owner can
hold any check of any company, with a reason that is required, and the hold stays across versions until it is lifted. A held check is never
printed (X9). Every hold and lift is logged with who and why.

Also kept here, for Admin: the checks the gate held on each company's latest build (gate X failed; flags/rules.apply), with why, so the
owner sees what was kept off the page.

Two settings rows: HOLDS_KEY {"holds": {"<region>:<SYM>:<check id>": {reason, by, at}}, "log": [...]}, and HELD_KEY {"<region>:<SYM>":
{at, model_key, held: [{id, why}]}}, both bounded. Admin routes: GET /admin/company-engine/flags, POST and DELETE
/admin/company-engine/flags/hold."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

HOLDS_KEY = "company:flags:holds"
HELD_KEY = "company:flags:held"
LOG_KEPT = 200
HELD_KEPT = 300
REASON_MIN = 10


def _get(get_setting=None):
    if get_setting is not None:
        return get_setting
    from ... import db
    return db.get_setting


def _set(set_setting=None):
    if set_setting is not None:
        return set_setting
    from ... import db
    return db.set_setting


def _read(key: str, get_setting=None) -> dict:
    try:
        v = json.loads(_get(get_setting)(key) or "null")
    except Exception:
        v = None
    return v if isinstance(v, dict) else {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key(region: str, symbol: str, flag_id: str = "") -> str:
    k = f"{str(region or 'IN').upper()}:{str(symbol or '').upper()}"
    return f"{k}:{flag_id}" if flag_id else k


def all_holds(get_setting=None) -> dict:
    return _read(HOLDS_KEY, get_setting).get("holds") or {}


def holds_for(region: str, symbol: str, get_setting=None) -> dict[str, str]:
    """{check id: the owner's reason} of one company's holds. {} when none or the store cannot be read (never raises)."""
    try:
        pre = _key(region, symbol) + ":"
        return {k[len(pre):]: str(v.get("reason") or "held") for k, v in all_holds(get_setting).items() if k.startswith(pre) and isinstance(v, dict)}
    except Exception as e:
        print("company flags: holds not read:", type(e).__name__, str(e)[:100])
        return {}


def check(flag_id: str, reason: str) -> str:
    """The reason as kept; a ValueError when the check is unknown or the reason is missing or too short."""
    from . import rules
    if flag_id not in rules.by_id():
        raise ValueError(f"no check '{flag_id}' in rules.json")
    r = " ".join(str(reason or "").split())
    if len(r) < REASON_MIN:
        raise ValueError(f"a reason is required (at least {REASON_MIN} characters)")
    return r[:500]


def put_hold(region: str, symbol: str, flag_id: str, reason: str, by: str = "owner", get_setting=None, set_setting=None) -> dict:
    r = check(flag_id, reason)
    if not str(symbol or "").strip():
        raise ValueError("a symbol is required")
    cur = _read(HOLDS_KEY, get_setting)
    holds = dict(cur.get("holds") or {})
    line = {"reason": r, "by": by, "at": _now()}
    holds[_key(region, symbol, flag_id)] = line
    log = (list(cur.get("log") or []) + [{"what": "hold", "key": _key(region, symbol, flag_id), **line}])[-LOG_KEPT:]
    _set(set_setting)(HOLDS_KEY, json.dumps({"holds": holds, "log": log}, separators=(",", ":")))
    return line


def lift(region: str, symbol: str, flag_id: str, by: str = "owner", reason: str = "", get_setting=None, set_setting=None) -> bool:
    cur = _read(HOLDS_KEY, get_setting)
    holds = dict(cur.get("holds") or {})
    k = _key(region, symbol, flag_id)
    if k not in holds:
        return False
    holds.pop(k)
    log = (list(cur.get("log") or []) + [{"what": "lift", "key": k, "reason": " ".join(str(reason or "").split())[:500], "by": by,
                                          "at": _now()}])[-LOG_KEPT:]
    _set(set_setting)(HOLDS_KEY, json.dumps({"holds": holds, "log": log}, separators=(",", ":")))
    return True


def note_held(region: str, symbol: str, held: list, model_key: str = "", get_setting=None, set_setting=None) -> None:
    """Keep the checks the gate (or the owner) held on a company's latest build, for Admin. Never raises."""
    try:
        cur = _read(HELD_KEY, get_setting)
        k = _key(region, symbol)
        cur.pop(k, None)
        cur[k] = {"at": _now(), "model_key": model_key, "held": [{"id": h.id, "why": h.held_why or ""} for h in held or []]}
        while len(cur) > HELD_KEPT:
            cur.pop(next(iter(cur)))
        _set(set_setting)(HELD_KEY, json.dumps(cur, separators=(",", ":")))
    except Exception as e:
        print("company flags: held not noted:", type(e).__name__, str(e)[:100])


def listing(get_setting=None) -> dict:
    """Admin's view: the owner's holds (with reasons), the checks the gate held on each company's latest build, and the log."""
    cur = _read(HOLDS_KEY, get_setting)
    held = _read(HELD_KEY, get_setting)
    holds = [{"key": k, "region": k.split(":")[0], "symbol": k.split(":")[1], "flag_id": k.split(":", 2)[2], **v}
             for k, v in sorted((cur.get("holds") or {}).items()) if isinstance(v, dict) and k.count(":") >= 2]
    gate = [{"company": k, "at": v.get("at"), "model_key": v.get("model_key"), "held": v.get("held") or []}
            for k, v in sorted(held.items(), key=lambda kv: str((kv[1] or {}).get("at") or ""), reverse=True)
            if isinstance(v, dict) and v.get("held")]
    from . import rules
    return {"holds": holds, "gate_held": gate, "log": list(reversed(cur.get("log") or []))[:50],
            "checks": [{"id": r["id"], "name": r["name"], "kind": r["kind"]} for r in rules.load()["rules"]]}


router = APIRouter(prefix="/admin/company-engine", tags=["admin"])


def _admin():
    from ...admin import admin_profile
    return admin_profile


def _by(profile: dict) -> str:
    return str((profile or {}).get("email") or (profile or {}).get("id") or "owner")


class HoldBody(BaseModel):
    region: str = "IN"
    symbol: str
    flag_id: str
    reason: str


@router.get("/flags")
def flags_route(_=Depends(_admin())):
    return listing()


@router.post("/flags/hold")
def hold_route(body: HoldBody, profile=Depends(_admin())):
    try:
        line = put_hold(body.region, body.symbol, body.flag_id, body.reason, _by(profile))
    except ValueError as e:
        raise HTTPException(400, {"code": "bad_hold", "message": str(e)})
    return {"ok": True, "hold": line}


@router.delete("/flags/hold")
def lift_route(symbol: str, flag_id: str, region: str = "IN", reason: str = "", profile=Depends(_admin())):
    return {"ok": lift(region, symbol, flag_id, _by(profile), reason)}
