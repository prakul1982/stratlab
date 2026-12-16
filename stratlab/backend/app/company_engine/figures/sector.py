"""B: the industry's own measures for one company (company plan 3.3 "Lens", page 4): every KPI its lens family's file names (ARPOB,
occupancy and beds for a hospital; GNPA, NNPA, CASA, NIM and CET1 for a bank; ARPU and subscribers for a telecom; units sold for a carmaker;
VNB margin and solvency for an insurer; and so on for every family), each with its value where a stored source states it, and an explicit
reason where none does.

The KPIs are read the theme engine's way, called and never copied, so a company reads the same figure on its own deck as in its theme:
1. the theme engine's figures of the company's stored page (theme_engine/figures/company.company_figures: the page's figures, its
   lender and insurer figures with the filed sector figures `sector_metrics` beside them, the kept Ratios table);
2. the family's KPIs from its stored business update (when a reader passes one), its document read and the figures the sector collector
   read from its latest presentation (theme_engine/figures/sector_reads.read_company over intel/kpi_collect.with_collected), merged the
   theme engine's way (sector_reads.merged: a later period replaces an earlier one).
Each lens KPI is then looked up through the lens file's own reader interface (`figure`: [{bucket, key}], tried in order), so a KPI a
lens file adds (the lens library is data) is carried with no code here.

A KPI with no value says why, never a blank and never a stand-in (`LensKpi.gap`):
- "not_read_yet", printed "not stored yet": none of the sources it is read from is stored for the company (no business update, no
  document read, no presentation read, a page figure the stored page does not hold);
- "not_disclosed": its stored sources were looked in and none states it;
- "source_unavailable": it does not apply here (a diversified company's one-business measure, plan 3.5; a measure n.a. for the company).
A figure outside the KPI's plausible range keeps the theme engine's state "check" and its F7 flag (K7 holds it out of any median).

Pure: everything is read from the inputs passed in (the capture shape, company-inputs/1) and the lens library (data)."""
from __future__ import annotations

import copy

from ...theme_engine import hashing
from ...theme_engine.contracts import CompanyFigures, FigureValue, Period, Segment, SourceRef
from ...theme_engine.lens import library as lens
from ..contracts import CompanyLens, DataGap, LensKpi

NOT_STORED = "not stored yet"
DIVERSIFIED_OFF = ("a diversified company (plan 3.5): a measure of one business is not shown for the whole group")
# lens source kinds that read one business's operations (turned off for a diversified company); the filed accounts' figures stay
ONE_BUSINESS_SOURCES = ("sector_ops", "presentation", "monthly_filing", "sector_metrics", "regulator", "annual_report", "results")
SOURCE_WORDS = {"page": "the stored page", "sector_metrics": "the filed sector figures", "sector_ops": "the operating figures read from filings",
                "results": "the quarterly results", "annual_report": "the annual report", "presentation": "the investor presentation read",
                "monthly_filing": "the monthly sales filings (business updates)", "regulator": "the regulator's data",
                "sec_filing": "the SEC filings"}
FAMILY_VALUATION = {"banks": "pb", "nbfc": "pb", "insurance": "pb"}     # only where the family's lens file has no "company" block


def _page_facts(inputs: dict) -> dict | None:
    pf = inputs.get("page_facts")
    return copy.deepcopy(pf) if isinstance(pf, dict) and pf else None


def document(inputs: dict) -> dict | None:
    """The document read's business part with the sector collector's figures beside it (kpi_collect.with_collected, called)."""
    from ...intel import kpi_collect
    read = ((inputs.get("business") or {}).get("read") or {}) if isinstance(inputs.get("business"), dict) else {}
    biz = read.get("business") if isinstance(read.get("business"), dict) else None
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else None
    return kpi_collect.with_collected(copy.deepcopy(biz) if biz else None, copy.deepcopy(kc) if kc else None)


