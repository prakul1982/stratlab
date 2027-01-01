"""Serving a company's deck (company plan 6.1-6.4; the theme engine's serve.py pattern). The route is unchanged
(`GET /research/deep/{symbol}/deck?format=pdf|pptx`, main.deep_dive_deck); it asks `served_mode` first (switch.py: "v2", the default, or
"last_good", the rollback) and:

- v2: the best graded version (`v2_file`): the click starts the company's build in the background (one build at a time in the process,
  in the memory guard's turn) and waits up to CLICK_WAIT seconds; still building, the route answers 202 {"preparing": true,
  "retry_after", "message"} and DeepDive.tsx asks again. Built, the better of the new build and the last good build (theme best.py with
  subject "company") is served: the engine's own laid-out document drawn by the theme engine's renderers (the pages the gates checked).
  Each click build is graded once on the company's switch row for Admin (switch.after_build). Files are kept in memory only
  (FILES_KEPT files, FILES_MAX_BYTES, FILES_TTL), never on disk.
- last_good: the last passing build only (store.good); no build is started and no read.

rm199 (the owner: "scrap the old one fully and let the new one take over everything"): under v2 today's deck is never served. Instead:
- a company with nothing stored to build from (no page facts and no statements: EMBASSY, LTIM and TATAMOTORS in the sweep, which drew a
  1-page deck) has its page read with the click's other reads (reads.py "page") and the route answers 202 while they run; when they gave
  nothing, a plain final answer, `Final` 404 "figures_not_stored";
- a build that crashed, or whose whole grade has a P0, is not served: the last passing build is (store.good, best.py); with none, `Final`
  503 "deck_not_ready", recorded on the company's switch row (served "none", urgent) where Admin lists the engine's problems;
- the peers' own pages are read with the click when they are not stored (reads.py "peers"), so the peers page is not lost;
- the "v1" and "shadow" modes are gone (switch.py), and with them the shadow builds behind today's deck and their grading against it
  (v1_grade.py); admin209 removed what was left of them for Admin (`queue_status`, `shadow_status`: always empty).

The model is built from the company's stored inputs only, never a live read (inputs.collect, model/build.build with its stored readers,
gates/company.report: builder A's), and the deck by docs/deck.py. Never raises into the route."""
from __future__ import annotations

import collections
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .. import engine_watch

SHADOW_AGAIN = 6 * 3600.0        # seconds a click's build stays fresh (a later click is served from it)
CLICK_WAIT = 8.0                 # seconds a v2 click waits for its build before answering 202
RETRY_AFTER = 10
LAST_KEPT = 200
FILES_KEPT = 6
FILES_MAX_BYTES = 24_000_000
FILES_TTL = 6 * 3600.0
MIME = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
SUBJECT = "company"
QUICK = 2.0                                                # a build done this soon is waited for even when an earlier page could be shown

_lock = threading.Lock()
_clicks: dict[tuple, dict] = {}                           # (region, symbol) -> {"state": "running" | "done" | "failed", "at", "built"}
_build_sem = threading.Semaphore(1)                       # one engine build at a time in the process
_files: "collections.OrderedDict[tuple, tuple[float, bytes]]" = collections.OrderedDict()
_last: "collections.OrderedDict[tuple, tuple]" = collections.OrderedDict()                         # (region, symbol, reader) -> its last page's key in _files


class NotReady(RuntimeError):
    """A part the engine needs is not in this build."""


@dataclass
class Final:
    """rm199: a final answer that is not a file: the HTTP status, a code and the reader's words (said as {"code", "message"}, as every
    other refusal is), never today's deck in its place."""
    status: int
    code: str
    message: str


def not_stored(name: str, sym: str) -> Final:
    """The company has no stored figures to build a deck from, and the click's reads gave none (404)."""
    who = name or sym
    return Final(404, "figures_not_stored", f"{who}'s figures aren't stored yet, so there is no deck for it yet.")


def others_years(r: str, sym: str) -> str:
    """Release 264 (HOS, KPLT): why a company has no deck when the years it filed are another business's (routes.anothers_years). Neither a new build nor the last
    good one is served then: both are of the business it was before."""
    from ..intel import routes
    return routes.anothers_years(r, sym)


