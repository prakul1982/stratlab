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

from ...data_rules import EARLY_DAYS, fiscal_month_end, period_label
from ...theme_engine import hashing
from ...theme_engine.contracts import CompanyFigures, FigureValue, Period, Segment, SourceRef
from ...theme_engine.lens import library as lens
from ..contracts import CompanyLens, DataGap, LensKpi, WorkedOut
from .. import family as F
from . import parts as PT
from . import worked

NOT_STORED = "not stored yet"
# lens source kinds that read one business's operations. depth210 (the owner's RELIANCE and L&T: refining margin, order book and seven more "Not
# applicable" while L&T states its order book every quarter): a diversified company's is asked and printed as the company states it, for that
# business; it is never worked out from the whole group's accounts (`build`: parts.GROUP_WIDE aside), and when none is stated the reason is any
# company's own (not stored yet, not disclosed), never "does not apply"
DIVERSIFIED_OFF = "a diversified company: its accounts give this for the whole group, not for the one business"      # a "results" measure
ONE_BUSINESS_SOURCES = ("sector_ops", "presentation", "monthly_filing", "sector_metrics", "regulator", "annual_report", "results")
SOURCE_WORDS = {"page": "the stored page", "sector_metrics": "the filed sector figures", "sector_ops": "the operating figures read from filings",
                "results": "the quarterly results", "annual_report": "the annual report", "presentation": "the investor presentation read",
                "monthly_filing": "the monthly sales filings (business updates)", "regulator": "the regulator's data",
                "sec_filing": "the SEC filings", "accounts": "the stored page's filed accounts",
                "release": "its latest earnings release"}
SEVERAL = {"sector_metrics", "sector_ops", "results", "monthly_filing", "sec_filing", "accounts"}      # the sources whose words are many


def not_kept(kind: str) -> str:
    """"the SEC filings are not stored for the company": one source or several, in its own number (Release 246: "The SEC filings is not…")."""
    return f"{SOURCE_WORDS.get(kind, 'its source')} {'are' if kind in SEVERAL else 'is'} not stored for the company"


def not_held(kind: str) -> str:
    return f"{SOURCE_WORDS.get(kind, 'its source')} {'do' if kind in SEVERAL else 'does'} not hold it"


# a lens source kind -> the words sector_reads.checked_in says when that source was looked in (the monthly sales filings are the business
# updates): a KPI whose own source is not among those looked in is "not stored yet", never "not disclosed"
WHOLE_GROUP = ("results_xbrl", "deepdive", "page")      # depth210: where a figure is the whole group's, never one business's own
OWN_SOURCE_LOOKED = {"monthly_filing": "its business updates"}
# depth210 (DMart, 16 of 16 "not disclosed" with no presentation of it ever read): a measure its presentation, its annual report or its
# regulator's filings would state is "not disclosed" only when the collector asked that document for it; anything else is not read yet
ASKED_SOURCES = ("presentation", "annual_report", "regulator", "sector_ops", "sec_filing", "release")
STALE_DAYS = 548                 # depth210: an operating figure of a period this far behind the inputs is not the company's current one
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
    from ...stock_pages import close_day
    from ...theme_engine.figures import company as fig_company
    from ...theme_engine.figures.facts import Piece
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    pf = _page_facts(inputs)
    piece = Piece(symbol=sym, region=region, facts=pf, hash=hashing.content_hash({"region": region, "symbol": sym, "facts": pf}),
                  close={"price": (pf or {}).get("price"), "date": close_day(pf)} if pf else {})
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
    if region == "US":                          # R211: its earnings release's figures (intel/us_release), under its US lens's own measures
        from . import us_measures
        return current_only(us_measures.with_release(fig, inputs, family), str(inputs.get("as_of") or "")), "looked for in its latest earnings release and the lines it files"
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
    return current_only(sector_reads.merged(fig, got), str(inputs.get("as_of") or "")), where


def current_only(fig: CompanyFigures, as_of: str) -> CompanyFigures:
    """depth210 (Ola Electric's "units sold" of Mar 2025 printed as its latest in Dec 2026): an operating figure read from an update or a
    document whose period ended more than STALE_DAYS before the inputs' date is left out, its measure "not stored yet" with why."""
    from datetime import date, timedelta
    try:
        cut = (date.fromisoformat(as_of[:10]) - timedelta(days=STALE_DAYS)).isoformat()
    except ValueError:
        return fig
    def fresh(d: dict[str, FigureValue]) -> dict[str, FigureValue]:
        return {k: fv.model_copy(update={"value": None, "state": "unavailable", "flags": [f"{NOT_STORED}: the latest one read is of an old period"]})
                if fv.value is not None and fv.period.end and fv.period.end < cut and fv.source.kind in ("business_update", "document_read", "sector_ops")
                else fv for k, fv in d.items()}
    return fig.model_copy(update={"ops": fig.ops.model_copy(update={"kpis": fresh(fig.ops.kpis)}), "lender": fresh(fig.lender),
                                  "insurer": fresh(fig.insurer)})


# depth210 (ICICI Lombard's page listed VNB margin and persistency as "not stored yet"): the measures of one kind of insurer, by the format its
# results are filed in (sector_metrics' "kind": LI life, GI general and health)
LIFE_ONLY = frozenset({"vnb_margin", "ape_growth", "persistency_13", "persistency_61", "embedded_value", "roev", "protection_share", "ulip_share"})
GENERAL_ONLY = frozenset({"combined_ratio", "claims_ratio", "health_share"})


