"""Release 3 (builder A): a company's revenue split by segment from what is stored, as contract Segments (name, share of revenue, revenue,
period end, source) and as FigureValues of each share, checked before they are used.

Two stored sources, never a network read:
- the read of the company's own investor presentation or annual report (deepdive.stored(sym)["business"]["segments"]: each segment's share as
  the document states it, or its revenue over the listed segments' total when every segment states a revenue, said "share_of": "listed
  segments"); its source is the newest document the read was made from;
- a business update that files a total and its parts in one filing (theme_routes.business_reader's row: "Total formulations revenue" and the
  US, Europe, growth-markets and ARV revenues that add up to it): the parts are taken only when two or more of them, all money of one unit,
  one period and one filing, add up to the stated total within TOLERANCE; the closest such set (then the smallest) is the split.

Checks (`checked`): every share is within 0 to 100, and the shares of a whole split add up to at most 100 + SUM_SLACK (rounding); a split
that fails is kept in state "check" with why, never used to attribute revenue. A company none of whose sources splits its revenue has no
segments: "not disclosed" (state "unavailable") in `figures_of`."""
from __future__ import annotations

import re
from itertools import combinations

from ..contracts import FigureValue, Period, Segment, SourceRef
from . import kpi_catalog as K
from . import measures as M

TOLERANCE = 0.005               # parts within 0.5% of the stated total (wider lets a coincidental set of parts through)
SUM_SLACK = 2.0                 # shares of a whole split may add up to 102% (each rounded)
MAX_PARTS = 8
_TOTAL = re.compile(r"\b(?:total|overall|consolidated)\b.*\b(?:revenue|sales|income)\b|\brevenue from operations\b|^(?:total )?(?:revenue|sales)$",
                    re.I)
_REVENUE = re.compile(r"\b(?:revenue|sales|income|turnover)\b", re.I)
_NOT_PART = re.compile(r"profit|ebitda|ebit\b|margin|\bpat\b|\btax\b|eps|cash|debt|%|cost|expense|capex|order|total|overall|consolidated|"
                       r"operations", re.I)


def from_document(segs: list | None, business: dict | None = None) -> list[Segment]:
    """The document read's segments as contract Segments, sourced to the newest document the read was made from."""
    docs = [d for d in (business or {}).get("sources") or [] if isinstance(d, dict)]
    newest = max(docs, key=lambda d: str(d.get("at") or ""), default={})
    src = SourceRef(kind="document_read", ref=str(newest.get("url") or newest.get("title") or ""), as_of=str(newest.get("at") or "")[:10] or None)
    out = []
    for s in segs or []:
        if isinstance(s, dict) and str(s.get("name") or "").strip():
            v = s.get("share_pct")
            share = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
            out.append(Segment(name=str(s["name"]).strip(), share_pct=share, source_ref=src))
        elif isinstance(s, str) and s.strip():
            out.append(Segment(name=s.strip(), source_ref=src))
    return out


def from_business_row(row: dict | None) -> list[Segment]:
    """The revenue split a business update files as a total and its parts (see the module's rule); [] when it files none that adds up."""
    money = K.Kpi("_", "", "", (), "₹ crore", 0, 1e12, "quarter", "", kind="money")
    ms = [(m, v) for m in M.from_business_row(row) if m.own and (v := M.in_unit(money, m)) is not None and v > 0]
    best = None
    for mt, total in ms:
        if not _TOTAL.search(mt.name) or mt.end is None:
            continue
        parts = [(m, v) for m, v in ms if m is not mt and m.end == mt.end and m.span == mt.span and m.source.ref == mt.source.ref
                 and m.unit == mt.unit and _REVENUE.search(m.name) and not _NOT_PART.search(m.name) and v < total]
        parts = parts[:MAX_PARTS]
        fits = [(abs(sum(v for _, v in c) - total) / total, n, c) for n in range(2, len(parts) + 1) for c in combinations(parts, n)]
        fits = [f for f in fits if f[0] <= TOLERANCE]
        if fits:
            err, _, c = min(fits, key=lambda f: (f[0], f[1]))
            if best is None or (mt.end, -err) > (best[0].end, -best[3]):
                best = (mt, total, c, err)
    if best is None:
        return []
    mt, total, c, _ = best
    end = mt.end.isoformat()
    return [Segment(name=m.name, revenue=round(v, 4), share_pct=round(v / total * 100, 1), period_end=end,
                    source_ref=m.source.model_copy(update={"kind": "business_update"})) for m, v in c]


