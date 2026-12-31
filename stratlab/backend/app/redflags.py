"""Red-flag filings across every company, and US holders above 5%, kept from a daily read so a page never waits on a
source.

India: each evening the exchange's announcements for the whole market are read, one call a day, and the red and
amber ones (the same fixed keyword rules as a company's own page: fund raises, pledges, auditor and director
resignations, defaults, regulator action, rating downgrades) are stored with the company's symbol and name.
US: each evening the SEC filing list of every S&P 500 company is read and its Form 8-K items that match fixed rules
are stored: 1.03 bankruptcy, 3.01 delisting or listing-rule notice, 4.01 change of auditor, 4.02 earlier financial
statements not to be relied on, 5.02 director or officer change. The same read also keeps each company's Schedule
13D and 13G filings (us_holders).

Stored by month (redflags:<region>:<YYYY-MM>) with a state row per region (redflags:state:<region>), so a page reads
only the months it asks for. Facts as filed: the label is the rule that matched, the subject is the filing's own
wording, and the link opens the filing. Nothing here says what a company or its shares will do."""
import bisect
import json
import re
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import db, deals, universes, us_holders  # noqa: F401  (deals first: it is imported back while the newsletter job loads)
from .intel import filings
from .intel.net import SourceError, TTLCache
from .newsletter import job as news_job

KEY = "redflags:"                     # redflags:<region>:<YYYY-MM> = {"items": [...]}
HOLD_KEY = "redflags:13dg:"           # redflags:13dg:US:<YYYY-MM> = {"items": [...]}
STATE_KEY = "redflags:state:"         # redflags:state:<region> = {"through", "at", "companies", "problems", ...}
REGIONS = ("IN", "US")
RUN_AT = {"IN": ("Asia/Kolkata", "21:00"), "US": ("America/New_York", "19:30")}     # after most filings of the day
FIRST_DAYS = {"IN": 45, "US": 90}     # how far back the first run reads
OVERLAP = 2                           # days read again each run (late filings, corrected rows)
KEEP_DAYS = 400                       # the stored months a query can reach
MARK_ROWS, MARK_REST, MONTH_REST = 40, 0.03, 1.0       # reclassify_stored: rows read at once (about 20 ms), and the rests after them and after a month
_rest = time.sleep
REBUILD_DAYS = 90                     # read again when the rules change: the page's default range
PAGE = 25
MAX_PAGE = 100
FILE_PAGE = 500                          # the page's file of the whole list is read this many at a time
GIVE_UP = 8                           # this many failed calls in a row: the source is down, the run stops and keeps the old
# holder covers read per run, newest first (the rest wait for the next run): 40 left 2,451 of 2,793 filings unread, so
# hardly any could be found by holder (DF-018); at the SEC's pace (PAUSE) 400 take under two minutes
COVER_READS = 400
PAUSE = 0.25                          # seconds between the SEC's documents

# the 8-K items worth a flag: item -> (id, label, severity)
US_ITEMS = {
    "1.03": ("8k_1_03", "Bankruptcy or receivership (Item 1.03)", "red"),
    "3.01": ("8k_3_01", "Delisting or listing-rule notice (Item 3.01)", "red"),
    "4.01": ("8k_4_01", "Change of auditor (Item 4.01)", "red"),
    "4.02": ("8k_4_02", "Past statements not reliable (Item 4.02)", "red"),        # SEC: non-reliance on previously issued financial statements
    "5.02": ("8k_5_02", "Director or officer change (Item 5.02)", "amber"),
}
US_WORDS = {
    "1.03": "Bankruptcy or Receivership", "3.01": "Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard",
    "4.01": "Changes in Registrant's Certifying Accountant",
    "4.02": "Non-Reliance on Previously Issued Financial Statements or a Related Audit Report",
    "5.02": "Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain Officers",
}
_lock = threading.Lock()
_mem = TTLCache(max_items=60)
KEEP = 600                              # seconds a month's rows are kept: only the evening's read changes them, and it drops its own months here


class Read(dict):
    """A stored row already read under today's rules, so nothing reads it again (reread). Reading one takes half a millisecond: a page of
    90 days did it for every row on every open, 3 to 5 seconds before the first answer (30 Dec 2026)."""
    __slots__ = ()


