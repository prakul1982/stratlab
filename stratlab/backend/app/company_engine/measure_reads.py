"""depth210: the reads a company's own industry page asks for, once and on demand (the owner's MARUTI deck: a page of "not stored yet" while the
company files its units sold every month and its cost lines every quarter).

Before this, a company's measures were read only by jobs of other pages: its monthly and quarterly updates when it is on the business updates'
lists (biz_updates' evening job), its investor presentation when a theme that counts it was opened (intel/kpi_collect's idle turn, 20 reads a
day). A company in neither waited for good. Now the click on its deck, or on its page's own deck view, asks:
1. its business updates: the exchange's list of its filings, and its newest unread monthly or quarterly updates read (biz_updates.read_new: at
   most READ_AT_ONCE filings, an AI read each, within that module's own cap of reads a day); a company that files none costs no AI read;
2. its latest results presentation, asked for its lens family's measures (kpi_collect.read_now: one AI read);
3. a bank's CASA in the quarters before, from its earlier presentations (kpi_collect.read_earlier: by the documents' own tables first, an AI read
   only of one whose tables say nothing; four documents a click, eight quarters in all, each document once).
Every AI read is the app's own (ai_providers), so its cost is held back against the month's cap before it is sent and counted after (ai_spend);
at the cap nothing more is asked (kpi_collect.ai_left, `within_cap`): what tables and filings give is still read.
The results filings in XBRL, which the worked-out measures come from, are the click's "filings" read (reads.py; no AI).

So a company costs at most UPDATES + 1 AI reads the first time (5), then one a new presentation and one a new update; all on the cheap bulk
model the jobs use. Bounded as the deck's other reads are: one company at a time (reads.READS_AT_ONCE for a deck's click, one worker for the
pages'), counted against the same day's budget of companies (COMPANY_READS_PER_DAY, reads._spend), remembered for AGAIN (in memory; what was
read is kept in the store and is never read twice), no thread while nothing waits. 
R211: a US company's measures come from its filed lines in the SEC's company facts (figures/us_lines: one document, no AI) and from its latest
earnings release (intel/us_release: its tables and sentences by rule; one AI read, within the collector's own click cap, only of a core measure
neither gave). The opened company is read first; after everything else its deck asks, at most PEERS of its own family's companies are read by rule
alone (no AI), so its measures can stand beside a family median.
Never raises into a click."""
from __future__ import annotations

import os
import threading
import time
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone

AGAIN = 6 * 3600.0               # a company looked at is not looked at again for this long
UPDATES_DAYS = 7                 # its filings looked through for updates this recently (by the evening job or a click) are not looked through again
UPDATES = 4                      # updates read a time (biz_updates.READ_AT_ONCE)
MAX_QUEUE = 20
KEPT = 500
PEERS = 4                        # R211: companies of a US company's family read for its medians, a click or a page's open

_lock = threading.Lock()
_q: list[tuple[str, str]] = []
_worker = {"on": False}
_tried: dict[tuple[str, str], float] = {}
_landed: dict[tuple[str, str], float] = {}


def _updates_due(sym: str, now: datetime) -> bool:
    from .. import biz_updates as B
    if not B.SYMBOL.match(sym) or not B._wire.get("feed"):
        return False
    c = B.checked(sym)
    try:
        at = datetime.fromisoformat(str((c or {}).get("at") or ""))
    except ValueError:
        return True
    return now - at > timedelta(days=UPDATES_DAYS)


def on() -> bool:
    """Whether a page or a click asks for reads at all (MEASURE_READS=0 turns it off: the tests, or an owner who wants none)."""
    return os.environ.get("MEASURE_READS", "1").strip() != "0"


def due(r: str, sym: str, now: datetime | None = None) -> bool:
    """Whether the company's industry measures have a source not read for it (the store only, never a read). Never raises."""
    if r not in ("IN", "US"):
        return False
    now = now or datetime.now(timezone.utc)
    if now.timestamp() - _tried.get((r, sym), 0.0) < AGAIN:
        return False
    try:
        if r == "US":
            from ..intel import us_release
            from .figures import us_lines
            return us_lines.due(sym, now) or us_release.due(sym, now=now)
        from ..intel import kpi_collect
        return kpi_collect.wants(sym, now=now) or _updates_due(sym, now) or kpi_collect.wants_earlier(sym)
    except Exception as e:
        print("company measures: not checked:", r, sym, type(e).__name__, str(e)[:120])
        return False


def _family(r: str, sym: str) -> tuple[str, bool]:
    """(the company's lens family as its deck places it, with its other reported businesses' (figures/parts.asked_family), whether it has no
    stored segment split), from its stored inputs."""
    from . import family as F
    from . import inputs as I
    from .figures import parts
    inp = I.collect(r, sym)
    return parts.asked_family(inp, F.pick(inp).family), not (F.segments_of(inp) or (inp.get("kpi_collect") or {}).get("segments"))