def not_ready(name: str, sym: str) -> Final:
    """No build of the company passes its checks yet (503): Admin is told (the switch row's "serve", urgent)."""
    who = name or sym
    return Final(503, "deck_not_ready", f"{who}'s deck isn't ready: its newest build did not pass our checks and no earlier build has. "
                                        "We have been told and are looking at it. No download was used up.")


def inputs_empty(r: str, sym: str) -> bool:
    """rm199: whether the company has nothing stored a deck is built from: no stored page facts, no long piece and no long page held (the
    store only, never a read). False when the store cannot be read (the build then says what it has)."""
    from . import inputs as I
    try:
        return not (I.page_facts(r, sym) or I.long_piece(r, sym) or I.long_page(r, sym))
    except Exception as e:
        print("company engine: stored inputs not looked at:", r, sym, type(e).__name__, str(e)[:120])
        return False


@dataclass
class Built:
    model: Any
    report: Any
    model_key: str
    spec: Any = None
    flags: list = field(default_factory=list)


# ---------- the mode ----------
def served_mode(r: str, sym: str, env: dict | None = None) -> str:
    """The mode a company's download is served in (switch.resolve); the environment's alone when the stored choices cannot be read."""
    from . import switch
    try:
        return switch.served_mode(r, sym, env)
    except Exception as e:
        print("company engine: stored mode not read:", type(e).__name__, str(e)[:120])
        return switch.env_mode(r, sym, env)


# ---------- one build ----------
def model_key(model) -> str:
    """A model's key: the model stage's key over its stored inputs' hashes (the header's), so the same inputs at the same stage versions
    give the same key whenever they are built (a build's own time is not in it)."""
    from ..theme_engine import hashing
    from . import versions
    hs = sorted(str(v) for v in (model.header.input_hashes or {}).values())
    return versions.key("model", hs or [hashing.model_hash(model)])


def build(r: str, sym: str, store=None, built_at: str | None = None, inputs: dict | None = None, readers=None, baselines=None,
          holds: dict | None = None, extra: dict | None = None, kept_versions: list | None = None, annual=None) -> Built:
    """One engine build from what is stored (never a live read): the company's stored inputs (inputs.collect), the model
    (model/build.build with the stored readers), its checks of the filings (flags/rules.apply: the families' stored baselines and the owner's
    holds; held checks leave the model and are kept in `Built.flags` for the gate report and Admin), its K report (gates/company.report)
    and key, and the deck's DocSpec (its method page naming the reads the click started that have not landed: reads.not_read).
    A build given its own `readers` (a test's, a golden build's) reads no stored baselines or holds unless they are given too.
    cdeck4b: the card of what changed since the company's last published version (changes.py: the kept versions, `kept_versions` for a
    test's build; a build given its own readers and none reads none), so a company with an earlier version gets its page 21.
    cdeck5b: the company's annual report as read (flags/annual/extract.stored; `annual` for a test's build, an AnnualReport) is put on the
    model before its checks, so the v2 checks run on it; with none, the checks are v1's."""
    from datetime import datetime, timezone

    from . import inputs as I
    from .docs import deck
    from .flags import rules as FR
    from .gates import company as GC
    from .model import build as MB
    inp = inputs if inputs is not None else I.collect(r, sym)
    live = readers is None
    model = MB.build(inp, built_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     readers if readers is not None else MB.production_readers(r))
    if live:
        from .flags import holds as HO
        from .model import baselines as BL
        baselines = BL.stored(r) if baselines is None else baselines
        holds = HO.holds_for(r, sym) if holds is None else holds
    try:
        from .flags.annual import extract as AR
        rep = AR.stored(r, sym) if live and annual is None else annual
        model = AR.attach(model, rep)
    except Exception as e:                      # the annual report's read never fails a build: the checks are v1's without it
        print("company engine: annual report read not attached:", r, sym, type(e).__name__, str(e)[:160])
    try:
        applied = FR.apply(model, baselines, holds, extra)
    except Exception as e:                      # the checks never fail a build: the deck is drawn without them, and Admin says why
        print("company engine: checks of the filings not made:", r, sym, type(e).__name__, str(e)[:160])
        applied = FR.Applied(model, [], 0)
    model = applied.model
    from . import changes as CH
    try:
        kept = CH.versions(r, sym, store) if live and kept_versions is None else list(kept_versions or [])
        base = CH.base_key(model)
        model = CH.attach(model, CH.previous(kept, base), base)
    except Exception as e:                      # the card never fails a build: the deck is drawn without it
        print("company engine: what changed not made:", r, sym, type(e).__name__, str(e)[:160])
    from . import reads
    b = Built(model=model, report=GC.report(model, inp), model_key=model_key(model), spec=deck.build(model, unread=reads.not_read(r, sym)),
              flags=list(applied.held))
    if live:
        from .flags import holds as HO
        HO.note_held(r, sym, applied.held, b.model_key)
    return b


