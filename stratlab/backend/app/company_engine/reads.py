"""One click (company plan 6.3): the reads a company's deck needs, started by the click itself, never by a button the reader has to press.

When the company's business read (deepdive.read: the business, its capex plans and measures) or its management report card
(report_card.read: the promises from its calls) is missing, or older than its latest results document, the deck's click starts them in the
background:
- one company at a time in the process (READS_AT_ONCE), each read after the other, on a daemon thread (never on the request's thread);
- within a shared daily budget, COMPANY_READS_PER_DAY companies a day (default 60), counted per company and not per user; the reads are
  stored for everyone (the deep dive shows them too);
- counted as part of the deck (its one `decks_per_month` mark), never as the reader's AI reads (plan 13.3);
- a company whose reads ran within READ_AGAIN is not read again (a failed read is said on the method page and tried again later).

The click waits a few seconds (serve.CLICK_WAIT) and then answers 202 while the reads run; the build waits for them up to READ_WAIT_MAX
seconds and then builds with what it has. A deck built without a read drops the pages that need it and names them on its method page
("not read yet"); the next click after they land gets the fuller deck (its inputs changed, so its model key did).

The read functions themselves (`runners`: kind -> a no-argument callable that reads and stores) come from the caller (main.py, which holds
the document readers and the AI clients); this module only decides, bounds and records. State is in memory and bounded (JOBS_KEPT).

rm199 (the sweep: 41 decks lost their peers page, and three companies with nothing stored drew a 1-page deck): two more reads, of stored
company pages, by the same rules (`page_runners`):
- "page": the company's own page (its reported figures) when none is stored, read first, so a company with nothing stored is built from
  its page once it lands, or said plainly to have no figures stored (serve.not_stored);
- "peers": the pages of the deck's peer set (the stored index's peers, at most PEER_PAGES of them, model/peers.MAX_PEERS) that are not
  stored, one at a time, each kept where every company page is kept (stock_pages, its own bounds and per-minute builds); a busy minute
  stops the round and the rest are read on a later click.

depth210: "measures", the industry's own measures' sources not read for the company (measure_reads.py: its updates filed with the exchange and
its latest results presentation), and "filings" again when an earlier reader read them (results_xbrl.READER: the cost lines and balances the
worked-out measures come from), both before the report card."""
from __future__ import annotations

import collections
import os
import threading
import time
from datetime import datetime, timezone

# R211: its own industry's measures before its documents (a long read), so the page a reader opened the deck for is there with the first build
KINDS = ("page", "filings", "measures", "documents", "card", "peers", "peer_measures")
READS_PER_DAY = 60
READ_WAIT_MAX = 90.0
READ_AGAIN = 6 * 3600.0
READS_AT_ONCE = 1
JOBS_KEPT = 200
PEER_PAGES = 15                  # peers whose pages one click reads at most (model/peers.MAX_PEERS: the peers a deck lists)
BUSY_TRIES = 3                   # a page read that finds the minute's page builds used up waits BUSY_PAUSE and tries again, this many times
BUSY_PAUSE = 20.0
RUNNING_MAX = 600.0              # seconds a running read still counts as running for a company with nothing stored (serve.inputs_empty)
WORDS = {"page": "the company's own page (its reported figures)",
         "peers": "the peers' own pages (their figures, for the peers page)",
         "documents": "the company's documents (its business, capex plans and measures)",
         "card": "the promises from its calls (the management report card)",
         "measures": "its industry's own measures (its latest results release or presentation and its updates)",
         "peer_measures": "its industry's measures of companies like it (for the family's medians)",
         "filings": "its shareholding and results filings (the promoter pledge, related parties, exceptional items)"}

_lock = threading.Lock()
_sem = threading.BoundedSemaphore(READS_AT_ONCE)
_jobs: "collections.OrderedDict[tuple, dict]" = collections.OrderedDict()
_budget: dict = {"day": "", "companies": set()}


