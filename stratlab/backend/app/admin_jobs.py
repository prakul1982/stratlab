"""Admin -> Data and jobs: one read of every background job (what it is, when it last ran, when it runs next, how the last
run went) and the routes that run one now. GET /admin/jobs lists them; each row carries `run`, the admin routes that
start it (empty for a job with no manual trigger). Facts only: the schedule text says when the job's own clock runs it."""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from . import admin, autofix, job_status, job_watch, leader
from .connect.redact import redact_ids

IST = timezone(timedelta(hours=5, minutes=30))

router = APIRouter(tags=["admin"])


def _m():
    """The main module, where the jobs live. Imported late: it imports us."""
    from . import main
    return main


def _iso(unix) -> str | None:
    try:
        return datetime.fromtimestamp(float(unix), tz=timezone.utc).isoformat(timespec="seconds") if unix else None
    except (TypeError, ValueError, OverflowError):
        return None


_ERROR_CLASS = re.compile(r"\s*\((?:[A-Za-z_]+\.)*[A-Z][A-Za-z]*(?:Error|Exception|Timeout)\)")


# a Python message nobody can act on ("'str' object has no attribute 'items'", "KeyError: 819", "list index out of range")
_PYTHON_TEXT = re.compile(r"object has no attribute|object is not (?:subscriptable|iterable|callable)|unsupported operand|\bNoneType\b|Traceback|"
                          r"\b(?:Key|Index|Attribute|Type|Value)Error\b|index out of range|not enough values to unpack")


def plain_error(text: str | None) -> str | None:
    """A job's problem in words for the table: "Couldn't reach www.rbi.org.in." without the "(ConnectError)" the
    reader adds. A program's own error text is said as a page layout the reader didn't expect, the log keeping the text
    (LIVE1C-001). The log keeps the full text."""
    if not text:
        return text
    plain = _ERROR_CLASS.sub("", text).strip()
    if _PYTHON_TEXT.search(plain):
        head = plain.split(":", 1)[0].strip() if ":" in plain and len(plain.split(":", 1)[0]) < 40 else ""
        head = head if head and not _PYTHON_TEXT.search(head) else ""
        return (f"{head}: the reader hit" if head else "The reader hit") + " an unexpected page layout (the log has the details)."
    return plain


def official_close_tol() -> float:
    from . import official_close
    return official_close.CLOSE_TOL * 100


HOLIDAYS_ENOUGH = 30          # days of holidays on file that keep a failed read of the exchange's list a Check (R13-012)


# What a source left unread means, and whose fault it looks like (DJ-021: "Not read: … answered 404" said neither what was
# missing nor whether anything had to be done)
_SITE_FAULT = re.compile(r"answered (4\d\d|5\d\d)|couldn't (be )?reach|timed out|refused|redirect", re.I)


def missing_words(problem: str, effects: dict[str, str] | None, next_run: str | None) -> str:
    """" Index rebalance dates may be missing. The provider's site isn't answering, not StratLab; tried again at 6:40 PM
    IST.": what the unread source leaves out, and that nothing needs doing when the site is at fault."""
    label = problem.split(":", 1)[0].strip()
    effect = (effects or {}).get(label)
    if not effect:
        return ""
    fault = (" Its site isn't answering properly, so the fault looks like the site's, not StratLab's: nothing to do"
             if _SITE_FAULT.search(problem) else " Its page may have changed: the reader needs a look")
    return f" {effect}.{fault}{f'; it is tried again at {next_run}' if next_run else ''}."


_CLOCK = re.compile(r"(\d{1,2}):(\d{2})(?:\s*(AM|PM))?\s*(IST|New York(?: time)?|ET)?", re.I)


