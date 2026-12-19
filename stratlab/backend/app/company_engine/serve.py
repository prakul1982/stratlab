"""Serving a company's deck by its mode (company plan 6.1-6.4; the theme engine's serve.py pattern). The route is unchanged
(`GET /research/deep/{symbol}/deck?format=pdf|pptx`, main.deep_dive_deck); it asks `served_mode` first and:

- v1 (the default everywhere): today's deck, exactly as now. Nothing here runs but the mode's read (the environment, and the switch's
  stored choices, cached in the process).
- shadow: today's deck, exactly as now, is served; then `shadow` queues an engine build of the company behind it (at most
  COMPANY_SHADOW_PER_HOUR an hour, one at a time, each in the memory guard's idle turn, a company built within SHADOW_AGAIN not built
  again). The build is kept (its model under its key; the publish pointer moves only when its gates pass), graded beside today's deck
  (v1_grade.py: the PDF just downloaded, else today's deck drawn as a PDF in that same background turn) and recorded on the company's
  switch row with the version that would be served (switch.after_build). Users see nothing of it.
- v2: the best graded version (`v2_file`): the click starts the company's build in the background (one build at a time in the process,
  in the memory guard's turn) and waits up to CLICK_WAIT seconds; still building, the route answers 202 {"preparing": true,
  "retry_after", "message"} and DeepDive.tsx asks again. Built, the better of the new build and the last good build (theme best.py with
  subject "company") is served: the engine's own laid-out document drawn by the theme engine's renderers (the pages the gates checked).
  Files are kept in memory only (FILES_KEPT files, FILES_MAX_BYTES, FILES_TTL), never on disk.

rm199 (the owner: "scrap the old one fully and let the new one take over everything"): under v2 today's deck is never served. Instead:
- a company with nothing stored to build from (no page facts and no statements: EMBASSY, LTIM and TATAMOTORS in the sweep, which drew a
  1-page deck) has its page read with the click's other reads (reads.py "page") and the route answers 202 while they run; when they gave
  nothing, a plain final answer, `Final` 404 "figures_not_stored";
- a build that crashed, or whose whole grade has a P0, is not served: the last passing build is (store.good, best.py); with none, `Final`
  503 "deck_not_ready", recorded on the company's switch row (served "none", urgent) where Admin lists the engine's problems;
- the peers' own pages are read with the click when they are not stored (reads.py "peers"), so the peers page is not lost.

The model is built from the company's stored inputs only, never a live read (inputs.collect, model/build.build with its stored readers,
gates/company.report: builder A's), and the deck by docs/deck.py. Never raises into the route."""
from __future__ import annotations

import collections
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any

COMPANY_SHADOW_PER_HOUR = 4
PENDING_MAX = 4                  # companies waiting for a shadow build (one entry a company, the oldest dropped first)
SHADOW_AGAIN = 6 * 3600.0        # seconds before a company built in shadow is built again
SHADOW_RETRY = 1800.0            # seconds before a failed one is
IDLE_WAIT = 120.0                # seconds a shadow build waits for a free turn before giving up this time
CLICK_WAIT = 8.0                 # seconds a v2 click waits for its build before answering 202
CLICK_TURN_WAIT = 60.0           # seconds a click's build waits for the memory guard's turn
RETRY_AFTER = 10
LAST_KEPT = 200
FILES_KEPT = 6
FILES_MAX_BYTES = 24_000_000
FILES_TTL = 6 * 3600.0
MIME = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
SUBJECT = "company"

_lock = threading.Lock()
_runs: list[float] = []                                   # times shadow builds started this hour
_pending: "collections.OrderedDict[tuple, dict]" = collections.OrderedDict()
_worker: dict = {"thread": None}
_last: "collections.OrderedDict[tuple, dict]" = collections.OrderedDict()   # (region, symbol) -> {"at", "outcome", "line"}
_clicks: dict[tuple, dict] = {}                           # (region, symbol) -> {"state": "running" | "done" | "failed", "at", "built"}
_build_sem = threading.Semaphore(1)                       # one engine build at a time in the process
_files: "collections.OrderedDict[tuple, tuple[float, bytes]]" = collections.OrderedDict()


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


def not_ready(name: str, sym: str) -> Final:
    """No build of the company passes its checks yet (503): Admin is told (the switch row's "serve", urgent)."""
    who = name or sym
    return Final(503, "deck_not_ready", f"{who}'s deck isn't ready: its newest build did not pass our checks and no earlier build has. "
                                        "We have been told and are looking at it.")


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


