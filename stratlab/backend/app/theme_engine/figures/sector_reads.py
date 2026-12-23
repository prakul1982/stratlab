"""Release 3 (builder A): each sector's own KPIs for one company, from what the app already stores (plan section 7, tier 3), as FigureValues
with their period, source and F7 range (kpi_catalog), written into CompanyFigures beside what release 1 reads.

What is read, per lens family (kpi_catalog.for_family):
- autos: the month's units sold and its change on the same month a year before, from the monthly sales update the company files (business
  updates), and the exports' and electric vehicles' shares of the units when the same filing states them for the month; production is never
  read as sales, and a figure the filing reads as a subsidiary's or partner's is kept in state "check";
- banks: CASA as the bank states it; else worked out from its CASA deposits over its total deposits at the same period end in the same filing
  (said in the flags; an average is never used); NIM only as stated;
- insurers: VNB margin, VNB and APE as stated (the exchange's insurance formats have no element for them, so presentations and document reads);
- telecom: ARPU, subscribers and their growth, data a user, churn, tenancy; durables and FMCG: volume growth, advertising and import
  content and rural shares, gross margin; NBFCs: AUM and its growth, cost of funds, CRAR; hospitals: ARPOB, occupancy, length of stay; and
  the measures the lens files read from presentations (capacity use, constant-currency growth, deal wins, ...), each only as stated;
- the shares of revenue a reported segment split gives (US, India, exports, OEMs, rent: segment_splits.share_kpis);
- cement: EBITDA a tonne as stated, else worked out only on a matched period: the EBITDA and the sales volume of the same period in the same
  document (never a quarter's EBITDA over another period's volume);
- a family with a sector_ops profile (power, hospitals, cement, ...) also takes that profile's measures from the business updates
  (sector_ops.from_business, the deck's own rule), when they are newer than what the presentations gave.
A KPI no stored source states is written as "not disclosed" (kpi_catalog.not_disclosed) with where it was looked for.

Inputs are the stored readers' answers, never a network read: `row` is theme_routes.business_reader()(symbol) (held across the theme's members
by theme_data.hold_suspect: rows_for), `document` is deepdive.stored(symbol)["business"], `ops_figs` sector_ops' figures for the company."""
from __future__ import annotations

import re

from ..contracts import CompanyFigures, FigureValue, Period, SourceRef
from . import kpi_catalog as K
from . import measures as M

_PRODUCTION = re.compile(r"\bproduc", re.I)
_SALES = re.compile(r"\b(?:sales?|sold|despatch\w*|dispatch\w*|wholesales?|deliver\w*|off-?take|retail)\b", re.I)
_COUNT_UNIT = re.compile(r"^(?:units?|nos?\.?|numbers?|vehicles?|tractors?|machines?|motorcycles?|cars?|bikes?|scooters?)$", re.I)


# ---------- autos ----------
_TOTAL_UNITS = re.compile(r"^(?:total |overall |vehicle |unit |company |automobile )*(?:vehicles? |units? )?(?:sales(?: volumes?| in units)?|volumes?|units sold|vehicles sold|despatches|dispatches|wholesales?)(?: volumes?)?$", re.I)
_EXPORT_UNITS = re.compile(r"^(?:total |vehicle )?exports?(?: sales)?(?: volumes?| units| in units)?$", re.I)


def _document_units(ms: list[M.Measure]) -> dict[str, FigureValue]:
    """depth210 (Maruti's presentation states 696,654 units in Q2 FY27 while its monthly filings were not read): with no monthly update
    stored, the company's total units sold of the latest quarter its document read states, the change on a year earlier it states beside
    them and the exports' share of them, all from one document and one period; never a half's or a year's units (they are no month's peer)."""
    docs = [m for m in ms if m.rank == 2 and m.end is not None and m.own and not m.segment and m.span in ("month", "quarter")
            and _COUNT_UNIT.match(m.unit.strip() or "units")]
    tot = [m for m in docs if _TOTAL_UNITS.match(m.name.strip())]
    if not tot:
        return {}
    end = max(m.end for m in tot)
    at = [m for m in tot if m.end == end]
    if len({m.value for m in at}) != 1:
        return {}
    head = at[0]
    per = M.period_of(head)
    said = [f"from {M.RANK_WORDS[2]}" + (f" filed on {head.source.as_of}" if head.source.as_of else ""), f"as stated: {head.name}"]
    out = {"unit_sales": K.checked(FigureValue(key="unit_sales", value=head.value, unit="units", period=per, flags=said, source=head.source))}
    if head.change is not None:
        out["unit_sales_growth"] = K.checked(FigureValue(key="unit_sales_growth", value=head.change, unit="%", period=per, source=head.source,
                                                         flags=["on the same period a year before, as the document states it"]))
    exp = {m.value for m in docs if m.end == head.end and m.span == head.span and m.source.ref == head.source.ref and _EXPORT_UNITS.match(m.name.strip())}
    if len(exp) == 1 and 0 < (e := exp.pop()) < head.value:
        out["export_units_share"] = K.checked(FigureValue(key="export_units_share", value=round(e / head.value * 100, 2), unit="%", period=per, source=head.source,
                                                          flags=[f"worked out: exports over {head.name}, both from one document for {per.label}"]))
    return out