def other_kind(inputs: dict, family: str) -> dict[str, str]:
    """{KPI id: why} of the family's measures that belong to another kind of company than this one."""
    kind = str((inputs.get("sector_metrics") or {}).get("kind") or "") if family == "insurance" and isinstance(inputs.get("sector_metrics"), dict) else ""
    if kind == "LI":
        return {k: "a general insurer's measure: the company is a life insurer" for k in GENERAL_ONLY}
    if kind == "GI":
        return {k: "a life insurer's measure: the company is a general insurer" for k in LIFE_ONLY}
    return {}


def asked_of(inputs: dict) -> frozenset:
    """The measures the sector collector asked the company's latest document for (intel/kpi_collect's stored "asked")."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    return frozenset(str(k) for k in kc.get("asked") or [])


def _bucket(fig: CompanyFigures, bucket: str) -> dict[str, FigureValue]:
    if bucket == "ops":
        return fig.ops.kpis
    return getattr(fig, bucket, None) or {}


# cdeck2a follow-up: the stored page's lender figure that a filing replaced (sector_metrics.REPLACES: gnpa_f -> gnpa) keeps the page's
# fiscal-year label on the filing's value; its filed twin in the same bucket holds the value with its own period
FILED_TWIN = {"gnpa": "gnpa_f", "nnpa": "nnpa_f", "nii_growth": "nii_growth_f", "deposit_growth": "deposit_growth_f",
              "nii_assets": "nii_assets_f"}


def filed(fv: FigureValue, bucket: dict[str, FigureValue], key: str) -> FigureValue:
    """`fv` dated by its filing: when the bucket's filed twin of `key` states the same value for another period end, the twin (under
    `key`), so one value is never shown under two periods; else `fv` as it is."""
    twin = bucket.get(FILED_TWIN.get(key, ""))
    if (twin is not None and twin.usable() and fv.usable() and abs((twin.value or 0) - (fv.value or 0)) < 1e-9
            and twin.period.end and twin.period.end != fv.period.end):
        return twin.model_copy(update={"key": fv.key})
    return fv


def found(fig: CompanyFigures, kpi: lens.KPI) -> FigureValue | None:
    """The KPI's figure through the lens reader interface: the first of its [{bucket, key}] holding a value, else the first holding a
    figure at all (its flags say why it has no value), else None (no reader wrote it for the company). A filing's value under the
    stored page's year label is dated by the filing (`filed`)."""
    cands = [filed(fv, _bucket(fig, f.bucket), f.key) for f in kpi.figure if (fv := _bucket(fig, f.bucket).get(f.key)) is not None]
    return next((fv for fv in cands if fv.value is not None), cands[0] if cands else None)


def _why(fv: FigureValue | None, kpi: lens.KPI, asked: frozenset = frozenset()) -> tuple[str, list[str]]:
    """(gap, flags) for a KPI whose figure has no value. `asked`: the measures the collector asked the company's own document for."""
    flags = list(fv.flags) if fv is not None else []
    if fv is None:
        return "not_read_yet", [f"{NOT_STORED}: {not_kept(kpi.source_kind)}"]
    if fv.state == "n.a.":
        return "source_unavailable", flags or ["does not apply to the company"]
    first = flags[0] if flags else ""
    if first.startswith("not disclosed") and "none of its" in first:
        return "not_read_yet", [f"{NOT_STORED}: {first[len('not disclosed: '):]}", *flags[1:]]
    own = OWN_SOURCE_LOOKED.get(kpi.source_kind)
    if first.startswith("not disclosed") and own and own not in first:
        # gold196 (the recaptured MARUTI, 19 Dec: its document read and segment split now stored, the month's units sold, read only from
        # the monthly sales filings, printed "not disclosed"): looked for in other sources while its own is not stored is not stored yet
        return "not_read_yet", [f"{NOT_STORED}: {not_kept(kpi.source_kind)}; "
                                f"{first[len('not disclosed: '):]}", *flags[1:]]
    if first.startswith("not disclosed") and kpi.source_kind in ASKED_SOURCES and not {f.key for f in kpi.figure} & asked:
        return "not_read_yet", [f"{NOT_STORED}: its latest presentation or results report has not been read for it; "
                                f"{first[len('not disclosed: '):]}", *flags[1:]]
    if first.startswith("not disclosed"):
        return "not_disclosed", flags
    return "not_read_yet", [f"{NOT_STORED}: {not_held(kpi.source_kind)}", *flags]


def collector_notes(inputs: dict) -> dict[str, tuple[str, str]]:
    """{KPI key: (gap, words)} from the sector collector's stored read of the company's latest presentation (intel/kpi_collect): a figure it
    read and held (a quote not found word for word, a column it could not tell) is "not_read_yet", with why; a figure it looked for and
    did not find is "not_disclosed" (looked for, not found). Said beside the KPI, never used as a value."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    doc = kc.get("doc") if isinstance(kc.get("doc"), dict) else {}
    read_ = "results call" if doc.get("kind") == "transcript" else "presentation"
    what = f"its latest {read_} ({doc.get('title') or read_}, filed {doc.get('filed_at')})" if doc.get("filed_at") else "its latest presentation"
    if doc.get("kind") == "release":
        what = f"its latest earnings release (filed {doc.get('filed_at')})"
    out = {}
    for h in kc.get("held") or []:
        if isinstance(h, dict) and h.get("key"):
            out[str(h["key"])] = ("not_read_yet", f"{NOT_STORED}: read from {what} and held by the collector's check: {h.get('why') or ''}")
    got = {str(m.get("key")) for m in kc.get("measures") or [] if isinstance(m, dict)}
    for k in kc.get("asked") or []:
        if str(k) not in out and str(k) not in got:
            out[str(k)] = ("not_disclosed", f"not disclosed: looked for in {what}, not found there by the collector's read")
    return out


def us_notes(inputs: dict, family: str) -> dict[str, tuple[str, str]]:
    """R211: `collector_notes` of a US company, and, for a measure worked out from its filed lines alone, that it does not file them (when the SEC's
    lines of it are stored and give none)."""
    from . import results_xbrl
    # what isn't in the release or the filed lines may well be in the report itself: "not found so far", never "not disclosed"
    out = {k: ("not_read_yet", t.replace("not disclosed: ", "not stored yet: ", 1)) if g == "not_disclosed" else (g, t) for k, (g, t) in collector_notes(inputs).items()}
    if not results_xbrl.docs_of(inputs.get("filed") if isinstance(inputs.get("filed"), dict) else None):
        return out
    for k in (lens.get(family, "US").kpis if lens.get(family, "US") else ()):
        if k.source_kind == "sec_filing":
            out.setdefault(k.id, ("not_read_yet", "not stored yet: the lines it is worked out from are not among those the company files for its latest quarters"))
    return out


def ranges(family: str, region: str = "") -> dict[str, tuple]:
    """{figure key: (lo, hi)} the family's lens file bounds its measures by, for the measures worked out here (figures/worked)."""
    spec = lens.get(family, region)
    return {f.key: tuple(k.range) for k in (spec.kpis if spec else []) if getattr(k, "range", None) and len(k.range) == 2 for f in k.figure}