# ---------- shadow ----------
def _note(r: str, sym: str, outcome: str, line: str, now: float | None = None) -> None:
    with _lock:
        _last.pop((r, sym), None)
        _last[(r, sym)] = {"at": time.time() if now is None else now, "outcome": outcome, "line": line}
        while len(_last) > LAST_KEPT:
            _last.popitem(last=False)


def shadow_status(r: str, sym: str) -> dict | None:
    got = _last.get((r, sym))
    return dict(got) if got else None


def queue_status() -> dict:
    with _lock:
        return {"pending": [f"{r}:{s}" for r, s in _pending], "this_hour": len([t for t in _runs if time.time() - t < 3600]),
                "per_hour": COMPANY_SHADOW_PER_HOUR, "running": bool(_worker["thread"] and _worker["thread"].is_alive())}


def _allowed(now: float) -> bool:
    _runs[:] = [t for t in _runs if now - t < 3600]
    if len(_runs) >= COMPANY_SHADOW_PER_HOUR:
        return False
    _runs.append(now)
    return True


def _recent(r: str, sym: str, now: float) -> bool:
    got = _last.get((r, sym))
    if not got:
        return False
    if got["outcome"] == "built":
        return now - got["at"] < SHADOW_AGAIN
    if got["outcome"] == "failed":
        return now - got["at"] < SHADOW_RETRY
    return False


def shadow(r: str, sym: str, name: str = "", pdf: bytes | None = None, view: dict | None = None, store=None, builder=None,
           v1_grader=None, turn=None, start: bool = True, now: float | None = None, runners: dict | None = None) -> str:
    """Queue the company's shadow build behind the download (see the module's note); returns what was done ("queued" | "skipped: why").
    `runners`: the reads the deck is missing (reads.py), started now, so the build behind the download waits for them. Never raises."""
    try:
        now = time.time() if now is None else now
        if runners:
            from . import reads
            reads.start(r, sym, runners)
        with _lock:
            if (r, sym) in _pending:
                _pending[(r, sym)].update(pdf=pdf or _pending[(r, sym)].get("pdf"), view=view or _pending[(r, sym)].get("view"))
                return "queued"
            if _recent(r, sym, now):
                return "skipped: built recently"
            if not _allowed(now):
                why = f"{COMPANY_SHADOW_PER_HOUR} shadow builds started this hour already"
            else:
                why = ""
                _pending[(r, sym)] = {"r": r, "sym": sym, "name": name, "pdf": pdf, "view": view, "store": store, "builder": builder,
                                      "v1_grader": v1_grader, "turn": turn}
                while len(_pending) > PENDING_MAX:
                    _pending.popitem(last=False)
        if why:
            _note(r, sym, "skipped", why, now)
            return f"skipped: {why}"
        if start:
            _start_worker()
        return "queued"
    except Exception as e:
        print("company engine shadow: not queued:", type(e).__name__, str(e)[:160])
        return "skipped: error"


def _start_worker() -> None:
    with _lock:
        t = _worker["thread"]
        if t is not None and t.is_alive():
            return
        t = threading.Thread(target=drain, daemon=True, name="company-shadow")
        _worker["thread"] = t
    t.start()


def drain() -> int:
    """Run the queued shadow builds one at a time until none is left; returns how many ran (tests call it directly)."""
    n = 0
    while True:
        with _lock:
            if not _pending:
                return n
            _k, job = _pending.popitem(last=False)
        run_shadow(**job)
        n += 1


def _idle_turn(name: str):
    from .. import memguard
    return memguard.heavy_idle(name, IDLE_WAIT)


def run_shadow(r: str, sym: str, name: str = "", pdf: bytes | None = None, view: dict | None = None, store=None, builder=None,
               v1_grader=None, turn=None) -> dict | None:
    """One shadow build, graded and recorded; returns the company's switch record (None when it did not run). Never raises."""
    from . import switch, v1_grade
    began = time.monotonic()
    try:
        with (turn or _idle_turn)(f"company engine: shadow build {r} {sym}") as ok:
            if not ok:
                _note(r, sym, "skipped", "no free turn for the build")
                return None
            if store is None:
                from ..theme_engine.store import Store
                store = Store()
            from . import reads
            reads.wait(r, sym)                      # the reads the click started land first (READ_WAIT_MAX at most)
            with _build_sem:
                b = (builder or build)(r, sym, store)
            keep(b, store, r, sym)
            v1 = (v1_grader or v1_grade.grade)(r, sym, store, pdf, view)
            rec = switch.after_build(r, sym, b, store, v1, name=name)
    except Exception as e:
        line = f"failed after {time.monotonic() - began:.0f}s: {type(e).__name__}: {str(e)[:160]}"
        print(f"company engine shadow: {r} {sym}: {line}")
        _note(r, sym, "failed", line)
        return None
    v1g, v2g = ((rec or {}).get("v1") or {}).get("grade"), ((rec or {}).get("v2") or {}).get("grade")
    verdict = {True: "passed", False: "not passed"}.get((rec or {}).get("last_ok"), "undecided")
    line = f"built in {time.monotonic() - began:.0f}s: model {b.model_key[:19]}, v2 {v2g or '?'} against v1 {v1g or '?'}: {verdict}"
    print(f"company engine shadow: {r} {sym}: {line}")
    _note(r, sym, "built", line)
    return rec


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


