"""v1's grade for the switch-over (release 3, builder C): the v1 analysis deck graded by the reviewer's deterministic pass (tools/review_deck.py:
the text of the actual PDF extracted and the checks re-run on it), so "v2's grade is at least v1's" can be decided (plan 9, switch.py).

Where the PDF comes from, cheapest first:
1. the newest v1 deck PDF of the theme already kept in the shared store (kind "deck:theme", made when someone downloaded it), under today's
   deck versions; graded once (the grade is kept under the entry's id);
2. else, at most V1_BUILDS_PER_HOUR an hour in the process and only when no other heavy job holds or waits for memory (memguard.heavy_idle),
   v1's deck made from the dive v1 served (theme_routes.deck_view without the live parts: no news, prices or listings are read, nothing
   is asked of the AI, nothing is counted or kept but the grade), graded, and the grade kept for that read of the theme and that day's close;
3. else no grade this time (None): the switch records the build as undecided.

The guide is not graded: v1 keeps no guide PDF in the shared store, and making one needs the primer. v2's grade is the whole gate over its
web page, analysis deck and guide, so comparing it with v1's deck alone asks more of v2, never less."""
from __future__ import annotations

import base64
import pathlib
import tempfile
import threading
import time

KIND = "deck:theme"
STAGE = "gates"
V1_BUILDS_PER_HOUR = 2
IDLE_WAIT = 20.0                  # seconds the background build waits for a free turn before giving up on making a v1 deck
FINDINGS_KEPT = 40
MESSAGE_MAX = 240
_lock = threading.Lock()
_builds: list = []                # times v1 decks were made for grading this hour (bounded by V1_BUILDS_PER_HOUR)


def review_pdf(body: bytes, name: str = "v1_deck") -> dict:
    """The reviewer's deterministic pass on one deck PDF: {"grade", "score", "counts", "pages", "findings"}; findings in the engine's shape
    ({"code", "severity", "subject": "page N", "message"}), at most FINDINGS_KEPT, P0 first."""
    from tools import review_deck as RD
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / f"{name}.pdf"
        p.write_bytes(body)
        res = RD.review(p)
    found = [RD.Finding(**f) for f in res["findings"]]
    g = RD.grade(found)
    order = {"P0": 0, "P1": 1, "P2": 2}
    found.sort(key=lambda f: (order.get(f.severity, 3), f.page, f.code))
    pages = sum(x.get("pages") or 0 for x in res["files"].values())
    return {"grade": g["grade"], "score": g["score"], "counts": {"P0": g["P0"], "P1": g["P1"], "P2": g["P2"]}, "pages": pages,
            "findings": [{"code": f.code, "severity": f.severity, "subject": f"page {f.page}" if f.page else "whole deck",
                          "message": str(f.message)[:MESSAGE_MAX]} for f in found[:FINDINGS_KEPT]]}


def _name_of(label: str) -> str:
    return (label or "").rsplit(" (", 1)[0].strip()


def kept_deck(r: str, theme: str) -> tuple[str, str, bytes] | None:
    """(entry id, when it was made, the PDF) of the newest v1 deck PDF of the theme kept in the shared store under today's deck versions."""
    from .. import computed, sample_deck
    want = " ".join(str(theme or "").lower().split())
    for row in computed.entries(KIND, "", r, limit=100_000):
        label = row.get("label") or ""
        if "(PDF," not in label or " ".join(_name_of(label).lower().split()) != want or not sample_deck.current(row):
            continue
        got = computed.get_hk(KIND, row["id"])
        if not got or not isinstance(got.get("value"), str):
            continue
        try:
            return row["id"], str(row.get("at") or ""), base64.b64decode(got["value"])
        except ValueError:
            continue
    return None


def build_deck(r: str, theme: str, m: dict, dive: dict) -> bytes:
    """v1's analysis deck as a PDF from the dive v1 served, without the live parts (see the module's note)."""
    from .. import deck
    from ..intel import theme_routes
    view = theme_routes.deck_view(r, m, dive, None)
    body, _gate = deck.build_theme_gated(view, pdf=True)
    return body


def _build_allowed(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _lock:
        _builds[:] = [t for t in _builds if now - t < 3600]
        if len(_builds) >= V1_BUILDS_PER_HOUR:
            return False
        _builds.append(now)
        return True


def _idle_turn():
    from .. import memguard
    return memguard.heavy_idle("theme engine: v1 deck for its grade", IDLE_WAIT)


def grade(r: str, theme: str, m: dict, dive: dict | None, store, kept_reader=None, builder=None, turn=None, now: float | None = None) -> dict | None:
    """v1's grade for this read of the theme (see the module's note), with where it came from ("source": "kept" | "built") and the key it is
    kept under; None when there is no PDF to grade this time."""
    from . import serve
    kept_reader = kept_deck if kept_reader is None else kept_reader
    try:
        kept = kept_reader(r, theme)
    except Exception as e:
        print("theme engine: kept v1 deck not read:", type(e).__name__, str(e)[:120])
        kept = None
    if kept:
        hk, at, body = kept
        key = ["v1-grade", "kept", r, hk]
        got = store.get(STAGE, key)
        if got is None:
            got = {**review_pdf(body), "source": "kept", "made_at": at, "key": ":".join(key)}
            store.put(STAGE, key, got, label=serve.theme_id(theme, m), region=r)
        return got
    if not dive:
        return None
    stamp = int(float((m or {}).get("generated_at") or 0))
    key = ["v1-grade", "built", r, serve.theme_id(theme, m), str(stamp), str(dive.get("as_of") or "")[:10]]
    got = store.get(STAGE, key)
    if got is not None:
        return got
    if not _build_allowed(now):
        return None
    with (turn or _idle_turn)() as ok:
        if not ok:
            return None
        body = (builder or build_deck)(r, theme, m, dive)
    got = {**review_pdf(body), "source": "built", "made_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now or time.time())),
           "key": ":".join(key)}
    store.put(STAGE, key, got, label=serve.theme_id(theme, m), region=r)
    return got