def keep(built: Built, store, r: str, sym: str) -> None:
    """Keep the model under its key, its report beside it, and move the company's publish pointer when its gates passed."""
    from ..theme_engine import best, hashing
    from ..theme_engine.contracts import to_json
    store.put_model(built.model_key, to_json(built.model), label=sym, region=r)
    if built.report is not None:
        store.put("gates", [built.model_key], to_json(built.report), label=sym, region=r)
        if getattr(built.report, "passed", False):
            store.publish(r, best._sid(sym, SUBJECT), built.model_key, hashing.model_hash(built.model), built.report.grade)
            from . import changes
            changes.note_published(r, sym, built, store)      # cdeck4b: the last versions kept, for the next deck's "what changed"


# ---------- v2: the best graded version, built on the click ----------
def preparing(name: str) -> dict:
    who = f"{name}'s" if name else "the company's"
    return {"preparing": True, "retry_after": RETRY_AFTER, "message": f"Preparing {who} deck: reading its filings."}


def _file_get(k: tuple) -> bytes | None:
    now = time.time()
    with _lock:
        got = _files.get(k)
        if not got:
            return None
        if now - got[0] > FILES_TTL:
            _files.pop(k, None)
            return None
        _files.move_to_end(k)
        return got[1]


def _file_put(k: tuple, body: bytes) -> None:
    if len(body) > FILES_MAX_BYTES:
        return
    with _lock:
        _files[k] = (time.time(), body)
        while len(_files) > FILES_KEPT or sum(len(v[1]) for v in _files.values()) > FILES_MAX_BYTES:
            _files.popitem(last=False)


def _last_page(r: str, sym: str, wide: str, store) -> tuple[float, bytes] | None:
    """Release 266 (INFY and HDFCBANK said "preparing" for minutes an hour after their page was made, each read that landed starting another build): the
    last page this reader's kind was given, (when it was made, the page): the process's own (one that still named a read under way included), else the
    one kept in the store by this same release."""
    from . import webkept
    with _lock:
        fk = _last.get((r, sym, wide))
        got = _files.get(fk) if fk else None
    if got and time.time() - got[0] <= FILES_TTL:
        return got
    return webkept.earlier(r, sym, wide, store)


def _page_put(fk: tuple, body: bytes) -> None:
    _file_put(fk, body)
    with _lock:
        _last[(fk[1], fk[2], fk[5])] = fk
        _last.move_to_end((fk[1], fk[2], fk[5]))
        while len(_last) > FILES_KEPT:
            _last.popitem(last=False)


def _click_build(r: str, sym: str, store, builder) -> None:
    from .. import memguard
    k = (r, sym)
    try:
        with memguard.heavy(f"company engine: deck build {r} {sym}", force_release=True):
            with _build_sem:
                began = time.time()
                b = (builder or build)(r, sym, store)
        keep(b, store, r, sym)
        _clicks[k] = {"state": "done", "at": time.time(), "began": began, "built": b}
    except Exception as e:
        engine_watch.crashed(SUBJECT, r, sym, sym, e)
        _clicks[k] = {"state": "failed", "at": time.time(), "built": None}


