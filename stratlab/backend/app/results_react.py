"""rel225: how a share's price reacted to its results, one rule for every company, market and page (the company's slides, its full analysis and the
Results page's usual move).

A company that reports after the close is judged by the next session: Microsoft reported on 29 Jul 2026 after 16:00 in New York, its close that day
(-0.7%) was made before anyone had seen the results, and the next session closed +15.5%. So:
- released before the open, or while the market trades: that day's close against the close before it;
- released after the close: the next session's close against that day's;
- on a day the market is shut: the first session after against the last one before;
- the time isn't known: the first session after against the last one before the day, which holds the move whichever side of the close it was, and
  is said so.
The time is the exchange's or the market calendar's (before the open, after the close), else the filing's own. Pure."""
from __future__ import annotations

from datetime import datetime

BEFORE, DURING, AFTER = "bmo", "dmh", "amc"
WHEN = {BEFORE: "before the open", AFTER: "after the close", DURING: "during market hours"}
CODES = {**{v: k for k, v in WHEN.items()}, **{k: k for k in WHEN}}
RULE = 2                       # the rule a stored move was worked out by; one kept by an earlier rule is worked out again
BASIS = ("results out before the close: that day's close against the day before's; out after the close: the next session's close against that "
         "day's; time not known: the session after against the session before")


def code_of(when) -> str | None:
    """"bmo", "amc" or "dmh" from the calendar's own word or code; None for anything else."""
    return CODES.get(str(when or "").strip().lower())


def session_on(region: str, at, day: str) -> str | None:
    """Where a filing accepted `at` falls for the results day `day`: a filing taken the evening before its own filing date (the SEC dates one
    taken after 17:30 the next working day) was out before that day's open. None when it came after the day."""
    from zoneinfo import ZoneInfo

    from .data.markets import BY_ID
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    local = (t.astimezone(ZoneInfo(BY_ID[region]["tz"])) if t.tzinfo else t).date().isoformat()
    return BEFORE if local < day[:10] else session_at(region, at) if local == day[:10] else None


def session_at(region: str, at) -> str | None:
    """Where a release's time falls in its market's day: "bmo", "dmh" or "amc"; None when `at` holds no time. A time with no zone is the
    market's own; one with a zone (the SEC's acceptance time, in UTC) is turned into it."""
    from zoneinfo import ZoneInfo

    from .data.markets import BY_ID
    from .stock_pages import close_of
    s = str(at or "")
    m = BY_ID.get(region) or {}
    if len(s) < 16 or s[10] not in "T " or not (m.get("hours") or {}).get("open"):
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo:
        t = t.astimezone(ZoneInfo(m["tz"]))
    clock = t.strftime("%H:%M")
    return BEFORE if clock < m["hours"]["open"] else AFTER if clock >= (close_of(region, t.date()) or m["hours"]["close"]) else DURING


def react(closes: list[tuple[str, float]], day: str, when: str | None = None) -> dict | None:
    """{"pct": the change in %, "from": the session it is measured from, "to": the session it is measured to} by the module's rule, from
    [(ISO date, close)]; None without the two closes."""
    seen = sorted((str(d)[:10], float(c)) for d, c in closes if c)
    day = str(day)[:10]
    before = next((x for x in reversed(seen) if x[0] < day), None)
    on = next((x for x in seen if x[0] == day), None)
    after = next((x for x in seen if x[0] > day), None)
    when = code_of(when)
    if on is None:
        a, b = before, after
    elif when in (BEFORE, DURING):
        a, b = before, on
    elif when == AFTER:
        a, b = on, after
    else:
        a, b = before, after or on
    if a is None or b is None or a[1] <= 0:
        return None
    return {"pct": round((b[1] / a[1] - 1) * 100, 2), "from": a[0], "to": b[0]}


def times_of(region: str, rows) -> dict[str, str]:
    """{ISO day: code} from a company's kept exchange filings ([{"at", "category"}]): the day's first results filing, else its first filing of
    the board meeting's outcome, says when the results came out."""
    first: dict[str, tuple[int, str]] = {}
    for r in rows or []:
        at, kind = str((r or {}).get("at") or ""), (r or {}).get("category")
        if kind not in ("results", "board") or len(at) < 16:
            continue
        rank = (0 if kind == "results" else 1, at)
        if at[:10] not in first or rank < first[at[:10]]:
            first[at[:10]] = rank
    return {d: c for d, (_k, at) in first.items() if (c := session_at(region, at))}