def next_run_label(schedule: str | None, now: datetime | None = None) -> str | None:
    """The next time a job's schedule sentence names, as "Thu 29 Oct, 7:15 AM IST" (LIVE1C-014: "Next run" was a seven-line
    sentence). The clocks in it are read with their zone ("US 8:30 AM" and "New York time" are New York; the rest India), a
    clause about something that happens "every" so often is left out, and nothing is said when no clock is named, so the page
    keeps the sentence. Days off (weekends, holidays) are not known here: the label says when the clock next strikes."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    full = schedule or ""
    text = re.sub(r"\bevery\b[^;]*", "", full, flags=re.I)
    if re.search(r"\b(?:off|never)\b", text, re.I) and not _CLOCK.search(text):
        return None
    ist, ny = ZoneInfo("Asia/Kolkata"), ZoneInfo("America/New_York")
    now = now or datetime.now(timezone.utc)
    best = None
    # a clock written without AM/PM after one with it is in the same half of the day ("from 3:14 to 3:40 PM IST; the day is stored
    # after 3:40" is 3:40 PM: Admin said "Next run: Thu 5 Nov, 3:40 AM IST", owner 4 Nov): the meridiem carries over from the clock
    # before it in the whole sentence, the "every" clause included
    skip = [m.span() for m in re.finditer(r"\bevery\b[^;]*", full, flags=re.I)]
    last_ap = ""
    for m in _CLOCK.finditer(full):
        last_ap = (m.group(3) or "").upper() or last_ap
        if any(a <= m.start() < b for a, b in skip):
            continue
        h, mi = int(m.group(1)), int(m.group(2))
        ap = (m.group(3) or "").upper() or (last_ap if h <= 12 and not m.group(1).startswith("0") else "")
        if ap == "PM" and h < 12:
            h += 12
        elif ap == "AM" and h == 12:
            h = 0
        if h > 23 or mi > 59:
            continue
        # the zone named after the time, else the market word before it ("US 8:30 AM"), else India's
        zone_word = (m.group(4) or "").lower()
        before = full[max(0, m.start() - 24):m.start()]
        tz = ny if zone_word.startswith(("new york", "et")) else ist if zone_word == "ist" else ny if re.search(r"\bUS\b[^,;]*$", before) else ist
        local = now.astimezone(tz)
        t = local.replace(hour=h, minute=mi, second=0, microsecond=0)
        if t <= local:
            t += timedelta(days=1)
        if best is None or t < best:
            best = t
    if best is None:
        return None
    t = best.astimezone(ist)
    return f"{t:%a} {t.day} {t:%b}, {clock(t.strftime('%H:%M'))} IST"


def _row(id: str, name: str, schedule: str, last_run: str | None, error: str | None = None, log: list[str] | None = None,
         run: list[dict] | None = None, running: bool = False, note: str | None = None, parts: int | None = None,
         effects: dict[str, str] | None = None, next_run: str | None = None, check: str | None = None, started: float | None = None) -> dict:
    """One job. `parts`: how many sources the last run tried, for a job that reads several (each failed one is a line
    of `log`); when some were read and some weren't, the run is partial: Check, not Problem. `effects` says, per source,
    what is missing while it is unread (DJ-021), `next_run` when it is tried again. `check`: something to look at that is not a
    failure (an IPO filing no exchange lists yet): Check, with that line, when nothing failed."""
    # a job switched off on purpose (schedule "Off") is not waiting for anything: OK, its line says Off (admin100: two switched-off jobs sat
    # on amber Check on Overview for good)
    # ...and a job with nothing on record in the first hour after a restart is waiting for its first run, not a Check (ops104)
    state = "bad" if error else "ok" if last_run or schedule == "Off" or job_status.settling() else "warn"
    problems = [str(x) for x in (log or []) if x] if error else []
    failed = len(problems)
    if error and parts and 0 < failed < parts:
        state = "warn"
        error = (f"Partial: {parts - failed} of {parts} sources read. Not read: {plain_error(problems[0])}"
                 + missing_words(problems[0], effects, next_run) + (f" And {failed - 1} more (see the log)." if failed > 1 else ""))
    else:
        error = plain_error(error)
    if not error and check and last_run:
        state, error = "warn", check
    # LIVE3-006: how long the current run has been going (`started`: the runner's own start), and a run going for longer than any
    # run takes is a Problem, so Needs your attention names it
    since = job_status.running_since(id, bool(running), started)
    if since is not None and time.time() - since > job_status.STUCK_AFTER:
        state = "bad"
        error = (f"Stuck: running for {_span(time.time() - since)} (since {datetime.fromtimestamp(since, IST):%d %b %H:%M} IST), longer than any "
                 "run takes. A new run takes over from it at the job's next turn.")
    # a provider's own error text can carry an account identifier: Admin shows it hidden (R29B-022)
    return {"id": id, "name": name, "schedule": schedule, "next": next_run_label(schedule), "last_run": last_run, "error": redact_ids(error), "state": state,
            "running": bool(running), "running_since": datetime.fromtimestamp(since, timezone.utc).isoformat(timespec="seconds") if since else None, "log": [redact_ids(str(x)[:240]) for x in (log or []) if x][:8], "run": run or [], "note": note}


def ipo_docs_check(docs: dict | None, ai: dict, now: datetime | None = None) -> str | None:
    """The IPO documents' catch-up written up as a Check when it is stalled (LIVE3-007: "0 of 120 today" with 67 waiting, and no word
    of it under Needs your attention): its last pass failed, or no pass ran today while documents wait."""
    if not ai.get("waiting") or ai.get("scheduled"):
        return None
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(IST).date().isoformat()
    at = str((docs or {}).get("at") or "")
    if (not at or datetime.fromisoformat(at).astimezone(IST).date().isoformat() != today) and now.astimezone(IST).hour >= 12:
        return f"Offer documents: the summaries' catch-up hasn't run today, with {ai['waiting']} waiting."
    if (docs or {}).get("error"):
        return f"Offer documents: no summary written today ({ai['waiting']} waiting). The last pass failed: {docs['error']}"
    return None


def _span(seconds: float) -> str:
    """"15 h", "2 h 10 min", "40 min"."""
    m = int(seconds // 60)
    return f"{m // 60} h" + (f" {m % 60} min" if m % 60 and m < 600 else "") if m >= 60 else f"{m} min"


def _plain(job, key: str | None = None) -> dict:
    """A job's status; with `key`, the one kept from before a restart while this server hasn't run the job yet."""
    st = dict(getattr(job, "status", None) or {})
    return job_status.kept(key, st) if key else st


def data_at(fn) -> str | None:
    """When a feed's stored data was last written, by the data's own stamp; None when it can't be read. Used when this
    server hasn't run the job and nothing was kept (R6O-003: nine fresh feeds on "Not run yet")."""
    try:
        got = fn()
        return str(got) if got else None
    except Exception:
        return None


def _ran(st: dict, *keys: str, data=None) -> tuple[str | None, list[str]]:
    """(last run, an extra log line): the job's own run when it has one, else the stored data's own time."""
    for k in keys:
        if st.get(k):
            return st[k], []
    at = data_at(data) if data else None
    return at, ["Time from the stored data: this server hasn't run the job since its last restart."] if at else []


def recorded_through(targets: list[str]) -> str | None:
    """The last day any recorded option chain covers (the same summary Positioning shows), or None."""
    from . import positioning
    days = []
    for t in targets:
        name = str(t).split(":", 1)[-1]
        try:
            last = positioning.chain_coverage(name).get("last")
        except Exception:
            last = None
        if last:
            days.append(str(last))
    return max(days) if days else None