def _read_updates(sym: str, now: datetime) -> dict:
    """The company's updates filed and not read yet, newest first (biz_updates' own reader and checks)."""
    from .. import ai_providers as AI
    from .. import biz_updates as B
    from .. import memguard
    from ..intel import kpi_collect
    items = B.feed_items(B._wire["feed"](), sym)
    ups = B.updates(items)
    if B.candidates(items) and not kpi_collect.ai_left():      # the app's monthly AI cap is reached: nothing is asked, the updates wait
        return {"found": len(ups), "read": 0, "waits": "the month's AI cap is reached"}
    B.mark_checked(sym, len(ups), now, max((u["at"] for u in ups), default=None))
    if not B.candidates(items):
        return {"found": 0, "read": 0}
    with memguard.heavy("company measures: updates"), AI.bulk():
        got = B.read_new(sym, items, B._wire["docs"](), B._wire["ai"]() if B._wire["ai"] else None, limit=UPDATES)
    return {"found": len(ups), **got}


def within_cap():
    """The AI these reads may ask: the paid key's models only, whose every request is held back against the app's monthly cap (ai_spend.reserve). At
    the cap a read stops; it never goes on to the free models that people's own questions fall back on. (With no such key set, as asked.)"""
    from .. import ai_providers as AI
    return AI.only("anthropic") if AI.configured("anthropic") else nullcontext()


def gained(out: dict) -> bool:
    """Whether an Indian company's read brought anything a build made before it does not hold."""
    u, p, e = out.get("updates"), out.get("presentation"), out.get("earlier")
    return bool(isinstance(e, dict) and e.get("added")) or bool(isinstance(u, dict) and u.get("read")) or bool(isinstance(p, dict) and p.get("outcome") in ("read", "rows", "series"))


def gained_us(out: dict) -> bool:
    """The same of a US company's: its lines read, or a release not read before (one looked for and found the same brings nothing)."""
    lines, rel = out.get("filed lines"), out.get("release")
    lines = lines.get("results", lines) if isinstance(lines, dict) else None          # reads.read_filings, or us_lines.refresh itself
    return isinstance(lines, dict) and bool(lines.get("kept")) or isinstance(rel, dict) and rel.get("outcome") == "read"


def run(r: str, sym: str, now: datetime | None = None, family=None) -> dict:
    """One company's measures read now (see the module's note): {"updates": ..., "presentation": ...}. Each part's failure is said and leaves the
    other's read; raises nothing."""
    from ..intel import kpi_collect
    now = now or datetime.now(timezone.utc)
    with _lock:
        _tried[(r, sym)] = now.timestamp()
        while len(_tried) > KEPT:
            _tried.pop(next(iter(_tried)))
    out: dict = {}
    if r == "US":
        got = read_us(sym, now, family=family)
        if gained_us(got):
            with _lock:
                _landed[(r, sym)] = time.time()
        print("company measures:", r, sym, str(got)[:300])
        return got
    try:
        with within_cap():
            out["updates"] = _read_updates(sym, now) if _updates_due(sym, now) else "looked through lately"
    except Exception as e:
        out["updates"] = f"not read: {type(e).__name__}: {str(e)[:100]}"
    try:
        fam, seg = (family or _family)(r, sym)
        with within_cap():
            out["presentation"] = kpi_collect.read_now(sym, fam, segments=seg, now=now) if kpi_collect.wants(sym, fam, now) else "read already"
    except Exception as e:
        out["presentation"] = f"not read: {type(e).__name__}: {str(e)[:100]}"
    try:
        if kpi_collect.wants_earlier(sym):
            from .. import memguard
            with memguard.heavy("company measures: earlier presentations"), within_cap():
                out["earlier"] = kpi_collect.read_earlier(sym, (kpi_collect.stored(sym) or {}).get("family") or "", now)
    except Exception as e:
        out["earlier"] = f"not read: {type(e).__name__}: {str(e)[:100]}"
    if not gained(out):                      # nothing new: a build made before is still the fullest
        print("company measures:", r, sym, str(out)[:300])
        return out
    with _lock:
        _landed[(r, sym)] = time.time()
        while len(_landed) > KEPT:
            _landed.pop(next(iter(_landed)))
    print("company measures:", r, sym, str(out)[:300])
    return out


def read_us(sym: str, now: datetime, ai: bool = True, family=None) -> dict:
    """R211: a US company's filed lines (when a week old) and its latest earnings release; each part's failure is said and leaves the other's."""
    from ..intel import us_release
    from . import reads
    from .figures import us_lines
    out: dict = {}
    try:
        if us_lines.due(sym, now):
            # the opened company's read is noted as the click's own; a peer's is its lines alone
            out["filed lines"] = reads.read_filings("US", sym, now=now) if ai else us_lines.refresh(sym, now=now)
    except Exception as e:
        out["filed lines"] = f"not read: {type(e).__name__}: {str(e)[:100]}"
    try:
        fam, place = (family, None) if isinstance(family, str) else ((family or _family)("US", sym)[0].split("+")[0], _placer(sym))
        if us_release.due(sym, fam, now):
            with within_cap() if ai else nullcontext():
                out["release"] = us_release.run(sym, fam, now=now, ai=ai, place=place)
    except Exception as e:
        out["release"] = f"not read: {type(e).__name__}: {str(e)[:100]}"
    return out