def buckets(family: str, region: str = "") -> dict[str, str]:
    """{figure key: the bucket the family's lens file reads it from}."""
    spec = lens.get(family, region)
    return {f.key: f.bucket for k in (spec.kpis if spec else []) for f in k.figure}


def in_range(fv: FigureValue, kpi: lens.KPI) -> FigureValue:
    """sweep198 (SBICARD's stored page: NII over assets 25.52% against the NBFC lens's 0 to 25): an "ok" figure outside its lens KPI's own
    plausible range is kept for display in state "check" with its F7 flag, never counted (the module's note; K7), whichever reader wrote it
    (the theme engine's readers bound only the catalog's measures, so a page's lender figure came through as "ok")."""
    rng = getattr(kpi, "range", None)
    if fv.state != "ok" or fv.value is None or not rng or len(rng) != 2:
        return fv
    lo, hi = rng
    if lo <= fv.value <= hi:
        return fv
    return fv.model_copy(update={"state": "check", "flags": [f"F7: outside the measure's range {lo:g} to {hi:g}{kpi.unit if kpi.unit == '%' else ''}; "
                                                              "held by a check", *fv.flags]})


def lens_kpi(fig: CompanyFigures, kpi: lens.KPI, family: str, diversified: bool, region: str, sym: str,
             notes: dict[str, tuple[str, str]] | None = None, asked: frozenset = frozenset(), off: dict[str, str] | None = None) -> LensKpi:
    base = dict(id=kpi.id, name=kpi.name, unit=kpi.unit, definition=kpi.definition, direction=kpi.direction, period=kpi.period,
                source_kind=kpi.source_kind)
    fv = found(fig, kpi)
    if (diversified and kpi.source_kind in ONE_BUSINESS_SOURCES and fv is not None and fv.source.kind in WHOLE_GROUP
            and not {f.key for f in kpi.figure} & PT.GROUP_WIDE):
        fv = None                               # the whole group's accounts or split, not the one business's measure
    why = (off or {}).get(kpi.id) or (DIVERSIFIED_OFF if diversified and kpi.source_kind == "results" and (fv is None or fv.value is None) else None)
    if why:
        none = FigureValue(key=kpi.figure[0].key, unit=kpi.unit, state="n.a.", flags=[why],
                           source=SourceRef(kind="lens", ref=f"{region}:{sym}:{family}:{kpi.id}"))
        return LensKpi(**base, values=[none], status="not_disclosed", gap="source_unavailable")
    if fv is not None and fv.value is not None:
        fv = in_range(fv, kpi)
        return LensKpi(**base, values=[fv], status="populated")       # a "check" figure keeps its state and F7 flag (K7 reads them)
    gap, flags = _why(fv, kpi, asked)
    note = next(((notes or {})[f.key] for f in kpi.figure if f.key in (notes or {})), None)
    if note and gap == "not_read_yet":                   # what the collector's read of its presentation says comes first
        gap, flags = note[0], [note[1], *[x for x in flags if not x.startswith(NOT_STORED)]]
    stub = (fv.model_copy(update={"flags": flags, "value": None, "state": fv.state if fv.state != "ok" else "unavailable"}) if fv is not None
            else FigureValue(key=kpi.figure[0].key, unit=kpi.unit, period=Period(), state="unavailable", flags=flags,
                             source=SourceRef(kind="lens", ref=f"{region}:{sym}:{family}:{kpi.id}")))
    return LensKpi(**base, values=[stub], status="not_disclosed", gap=gap)


def part_specs(family: str, region: str) -> list:
    """The lens KPIs another reported business of `family` is asked for (parts.keys_of)."""
    spec, keys = lens.get(family), PT.keys_of(family)
    return [lens.local_kpi(k, region) for k in (spec.kpis if spec else []) if k.figure and k.figure[0].key in keys]