def news_run_at(at: str) -> str:
    """When a newsletter run went, in UTC as the job records it: "14 Oct 10:47 UTC"."""
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return str(at)
    return f"{t.day} {t:%b %H:%M} UTC"


def plural(n: int, one: str) -> str:
    return f"{n} {one}{'' if n == 1 else 's'}"


def _problems(st: dict) -> list[str]:
    return [str(p) for p in (st.get("problems") or [])]


def clock(hhmm: str) -> str:
    """"18:40" as "6:40 PM"."""
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def next_slot(runs, now: datetime | None = None) -> str | None:
    """The next of a job's daily runs ((name, zone, "HH:MM"), ...), as "6:40 PM IST" (with the day when it is tomorrow)."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    best = None
    for _, tz, at in runs:
        local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(tz))
        h, m = (int(x) for x in at.split(":"))
        t = local.replace(hour=h, minute=m, second=0, microsecond=0)
        if t <= local:
            t += timedelta(days=1)
        if best is None or t < best[0]:
            best = (t, tz, local)
    if not best:
        return None
    t, tz, local = best
    zone = "IST" if tz == "Asia/Kolkata" else "New York time" if tz == "America/New_York" else tz
    return f"{clock(t.strftime('%H:%M'))} {zone}" + ("" if t.date() == local.date() else " tomorrow")


def results_schedule(R) -> str:
    """The results job's whole clock (DJ-022: a run at 5 PM New York time beside "US 6:00 AM" read as off-schedule): the
    calendar's refreshes, the morning notes, and the hourly look for new filings."""
    return (f"Calendar: India {' and '.join(clock(t) for t in R.REFRESH_AT['IN'])} IST, US {' and '.join(clock(t) for t in R.REFRESH_AT['US'])} "
            f"New York time. Results-day notes {clock(R.MORNING_AT['IN'])} IST and {clock(R.MORNING_AT['US'])} New York time. "
            f"New filings looked for every hour from {clock(R.CHECK_FROM['IN'])} IST and {clock(R.CHECK_FROM['US'])} New York time until midnight")


def corp_schedule(C) -> str:
    """The corporate-actions job's whole clock (DJ-022): the list, the price histories, and the evening-before notes."""
    return (f"List: India {' and '.join(clock(t) for t in C.REFRESH_AT['IN'])} IST, US {' and '.join(clock(t) for t in C.REFRESH_AT['US'])} "
            f"New York time. Price histories {clock(C.HISTORY_AT['IN'])} IST and {clock(C.HISTORY_AT['US'])} New York time. "
            f"Evening-before notes {clock(C.EVE_AT['IN'])} IST and {clock(C.EVE_AT['US'])} New York time")


KEPT = ("newsletters", "positioning", "etf", "results", "corp", "events", "ipo", "fo", "surveillance", "closing-auction", "vix", "option-chains", "connect")