def _click_build(r: str, sym: str, store, builder) -> None:
    from .. import memguard
    k = (r, sym)
    try:
        with memguard.heavy(f"company engine: deck build {r} {sym}", force_release=True):
            with _build_sem:
                b = (builder or build)(r, sym, store)
        keep(b, store, r, sym)
        _clicks[k] = {"state": "done", "at": time.time(), "built": b}
    except Exception as e:
        print(f"company engine: {r} {sym}: deck not built: {type(e).__name__}: {str(e)[:160]}")
        _clicks[k] = {"state": "failed", "at": time.time(), "built": None}


def _built_for_click(r: str, sym: str, store, builder, wait: float) -> Built | str | None:
    """The click's build: a Built when it is ready, "running" while it is under way (the route answers 202), None when it failed."""
    from . import reads
    k = (r, sym)
    with _lock:
        j = _clicks.get(k)
        fresh = j is not None and j["state"] == "done" and time.time() - j["at"] < SHADOW_AGAIN and j["at"] >= reads.landed_at(r, sym)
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


def draw(spec_json: dict, fmt: str, title: str, notice: dict | None = None) -> bytes:
    """The engine's file: the document laid out as the gates lay it out (theme files.pages_of), with the known-issues line and page when
    the version has a P0, drawn by the theme engine's renderers into memory."""
    from ..theme_engine import files
    return files.draw(files.pages_of(spec_json, notice), fmt, title)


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


def _grade_promoted(r: str, sym: str, b: Built, store) -> None:
    """A company the automatic rule promoted is served v2 and has no shadow builds any more: each new click build is graded through the
    switch as a shadow build would be, so a build that is not clean takes it back to shadow at once. Once a build."""
    from . import switch
    try:
        if switch.resolve(r, sym)[1] != "promoted":
            return
        j = _clicks.get((r, sym)) or {}
        if j.get("built") is not b or j.get("graded"):
            return
        j["graded"] = True
        switch.after_build(r, sym, b, store, None)
    except Exception as e:
        print("company engine: promoted build not graded:", type(e).__name__, str(e)[:120])


@dataclass
class Picked:
    """The version a v2 click serves: the click's build (None when it crashed and the last good build serves), the model chosen (the new
    build's or the last good one's), its candidate summary and the known-issues notice."""
    built: Any
    model: Any
    chosen: dict
    served: str
    note: Any


def not_served(r: str, sym: str, name: str, why: str, cands: list | None = None, new: dict | None = None) -> None:
    """rm199: no version served (no build passes, or a build or a file crashed): recorded on the company's switch row as served "none",
    urgent, with why and the new build's P0 count, so Admin's engine problems list it (switch.known_issues_list). Never raises."""
    from ..theme_engine import best
    try:
        pick = {"served": None, "urgent": True, "legacy": False, "why": why}
        best.record(r, sym, best.decision(list(cands or []), pick, "none", "v2", False, new), name or sym, SUBJECT)
    except Exception as e:
        print("company engine: not-served not recorded:", type(e).__name__, str(e)[:120])


def _pick(r: str, sym: str, name: str, store, builder, wait: float, runners: dict | None):
    """The best graded version for a v2 click (shared by the file and the web page): the 202 body while the reads or the build run,
    Final when there is nothing to serve (no stored figures; no build passes), else Picked. Never today's deck (rm199)."""
    from ..theme_engine import best, known_issues
    if _reads_first(r, sym, runners, wait):
        return preparing(name)
    if builder is None and inputs_empty(r, sym):          # (a build given its own builder reads no stored inputs)
        from . import reads
        return preparing(name) if reads.running(r, sym) else not_stored(name, sym)
    b = _built_for_click(r, sym, store, builder, wait)
    if b == "running":
        return preparing(name)
    new = None
    if b is not None:
        summ = best.grade_build(store, r, sym, b, None, None, SUBJECT)
        new = {**summ, "id": "new", "model_key": b.model_key}
        best.note_good(store, r, sym, b.model_key, new, SUBJECT)
        _grade_promoted(r, sym, b, store)
    good, good_model = best.good_candidate(store, r, sym, b.model_key if b is not None else "", None, None, SUBJECT)
    cands = [c for c in (new, good) if c]
    pick = best.choose(cands)
    served = pick["served"]
    chosen = {"new": new, "good": good}.get(served or "")
    model = (b.model if served == "new" else good_model) if chosen is not None else None
    if model is None:
        why = pick["why"] if b is not None else "the newest build crashed and no earlier build passes"
        not_served(r, sym, name, why, cands, new)
        return not_ready(name, sym)
    best.record(r, sym, best.decision(cands, pick, served, "v2", False, chosen), name or sym, SUBJECT)
    note = known_issues.notice(chosen, known_issues.names_of(model, SUBJECT), "v2", paged=True, subject=SUBJECT)
    return Picked(b, model, chosen, served, note)