def company_lens(fig: CompanyFigures, family: str, diversified: bool, lender: bool, region: str, sym: str,
                 checked_in: str = "", notes: dict[str, tuple[str, str]] | None = None,
                 asked: frozenset = frozenset(), off: dict[str, str] | None = None,
                 other: list[tuple[str, str, CompanyFigures]] | None = None) -> tuple[CompanyLens, list[DataGap]]:
    """The company's lens: each KPI of its family's lens file (see the module's note), the family's "company" block, the gaps. depth210: `other`:
    its other reported businesses, [(their lens family, the segment's name, the figures read for that family)]: each one's own measures
    (figures/parts.keys_of) after the family's, named with the business ("Stores", part "Retail")."""
    spec = lens.get(family, region)
    if spec is None:
        return CompanyLens(family=family), [DataGap(section="lens", what="the industry's own measures: no lens family places the company"
                                                    + (f" ({family!r} has no lens file)" if family else ""), why="not_disclosed")]
    raw = lens.raw(family, region)
    block = lens.company_block(family, region)
    basis = block["valuation_basis"] if isinstance(raw.get("company"), dict) else FAMILY_VALUATION.get(family, "pb" if lender else "pe")
    kpis = [lens_kpi(fig, lens.local_kpi(k, region), family, diversified, region, sym, notes, asked, off) for k in spec.kpis   # int199
            if k.in_market(region)]                    # deep206deck: another market's measure (a US bank's CASA) is none of its own
    for fam, name, part_fig in other or []:
        have = {k.id for k in kpis}
        kpis += [lens_kpi(part_fig, k, fam, True, region, sym, notes, asked).model_copy(update={"part": name})
                 for k in part_specs(fam, region) if k.id not in have]
    gaps = [DataGap(section="lens", what=f"{k.name} ({k.id}): " + (k.values[0].flags[0] if k.values and k.values[0].flags else k.gap or ""),
                    why=k.gap) for k in kpis if k.status != "populated" and k.gap]
    return CompanyLens(family=family, kpis=kpis, valuation_basis=basis, pages=list(block["pages"]), skip=list(block["skip"]),
                       peer_scatter=list(block["peer_scatter"]), checked_in=checked_in), gaps


# ---------- phase 2: each measure over its stored periods, and the family's median in each ----------
HISTORY_MAX = 12
MEDIAN_MIN_N = 3
MAX_MEDIAN_PEERS = 12
# a page measure's yearly history from the model (lens figure key -> (where, id)): a ratio worked out once (model/ratios' series), a
# statement line, the year's growth of a line, or the valuation's month-end history at the fiscal year's end
PAGE_SERIES = {"ebitda": ("ratio", "ebitda_margin"), "net": ("ratio", "net_margin"), "roce": ("line", "roce"), "roe": ("ratio", "roe"),
               "debt_ebitda": ("ratio", "debt_ebitda"), "debt_equity": ("ratio", "debt_equity"), "interest_cover": ("ratio", "interest_cover"),
               "sales_1y": ("growth", "sales"), "receivable_days": ("line", "receivable_days"), "inventory_days": ("line", "inventory_days"),
               "payable_days": ("line", "payable_days"), "pe": ("band", "pe"), "pb": ("band", "pb"), "ev_ebitda": ("band", "ev_ebitda"),
               "div_yield": ("band", "div_yield"),
               # lens200: asset turns, the year's sales over the year's fixed assets (net block), each year from the statements' lines
               "fixed_asset_turnover": ("over", "sales/fixed_assets")}
# a peer's yearly history from the theme engine's figures of its stored page (CompanyFigures.history: 5 years)
PEER_SERIES = {"ebitda": "ebitda", "net": "net", "receivable_days": "receivable_days", "inventory_days": "inventory_days",
               "payable_days": "payable_days", "sales_1y": "sales"}
SECTOR_KEYS = {"gnpa_f": "gnpa", "nnpa_f": "nnpa", "nii_growth_f": "nii_growth", "deposit_growth_f": "deposit_growth",
               "nii_assets_f": "nii_assets", "roa_f": "roa"}


def _label_of(end: str | None) -> str:
    try:
        return period_label(str(end))
    except ValueError:
        return ""


def _point(key: str, v, end: str | None, unit: str, kind: str, ref: str, as_of: str | None = None, basis: str = "") -> FigureValue | None:
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not end or not _label_of(end):
        return None
    if int(str(end)[8:10]) <= EARLY_DAYS:             # R211: a fiscal period ending in the first days of a month is the month before's
        end = fiscal_month_end(end)
    return FigureValue(key=key, value=round(float(v), 4), unit=unit, period=Period(label=_label_of(end), end=str(end)[:10]),
                       source=SourceRef(kind=kind, ref=ref, as_of=as_of or str(end)[:10]),
                       **({"basis": basis} if basis in ("standalone", "consolidated") else {}))


def _keys(kpi: lens.KPI) -> set[str]:
    return {f.key for f in kpi.figure}


def basis_word(t) -> str:
    """hist201: "standalone" or "consolidated" as a source's words say it, "" when they say neither."""
    t = str(t or "").lower()
    return "standalone" if "standalone" in t else "consolidated" if "consolidated" in t else ""


def sector_pairs(kpi: lens.KPI, piece: dict | None) -> list[tuple[FigureValue, str]]:
    """The KPI's figures in the filed sector figures (intel/sector_metrics: the latest period and the earlier ones kept in `history`), each
    with its basis (the filing's words: "standalone" or "consolidated")."""
    if not isinstance(piece, dict):
        return []
    keys, out = _keys(kpi), []
    for per in [{"end": piece.get("end"), "metrics": piece.get("metrics")}] + [h for h in piece.get("history") or [] if isinstance(h, dict)]:
        for mid, m in (per.get("metrics") or {}).items():
            if (mid in keys or SECTOR_KEYS.get(mid) in keys) and isinstance(m, dict):
                b = basis_word(m.get("source"))
                p = _point(kpi.figure[0].key, m.get("v"), per.get("end"), kpi.unit, "sector_metrics", str(m.get("source") or ""), basis=b)
                if p is not None:
                    out.append((p, b))
                    break
    return out