class Months:
    """Items kept one document per month under `prefix`+region+":"+month, merged by id."""

    def __init__(self, prefix: str):
        self.prefix = prefix

    def key(self, region: str, month: str) -> str:
        return f"{self.prefix}{region}:{month}"

    def ruled(self, region: str) -> bool:
        """Whether its rows are labelled by the rules of filings.py (India's red flags): its months say which version they were read under."""
        return self.prefix == KEY and region == "IN"

    def save(self, region: str, month: str, rows: list[dict]) -> None:
        k = self.key(region, month)
        doc = {"items": rows, **({"rules": filings.RULES_VERSION} if self.ruled(region) and all(type(i) is Read for i in rows) else {})}
        db.set_setting(k, json.dumps(doc, separators=(",", ":")))
        _mem.set(k, None, 0)

    def load(self, region: str, month: str) -> list[dict]:
        k = self.key(region, month)
        hit = _mem.get(k)
        if hit is not None:
            return hit
        try:
            raw, keep = db.json_value(db.get_setting(k), {}), KEEP
        except Exception:
            raw, keep = {}, 60                 # a read that failed is tried again within the minute
        items = [i for i in raw.get("items") or [] if isinstance(i, dict) and i.get("id") and i.get("at")]
        if self.ruled(region):                 # a month kept under other rules is read under today's once here, until the evening's job keeps it so
            items = [Read(i) for i in items] if raw.get("rules") == filings.RULES_VERSION else todays(items)
        _mem.set(k, items, keep)
        return items

    def add(self, region: str, items: list[dict], replace: bool = False) -> int:
        """Merge items into their months; a new id is added, a known id is kept as stored unless `replace`. Returns
        how many ids were new."""
        by_month: dict[str, list[dict]] = {}
        for i in items:
            by_month.setdefault(i["at"][:7], []).append(i)
        new = 0
        with _lock:
            for month, rows in by_month.items():
                have = {i["id"]: i for i in self.load(region, month)}
                for r in rows:
                    if r["id"] not in have:
                        new += 1
                    if replace or r["id"] not in have:
                        have[r["id"]] = r
                self.save(region, month, sorted(have.values(), key=lambda x: (x["at"], x["id"]), reverse=True))
        return new

    def replace_day(self, region: str, day: str, items: list[dict]) -> int:
        """A day's rows read again under new rules: that day's stored rows give way to `items`. Returns how many."""
        month = day[:7]
        with _lock:
            kept = [i for i in self.load(region, month) if i["at"][:10] != day]
            rows = kept + [i for i in items if i["at"][:10] == day]
            self.save(region, month, sorted(rows, key=lambda x: (x["at"], x["id"]), reverse=True))
        return len(items)

    def between(self, region: str, frm: date, to: date) -> list[dict]:
        months = [f"{y}-{mo:02d}" for y in range(frm.year, to.year + 1) for mo in range(1, 13) if (frm.year, frm.month) <= (y, mo) <= (to.year, to.month)]
        # the months not in memory in one call: one trip each made the filings page's first open 3 to 5 seconds (30 Dec 2026)
        db.prefetch_settings([self.key(region, m) for m in months if _mem.get(self.key(region, m)) is None])
        return [i for m in months for i in self.load(region, m) if frm.isoformat() <= i["at"][:10] <= to.isoformat()]


flags, holds = Months(KEY), Months(HOLD_KEY)


def warm(today: date | None = None) -> None:
    """The months the filings page opens on (the last 90 days), read once after a restart, so the first person doesn't wait for them."""
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    with db.reading():
        for region in ("IN", "US"):
            flags.between(region, today - timedelta(days=90), today)


def forget():
    _mem.clear()


# ---------- the state of each region's run ----------
def state(region: str) -> dict:
    try:
        raw = db.json_value(db.get_setting(STATE_KEY + region), {})
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def _set_state(region: str, **kw):
    s = state(region)
    s.update(kw)
    db.set_setting(STATE_KEY + region, json.dumps(s))


def _now() -> str:
    return datetime.now(ZoneInfo("UTC")).isoformat(timespec="seconds")


