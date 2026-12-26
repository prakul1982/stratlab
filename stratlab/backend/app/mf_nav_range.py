"""A fund's daily NAVs between two days, for the return line on its page (Release 241, picture 53).

The NAVs are the industry body's public history, read by the reader the fund behaviour page already uses (money_mf_behaviour.histories: one
scheme at a time, in the background, a failed read left alone for a while) and kept per scheme code, since past NAVs don't change. Nothing is
read until a page asks for a period, and only that period. The histories kept because a page here asked are at most KEEP schemes: the one asked
for longest ago goes first, and is read again if it is asked for again."""
import json
import time
from datetime import date, timedelta

from . import db
from . import money_mf_behaviour as hist

ASKED_KEY = "mfnav:asked"          # [[scheme code, when it was last asked for], ...], oldest first
KEEP = 200
QUEUE_MAX = 20                     # reads waiting at once; past it a page is told to come back
FLOOR = "2006-04-01"               # the earliest day asked for when a plan's own launch day is not known: the public history starts about there
LEAD = 10                          # days before the first day asked for: the last NAV on or before it opens the period


def _asked(code: str, fresh: bool) -> None:
    """Note a scheme whose history is here because of this page, and let the oldest go past KEEP."""
    try:
        rows = [r for r in db.json_value(db.get_setting(ASKED_KEY), []) if isinstance(r, list) and len(r) == 2]
        mine = next((r for r in rows if r[0] == code), None)
        if not fresh and mine is None or mine and time.time() - mine[1] < 86400:
            return                                  # kept for someone's own statement; or noted already today
        rows = [r for r in rows if r[0] != code] + [[code, time.time()]]
        for old, _ in rows[:-KEEP]:
            db.delete_setting(hist.HIST_KEY + old)
            hist.drop(old)
        db.set_setting(ASKED_KEY, json.dumps(rows[-KEEP:], separators=(",", ":")))
    except Exception as e:
        print("fund history list not kept:", type(e).__name__)


def between(code: str, start: str, end: str, launch: str | None = None, latest: str | None = None) -> dict:
    """{"points": [[day, nav], ...], "start", "end", "reading", "failed"}: the NAVs from the last one on or before `start` to the last one
    on or before `end`. A period that begins before the plan did begins with its first NAV."""
    a = max(start, launch or FLOOR)
    b = min(end, latest) if latest else end
    out = {"start": start, "end": end, "launch": launch, "latest": latest, "points": [], "reading": False, "failed": False}
    if a >= b:
        return out
    lo = (date.fromisoformat(a) - timedelta(days=LEAD)).isoformat()
    had = hist.stored(code)
    if not hist.covers(had, lo, b) and hist.waiting() >= QUEUE_MAX:
        return {**out, "reading": True}
    got, pending = hist.histories({code: (lo, b)})
    if code in pending:
        _asked(code, had is None)
        return {**out, "reading": True}
    if code not in got:
        return {**out, "failed": True}
    _asked(code, had is None)
    points = got[code]
    before = [p for p in points if p[0] <= a]
    out["points"] = before[-1:] + [p for p in points if a < p[0] <= b]
    return out