def checked(segs: list[Segment]) -> tuple[list[Segment], list[str]]:
    """(the segments, why they fail the checks: empty when they pass)."""
    why = []
    shares = [s.share_pct for s in segs if s.share_pct is not None]
    if any(not 0 < x <= 100 for x in shares):
        why.append("a share outside 0 to 100%")
    if shares and len(shares) == len(segs) and sum(shares) > 100 + SUM_SLACK:
        why.append(f"the shares add up to {sum(shares):.1f}%")
    return segs, why


def _month(iso: str) -> str:
    from datetime import date
    return date.fromisoformat(iso).strftime("%b %Y")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")[:40] or "segment"


def figures_of(segs: list[Segment]) -> dict[str, FigureValue]:
    """Each segment's share as a FigureValue keyed "segment:<slug>:share" (state "check" when the split fails `checked`), or one
    "segment:none" not disclosed when there is no split."""
    if not segs:
        return {"segment:none": K.not_disclosed("segment:none", "no segment split stored (document read or business update)")}
    _, why = checked(segs)
    out = {}
    for s in segs:
        src = s.source_ref or SourceRef(kind="segments")
        per = Period(label=s.period_end or (f"as filed on {src.as_of}" if src.as_of else ""), end=s.period_end)
        k = f"segment:{slug(s.name)}:share"
        if s.share_pct is None:
            out[k] = FigureValue(key=k, unit="%", state="unavailable", flags=["the segment's share is not stated"], basis="segment", source=src,
                                 period=per)
        else:
            out[k] = FigureValue(key=k, value=s.share_pct, unit="%", state="check" if why else "ok", flags=list(why), basis="segment",
                                 source=src, period=per)
    return out


def share_kpis(segs: list[Segment], family: str) -> dict[str, FigureValue]:
    """The family's segment-share KPIs (kpi_catalog: those with no `kind`, e.g. us_share, india_share, export_share) from a reported split:
    the shares of the segments whose names say the KPI's words, added up. Only a split that passes `checked`, only segments with a share; a
    KPI none of whose segments is named for it is left out here (the reader then writes it as not disclosed)."""
    fam = str(family or "").strip().lower()
    segs = [s for s in segs or [] if s.share_pct is not None]
    if not segs or checked(segs)[1]:
        return {}
    out = {}
    for k in K.KPIS:
        # depth210 (Maruti's deck: "unit sales growth 100.0%", "export share of units 100.0%"): a measure with no words of its own (the
        # month's units and their shares, read from the sales filings) matched every segment's name, so the whole split was its value
        if k.kind or not k.names or fam not in k.families:
            continue
        hit = [s for s in segs if re.search(k.names, s.name, re.I) and not (k.not_names and re.search(k.not_names, s.name, re.I))]
        if not hit:
            continue
        src = hit[0].source_ref or SourceRef(kind="segments")
        end = max((s.period_end for s in hit if s.period_end), default=None)
        per = Period(label=_month(end) if end else (f"as filed on {src.as_of}" if src.as_of else ""), end=end)
        out[k.key] = K.checked(FigureValue(key=k.key, value=round(sum(s.share_pct for s in hit), 2), unit="%", period=per, state="ok",
                                           basis="segment", source=src,
                                           flags=["from the reported split: " + ", ".join(s.name for s in hit)]))
    return out
