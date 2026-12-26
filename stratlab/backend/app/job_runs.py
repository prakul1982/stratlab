"""When each background job ran over the last two weeks (Release 245, Admin → Data → Jobs).

A job's status says only its last run. The self-fixer looks at every job each 10 minutes and Admin reads them when it is opened: each look
writes down a run it had not seen, or a trouble that began, so a day of jobs can be drawn and the last two weeks listed. A job that runs
every few minutes keeps one run an hour for the last day and one every six hours before that; a run with trouble is always kept. One small
setting, written at most every half hour unless something new went wrong."""
import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db

KEY = "job-runs"
DAYS = 14
DAY = 86400
FINE, COARSE = 3000, 6 * 3600        # seconds between the kept runs of a job that runs all day: in the last day, and before it
WRITE_EVERY = 1800
MOST = 90                            # runs kept for one job, whatever happens
IST = timezone(timedelta(hours=5, minutes=30))

_runs: dict[str, list[list]] | None = None
_saved_at = 0.0
_changed = False
_lock = threading.Lock()


def _unix(text: str | None) -> float | None:
    """An ISO time as seconds; a bare day (a job that keeps only the day it ran for) names no time."""
    if not text or len(text) < 16:
        return None
    try:
        d = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()


def _load() -> dict[str, list[list]]:
    global _runs
    if _runs is None:
        got = db.json_value(db.get_setting(KEY), {})
        _runs = {k: [r for r in v if isinstance(r, list) and len(r) >= 2] for k, v in got.items() if isinstance(v, list)} if isinstance(got, dict) else {}
    return _runs


def thin(rows: list[list], now: float) -> list[list]:
    """One job's runs, oldest first, without what is too old or too close together. A run with trouble and the newest one always stay."""
    rows = sorted((r for r in rows if now - r[0] <= DAYS * DAY), key=lambda r: r[0])
    out: list[list] = []
    for i, r in enumerate(rows):
        gap = FINE if now - r[0] <= DAY else COARSE
        if r[1] == "ok" and i < len(rows) - 1 and out and out[-1][1] == "ok" and r[0] - out[-1][0] < gap:
            continue
        out.append(r)
    return out[-MOST:]


def note(rows: list[dict], now: float | None = None) -> None:
    """Write down what is new in these job rows (admin_jobs.rows). Never raises: a job's own row must not depend on it."""
    global _saved_at, _changed
    now = now or time.time()
    try:
        with _lock:
            kept, trouble = _load(), False
            for r in rows:
                mine = kept.setdefault(r["id"], [])
                last = mine[-1] if mine else None
                at, state, error = _unix(r.get("last_run")), r.get("state") or "ok", (r.get("error") or "")[:160] or None
                if error and state != "ok":
                    if not last or last[1] == "ok" or (last[2] if len(last) > 2 else None) != error:
                        mine.append([round(now), state, error])
                        trouble = _changed = True
                    continue
                if not r.get("last_run") or r.get("schedule") == "Off":
                    continue
                if at is None:                       # only its day is known: it ran between the last look and this one
                    day = str(r["last_run"])[:10]
                    if last and len(last) > 3 and last[3] == day:
                        continue
                    seen = datetime.fromtimestamp(now, IST).date().isoformat() == day
                    mine.append([round(now) if seen and last else round(datetime.fromisoformat(day).replace(tzinfo=IST).timestamp() + 12 * 3600), "ok", None, day])
                    _changed = True
                elif at <= now + 60 and (not last or at > last[0] + 30 or last[1] != "ok"):
                    mine.append([round(at) if not last or at > last[0] else round(now), "ok"])
                    _changed = True
            known = {r["id"] for r in rows}
            for k in list(kept):
                kept[k] = thin(kept[k], now)
                if k not in known and not kept[k]:
                    del kept[k]
            if _changed and (trouble or now - _saved_at >= WRITE_EVERY):
                db.set_setting(KEY, json.dumps(kept, separators=(",", ":")))
                _saved_at, _changed = now, False
    except Exception as e:
        print("job runs:", str(e)[:120])


def view(now: float | None = None) -> dict:
    """{"since", "runs": {job: [[when, state, what went wrong]]}}: oldest first."""
    now = now or time.time()
    with _lock:
        got = {k: [[datetime.fromtimestamp(r[0], timezone.utc).isoformat(timespec="seconds"), r[1], r[2] if len(r) > 2 else None] for r in v]
               for k, v in _load().items() if v}
    first = min((v[0][0] for v in got.values()), default=None)
    return {"since": first, "days": DAYS, "runs": got}