def _placer(sym: str):
    """words -> (the company's family with those words of its own beside the stored ones, whether they leave it open): a SEC industry of many kinds
    ("business services, not elsewhere classified") is told apart by what the company says of itself in its release (us_release.run)."""
    from . import family as F
    from . import inputs as I
    from . import us_family
    inp = I.collect("US", sym)

    def place(words: str) -> tuple[str, bool]:
        own = {**inp, "kpi_collect": {**(inp.get("kpi_collect") or {}), "about": words}}
        return F.pick(own).family, us_family.undecided(F.industry_path(own), us_family.words_of(own))
    return place


def peers_due(sym: str, now: datetime | None = None) -> list[tuple[str, str]]:
    """R211: [(company, family)] of the first PEERS companies of a US company's own family whose measures are not read (the store only), then
    those that may be of it and have said nothing of themselves yet (family "")."""
    from ..intel import us_release
    from . import family as F
    from . import inputs as I
    from . import us_family
    from .figures import us_lines
    from .figures.sector import MAX_MEDIAN_PEERS
    from .model import peers as P
    now = now or datetime.now(timezone.utc)
    inp = I.collect("US", sym)
    fam = F.pick(inp).family
    if not fam:
        return []
    facts = P.production_peer_facts("US")
    members = P.peer_set(inp, fam, fam in F.LENDER_FAMILIES, facts)[0].members

    def may_be(s: str) -> bool:                   # its industry's name covers this family too, and nothing it says of itself is stored yet
        path = [str(x) for x in (facts(s) or {}).get("industry") or [] if x]
        line = us_family.line_of(path)
        return us_family.undecided(path, P.us_words("US", s)) and fam in (line[0].get("or") or [])
    same = [(m.symbol, fam) for m in members if m.family == fam][:MAX_MEDIAN_PEERS]
    unsaid = [(m.symbol, "") for m in members if m.family != fam and us_release.stored(m.symbol) is None and may_be(m.symbol)]
    return [(s, f) for s, f in same + unsaid if us_lines.due(s, now) or us_release.stored(s) is None][:PEERS]


def read_peers(sym: str, now: datetime | None = None) -> dict:
    """R211: those companies read, one after another, by rule alone: {"read": [...]}. Raises nothing."""
    now = now or datetime.now(timezone.utc)
    done = []
    try:
        for s, fam in peers_due(sym, now):
            got = read_us(s, now, ai=False, family=fam or None)
            done += [s] if gained_us(got) else []
    except Exception as e:
        print("company measures: peers not read:", sym, type(e).__name__, str(e)[:120])
    if done:
        with _lock:
            _landed[("US", sym)] = time.time()
        print("company measures: peers of US", sym, "read:", ", ".join(done))
    return {"read": done}


def runners(r: str, sym: str) -> dict:
    """The deck's click: {"measures": callable} when the company's measures have a source not read (reads.py runs it), else {}; R211: with a US
    company's, {"peer_measures": ...}, its family's companies' after every other read."""
    if not on() or not due(r, sym):
        return {}
    return {"measures": lambda: run(r, sym), **({"peer_measures": lambda: read_peers(sym)} if r == "US" else {})}


def want(r: str, sym: str) -> bool:
    """A page's open: the company's measures queued to be read once on the worker, within the decks' budget of companies a day. Whether it was
    queued. Never raises."""
    from . import reads
    try:
        if not on() or reads.running(r, sym) or not due(r, sym):
            return False
        with _lock:
            if (r, sym) in _q or len(_q) >= MAX_QUEUE:
                return False
        with reads._lock:
            if not reads._spend(r, sym, time.time(), None):
                return False
        with _lock:
            _q.append((r, sym))
            if _worker["on"]:
                return True
            _worker["on"] = True
        threading.Thread(target=_work, name="company-measures", daemon=True).start()
        return True
    except Exception as e:
        print("company measures: not queued:", r, sym, type(e).__name__, str(e)[:120])
        return False


def _work() -> None:
    from . import reads
    while True:
        with _lock:
            if not _q:
                _worker["on"] = False
                return
            r, sym = _q.pop(0)
        try:
            with reads._sem:                    # one company's reads at a time in the process, a deck's or a page's
                run(r, sym)
                if r == "US":
                    read_peers(sym)
        except Exception as e:
            print("company measures: not read:", r, sym, type(e).__name__, str(e)[:120])


def landed_at(r: str, sym: str) -> float:
    """When the company's measures were last read (0 when never in this process): a build made before it is not the fullest page."""
    return _landed.get((r, sym), 0.0)


def forget() -> None:
    """Tests: the in-memory state cleared."""
    with _lock:
        _q.clear()
        _tried.clear()
        _landed.clear()
        _worker["on"] = False