# ---------- reading ----------
def us_items(subs: dict, symbol: str, company: str | None, since: date) -> list[dict]:
    """The 8-K items of one company's filing list that match US_ITEMS, one row per matching item per filing:
    {id, symbol, company, at, category, label, severity, subject, url}."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    forms, dates, accs, docs = (rec.get(k) or [] for k in ("form", "filingDate", "accessionNumber", "primaryDocument"))
    its = rec.get("items") or [""] * len(forms)
    cik = int((subs or {}).get("cik") or 0)
    out = []
    for form, at, acc, doc, raw in zip(forms, dates, accs, docs, its):
        if form not in ("8-K", "8-K/A") or not at or at < since.isoformat() or not acc:
            continue
        have = [x.strip() for x in str(raw or "").split(",")]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}" if doc else None
        for item in have:
            if item in US_ITEMS:
                cid, label, sev = US_ITEMS[item]
                out.append({"id": f"{symbol}|{acc}|{item}", "symbol": symbol, "company": company, "at": at, "category": cid,
                            "label": label, "severity": sev, "subject": f"Form {form}, Item {item}: {US_WORDS[item]}", "url": url})
    return out


class Runner:
    """Reads one region's sources and stores what they say. `feeds()` gives {"in": the exchange feed, "sec": the SEC client}."""

    def __init__(self, feeds, sleep=time.sleep, pause: float = PAUSE):
        self.feeds, self.sleep, self.pause = feeds, sleep, pause
        self.lock = threading.Lock()
        self.running: str | None = None

    def run(self, region: str, today: date | None = None) -> dict:
        if not self.lock.acquire(blocking=False):
            return {"ok": False, "error": "A red-flag read is already going."}
        try:
            self.running = region
            return self.run_india(today) if region == "IN" else self.run_us(today)
        finally:
            self.running = None
            self.lock.release()

    def run_india(self, today: date | None = None) -> dict:
        feed = self.feeds()["in"]
        today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
        st = state("IN")
        # rules changed since the list was stored: the page's default 90 days are read again, each day's rows replaced.
        # A read cut short (the exchange busy) carries on from the day it reached, not from the start (R7O-003)
        rebuild = bool(st.get("through")) and st.get("rules") != filings.RULES_VERSION
        try:
            start = date.fromisoformat(st["through"]) - timedelta(days=OVERLAP)
        except (KeyError, ValueError, TypeError):
            start = today - timedelta(days=FIRST_DAYS["IN"])
        if rebuild:
            resume = st.get("rebuild_at") if st.get("rebuild_rules") == filings.RULES_VERSION else None
            try:
                start = date.fromisoformat(resume) if resume else min(start, today - timedelta(days=REBUILD_DAYS))
            except ValueError:
                start = min(start, today - timedelta(days=REBUILD_DAYS))
        start = max(start, today - timedelta(days=KEEP_DAYS))
        day, through, new, got, fails, last_error = start, st.get("through"), 0, 0, 0, None
        while day <= today:
            try:                                        # weekends too: board outcomes are filed on them
                items = feed.market_flags(day)
            except SourceError as e:
                fails, last_error = fails + 1, str(e)[:160]
                if fails >= GIVE_UP or getattr(e, "busy", False):
                    break
                day += timedelta(days=1)
                continue
            fails = 0
            if rebuild:
                flags.replace_day("IN", day.isoformat(), todays(items))
            else:
                new += flags.add("IN", todays(items), replace=True)       # a row read again keeps today's label and summary
            got += 1
            through = day.isoformat()
            if self.pause:
                self.sleep(self.pause)
            day += timedelta(days=1)
        if not got:
            _set_state("IN", last_error=last_error or "no day could be read", failed_at=_now())
            raise RuntimeError(f"The exchange's announcements couldn't be read ({last_error or 'no data'}).")
        done = {"rules": filings.RULES_VERSION} if not rebuild or day > today else \
            {"rebuild_at": day.isoformat(), "rebuild_rules": filings.RULES_VERSION}
        _set_state("IN", through=through, at=_now(), last_error=last_error, days_read=got, new=new, **done)
        try:                                            # the same lists' call and meeting notices: the earnings-call calendar
            from . import concalls
            concalls.after_india(feed, today, sleep=self.sleep if self.pause else None)
        except Exception as e:
            print("earnings calls:", str(e)[:160])
        return {"ok": True, "region": "IN", "through": through, "days": got, "new": new, "error": last_error}

    def run_us(self, today: date | None = None) -> dict:
        sec = self.feeds()["sec"]
        today = today or datetime.now(ZoneInfo("America/New_York")).date()
        st = state("US")
        first = not st.get("through")
        since = today - timedelta(days=FIRST_DAYS["US"] if first else (today - date.fromisoformat(st["through"])).days + OVERLAP + 1)
        names, ciks = universes.sp500_names(), universes.sp500_ciks()
        found, held, read, fails, last_error = [], [], 0, 0, None
        for sym in sorted(ciks):
            try:
                subs = sec.submissions(ciks[sym], fresh=True)
            except SourceError as e:
                fails, last_error = fails + 1, f"{sym}: {str(e)[:120]}"
                if fails >= GIVE_UP and not read:
                    raise RuntimeError(f"The SEC isn't answering ({last_error}).") from None
                if getattr(e, "busy", False) and fails >= GIVE_UP:
                    break
                continue
            fails = 0
            read += 1
            found += us_items(subs, sym, names.get(sym), since)
            held += us_holders.items_from_subs(subs, sym, names.get(sym), today)
        if not read:
            raise RuntimeError(f"No company's filing list could be read ({last_error or 'no data'}).")
        new = flags.add("US", found)
        # holders: keep what is already read, add the new filings, then read some covers
        stored = {i["id"]: i for i in holds.between("US", today - timedelta(days=us_holders.LOOKBACK_DAYS + 31), today)}
        fresh = [h if h["id"] not in stored else stored[h["id"]] for h in held]
        done, failed = us_holders.read_pending(fresh, lambda url: sec.document(url), COVER_READS)
        holds.add("US", fresh, replace=True)
        _set_state("US", through=today.isoformat(), at=_now(), last_error=last_error, companies=read, new=new,
                   holders=len(fresh), covers_read=len(done), covers_failed=failed)
        return {"ok": True, "region": "US", "through": today.isoformat(), "companies": read, "new": new, "covers_read": len(done),
                "error": last_error}

    def read_covers(self, today: date | None = None, limit: int = COVER_READS) -> int:
        """Read more holder covers (the SEC's documents) without re-reading the filing lists."""
        sec = self.feeds()["sec"]
        today = today or datetime.now(ZoneInfo("America/New_York")).date()
        items = holds.between("US", today - timedelta(days=us_holders.LOOKBACK_DAYS + 31), today)
        done, _ = us_holders.read_pending(items, lambda url: sec.document(url), limit)
        if done:
            holds.add("US", done, replace=True)
        return len(done)