def collected_pairs(kpi: lens.KPI, rec: dict | None) -> list[tuple[FigureValue, str]]:
    """The KPI's figures the sector collector read from the company's presentations, each with its basis as its page says it: hist201's
    series first (every period a kept figure's quote states, a restated period at its restated figure), then the latest document's
    figures and the earlier documents' it kept."""
    if not isinstance(rec, dict):
        return []
    keys, out = _keys(kpi), []
    series = rec.get("series") if isinstance(rec.get("series"), dict) else {}
    for key in sorted(keys):
        for x in series.get(key) or []:
            if isinstance(x, dict):
                src = x.get("source") if isinstance(x.get("source"), dict) else {}
                p = _point(kpi.figure[0].key, x.get("v"), x.get("end"), kpi.unit, "presentation", str(src.get("url") or ""),
                           str(src.get("at") or "")[:10] or None, basis=str(x.get("basis") or ""))
                if p is not None:
                    out.append((p, str(x.get("basis") or "")))
    for r in [rec] + [h for h in rec.get("history") or [] if isinstance(h, dict)]:
        doc = r.get("doc") if isinstance(r.get("doc"), dict) else {}
        for m in r.get("measures") or []:
            if isinstance(m, dict) and m.get("key") in keys:
                src = m.get("source") if isinstance(m.get("source"), dict) else {}
                p = _point(kpi.figure[0].key, m.get("v"), m.get("end"), kpi.unit, "presentation", str(src.get("url") or doc.get("url") or ""),
                           str(src.get("at") or doc.get("filed_at") or "")[:10] or None, basis=str(m.get("basis") or ""))
                if p is not None:
                    out.append((p, str(m.get("basis") or "")))
    return out


def one_basis(*lists: list[tuple[FigureValue, str]]) -> list[list[FigureValue]]:
    """hist201: a measure's points on one basis: the basis of its latest point whose source says one; a point whose source says the other is
    left out (never a line joining standalone and consolidated figures); a point whose source says neither stays."""
    known = [(p.period.end or "", b) for xs in lists for p, b in xs if b]
    keep = max(known)[1] if known else ""
    return [[p for p, b in xs if not (keep and b and b != keep)] for xs in lists]


def _amount_in(kpi: lens.KPI, m) -> float | None:
    """depth210: a filed measure's value in the KPI's own unit (measures.in_unit over the catalogue's entry of the KPI's figure), or None."""
    from ...theme_engine.figures import kpi_catalog, measures
    k = next((kpi_catalog.BY_KEY[f.key] for f in kpi.figure if f.key in kpi_catalog.BY_KEY), None)
    return measures.in_unit(k, m) if k is not None and k.kind else None


def _filed_series(kpi: lens.KPI, current: FigureValue, row: dict) -> tuple[dict, float] | None:
    """The business update's measure this KPI's current figure is, with what turns its filed values into the KPI's unit: the headline when it
    is the row's own value, else (depth210) the one measure of its "series" of the same period whose value, or whose change on the year (a
    growth KPI has no series of its own), is the current one."""
    from ...theme_engine.figures import measures
    if row.get("value") is not None and abs(float(row["value"]) - float(current.value)) <= 1e-6 * max(1.0, abs(float(current.value))):
        return row, 1.0
    for x in row.get("series") or []:
        if not isinstance(x, dict) or x.get("own") is False or not isinstance(x.get("value"), (int, float)) or not x["value"] \
                or str(x.get("period") or "")[:7] != str(current.period.end or "")[:7]:
            continue
        m = measures.from_business_row({"measures": [x]})
        v = _amount_in(kpi, m[-1]) if m else None
        for got in (v, float(x["value"])):
            if got and abs(got - float(current.value)) <= 1e-6 * max(1.0, abs(float(current.value))):
                return x, float(current.value) / float(x["value"])
    return None


def business_points(kpi: lens.KPI, current: FigureValue | None, row: dict | None) -> list[FigureValue]:
    """The business-update measure's points (biz_updates, monthly or quarterly) when this KPI is that measure: the headline, or (depth210)
    any measure the updates state month by month (a port's containers, a miner's offtake, a retailer's stores)."""
    if not isinstance(row, dict) or current is None or not current.usable() or current.source.kind not in ("business_update", "sector_ops"):
        return []
    if any("growth" in f.key for f in kpi.figure):
        return _growth_points(kpi, current, row)
    hit = _filed_series(kpi, current, row)
    if hit is None:
        return []
    x, k = hit
    out = [_point(kpi.figure[0].key, p["value"] * k, _month_end(p.get("period")), kpi.unit, "business_update", str(x.get("url") or ""))
           for p in x.get("points") or [] if isinstance(p, dict) and isinstance(p.get("value"), (int, float))]
    return [p for p in out if p is not None]


def _month_end(period) -> str | None:
    """A business update's period ("2026-11", as biz_updates keys its points; a stored row's older "Nov 2026") as its month's last day.
    depth210: only the second form was read, so no monthly series was ever drawn."""
    from ...theme_engine.figures import measures
    from ...theme_engine.figures.rows import period_end
    d = measures._ym(period)
    return d.isoformat() if d else period_end(period)


