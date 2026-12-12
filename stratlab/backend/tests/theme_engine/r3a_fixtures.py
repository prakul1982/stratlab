"""Release 3 builder A: fixtures for the data readers' tests, in the shapes the app stores (no network).

- PAGE: a fundamentals page as the source parser gives it (its Ratios, balance-sheet and profit-and-loss tables).
- *_ROW: business-update rows as theme_routes.business_reader gives them (the headline and the latest of each measure), copied in shape (and,
  for the banks and Alkem, in figures) from the golden captures' business sections.
- DOC_*: a company's stored document read (deepdive.stored(sym)["business"]): its industry measures as the read keeps them.
- golden_inputs(slug): every KPI the readers write for a golden theme's counted members from what its capture stores (the business section's
  rows and the dive's sector operating measures), {key: [FigureValue]}."""
from __future__ import annotations

from functools import lru_cache

YEARS = ["Mar 2021", "Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
PAGE = {
    "name": "Acme Industries Ltd",
    "ratios_table": {"cols": YEARS, "rows": {"Debtor Days": [38, 40, 42, 45, 47, 50], "Inventory Days": [80, 85, 90, 95, 100, 900],
                                             "Days Payable": [50, 52, 54, 56, 58, 60], "Cash Conversion Cycle": [68, 73, 78, 84, 89, 55],
                                             "Working Capital Days": [20, 22, 24, 26, 28, 30], "ROCE %": [15, 16, 17, 18, 19, 20]}},
    "balance": {"cols": YEARS, "rows": {"Equity Capital": [10] * 6, "Reserves": [500, 550, 600, 650, 700, 800], "Fixed Assets +": [300, 320, 340, 360, 380, 400]}},
    "pl": {"cols": [*YEARS, "TTM"], "rows": {"Sales +": [1000, 1200, 1400, 1600, 1800, 2000, 2100], "Net Profit +": [80, 90, 100, 110, 120, 130, 140]}},
}

_M = "https://nsearchives.nseindia.in/corporate/MARUTI_01122026122054_STxIntimation_Sales_Nov2026.pdf"
AUTO_ROW = {"metric": "Total sales", "unit": "units", "span": "month", "step": "month", "period": "2026-11", "value": 235478.0, "prev": 276120.0,
            "year_ago": 229021.0, "change_prev": -14.7, "change_year": 2.8, "filed": "2026-12-01", "url": _M, "page": 2, "exchange": "NSE",
            "points": [], "measures": [
                {"metric": "Production: Grand Total", "segment": None, "unit": "units", "span": "month", "own": True, "period": "2026-11",
                 "value": 205826.0, "filed": "2026-12-01", "quote": "Grand Total 205,826", "page": 2, "url": _M},
                {"metric": "Total sales", "segment": None, "unit": "units", "span": "month", "own": True, "period": "2026-11", "value": 235478.0,
                 "filed": "2026-12-01", "quote": "Total sales 235,478", "page": 2, "url": _M},
                {"metric": "Passenger cars", "segment": None, "unit": "units", "span": "month", "own": True, "period": "2026-11", "value": 93073.0,
                 "filed": "2026-12-01", "quote": "Passenger cars 93,073", "page": 2, "url": _M}]}


def _m(metric, value, unit, period="2026-09", span="quarter", url="b", filed="2026-10-04"):
    return {"metric": metric, "segment": None, "unit": unit, "span": span, "own": True, "period": period, "value": value, "filed": filed,
            "quote": f"{metric} {value}", "page": 1, "url": url}


def _row(measures):
    h = measures[0]
    return {"metric": h["metric"], "unit": h["unit"], "span": h["span"], "step": h["span"], "period": h["period"], "value": h["value"],
            "prev": None, "year_ago": None, "change_prev": None, "change_year": None, "filed": h["filed"], "url": h["url"], "page": 1,
            "exchange": "NSE", "points": [], "measures": measures}


BANK_ROW = _row([_m("Period end deposits", 33275.0, "₹ billion"), _m("Average deposits", 31665.0, "₹ billion"),
                 _m("Period end CASA deposits", 10520.0, "₹ billion"), _m("Average CASA deposits", 9712.0, "₹ billion"),
                 _m("Period end time deposits", 22755.0, "₹ billion")])
BANK_STATED_ROW = _row([_m("Gross advances", 109519.0, "₹ crore"), _m("Total deposits", 137258.0, "₹ crore"), _m("CASA", 43310.0, "₹ crore"),
                        _m("CASA ratio", 31.55, "%")])
CEMENT_ROW = _row([_m("EBITDA", 1200.0, "₹ crore", url="c"), _m("Sales volume", 9.5, "million tonnes", url="c")])
ALKEM_ROW = _row([_m("Total Revenue from Operations", 45520.0, "₹ million"), _m("India sales", 30275.0, "₹ million"),
                  _m("International sales", 14540.0, "₹ million"), _m("US sales", 7830.0, "₹ million"), _m("Non-US sales", 6710.0, "₹ million"),
                  _m("Biotech sales", 704.0, "₹ million"), _m("EBITDA", 10252.0, "₹ million")])

_DOC = {"title": "Q2 FY27 investor presentation", "at": "2026-10-28", "url": "d", "kind": "presentation"}
DOC_TELECOM = {"measures": [
    {"name": "ARPU", "value": "₹ 256", "period": "Q2 FY27", "change": None, "quote": "ARPU of ₹ 256", "source": _DOC},
    {"name": "Subscribers", "value": "43.3 crore", "period": "Q2 FY27", "change": None, "quote": "43.3 crore customers", "source": _DOC},
    {"name": "Postpaid subscribers", "value": "2.6 crore", "period": None, "change": None, "quote": "2.6 crore postpaid", "source": _DOC}],
    "segments": [{"name": "Mobile services India", "share_pct": 62.0}], "sources": [_DOC]}
DOC_INSURER = {"measures": [
    {"name": "VNB margin", "value": "25.5%", "period": "H1 FY27", "quote": "VNB margin 25.5%", "source": _DOC},
    {"name": "VNB", "value": "₹ 1,800 crore", "period": "H1 FY27", "quote": "VNB ₹ 1,800 crore", "source": _DOC},
    {"name": "APE", "value": "₹ 7,200 crore", "period": "H1 FY27", "quote": "APE ₹ 7,200 crore", "source": _DOC}]}


@lru_cache(maxsize=None)
def golden_reads(slug: str) -> tuple[dict, dict]:
    """({symbol: {bucket: {key: FigureValue}}}, {symbol: [Segment]}): what the readers write for a golden theme's counted members from what
    its capture stores (the business section's rows, held across the members as v1 holds them, and the dive's sector operating measures),
    each layer read through the lens the model applies to it."""
    from app.theme_engine.figures import sector_reads, segment_splits
    from app.theme_engine.lens import library
    from tools import golden as G
    d = G.inputs(slug)
    mem, _ = G.membership_of(d)
    fam = {x.id: library.family_for(x, mem.name)[0] or x.family for x in mem.layers}
    b = d.get("business") or {}
    every = {r["symbol"]: r for g in (b.get("layers") or []) + (b.get("subs") or []) for r in g.get("rows") or []}
    members = [dc for dc in mem.decisions if dc.role in ("core", "conglomerate_segment")]
    rows = sector_reads.rows_for([dc.symbol for dc in members], every.get)
    ops: dict = {}
    for prof in ((((d.get("dive") or {}).get("sections") or {}).get("ops") or {}).get("profiles") or {}).values():
        for s, f in (prof.get("figs") or {}).items():
            ops.setdefault(s, {}).update(f)
    reads, splits = {}, {}
    for dc in members:
        split = segment_splits.from_business_row(rows.get(dc.symbol))
        if split:
            splits[dc.symbol] = split
        reads[dc.symbol] = sector_reads.read_company(fam.get(dc.layer_id or "", ""), dc.symbol, d["region"], rows.get(dc.symbol), None,
                                                     ops.get(dc.symbol), split)
    return reads, splits


@lru_cache(maxsize=None)
def golden_inputs(slug: str) -> dict:
    """{key: [FigureValue]} over a golden theme's members (golden_reads)."""
    out: dict = {}
    for got in golden_reads(slug)[0].values():
        for kv in got.values():
            for k, fv in kv.items():
                out.setdefault(k, []).append(fv)
    return out