def per_day(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(0, int(env.get("COMPANY_READS_PER_DAY") or READS_PER_DAY))
    except ValueError:
        return READS_PER_DAY


def _key(r: str, sym: str) -> str:
    return f"US:{sym}" if r == "US" else sym


def missing(r: str, sym: str, docs: list[dict] | None) -> list[str]:
    """The reads the deck would want and has not got current: "documents" (no business read, or one older than the latest results
    document) and "card" (no report card, or an older one; only when a call transcript or earnings release is listed). Never raises."""
    out = []
    try:
        from .. import deepdive, report_card
        k = _key(r, sym)
        docs = list(docs or [])
        if (docs or r == "US") and not deepdive.current(deepdive.stored(k), docs):
            out.append("documents")
        kind = "earnings_release" if r == "US" else "transcript"
        if any(d.get("kind") == kind for d in docs) and not deepdive.current(report_card.stored(k), docs):
            out.append("card")
    except Exception as e:
        print("company engine reads: not checked:", type(e).__name__, str(e)[:120])
    return out


def filings_missing(r: str, sym: str, now: datetime | None = None) -> bool:
    """cdeck3b (builder A's request): whether an Indian company's shareholding and results filings (figures/filings_upkeep: the pledge,
    the results in XBRL with their related-party lines) were not looked at within its EVERY_DAYS, so the click reads them now instead of
    waiting for the idle turn. Never raises (False when it cannot tell)."""
    if r == "US":                               # depth210: its filed lines out of the SEC's company facts (figures/us_lines)
        from .figures import us_lines
        try:
            from .figures import us_owners
            return us_lines.due(sym, now) or us_owners.due(sym, now) or closes_missing(r, sym, now)
        except Exception as e:
            print("company engine reads: filed lines not checked:", type(e).__name__, str(e)[:120])
            return False
    if r != "IN":
        return False
    try:
        from .figures import filings_upkeep as FU
        now = now or datetime.now(timezone.utc)
        return not FU._recent((FU._load().get("looked") or {}).get(f"IN:{sym}"), now) or old_filings(r, sym) or closes_missing(r, sym, now)
    except Exception as e:
        print("company engine reads: filings not checked:", type(e).__name__, str(e)[:120])
        return False


def closes_missing(r: str, sym: str, now: datetime | None = None) -> bool:
    """R211: whether a company's month-end closes were never filled and are too few for its multiple over time (figures/upkeep)."""
    from .figures import kept, upkeep
    now = now or datetime.now(timezone.utc)
    st, label, piece = upkeep._load(), f"{r}:{sym}", kept.stored(kept.CLOSES_KIND, r, sym) or {}
    return not upkeep.settled(st, label, piece) and not upkeep.waiting(st, label, now) and len(piece.get("rows") or []) < upkeep.WANT_MONTHS


def old_filings(r: str, sym: str) -> bool:
    """depth210: whether the company's newest stored results filing was read by an earlier reader (results_xbrl.READER), so the click reads it
    again now and not when its week is up. False when none is stored (the week's own rule decides)."""
    from .figures import results_xbrl as RX
    docs = [d for d in ((RX.stored(r, sym) or {}).get("docs") or {}).values() if isinstance(d, dict)]
    newest = max(docs, key=lambda d: str(d.get("end") or ""), default=None)
    return newest is not None and all(int(d.get("reader") or 0) < RX.READER for d in docs if d.get("end") == newest.get("end"))


def read_filings(r: str, sym: str, fill=None, now: datetime | None = None) -> dict:
    """One click's read of the company's filings (figures/filings_upkeep.fill, the idle turn's own read), noted as looked at so the idle
    turn does not read them again within the week. Runs on the reads' thread, within the reads' daily budget."""
    from .figures import filings_upkeep as FU
    now = now or datetime.now(timezone.utc)
    got = (fill or FU.fill)(r, sym, None, now)
    try:
        st = FU._load()
        looked = dict(st.get("looked") or {})
        looked[f"{r}:{sym}"] = now.isoformat(timespec="minutes")
        st["looked"] = dict(sorted(looked.items(), key=lambda kv: kv[1])[-FU.LOOKED_MAX:])
        label = f"{r}:{sym}"
        st["left"] = ([x for x in st.get("left") or [] if x != label] + ([label] if got.get("left") else []))[-FU.LOOKED_MAX:]
        FU._save(st)
    except Exception as e:
        print("company engine reads: filings not noted:", type(e).__name__, str(e)[:120])
    return got


def _stored_page(r: str, sym: str) -> dict | None:
    from ..intel import routes
    got = routes.public_facts(r, sym) if callable(routes.public_facts) else None
    return got if isinstance(got, dict) and got else None


def page_missing(r: str, sym: str) -> bool:
    """rm199: whether the company's own page is not stored (the store only). False when the store cannot be read."""
    try:
        return _stored_page(r, sym) is None
    except Exception as e:
        print("company engine reads: page not looked at:", type(e).__name__, str(e)[:120])
        return False


def peers_missing(r: str, sym: str, limit: int = PEER_PAGES) -> list[str]:
    """rm199: the deck's peers (the stored index's, in its order, at most `limit`) whose pages are not stored. [] when none is missing or
    the peers cannot be read."""
    try:
        from . import inputs as I
        got = I.peers(r, sym) or {}
        syms = [str(m.get("symbol")) for m in got.get("members") or [] if m.get("symbol") and m.get("symbol") != sym][:limit]
        return [s for s in syms if _stored_page(r, s) is None]
    except Exception as e:
        print("company engine reads: peers not looked at:", type(e).__name__, str(e)[:120])
        return []


def read_page(r: str, sym: str, build=None, tries: int = BUSY_TRIES, pause: float = BUSY_PAUSE, sleep=time.sleep) -> bool:
    """One stored company page read (routes.build_page: stored where every company page is, within the pages' per-minute builds); True
    when a page is stored after it. A busy minute is waited out `tries` times; then stock_pages.Busy is raised."""
    from .. import stock_pages
    from ..intel import routes
    for k in range(max(1, tries)):
        try:
            (build or routes.build_page)(r, sym)
            break
        except stock_pages.Busy:
            if k + 1 >= max(1, tries):
                raise
            sleep(pause)
    return _stored_page(r, sym) is not None


def read_peer_pages(r: str, sym: str, peers: list[str] | None = None, build=None, sleep=time.sleep) -> dict:
    """rm199: the missing peers' pages, one at a time (this runs on the reads' one thread; the list is read when the round starts, after
    the company's own page); a minute still busy after its waits ends the round (the rest are read on a later click).
    {"read": [...], "left": [...]}."""
    from .. import stock_pages
    todo = list(peers if peers is not None else peers_missing(r, sym))
    done = []
    for i, p in enumerate(todo):
        try:
            if read_page(r, p, build, sleep=sleep):
                done.append(p)
        except stock_pages.Busy:
            return {"read": done, "left": todo[i:]}
        except Exception as e:                  # one peer's page that can't be read: the others still are
            print(f"company engine reads: {r} {p} peer page not read: {type(e).__name__}: {str(e)[:120]}")
    return {"read": done, "left": []}


def page_runners(r: str, sym: str) -> dict:
    """rm199: the page reads the click adds to its other reads: "page" (the company's own page, when none is stored) and "peers" (the
    peers' pages not stored). Empty when nothing is missing. Never raises."""
    out = {}
    if page_missing(r, sym):
        out["page"] = lambda: read_page(r, sym)
        out["peers"] = lambda: read_peer_pages(r, sym)            # the peers are known once the company's own page is in
    elif peers_missing(r, sym):
        out["peers"] = lambda: read_peer_pages(r, sym)
    return out


def own_page(r: str, sym: str) -> dict:
    """The company's own page read (its reported figures, no AI) when none is stored, for every click on its deck, its page, its Excel model or a
    comparison (ov r43: only the deck's click asked for it, so an Excel model made from the statements alone said its price wasn't stored beside
    the company page's own answer at that price)."""
    return {"page": lambda: read_page(r, sym)} if page_missing(r, sym) else {}


def _today(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


def _spend(r: str, sym: str, now: float, env: dict | None) -> bool:
    """Count the company against today's budget (once a day a company); False when the budget is spent."""
    day = _today(now)
    if _budget["day"] != day:
        _budget["day"], _budget["companies"] = day, set()
    k = f"{r}:{sym}"
    if k in _budget["companies"]:
        return True
    if len(_budget["companies"]) >= per_day(env):
        return False
    _budget["companies"].add(k)
    return True


def start(r: str, sym: str, runners: dict, now: float | None = None, env: dict | None = None, run: bool = True) -> str:
    """Start the company's missing reads (`runners`: kind -> callable) in the background; returns what was done: "started", "running",
    "none needed", "read recently" or "over the day's budget". Never raises."""
    now = time.time() if now is None else now
    todo = {k: fn for k, fn in (runners or {}).items() if k in KINDS and callable(fn)}
    if not todo:
        return "none needed"
    with _lock:
        j = _jobs.get((r, sym))
        if j and j["state"] == "running":
            return "running"
        before = j if j and now - j["started"] < READ_AGAIN else None
        if before:
            # ov r43: only what was asked for in that time (a page opened first reads the company's page alone; the deck's click after it still
            # reads its documents)
            todo = {k: fn for k, fn in todo.items() if k not in before["kinds"]}
            if not todo:
                return "read recently"
        if not _spend(r, sym, now, env):
            _note(r, sym, {"state": "skipped", "started": now, "finished": now, "kinds": [k for k in KINDS if k in todo], "done": [],
                           "problems": ["the day's budget of company reads is spent"]})
            return "over the day's budget"
        job = {"state": "running", "started": now, "finished": None, "kinds": [k for k in KINDS if k in todo], "done": [], "problems": []}
        if before:                             # what was read, or tried, a while ago stays on the company's list (`not_read`, the method page)
            job["kinds"], job["done"] = [k for k in KINDS if k in todo or k in before["kinds"]], list(before["done"])
        _note(r, sym, job)
    if run:
        threading.Thread(target=_run, args=(r, sym, todo, job), daemon=True, name="company-reads").start()
    return "started"


def _note(r: str, sym: str, job: dict) -> None:
    _jobs.pop((r, sym), None)
    _jobs[(r, sym)] = job
    while len(_jobs) > JOBS_KEPT:
        _jobs.popitem(last=False)


def _run(r: str, sym: str, todo: dict, job: dict) -> None:
    """The reads, one after another, one company at a time in the process. Never raises."""
    with _sem:
        for kind in KINDS:
            fn = todo.get(kind)
            if fn is None:
                continue
            try:
                fn()
                job["done"].append(kind)
            except Exception as e:
                job["problems"].append(f"{kind}: {type(e).__name__}")
                print(f"company engine reads: {r} {sym} {kind} not read: {type(e).__name__}: {str(e)[:140]}")
    with _lock:
        job["state"] = "done" if not job["problems"] else "failed" if not job["done"] else "partly"
        job["finished"] = time.time()


def pending(r: str, sym: str, now: float | None = None) -> bool:
    """Whether the company's reads are running and the build should still wait for them (READ_WAIT_MAX at most)."""
    now = time.time() if now is None else now
    j = _jobs.get((r, sym))
    return bool(j and j["state"] == "running" and now - j["started"] < READ_WAIT_MAX)


def running(r: str, sym: str, now: float | None = None) -> bool:
    """rm199: whether the company's reads are still running (RUNNING_MAX at most): a company with nothing stored waits for its page read
    however long it takes within that, before it is said to have no figures stored."""
    now = time.time() if now is None else now
    j = _jobs.get((r, sym))
    return bool(j and j["state"] == "running" and now - j["started"] < RUNNING_MAX)


def wait(r: str, sym: str, most: float = READ_WAIT_MAX, step: float = 0.5) -> bool:
    """Block (a background build's thread only) until the company's reads land or `most` seconds pass; True when none is pending."""
    end = time.time() + most
    while pending(r, sym) and time.time() < end:
        time.sleep(step)
    return not pending(r, sym)


def landed_at(r: str, sym: str) -> float:
    """When the company's latest reads finished (0 when none ran): a build made before it is not the fullest deck."""
    j = _jobs.get((r, sym))
    return float(j.get("finished") or 0.0) if j and j["state"] in ("done", "partly") else 0.0


def status(r: str, sym: str) -> dict | None:
    j = _jobs.get((r, sym))
    return {k: (list(v) if isinstance(v, list) else v) for k, v in j.items()} if j else None


def not_read(r: str, sym: str) -> list[str]:
    """The reads asked for and not landed (still running, failed or over the budget), in words for the method page."""
    j = _jobs.get((r, sym))
    if not j:
        return []
    return [WORDS[k] for k in j["kinds"] if k not in j["done"]]


def forget() -> None:
    """Tests: the in-memory state cleared."""
    with _lock:
        _jobs.clear()
        _budget.update(day="", companies=set())