def _growth_points(kpi: lens.KPI, current: FigureValue, row: dict) -> list[FigureValue]:
    """depth210: a filed measure's change on the year, period by period, from its own points twelve months apart, when the KPI's current
    figure is that change (biz_updates' own rule holds a move too large to take as filed: YOY_UP, YOY_DOWN)."""
    from ... import biz_updates as B
    for x in [row, *(row.get("series") or [])]:
        if not isinstance(x, dict) or not isinstance(x.get("change_year"), (int, float)) or abs(x["change_year"] - float(current.value)) > 0.051 \
                or str(x.get("period") or "")[:7] != str(current.period.end or "")[:7]:
            continue
        by = {str(p.get("period"))[:7]: p["value"] for p in x.get("points") or [] if isinstance(p, dict) and isinstance(p.get("value"), (int, float))}
        out = []
        for ym in sorted(by):
            g = B.change(by[ym], by.get(B.shift(ym, -12)), str(x.get("unit") or "")) if len(ym) == 7 else None
            if g is not None and B.YOY_DOWN <= g <= B.YOY_UP:
                out.append(_point(kpi.figure[0].key, g, _month_end(ym), kpi.unit, "business_update", str(x.get("url") or "")))
        return [p for p in out if p is not None]
    return []


def worked_points(kpi: lens.KPI, hit) -> list[FigureValue]:
    """depth210: a worked-out measure's earlier periods (figures/worked.Work), each worked out the same way from that period's filings."""
    if not hit:
        return []
    w, _now = hit
    out = [_point(kpi.figure[0].key, round(p.value, 0 if w.unit.startswith("₹") else 4), p.end, kpi.unit, p.source.kind, p.source.ref, p.source.as_of, p.basis)
           for p in w.points]
    return [p for p in out if p is not None]


def _year_points(key: str, unit: str, xs: list[FigureValue]) -> list[FigureValue]:
    return [fv.model_copy(update={"key": key, "unit": unit or fv.unit}) for fv in xs if fv.usable() and fv.period.end]


def page_points(kpi: lens.KPI, st, ratios, valuation, fye_month: int | None) -> list[FigureValue]:
    """A page measure's yearly history from the model's statements, ratios and valuation history (PAGE_SERIES)."""
    from ..model import ratios as R
    f = next((f for f in kpi.figure if f.bucket in ("figures", "working_capital") and f.key in PAGE_SERIES), None)
    if f is None or st is None:
        return []
    where, rid = PAGE_SERIES[f.key]
    if where == "ratio":
        return _year_points(f.key, kpi.unit, (ratios.series.get(rid) or []) if ratios is not None else [])
    if where == "line":
        return _year_points(f.key, kpi.unit, st.lines.get(rid) or [])
    if where == "over":
        top, _, bottom = rid.partition("/")
        below = {x.period.end: x.value for x in st.lines.get(bottom) or [] if x.usable() and x.period.end}
        out = []
        for a in st.lines.get(top) or []:
            b = below.get(a.period.end)
            if a.usable() and a.period.end and b:                       # never over a zero or a missing year
                p = _point(f.key, R.ratio(a.value, b, 1.0), a.period.end, kpi.unit, "ratios", f"ratios:{f.key}:{a.period.label}")
                if p is not None:
                    out.append(p)
        return out
    if where == "growth":
        xs = st.lines.get(rid) or []
        out = []
        for a, b in zip(xs, xs[1:]):
            g = R.yoy(b.value if b.usable() else None, a.value if a.usable() else None)
            p = _point(f.key, g, b.period.end, kpi.unit or "%", "ratios", f"ratios:{rid}_yoy:{b.period.label}")
            if p is not None:
                out.append(p)
        return out
    band = (valuation.history or {}).get(rid) if valuation is not None else None
    if band is None or not band.series:
        return []
    fm = fye_month or 3
    return [p.model_copy(update={"key": f.key}) for p in band.series if p.period.end and int(p.period.end[5:7]) == fm]


def merged_history(points: list[list[FigureValue]], current: FigureValue | None) -> list[FigureValue]:
    """One point a period end, oldest first, at most HISTORY_MAX, each labelled by its period's end ("Sep 2026"): the current figure's own
    period first, then the sources in the order given (an earlier source wins a period both state). A page figure that is a filed sector
    figure of a later period (the stored page's year label on the filing's value) is left to the filing's own period."""
    by: dict[str, FigureValue] = {}
    filed = [p for p in (points[0] if points else []) if p.source.kind == "sector_metrics"]
    if current is not None and current.usable() and current.period.end and _label_of(current.period.end):
        restamped = current.source.kind == "page" and any(abs((p.value or 0) - (current.value or 0)) < 1e-9 and p.period.end != current.period.end
                                                          for p in filed)
        if not restamped:
            by[current.period.end[:7]] = current.model_copy(update={"period": current.period.model_copy(
                update={"label": _label_of(current.period.end)})})
    for xs in points:
        for p in xs:
            by.setdefault(p.period.end[:7], p)
    return [by[k] for k in sorted(by)][-HISTORY_MAX:]


def kpi_history(kpi: lens.KPI, current: FigureValue | None, inputs: dict, row: dict | None, st=None, ratios=None, valuation=None,
                fye_month: int | None = None, hit=None) -> list[FigureValue]:
    """The KPI over its stored periods (see the module's phase 2 note). `hit`: the worked-out measure its current figure is, whose line is
    its own periods only (never joined to figures the company states another way)."""
    if hit:
        return merged_history([worked_points(kpi, hit)], current)
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else None
    sm = inputs.get("sector_metrics") if isinstance(inputs.get("sector_metrics"), dict) else None
    filed, collected = one_basis(sector_pairs(kpi, sm), collected_pairs(kpi, kc))
    return merged_history([filed, collected, business_points(kpi, current, row), page_points(kpi, st, ratios, valuation, fye_month)], current)