def _auto_units(row: dict | None, ms: list[M.Measure]) -> dict[str, FigureValue]:
    biz = [m for m in ms if m.rank == 0 and _COUNT_UNIT.match(m.unit.strip() or "units") and not (_PRODUCTION.search(m.name) and not _SALES.search(m.name))]
    if not biz:
        return _document_units(ms)
    head = biz[0] if row and biz[0].name == row.get("metric") else None
    if head is None:
        newest = max((m.end for m in biz if m.end), default=None)
        tot = [m for m in biz if m.end == newest and re.search(r"\btotal\b", m.name, re.I) and _SALES.search(m.name) and not m.segment]
        head = tot[0] if tot else None
    if head is None:
        return {}
    per = M.period_of(head)
    flags = [f"from {M.RANK_WORDS[0]} filed on {head.source.as_of}" if head.source.as_of else f"from {M.RANK_WORDS[0]}", f"as filed: {head.name}"]
    state = "ok"
    if not head.own:
        state = "check"
        flags.append("the filing's figure may be a subsidiary's or a partner's, not the company's own")
    if (row or {}).get("held_latest"):
        # theme_data.hold_suspect: a move too large to take as filed puts the latest figure itself in doubt
        state = "check"
        flags.append(f"held for checking: {row.get('held') or 'a move too large to take as filed'}")
    out = {"unit_sales": K.checked(FigureValue(key="unit_sales", value=head.value, unit="units", period=per, state=state, flags=flags,
                                               source=head.source))}
    yoy = (row or {}).get("change_year") if head is not None and row and head.name == row.get("metric") else None
    if isinstance(yoy, (int, float)) and not isinstance(yoy, bool):
        out["unit_sales_growth"] = K.checked(FigureValue(key="unit_sales_growth", value=float(yoy), unit="%", period=per, state=state,
                                                         flags=["on the same month a year before, as the filings state both"], source=head.source))
    else:
        why = (row or {}).get("held") or "no year-ago figure filed for the same measure"
        out["unit_sales_growth"] = FigureValue(key="unit_sales_growth", unit="%", period=per, state="unavailable", flags=[str(why)], source=head.source)
    # the shares of the total the same filing states for the same month: exports, electric vehicles (one figure each, never a guess between two)
    same = [m for m in biz if m.end == head.end and m.source.ref == head.source.ref and m.value < head.value
            and not re.search(r"domestic\s*(?:\+|and|&)\s*exports?|exports?\s*(?:\+|and|&)\s*domestic", m.name, re.I)]
    for key, rx, not_rx in (("export_units_share", r"\bexports?\b|international|overseas", r"\bdomestic\b(?!\s*\+)"),
                            ("ev_share", r"\bEVs?\b|electric", r"\bICE\b")):
        cand = [m for m in same if re.search(rx, m.name, re.I) and not re.search(not_rx, m.name, re.I)
                and (not m.segment or re.search(rx, m.segment, re.I))]           # a segment only where it names the same thing
        if len({m.value for m in cand}) > 1:
            cand = [m for m in cand if re.search(r"\btotal\b|\+", m.name, re.I)] or cand
        if len({m.value for m in cand}) == 1 and head.value > 0:
            m = cand[0]
            out[key] = K.checked(FigureValue(key=key, value=round(m.value / head.value * 100, 2), unit="%", period=per, state=state,
                                             source=head.source, flags=[f"worked out: {m.name} over {head.name}, both from one filing for {per.label}"]))
    # depth210: utility vehicles over the passenger vehicles sold at home, when the same filing states both for the month (never exports or
    # production, never a two-wheeler maker's or a truck maker's)
    uv = {m.value for m in same if re.fullmatch(r"(?:total )?(?:domestic )?(?:utility vehicles?|SUVs?|UVs?)(?: \(?UVs?\)?)?(?: sales)?(?: \(?domestic\)?)?", m.name.strip(), re.I)}
    pv = {m.value for m in same if _PV_HOME.search(m.name) and not re.search(r"\bLCV\b|\bOEM\b|commercial|export|\+", m.name, re.I)}
    if len(uv) == 1 and len(pv) == 1 and 0 < (u := uv.pop()) < (p := pv.pop()):
        out["uv_share"] = K.checked(FigureValue(key="uv_share", value=round(u / p * 100, 2), unit="%", period=per, state=state, source=head.source,
                                                flags=[f"worked out: utility vehicles over the passenger vehicles sold at home, both from one filing for {per.label}"]))
    return out