def _built_for_click(r: str, sym: str, store, builder, wait: float) -> Built | str | None:
    """The click's build: a Built when it is ready, "running" while it is under way (the route answers 202), None when it failed."""
    from . import measure_reads, reads
    from .figures import keep as keep_long
    k = (r, sym)
    landed = max(reads.landed_at(r, sym), measure_reads.landed_at(r, sym))
    with _lock:
        j = _clicks.get(k)
        fresh = (j is not None and j["state"] == "done" and time.time() - j["at"] < SHADOW_AGAIN and j["at"] >= landed
                 and j.get("began", j["at"]) >= keep_long.landed_at(r, sym))       # R218: statements stored since this build began
        if j is None or (j["state"] != "running" and not fresh and not (j["state"] == "failed" and time.time() - j["at"] < 60)):
            j = {"state": "running", "at": time.time(), "built": None}
            _clicks[k] = j
            t = threading.Thread(target=_click_build, args=(r, sym, store, builder), daemon=True, name="company-deck")
            t.start()
            started = t
        else:
            started = None
        while len(_clicks) > LAST_KEPT:
            _clicks.pop(next(iter(_clicks)))
    if started is not None and wait > 0:
        started.join(wait)
    j = _clicks.get(k) or {}
    if j.get("state") == "running":
        return "running"
    return j.get("built")


def document_json(model) -> dict:
    from ..theme_engine.contracts import to_json
    from .docs import deck
    return to_json(deck.build(model))


def draw(model, spec_json: dict, fmt: str, title: str, notice: dict | None = None, held: list | None = None, say=None) -> bytes:
    """The engine's file: the document laid out as the gates lay it out (theme files.pages_of), with the known-issues line and page when
    the version has a P0, drawn by the theme engine's renderers into memory. ov252 (one door): the pages are checked as they will be drawn, a faulty
    one left out and said on them (`say` told); engine_door.Refused when the deck can't be cleared."""
    from .. import engine_door as D
    from ..theme_engine import files
    from .gates import run as GR
    pages, _spec, left = D.drawn(SUBJECT, {SUBJECT: spec_json}, lambda sp, gone: files.pages_of(sp, D.said(notice, gone, SUBJECT)),
                                 lambda sp: GR.docs(model, sp, held=held).findings)
    if left and say:
        say(left)
    return D.checked(files.draw(pages, fmt, title))


def _left_out(r: str, sym: str, name: str, part: str, left: list[dict]) -> None:
    from .. import engine_door as D
    from ..theme_engine.contracts import Finding
    D.tell(SUBJECT, r, sym, name or sym, [Finding(code="Z0", severity="P0", subject=f"{SUBJECT}:{x['id']}", message=f"“{x['title']}”: {x['why']}"[:400])
                                          for x in left], part, left=True)


def title_of(name: str, sym: str) -> str:
    return f"{name} ({sym}): company deck"


def start_reads(r: str, sym: str, runners: dict) -> str:
    """One click (plan 6.3): start the reads the company's deck is missing (reads.start). Never raises."""
    from . import reads
    try:
        return reads.start(r, sym, runners)
    except Exception as e:
        print("company engine: reads not started:", type(e).__name__, str(e)[:120])
        return "not started"


def wide(audience: str) -> bool:
    """Whether a reader of `audience` gets page 13 (what the price assumes) or pages 19-20 (what most investors miss) in the file."""
    from .docs.sections import assumes
    from .docs.sections import flags as flags_page
    return assumes.allowed(audience) or flags_page.allowed(audience)


def _reads_first(r: str, sym: str, runners: dict | None, wait: float) -> bool:
    """One click (plan 6.3): start the company's missing reads and wait up to `wait` seconds for them; True while they still run (the
    route answers 202 and the reader's page asks again; the build waits for them, READ_WAIT_MAX at most)."""
    from . import reads
    if runners:
        reads.start(r, sym, runners)
    if not reads.pending(r, sym):
        return False
    end = time.time() + max(0.0, wait)
    while reads.pending(r, sym) and time.time() < end:
        time.sleep(0.2)
    return reads.pending(r, sym)


def _grade_click(r: str, sym: str, b: Built, store, name: str = "") -> None:
    """Each new click build recorded once on the company's switch row (its grade, streak and recent builds), for Admin. Never raises."""
    from . import switch
    try:
        j = _clicks.get((r, sym)) or {}
        if j.get("built") is not b or j.get("graded"):
            return
        j["graded"] = True
        switch.after_build(r, sym, b, store, name=name)
    except Exception as e:
        print("company engine: click build not graded:", type(e).__name__, str(e)[:120])