def peer_history(kpi: lens.KPI, peer: dict) -> dict[str, float]:
    """{period end month "YYYY-MM": value} of one peer's KPI: its filed sector figures, its collected figures and its stored page's
    yearly history (PEER_SERIES), state "ok" only."""
    from ..model import ratios as R
    out: dict[str, float] = {}
    if isinstance(peer.get("us_points"), dict):              # R211: a US peer's, worked out from the same lines the same way, then as its release states them
        return dict(peer["us_points"].get(kpi.id) or {})
    filed, collected = one_basis(sector_pairs(kpi, peer.get("sector_metrics")), collected_pairs(kpi, peer.get("kpi_collect")))
    for p in filed + collected:
        out.setdefault(p.period.end[:7], p.value)
    fig = peer.get("figures")
    f = next((f for f in kpi.figure if f.bucket in ("figures", "working_capital") and f.key in PEER_SERIES), None)
    if fig is not None and f is not None:
        xs = (fig.history or {}).get(PEER_SERIES[f.key]) or []
        if f.key == "sales_1y":
            for a, b in zip(xs, xs[1:]):
                g = R.yoy(b.value if b.usable() else None, a.value if a.usable() else None)
                if g is not None and b.period.end:
                    out.setdefault(b.period.end[:7], g)
        else:
            for x in xs:
                if x.usable() and x.period.end:
                    out.setdefault(x.period.end[:7], x.value)
    return out


def medians(history: list[FigureValue], peers: dict[str, dict[str, float]], sizes: dict[str, float | None] | None = None) -> list:
    """The family's median of a KPI in each of the company's history periods: of MEDIAN_MIN_N or more same-family peers, else "few" (and
    Release 236: "few" too where those with a figure are a small part of the peers by revenue, the themes' own rule)."""
    import statistics
    from ...theme_engine.model.aggregates import speaks_for_few
    from ..contracts import KpiMedian
    out = []
    for p in history:
        m = p.period.end[:7]
        got = {s: h[m] for s, h in sorted(peers.items()) if m in h and h[m] is not None}
        if len(got) >= MEDIAN_MIN_N and not speaks_for_few(got, peers, sizes or {}):
            out.append(KpiMedian(label=p.period.label, end=p.period.end, value=round(statistics.median(got.values()), 4), n=len(got),
                                 state="ok", members=sorted(got)))
        else:
            out.append(KpiMedian(label=p.period.label, end=p.period.end, n=len(got), state="few", members=sorted(got)))
    return out


def peer_inputs(members, family: str, read_sector, read_facts, region: str) -> dict[str, dict]:
    """{symbol: {"sector_metrics", "kpi_collect", "figures"}} of up to MAX_MEDIAN_PEERS same-family peers (their stored pieces only)."""
    from ...theme_engine.figures import company as fig_company
    from ...theme_engine.figures.facts import Piece
    out = {}
    for m in [m for m in members or [] if family and m.family == family][:MAX_MEDIAN_PEERS]:
        got = {}
        try:
            got = dict(read_sector(m.symbol) or {}) if callable(read_sector) else {}
            if region == "US":
                from . import us_measures
                if (pts := us_measures.points(m.symbol, got, family)):
                    out[m.symbol] = {"us_points": pts}
                continue
            facts = read_facts(m.symbol) if callable(read_facts) else None
            if isinstance(facts, dict) and facts:
                h = hashing.content_hash({"region": region, "symbol": m.symbol, "facts": facts})
                got["figures"] = fig_company.company_figures(region, m.symbol, Piece(symbol=m.symbol, region=region, facts=facts, hash=h), family)
        except Exception as e:                  # a peer that can't be read is left out of the medians, never a failed build
            print("company sector: peer measures not read:", m.symbol, type(e).__name__, str(e)[:100])
        if got:
            out[m.symbol] = got
    for m in members or []:
        if m.symbol in out:
            out[m.symbol]["size"] = getattr(m.figures.get("revenue"), "value", None)
    return out


LENDER_GROUPS = {"lenders_quality": ("gnpa", "nnpa", "credit_cost", "pcr", "slippage", "stage2", "collection_eff"),
                 "lenders_funding": ("casa", "deposit_growth", "cost_of_deposits", "cd_ratio", "cost_of_funds", "advances_growth", "lcr"),
                 "lenders_capital": ("cet1", "crar", "roa", "roe", "nii_assets", "nim")}
# R211: a US lender's and insurer's pages, by the measures US companies file
US_GROUPS = {
    "lenders": {"lenders_quality": ("nco_rate", "delinquency_30", "credit_cost_us", "allowance_ratio", "npl_ratio"),
                "lenders_funding": ("nim_us", "loan_growth", "deposit_growth_us", "nii_growth_us", "cost_of_deposits_us", "loans_deposits"),
                "lenders_capital": ("cet1_us", "rotce", "efficiency_ratio", "tbvps", "nii_assets_us")},
    "insurers": {"insurers_solvency": ("combined_ratio_us", "underlying_combined", "loss_ratio_us", "expense_ratio_us", "benefit_ratio", "catastrophes"),
                 "insurers_persistency": ("premium_growth_us", "written_growth", "investment_income_growth", "policies", "bvps", "sga_share")}}
INSURER_GROUPS = {"insurers": ("solvency", "persistency_13", "persistency_61", "vnb_margin", "ape_growth", "combined_ratio", "claims_ratio",
                               "expense_ratio", "embedded_value", "roev", "premium_growth")}


def groups_for(family: str, kpis: list[LensKpi], lender: bool, region: str = "") -> dict[str, list[str]]:
    """The lender's or insurer's pages -> the lens KPI ids each reads (in page order, only ids the company's lens carries)."""
    have = {k.id for k in kpis}
    if region == "US":
        table = US_GROUPS.get("insurers" if family in F.INSURER_FAMILIES else "lenders" if family in F.LENDER_FAMILIES else "", {})
        return {page: [i for i in ids if i in have] for page, ids in table.items() if any(i in have for i in ids)}
    table = INSURER_GROUPS if family == "insurance" else LENDER_GROUPS if (lender or family in ("banks", "nbfc")) else {}
    return {page: [i for i in ids if i in have] for page, ids in table.items() if any(i in have for i in ids)}