def breadth_live_row(st: dict, job: dict | None = None, now: datetime | None = None) -> dict:
    """The quarter-hour breadth rounds while India's market is open (R24-002: Admin had no row for them, and two rounds
    were missed unseen): the last round's time, how many stocks it read, and whether the latest is late or failed."""
    from . import breadth_live as BL
    now = now or datetime.now(timezone.utc)
    s = (st or {}).get("IN") or {}
    log = []
    if s.get("time"):
        log.append(f"Last round {s.get('day')} {s['time']} IST: {s.get('quoted', 0):,} of {s.get('stocks', 0):,} stocks read"
                   + (f" in {s['seconds']:g} s" if isinstance(s.get("seconds"), (int, float)) else ""))
    error = None
    if s.get("failed_at") and (not s.get("at") or s["failed_at"] > s["at"]):
        error = s.get("error") or "The last round failed."
    row = _row("breadth-live", "Intraday breadth rounds", "Every quarter hour (09:15 to 15:30 IST) while the Indian market is open",
               s.get("at"), error, log + ([f"Scheduler: {(job or {})['last_error']}"] if (job or {}).get("last_error") else []),
               note="Each round reads the live prices of every stock in the India breadth groups, a few requests in all.")
    # a round that hasn't come round yet in the first hour after a restart is the restart, not a late round (ops104)
    if not error and BL.is_open("IN", now) and not job_status.settling(now.timestamp()):
        day, slot = now.astimezone(BL.IST).date().isoformat(), BL.slot_of(now)
        if s.get("day") == day and s.get("time"):
            last = datetime.fromisoformat(f"{day}T{s['time']}:00").replace(tzinfo=BL.IST)
            age = int((now - last).total_seconds() // 60)
            if age * 60 > BL.LATE_AFTER:
                row["state"], row["error"] = "warn", f"Late: the last round was at {s['time']} IST, {age} minutes ago (the {slot} round is due)."
    return row


def _connect_status(m) -> dict:
    """The connect jobs' status: this server's once it has run, else the one kept before the restart."""
    from . import job_status
    return job_status.kept("connect", dict(m.connect_job.status or {}))


def rows() -> list[dict]:
    """Every job's row. The rows are read side by side (each one's database and file reads), in the order listed, so
    Overview's data feeds no longer wait for each job in turn (R7O-006: 8 to 23 s)."""
    m = _m()
    out: list[dict] = []
    builds: list[tuple[str, object]] = []
    # every kept status in one database read, not one per job (R6O-023: Overview still "Loading the data feeds" at 5 s)
    try:
        from . import db
        db.prefetch_settings([f"jobstatus:{k}" for k in KEPT] + job_watch.prefetch_keys())
    except Exception:
        pass

    def add(name: str, build):
        builds.append((name, build))

    def breadth():
        s = m.breadth.status() or {}
        ok = {r: v for r, v in s.items() if isinstance(v, dict) and v.get("ran_at")}
        failed = [(r, v) for r, v in s.items() if isinstance(v, dict) and v.get("failed_at") and (not v.get("ran_at") or v["failed_at"] > v["ran_at"])]
        log = [f"{r}: {v.get('loaded', 0)} stocks read, prices to {v.get('as_of')}" + (f", {v['failed']} failed" if v.get("failed") else "") for r, v in ok.items()]
        log += [f"{r}: trend scans of {v['scan_stocks']} stocks took {v['scan_seconds']} s" for r, v in ok.items() if v.get("scan_stocks")]
        err = "; ".join(f"{r}: {v.get('last_error')}" for r, v in failed if v.get("last_error")) or None
        # (acc113, LIVE20-038) the stored closes against the exchange's official close file: what differs is a Check, named
        checks = {r: v["close_check"] for r, v in ok.items() if isinstance(v.get("close_check"), dict)}
        for r, c in checks.items():
            if c.get("pending"):
                log.append(f"{r}: stored closes not yet checked against the exchange's official close (the file isn't stored yet)")
            else:
                log.append(f"{r}: {c['checked']} stored closes of {c['day']} checked against the official close, {c['mismatched']} differ")
        alert = next((c for c in checks.values() if c.get("alert")), None)
        warn = (f"{alert['mismatched']} of {alert['checked']} stored closes of {alert['day']} differ from the exchange's official close by more than "
                f"{official_close_tol():g}%, worst " + ", ".join(f"{w['symbol']} {w['stored']:,.2f} against {w['official']:,.2f}" for w in alert["worst"][:3])) if alert else None
        return _row("breadth", "Market breadth", f"India about 6:30 PM IST, US about {m.breadth.due_label('US').replace(' ET', '')} New York time, on trading days",
                    max((v["ran_at"] for v in ok.values()), default=None), err, log,
                    [{"label": "Run India", "path": "/admin/breadth/run?region=IN&full=true"}, {"label": "Run US", "path": "/admin/breadth/run?region=US&full=true"}],
                    running=m.breadth_runner.running, started=m.breadth_runner.started_at,
                    note="The first run reads two years of prices: a few minutes for the US, 20 to 25 minutes for India (it needs the day's broker login).",
                    check=warn)
    add("Market breadth", breadth)
    add("Intraday breadth rounds", lambda: breadth_live_row(m.breadth_live.status(), m.breadth_live_job.status))

    def redflags():
        st = {r: m.redflags.state(r) for r in m.redflags.REGIONS}
        done = {r: v for r, v in st.items() if v.get("at")}
        failed = [(r, v) for r, v in st.items() if v.get("failed_at") and (not v.get("at") or v["failed_at"] > v["at"])]
        log = [f"{r}: read to {v.get('through')}" + (f", {v['companies']} companies" if v.get("companies") else "") for r, v in done.items()]
        err = "; ".join(f"{r}: {v.get('last_error')}" for r, v in failed if v.get("last_error")) or None
        return _row("redflags", "Red flags across companies", "India about 9 PM IST, US about 7:30 PM New York time, on trading days",
                    max((v["at"] for v in done.values()), default=None), err, log,
                    [{"label": "Run India", "path": "/admin/redflags/run?region=IN"}, {"label": "Run US", "path": "/admin/redflags/run?region=US"}],
                    running=bool(m.redflags_runner.running))
    add("Red flags across companies", redflags)

    def newsletters():
        # who got each brief, per region, and who didn't and why (R7M-005: the 8 Oct India brief never reached its reader and
        # nothing said so)
        from .newsletter import job as news
        st = _plain(m.newsletter_job, "newsletters")
        label = {"IN": "India", "US": "US", "IN-weekly": "India, weekly", "US-weekly": "US, weekly", "stocks": "My stocks", "stocks-weekly": "My stocks, weekly"}
        log, failed = [], 0
        regions = st.get("regions") or {}
        for key in label:
            rep = regions.get(key)
            if not rep:
                continue
            why = rep.get("skipped") or {}
            failed += sum(n for w, n in why.items() if w in (news.WHY["error"], news.WHY["profile"]))
            readers = rep.get("readers")
            line = f"{label[key]}, {rep.get('day')}: sent to {rep.get('sent', 0)}" + (f" of {plural(readers, 'reader')}" if readers is not None else "")
            if rep.get("other_edition"):
                line += f"; {rep['other_edition']} chose the other edition"
            # the skipped count and why, said even when it is none, so a reader left out is never invisible (R8B-007)
            line += f"; skipped {sum(why.values())}" + (": " + ", ".join(f"{n} {w}" for w, n in why.items()) if why else "")
            if rep.get("error"):
                line += f"; {rep['error']}"
            if rep.get("at"):
                line += f" (run {news_run_at(rep['at'])})"    # each market's own last run (R23-002)
            log.append(line)
        # a market whose daily brief was due today and has no run recorded says so, rather than nothing (R23-002)
        for region in news.SEND_AT:
            due = news.due_today(region)
            rep = regions.get(region) or {}
            if due and rep.get("day") != due:
                log.append(f"{label[region]}, {due}: no run recorded yet (due at {news.SEND_AT[region][1]} {'IST' if region == 'IN' else 'New York time'})")
        at, extra = _ran(st, "last_run", data=lambda: max((i.get("at") or "" for r in news.SEND_AT for i in news.recent("market", r, 1)), default="") or None)
        error = st.get("last_error") or (f"{plural(failed, 'reader')} couldn't be sent an issue; it is tried again during the day" if failed else None)
        return _row("newsletters", "Newsletters", f"{news.SEND_WORDS} on trading days; the weekly digest on Saturday 8 AM IST",
                    at, error, (_problems(st) if st.get("last_error") else []) + log + extra,
                    note="Readers whose address isn't confirmed yet, or whose email failed, are tried again through the day they were due.")
    add("Newsletters", newsletters)

    def positioning():
        st = _plain(m.positioning_job, "positioning")
        from . import positioning as P
        at, why = _ran(st, "last_run", data=lambda: P.state().get("last_run"))
        line, waiting = P.run_sentence(st.get("last_result"))
        row = _row("positioning", "Positioning", "Trading days from 6:40 PM IST until the day's files are in", at,
                   st.get("last_error"), [line] + why, [{"label": "Run now", "path": "/admin/positioning/run"}],
                   running=m.positioning_runner.running)
        if waiting and row["state"] == "ok":          # a file isn't out yet: Check until it arrives
            row["state"] = "warn"
        return row
    add("Positioning", positioning)

    def etf():
        st = _plain(m.etf_job, "etf")
        from . import etf_nav
        at, why = _ran(st, "read", "last_run", data=lambda: etf_nav.load_live().get("read"))
        return _row("etf", "ETF price against NAV", "Every 4 minutes while the market is open; closing prices after 3:45 PM IST",
                    at, st.get("last_error"),
                    [f"Closing prices recorded for {st['recorded']}" if st.get("recorded") else "", f"{st.get('filled')} NAVs filled in" if st.get("filled") else ""] + why,
                    [{"label": "Read now", "path": "/admin/etf-gaps/refresh"}])
    add("ETF price against NAV", etf)

    def ter():
        s = m.money_mf_ter.status()
        return _row("ter", "Fund costs (TER)", "Every day, and every 12 hours when someone opens the page", _iso(s.get("last_ok")), s.get("error"),
                    [f"{s.get('schemes', 0)} schemes for {s.get('month')}" if s.get("last_ok") else "",
                     f"{s.get('stored', 0)} schemes stored over {s.get('months', 0)} months"],
                    [{"label": "Read now", "path": "/admin/ter/read"}], running=bool(s.get("running")))
    add("Fund costs (TER)", ter)

    def funds():
        # feat207mf: AMFI's fund performance table and scheme list, and the fund houses' monthly portfolios, read when a page asks
        from . import mf_portfolio, mf_schemes
        s, p = mf_schemes.status(), mf_portfolio.status()
        houses = p.get("sources") or {}
        bad = [f"{h['name']}: {h['error']}" for h in houses.values() if h.get("error")]
        log = [f"{s.get('funds_in_table', 0)} funds in AMFI's performance table of {s.get('report')}" if s.get("perf_at") else "",
               f"{s.get('schemes_in_list', 0)} schemes in AMFI's scheme list" if s.get("master_at") else ""]
        log += [f"{h['name']}: " + (", ".join(f"{m} ({h['schemes'].get(m, 0)} funds, {len(h['skipped'].get(m) or [])} sheets not used)"
                                             for m in h.get("months") or []) or "no month stored") for h in houses.values()]
        err = s.get("perf_error") or (bad[0] if bad else None)
        return _row("funds", "Mutual fund schemes and portfolios", "Every day; AMFI again after 20 hours and the fund houses after 12 when someone opens a fund page",
                    _iso(s.get("perf_at")), err, log + bad, [{"label": "Read now", "path": "/admin/funds/read"}],
                    running=bool(s.get("running") or p.get("running")))
    add("Mutual fund schemes and portfolios", funds)

    def dollar():
        d = m.daily_reads.dollar_rate()
        return _row("dollar-rate", "Dollar rate for tax", "Every day", d["at"], d["error"],
                    [f"₹{d['rate']:.2f} a dollar on {m.daily_reads._day(d['newest'])} (State Bank of India)" if d["rate"] else "",
                     f"{d['days']} days stored" if d["days"] else ""], [{"label": "Read now", "path": "/admin/dollar-rate/refresh"}])
    add("Dollar rate for tax", dollar)

    def holidays():
        cal = m.calendar_status()
        a = cal.get("auto") or {}
        row = _row("holidays", "Exchange holidays", "Every day", a.get("at"), a.get("error"),
                   [f"{a['count']} holidays in the last read" if a.get("at") else ""], [{"label": "Read now", "path": "/admin/holidays/refresh"}])
        left = cal.get("days_left")
        # ...and so is it while the holidays on file are all the exchange has published, by the calendar's season-aware rule: on 2 Dec the
        # year's list has 29 days left and next year's comes out in mid-December, so a failed read is a Check, not a Problem (ops104: the
        # 30-day line made it a Problem in Needs your attention every December the exchange turned this server away)
        if row["state"] == "bad" and isinstance(left, int) and (left >= HOLIDAYS_ENOUGH or cal.get("state") == "ok"):
            # holidays are published months ahead: the live list being unreachable (the exchange turns this server away)
            # is a Check while the days on file still cover the weeks ahead, not a Problem (R13-012), in the words the
            # Services light uses (R12-010)
            row = {**row, "state": "warn", "note": f"Holidays on file for {left} more days · live feed down"}
        return row
    add("Exchange holidays", holidays)

    def results():
        st = _plain(m.results_job, "results")
        from . import results as R
        return _row("results", "Results calendar", results_schedule(R), st.get("last_run"),
                    st.get("last_error"), _problems(st), [{"label": "Run now", "path": "/admin/results/refresh"}])
    add("Results calendar", results)

    def corp():
        st = _plain(m.corp_job, "corp")
        from . import corp_actions
        at, why = _ran(st, "last_run", data=lambda: max(filter(None, (corp_actions.load(r).get("at") for r in corp_actions.REGIONS)), default=None))
        return _row("corp", "Corporate actions", corp_schedule(corp_actions), at,
                    st.get("last_error"), _problems(st) + why, [{"label": "Run now", "path": "/admin/corp-actions/refresh"},
                                                           {"label": "Read the whole US universe", "path": "/admin/corp-actions/refresh?universe=true"}],
                    running=bool(getattr(m.corp_job, "universe_running", False)),
                    note="The US list covers the S&P 500 and StratLab's own groups, read from price histories at 6:20 AM New York time (several minutes).")
    add("Corporate actions", corp)

    def events():
        from . import market_events_routes as r
        st = _plain(r.job, "events")
        from . import market_events
        at, why = _ran(st, "last_run", data=lambda: market_events.load_state().get("last_run"))
        return _row("events", "Market events", "7:20 AM and 6:40 PM IST", at, st.get("last_error"), _problems(st) + why,
                    [{"label": "Run now", "path": "/admin/events/refresh"}], parts=st.get("parts"),
                    effects=market_events.MISSING, next_run=next_slot(r.job.RUNS))
    add("Market events", events)

    def ipos():
        from . import ipo
        st = _plain(ipo.job, "ipo")
        ai = ipo.ai_counts()
        at, why = _ran(st, "last_run", data=lambda: max(filter(None, ((ipo.state().get(r) or {}).get("read") for r in ("IN", "US"))), default=None))
        # e57: the issues waiting for the exchange's dates (a red herring prospectus filed within the window): listed, the state unchanged
        wait = [str(x) for x in st.get("waiting") or []]
        days = ipo.rhp_wait_days()
        return _row("ipo", "IPOs", "India 7:40 AM and 8:10 PM IST, US 8:30 AM and 9:30 PM IST; bids every 15 minutes from 9:55 AM to 5:30 PM IST while an issue is open; "
                    "alerts 8:00 AM (India) and 7:00 PM (US dates) IST", at, st.get("last_error"), _problems(st) + wait + why,
                    [{"label": "Run now", "path": "/admin/ipos/refresh"}, {"label": "Import two-year history", "path": "/admin/ipos/history/backfill"}], check=st.get("check") or ipo_docs_check(st.get("docs_pass"), ai),
                    note=(f"{len(wait)} red herring prospectus{'' if len(wait) == 1 else 'es'} filed in the last {days} days {'is' if len(wait) == 1 else 'are'} "
                          "waiting for the exchange's dates (not a failure). " if wait else "")
                         + "Offer documents are read and summarised a few at a time between the reads. After each read the lists are checked against the exchanges' and the regulators' own: "
                         f"an issue an exchange lists that ours does not is a Problem; a red herring prospectus filed with the regulator is waiting for the exchange's dates for {days} days, "
                         "and one no exchange lists after that is a Check. "
                         # item 40: the AI summaries today, and the backlog the catch-up still has
                         f"AI summaries today: {ai['scheduled']} of {ai['cap']} by the catch-up, {ai['asked']} written when someone opened an IPO (never capped). "
                         f"{ai['waiting']} document{'' if ai['waiting'] == 1 else 's'} wait{'s' if ai['waiting'] == 1 else ''} for a summary"
                         + ((f": about {ai['days']} day{'' if ai['days'] == 1 else 's'} at the catch-up's {ai['cap']} a day." if ai["scheduled"]
                             else ": none written today, so no time to clear them can be given.") if ai["waiting"] else "."))
    add("IPOs", ipos)

    def fo():
        from . import fo_changes_routes as r
        st = _plain(r.job, "fo")
        from . import fo_changes
        at, why = _ran(st, "last_run", data=lambda: fo_changes.load_state().get("last_run"))
        return _row("fo", "F&O contract changes", "8:15 AM and 7:50 PM IST on trading days", at, st.get("last_error"),
                    _problems(st) + why, [{"label": "Run now", "path": "/admin/fo-changes/refresh"}], parts=st.get("parts"))
    add("F&O contract changes", fo)

    def surv():
        st = _plain(m.surv_job, "surveillance")
        from . import surveillance
        at, why = _ran(st, "last_run", data=lambda: max((p.get("checked") or "" for p in surveillance.load().values()), default="") or None)
        return _row("surveillance", "Surveillance lists", "8:20 AM and 7:45 PM IST on trading days", at, st.get("last_error"),
                    _problems(st) + why, [{"label": "Run now", "path": "/admin/surveillance/refresh"}], parts=st.get("parts"))
    add("Surveillance lists", surv)

    def auction():
        st = _plain(m.closing_auction_job, "closing-auction")
        from . import closing_auction
        at, why = _ran(st, "read", "recorded", data=lambda: closing_auction.load_live().get("read"))
        return _row("closing-auction", "Closing auction", "Every 30 seconds from 3:14 to 3:40 PM IST; the day is stored after 3:40",
                    at, st.get("last_error"), [f"Stored for {st['recorded']}" if st.get("recorded") else ""] + why)
    add("Closing auction", auction)

    def vix():
        st = _plain(m.vix_job, "vix")
        from . import vix
        at, why = _ran(st, "last_run", "read", data=lambda: max(vix.closes(), default=None))
        return _row("vix", "India VIX history", "After each trading day's close", at, st.get("last_error"), why)
    add("India VIX history", vix)

    def recorder():
        st = _plain(m.recorder, "option-chains")
        if not st.get("enabled"):
            return _row("option-chains", "Option chain recording", "Off", None, None, [], [], note="Off. Set OPTION_SNAPSHOTS to record option chains.")
        # the recordings' own last day when this server hasn't recorded yet (R7O-006: "Not yet" beside Positioning's
        # "StratLab has recorded NIFTY's chain since 28 Sep")
        at, why = _ran(st, "last_at", data=lambda: recorded_through(st.get("targets") or []))
        return _row("option-chains", "Option chain recording", f"Every {st.get('every_minutes')} minutes in market hours", at,
                    st.get("last_error"), [f"{st.get('today', 0)} saved today"] + why)
    add("Option chain recording", recorder)

    def page_prices():
        # the public company pages' prices after each close (R81-005: every US page sat on 20 Oct's close and Admin
        # had no row for this job, so nothing said so)
        # kept across a restart like the other jobs' (R94-001: "Not run yet" on Check after every weekend deploy, its
        # next pass not due until Monday's close)
        st = job_status.kept("page-prices", dict(getattr(m, "price_refresh_status", None) or {}))
        names = {"IN": "India", "US": "US"}
        log, errors = [], []
        for r, name in names.items():
            x = st.get(r)
            if not isinstance(x, dict):
                continue
            # a pass that read no page's price (it raised, or every read did) is a Problem only from the second such pass in a row: one is
            # the source not answering for a moment, and the job's next pass, a few minutes later, reads them again by itself (owner,
            # 13 Nov: the check opened and cleared by itself). A status kept from before passes were counted is taken as it reads.
            passes = int(x.get("failed_passes", autofix.REPEAT_RUNS) or 0)
            lasting = passes >= autofix.REPEAT_RUNS
            over = f" in the last {passes} passes" if lasting and x.get("failed_passes") else " in the last pass"
            if x.get("error"):
                (errors if lasting else log).append(f"{name}: {x['error']}" + ("" if lasting else "; read again at the next pass"))
                continue
            if x.get("source_down"):
                # the source turned the pass away (India's broker before the morning login): the pages wait for it,
                # not a problem (R84-005: red "no page's price could be read (1 tried)" at 06:30 IST)
                log.append(f"{name}: waiting for the price source (the broker's daily login, for India); "
                           f"{x.get('left', 0)} pages are read once it's back")
                continue
            err = x.get("errors", x.get("failed", 0))       # reads that raised; the rest of `failed` had no newer close yet
            late = max(0, (x.get("failed") or 0) - err)
            log.append(f"{name}: {x.get('refreshed', 0)} updated, {x.get('left', 0)} waiting, "
                       f"{late} without a newer close yet (a small company that didn't trade, or not out yet), {err} not read")
            # which ones, and where their candles stop: a quiet tail (a small company's last trade days back) told apart
            # from the source without the close (R90-002: "0 updated, 974 waiting, 300 without a newer close" for 17 hours)
            if late and x.get("behind"):
                log.append(f"{name}, for example: {', '.join(x['behind'])}")
            # a Problem only when reads fail and none worked: the long tail of companies that didn't trade at the last
            # close is normal, not a problem (R82: "India: no page's price could be read" over 299 such pages)
            if err and not x.get("refreshed"):
                if lasting:
                    errors.append(f"{name}: no page's price could be read{over} ({err} tried)")
                else:
                    log.append(f"{name}: no page's price could be read in the last pass ({err} tried); read again at the next pass")

        return _row("page-prices", "Company pages' prices", "After each market's close, every 15 minutes until every stored page has it",
                    st.get("last_run"), "; ".join(errors) or None, errors + log)
    add("Company pages' prices", page_prices)

    def ibkr_daily():
        st = _connect_status(m)
        r = st.get("ibkr") or {}
        row = _row("ibkr-daily", "IBKR daily pull", "Every 30 minutes from 7 AM IST until each connected account has its day's read",
                   st.get("ibkr_at"), st.get("ibkr_error") or st.get("last_error"),
                   [f"{r['users']} accounts due, {r['ok']} read, {r['failed']} failed" if r else ""],
                   [{"label": "Run now", "path": "/admin/connect/run?part=ibkr"}], running=m.connect_job.running)
        if row["state"] == "ok" and r.get("failed"):      # a run that read some accounts and not others is a Check, not "OK"
            row = {**row, "state": "warn", "note": f"{plural(int(r['failed']), 'account')} could not be read in the last run"}
        return row
    add("IBKR daily pull", ibkr_daily)

    def inbox_reminder():
        st = _connect_status(m)
        return _row("statement-reminder", "Statement inbox reminder", "Checked every 30 minutes; one reminder when no statement has come in 40 days",
                    st.get("reminders_at"), st.get("reminders_error") or st.get("last_error"),
                    [f"{st['reminders']} reminders sent in the last check" if st.get("reminders_at") else ""],
                    [{"label": "Run now", "path": "/admin/connect/run?part=reminders"}], running=m.connect_job.running)
    add("Statement inbox reminder", inbox_reminder)

    def library_seed():
        res = m._seed_result or {}
        out = res.get("result") if isinstance(res.get("result"), dict) else {}
        entries = m.library_seed.seeded()
        log = []
        if out:
            log.append(f"Last run: {len(out.get('published') or [])} published or refreshed, {len(out.get('failed') or [])} failed")
        log.append(f"{len(entries)} StratLab strategies in the library")
        last = res.get("finished") or max((str(e.get("published_at") or "") for e in entries), default="") or None
        return _row("library-seed", "Library seed", "Once, a while after start-up when the library has none, is a week old or lacks some; the button refreshes them",
                    last, res.get("error"), log, [{"label": "Run now", "path": "/admin/library/seed"}],
                    running=m._seeding.locked(), note="Runs StratLab's own strategies through the backtest and verdict, which takes a few minutes.")
    add("Library seed", library_seed)

    def doc_index():
        from . import doc_index as D
        return D.admin_row()
    add("Filings search index", doc_index)
    def supply_links():
        from . import supply_links as S
        return S.admin_row()
    add("Customer and supplier map", supply_links)
    def engine_index():
        from .theme_engine import nightly as N
        return N.admin_row()
    add("Theme engine description index", engine_index)
    def sector_figures():
        from .intel import kpi_collect as K
        return K.admin_row()
    add("Sector figures from filings", sector_figures)

    def storage_cleaner():
        from . import storage_clean
        return storage_clean.admin_row()
    add("Storage cleaner", storage_cleaner)
    # every other job that runs by itself, from the one list of them (Release 242): a job is added there, never here
    for x in job_watch.shown(m):
        add(x.name, lambda x=x: job_watch.row(x, m))

    import contextvars
    from concurrent.futures import ThreadPoolExecutor

    def one(name, build):
        try:
            return build()
        except Exception as e:                       # one unreadable job must not hide the others
            return _row(name.lower().replace(" ", "-"), name, "", None, error=f"Couldn't read its status: {str(e)[:120]}")
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="admin-jobs") as pool:
        # each read in a copy of this request's context, so the settings read once above are shared
        futures = [pool.submit(contextvars.copy_context().run, one, name, build) for name, build in builds]
        out = [f.result() for f in futures]
    return job_watch.watch(out, m)               # a loop that stopped, or work not done, on the job's own row