@dataclass
class Picked:
    """The version a v2 click serves: the click's build (None when it crashed and the last good build serves), the model chosen (the new
    build's or the last good one's), its candidate summary and the known-issues notice."""
    built: Any
    model: Any
    chosen: dict
    served: str
    note: Any


def not_served(r: str, sym: str, name: str, why: str, cands: list | None = None, new: dict | None = None, mode: str = "v2") -> None:
    """rm199: no version served (no build passes, or a build or a file crashed): recorded on the company's switch row as served "none",
    urgent, with why and the new build's P0 count, so Admin's engine problems list it (switch.known_issues_list). Never raises."""
    from ..theme_engine import best
    try:
        pick = {"served": None, "urgent": True, "legacy": False, "why": why}
        best.record(r, sym, best.decision(list(cands or []), pick, "none", mode, False, new), name or sym, SUBJECT)
    except Exception as e:
        print("company engine: not-served not recorded:", type(e).__name__, str(e)[:120])


def _want_history(r: str, sym: str) -> None:
    """rel203: a click on a lender's or insurer's deck or page queues its earlier quarters once (sector_metrics.want_history), whether the
    file is built now or served as kept: R201 queued them only while the deck's inputs were read, so a kept deck never asked. Never raises."""
    try:
        from ..intel import sector_metrics
        sector_metrics.want_history(r, sym, sector_metrics.stored(r, sym))
    except Exception:
        pass


def _want_measures(r: str, sym: str) -> None:
    """depth210: a company whose industry measures have a source not read for it has it read once, on demand (measure_reads.want: one company
    at a time, within the decks' daily budget); the page is served as it is meanwhile, and built again once the read lands. Never raises."""
    try:
        from . import measure_reads
        measure_reads.want(r, sym)
    except Exception as e:
        print("company engine: measures not asked for:", type(e).__name__, str(e)[:120])


def _line_said(r: str, sym: str, name: str, b) -> None:
    """Admin's list of the companies whose new deck says nothing of what they do (engine_watch.line_said). Never raises."""
    try:
        if isinstance(b.spec, dict) and b.spec.get("sections"):
            engine_watch.line_said(r, sym, name, any(x.get("key") in ("about", "summary") for s in b.spec["sections"] for bl in s.get("blocks") or []
                                                     for x in bl.get("rows") or []))
    except Exception as e:
        print("company engine: no line not noted:", type(e).__name__, str(e)[:120])


def _pick(r: str, sym: str, name: str, store, builder, wait: float, runners: dict | None, last_good: bool = False):
    """The best graded version for a click (shared by the file and the web page): the 202 body while the reads or the build run, Final
    when there is nothing to serve (no stored figures; no build passes), else Picked. Never today's deck (rm199). `last_good` (the
    rollback): the last passing build only, nothing read or built."""
    if why := others_years(r, sym):
        return Final(404, "no_figures", f"There is no full analysis of {name or sym} yet. {why}")
    _want_history(r, sym)
    if not last_good and not runners:            # depth210: a page's open, or a deck whose other reads are current: its measures' sources
        _want_measures(r, sym)
    from ..theme_engine import best, known_issues
    b = None
    new = None
    if not last_good:
        if builder is None:
            from . import reads
            runners = {**reads.own_page(r, sym), **(runners or {})}
        if _reads_first(r, sym, runners, wait):
            return preparing(name)
        if builder is None and inputs_empty(r, sym):          # (a build given its own builder reads no stored inputs)
            return preparing(name) if reads.running(r, sym) else not_stored(name, sym)
        b = _built_for_click(r, sym, store, builder, wait)
        if b == "running":
            return preparing(name)
    if b is not None:
        summ = best.grade_build(store, r, sym, b, None, None, SUBJECT)
        new = {**summ, "id": "new", "model_key": b.model_key}
        best.note_good(store, r, sym, b.model_key, new, SUBJECT)
        engine_watch.graded(SUBJECT, r, sym, name or sym, new)
        _line_said(r, sym, name, b)
        _grade_click(r, sym, b, store, name)
    good, good_model = best.good_candidate(store, r, sym, b.model_key if b is not None else "", None, None, SUBJECT, again=new is None or best.p0(new) > 0)
    cands = [c for c in (new, good) if c]
    pick = best.choose(cands)
    served = pick["served"]
    chosen = {"new": new, "good": good}.get(served or "")
    model = (b.model if served == "new" else good_model) if chosen is not None else None
    if model is None:
        why = (pick["why"] if b is not None else "the rollback serves the last passing build only, and none is kept" if last_good
               else "the newest build crashed and no earlier build passes")
        not_served(r, sym, name, why, cands, new, "last_good" if last_good else "v2")
        return not_ready(name, sym)
    best.record(r, sym, best.decision(cands, pick, served, "last_good" if last_good else "v2", False, chosen), name or sym, SUBJECT)
    note = known_issues.notice(chosen, known_issues.names_of(model, SUBJECT), "v2", paged=True, subject=SUBJECT)
    return Picked(b, model, chosen, served, note)