def v2_file(r: str, sym: str, fmt: str, name: str = "", store=None, builder=None, wait: float = CLICK_WAIT, audience: str = "",
            runners: dict | None = None) -> bytes | dict | Final | None:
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
        got = _pick(r, sym, name, store, builder, wait, runners)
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
            body = draw(js, fmt, title_of(name or model.header.name or sym, sym), note)
            _file_put(fk, body)
        return body
    except Exception as e:
        print("company engine: v2 file not drawn:", type(e).__name__, str(e)[:160])
        not_served(r, sym, name, f"the file could not be drawn: {type(e).__name__}: {str(e)[:120]}")
        return not_ready(name, sym)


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
    js = to_json(both[web.KIND])
    report = GR.docs(model, js, kind=web.KIND, laid=False)
    par = GR.parity(model, {"company": both["company"], web.KIND: js})
    h = to_json(model.header)
    h.pop("input_hashes", None)
    out = {"header": h, "docspec_web": js, "scenes": serve_web.scenes_of(js), "report": report, "parity": par}
    if note:
        out["known_issues"] = {k: note.get(k) for k in ("count", "p0", "line", "intro", "more", "source")} | {
            "items": [{"what": x.get("what"), "where": x.get("where")} for x in note.get("items") or []]}
    return out


def v2_web(r: str, sym: str, name: str = "", store=None, builder=None, wait: float = CLICK_WAIT, audience: str = "",
           runners: dict | None = None) -> dict:
    """Under v2: the company's web page for a reader of `audience` (the deck's facts, as the deck prints them), or the 202 body while the
    reads or the build run, or {"engine_mode": "v2", "engine_web_fallback": why} when the page is not served (today's company page shows
    as it is; rm199: "not_stored" or "deck_not_ready" with the reader's words when there is nothing to serve). The page is served only
    when its gates have no P0 and it agrees with the deck (parity P1). The results-day note (changes.py) rides with it. Kept in memory with
    the files (FILES_TTL). Never raises."""
    import json
    try:
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        got = _pick(r, sym, name, store, builder, wait, runners)
        if isinstance(got, dict):
            return got
        if isinstance(got, Final):
            return {"engine_mode": "v2", "engine_web_fallback": got.code, "message": got.message}
        from ..theme_engine import known_issues
        from . import changes as CH
        from . import reads
        from .docs.sections import assumes
        from .docs.sections import flags as flags_page
        model = got.model
        wide = ("assumes" if assumes.allowed(audience) else "") + ("+flags" if flags_page.allowed(audience) else "")
        fk = ("web", r, sym, got.chosen.get("model_key") or got.built.model_key, known_issues.digest(got.note), wide)
        body = _file_get(fk)
        if body is None:
            page = web_page(model, audience, reads.not_read(r, sym), got.note)
            rep, par = page.pop("report"), page.pop("parity")
            if rep.counts.get("P0") or any(f.severity == "P0" for f in par):
                print(f"company engine: {r} {sym}: web page not served: {rep.counts.get('P0')} P0, {len(par)} parity findings")
                return {"engine_mode": "v2", "engine_web_fallback": "gates", "web_grade": rep.grade}
            page.update({"engine_mode": "v2", "web_grade": rep.grade, "parity": "ok" if not par else f"{len(par)} P1"})
            body = json.dumps(page, ensure_ascii=False, default=str).encode("utf-8")
            _file_put(fk, body)
        page = json.loads(body)
        note = CH.latest_note(r, sym, audience, store, served_only=False)
        if note:
            page["results_note"] = note
        return page
    except Exception as e:
        print("company engine: web page not served:", type(e).__name__, str(e)[:160])
        return {"engine_mode": "v2", "engine_web_fallback": "error"}
