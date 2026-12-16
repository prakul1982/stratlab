"""Today's company deck graded (company plan 6.2 and 11, phase 1), so "the engine's deck grades at least today's" can be decided
(switch.judge) and today's deck can be a candidate of the best version (best.py with subject "company").

The grade is the theme's v1 grade made for a company deck:
- the reviewer's deterministic pass on the deck's PDF (theme v1_grade.review_pdf: tools/review_deck.py on the extracted text);
- with each slide's own layout probe (deck.probe: text cut, broken or overflowing), a P1 finding a slide, when the view is at hand.

Where the PDF comes from, cheapest first: the PDF a person just downloaded (the route hands it over in shadow); else, when only the
PowerPoint was downloaded, today's deck drawn as a PDF from the same view, in the shadow build's background turn (never on the request).
One grade a company a day is kept (store stage "gates", key ["company-v1", region, symbol, day]); a second download that day reuses it.
Nothing here is printed to a user.

cdeck2b (phase 1's open question): the review reads the PDF from memory (`review_pdf`: the reviewer's own checks on pages extracted
from the bytes), never through a file in the container's /tmp (plan 10); one review at a time, PDFs over PDF_MAX_BYTES not reviewed."""
from __future__ import annotations

import io
import pathlib
import threading
import time

STAGE = "gates"
FINDINGS_KEPT = 40
MESSAGE_MAX = 240
PDF_MAX_BYTES = 40_000_000       # a PDF larger than this is not reviewed (bounded memory)
_review_lock = threading.Lock()  # one review at a time in the process
PROBE_KINDS = frozenset({"cut", "broken", "rows", "overflow"})
PROBES_KEPT = 20


def _day(now: float | None = None) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() if now is None else now))


def key(r: str, sym: str, now: float | None = None) -> list[str]:
    return ["company-v1", r, sym, _day(now)]


def probes(view: dict | None) -> list[dict]:
    """The layout probe's findings on today's slides for the view, in the engine's shape (P1, "page N")."""
    if not view:
        return []
    from .. import deck
    slides, _footer = deck.plan(view)
    out = []
    for i, sl in enumerate(slides, 1):
        for f in deck.probe(sl):
            if f.get("kind") in PROBE_KINDS:
                out.append({"code": f"V1 {f['kind']}", "severity": "P1", "subject": f"page {i}",
                            "message": f"{f['kind']}: {str(f.get('text') or '')[:120]}"})
    return out[:PROBES_KEPT]


def combine(reviewed: dict, extra: list[dict]) -> dict:
    """The review with the probe's findings added and the grade worked out again (score = 100 - 3 x P1 - P2; any P0 an F)."""
    kept = list(reviewed.get("findings") or [])
    base = reviewed.get("counts")             # the review's own counts (its findings list is cut to the first few)
    c = {k: (int(base.get(k) or 0) if isinstance(base, dict) else sum(1 for f in kept if f.get("severity") == k))
         + sum(1 for f in extra if f.get("severity") == k) for k in ("P0", "P1", "P2")}
    findings = kept + list(extra)
    score = max(0, 100 - 3 * c["P1"] - c["P2"])
    g = "F" if c["P0"] else "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"
    return {**reviewed, "grade": g, "score": score, "counts": c, "findings": findings}


def grade(r: str, sym: str, store, pdf: bytes | None = None, view: dict | None = None, reviewer=None, prober=None, drawer=None,
          now: float | None = None) -> dict | None:
    """Today's deck's grade for the company today ({"grade", "score", "counts", "findings", "source", "made_at", "key"}), kept once a day;
    None when there is no PDF to grade (no PDF given, and no view to draw one from)."""
    k = key(r, sym, now)
    try:
        got = store.get(STAGE, k)
    except Exception:
        got = None
    if got is not None:
        return got
    source = "downloaded"
    if pdf is None:
        if not view:
            return None
        from .. import deck
        pdf = (drawer or deck.build_pdf)(view)
        source = "drawn"
    if reviewer is None:
        reviewer = review_pdf
    reviewed = reviewer(pdf, f"{sym}-v1")
    try:
        extra = (prober or probes)(view)
    except Exception as e:
        print("company engine: v1 slides not probed:", type(e).__name__, str(e)[:120])
        extra = []
    got = {**combine(reviewed, extra), "source": source, "made_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now or time.time())),
           "key": ":".join(k)}
    try:
        store.put(STAGE, k, got, label=sym, region=r)
    except Exception as e:
        print("company engine: v1 grade not kept:", type(e).__name__, str(e)[:120])
    return got


def _gaps(body: bytes) -> list[float] | None:
    """tools/review_deck._gaps read from memory: each page's largest blank band below its title, as a share of the page's height."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None
    out = []
    doc = pdfium.PdfDocument(body)
    try:
        for i in range(len(doc)):
            img = doc[i].render(scale=24 / 72).to_pil().convert("L")
            w, h = img.size
            band = img.crop((0, int(h * 0.18), w, int(h * 0.95)))
            rows = [band.crop((0, y, w, y + 1)).getextrema()[0] < 200 for y in range(band.size[1])]
            best = cur = 0
            for r in rows:
                cur = 0 if r else cur + 1
                best = max(best, cur)
            out.append(round(best / h, 3))
    finally:
        doc.close()
    return out


def review_pdf(body: bytes, name: str = "v1_deck") -> dict:
    """The reviewer's deterministic pass on one deck PDF, read from memory (theme v1_grade.review_pdf's result, with no file written):
    {"grade", "score", "counts", "pages", "findings"}, findings in the engine's shape, at most FINDINGS_KEPT, P0 first."""
    from pypdf import PdfReader

    from tools import review_deck as RD
    if len(body) > PDF_MAX_BYTES:
        return {"grade": "incomplete", "score": None, "counts": {"P0": 0, "P1": 0, "P2": 0}, "pages": 0,
                "findings": [{"code": "V1 size", "severity": "P2", "subject": "whole deck", "message": "the PDF is too large to review"}]}
    with _review_lock:
        r = PdfReader(io.BytesIO(body))
        pages = []
        for i, p in enumerate(r.pages, 1):
            t = p.extract_text() or ""
            pages.append(RD.Page(i, t, [x.strip() for x in t.split("\n") if x.strip()], collide=RD.collisions(RD._runs(p))))
        for p, k in zip(pages, _gaps(body) or []):
            p.gap = k
        doc = RD.Doc(pathlib.Path(f"{name}.pdf"), "deck", pages)
        found, seen = [], set()
        for x in RD.page_checks(doc) + RD.doc_checks(doc):
            k = (x.code, x.file, x.page, x.message)
            if k not in seen:
                seen.add(k)
                found.append(x)
    g = RD.grade(found)
    order = {"P0": 0, "P1": 1, "P2": 2}
    found.sort(key=lambda f: (order.get(f.severity, 3), f.page, f.code))
    return {"grade": g["grade"], "score": g["score"], "counts": {"P0": g["P0"], "P1": g["P1"], "P2": g["P2"]}, "pages": len(pages),
            "findings": [{"code": f.code, "severity": f.severity, "subject": f"page {f.page}" if f.page else "whole deck",
                          "message": str(f.message)[:MESSAGE_MAX]} for f in found[:FINDINGS_KEPT]]}