def with_history(lz: CompanyLens, inputs: dict, row: dict | None, st=None, ratios=None, valuation=None, fye_month: int | None = None,
                 peers: dict[str, dict] | None = None, lender: bool = False, work: dict | None = None, other: list | None = None) -> CompanyLens:
    """The lens with each KPI's history and the family's median in each of its periods, the lender's and insurer's page groups and the
    "company" block's checks (phase 2)."""
    region = str(inputs.get("region") or "")
    spec = lens.get(lz.family, region)
    if spec is None:
        return lz
    by = {k.id: lens.local_kpi(k, region) for k in spec.kpis}          # int199: a US company's money units in dollars
    for fam, _name, _fig in other or []:
        for k in part_specs(fam, region):
            by.setdefault(k.id, k)
    out = []
    for k in lz.kpis:
        kpi = by.get(k.id)
        if kpi is None:
            out.append(k)
            continue
        cur = k.values[0] if k.values and k.status == "populated" else None
        hit = worked.of(work or {}, [f.key for f in kpi.figure], cur)
        hist = [] if k.gap == "source_unavailable" else kpi_history(kpi, cur, inputs, row, st, ratios, valuation, fye_month, hit)
        peer_h = {s: peer_history(kpi, p) for s, p in ({} if k.part else peers or {}).items()}      # the peers are its own industry's
        med = medians(hist, peer_h, {s: p.get("size") for s, p in (peers or {}).items()})
        fm = next((m for m in reversed(med) if m.state == "ok"), None)
        upd = {"history": hist, "medians": med, "core": bool(kpi.core)}
        if hit:
            upd["worked"] = WorkedOut(words=list(hit[1].words), parts=worked.parts(hit[1]))
        if k.family_median is None and fm is not None and cur is not None and fm.end == (cur.period.end or "")[:10]:
            upd["family_median"] = FigureValue(key=kpi.figure[0].key, value=fm.value, unit=kpi.unit,
                                               period=Period(label=fm.label, end=fm.end),
                                               source=SourceRef(kind="family_median", ref=f"family:{lz.family}:{k.id}:{fm.end}"))
        out.append(k.model_copy(update=upd))
    block = lens.company_block(lz.family, region)
    return lz.model_copy(update={"kpis": out, "history_periods": max((len(k.history) for k in out), default=0),
                                 "groups": groups_for(lz.family, out, lender, region), "flags_skip": list(block["flags_skip"]),
                                 "flags_extra": list(block["flags_extra"])})


# a lender's or insurer's amounts: the two balances a filed growth figure is worked out from ("base": [a year before, the period's end])
AMOUNT_FROM = {"deposits": "deposit_growth_f", "advances": "advances_growth", "gross_premium": "premium_growth"}


def sector_inputs(family: str, lender: bool, lz: CompanyLens, inputs: dict):
    """A lender's or insurer's own inputs beside its lens (contracts.SectorInputs), or None for any other company."""
    from datetime import date
    from ..contracts import SectorInputs
    if not (lender or family in F.LENDER_FAMILIES):
        return None
    sm = inputs.get("sector_metrics") if isinstance(inputs.get("sector_metrics"), dict) else {}
    amounts: dict[str, list[FigureValue]] = {}
    for name, mid in AMOUNT_FROM.items():
        by: dict[str, FigureValue] = {}
        for per in [{"end": sm.get("end"), "metrics": sm.get("metrics")}] + [h for h in sm.get("history") or [] if isinstance(h, dict)]:
            m = (per.get("metrics") or {}).get(mid)
            end = str(per.get("end") or "")[:10]
            if not isinstance(m, dict) or not isinstance(m.get("base"), list) or len(m["base"]) != 2 or not _label_of(end):
                continue
            d = date.fromisoformat(end)
            ago = date(d.year - 1, d.month, d.day if not (d.month == 2 and d.day == 29) else 28).isoformat()
            for e, v in ((end, m["base"][1]), (ago, m["base"][0])):
                p = _point(name, v, e, str(m.get("unit") or "₹ crore"), "sector_metrics", str(m.get("source") or ""), end)
                if p is not None and e[:7] not in by:
                    by[e[:7]] = p
        if by:
            amounts[name] = [by[k] for k in sorted(by)][-HISTORY_MAX:]
    return SectorInputs(kind="insurer" if family in F.INSURER_FAMILIES else "lender", amounts=amounts, groups=dict(lz.groups))


HISTORY_WANT = 8


def history_gaps(lz: CompanyLens) -> list[DataGap]:
    """One line for the method page: how many populated measures have HISTORY_WANT or more periods stored, and whether the family's
    medians could be made."""
    pop = [k for k in lz.kpis if k.status == "populated"]
    if not pop:
        return []
    deep = sum(1 for k in pop if len(k.history) >= HISTORY_WANT)
    out = []
    if deep < len(pop):
        out.append(DataGap(section="lens", what=f"the industry's measures over time: {deep} of {len(pop)} stated measures have {HISTORY_WANT} or "
                           "more periods stored (earlier periods are kept as new filings and presentations are read)", why="not_read_yet"))
    if not any(m.state == "ok" for k in pop for m in k.medians):
        out.append(DataGap(section="lens", what="the family's median of each measure by period: fewer than 3 same-family peers with the "
                           "measure stored", why="too_few_peers"))
    return out
