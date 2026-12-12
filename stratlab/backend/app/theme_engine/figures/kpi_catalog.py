"""Release 3 (builder A): the sector KPIs the data readers write, as data: each KPI's FigureValue key, where in CompanyFigures it is kept
(its bucket), the lens families it is read for, its unit, its plausible range (F7) and how a filed measure's name says it.

This table is the readers' side of the interface with the lens library (lens/, builder B): a lens names a KPI by its key here. `interface()`
gives the table as plain data. Keys that metric_registry already has (casa, nim, vnb_margin, arpob, occupancy, cem_ebitda_t, mw_installed,
...) keep the registry's id and unit; the rest are new keys, never written into the registry (v1's decks read the registry).

F7: a figure outside its KPI's range is kept for display in state "check" with the flag "F7: outside ...", never counted. A KPI that none of
the sources the app holds states for a company is written as state "unavailable" with the flag NOT_DISCLOSED + where it was looked for: the
explicit "not disclosed" a lens shows instead of a blank."""
from __future__ import annotations

from typing import NamedTuple

from ..contracts import FigureValue, Period, SourceRef

NOT_DISCLOSED = "not disclosed"        # flags[0] of a KPI no source states: "not disclosed: <the sources checked>"


class Kpi(NamedTuple):
    key: str                    # the FigureValue key
    label: str
    bucket: str                 # where CompanyFigures keeps it: "ops" (ops.kpis), "lender", "insurer", "working_capital"
    families: tuple             # lens families (universe rules.json "families") it is read for; () every family
    unit: str                   # the FigureValue unit: "%", "days", "x", "units", "million", "₹", "₹ crore", "₹ a tonne", "MW", ...
    lo: float                   # plausible range (F7), in `unit`
    hi: float
    period: str                 # "month" | "quarter" | "year" | "point" (a level at a date)
    definition: str
    names: str = ""             # regex (case aside) on a filed measure's name that says this KPI
    not_names: str = ""         # ...and words that rule a name out
    kind: str = ""              # how a filed value is read: "pct", "count", "money" (₹ crore), "rate_in" (₹ per unit), "mw", "tonnes"
    registry: bool = False      # the key is a metric_registry id


WC = "working_capital"
KPIS = (
    # working capital (figures/working_capital: the page's kept Ratios table)
    Kpi("receivable_days", "Debtor days", WC, (), "days", 0, 400, "year", "Receivables over the year's sales, in days, as the source states it"),
    Kpi("inventory_days", "Inventory days", WC, (), "days", 0, 730, "year", "Inventory over the year's cost of sales, in days, as the source states it"),
    Kpi("payable_days", "Days payable", WC, (), "days", 0, 730, "year", "Trade payables over the year's purchases, in days, as the source states it"),
    Kpi("ccc", "Cash conversion cycle", WC, (), "days", -400, 1000, "year", "Debtor days plus inventory days less days payable, as the source states it"),
    Kpi("wc_days", "Working-capital days", WC, (), "days", -500, 1000, "year", "Working capital over the year's sales, in days, as the source states it"),
    Kpi("fixed_assets", "Fixed assets", WC, (), "", 0, 1e9, "year", "Fixed assets (net block) at the year's end, from the balance sheet"),
    Kpi("fixed_asset_turnover", "Fixed-assets turnover", WC, (), "x", 0, 50, "year", "The year's sales over the same year's fixed assets"),
    # autos: monthly unit sales (business updates filed with the exchange)
    Kpi("auto_units", "Units sold", "ops", ("autos",), "units", 1, 5e6, "month",
        "The company's total units sold (dispatched) in the month, as its monthly sales update files it; never production",
        kind="count"),
    Kpi("auto_units_yoy", "Units sold, on a year before", "ops", ("autos",), "%", -90, 300, "month",
        "The month's units sold against the same month a year earlier, as the filings state both"),
    # telecom
    Kpi("arpu", "ARPU (₹ a month)", "ops", ("telecom",), "₹", 50, 1000, "quarter", "Average revenue per user a month, as the company states it",
        r"\bARPU\b|average revenue per (?:user|subscriber|customer)", r"\bdata\b|enterprise|home|fibre|fiber|broadband|DTH|digital tv", "rate_in"),
    Kpi("subscribers", "Subscribers (million)", "ops", ("telecom",), "million", 0.1, 2000, "point", "Mobile subscribers (customers) at the period's end",
        r"(?:total |mobile |wireless )?(?:subscribers?|subscriber base|customer base|customers)\b",
        r"\bdata\b|postpaid|prepaid|4g|5g|home|fibre|fiber|broadband|DTH|enterprise|churn|addition|net add|per\b|arpu|smartphone", "count"),
    # durables and FMCG
    Kpi("volume_growth", "Volume growth", "ops", ("fmcg", "durables"), "%", -50, 60, "quarter",
        "Sales volume on the same period a year earlier, as the company states it",
        r"(?:underlying |domestic |sales |overall )?volume growth|\bUVG\b|\bvolumes? (?:grew|up|growth)", r"price|value growth|revenue", "pct"),
    # banks
    Kpi("casa", "CASA", "lender", ("banks",), "%", 5, 80, "point",
        "Current and savings account deposits over total deposits at the period's end, as the bank files them",
        r"\bCASA\b(?:\s*ratio|\s*%|\s*share|\s*\(overall\))?", r"average|\bavg\b", "pct", True),
    Kpi("nim", "NIM", "lender", ("banks",), "%", 1, 12, "quarter", "Net interest margin as the bank states it",
        r"net interest margin|\bNIM\b", r"core|ex-?|excluding", "pct", True),
    # insurers
    Kpi("vnb_margin", "VNB margin", "insurer", ("insurance",), "%", 5, 50, "year", "Value of new business over annualised premium equivalent",
        r"\bVNB margin|value of new business margin|new business margin", "", "pct", True),
    Kpi("vnb", "Value of new business", "insurer", ("insurance",), "₹ crore", 1, 1e6, "year", "Value of new business written in the period",
        r"\bVNB\b|value of new business", r"margin|growth|%", "money"),
    Kpi("ape", "APE", "insurer", ("insurance",), "₹ crore", 1, 1e7, "year", "Annualised premium equivalent of new business in the period",
        r"\bAPE\b|annuali[sz]ed premium equivalent", r"margin|growth|%|share", "money"),
    # NBFCs
    Kpi("aum", "Assets under management", "ops", ("nbfc",), "₹ crore", 10, 5e6, "point", "Loans under management at the period's end",
        r"assets under management|\bAUM\b", r"growth|yield|disburse|per\b|%", "money"),
    # cement: EBITDA a tonne, stated, or worked out only on a matched period (cement.py)
    Kpi("cem_ebitda_t", "EBITDA (₹ a tonne)", "ops", ("cement",), "₹ a tonne", 100, 6000, "quarter",
        "EBITDA over cement sales volume, both of the same period and the same document",
        r"EBITDA (?:per (?:tonne|ton|mt)\b|/ ?(?:t|tonne|ton|mt)\b|PMT\b)|EBITDA/t\b", "", "rate_in", True),
    # hospitals
    Kpi("arpob", "ARPOB (₹ a day)", "ops", ("hospitals",), "₹", 3000, 1e6, "quarter", "Average revenue per occupied bed a day",
        r"\bARPOB\b|average revenue per occupied bed", "", "rate_in", True),
    Kpi("occupancy", "Bed occupancy", "ops", ("hospitals",), "%", 10, 100, "quarter", "Occupied beds over operational beds",
        r"(?:bed )?occupancy(?: rate)?", r"room", "pct", True),
)
BY_KEY = {k.key: k for k in KPIS}


