"""A background job's schedule sentence, read as times (Admin → Data → Jobs): when it runs next, and when it runs in a day.

The sentences are written for a person ("India 7:20 AM and 6:40 PM IST, US 6:10 AM New York time, on trading days"). Each clock in one is read with its zone and with the
days its own part of the sentence names: trading days, a day of the week, a day of the month. A clock inside "every 15 minutes from … to …" is a span, not a run of its
own; "every day at 8:30 PM" is a run."""
import re
from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

IST, NY = ZoneInfo("Asia/Kolkata"), ZoneInfo("America/New_York")
_ZONE = r"(IST|New York(?: time)?|ET)"
_CLOCK = re.compile(r"(?<![\d:])(\d{1,2})(?::(\d{2}))?(?:\s*(AM|PM)\b)?\s*" + _ZONE + r"?(?![\d:])", re.I)
_EACH = re.compile(r"\bevery\s+(?:(?P<w>quarter|half)\s+hour|(?P<n>\d+)\s+(?P<u>seconds?|minutes?|hours?)|(?P<h>hour|minute)|few\s+hours)\b", re.I)
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
OPEN = {"IN": (9 * 60 + 15, 15 * 60 + 30), "US": (9 * 60 + 30, 16 * 60)}


def _parts(full: str) -> list[tuple[int, int]]:
    """The sentence's parts: each is about its own runs and names its own days."""
    cuts = [0] + [m.end() for m in re.finditer(r";|\.(?=\s+[A-Z])", full)] + [len(full)]
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if full[a:b].strip()]


def _rule(part: str, before: str) -> tuple[str, int] | None:
    """The days a clock of this part runs on. `before`: the part's words up to the clock (a weekday is the nearest one before it)."""
    named = [(before.lower().rfind(d), i) for i, d in enumerate(DAYS) if d in before.lower()]
    if named:
        return "weekday", max(named)[1]
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th) of (?:each|every|the) month", part, re.I)
    if m:
        return "month", int(m.group(1))
    return ("trading", 0) if re.search(r"\btrading days?\b|\bmarket\b", part, re.I) else None


def clocks(full: str) -> list[dict]:
    """Every clock named, in order: {"at", "h", "m", "tz", "every" (inside an "every so often"), "rule"}."""
    found = [m for m in _CLOCK.finditer(full) if m.group(2) or m.group(3)]
    out, last_ap, parts = [], "", _parts(full)
    for i, m in enumerate(found):
        link = full[m.end():found[i + 1].start()] if i + 1 < len(found) else None
        joined = link is not None and re.fullmatch(r"\s*(?:to|and|-|,)\s*", link) is not None
        h, mi, said = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").upper()
        last_ap = said or last_ap
        # a clock with no AM or PM is in the half of the day of the one before it, or, at the start of a span, of its end ("from 3:14 to 3:40 PM")
        ap = said or ((last_ap or ((found[i + 1].group(3) or "").upper() if joined else "")) if h <= 12 and not m.group(1).startswith("0") else "")
        h = h + 12 if ap == "PM" and h < 12 else 0 if ap == "AM" and h == 12 else h
        if h > 23 or mi > 59:
            continue
        a, b = next((p for p in parts if p[0] <= m.start() < p[1]), (0, len(full)))
        before = full[a:m.start()]
        # its zone: the one written after it, or after the clock it is joined to ("8:30 AM and 9:30 PM IST"), else the market named before it, else India's
        zone = m.group(4) or (found[i + 1].group(4) if joined else None) or ""
        us = re.search(r"\bUS\b[^,;]*$", before) is not None and not zone
        each = [e for e in _EACH.finditer(before)]
        out.append({"at": m.start(), "h": h, "m": mi, "tz": NY if us or zone.lower().startswith(("new york", "et")) else IST,
                    "every": bool(each), "rule": _rule(full[a:b], before)})
    return out


def _runs_on(rule: tuple[str, int] | None, day: date, tz) -> bool:
    if rule is None:
        return True
    kind, n = rule
    if kind == "weekday":
        return day.weekday() == n
    if kind == "month":
        return day.day == n
    from .data import calendar
    return calendar.is_trading_day("IN" if tz is IST else "US", day)


def _next(c: dict, now: datetime) -> datetime | None:
    today = now.astimezone(c["tz"]).date()
    for i in range(45):
        day = today + timedelta(days=i)
        t = datetime.combine(day, dtime(c["h"], c["m"]), c["tz"])
        if t > now and _runs_on(c["rule"], day, c["tz"]):
            return t
    return None


def next_run(schedule: str | None, now: datetime | None = None) -> datetime | None:
    """The next time the sentence names, days off included; None when it names no clock of its own."""
    now = now or datetime.now(timezone.utc)
    return min((t for c in clocks(schedule or "") if not c["every"] and (t := _next(c, now))), default=None)


def day_plan(schedule: str | None, now: datetime | None = None) -> dict:
    """Today in India, in minutes after midnight there: {"times": [440, 1190], "spans": [[from, to, every]]}. A job whose days leave today out has neither, and so has one
    whose sentence names no clock (it runs when a page asks, or after another job)."""
    full, now = schedule or "", now or datetime.now(timezone.utc)
    start = datetime.combine(now.astimezone(IST).date(), dtime(0), IST)
    minute = lambda t: int((t - start).total_seconds() // 60)       # noqa: E731
    named = clocks(full)

    def today(c: dict) -> int | None:
        for back in (1, 0):                                    # a New York evening is India's next morning
            day = start.astimezone(c["tz"]).date() + timedelta(days=1 - back)
            t = minute(datetime.combine(day, dtime(c["h"], c["m"]), c["tz"]))
            if 0 <= t < 1440:
                return t if _runs_on(c["rule"], day, c["tz"]) else None
        return None

    times = sorted({t for c in named if not c["every"] and (t := today(c)) is not None})
    spans: list[list[int]] = []
    for a, b in _parts(full):
        part = full[a:b]
        for e in _EACH.finditer(part):
            if part[e.start():].lower().startswith("every few"):
                continue
            unit = (e["u"] or e["h"] or "").lower()
            step = 15 if (e["w"] or "").lower() == "quarter" else 30 if e["w"] else max(1, int(e["n"] or 1) * 60 if unit.startswith("hour") else 1 if unit.startswith("second") else int(e["n"] or 1))
            rest, own = re.split(r"[:,(]", part[e.end():])[0], [c for c in named if a + e.end() <= c["at"] < b]
            if own:
                first = today(own[0])
                last = today(own[1]) if len(own) > 1 else 1440
                if first is not None and last is not None:
                    spans.append([first, last if last > first else last + 1440, step])
                continue
            markets = [r for r, word in (("IN", r"\bIndian?\b"), ("US", r"\bUS\b")) if re.search(word, rest)] or (["IN"] if re.search(r"\bmarket", rest, re.I) else [])
            if markets:
                for r in markets:
                    tz, day = (IST, start.date()) if r == "IN" else (NY, start.date())
                    if _runs_on(("trading", 0), day, tz):
                        spans.append([minute(datetime.combine(day, dtime(*divmod(m, 60)), tz)) for m in OPEN[r]] + [step])
            elif not re.search(r"\buntil\b|\bwhen\b|\bafter\b", rest, re.I) and _runs_on(_rule(part, part[:e.start()]), start.date(), IST):
                spans.append([0, 1440, step])
    return {"times": times, "spans": spans}