_PV_HOME = re.compile(r"domestic (?:passenger vehicles?|PVs?)\b|passenger vehicles?.{0,20}domestic", re.I)


# ---------- banks: CASA worked out on a matched period ----------
_AVG = re.compile(r"average|\bavg\b|daily", re.I)
_CASA_AMT = re.compile(r"\bCASA\b", re.I)
_DEPOSITS = re.compile(r"\bdeposits?\b", re.I)
_NOT_TOTAL_DEPOSITS = re.compile(r"\bCASA\b|current|saving|time|term|retail|fcnr|customer|bulk|wholesale|small business|book|cost", re.I)


def _casa_matched(ms: list[M.Measure]) -> FigureValue | None:
    money = K.Kpi("_", "", "", (), "₹ crore", 0, 1e12, "point", "", kind="money")
    casa = [(m, v) for m in ms if _CASA_AMT.search(m.name) and not _AVG.search(m.name) and not re.search(r"ratio|%|share", m.name, re.I)
            and (v := M.in_unit(money, m)) is not None]
    dep = [(m, v) for m in ms if _DEPOSITS.search(m.name) and not _AVG.search(m.name) and not _NOT_TOTAL_DEPOSITS.search(m.name)
           and (v := M.in_unit(money, m)) is not None]
    best = None
    for mc, c in casa:
        same = {round(d, 4) for md, d in dep if md.end == mc.end and md.end and md.source.ref == mc.source.ref and md.segment == mc.segment}
        if len(same) == 1 and (best is None or mc.end > best[0].end):
            d = same.pop()
            if d > 0 and c <= d:
                best = (mc, round(c / d * 100, 2))
    if best is None:
        return None
    m, v = best
    return K.checked(FigureValue(key="casa", value=v, unit="%", period=M.period_of(m), state="ok", source=m.source,
                                 flags=[f"worked out: CASA deposits over total deposits at {m.end.strftime('%b %Y')}, both from one filing"
                                        + (f" filed on {m.source.as_of}" if m.source.as_of else "")]))


# ---------- cement: EBITDA a tonne on a matched period ----------
_EBITDA = re.compile(r"^(?:consolidated |standalone |operating |reported )?EBITDA\b(?!.*(?:margin|per|/|%))", re.I)
_VOLUME = re.compile(r"volume|despatch|dispatch|cement sales|sales \(?(?:mn|million)", re.I)


def _tonnes(m: M.Measure) -> float | None:
    u = m.unit.lower()
    if re.search(r"(?:million|mn|mio)\s*(?:metric\s*)?(?:tonnes?|tons?|t)\b|\bmnt\b|\bmmt\b", u):
        return m.value * 1e6
    if re.search(r"lakh\s*(?:tonnes?|t)\b", u):
        return m.value * 1e5
    if re.fullmatch(r"\s*mt\s*", u):                 # "MT": a quarter's company volume in million tonnes is under 200, in tonnes far above
        return m.value * 1e6 if m.value < 200 else m.value
    if re.search(r"\btonnes?\b|\btons?\b", u):
        return m.value
    return None


def _cement_matched(ms: list[M.Measure]) -> FigureValue | None:
    money = K.Kpi("_", "", "", (), "₹ crore", 0, 1e12, "quarter", "", kind="money")
    best = None
    for me in ms:
        if not _EBITDA.search(me.name) or me.end is None or me.segment:
            continue
        e = M.in_unit(money, me)
        if e is None:
            continue
        vols = {round(t, 2) for mv in ms if mv.end == me.end and mv.span == me.span and mv.source.ref == me.source.ref and _VOLUME.search(mv.name)
                and not mv.segment and (t := _tonnes(mv)) is not None}
        if len(vols) == 1 and (best is None or me.end > best[0].end):
            t = vols.pop()
            if t > 0:
                best = (me, round(e * 1e7 / t, 1))
    if best is None:
        return None
    m, v = best
    return K.checked(FigureValue(key="cem_ebitda_t", value=v, unit="₹ a tonne", period=M.period_of(m), state="ok", source=m.source,
                                 flags=[f"worked out: EBITDA over cement sales volume, both of {M.period_of(m).label} in one document"]))