# ---------- the daily job ----------
class Job(news_job.Job):
    """After each region's evening RUN_AT on its trading days, the read of that region, marked done in the database
    (newsjob:redflags-<region>) only once it has stored its rows; a failed run is tried again half an hour later. A
    region with nothing stored yet is read at the first chance, any day."""

    def __init__(self, runner: Runner):
        super().__init__()
        self.runner = runner
        self.retry: dict[str, float] = {}

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="redflags").start()

    def _loop(self):
        # the stored list under today's rules at once, with no source read (R7O-003: a deploy's new rules waited for the
        # evening's run, so the page kept the old labels); then the day's read, after startup traffic
        try:
            reclassify_stored("IN")
        except Exception as e:
            self.status["last_error"] = f"IN: reclassify: {str(e)[:160]}"
        time.sleep(900)                 # after startup traffic and the other morning jobs
        super()._loop()

    def tick(self, now: datetime) -> int:
        ran = 0
        for region in REGIONS:
            name = f"redflags-{region}"
            if time.time() < self.retry.get(name, 0):
                continue
            tz, at = RUN_AT[region]
            day = self.due(name, now, tz, at, region=region)
            st = state(region)
            # the rules changed since the list was read (a deploy): read it again now, not at the evening's run (R7O-003)
            stale = region == "IN" and bool(st.get("through")) and "rules" in st and st["rules"] != filings.RULES_VERSION
            if not day and not stale and (self.last.get(f"{name}-filled") or st.get("through")):
                continue
            if stale and not day:
                self.retry[name] = time.time() + 1800        # a rebuild cut short carries on in half an hour, never sooner
            try:
                out = self.runner.run(region)
            except Exception as e:
                self.retry[name] = time.time() + 1800
                self.status["last_error"] = f"{region}: {str(e)[:200]}"
                continue
            if not out.get("ok"):
                continue
            if day:
                self.mark(name, day)
            self.last[f"{name}-filled"] = "1"
            ran += 1
            self.status.update(last_run=now.isoformat(), last_error=None)
        return ran