@router.get("/admin/jobs")
def admin_jobs(_=Depends(admin.admin_profile)):
    """Every background job: when it last ran, its schedule, how the last run went, and the routes that run it now."""
    # which container runs the jobs (a deploy overlaps two for a minute) and until when its lease holds; each row with what the
    # self-healing is doing about it (being retried: a Check; tries used up: a Problem)
    return {"jobs": autofix.annotate(rows(), unwatched=OWN_CHECK), "leader": leader.current.status()}


@router.get("/admin/stock-pages/rebuild")
def admin_stock_pages_rebuild(_=Depends(admin.admin_profile)):
    """How far the stored company pages are rebuilt to the facts a page shows now (stock_pages.FACTS_VERSION): per market, the pages at
    that version N of M, as counted when the screens' index last gathered them (no read of its own; kept a few minutes)."""
    from . import stock_pages
    return stock_pages.rebuild_progress()


# ---------- self-healing: a failed or stuck job is re-run through its own Run now (owner, 4 Nov) ----------
# never re-run by the sweep: jobs that mail users or read their connected accounts (a remedy must not touch users), and the exchange
# holidays, which have a check of their own (data.calendar)
NO_AUTO = frozenset({"newsletters", "statement-reminder", "ibkr-daily", "holidays"})
# ...of those, the jobs with a check of their own (the exchange holidays: data.calendar); the others are still watched, with no remedy:
# their own next run is the retry, and one still failing after the same window as a re-run job's goes to the owner (admin100: a failed
# newsletter or IBKR run was a Problem from its first failure and never went through the self-healing at all)
OWN_CHECK = frozenset({"holidays"})
_REGION_WORD = {"India": re.compile(r"\b(?:India|IN)\b"), "US": re.compile(r"\b(?:US|New York)\b")}


