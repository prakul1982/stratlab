"""rel247: an airline with a loss in its latest year, built as the live engine builds it (inputs -> model -> gates -> deck), from the figures
its own deck printed on 25 Dec 2026 and its page and closes of 24 Dec. Three states of it: `thin` as that deck was (no closes, no market
value), `full` with ten years of closes and a market value, and `young` with its last three years only."""
from __future__ import annotations

import functools
import json
from pathlib import Path

from app.company_engine import contracts as K
from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.gates import company as GC
from app.company_engine.model import build as MB
from tests.company_engine import deck241_fixtures as FX
from tests.company_engine.fake_company import kpi

YEARS = [f"Mar {y}" for y in range(2017, 2027)]
QS = ["Dec 2023", "Mar 2024", "Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
PL = {
    "Sales": [18580, 23021, 28497, 35756, 14641, 25931, 54446, 68904, 80803, 84962],
    "Expenses": [16362, 19991, 28646, 31666, 14626, 25356, 47915, 52548, 62701, 72925],
    "Operating Profit": [2219, 3030, -149, 4090, 14, 575, 6531, 16356, 18102, 12037],
    "OPM %": [11.9, 13.2, -0.5, 11.4, 0.1, 2.2, 12.0, 23.7, 22.4, 14.2],
    "Other Income": [789, 947, 1325, 1531, 1037, 726, 1435, 2327, 3295, 2755],
    "Interest": [406, 413, 563, 1902, 2170, 2386, 3168, 4208, 5124, 5944],
    "Depreciation": [457, 437, 760, 3974, 4699, 5069, 5103, 6426, 8680, 10808],
    "Profit before tax": [2144, 3127, -147, -256, -5818, -6154, -304, 8049, 7593, -1960],
    "Tax %": [23.0, 28.0, -207.0, -9.0, 0.0, 0.0, 0.0, -2.0, 4.0, 22.0],
    "Net Profit": [1659, 2242, 157, -234, -5806, -6162, -306, 8172, 7258, -2394],
    "EPS in Rs": [45.90, 58.33, 4.09, -6.07, -150.85, -159.94, -7.93, 211.73, 187.84, -61.87],
    "Dividend Payout %": [74.0, 10.0, 122.0, 0, 0, 0, 0, 0, 5.0, 0],
}
BALANCE = {
    "Equity Capital": [361, 384, 384, 385, 385, 385, 386, 386, 386, 387],
    "Reserves": [3418, 6693, 6561, 5493, -274, -6373, -6638, 1610, 8982, 6584],
    "Borrowings": [2596, 2254, 2429, 22719, 29860, 36878, 44860, 51280, 66810, 77749],
    "Other Liabilities": [8834, 11798, 15651, 13504, 13081, 15073, 20562, 28948, 39666, 51282],
    "Fixed Assets": [3794, 4579, 5662, 16779, 18817, 21284, 27658, 36154, 51782, 63157],
    "CWIP": [25, 32, 24, 140, 72, 125, 21, 1, 3, 59],
    "Investments": [3713, 6344, 6517, 9499, 7339, 8106, 11558, 16546, 26093, 27675],
    "Other Assets": [7677, 10174, 12824, 15682, 16823, 16447, 19933, 29524, 37966, 45111],
}
CASHFLOW = {
    "Cash from Operating Activity": [3782, 3903, 3176, 6972, -1614, 2091, 12728, 21218, 24151, 23470],
    "Cash from Investing Activity": [-3033, -4151, -2526, -4574, 3179, 1504, -4043, -11812, -12758, -1943],
    "Cash from Financing Activity": [-1401, 766, -592, -2407, -1775, -3088, -8432, -9979, -11015, -21276],
    "Capex": [None, -1229, -1835, -15207, -6669, -7589, -11373, -14902, -24310, -22239],
}
RATIOS = {"Debtor Days": [3, 4, 5, 3, 5, 5, 3, 3, 3, 3], "Cash Conversion Cycle": [3, 4, 5, 3, 5, 5, 3, 3, 3, 3],
          "ROCE %": [None, 40.0, 0.0, 5.0, -14.0, -13.0, 7.0, 24.0, 17.0, 5.24]}
QUARTERS = {
    "Sales": [19452, 17825, 19571, 16970, 22111, 22152, 20496, 18555, 23472, 22438, 24584, 23364],
    "Net Profit": [2998, 1895, 2729, -987, 2449, 3068, 2176, -2582, 549, -2537, -238, -1879],
    "OPM %": [26.0, 22.0, 26.0, 10.0, 23.0, 27.0, 26.0, 3.1, 23.0, 3.6, 13.0, 8.0],
    "Other Income": [610, 680, 678, 789, 882, 946, 1046, 1044, -478, 1142, 1030, 948],
    "EPS in Rs": [77.68, 49.09, 70.70, -25.54, 63.38, 79.38, 56.31, -66.79, 14.22, -65.60, -6.14, -48.58],
}
HOLDERS = {
    "Promoters": [49.3, 49.3, 43.5, 41.6, 41.6, 41.6, 41.6, 41.57], "FIIs": [24.8, 25.1, 27.3, 28.4, 25.0, 21.6, 20.3, 19.9],
    "DIIs": [21.1, 20.7, 24.0, 24.6, 28.1, 31.1, 31.9, 33.27], "Government": [0.04] * 8, "Public": [4.7, 4.9, 5.1, 5.3, 5.3, 5.6, 6.2, 5.23],
    "No. of Shareholders": [None, None, 303062, 316246, 387056, 402483, 374212, 362742],
}
NAMED = [["Interglobe Enterprises Private Limited", "Company", "promoter", 0, 35.7], ["ICICI Prudential Mutual Fund - ICICI Prudential Nifty 500 Index Fund",
          "Mutual fund", "public", 0, 5.8], ["Rakesh Gangwal", "Foreign individual", "promoter", 0, 4.5],
         ["HDFC Mutual Fund - HDFC NIFTY500 Multicap 50:25:25 Index Fund", "Mutual fund", "public", 0, 4.3],
         ["SBI Aggressive Hybrid Fund", "Mutual fund", "public", 0, 3.6], ["Government of Singapore", "Foreign portfolio investor", "public", 0, 2.0],
         ["Westbridge AIF I", "Alternative investment fund", "public", 0, 1.7]]
FILINGS = [("2026-12-24", "Action(s) taken or orders passed"), ("2026-12-22", "Action(s) taken or orders passed"),
           ("2026-12-18", "Clarification of a news report: News Verification"),
           ("2026-12-04", "Analyst or investor meeting: Analysts/Institutional Investor Meet/Con."), ("2026-12-02", "Action(s) taken or orders passed"),
           ("2026-11-04", "Earnings call: Analysts/Institutional Investor Meet/Con.")]
RESULTS = ["2026-10-29", "2026-07-23", "2026-05-29", "2026-01-22", "2025-11-04", "2025-07-30"]
KPIS = [("plf", "Passenger load factor", "%", 84.6, 80.3), ("yield", "Yield", "₹ a km", 5.0, 6.3), ("capacity", "Capacity (ASKs)", "billion", 42.3, 40.8),
        ("rask", "RASK", "₹ a seat km", 5.0, 5.8), ("cask", "CASK", "₹ a seat km", 5.1, 6.2), ("cask_ex_fuel", "CASK, fuel aside", "₹ a seat km", 3.6, 3.8)]
# symbol: name, (market value, growth, EBITDA margin, net margin, ROCE, ROE, P/E, P/B, EV/EBITDA)
PEERS = {
    "DELHIVERY": ("Delhivery Ltd", (34448, 23.6, 6.1, 1.5, 1.0, 1.6, None, 3.5, 55.5)),
    "CONCOR": ("Container Corporation of India Ltd", (30465, 7.2, 21.5, 13.7, 12.6, 9.8, 25.0, 2.3, 14.3)),
    "GESHIP": ("Great Eastern Shipping Company Ltd", (22216, 10.1, 58.2, 54.4, 15.8, 18.9, 5.0, 1.2, 5.3)),
    "SHADOWFAX": ("Shadowfax Technologies Ltd", (18509, 55.4, 5.3, 2.7, 10.0, 10.4, 79.7, 9.8, 82.0)),
    "SHREEJISPG": ("Shreeji Shipping Global Ltd", (15292, None, 30.0, 21.6, 27.9, 29.9, 99.4, 17.4, 71.7)),
    "BLUEDART": ("Blue Dart Express Ltd", (10786, 13.3, 15.5, 4.0, 15.8, 14.8, 34.8, 5.6, 12.4)),
    "SCI": ("Shipping Corporation of India Ltd", (10128, 9.3, 37.8, 23.4, 13.9, 15.5, 5.1, 1.0, 5.6)),
    "BLACKBUCK": ("Blackbuck Ltd", (9422, -5.5, 25.6, 24.5, 12.8, 12.0, 52.5, 6.4, 50.6)),
    "TCI": ("Transport Corporation of India Ltd", (5643, 11.9, 10.6, 9.4, 19.4, 19.5, 12.5, 2.1, 11.5)),
    "VRLLOG": ("VRL Logistics Ltd", (5408, 12.8, 20.4, 7.4, 18.3, 21.3, 16.9, 4.1, None)),
}
PEER_KEYS = (("cap", "₹ crore"), ("sales_cagr_5y", "%"), ("ebitda_margin", "%"), ("net_margin", "%"), ("roce", "%"), ("roe", "%"), ("pe", "x"),
             ("pb", "x"), ("ev_ebitda", "x"))


def _t(cols, rows, last: int = 0):
    n = last or len(cols)
    return {"cols": list(cols)[-n:], "rows": {k: [None if x is None else float(x) for x in v[-n:]] for k, v in rows.items()}}


def inputs(full: bool = True, years: int = 10) -> dict:
    pl = {k: v for k, v in PL.items()}
    tables = {"pl": _t(YEARS, pl, years), "balance": _t(YEARS, BALANCE, years), "cashflow": _t(YEARS, CASHFLOW, years),
              "ratios_table": _t(YEARS, RATIOS, years), "quarters": _t(QS, QUARTERS), "shareholding": _t(QS[-8:], HOLDERS)}
    piece = {"schema": "company-long/1", "region": "IN", "symbol": "INDIGO", "name": "Interglobe Aviation Ltd", "basis": "consolidated", "basis_note": "",
             "bank": False, "unit": "₹ crore", "industry_path": ["Services", "Transport Services", "Airline"], "restated": [], "tables": tables,
             "kept_at": "2026-12-24T12:00+00:00", "fetched_at": "2026-12-24T12:00+00:00", "hash": "sha256:rel247", "about": "", "other": None,
             "standalone": None, "url": "https://www.screener.in/company/INDIGO/consolidated/"}
    pf = {"symbol": "INDIGO", "region": "IN", "name": "Interglobe Aviation Ltd", "exchange": "NSE", "industry": ["Services", "Airline"],
          "basis": "consolidated", "unit": "₹ crore", "currency": "INR", "built_at": "2026-12-24T12:00:00+00:00", "price": 5300.0,
          "price_at": "2026-12-24", "price_basis": "close", "price_official": True, "high52": 5822.0, "low52": 3895.2, "book_value": 129.0,
          "pb": 41.0852713178, "roce": 5.24, "roe": -29.3, "debt": 87303.0, "opm": 14.0, "bank": False, "div_yield": 0.0, "cap_rule": 2, "v": 11,
          "quarters": [{"quarter": q, "sales": float(s), "profit": float(p)} for q, s, p in
                       zip(QS[-8:], QUARTERS["Sales"][-8:], QUARTERS["Net Profit"][-8:])]}
    if full:
        # the page's own years: the revenue and the equity its market value is held against (stock_pages.sales_backed_in); the equity in the page's
        # facts is the September half-year's, the one its price to book is on
        pf.update(market_cap=204934.0, market_cap_unit="₹ crore",
                  years=[{"year": y, "sales": float(PL["Sales"][-3 + i]), "worth": w} for i, (y, w) in enumerate(zip(YEARS[-3:], (1996.0, 9368.0, 6971.0)))])
    kept = {}
    if full:
        c = json.loads((Path(__file__).parent / "rel247_indigo_closes.json").read_text())
        kept["closes"] = {"covered_since": c["monthly"][0][0], "covered_until": "2026-12-24", "rows": c["monthly"], "daily": c["daily"],
                          "sources": ["the server's candles"]}
    return {"schema": "company-inputs/1", "source": "admin", "region": "IN", "symbol": "INDIGO", "as_of": "2026-12-26", "page_facts": pf,
            "quarters": pf["quarters"], "long": None, "long_piece": piece, "kept": kept,
            "shareholding": {"categories": None, "named": {"isin": "INE646L01027", "name": "InterGlobe Aviation Limited", "q": {
                "2026-09-30": {"filed": "2026-10-20T11:30", "parser": 3, "ppct": 41.57, "rows": NAMED, "url": "https://nsearchives.nseindia.com/a.xml"}}}},
            "deals": None, "report_card": None, "business": None, "segments": None, "kpi_collect": None, "sector_metrics": None,
            "filings": {"page": [{"at": d, "name": t, "title": t, "url": f"https://nsearchives.nseindia.com/corporate/INDIGO_{i}.pdf"}
                                 for i, (d, t) in enumerate(FILINGS)], "red_flags": [], "documents": [],
                        "results": {"past": RESULTS, "calendar": {}}},
            "prices": {"bars": None}, "peers": {"basis": "industry", "members": [], "as_of": "2026-12-24", "lender": False},
            "themes": [{"theme": "Airlines and travel", "layer": "Airlines and air charter operators", "url": "/themes/in/airlines-and-travel"}]}


def _measures(kpis: list) -> list:
    """The build's own measures with the six its presentation states read in (the reads are not part of the inputs)."""
    read = {i: kpi(i, n, u, [a, z], ["Jun 2026", "Sep 2026"]) for i, n, u, a, z in KPIS}
    return [read[k.id].model_copy(update={"definition": k.definition, "direction": k.direction, "period": k.period, "source_kind": k.source_kind,
                                          "core": k.core}) if k.id in read else k for k in kpis]


def built(full: bool = True, years: int = 10):
    """The build (serve.build) with its peers' figures and its operating measures put on the model, graded and drawn again from it."""
    inp = inputs(full, years)
    b = serve.build("IN", "INDIGO", built_at="2026-12-26T06:00:00+00:00", inputs=inp, readers=MB.Readers())
    m = FX.with_peers(b.model, {s: v for s, (_n, v) in PEERS.items()}, {s: n for s, (n, _v) in PEERS.items()}, PEER_KEYS)
    m = m.model_copy(update={"peers": m.peers.model_copy(update={"basis": "industry:Airline"}),
                             "lens": m.lens.model_copy(update={"kpis": _measures(m.lens.kpis)})})
    b.model, b.report, b.spec = m, GC.report(m, inp), deck.build(m)
    return b


@functools.lru_cache(maxsize=None)
def indigo(state: str = "full") -> K.CompanyModel:
    return built(state != "thin", 3 if state == "young" else 10).model
