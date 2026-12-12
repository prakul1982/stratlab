"""The owner's membership overrides (plan 6 "stability comes from owner overrides with a reason", owner decision 12).

- Kept as JSON in the settings table under SETTING: {"<region>:<theme id>": {"<SYMBOL>": {"role", "layer", "reason", "by", "at"}}}. The key
  holds no version, so an override persists across engine and stage versions; it is applied last (universe/roles.py), as decided_by
  "owner" with an "owner" evidence item carrying its reason, and always counted at high confidence when its role is core.
- A reason is mandatory: an override without one is refused, never kept.
- Admin routes (owner only, admin_profile): GET /admin/theme-engine/overrides (one theme's, or all), PUT to set one, DELETE to remove one.
  Setting one changes no live theme by itself: the next build applies it."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .contracts import Role

SETTING = "theme_engine:overrides"
ROLES = ("core", "adjacent", "supplier", "customer", "conglomerate_segment", "excluded", "unconfirmed")
REASON_MIN = 8


def _get(get_setting=None):
    if get_setting is None:
        from .. import db
        get_setting = db.get_setting
    return get_setting


def _set(set_setting=None):
    if set_setting is None:
        from .. import db
        set_setting = db.set_setting
    return set_setting


def load_all(get_setting=None) -> dict:
    try:
        raw = _get(get_setting)(SETTING)
        got = json.loads(raw) if raw else {}
    except Exception as e:
        print("theme engine: overrides not read:", type(e).__name__, str(e)[:100])
        got = {}
    return got if isinstance(got, dict) else {}


def for_theme(region: str, theme_id: str, get_setting=None) -> dict[str, dict]:
    """{symbol: override} for one theme."""
    got = load_all(get_setting).get(f"{region}:{theme_id}") or {}
    return {str(k).upper(): v for k, v in got.items() if isinstance(v, dict) and v.get("reason")}


def check(role: str, reason: str) -> str:
    """"" when an override may be kept, else why not."""
    if role not in ROLES:
        return f"role must be one of {', '.join(ROLES)}"
    if len(" ".join(str(reason or "").split())) < REASON_MIN:
        return "a reason is required (a sentence saying why)"
    return ""


def put(region: str, theme_id: str, symbol: str, role: str, reason: str, layer: str | None = None, by: str = "owner",
        get_setting=None, set_setting=None, now: str | None = None) -> dict:
    """Keep one override; ValueError when it is refused (check())."""
    bad = check(role, reason)
    if bad:
        raise ValueError(bad)
    allx = load_all(get_setting)
    k = f"{region}:{theme_id}"
    ov = {"role": role, "layer": layer or None, "reason": " ".join(str(reason).split()), "by": by,
          "at": now or datetime.now(timezone.utc).isoformat(timespec="seconds")}
    allx.setdefault(k, {})[str(symbol).upper()] = ov
    _set(set_setting)(SETTING, json.dumps(allx, ensure_ascii=False, sort_keys=True))
    return ov


def remove(region: str, theme_id: str, symbol: str, get_setting=None, set_setting=None) -> bool:
    allx = load_all(get_setting)
    k = f"{region}:{theme_id}"
    if str(symbol).upper() not in (allx.get(k) or {}):
        return False
    allx[k].pop(str(symbol).upper())
    if not allx[k]:
        allx.pop(k)
    _set(set_setting)(SETTING, json.dumps(allx, ensure_ascii=False, sort_keys=True))
    return True


# ---------- admin routes ----------
router = APIRouter(prefix="/admin/theme-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


class OverrideBody(BaseModel):
    region: str
    theme_id: str
    symbol: str
    role: Role
    reason: str
    layer: str | None = None


@router.get("/overrides")
def list_overrides(region: str = "", theme_id: str = "", _=Depends(_admin())):
    allx = load_all()
    if region and theme_id:
        return {"overrides": allx.get(f"{region}:{theme_id}") or {}}
    return {"overrides": allx}


@router.put("/overrides")
def set_override(body: OverrideBody, _=Depends(_admin())):
    try:
        ov = put(body.region, body.theme_id, body.symbol, body.role, body.reason, body.layer, by="owner")
    except ValueError as e:
        raise HTTPException(400, {"code": "bad_override", "message": str(e)})
    return {"ok": True, "override": ov}


@router.delete("/overrides")
def delete_override(region: str, theme_id: str, symbol: str, _=Depends(_admin())):
    return {"ok": remove(region, theme_id, symbol)}


# ---------- re-validation reports (universe/revalidate.py), beside the overrides they lead to ----------
_running: dict = {}


@router.get("/revalidate")
def revalidate_index(_=Depends(_admin())):
    """Every re-validated theme's line: churn, whether the owner should review it, joined, left and P0 findings."""
    from .. import db
    from .universe import revalidate as RV
    try:
        idx = json.loads(db.get_setting(RV.INDEX_SETTING) or "{}")
    except Exception:
        idx = {}
    return {"themes": idx, "running": bool(_running.get("on"))}


@router.get("/revalidate/{region}/{theme_id}")
def revalidate_report(region: str, theme_id: str, _=Depends(_admin())):
    from .store import Store
    from .universe import revalidate as RV
    rep = RV.kept(region, theme_id, Store())
    if rep is None:
        raise HTTPException(404, {"code": "not_found", "message": "No re-validation report for that theme yet."})
    return rep


@router.post("/revalidate")
def revalidate_run(region: str = "", limit: int = 20, ai: bool = False, _=Depends(_admin())):
    """Re-validate up to `limit` library themes in the background (no live theme changes; reports only). With `ai`, the provider is asked
    within each theme's call budget; without, kept answers and the rules decide."""
    import threading
    if _running.get("on"):
        return {"ok": False, "running": True}

    def work():
        from .universe import revalidate as RV
        ask = None
        if ai:
            from ..intel import theme_routes
            ask = theme_routes._ask
        try:
            RV.run(region or None, max(1, min(int(limit), RV.RUN_MAX)), ask=ask)
        finally:
            _running["on"] = False
    _running["on"] = True
    threading.Thread(target=work, name="engine-revalidate", daemon=True).start()
    return {"ok": True, "running": True}


@router.post("/index")
def build_index(region: str = "IN", _=Depends(_admin())):
    """Build the market's description index (universe/recall.nightly: stored descriptions only) in the background; the nightly job's work,
    on demand."""
    import threading

    def work():
        from .store import Store
        from .universe import recall as RC
        try:
            RC.nightly(region, Store())
        except Exception as e:
            print("theme engine: description index not built:", region, type(e).__name__, str(e)[:120])
    threading.Thread(target=work, name="engine-index", daemon=True).start()
    return {"ok": True}
