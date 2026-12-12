"""The engine's description index (universe/recall.nightly), once a night, only while some theme is served or shadowed by the engine.

No thread of its own: the theme re-check job (intel/theme_recheck.Job.tick) calls `due` on its idle look (every IDLE seconds, on the leader
only) and, when it says so, `tick` in the memory guard's turn. A night's run is claimed once (run_marks), reads stored descriptions only
(at most recall.DESCRIBED_SCAN a market) and keeps one index a market in the store; nothing runs while every theme is on v1 (the default).
Admin -> Data and jobs shows it (`admin_row`); POST /admin/theme-engine/index runs it now."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
RUN_AT, RUN_UNTIL = "02:30", "05:30"          # IST: after the evening's pages and before the morning's jobs
RUN_KEY = "theme-engine:index-run"
STATUS_KEY = "theme-engine:index-status"
REGIONS = ("IN", "US")


def regions(env: dict | None = None) -> list[str]:
    """The markets with a theme the engine serves or shadows (THEME_ENGINE, THEME_ENGINE_THEMES); none while every theme is on v1."""
    from . import serve
    env = os.environ if env is None else env
    if str(env.get("THEME_ENGINE") or "v1").strip() in ("v2data", "shadow", "v2"):
        return list(REGIONS)
    got = {k.split(":", 1)[0] for k, v in serve.overrides(env).items() if v != "v1" and ":" in k}
    # r3c: and the owner's stored choices (switch.py, set from Admin)
    try:
        from . import switch
        every, stored = switch.any_on_engine(env)
    except Exception:
        every, stored = False, set()
    if every:
        return list(REGIONS)
    return sorted(x for x in got | stored if x in REGIONS)


def due(now: datetime, env: dict | None = None) -> list[str]:
    """The markets to index now: inside the night's window, not done tonight, and some theme on the engine; else []."""
    regs = regions(env)
    if not regs:
        return []
    local = now.astimezone(IST)
    if not (RUN_AT <= local.strftime("%H:%M") < RUN_UNTIL):
        return []
    from .. import run_marks
    return regs if run_marks.status(RUN_KEY, local.date().isoformat()) is None else []


def tick(now: datetime, env: dict | None = None, store=None, build=None) -> dict | None:
    regs = due(now, env)
    if not regs:
        return None
    from .. import run_marks
    run = run_marks.claim(RUN_KEY, now.astimezone(IST).date().isoformat())
    if run is None:
        return None
    out = run_now(regs, store, build)
    run.done()                     # once a night, whatever it found: a failed market is tried again the next night (or by Run now)
    return out


def run_now(regs, store=None, build=None) -> dict:
    """Build and keep each market's index; the outcome is kept for Admin (STATUS_KEY)."""
    from .. import db
    from .store import Store
    from .universe import recall as RC
    store = store if store is not None else Store()
    build = build or RC.nightly
    began = time.time()
    out: dict = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "companies": {}, "errors": {}}
    for r in regs:
        try:
            out["companies"][r] = build(r, store).n
        except Exception as e:
            out["errors"][r] = f"{type(e).__name__}: {str(e)[:160]}"
            print("theme engine: description index not built:", r, out["errors"][r])
    out["seconds"] = round(time.time() - began, 1)
    try:
        db.set_setting(STATUS_KEY, json.dumps(out, separators=(",", ":")))
    except Exception as e:
        print("theme engine: index status not kept:", type(e).__name__, str(e)[:120])
    return out


def status() -> dict:
    from .. import db
    try:
        got = json.loads(db.get_setting(STATUS_KEY) or "{}")
    except (TypeError, ValueError):
        got = {}
    return got if isinstance(got, dict) else {}


def admin_row() -> dict:
    """The job's row on Admin -> Data and jobs (admin_jobs.rows)."""
    from ..admin_jobs import _row, clock
    st = status()
    regs = regions()
    log = [f"{r}: {n:,} companies' descriptions indexed" for r, n in sorted((st.get("companies") or {}).items())]
    log += [f"{r}: {e}" for r, e in sorted((st.get("errors") or {}).items())]
    errors = st.get("errors") or {}
    error = "; ".join(f"{r}: {e}" for r, e in sorted(errors.items())) if errors and not st.get("companies") else None
    schedule = (f"Each night between {clock(RUN_AT)} and {clock(RUN_UNTIL)} IST, once, for {', '.join(regs)} (themes on the new engine)"
                if regs else "Off")
    note = None if regs else "Off: runs only while a theme is served or shadowed by the new theme engine (THEME_ENGINE)."
    return _row("engine-index", "Theme engine description index", schedule, st.get("at"), error, log,
                [{"label": "Run now", "path": "/admin/theme-engine/index"}], note=note)