# ---------- what the pages show ----------
def types(region: str) -> list[dict]:
    """The flag types a region's list can hold: [{id, label, severity}] (the filter's choices)."""
    if region == "US":
        return [{"id": v[0], "label": v[1].split(" (")[0], "severity": v[2]} for v in US_ITEMS.values()]
    return [{"id": cid, "label": label, "severity": sev} for cid, label, sev, _ in filings.RULES if sev != "info"] + \
        [{"id": cid, "label": filings.LABEL[cid], "severity": sev} for cid, sev in filings.EXTRA_FLAGS]


def current(region: str, rows: list[dict]) -> list[dict]:
    """Stored rows as today's rules read them: every row is classified again, from its subject and the summary kept
    with it (a row stored without one, from its subject alone), and left out when it is now routine; a filing the
    exchange listed more than once shows once (R7O-003: rows kept without a summary kept their old labels, so
    ICICIBANK's depositories certificate still read "Debt raise" after the rules changed)."""
    if region != "IN":
        return rows
    return filings.one_per_filing(todays(rows))


def todays(rows: list[dict]) -> list[dict]:
    """Rows as today's rules read them, the routine ones left out; a row already read so passes as it is."""
    return [i if type(i) is Read else Read(x) for i in rows if type(i) is Read or (x := reread(i))]


def reread(i: dict) -> dict | None:
    """One stored row under today's rules, or None when it is now routine. With its summary it is classified again in
    full. Without one (rows kept before summaries were): a subject today's rules read as a flag takes that label; a
    subject they read as routine (a depositories certificate, a merger, another company's insolvency) or one that names
    nothing ("Updates", "General Updates") goes; a subject no rule reads keeps its stored label."""
    subject = i.get("subject") or ""
    if "text" in i:
        cid, sev = filings.classify(subject, i.get("text") or "")
        return None if sev == "info" else {**i, "category": cid, "label": filings.LABEL[cid], "severity": sev}
    if i.get("category") == "insolvency":
        # an insolvency label needs the filing's own words to say so, and a row kept without its summary has only its
        # subject and its file's name: "Shareholders meeting" with "Outcome_NCLT_Meeting.pdf" is a tribunal-convened
        # meeting, not a case against the company (R8O-003: 12 rows still labelled so after the rules changed)
        cid, sev = filings.classify(subject, filings.file_words(i.get("url")))
        return {**i, "category": cid, "label": filings.LABEL[cid], "severity": sev} if cid == "insolvency" else None
    cid, sev = filings.classify(subject, "")
    if sev != "info":
        return {**i, "category": cid, "label": filings.LABEL[cid], "severity": sev}
    if cid != "other" or filings.ROUTINE_SUBJECT.search(subject) or filings.GENERIC_SUBJECT.match(subject):
        return None
    return i


def reclassify_stored(region: str = "IN", today: date | None = None) -> int:
    """Every stored month of a region's list rewritten under today's rules, with no source read: a row that is now
    routine goes, the rest carry today's label, and the month says which rules read it, so no page reads its rows again.
    Done once per rules version (state "classified" and "marked"), as the process starts, so that the first person to open Filings doesn't
    wait for it: one month at a time, a slice of rows at a time with a rest between (a row is half a millisecond of the processor, and a page
    asked for meanwhile goes first); one that is cut short goes on from the months not marked yet. Returns how many rows changed or went."""
    if region != "IN":
        return 0
    st = state(region)
    if st.get("classified") == st.get("marked") == filings.RULES_VERSION:
        return 0
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    changed, m = 0, date(today.year, today.month, 1)
    first = today - timedelta(days=KEEP_DAYS)
    while m >= date(first.year, first.month, 1):
        month = m.strftime("%Y-%m")
        with _lock:
            raw = db.json_value(db.get_setting(flags.key(region, month)), {})
            rows = [i for i in raw.get("items") or [] if isinstance(i, dict) and i.get("id") and i.get("at")]
            todo = bool(rows) and raw.get("rules") != filings.RULES_VERSION
            if todo:
                now = []
                for k in range(0, len(rows), MARK_ROWS):
                    now += [reread(i) for i in rows[k:k + MARK_ROWS]]
                    _rest(MARK_REST)
                changed += sum(x is None or (x.get("category"), x.get("severity")) != (i.get("category"), i.get("severity")) for i, x in zip(rows, now))
                flags.save(region, month, [Read(x) for x in now if x])
        if todo:
            _rest(MONTH_REST)
        m = date(m.year - (m.month == 1), (m.month - 2) % 12 + 1, 1)
    _set_state(region, classified=filings.RULES_VERSION, marked=filings.RULES_VERSION, classified_at=_now(), classified_changed=changed)
    return changed


