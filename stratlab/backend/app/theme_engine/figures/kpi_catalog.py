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
    kind: str = ""              # how a filed value is read: "pct", "count", "money" (₹ crore), "rate_in" (₹ per unit), "usd_m" ($ million),
                                # "x", "gb", "days", "mtonnes", "msqft"; "" a segment-share KPI (its names are said by segment names)
    registry: bool = False      # the key is a metric_registry id
    of: str = ""                # a growth KPI: regex on the name of the measure whose year-on-year change it is (the change filed beside it)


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
    # autos: monthly unit sales (business updates filed with the exchange: sector_reads._autos)
    Kpi("unit_sales", "Units sold", "ops", ("autos",), "units", 1, 5e6, "month",
        "The company's total units sold (dispatched) in the month, as its monthly sales update files it; never production", kind="count"),
    Kpi("unit_sales_growth", "Units sold, on a year before", "ops", ("autos",), "%", -90, 300, "month",
        "The month's units sold against the same month a year earlier, as the filings state both"),
    Kpi("export_units_share", "Exports, share of units", "ops", ("autos",), "%", 0, 100, "month",
        "The month's exported units over its total units sold, both from one filing"),
    Kpi("ev_share", "Electric, share of units", "ops", ("autos", "auto_components"), "%", 0, 100, "month",
        "The month's electric vehicles sold over its total units sold, both from one filing; else the share the company states",
        r"\bEV (?:share|penetration|mix)|electric (?:vehicle )?(?:share|penetration|mix)|share of (?:EVs?|electric)", "", "pct"),
    Kpi("realisation", "Realisation (₹ a vehicle)", "ops", ("autos",), "₹", 10000, 1e8, "quarter", "Revenue a vehicle sold, as the company states it",
        r"(?:average )?reali[sz]ation(?: per (?:vehicle|unit))?|revenue per (?:vehicle|unit)|\bASP\b", r"growth|%", "rate_in"),
    # airlines
    Kpi("fuel_share", "Fuel, share of costs", "ops", ("airlines",), "%", 0, 80, "quarter", "Fuel costs over operating costs (or revenue), as stated",
        r"fuel (?:cost|expense)s?(?: as)?(?: a)? (?:%|share|percentage)|fuel (?:cost )?share", r"per\b|growth", "pct"),
    # telecom
    Kpi("arpu", "ARPU (₹ a month)", "ops", ("telecom",), "₹ a month", 50, 1000, "quarter", "Average revenue per user a month, as the company states it",
        r"\bARPU\b|average revenue per (?:user|subscriber|customer)", r"\bdata\b|enterprise|home|fibre|fiber|broadband|DTH|digital tv|growth", "rate_in"),
    Kpi("subscribers", "Subscribers (million)", "ops", ("telecom",), "million", 0.1, 2000, "point", "Mobile subscribers (customers) at the period's end",
        r"(?:total |mobile |wireless )?(?:subscribers?|subscriber base|customer base|customers)\b",
        r"\bdata\b|postpaid|prepaid|4g|5g|home|fibre|fiber|broadband|DTH|enterprise|churn|addition|net add|per\b|arpu|smartphone|growth", "count"),
    Kpi("subscriber_growth", "Subscriber growth", "ops", ("telecom",), "%", -50, 100, "quarter",
        "Subscribers against a year earlier, as the company states it (the change it files beside its subscriber count)",
        r"subscriber (?:base )?growth|growth in (?:subscribers|customers)", "", "pct",
        of=r"(?:total |mobile |wireless )?(?:subscribers?|subscriber base|customer base|customers)\b"),
    Kpi("data_per_user", "Data a user (GB a month)", "ops", ("telecom",), "GB a month", 0.5, 200, "quarter", "Mobile data used a user a month",
        r"data (?:usage|consumption|traffic)? ?per (?:user|customer|subscriber|sub)", "", "gb"),
    Kpi("churn", "Churn", "ops", ("telecom",), "%", 0, 20, "quarter", "Customers lost a month, as the company states it", r"\bchurn\b", "", "pct"),
    Kpi("tenancy", "Tenancy ratio", "ops", ("telecom",), "x", 1, 5, "point", "Tenants a tower, as the company states it", r"tenancy(?: ratio)?",
        "", "x"),
    # durables and FMCG
    Kpi("volume_growth", "Volume growth", "ops", ("fmcg", "durables"), "%", -50, 60, "quarter",
        "Sales volume on the same period a year earlier, as the company states it",
        r"(?:underlying |domestic |sales |overall )?volume growth|\bUVG\b|\bvolumes? (?:grew|up|growth)", r"price|value growth|revenue", "pct"),
    Kpi("ad_share", "Advertising, share of sales", "ops", ("fmcg", "durables"), "%", 0, 40, "year", "Advertising and promotion over sales",
        r"advertis\w*|\bA ?& ?P\b|\bad spend|brand (?:investment|spend)", r"growth", "pct"),
    Kpi("import_content", "Import content", "ops", ("durables",), "%", 0, 100, "year", "Imported materials and parts over material costs",
        r"import (?:content|dependence|share)|imported (?:content|components|parts)", "", "pct"),
    Kpi("rural_share", "Rural share of sales", "ops", ("fmcg",), "%", 0, 100, "year", "Rural sales over total sales",
        r"rural (?:share|contribution|sales share|mix)|share of rural", r"growth", "pct"),
    Kpi("gross_margin", "Gross margin", "ops", ("fmcg", "durables", "chemicals", "semiconductors"), "%", -50, 100, "quarter",
        "Revenue less material costs over revenue, as the company states it", r"gross (?:profit )?margin", "", "pct"),
    # banks
    Kpi("casa", "CASA", "lender", ("banks",), "%", 5, 80, "point",
        "Current and savings account deposits over total deposits at the period's end, as the bank files them",
        r"\bCASA\b(?:\s*ratio|\s*%|\s*share|\s*\(overall\))?", r"average|\bavg\b", "pct", True),
    Kpi("nim", "NIM", "lender", ("banks",), "%", 1, 12, "quarter", "Net interest margin as the bank states it",
        r"net interest margin|\bNIM\b", r"core|ex-?|excluding", "pct", True),
    # insurers
    Kpi("vnb_margin", "VNB margin", "insurer", ("insurance",), "%", 5, 50, "year", "Value of new business over annualised premium equivalent",
        r"\bVNB margin|value of new business margin|new business margin", "", "pct", True),
    Kpi("ape_growth", "APE growth", "insurer", ("insurance",), "%", -60, 200, "year",
        "Annualised premium equivalent against the same period a year earlier, as the company states it",
        r"\bAPE growth|growth in (?:APE|annuali[sz]ed premium)", "", "pct", of=r"\bAPE\b|annuali[sz]ed premium equivalent"),
    Kpi("vnb", "Value of new business", "insurer", ("insurance",), "₹ crore", 1, 1e6, "year", "Value of new business written in the period",
        r"\bVNB\b|value of new business", r"margin|growth|%", "money"),
    Kpi("ape", "APE", "insurer", ("insurance",), "₹ crore", 1, 1e7, "year", "Annualised premium equivalent of new business in the period",
        r"\bAPE\b|annuali[sz]ed premium equivalent", r"margin|growth|%|share", "money"),
    # NBFCs
    Kpi("aum", "Assets under management", "ops", ("nbfc",), "₹ crore", 10, 5e6, "point", "Loans under management at the period's end",
        r"assets under management|\bAUM\b", r"growth|yield|disburse|per\b|%", "money"),
    Kpi("aum_growth", "AUM growth", "ops", ("nbfc",), "%", -60, 300, "quarter", "Assets under management against a year earlier",
        r"\bAUM growth|growth in (?:AUM|assets under management)|loan book growth", "", "pct", of=r"assets under management|\bAUM\b"),
    Kpi("cost_of_funds", "Cost of funds", "ops", ("nbfc",), "%", 2, 20, "quarter", "Interest paid over average borrowings, as stated",
        r"cost of (?:funds|borrowings?)", r"change|bps", "pct"),
    Kpi("crar", "Capital adequacy (CRAR)", "ops", ("nbfc",), "%", 5, 100, "point", "Capital over risk-weighted assets, as stated",
        r"\bCRAR\b|capital adequacy|\bCAR\b", r"tier ?(?:1|i)\b|tier ?ii", "pct"),
    # cement: EBITDA a tonne, stated, or worked out only on a matched period (sector_reads._cement_matched)
    Kpi("cem_ebitda_t", "EBITDA (₹ a tonne)", "ops", ("cement",), "₹ a tonne", 100, 6000, "quarter",
        "EBITDA over cement sales volume, both of the same period and the same document",
        r"EBITDA (?:per (?:tonne|ton|mt)\b|/ ?(?:t|tonne|ton|mt)\b|PMT\b)|EBITDA/t\b", "", "rate_in", True),
    # hospitals
    Kpi("arpob", "ARPOB (₹ a day)", "ops", ("hospitals",), "₹", 3000, 1e6, "quarter", "Average revenue per occupied bed a day",
        r"\bARPOB\b|average revenue per occupied bed", "", "rate_in", True),
    Kpi("occupancy", "Bed occupancy", "ops", ("hospitals",), "%", 10, 100, "quarter", "Occupied beds over operational beds",
        r"(?:bed )?occupancy(?: rate)?", r"room", "pct", True),
    Kpi("alos", "Average length of stay", "ops", ("hospitals",), "days", 1, 15, "quarter", "Average days a patient stays",
        r"average length of stay|\bALOS\b", "", "days"),
    # presentations (document reads): the measures the lens files name for their families
    Kpi("capacity_util", "Capacity use", "ops", ("chemicals", "metals", "textiles"), "%", 0, 130, "quarter", "Output over capacity, as stated",
        r"capacity utili[sz]ation|utili[sz]ation of capacity|plant utili[sz]ation", "", "pct"),
    Kpi("cc_growth", "Constant-currency growth", "ops", ("it_services",), "%", -50, 200, "quarter",
        "Revenue growth in constant currency, as stated", r"constant currency|\bCC\b (?:revenue )?growth|\bCC terms", "", "pct"),
    Kpi("deal_wins", "Deal wins (TCV)", "ops", ("it_services",), "$ million", 1, 50000, "quarter", "Total contract value of deals won in the period",
        r"deal wins|\bTCV\b|total contract value|large deals?", r"growth|number|count", "usd_m"),
    Kpi("utilisation", "Utilisation", "ops", ("it_services",), "%", 30, 100, "quarter", "Billed staff over staff, as stated",
        r"utili[sz]ation", r"capacity", "pct"),
    Kpi("top10_share", "Top ten clients' share", "ops", ("it_services",), "%", 0, 100, "year", "The ten largest clients' share of revenue",
        r"top ?(?:10|ten) (?:clients?|customers?)", "", "pct"),
    Kpi("india_growth", "India growth", "ops", ("pharma",), "%", -50, 200, "quarter", "India sales against a year earlier, as stated",
        r"(?:india|domestic)(?: formulations?| business| sales)? growth", "", "pct", of=r"^(?:india|domestic)(?: formulations?| business)? (?:sales|revenue)"),
    Kpi("rd_share", "R&D, share of sales", "ops", ("pharma",), "%", 0, 50, "year", "Research and development spending over sales, as stated",
        r"\bR ?& ?D\b|research and development", r"growth|headcount|centres?", "pct"),
    Kpi("renewable_share", "Renewable share", "ops", ("power",), "%", 0, 100, "point", "Renewable capacity over total capacity, as stated",
        r"renewable (?:share|mix|portfolio share)|share of renewables?|\bRE share|non-fossil share", "", "pct"),
    Kpi("reit_occupancy", "Occupancy", "ops", ("reits",), "%", 30, 100, "point", "Leased space over leasable space, as stated",
        r"occupancy|\bleased\b|lease rate", r"cost", "pct"),
    Kpi("ss_noi_growth", "Same-store NOI growth", "ops", ("reits",), "%", -50, 60, "quarter", "Same-property net operating income on a year earlier",
        r"same[- ](?:store|property|center|centre) (?:cash )?NOI", "", "pct"),
    Kpi("nrr", "Net revenue retention", "ops", ("software",), "%", 50, 200, "quarter", "Revenue from last year's customers over last year's",
        r"net (?:revenue|dollar|expansion) retention|\bNRR\b|\bNDR\b", "", "pct"),
    Kpi("book_to_bill", "Book-to-bill", "ops", ("semiconductors",), "x", 0.1, 5, "quarter", "Orders over billings, as stated",
        r"book[- ]to[- ]bill", "", "x", True),
    Kpi("ebitda_t", "EBITDA (₹ a tonne)", "ops", ("metals",), "₹ a tonne", -20000, 100000, "quarter", "EBITDA a tonne sold, as stated",
        r"EBITDA (?:per (?:tonne|ton|mt)\b|/ ?(?:t|tonne|ton|mt)\b|PMT\b)|EBITDA/t\b", "", "rate_in"),
    Kpi("sales_volume", "Sales volume (million tonnes)", "ops", ("metals",), "million tonnes", 0.001, 500, "quarter", "Tonnes sold, as stated",
        r"sales volume|despatch\w*|dispatch\w*|deliveries", r"growth|%", "mtonnes"),
    Kpi("area_sold", "Area sold (million sq ft)", "ops", ("real_estate",), "million sq ft", 0.01, 100, "quarter", "Area booked, as stated",
        r"area sold|sales (?:area|volume)|area booked", r"growth", "msqft"),
    # a company's reported revenue split by segment (segment_splits.share_kpis): the share of its revenue its segments of each kind hold
    Kpi("us_share", "US share of revenue", "ops", ("pharma",), "%", 0, 100, "year", "Revenue from the US over revenue, from the reported split",
        r"\bUS\b|\bUSA\b|United States|North America", r"non-?US|ex-?US"),
    Kpi("india_share", "India share of revenue", "ops", ("pharma",), "%", 0, 100, "year", "Revenue from India over revenue, from the reported split",
        r"\bIndia\b|domestic", r"ex-?India|outside India"),
    Kpi("export_share", "Exports, share of revenue", "ops", ("auto_components", "chemicals", "textiles"), "%", 0, 100, "year",
        "Revenue from exports over revenue, from the reported split", r"exports?|international|overseas|outside India", r"\bimport"),
    Kpi("oem_share", "OEM share of revenue", "ops", ("auto_components",), "%", 0, 100, "year", "Revenue from vehicle makers over revenue, from the reported split",
        r"\bOEMs?\b|original equipment", r"after-?market|replacement"),
    Kpi("rental_share", "Rental share of revenue", "ops", ("real_estate",), "%", 0, 100, "year", "Rent and annuity income over revenue, from the reported split",
        r"rental|leasing|annuity|commercial (?:assets|portfolio)", ""),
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