# ---------- a profile's measures from business updates (sector_ops.from_business) ----------
def _profile_from_business(family: str, symbol: str, region: str, row: dict | None) -> dict[str, FigureValue]:
    from ...intel import sector_ops
    from . import sector_kpis
    pid = sector_kpis.profile_for(family)
    if pid is None or not row:
        return {}
    figs = (sector_ops.from_business({"layers": [{"rows": [{**row, "symbol": symbol}]}]}, pid, region) or {}).get(symbol) or {}
    out = {}
    for k, f in figs.items():
        fv = sector_kpis.kpi_value(k, {x: y for x, y in f.items() if x != "_end"}, region)
        out[k] = fv.model_copy(update={"source": SourceRef(kind="business_update", ref=str(f.get("url") or ""), as_of=fv.source.as_of),
                                       "flags": [*fv.flags, f"from {M.RANK_WORDS[0]}"]})
    return out


# ---------- a profile's measures from the document read (data lane: intel/kpi_collect) ----------
def _profile_from_document(family: str, region: str, document: dict | None) -> dict[str, FigureValue]:
    """The sector_ops profile measures (metric_registry ids: operational beds, cement volume, capacity, utilisation, realisation...) a
    document read states, each already checked where it was read (kpi_collect.check_figure: its quote in the document, its period's
    column, its unit beside it) and kept with its registry id ("key") and its value in the registry's unit ("v"). The family's own
    catalogue KPIs are read by M.pick, never here; the newest period of each measure is taken; the range is sector_ops.RULES' (F7)."""
    from ...intel import sector_ops
    from . import sector_kpis
    pid = sector_kpis.profile_for(family)
    if pid is None or not isinstance(document, dict):
        return {}
    keys = set(sector_ops.MEASURES.get(pid, ())) - set(K.BY_KEY)
    out: dict[str, FigureValue] = {}
    for m in document.get("measures") or []:
        if not isinstance(m, dict) or m.get("key") not in keys or isinstance(m.get("v"), bool) or not isinstance(m.get("v"), (int, float)):
            continue
        s = m.get("source") or {}
        fv = sector_kpis.kpi_value(m["key"], {"v": m["v"], "period": m.get("label") or "", "url": s.get("url")}, region)
        if not fv.period.end:
            continue
        fv = fv.model_copy(update={"source": SourceRef(kind="document_read", ref=str(s.get("url") or s.get("title") or ""),
                                                       as_of=str(s.get("at") or "")[:10] or None),
                                   "flags": [*fv.flags, f"from {M.RANK_WORDS[2]}" + (f" filed on {str(s.get('at'))[:10]}" if s.get("at") else ""),
                                             f"as stated: {m.get('stated') or m.get('value')}"]})
        if _newer(fv, out.get(m["key"])):
            out[m["key"]] = fv
    for k, fv in _named_in_document(family, region, document, keys).items():
        if _newer(fv, out.get(k)):
            out[k] = fv
    return out


_KIND = {"rate": "rate_in", "million": "count"}


def _named_in_document(family: str, region: str, document: dict, keys: set) -> dict[str, FigureValue]:
    """depth210 (L&T's stored document read states "Order Book ₹ 7790 bn" and "Order Inflow ₹ 1080 bn", its page said neither was stored: these
    measures have no catalogue words, so only the collector's own figures, kept with their key, were read): a document read's measure whose whole
    name is a profile measure's (intel/kpi_rows.NAMES), in that measure's unit, of a stated period; the newest of each."""
    from types import SimpleNamespace
    from ...intel import kpi_collect, kpi_rows
    from . import sector_kpis
    items = {it.key: it for it in kpi_collect.PROFILE_ITEMS.get(family, ())}
    out: dict[str, FigureValue] = {}
    for m in M.from_document(document):
        k = "" if m.key or m.segment or m.end is None else kpi_rows.measure_of(m.name, family)
        if not k or k not in keys:
            continue
        it = items[k]
        v = M.in_unit(SimpleNamespace(kind=_KIND.get(it.kind, it.kind), unit="million" if it.kind == "million" else ""), m)
        if v is None:
            continue
        words = kpi_collect.label_words(m.end, m.span or "point")
        fv = sector_kpis.kpi_value(k, {"v": round(v, 4), "period": words, "url": m.source.ref}, region)
        fv = fv.model_copy(update={"source": m.source, "flags": [*fv.flags, f"from {M.RANK_WORDS[2]}" + (f" filed on {m.source.as_of}" if m.source.as_of else ""),
                                                               f"as stated: {m.name}"]})
        if _newer(fv, out.get(k)):
            out[k] = fv
    return out