def v2_file(r: str, sym: str, fmt: str, name: str = "", store=None, builder=None, wait: float = CLICK_WAIT, audience: str = "",
            runners: dict | None = None, last_good: bool = False) -> bytes | dict | Final | None:
    """Under v2: the served file's bytes, or the 202 body while the reads or the build run, or a Final answer (no stored figures; no build
    passes, or the file could not be drawn: rm199, never today's deck). None only for a format it does not draw. `audience`: who clicked
    ("admin" | "owner" | "pro" | "basic" | ""): page 13 (what the price assumes) is in the file only for its audience
    (docs/sections/assumes.allowed). `runners`: the company's missing reads (reads.py), started by this click. Never raises."""
    if fmt not in MIME:
        return None
    try:
        from ..theme_engine import known_issues
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        got = _pick(r, sym, name, store, builder, wait, runners, last_good)
        if not isinstance(got, Picked):
            return got
        b, model, chosen, served, note = got.built, got.model, got.chosen, got.served, got.note
        from .docs.sections import assumes
        from .docs.sections import flags as flags_page
        wide_a = assumes.allowed(audience) and bool(model.valuation.assumes.grid)
        wide_f = flags_page.allowed(audience) and bool(model.flags)          # cdeck3b: pages 19 and 20 for COMPANY_FLAGS_AUDIENCE
        wide = wide_a or wide_f
        fk = (r, sym, fmt, chosen.get("model_key") or b.model_key, known_issues.digest(note), ("assumes" if wide_a else "") + ("+flags" if wide_f else ""))
        body = _file_get(fk)
        if body is None:
            spec = b.spec if served == "new" and b is not None and b.spec is not None and not wide else None
            from ..theme_engine.contracts import to_json
            if spec is None and wide:
                from . import reads
                from .docs import deck
                spec = deck.build(model, audience=audience, unread=reads.not_read(r, sym))
            js = to_json(spec) if spec is not None else document_json(model)
            from .. import engine_door as D
            title = title_of(name or model.header.name or sym, sym)
            say = lambda left: _left_out(r, sym, name, "deck", left)          # noqa: E731
            try:
                body = draw(model, js, fmt, title, note, b.flags if served == "new" and b is not None else None, say)
                engine_watch.passed(SUBJECT, r, sym, part="deck")
            except D.Refused as e:          # the file itself fails: the last good build's when it passes today's checks, else none
                D.tell(SUBJECT, r, sym, name or sym, e.findings, "deck")
                from ..theme_engine import best
                cand, older = best.good_candidate(store, r, sym, chosen.get("model_key") or "", None, None, SUBJECT)
                if older is None or best.p0(cand):
                    not_served(r, sym, name, f"the deck's own pages did not pass: {e}"[:300])
                    return not_ready(name, sym)
                body = draw(older, document_json(older), fmt, title, None, None, say)
            _file_put(fk, body)
        return body
    except Exception as e:
        engine_watch.crashed(SUBJECT, r, sym, name or sym, e, part="deck")
        not_served(r, sym, name, f"the file could not be drawn: {type(e).__name__}: {str(e)[:120]}")
        return not_ready(name, sym)