def company_figures(inputs: dict, family: str, about: str = "") -> CompanyFigures:
    """The theme engine's figures of the company's stored page (see the module's note), keyed by the page's content hash (F1)."""
    from ...theme_engine.figures import company as fig_company
    from ...theme_engine.figures.facts import Piece
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    pf = _page_facts(inputs)
    piece = Piece(symbol=sym, region=region, facts=pf, hash=hashing.content_hash({"region": region, "symbol": sym, "facts": pf}),
                  close={"price": (pf or {}).get("price"), "date": str((pf or {}).get("price_at") or "")[:10] or None} if pf else {})
    sm = inputs.get("sector_metrics") if isinstance(inputs.get("sector_metrics"), dict) else None
    try:
        return fig_company.company_figures(region, sym, piece, family, copy.deepcopy(sm) if sm else None, about or None, None)
    except Exception as e:                      # a page the theme engine can't read: no figures, said as a gap
        print("company sector: figures not read:", sym, type(e).__name__, str(e)[:100])
        return fig_company.empty(region, sym, piece.hash, "the stored page could not be read")


def theme_segments(segments: list | None) -> list[Segment]:
    """The stored segment rows ({name, share_pct, what}) as the theme engine's Segment, as theme_engine/universe reads them."""
    out = []
    for x in segments or []:
        if not isinstance(x, dict) or not str(x.get("name") or "").strip():
            continue
        try:
            sh = float(x["share_pct"]) if x.get("share_pct") is not None else None
        except (TypeError, ValueError):
            sh = None
        out.append(Segment(name=str(x["name"]), share_pct=sh, source_ref=SourceRef(kind="deepdive")))
    return out


def with_family_kpis(fig: CompanyFigures, inputs: dict, family: str, row: dict | None = None,
                     segments: list | None = None) -> tuple[CompanyFigures, str]:
    """`fig` with the family's KPIs read from the stored business update (`row`), document read and collected figures; and where they were
    looked for (sector_reads.checked_in's words). `segments`: the stored segment rows (dicts)."""
    from ...theme_engine.figures import kpi_catalog, sector_kpis, sector_reads
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    doc = document(inputs)
    segments = theme_segments(segments) or None
    where = sector_reads.checked_in(row, doc, None, segments)
    if not family or not (kpi_catalog.for_family(family) or sector_kpis.profile_for(family)):
        return fig, where
    try:
        got = sector_reads.read_company(family, sym, region, row, doc, None, segments)
    except Exception as e:                      # a reader that fails is a data gap, never a failed build
        print("company sector: family figures not read:", sym, type(e).__name__, str(e)[:100])
        return fig, where
    return sector_reads.merged(fig, got), where


def _bucket(fig: CompanyFigures, bucket: str) -> dict[str, FigureValue]:
    if bucket == "ops":
        return fig.ops.kpis
    return getattr(fig, bucket, None) or {}


def found(fig: CompanyFigures, kpi: lens.KPI) -> FigureValue | None:
    """The KPI's figure through the lens reader interface: the first of its [{bucket, key}] holding a value, else the first holding a
    figure at all (its flags say why it has no value), else None (no reader wrote it for the company)."""
    cands = [fv for f in kpi.figure if (fv := _bucket(fig, f.bucket).get(f.key)) is not None]
    return next((fv for fv in cands if fv.value is not None), cands[0] if cands else None)


def _why(fv: FigureValue | None, kpi: lens.KPI) -> tuple[str, list[str]]:
    """(gap, flags) for a KPI whose figure has no value."""
    flags = list(fv.flags) if fv is not None else []
    if fv is None:
        return "not_read_yet", [f"{NOT_STORED}: {SOURCE_WORDS.get(kpi.source_kind, 'its source')} is not stored for the company"]
    if fv.state == "n.a.":
        return "source_unavailable", flags or ["does not apply to the company"]
    first = flags[0] if flags else ""
    if first.startswith("not disclosed") and "none of its" in first:
        return "not_read_yet", [f"{NOT_STORED}: {first[len('not disclosed: '):]}", *flags[1:]]
    if first.startswith("not disclosed"):
        return "not_disclosed", flags
    return "not_read_yet", [f"{NOT_STORED}: {SOURCE_WORDS.get(kpi.source_kind, 'its source')} does not hold it", *flags]