def _day(v, default: date) -> date:
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return default


def listing(region: str, flag: str = "", frm: str | None = None, to: str | None = None, page: int = 1, size: int = PAGE,
            q: str = "", symbols: set[str] | None = None, today: date | None = None, sev: str = "", ctx=None, sizes=(), sector: str = "",
            by: str = "", step: str = "", most: int = MAX_PAGE) -> dict:
    """Flagged filings of every company (or of `symbols`), newest first, one page at a time. `flag` is a type id
    (several, comma-separated), `frm` and `to` an inclusive date range (default: the last 90 days), `q` part of a
    symbol or company name. The counts by type are for the same dates, companies and search, whichever flag is picked.
    web246: `sev` keeps the red flags or the ones worth a closer look; `ctx` (results.Context) puts each company's sector and market value on its
    row, gives the size and sector choices with their counts, and lets `sizes` and `sector` narrow the list; `by` (GRID_BY) adds the picture:
    how many of each kind (sector, size, company) were filed in each week, day or month (`step`)."""
    today = today or (datetime.now(ZoneInfo("Asia/Kolkata" if region == "IN" else "America/New_York")).date())
    to_d = min(_day(to, today), today)
    frm_d = max(_day(frm, to_d - timedelta(days=90)), today - timedelta(days=KEEP_DAYS))
    if frm_d > to_d:
        frm_d = to_d
    q = "".join(ch for ch in (q or "").upper() if ch.isalnum() or ch in "&-. ").strip()[:30]
    ids = {x for x in (flag or "").split(",") if x}
    rows = [i for i in current(region, flags.between(region, frm_d, to_d))
            if (symbols is None or i["symbol"] in symbols) and (not q or q in i["symbol"] or q in str(i.get("company") or "").upper())]
    facets = None
    if ctx:
        facts = {s: ctx.facts(s) for s in {i["symbol"] for i in rows}}
        facets = ctx.facets([{"symbol": i["symbol"], **facts[i["symbol"]]} for i in rows])          # before a size or a sector is chosen, so a choice never empties the others
        rows = [{**i, **{k: facts[i["symbol"]][k] for k in ("cap", "band", "sector")}} for i in rows if ctx.passes(facts[i["symbol"]], sizes, sector)]
    counts: dict[str, int] = {}
    for i in rows:
        counts[i["category"]] = counts.get(i["category"], 0) + 1
    shown = [i for i in rows if (not ids or i["category"] in ids) and (sev not in ("red", "amber") or i["severity"] == sev)]
    shown.sort(key=lambda i: (i["at"], i["symbol"], i["id"]), reverse=True)
    size = max(1, min(int(size or PAGE), most))
    pages = max(1, -(-len(shown) // size))
    page = max(1, min(int(page or 1), pages))
    st = state(region)
    return {"region": region, "items": shown[(page - 1) * size:page * size], "total": len(shown), "page": page, "pages": pages,
            "size": size, "from": frm_d.isoformat(), "to": to_d.isoformat(), "flag": ",".join(sorted(ids)),
            "companies": len({i["symbol"] for i in shown}),
            "types": [{**t, "count": counts.get(t["id"], 0)} for t in types(region)],
            "as_of": st.get("through"), "updated_at": st.get("at"),
            "covers": universes.sp500_doc()["name"] if region == "US" else "NSE-listed companies",
            "holds_from": (today - timedelta(days=KEEP_DAYS)).isoformat(), "facets": facets and {k: facets[k] for k in ("sizes", "sectors")},
            "grid": grid(region, shown, frm_d, to_d, by, step) if by in GRID_BY else None}


GRID_BY = ("kind", "sector", "size", "company")
GRID_ROWS = 40                           # the most rows a picture draws: past it the rest are one row
GRID_COLS = {"day": 62, "week": 60}      # the most columns of a step; a longer period takes the next one


def periods(frm: date, to: date, step: str = "") -> tuple[str, list[tuple[date, date]]]:
    """The picture's columns, oldest first, each (first day, last day). Weeks are counted back from the last day, so the newest is a whole one and
    any two can be compared; the first may be short. Without a step: days up to three weeks, weeks up to about seven months, then months."""
    n = (to - frm).days + 1
    step = step if step in ("day", "week", "month") else "day" if n <= 21 else "week" if n <= 215 else "month"
    step = "week" if step == "day" and n > GRID_COLS["day"] else step
    step = "month" if step == "week" and n > 7 * GRID_COLS["week"] else step
    out: list[tuple[date, date]] = []
    end = to
    while end >= frm:
        start = end if step == "day" else end - timedelta(days=6) if step == "week" else end.replace(day=1)
        out.append((max(start, frm), end))
        end = start - timedelta(days=1)
    return step, out[::-1]


def grid(region: str, rows: list[dict], frm: date, to: date, by: str, step: str = "") -> dict:
    """How many flagged filings each row had in each period: {step, cols: [{from, to, count, companies, red}], rows: [{id, label, severity, count,
    companies, red, cells: [[filings, companies, red], ...]}]}, a row for each kind, sector, size or company that has any."""
    step, spans = periods(frm, to, step)
    starts = [a.isoformat() for a, _ in spans]
    label = {t["id"]: (t["label"], t["severity"]) for t in types(region)}

    def of(i: dict) -> tuple[str, str]:
        if by == "kind":
            return i["category"], label.get(i["category"], (i["label"],))[0]
        if by == "company":
            return i["symbol"], str(i.get("company") or i["symbol"])
        v = i.get("sector" if by == "sector" else "band")
        return (v, v) if v else ("", "Not known")

    names: dict[str, str] = {}
    got: dict[str, list[dict]] = {}
    for i in rows:
        k, name = of(i)
        names.setdefault(k, name)
        got.setdefault(k, []).append(i)
    order = sorted(got, key=lambda k: (-len(got[k]), names[k]))
    if len(order) > GRID_ROWS:
        rest = order[GRID_ROWS - 1:]
        got["*"], names["*"] = [i for k in rest for i in got[k]], f"{len(rest)} others"
        order = order[:GRID_ROWS - 1] + ["*"]

    def tally(some: list[dict]) -> dict:
        return {"count": len(some), "companies": len({i["symbol"] for i in some}), "red": sum(1 for i in some if i["severity"] == "red")}

    def split(some: list[dict]) -> list[list[dict]]:
        out: list[list[dict]] = [[] for _ in spans]
        for i in some:
            out[max(0, bisect.bisect_right(starts, i["at"][:10]) - 1)].append(i)
        return out

    return {"step": step, "by": by, "cols": [{"from": a.isoformat(), "to": b.isoformat(), **tally(c)} for (a, b), c in zip(spans, split(rows))],
            "rows": [{"id": k, "label": names[k], "severity": label[k][1] if by == "kind" and k in label else None, **tally(got[k]),
                      "cells": [list(tally(c).values()) for c in split(got[k])]} for k in order]}


def stored_rows(symbols: list[str], today: date | None = None, days: int = filings.WINDOW_DAYS) -> dict[str, dict]:
    """The watchlist view's row for each of `symbols` from the evening's stored read of every company's filings (DE-032):
    {symbol: {"symbol", "summary", "flags", "stored": True}}, for a company whose own list didn't answer just now, so
    its red flags still show (counted from the flagged filings alone: the stored read keeps no routine ones). A company
    with nothing flagged is there too, with zero counts, when the stored read covers the window."""
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    st = state("IN")
    if not st.get("through") or not symbols:
        return {}
    want = {s.upper() for s in symbols}
    rows = [i for i in current("IN", flags.between("IN", today - timedelta(days=days), today)) if i["symbol"] in want]
    rows.sort(key=lambda i: (i["at"], i["id"]), reverse=True)
    out = {}
    for sym in sorted(want):
        mine = [i for i in rows if i["symbol"] == sym]
        counts: dict[str, int] = {}
        for i in mine:
            counts[i["category"]] = counts.get(i["category"], 0) + 1
        raise_ = [i for i in mine if i["category"] in filings.FUND_RAISE]
        out[sym] = {"symbol": sym, "stored": True, "as_of": st.get("through"), "flags": [{**i, "text": i.get("text") or ""} for i in mine[:5]],
                    "summary": {"days": days, "total": None, "red": sum(1 for i in mine if i["severity"] == "red"),
                                "amber": sum(1 for i in mine if i["severity"] == "amber"), "fund_raise": bool(raise_),
                                "fund_raise_last": raise_[0]["at"] if raise_ else None,
                                "flags": [{"category": c, "label": filings.LABEL[c], "count": n} for c, n in sorted(counts.items(), key=lambda kv: -kv[1])]}}
    return out


def holder_matches(query: str, name: str | None) -> bool:
    """Every word typed starts a word of the holder's name ("vang" finds The Vanguard Group; "black rock" doesn't)."""
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    want = re.findall(r"[a-z0-9]+", (query or "").lower())
    return bool(want and words) and all(any(w.startswith(t) for w in words) for t in want)


def holders_listing(symbol: str = "", form: str = "", page: int = 1, size: int = PAGE, today: date | None = None, holder: str = "", picture: bool = False) -> dict:
    """13D and 13G filings: one company's (by ticker), or every S&P 500 company's, newest first by the day filed
    (whether its cover is read or not). `form` is 13D or 13G; `holder` part of the holder's name, matched on the filings
    whose cover has been read (DF-018: "Vanguard" could only be looked up as a company, and found American Vanguard).
    web246: `picture` adds every one of them in short, for the page to draw month by month and by holder: the companies and the holders named
    once, and a line a filing, [filed, 13D or 13G, holder's place (-1: not read), company's place, 1, share of the class]."""
    today = today or datetime.now(ZoneInfo("America/New_York")).date()
    sym = "".join(ch for ch in (symbol or "").upper() if ch.isalnum() or ch in "-.")[:12].replace(".", "-")
    holder = " ".join(str(holder or "").split())[:60]
    rows = holds.between("US", today - timedelta(days=us_holders.LOOKBACK_DAYS), today)
    rows = [i for i in rows if (not sym or i["symbol"] == sym) and (form not in ("13D", "13G") or i["kind"] == form)
            and not us_holders.about_itself(i)]
    unread = sum(1 for i in rows if not i.get("read"))
    newest = max((i["at"] for i in rows), default=None)
    if holder:
        rows = [i for i in rows if holder_matches(holder, i.get("holder"))]
    rows.sort(key=lambda i: (i["at"], i["symbol"], i["id"]), reverse=True)
    size = max(1, min(int(size or PAGE), MAX_PAGE))
    pages = max(1, -(-len(rows) // size))
    page = max(1, min(int(page or 1), pages))
    st = state("US")
    return {"region": "US", "symbol": sym, "items": rows[(page - 1) * size:page * size], "total": len(rows), "page": page, "pages": pages,
            "size": size, "as_of": st.get("through"), "updated_at": st.get("at"), "form": form if form in ("13D", "13G") else "",
            # with a holder searched, the filings still unread in the same companies and forms (they can't be matched yet)
            "holder": holder, "unread": unread,
            # the newest filing stored, beside the day the lists were read through: a day with no filing about an S&P 500
            # company leaves it older than that (DF-018: "21 Oct" against "read through 23 Oct")
            "newest": newest, "covers": universes.sp500_doc()["name"], **({"picture": _in_short(rows)} if picture else {})}


def _in_short(rows: list[dict]) -> dict:
    companies: dict[str, int] = {}
    names: list[list[str]] = []
    holders: dict[str, int] = {}
    docs = []
    for i in rows:
        if i["symbol"] not in companies:
            companies[i["symbol"]] = len(names)
            names.append([i["symbol"], i.get("company") or i["symbol"]])
        who = i.get("holder")
        docs.append([str(i["at"])[:10], i["kind"], holders.setdefault(who, len(holders)) if who else -1, companies[i["symbol"]], 1, i.get("pct")])
    return {"companies": names, "sectors": list(holders), "docs": sorted(docs, key=lambda x: x[0]), "places": len(docs)}