# ---------- feat207xls: the company's model as an Excel workbook ----------
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def workbook_holds(model) -> list[tuple[str, float]]:
    """What a company's workbook must hold of its model: the newest full year's sales, profit and total assets."""
    st = model.statements
    out = []
    for key in ("sales", "profit", "assets"):
        fvs = [v for v in (st.lines.get(key) or []) if v is not None and v.usable()] if isinstance(getattr(st, "lines", None), dict) else []
        if fvs:
            out.append((f"{key} of {fvs[-1].period.label}", fvs[-1].value))
    return out


def workbook_not_ready(name: str, sym: str) -> Final:
    who = name or sym
    return Final(503, "workbook_not_ready", f"{who}'s Excel model couldn't be made just now. Try again in a few minutes. No download was used up.")


def v2_workbook(r: str, sym: str, name: str = "", store=None, builder=None, wait: float = CLICK_WAIT, audience: str = "",
                last_good: bool = False, usd: tuple[float | None, str | None] = (None, None)) -> bytes | dict | Final:
    """feat207xls: the company's Excel model (docs/workbook.py), built from the version the deck serves (`_pick`: the click's build or
    the last passing one, so a figure in the workbook is the figure in the deck), or the 202 body while the build runs, or a Final answer
    (no stored figures; no build passes). Starts no read of its own but the company's page when none is stored (`_pick`); the deck's click starts the others.
    `audience` as v2_file's: the valuation arithmetic is in the workbook only for COMPANY_ASSUMES_AUDIENCE and above. `usd`: the stored
    rupees a dollar and when it was read, for the market value in dollars. Kept in memory as the deck's files are. Never raises."""
    try:
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        got = _pick(r, sym, name, store, builder, wait, None, last_good)
        if isinstance(got, dict):                 # the build is under way: said of the workbook
            return {**got, "message": str(got.get("message") or "").replace("deck: reading its filings", "Excel model: building its figures")}
        if isinstance(got, Final):
            return Final(got.status, got.code, got.message.replace("deck", "Excel model"))
        if not isinstance(got, Picked):
            return workbook_not_ready(name, sym)
        from .docs import workbook
        from .docs.sections import assumes
        rate, at = usd if r == "IN" else (None, None)
        fk = (r, sym, "xlsx", workbook.VERSION, got.chosen.get("model_key") or (got.built.model_key if got.built is not None else ""),
              "assumes" if assumes.allowed(audience) else "", round(rate, 4) if rate else None)
        body = _file_get(fk)
        if body is None:
            from .. import engine_door as D
            body = workbook.to_bytes(got.model, audience, rate, at)
            if bad := D.workbook(body, workbook_holds(got.model)):          # ov252: read back from the finished file
                D.tell(SUBJECT, r, sym, name or sym, bad, "workbook")
                return workbook_not_ready(name, sym)
            _file_put(fk, D.checked(body))
        return body
    except Exception as e:
        engine_watch.crashed(SUBJECT, r, sym, name or sym, e, part="workbook")
        return workbook_not_ready(name, sym)


# ---------- cdeck4b (company plan 2.1, 6.2, phase 4): the company's web page under v2 ----------
def web_page(model, audience: str = "", unread: list[str] | None = None, note=None) -> dict:
    """The web page of a model: {"header", "docspec_web", "scenes", "report", "parity"} (docs/web.py from the deck's own builders; the
    scenes as the theme's page draws them, theme serve_web.scenes_of; the documents' gates on the page without the paginator's checks,
    and parity with the deck drawn for the same reader). Raises on a build error (the caller falls back)."""
    from ..theme_engine import serve_web
    from ..theme_engine.contracts import to_json
    from .docs import web
    from .gates import run as GR
    both = web.both(model, audience=audience, unread=unread)
    from .. import engine_door as D
    # ov252 (one door): a section that fails is left out of the page and said on it; the deck's half of the parity is not the page's to clear
    ds, left, report = GR.cleared(model, {web.KIND: to_json(both[web.KIND])}, web.KIND, laid=False)
    js = ds[web.KIND]
    gone = {x["id"] for x in left}
    deck = to_json(both["company"])
    par = GR.parity(model, {"company": {**deck, "sections": [s for s in deck.get("sections") or [] if s.get("id") not in gone]}, web.KIND: js})
    note = D.said(note, left, web.KIND)
    h = to_json(model.header)
    h.pop("input_hashes", None)
    out = {"header": h, "docspec_web": js, "scenes": serve_web.scenes_of(js), "report": report, "parity": par, "left": left}
    if note:
        out["known_issues"] = {k: note.get(k) for k in ("count", "p0", "line", "intro", "more", "source")} | {
            "items": [{"what": x.get("what"), "where": x.get("where")} for x in note.get("items") or []]}
    return out