def collector_notes(inputs: dict) -> dict[str, tuple[str, str]]:
    """{KPI key: (gap, words)} from the sector collector's stored read of the company's latest presentation (intel/kpi_collect): a figure it
    read and held (a quote not found word for word, a column it could not tell) is "not_read_yet", with why; a figure it looked for and
    did not find is "not_disclosed" (looked for, not found). Said beside the KPI, never used as a value."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    doc = kc.get("doc") if isinstance(kc.get("doc"), dict) else {}
    what = f"its latest presentation ({doc.get('title') or 'presentation'}, filed {doc.get('filed_at')})" if doc.get("filed_at") else "its latest presentation"
    out = {}
    for h in kc.get("held") or []:
        if isinstance(h, dict) and h.get("key"):
            out[str(h["key"])] = ("not_read_yet", f"{NOT_STORED}: read from {what} and held by the collector's check: {h.get('why') or ''}")
    got = {str(m.get("key")) for m in kc.get("measures") or [] if isinstance(m, dict)}
    for k in kc.get("asked") or []:
        if str(k) not in out and str(k) not in got:
            out[str(k)] = ("not_disclosed", f"not disclosed: looked for in {what}, not found there by the collector's read")
    return out


def lens_kpi(fig: CompanyFigures, kpi: lens.KPI, family: str, diversified: bool, region: str, sym: str,
             notes: dict[str, tuple[str, str]] | None = None) -> LensKpi:
    base = dict(id=kpi.id, name=kpi.name, unit=kpi.unit, definition=kpi.definition, direction=kpi.direction, period=kpi.period,
                source_kind=kpi.source_kind)
    fv = found(fig, kpi)
    if diversified and kpi.source_kind in ONE_BUSINESS_SOURCES:
        off = FigureValue(key=kpi.figure[0].key, unit=kpi.unit, state="n.a.", flags=[DIVERSIFIED_OFF],
                          source=SourceRef(kind="lens", ref=f"{region}:{sym}:{family}:{kpi.id}"))
        return LensKpi(**base, values=[off], status="not_disclosed", gap="source_unavailable")
    if fv is not None and fv.value is not None:
        return LensKpi(**base, values=[fv], status="populated")       # a "check" figure keeps its state and F7 flag (K7 reads them)
    gap, flags = _why(fv, kpi)
    note = next(((notes or {})[f.key] for f in kpi.figure if f.key in (notes or {})), None)
    if note and gap == "not_read_yet":                   # what the collector's read of its presentation says comes first
        gap, flags = note[0], [note[1], *[x for x in flags if not x.startswith(NOT_STORED)]]
    stub = (fv.model_copy(update={"flags": flags, "value": None, "state": fv.state if fv.state != "ok" else "unavailable"}) if fv is not None
            else FigureValue(key=kpi.figure[0].key, unit=kpi.unit, period=Period(), state="unavailable", flags=flags,
                             source=SourceRef(kind="lens", ref=f"{region}:{sym}:{family}:{kpi.id}")))
    return LensKpi(**base, values=[stub], status="not_disclosed", gap=gap)


def company_lens(fig: CompanyFigures, family: str, diversified: bool, lender: bool, region: str, sym: str,
                 checked_in: str = "", notes: dict[str, tuple[str, str]] | None = None) -> tuple[CompanyLens, list[DataGap]]:
    """The company's lens: each KPI of its family's lens file (see the module's note), the family's "company" block, the gaps."""
    spec = lens.get(family)
    if spec is None:
        return CompanyLens(family=family), [DataGap(section="lens", what="the industry's own measures: no lens family places the company"
                                                    + (f" ({family!r} has no lens file)" if family else ""), why="not_disclosed")]
    raw = next((d for d in lens.load_raw().values() if d.get("family") == family), {})
    block = lens.company_block(family)
    basis = block["valuation_basis"] if isinstance(raw.get("company"), dict) else FAMILY_VALUATION.get(family, "pb" if lender else "pe")
    kpis = [lens_kpi(fig, k, family, diversified, region, sym, notes) for k in spec.kpis]
    gaps = [DataGap(section="lens", what=f"{k.name} ({k.id}): " + (k.values[0].flags[0] if k.values and k.values[0].flags else k.gap or ""),
                    why=k.gap) for k in kpis if k.status != "populated" and k.gap]
    return CompanyLens(family=family, kpis=kpis, valuation_basis=basis, pages=list(block["pages"]), skip=list(block["skip"]),
                       peer_scatter=list(block["peer_scatter"]), checked_in=checked_in), gaps
