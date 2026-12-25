"""cdeck1a: made-up company inputs for the company engine's phase 1 tests (no network, no store): a whole Screener page of 12 years on
both bases, and the capture shape (company-inputs/1) around it. Every number is chosen so a test can work its answer out by hand."""
from __future__ import annotations

import copy
import gzip
import json
from pathlib import Path

GOLDEN = Path(__file__).resolve().parents[1] / "golden_company"
YEARS = [f"Mar {y}" for y in range(2015, 2027)]                 # 12 years, Mar 2015 .. Mar 2026


def table(cols, rows):
    return {"cols": list(cols), "rows": {k: list(v) for k, v in rows.items()}}


def screener_page(scale: float = 1.0, basis: str = "consolidated", lender: bool = False, years=YEARS) -> dict:
    """A whole Screener page (intel/screener.parse's shape): sales 100, 110, 120, ... (x scale), net profit a tenth of sales, net worth
    500 + 10 a year, borrowings 200, CFO 12 a year more than profit, the Ratios table's days constant, 13 quarters and 12 holdings."""
    n = len(years)
    cols = list(years) + ["TTM"]
    sales = [round((100 + 10 * i) * scale, 2) for i in range(n)]
    profit = [round(s / 10, 2) for s in sales]
    pl = {"Sales +": sales + [sales[-1]], "Expenses +": [round(s * 0.8, 2) for s in sales] + [None],
          "Operating Profit": [round(s * 0.2, 2) for s in sales] + [None], "OPM %": [20.0] * n + [20.0],
          "Other Income +": [2.0] * n + [2.0], "Interest": [4.0] * n + [4.0], "Depreciation": [5.0] * n + [5.0],
          "Profit before tax": [round(p / 0.75, 2) for p in profit] + [None], "Tax %": [25.0] * n + [25.0],
          "Net Profit +": profit + [profit[-1]], "EPS in Rs": [round(p / 10, 4) for p in profit] + [None],
          "Dividend Payout %": [30.0] * n + [None]}
    if lender:
        pl = {"Revenue +": sales + [sales[-1]], "Interest": [round(s * 0.5, 2) for s in sales] + [None],
              "Expenses +": [round(s * 0.3, 2) for s in sales] + [None], "Financing Profit": [round(s * 0.2, 2) for s in sales] + [None],
              "Financing Margin %": [20.0] * n + [None], "Other Income +": [2.0] * n + [None], "Depreciation": [1.0] * n + [None],
              "Profit before tax": [round(p / 0.75, 2) for p in profit] + [None], "Tax %": [25.0] * n + [None],
              "Net Profit +": profit + [profit[-1]], "EPS in Rs": [round(p / 10, 4) for p in profit] + [None]}
    balance = {"Equity Capital": [10.0] * n, "Reserves": [490.0 + 10 * i for i in range(n)], "Borrowings +": [200.0] * n,
               "Other Liabilities +": [100.0] * n, "Fixed Assets +": [300.0 + 20 * i for i in range(n)], "CWIP": [30.0] * n,
               "Investments": [50.0] * n, "Other Assets +": [400.0] * n}
    cashflow = {"Cash from Operating Activity +": [p + 12 for p in profit], "Cash from Investing Activity +": [-25.0] * n,
                "Cash from Financing Activity +": [-10.0] * n}
    ratios = {"Debtor Days": [40.0] * n, "Inventory Days": [60.0] * n, "Days Payable": [30.0] * n, "Cash Conversion Cycle": [70.0] * n,
              "Working Capital Days": [50.0] * n, "ROCE %": [15.0] * n}
    qcols = [f"{m} {y}" for y in (2023, 2024, 2025, 2026) for m in ("Mar", "Jun", "Sep", "Dec")][2:15]     # Sep 2023 .. Sep 2026
    qs = [round((25 + i) * scale, 2) for i in range(len(qcols))]
    quarters = {"Sales +": qs, "OPM %": [20.0] * len(qcols), "Other Income +": [0.5] * len(qcols),
                "Net Profit +": [round(q / 10, 2) for q in qs], "EPS in Rs": [round(q / 100, 4) for q in qs]}
    hcols = qcols[-12:]
    holding = {"Promoters +": [50.0] * 12, "FIIs +": [20.0] * 12, "DIIs +": [15.0] * 12, "Public +": [15.0] * 12,
               "No. of Shareholders": [100000.0] * 12}
    return {"name": "Example Ltd", "basis": basis, "bank": lender, "unit": "₹ crore", "industry_path": ["Healthcare", "Hospital"],
            "about": "Example runs hospitals and diagnostic centres.", "url": "https://www.screener.in/company/EXAMPLE/",
            "fetched_at": "2026-12-10T10:00+00:00",
            "pl": table(cols, pl), "balance": table(years, balance), "cashflow": table(years, cashflow), "ratios_table": table(years, ratios),
            "quarters": table(qcols, quarters), "shareholding": table(hcols, holding), "ratios": {"Market Cap": 1000}}