def _with_note(page: dict, r: str, sym: str, audience: str, store) -> dict:
    from . import changes as CH
    note = CH.latest_note(r, sym, audience, store, served_only=False)
    return {**page, "results_note": note} if note else page


def v2_web(r: str, sym: str, name: str = "", store=None, builder=None, wait: float = CLICK_WAIT, audience: str = "",
           runners: dict | None = None, last_good: bool = False) -> dict:
    """Under v2: the company's web page for a reader of `audience` (the deck's facts, as the deck prints them), or the 202 body while the
    reads or the build run, or {"engine_mode": "v2", "engine_web_fallback": why} when the page is not served (today's company page shows
    as it is; rm199: "not_stored" or "deck_not_ready" with the reader's words when there is nothing to serve). The page is served only
    when its gates have no P0 and it agrees with the deck (parity P1). The results-day note (changes.py) rides with it. Kept in memory with
    the files (FILES_TTL), and in the shared store, so a release doesn't work it out again (webkept.py). Release 266: while
    a newer build or its reads are under way, the last finished page is served at once, saying so ("newer_coming", "made_at"). Never raises."""
    import json
    try:
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        from .docs.sections import assumes
        from .docs.sections import flags as flags_page
        wide = ("assumes" if assumes.allowed(audience) else "") + ("+flags" if flags_page.allowed(audience) else "")
        was = None if last_good else _last_page(r, sym, wide, store)
        got = _pick(r, sym, name, store, builder, min(wait, QUICK) if was else wait, runners, last_good)
        if isinstance(got, dict):
            return _with_note({**json.loads(was[1]), "newer_coming": True, "made_at": was[0]}, r, sym, audience, store) if was else got
        if isinstance(got, Final):
            return {"engine_mode": "v2", "engine_web_fallback": got.code, "message": got.message}
        from ..theme_engine import known_issues
        from . import reads, webkept
        model = got.model
        fk = ("web", r, sym, got.chosen.get("model_key") or got.built.model_key, known_issues.digest(got.note), wide)
        body = _file_get(fk)
        unread = reads.not_read(r, sym)
        if body is None and not unread and (body := webkept.get(r, sym, wide, fk, store)) is not None:      # S8: kept through a release
            _page_put(fk, body)
        if body is None:
            page = web_page(model, audience, unread, got.note)
            rep, par, left = page.pop("report"), page.pop("parity"), page.pop("left")
            if rep.counts.get("P0") or any(f.severity == "P0" for f in par):
                engine_watch.refused(SUBJECT, r, sym, name or model.header.name, engine_watch.of_findings(list(rep.findings) + list(par)), part="web page")
                return {"engine_mode": "v2", "engine_web_fallback": "gates", "web_grade": rep.grade}
            engine_watch.passed(SUBJECT, r, sym, part="web page")
            if left:
                _left_out(r, sym, name, "web page", left)
            else:
                engine_watch.passed(SUBJECT, r, sym, part="web page, a page left out")
            page.update({"engine_mode": "v2", "web_grade": rep.grade, "parity": "ok" if not par else f"{len(par)} P1"})
            body = json.dumps(page, ensure_ascii=False, default=str).encode("utf-8")
            _page_put(fk, body)
            if not unread:                       # a page that says a read is still running is not the finished one
                webkept.put(r, sym, wide, fk, body, store)
        return _with_note(json.loads(body), r, sym, audience, store)
    except Exception as e:
        engine_watch.crashed(SUBJECT, r, sym, name or sym, e, part="web page")
        return {"engine_mode": "v2", "engine_web_fallback": "error"}
