"""B: the company's segments by period (company plan 3.3 "Segments", page 3), each mapped onto its lens family's segment taxonomy.

Stored sources, newest period first, never a read:
1. the sector collector's checked segment split of the company's latest presentation (intel/kpi_collect: every segment of one period, its
   revenue in ₹ crore quote-checked, shares of the listed segments), and the splits of its earlier presentations the collector kept
   (`history`, phase 2): one period each;
2. the document read's segments (deepdive.stored(...)["business"]["segments"]: each segment's share as the document states it), sourced to
   the newest document the read was made from; used only when the collector holds no split (they are usually the same document).
A segment's EBIT margin is the source's stated one, else its EBIT over its revenue when both are stated (`ebit_margin`, None when
either is not disclosed). Each segment is mapped onto the family's taxonomy by the theme engine's own rules
(theme_engine/lens/mapping.match, called): `mapped_to`
is the taxonomy's segment id, None when the rules cannot place it (never a guess). `families` is the latest period's share of revenue by
lens family (family.revenue_buckets: related families counted as the company's; a segment no family places is left out).

States (`state`, with `note` in plain words):
- "ok": two or more segments in a period, with a share or a revenue each;
- "one_segment": the company reports one segment (one named segment in its split): the deck's segments page is dropped, said so;
- "not_disclosed": its segments are named without shares or revenues, or the collector looked in its latest presentation and found no split;
- "not_read_yet": nothing is stored.
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

import re

from ...theme_engine.contracts import SourceRef
from ...theme_engine.figures.rows import period_end
from ...theme_engine.lens import library as lens
from .. import family as F
from ..contracts import DataGap, SegmentPeriod, SegmentRow, Segments

MAX_PERIODS = 12
MAX_SEGMENTS = 12
# live206 (HDFC Bank's page: "Retail loans was 53.0% of revenue", its document read's own note saying "share is of AUM mix"): what a split's
# shares are of, when the document read says it is not revenue. A lender's split by kind of borrower is of its loans, never its revenue.
SHARE_OF = ("revenue", "loans", "aum", "premium", "order_book", "volume", "mix")
_LENDERS = ("banks", "nbfc")
_REVENUE = re.compile(r"\b(?:revenues?|(?:net |total |interest )?income|turnover)\b", re.I)
_LOANS = re.compile(r"\b(?:loans?|advances|lending|borrowers?|mortgages?)\b", re.I)
_OF = (("loans", r"loan book|loans|advances"), ("aum", r"AUM|assets under management"), ("premium", r"(?:gross |net )?(?:written )?premiums?"),
       ("order_book", r"order ?book|order backlog"), ("volume", r"(?:sales )?volumes?"))
_SHARE_OF = [(k, re.compile(r"\b(?:shares?|mix|split|%|per cent|percentage)\s+(?:is |are )?(?:of|by)\s+(?:the |its |total |group |overall )*(?:"
                            + rx + r")\b", re.I)) for k, rx in _OF]


def share_of(segs: list, family: str) -> str:
    """What a document read's segment shares are of (SHARE_OF): what the read says of them, else for a lender its loans where the segments
    are kinds of loan and "mix" where nothing says, else revenue (what the read is asked for)."""
    rows = [x for x in segs or [] if isinstance(x, dict)]
    what = ". ".join(str(x.get("what") or "") for x in rows)
    if family in _LENDERS:
        loans = [x for x in rows if _LOANS.search(f"{x.get('name') or ''} {x.get('what') or ''}")]
        if len(loans) * 2 > len(rows):
            return "loans"
    said = next((k for k, rx in _SHARE_OF if rx.search(what)), None)
    if said:
        return said
    return "mix" if family in _LENDERS and not _REVENUE.search(what) else "revenue"


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _label(end: str | None) -> str:
    if not end:
        return ""
    from datetime import date
    try:
        return date.fromisoformat(end).strftime("%b %Y")
    except ValueError:
        return ""


def _mapped(name: str, family: str) -> str | None:
    from ...theme_engine.lens import mapping
    spec = lens.get(family) if family else None
    if spec is None:
        return None
    got = mapping.match(spec, name)
    return got.get("segment") if got.get("confidence") in ("high", "medium") else None


def rows_of(segs: list, family: str) -> list[SegmentRow]:
    out = []
    for x in segs or []:
        if not isinstance(x, dict) or not str(x.get("name") or "").strip():
            continue
        name = " ".join(str(x["name"]).split())[:80]
        rev, ebit = _n(x.get("revenue")), _n(x.get("ebit"))
        margin = _n(x.get("ebit_margin"))
        if margin is None and rev and rev > 0 and ebit is not None:
            margin = round(ebit / rev * 100, 2)
        out.append(SegmentRow(name=name, revenue=rev, share_pct=_n(x.get("share_pct")), ebit=ebit, mapped_to=_mapped(name, family),
                              ebit_margin=margin))
    if out and all(r.share_pct is None for r in out) and all(r.revenue is not None for r in out):
        tot = sum(r.revenue for r in out)
        if tot > 0:
            out = [r.model_copy(update={"share_pct": round(r.revenue / tot * 100, 1)}) for r in out]
    return out[:MAX_SEGMENTS]


def _collector_period(rec: dict, family: str) -> SegmentPeriod | None:
    segs = F.without_subtotals([x for x in rec.get("segments") or [] if isinstance(x, dict)])
    if not segs:
        return None
    end = next((str(x.get("end"))[:10] for x in segs if x.get("end")), None) or period_end(str(segs[0].get("period") or ""))
    doc = rec.get("doc") if isinstance(rec.get("doc"), dict) else {}
    src = SourceRef(kind="presentation", ref=str(doc.get("url") or ""), as_of=str(doc.get("filed_at") or "")[:10] or None)
    rows = rows_of(segs, family)
    return SegmentPeriod(period_end=end, label=_label(end), segments=rows, source_ref=src,
                         unit="₹ crore" if any(r.revenue is not None for r in rows) else "",
                         basis="revenue" if any(r.revenue is not None for r in rows) else "share")


def _document_period(inputs: dict, family: str) -> SegmentPeriod | None:
    segs = inputs.get("segments")
    if not isinstance(segs, list) or not segs:
        return None
    read = ((inputs.get("business") or {}).get("read") or {}) if isinstance(inputs.get("business"), dict) else {}
    biz = read.get("business") if isinstance(read.get("business"), dict) else {}
    docs = [d for d in biz.get("sources") or [] if isinstance(d, dict)]
    newest = max(docs, key=lambda d: str(d.get("at") or ""), default={})
    at = str(newest.get("at") or "")[:10] or None
    rows = rows_of(F.without_subtotals(segs), family)
    of = "revenue" if any(r.revenue is not None for r in rows) else share_of(segs, family)
    return SegmentPeriod(period_end=None, label="", segments=rows, share_of=of,
                         source_ref=SourceRef(kind="document_read", ref=str(newest.get("url") or newest.get("title") or ""), as_of=at),
                         unit="₹ crore" if any(r.revenue is not None for r in rows) else "",
                         basis="revenue" if any(r.revenue is not None for r in rows) else "share")


def segments(inputs: dict, family: str) -> tuple[Segments, list[DataGap]]:
    """The company's segments by period (see the module's note) and the gaps."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    periods = []
    for rec in [kc] + [h for h in kc.get("history") or [] if isinstance(h, dict)]:
        p = _collector_period(rec, family) if rec else None
        if p is not None and p.segments and not any(q.period_end == p.period_end for q in periods):
            periods.append(p)
    if not periods:
        p = _document_period(inputs, family)
        if p is not None and p.segments:
            periods.append(p)
    periods.sort(key=lambda p: p.period_end or "9999", reverse=True)
    periods = periods[:MAX_PERIODS]
    gaps: list[DataGap] = []
    if not periods:
        asked = "segments" in (kc.get("asked") or [])
        held = next((h for h in kc.get("held") or [] if isinstance(h, dict) and h.get("key") == "segments"), None)
        if asked or held:
            note = ("its latest presentation was read for a segment split and none was kept"
                    + (f": {held.get('why')}" if held and held.get("why") else ""))
            gaps.append(DataGap(section="segments", what=f"segments: {note}", why="not_disclosed"))
            return Segments(state="not_disclosed", taxonomy=family, note=note), gaps
        gaps.append(DataGap(section="segments", what="segments by period: no segment split is stored for the company", why="not_read_yet"))
        return Segments(state="not_read_yet", taxonomy=family, note="no segment split is stored yet"), gaps
    latest = periods[0]
    stated = [r for r in latest.segments if r.share_pct is not None or r.revenue is not None]
    if len(latest.segments) == 1:
        state, note = "one_segment", "one reported segment"
    elif len(stated) >= 2:
        state, note = "ok", f"{len(latest.segments)} reported segments"
    else:
        state, note = "not_disclosed", "segments are named, their shares of revenue are not stated"
        gaps.append(DataGap(section="segments", what="segment shares of revenue: named, not stated", why="not_disclosed"))
    by, _total = F.revenue_buckets([r.model_dump() for r in latest.segments], family)
    fams = {f: round(v, 2) for f, v in by.items() if f != F.OUTSIDE}
    if len(periods) < 2 and state == "ok":
        gaps.append(DataGap(section="segments", what="segments over time: one period stored (earlier splits are kept as new presentations "
                            "are read)", why="not_read_yet"))
    return Segments(periods=periods, state=state, taxonomy=family, note=note, families=dict(sorted(fams.items()))), gaps