def long_piece(other: bool = True) -> dict:
    """The long piece figures/keep.py keeps of screener_page(), with the standalone page (half the sales) beside it."""
    from app.company_engine.figures import keep
    o = screener_page(scale=0.5, basis="standalone") if other else None
    return keep.piece_of(screener_page(), "IN", "EXAMPLE", o, kept_at="2026-12-10T10:00+00:00")


def capture(symbol: str = "EXAMPLE", region: str = "IN", long_piece: dict | None = None, page: dict | None = None,
            themes=None, industry=("Healthcare Services", "Hospital"), peers=None) -> dict:
    """The capture shape around a page: the stored page facts (5 years), and the long piece or the in-memory page when given."""
    years = [{"year": f"Mar {y}", "sales": 100.0 + 10 * (y - 2015), "profit": 10.0 + (y - 2015), "worth": 500.0 + 10 * (y - 2015),
              "debt": 200.0, "cfo": 22.0 + (y - 2015), "opm": 20.0, "roe": 2.0} for y in range(2022, 2027)]
    pf = {"symbol": symbol, "region": region, "name": "Example Ltd", "exchange": "NSE", "industry": list(industry), "basis": "consolidated",
          "unit": "₹ crore", "currency": "INR", "built_at": "2026-12-10T10:00:00+00:00", "price": 100.0, "price_at": "2026-12-15",
          "high52": 120.0, "low52": 80.0, "years": years, "v": 11,
          "quarters": [{"quarter": q, "sales": 30.0 + i, "profit": 3.0 + i / 10} for i, q in enumerate(("Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"))]}
    return {"schema": "company-inputs/1", "source": "admin", "region": region, "symbol": symbol, "as_of": "2026-12-16", "page_facts": pf,
            "quarters": pf["quarters"], "long": {"page": page, "basis": (page or {}).get("basis")} if page else None, "long_piece": long_piece,
            "shareholding": {"categories": None, "named": None}, "deals": None, "report_card": None, "business": None, "segments": None,
            "kpi_collect": None, "sector_metrics": None,
            "filings": {"page": [], "red_flags": [], "documents": [], "results": {"past": ["2026-11-04", "2026-08-12"], "calendar": {}}},
            "prices": {"bars": None}, "peers": peers, "themes": list(themes or [])}


def golden(slug: str) -> dict:
    with gzip.open(GOLDEN / slug / "inputs.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def slugs() -> list[str]:
    d = json.loads((GOLDEN / "companies.json").read_text(encoding="utf-8"))
    return [c["slug"] for c in d["companies"]]


def companies() -> dict[str, dict]:
    d = json.loads((GOLDEN / "companies.json").read_text(encoding="utf-8"))
    return {c["slug"]: c for c in d["companies"]}


def fresh(x):
    return copy.deepcopy(x)


# Release 236: the captures were taken when an Indian company's capital spending was worked out from its balance sheet, so none holds the filed line.
# Two of them are given it here, as the source's breakdown of cash from investing states it (Mar 2016 to Mar 2026); the rest show a company with none
FILED_CAPEX = {"maruti": (2469, 3391, 3912, 4872, 3437, 2370, 3459, 8065, 9200, 10621, 10398),
               "tcs": (1987, 1989, 1862, 2231, 3249, 3176, 2995, 3100, 2674, 3937, 4146)}


def golden_with_capex(slug):
    g = golden(slug)
    held = {f"Mar {2016 + i}": -float(v) for i, v in enumerate(FILED_CAPEX.get(slug, ()))}
    if held:
        t = _tables(g)["cashflow"]
        t["rows"]["Capex"] = [held.get(c) for c in t["cols"]]
    return g


def _tables(g):
    return g["long_piece"]["tables"] if isinstance(g.get("long_piece"), dict) else g["long"]["page"]
