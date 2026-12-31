"""Everything that runs by itself, in one list (Release 242): what starts it, its row in Admin, how often its loop must come round, when it
must have run, and what the self-fixer does when it hasn't.

The audit of 26 Dec 2026 found fifteen jobs with no Admin row (people's stock alerts among them): one could stop and nobody would be told,
and a job whose thread had died looked the same as one waiting for its next turn. The rule now, for every job:

  - it is started by main._start("<name>", ...) (or run as `<object>.tick(now)` inside another job's loop) and has one entry in LOOPS below.
    tests/test_job_watch.py reads the code for every start, every such pass and every loop, and fails when one has no entry; a job that is
    started without one still gets a plain row here, so it is never invisible;
  - its loop is alive: each pass asks leader.leading() on the loop's own thread (leader.beats). A thread that ended, a loop that hasn't
    come round for `quiet` seconds, or FAILS passes that failed in a row is a problem of the job's own row;
  - it did its work: a job that runs once a day, week or month and hasn't for two of them is a problem too (`every`, by its day marks);
  - a problem goes the way of every other (autofix): tried again by itself (the loop started again, or one more pass), then one email.

Nothing here runs on a clock of its own: the rows are worked out when Admin or the self-fixer's sweep reads them."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException

from . import admin, db, job_status, leader, run_marks

IST = timezone(timedelta(hours=5, minutes=30))
HOUR = 3600.0
QUIET = 3 * HOUR              # a loop that comes round every few minutes: longer than any one pass takes (job_status.STUCK_AFTER is 2 h)
DAILY = 27 * HOUR             # a loop that sleeps a whole day between passes
FAILS = 3                     # failed passes in a row that make a loop's row a problem
MISSED = 2                    # days a daily job may have missed before it is late (one is a holiday nobody listed, or a source down)


@dataclass(frozen=True)
class Mark:
    """When a job last did its work, by the day it wrote down. `every`: "IN" or "US" (that market's trading days), "day", "week" or "month"."""
    every: str
    key: str = ""                       # the database setting that holds the day ("" : the status's own last_run)
    label: str = ""


@dataclass(frozen=True)
class Loop:
    start: str                          # the name main._start is given, or "tick:<object>" for a pass inside another job's loop
    rows: tuple[str, ...]               # its rows in Admin; the first one carries the loop's own problem
    thread: str = ""                    # its thread's name ("" : no thread of its own)
    quiet: float = QUIET
    key: str = ""                       # what its passes are counted under (job_status.one_pass), when that isn't the first row's id
    on: Callable | None = None          # (main) -> whether it is meant to be running
    marks: tuple[Mark, ...] = ()
    # the row made here, when the job has none of its own in admin_jobs
    name: str = ""
    schedule: str = ""
    status: Callable | None = None      # (main) -> the job's status dict
    say: Callable | None = None         # (status, main) -> log lines
    again: Callable | None = None       # (main) -> one more pass of the job, for Run now and the self-fixer
    note: str | None = None
    needs: str = ""                     # an object of main the job lives in: no row until main has it (a release still on its way)


def key_of(x: Loop) -> str:
    """What a job's passes are counted under."""
    return x.start if x.start.startswith("tick:") else x.key or x.rows[0]


def _utc(m=None) -> datetime:
    return datetime.now(timezone.utc)


def _st(attr: str) -> Callable:
    return lambda m: dict(getattr(getattr(m, attr), "status", None) or {})


def _memory(m) -> dict:
    """mem253: the cleaner's last pass, and memory held over the mark for an hour or more (memguard.note_held) as its problem."""
    at = job_status.passes("memory").get("ok_at")
    return {"last_run": _iso(at) if at else None, "last_error": m.memguard.held_problem()}


def _tick(attr: str) -> Callable:
    return lambda m: getattr(m, attr).tick(_utc())


def _count(label: str, key: str) -> Callable:
    return lambda st, m: [f"{label}: {st[key]}"] if st.get(key) is not None else []


def _desk(name: str) -> Callable:
    def status(m):
        from . import stock_desks as D
        desk = D.runner.desks[name]
        st = desk.store.state() or {}
        said = str(D.job.status.get("last_error") or "")            # the shared loop's own failure on this desk
        return {"last_run": st.get("checked"), "last_error": st.get("error") or (said if said.startswith(f"{name}:") else None), "days": len(desk.store.days()), "newest": (desk.store.days() or [None])[-1]}
    return status


def _desk_say(st, m):
    return [f"{st.get('days', 0)} days stored" + (f", the newest {st['newest']}" if st.get("newest") else "")]


def _desk_again(name: str) -> Callable:
    def again(m):
        from . import stock_desks as D
        if not D.runner.running:
            D.runner.catch_up(D.runner.desks[name])
    return again


def _audit(attr: str) -> Callable:
    def status(m):
        a = getattr(m, attr)
        with a.lock:
            newest = max((r.get("at") or "" for r in a.rows.values()), default="")
        return {"last_run": newest or None, "rows": len(a.rows)}
    return status


def _nav(m) -> dict:
    from . import money_mf_nav as N
    return N.status()


def _theme_say(st, m) -> list[str]:
    from .intel import theme_recheck as T
    s = T.state()
    return [f"{s['todo']} themes waiting, {s['done']} done, {len(s['left'])} left with a reason"]


def _theme_on(m) -> bool:
    import os
    return os.environ.get("THEME_RECHECK", "1").strip().lower() not in ("0", "false", "no", "off")


def _models(m) -> dict:
    from . import ai_rank as R
    sts = [R.status(n) for n in R.PROVIDERS]
    at = max((s.ranked_at or 0 for s in sts), default=0)
    return {"last_run": _iso(at), "models": sum(len(s.order) for s in sts), "errors": {n: s.rank_error for n, s in zip(R.PROVIDERS, sts) if s.rank_error and s.ranked_at}}


def _rank_on(m) -> bool:
    from . import ai_rank as R
    return bool(R.AUTO)


def _social(m) -> dict:
    from . import social
    return dict(social.job.status or {})


def _social_on(m) -> bool:
    from . import social
    c = social.conf()
    return any(c[n]["enabled"] and social.connected(n) for n in social.nets())


def _mood(m) -> dict:
    from . import mood_job
    return dict(mood_job.job.status or {})


def _platform(m) -> dict:
    hist = db.json_value(db.get_setting(m.PLATFORM_HISTORY), []) or []
    last = max((h.get("at") or "" for h in hist if isinstance(h, dict)), default="")
    return {"last_run": last or None}


def _rates(m) -> dict:
    v = m.prices_view()
    return {"last_run": v.get("rates_at"), "n": len(v.get("rates_read_at") or {}), "errors": v.get("rate_errors") or []}


def _login(m) -> dict:
    k = m.kite
    return {"last_run": None if not k.token_day else f"{k.token_day}T00:00:00+05:30", "ready": bool(k.ready())}


def _iso(at) -> str | None:
    return datetime.fromtimestamp(float(at), timezone.utc).isoformat(timespec="seconds") if at else None


# ---------- the list ----------
# One entry a job. The first group has its row in admin_jobs (built from the job's own record); the second gets its row here.
LOOPS: tuple[Loop, ...] = (
    Loop("recorder", ("option-chains",), "option-recorder", on=lambda m: bool(m.recorder.targets)),
    Loop("holidays", ("holidays",), "holidays", quiet=DAILY),
    Loop("connect_job", ("ibkr-daily", "statement-reminder"), "connect-once", key="connect"),
    Loop("newsletter_job", ("newsletters",), "newsletters", marks=(Mark("IN", "newsjob:market-IN", "India"), Mark("US", "newsjob:market-US", "US"))),
    Loop("results_job", ("results",), "results-calendar"),
    Loop("corp_job", ("corp",), "corporate-actions"),
    Loop("redflags_job", ("redflags",), "redflags"),
    Loop("surv_job", ("surveillance",), "surveillance", marks=(Mark("IN"),)),
    Loop("positioning_job", ("positioning",), "positioning", marks=(Mark("IN"),)),
    Loop("fo_changes_routes.job", ("fo",), "fo-changes", marks=(Mark("IN"),)),
    Loop("market_events_routes.job", ("events",), "market-events", marks=(Mark("day"),)),
    Loop("stock-prices", ("page-prices",), "stock-prices"),
    Loop("breadth_job", ("breadth",), "breadth"),
    Loop("breadth_live_job", ("breadth-live",), "breadth-live"),
    Loop("etf_job", ("etf",), "etf-nav"),
    Loop("closing_auction_job", ("closing-auction",), "closing-auction"),
    Loop("vix_job", ("vix",), "india-vix"),
    Loop("doc_index.job", ("doc-index",), "doc-index"),
    Loop("supply_links.job", ("supply-links",), "supply-links"),
    Loop("ipo.job", ("ipo",), "ipos", marks=(Mark("day"),)),

    # ---------- people's alerts and reminders ----------
    Loop("tick:stock_checker", ("stock-alerts",), marks=(Mark("IN"),), name="Stock alerts",
         schedule="Every minute while the Indian or US market is open", status=_st("stock_checker"), again=_tick("stock_checker"),
         say=lambda st, m: [f"Last check: {st.get('checked', 0)} alerts checked, {st.get('fired', 0)} fired, {st.get('sent', 0)} people told"],
         note="Checked inside the scan alerts' loop."),
    Loop("tick:rule_alerts_job", ("rule-alerts",), marks=(Mark("IN"),), name="Rule alerts", schedule="Once after each market's official close is in, on trading days",
         status=_st("rule_alerts_job"), again=_tick("rule_alerts_job"), note="Checked inside the scan alerts' loop.",
         say=lambda st, m: [f"Last check: {st.get('checked', 0)} rules checked, {st.get('fired', 0)} fired, {st.get('sent', 0)} people told, {st.get('waiting', 0)} waiting"]),
    Loop("scan_alerts_job", ("scan-alerts",), "scan-alerts", marks=(Mark("IN", "scanalert-day:IN", "India"), Mark("US", "scanalert-day:US", "US")),
         name="Scan alerts", schedule="India 4:05 PM IST and US 4:50 PM New York time, on trading days", status=_st("scan_alerts_job"),
         again=_tick("scan_alerts_job"), say=_count("People told in the last run", "sent")),
    Loop("filing_alerts_job", ("filing-alerts",), "filing-alerts", marks=(Mark("day", "filingalert-day"),), name="Filing alerts",
         schedule="Every day at 8:30 PM IST", status=_st("filing_alerts_job"), again=lambda m: m.filing_alerts_job.tick(datetime.now(IST)),
         say=_count("People told in the last run", "sent")),
    Loop("deals_job", ("deal-alerts",), "deals", marks=(Mark("IN", "newsjob:deals"),), name="Deal alerts",
         schedule="Every day at 8:40 PM IST", status=_st("deals_job"), again=_tick("deals_job"),
         say=lambda st, m: [f"{st.get('rows', 0)} deals in the last read, {st.get('sent', 0)} alerts sent"] + [str(p) for p in st.get("problems") or []]
         + ([f"History filled back to {st['backfill_to']}"] if st.get("backfill_to") else [])),
    Loop("screen_job", ("screen-notes",), "screen-notes", marks=(Mark("week", "newsjob:screens"),), name="Saved screens' weekly note",
         schedule="Saturday 9:00 AM IST", status=_st("screen_job"), again=_tick("screen_job"), say=_count("Notes sent in the last run", "sent")),
    Loop("holders_job", ("named-holders",), "named-holders", marks=(Mark("day"),), name="Named holders",
         schedule="Shareholding filings listed at 9:00 PM IST, then read a few at a time every 5 minutes", status=_st("holders_job"), again=_tick("holders_job"),
         say=lambda st, m: [f"{st.get('read', 0)} filings read since the restart, {st.get('queued', 0)} waiting, {st.get('sent', 0)} people told",
                            f"Filings listed up to {st['listed']}" if st.get("listed") else ""]),
    Loop("biz_job", ("business-updates",), "biz-updates", marks=(Mark("day", "newsjob:bizupd"),), name="Business updates",
         schedule="Every day at 7:30 PM IST", status=_st("biz_job"), again=_tick("biz_job"),
         say=lambda st, m: [f"{st.get('read', 0)} filings read in the last run, {st.get('fired', 0)} alerts sent"]),
    Loop("money_calendar_job", ("money-reminders",), "money-calendar", marks=(Mark("day", "moneycaljob:reminders"),), name="Money reminders",
         schedule="Every day at 8:40 AM IST", status=_st("money_calendar_job"), again=_tick("money_calendar_job"), say=_count("Reminders sent in the last run", "sent")),
    Loop("advance_tax_job", ("tax-reminders",), "advance-tax", marks=(Mark("day"),), name="Tax reminders",
         schedule="Every day from 9:00 AM IST; sends on the days before a due date", status=_st("advance_tax_job"), again=_tick("advance_tax_job"),
         say=_count("Reminders sent in the last check", "sent")),
    Loop("networth_job", ("net-worth",), "net-worth-snapshots", marks=(Mark("month", "networthrun"),), name="Net worth record",
         schedule="On the 1st of each month from 4:00 PM IST, checked every half hour", status=_st("networth_job"), again=_tick("networth_job"),
         say=_count("People recorded in the last pass", "recorded")),
    Loop("invite_job", ("invites",), "invite-rewards", marks=(Mark("day", "rewardjob:last"),), name="Invite rewards",
         schedule="Every day from 6:00 AM IST", status=_st("invite_job"), again=_tick("invite_job"),
         say=lambda st, m: [", ".join(f"{k.replace('_', ' ')} {v}" for k, v in (st.get("result") or {}).items() if isinstance(v, (int, float)))]),
    Loop("lifecycle_job", ("lifecycle",), "lifecycle-emails", marks=(Mark("day", "lifecyclejob:last"),), name="Welcome and plan emails",
         schedule="Every hour from 8 AM to 9 PM IST", status=_st("lifecycle_job"), again=_tick("lifecycle_job"), say=_count("Emails sent in the last hour's run", "sent")),
    Loop("weekly-summary", ("weekly-summary",), "weekly-summary", marks=(Mark("week", "weekly-summary-week"),), name="Your weekly summary",
         schedule="Monday 9:00 AM IST", status=lambda m: {}, again=lambda m: m.send_weekly_summary(datetime.now(IST))),
    Loop("social.job", ("social",), "social-posts", name="Daily social post", schedule="Once a day at the time set in Admin → Emails and posts → LinkedIn, when a network is on",
         status=_social, on=_social_on),

    # ---------- data ----------
    Loop("stock_desks.job", ("stock-futures", "stock-lending", "margin-funding"), "stock-desks", key="stock-desks", name="Stock futures",
         schedule="Trading days from 7:30 PM IST, asked again every 20 minutes until the file is in", status=_desk("fno"), say=_desk_say, again=_desk_again("fno"),
         marks=(Mark("IN"),)),
    Loop("stock_desks.job", ("stock-lending",), name="Stock lending", schedule="Trading days from 7:00 PM IST, asked again every 20 minutes until the file is in",
         status=_desk("slb"), say=_desk_say, again=_desk_again("slb"), marks=(Mark("IN"),)),
    Loop("stock_desks.job", ("margin-funding",), name="Margin funding", schedule="Trading days from 7:30 PM IST (published a day later), asked again every 20 minutes until the file is in",
         status=_desk("mtf"), say=_desk_say, again=_desk_again("mtf"), marks=(Mark("IN"),)),
    Loop("mf-nav", ("fund-nav",), "mf-nav", marks=(Mark("day"),), name="Fund NAVs", schedule="Every few hours, looked at every 15 minutes", status=_nav,
         say=lambda st, m: [f"{st.get('schemes', 0):,} schemes, the newest NAV of {st.get('newest') or 'no day yet'}"], again=lambda m: m.money_mf_nav.read_now()),
    Loop("tick:daily_reads", ("daily-reads",), marks=(Mark("day", "dailyreads:day"),), name="Daily read of rates and funds", schedule="Every day from 7:30 AM IST",
         status=lambda m: dict(m.daily_reads.status), again=lambda m: m.daily_reads.run(_utc()),
         say=lambda st, m: [f"Read: {', '.join(st['read'])}"] * bool(st.get("read")) + [f"{k}: {v}" for k, v in (st.get("failed") or {}).items()]),
    Loop("fx-rates", ("fx-rates",), "fx-rates", quiet=DAILY, marks=(Mark("day"),), name="Currency rates for prices", schedule="Once a day; a failed read is asked again in an hour",
         status=_rates, say=lambda st, m: [f"{st.get('n', 0)} currencies read"] + [str(e) for e in st.get("errors") or []], again=lambda m: m.rates_pass()),
    Loop("stock-list", ("stock-list",), "stock-list", quiet=DAILY, name="Lists of listed companies", schedule="Once a day; a failed read is asked again in an hour",
         again=lambda m: m.stock_list_pass()),
    Loop("screens-index", ("screens-index",), "screens-index", name="Company screens' figures", schedule="Every half hour", status=_st("screen_indexer"),
         say=lambda st, m: [f"{r}: {n:,} companies" for r, n in (st.get("rows") or {}).items()] + [f"{st.get('warmed', 0)} pages read in the last run"] + list(st.get("skipped") or [])),
    Loop("rotation", ("rotation",), "rotation", name="Sector charts at the close", schedule="Every 5 minutes; a chart is made again once its market has closed"),
    Loop("market-audit", ("audit-in",), "market-audit", key="market-audit", name="Company check, India", schedule="One company at a time, all day", status=_audit("market_audit"),
         say=lambda st, m: [f"{st.get('rows', 0):,} companies checked"]),
    Loop("market-audit-us", ("audit-us",), "market-audit-us", key="market-audit-us", name="Company check, US", schedule="One company at a time, all day", status=_audit("market_audit_us"),
         say=lambda st, m: [f"{st.get('rows', 0):,} companies checked"]),
    Loop("theme_recheck.job", ("theme-recheck", "engine-index", "engine-nightly", "sector-figures", "storage-clean"), "theme-recheck", on=_theme_on, name="Theme re-check",
         schedule="After a rule change, one theme at a time; its idle turn runs the nightly theme and company reads", say=_theme_say),
    Loop("mood_job", ("mood-read",), "mood-read", name="Market mood read", schedule="After each market's open and close, once its prices settle", status=_mood,
         say=lambda st, m: [f"{r}: last written {d}" for r, d in (st.get("written") or {}).items()]),
    Loop("rules_watch_job", ("rules-watch",), "rules-watch", marks=(Mark("day", "ruleswatch:day"),), name="Rates and rules watch", schedule="Every day at 7:40 AM IST",
         status=_st("rules_watch_job"), again=lambda m: m.rules_watch_job.run_now(), say=_count("Changes told in the last run", "alerted")),

    # ---------- the server's own ----------
    Loop("live-loop", ("live-loop",), "live-loop", name="Live paper sessions", schedule="Every 5 seconds",
         say=lambda st, m: [f"{len(m.manager.sessions)} sessions running here"]),
    Loop("auto_login", ("broker-login",), "broker-login", on=lambda m: m.auto_login_configured(), marks=(Mark("IN"),), name="Broker data login", schedule="Every morning before the market opens",
         status=_login, say=lambda st, m: ["Logged in for today" if st.get("ready") else "Not logged in now"],
         note="A login that fails six times has its own alarm, with a link to log in by hand."),
    Loop("platform-check", ("platform-check",), "platform-check", marks=(Mark("day", "platform-check-run"),), name="Daily check of every feature", schedule="Every day at 4:50 PM IST, and after each release",
         status=_platform),
    Loop("ai_providers.job", ("ai-models",), "ai-rerank-job", on=_rank_on, name="AI models' daily test", schedule="Looked at every 10 minutes; each model is tested again when its test is a day old", status=_models,
         say=lambda st, m: [f"{st.get('models', 0)} models on the last test"] + [f"{n}: {e}" for n, e in (st.get("errors") or {}).items()]),
    Loop("memory-janitor", ("memory",), "memory-janitor", name="Memory cleaner", schedule="Every 5 minutes", status=_memory,
         say=lambda st, m: [f"The server uses {m.memguard.rss_mb():,.0f} MB now"]),
    Loop("autofix", ("autofix",), "autofix", on=lambda m: m.autofix.ON, name="Self-fixer", schedule="Every 10 minutes: tries what failed again and emails you when that doesn't work",
         say=lambda st, m: [f"{len(m.autofix.load().get('open') or {})} checks open now"], note="The daily check of every feature looks after this one."),
)

# started once, by design: what each does and why it has no row of its own
ONCE = {
    "library-seed-once": "fills the strategy library when it is empty or a week old, then ends (row: Library seed)",
    "outreach_setup": "trades a new mail grant code once, then ends within 15 minutes",
    "kept_pages": "looks at every kept theme page once after a release that changed the checks, then ends",
    "auth-keys": "reads the sign-in keys at start, then ends",
    "stall-watch": "prints the threads' stacks when the process stands still; runs in every container from its first second",
}
# loops that are not jobs: what each is for (the test asks that every endless loop in the code is a job above or is named here)
NOT_JOBS = {
    "memguard.stall_watch": ONCE["stall-watch"],
    "outreach._setup_loop": ONCE["outreach_setup"],
    "leader.Leader.run": "holds the lease that lets the jobs run; without it nothing here runs and another container takes over",
    "intel.theme_routes._price_worker": "reads the prices a theme page asked for, then waits for the next page",
    "money_mf_behaviour._run": "one report's read, ends with it",
    "company_engine.compare.serve.models_for": "one request's wait",
    "intel.theme_routes._build_in_turn": "one company page's wait for its turn, inside the theme job's own time",
    "intel.net.RateLimit.take": "one read's wait for its turn",
}

leader.WATCHED.update(x.thread for x in LOOPS if x.thread)

_starts: dict[str, dict] = {}            # start name -> {"at", "fn", "error"}: what main started in this process


def started(name: str, fn, error: str | None = None) -> None:
    """main._start's note: a job was started (or its start raised)."""
    _starts[name] = {"at": time.time(), "fn": fn, "error": " ".join(str(error).split())[:200] if error else None}


def _m():
    from . import main
    return main


def entry(start: str) -> Loop | None:
    return next((x for x in LOOPS if x.start == start), None)


def unlisted() -> list[str]:
    """Jobs started in this process with no entry above (the test keeps this empty)."""
    known = {x.start for x in LOOPS} | set(ONCE)
    return [n for n in _starts if n not in known]


def _span(seconds: float) -> str:
    h = int(seconds // 3600)
    return f"{h} hours" if h < 48 else f"{h // 24} days"


def loop_problem(x: Loop, m=None, now: float | None = None) -> str | None:
    """What is wrong with a job's loop itself: it couldn't start, its thread ended, it hasn't come round, or its passes keep failing."""
    now = time.time() if now is None else now
    p = job_status.passes(key_of(x))
    if int(p.get("fails") or 0) >= FAILS:
        return f"Its last {p['fails']} passes failed: {p.get('error') or 'no reason given'}"
    s = _starts.get(x.start)
    if not s or not x.thread:
        return None
    if s.get("error"):
        return f"It couldn't start: {s['error']}"
    if not leader.current.leading() or (x.on and not x.on(m or _m())):
        return None
    if not any(t.name == x.thread for t in threading.enumerate()):
        return "Stopped: its loop ended, so it no longer runs by itself."
    last = max(s["at"], leader.beats.get(x.thread, 0.0))
    if now - last > x.quiet:
        return f"Stopped: its loop hasn't come round for {_span(now - last)}."
    return None


# ---------- did it do its work ----------
def _day_of(raw) -> date | None:
    text = str(raw or "")
    try:
        if len(text) == 7:                                   # a month's mark: its first day
            return date.fromisoformat(text + "-01")
        if "T" in text and len(text) > 13:
            t = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(IST).date()
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def mark_day(key: str) -> date | None:
    """The day a job wrote down as done (run_marks' own form, or a plain day, hour or month)."""
    try:
        row = run_marks.read(key)
    except Exception:
        return None
    return _day_of((row or {}).get("day"))


def missed(every: str, last: date, today: date) -> int:
    """How many whole turns have passed since `last` with no run (today's own turn isn't counted: it may still be to come)."""
    if every == "week":
        return max(0, ((today - last).days - 2) // 7)
    if every == "month":
        months = (today.year - last.year) * 12 + today.month - last.month
        return max(0, months - (1 if today.day <= 2 else 0))
    n, d = 0, last + timedelta(days=1)
    from .data.calendar import is_trading_day
    while d < today and n < 60:
        n += 1 if every == "day" or is_trading_day(every, d) else 0
        d += timedelta(days=1)
    return n


def overdue(x: Loop, last_run: str | None, now: datetime | None = None) -> str | None:
    """A job whose loop is fine but whose work isn't being done: its last run is older than it should be."""
    now = now or datetime.now(timezone.utc)
    for k in x.marks:
        day = mark_day(k.key) if k.key else _day_of(last_run)
        if day is None:
            continue                     # nothing on record yet (a new job, a new database): the row says "Not run yet"
        tz = ZoneInfo("America/New_York") if k.every == "US" else IST
        n = missed(k.every, day, now.astimezone(tz).date())
        if n >= (1 if k.every in ("week", "month") else MISSED):
            what = {"day": "every day", "week": "every week", "month": "every month"}.get(k.every, "every trading day")
            return f"{k.label + ': h' if k.label else 'H'}asn't run since {day.day} {day:%b %Y}; it should run {what}."
    return None


# ---------- the rows ----------
def _own(x: Loop) -> bool:
    return bool(x.name)


def shown(m) -> list[Loop]:
    """The entries whose row is made here."""
    return [x for x in LOOPS if _own(x) and (not x.needs or getattr(m, x.needs, None) is not None)]


def prefetch_keys() -> list[str]:
    return [f"jobstatus:{x.rows[0]}" for x in LOOPS if _own(x)] + [k.key for x in LOOPS for k in x.marks if k.key]


def row(x: Loop, m) -> dict:
    """One job's row; a status that can't be read is said on the job's own row."""
    try:
        return _built(x, m)
    except Exception as e:
        from .admin_jobs import _row
        print("job watch: no status for", x.rows[0], type(e).__name__, str(e)[:160])
        return _row(x.rows[0], x.name, x.schedule, None, error=f"Couldn't read its status: {str(e)[:120]}")


def _built(x: Loop, m) -> dict:
    from .admin_jobs import _row
    id = x.rows[0]
    st = dict(x.status(m) or {}) if x.status else {}
    p = job_status.passes(key_of(x))
    if not x.status and p.get("ok_at"):
        st["last_run"] = _iso(p["ok_at"])
    st = job_status.kept(id, st)
    last = st.get("last_run")
    if not last:
        days = [d for d in (mark_day(k.key) for k in x.marks if k.key) if d]
        last = max(days).isoformat() if days else None
    err = st.get("last_error")
    log = [str(s) for s in (x.say(st, m) if x.say else []) if s]
    if err and int(p.get("fails") or 0) and err == p.get("error"):
        log.insert(0, f"The last pass failed: {err}. The next one tries again by itself.")       # one pass alone is not a problem (FAILS)
        err = None
    if x.on and not x.on(m):
        return _row(id, x.name, "Off", last, None, log, [], note="Off." + (f" {x.note}" if x.note else ""))
    run = [{"label": "Run now", "path": f"/admin/jobs/run?id={id}"}] if x.again else []
    return _row(id, x.name, x.schedule, last, err, log, run, note=x.note)


def watch(rows: list[dict], m, now: datetime | None = None) -> list[dict]:
    """Every row with what its loop and its day marks say: a loop that stopped, or work not done, is a Problem of the job's own row."""
    by_row: dict[str, Loop] = {}
    for x in LOOPS:
        by_row.setdefault(x.rows[0], x)
    out = []
    for r in rows:
        x = by_row.get(r["id"])
        if x is None:
            out.append(r)
            continue
        try:
            why = loop_problem(x, m)
            late = None if why or r.get("error") or r.get("running") or r.get("schedule") == "Off" or job_status.settling() else overdue(x, r.get("last_run"), now)
        except Exception as e:                      # one unreadable mark never hides the row
            print("job watch:", r["id"], str(e)[:120])
            why = late = None
        if why or late:
            stopped = bool(why and x.thread and not why.startswith("Its last"))
            again = [{"label": "Start it again", "path": f"/admin/jobs/run?id={r['id']}"}] if stopped and can_restart(x.start) else []
            r = {**r, "state": "bad", "error": why or late, "loop": x.start if stopped else None, "run": again or r.get("run") or []}
        out.append(r)
    for name in unlisted():
        s = _starts[name]
        from .admin_jobs import _row
        out.append(_row(f"unlisted-{name}", name, "Not listed in job_watch.LOOPS", _iso(s["at"]), f"It couldn't start: {s['error']}" if s.get("error") else None))
    return out


# ---------- running one again ----------
def can_restart(start: str | None) -> bool:
    """Whether starting the loop again helps: it ended or never started. One that is alive but stands still can only be ended with the server."""
    s = _starts.get(start or "")
    x = entry(start or "")
    return bool(s and x and s.get("fn") and (s.get("error") or not any(t.name == x.thread for t in threading.enumerate())))


def restart(start: str) -> dict:
    """Start a job's loop again after it ended (or its start raised)."""
    if not can_restart(start):
        raise RuntimeError("Its loop is still there but stands still; only a restart of the server ends it.")
    m = _m()
    m._start(start, _starts[start]["fn"])
    if _starts[start].get("error"):
        raise RuntimeError(f"It couldn't start: {_starts[start]['error']}")
    return {"started": True, "job": start}


def again(id: str) -> dict:
    """One more pass of a job now (or its loop started again when that is what stopped)."""
    m = _m()
    x = next((x for x in LOOPS if x.rows[0] == id and (not x.needs or getattr(m, x.needs, None) is not None)), None)
    if x is None:
        raise LookupError(id)
    if x.thread and can_restart(x.start):
        return restart(x.start)
    if x.again is None:
        return {"started": False, "job": id, "message": "It runs by itself; there is nothing to start."}
    threading.Thread(target=lambda: job_status.one_pass(key_of(x), lambda: x.again(m), None, f"{id} (run now)"), daemon=True, name=f"again-{id}").start()
    return {"started": True, "job": id}


router = APIRouter(tags=["admin"])


@router.post("/admin/jobs/run")
def admin_jobs_run(id: str, _=Depends(admin.leader_admin)):
    """Run one job's pass now, or start its loop again when it has ended."""
    try:
        return again(id)
    except LookupError:
        raise HTTPException(404, {"code": "no_job", "message": f"No job called {id[:40]}."})
    except RuntimeError as e:
        raise HTTPException(409, {"code": "not_started", "message": str(e)})