# ---------- one company ----------
def checked_in(row, document, ops_figs, segments=None) -> str:
    parts = [w for w, have in (("its business updates", bool(row)), ("the sector measures of its investor presentations", bool(ops_figs)),
                               ("the read of its own documents", bool(document)), ("its reported revenue split", bool(segments))) if have]
    if not parts:
        return "none of its business updates, presentations or document reads is stored"
    return "looked for in " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])


def read_company(family: str, symbol: str, region: str = "IN", row: dict | None = None, document: dict | None = None,
                 ops_figs: dict | None = None, segments: list | None = None) -> dict[str, dict[str, FigureValue]]:
    """{bucket: {key: FigureValue}} for the family's KPIs (kpi_catalog.for_family) and its profile's business-update measures; every KPI of
    the family is present, as a figure or as not disclosed."""
    from . import segment_splits
    ms = M.from_business_row(row) + list(M.from_ops_figs(ops_figs).values()) + M.from_document(document)
    shares = segment_splits.share_kpis(segments or [], family)
    out: dict[str, dict[str, FigureValue]] = {}
    where = checked_in(row, document, ops_figs, segments)
    special = {}
    fam = str(family or "").strip().lower()
    if fam == "autos":
        special.update(_auto_units(row, ms))
    for kpi in K.for_family(fam):
        found = [special.get(kpi.key), M.pick(kpi, ms) if kpi.names and kpi.kind else None, (shares or {}).get(kpi.key)]
        if kpi.key == "casa":
            found.append(_casa_matched(ms))
        if kpi.key == "cem_ebitda_t":
            found.append(_cement_matched(ms))
        if kpi.key in (ops_figs or {}):
            from . import sector_kpis
            found.append(sector_kpis.kpi_value(kpi.key, ops_figs[kpi.key], region))
        out.setdefault(kpi.bucket, {})[kpi.key] = _best(found) or K.not_disclosed(kpi.key, where)
    for k, fv in _profile_from_business(fam, symbol, region, row).items():
        out.setdefault("ops", {}).setdefault(k, fv)
    for k, fv in _profile_from_document(fam, region, document).items():
        if _newer(fv, out.setdefault("ops", {}).get(k)):
            out["ops"][k] = fv
    return out


def rows_for(symbols: list[str], read) -> dict[str, dict]:
    """{symbol: business row} for a theme's members, read with `read(symbol)` (theme_routes.business_reader()), and held across them as the
    v1 section holds them (theme_data.hold_suspect: one filing read for two companies, a move more likely a misread than real)."""
    from ...intel import theme_data
    got = []
    for s in symbols:
        try:
            r = read(s)
        except Exception as e:                  # a store down is a data gap, never a failed build
            print("theme engine: business update not read:", s, type(e).__name__, str(e)[:100])
            continue
        if isinstance(r, dict) and r.get("value") is not None and r.get("period"):
            got.append({**r, "symbol": s})
    return {r["symbol"]: r for r in theme_data.hold_suspect(got)}


# ---------- into CompanyFigures ----------
def _newer(new: FigureValue, have: FigureValue | None) -> bool:
    """Whether `new` replaces `have`: anything replaces nothing, a figure replaces one without a value (a not-disclosed one), and between two
    figures the later period end does (on the same end, the one kept already stays)."""
    if have is None:
        return True
    if have.value is None:
        return new.value is not None
    if new.value is None:
        return False
    return (new.period.end or "") > (have.period.end or "")


def _best(found: list[FigureValue | None]) -> FigureValue | None:
    """The first of the candidates in their order (a filed figure, then a stated one, then one worked out on a matched period, then a
    presentation's) unless a later one is of a later period."""
    best = None
    for fv in found:
        if fv is not None and _newer(fv, best):
            best = fv
    return best


def merged(fig: CompanyFigures, got: dict[str, dict[str, FigureValue]]) -> CompanyFigures:
    """`fig` with the read KPIs in their buckets (ops.kpis, lender, insurer); a figure already there (a filed sector figure, a presentation's
    measure) is replaced only by a later period's."""
    ops = dict(fig.ops.kpis)
    lender, insurer = dict(fig.lender), dict(fig.insurer)
    for bucket, target in (("ops", ops), ("lender", lender), ("insurer", insurer)):
        for k, fv in (got.get(bucket) or {}).items():
            if _newer(fv, target.get(k)):
                target[k] = fv
    return fig.model_copy(update={"ops": fig.ops.model_copy(update={"kpis": dict(sorted(ops.items()))}), "lender": lender, "insurer": insurer})


__all__ = ["Period", "checked_in", "merged", "read_company", "rows_for"]