def remedy_paths(row: dict) -> list[str]:
    """The Run now routes that re-run what failed: a job with a run per market runs the one(s) its problem names (else the first),
    any other its first."""
    runs = [r for r in row.get("run") or [] if r.get("path")]
    if not runs:
        return []
    by_region = [r for r in runs if any(w in r.get("label", "") for w in _REGION_WORD)]
    if by_region:
        named = [r for r in by_region if any(w in r["label"] and rx.search(row.get("error") or "") for w, rx in _REGION_WORD.items())]
        return [r["path"] for r in (named or by_region[:1])]
    return [runs[0]["path"]]


def _job_action(row: dict) -> str:
    err = row.get("error") or ""
    if err.startswith("Stuck"):
        return ("A run is stuck and the automatic re-runs couldn't take over. Restart the server in Railway (the service → Deployments → "
                "the latest → Restart); the job runs again at its next turn.")
    return (f"Open Admin → Data and jobs → {row['name']} and press Log: it says which source failed. When that source's own site is down "
            "there is nothing to do (it is read again at the next run); when the site works, the reader needs a developer's look.")


@autofix.source
def job_checks() -> list[autofix.Check]:
    """A check per job: its problem when it failed, is stuck, or read only some of its sources; the remedy re-runs it."""
    out = []
    for r in rows():
        if r["id"] in OWN_CHECK and not r.get("loop"):
            continue
        if r.get("loop"):              # the job itself stopped, whatever it does: its loop is started again, and the owner told when that fails
            up = job_watch.can_restart(r["loop"])
            out.append(autofix.Check(id=f"job:{r['id']}", name=r["name"], problem=r["error"], fix=(lambda s=r["loop"]: job_watch.restart(s)) if up else None,
                                     fix_text="started the job again" if up else "waited for it to come round", to="/admin/data",
                                     action="Restart the server in Railway (the service → Deployments → the latest → Restart): every job starts again with it."))
            continue
        failing = r["state"] == "bad" or (r["state"] == "warn" and bool(r.get("error")) and not r.get("running"))
        paths = [] if r["id"] in NO_AUTO else remedy_paths(r)
        out.append(autofix.Check(id=f"job:{r['id']}", name=r["name"], problem=r.get("error") if failing else None,
                                 fix=(lambda ps=tuple(paths): [autofix.call_route(x) for x in ps]) if paths else None,
                                 fix_text="re-ran the job" if paths else "waited for its own next run", action=_job_action(r), to="/admin/data",
                                 mail=r["id"] not in NO_AUTO))      # a job that mails users is listed for the owner, never mailed about
    return out