def for_family(family: str, bucket: str | None = None) -> list[Kpi]:
    """The KPIs read for one lens family (working capital is every family's and is not listed here)."""
    f = str(family or "").strip().lower()
    return [k for k in KPIS if k.bucket != WC and f in k.families and (bucket is None or k.bucket == bucket)]


def range_text(key: str) -> str:
    k = BY_KEY.get(key)
    if k is None:
        return ""
    return f"{k.lo:g} to {k.hi:g}%" if k.unit == "%" else f"{k.lo:g} to {k.hi:g} {k.unit}".rstrip()


def outside(key: str, value: float | None) -> bool:
    k = BY_KEY.get(key)
    return bool(k and value is not None and not (k.lo <= value <= k.hi))


def checked(fv: FigureValue) -> FigureValue:
    """F7: an "ok" figure outside its KPI's range becomes "check" (kept for display, never counted), flagged with the range."""
    if fv.state == "ok" and outside(fv.key, fv.value):
        return fv.model_copy(update={"state": "check", "flags": [*fv.flags, f"F7: outside the range {range_text(fv.key)}"]})
    return fv


def not_disclosed(key: str, checked_in: str, source: SourceRef | None = None) -> FigureValue:
    """A KPI none of the sources the app holds states for the company: "unavailable", said as not disclosed and where it was looked for."""
    k = BY_KEY.get(key)
    return FigureValue(key=key, unit=k.unit if k else "", state="unavailable", flags=[f"{NOT_DISCLOSED}: {checked_in}"],
                       source=source or SourceRef(kind="readers"), period=Period())


def interface() -> dict:
    """The KPI id -> FigureValue key table for the lens library: {"kpis": {key: {label, bucket, families, unit, range, period, definition,
    registry}}, "profiles": {family: {"profile", "keys"}}}. "profiles" are the sector_ops measures (metric_registry ids, in ops.kpis) a family
    with an operating profile also gets, from its presentations and its business updates (their ranges are sector_ops.RULES')."""
    from ...intel import sector_ops
    from .sector_kpis import FAMILY_PROFILE
    return {"kpis": {k.key: {"label": k.label, "bucket": k.bucket, "families": list(k.families), "unit": k.unit, "range": [k.lo, k.hi],
                             "period": k.period, "definition": k.definition, "registry": k.registry} for k in KPIS},
            "profiles": {f: {"profile": p, "keys": list(sector_ops.MEASURES.get(p, ()))} for f, p in sorted(FAMILY_PROFILE.items())}}
