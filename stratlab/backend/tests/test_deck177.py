"""deck177 (the live decks of six themes checked, 11 Dec): no ellipsis printed anywhere (the Defence cover's market-value tile, the Defence
guide's "Precision aerospace components and drones" stop, the Real estate deck's "Property Share Investment Trust" bar), the gate's last look
at every text the file prints, a table that runs past its box fails the gate and the valuation table fits, a lone half of a size split said by
its plain name, no P/E median, range, headline or weekly line from fewer than 3 companies, a bank's other income never makes its P/E
gain-driven, and the layers' medians chart only with a readable plot. Synthetic data only (tests/deck171_fixture.py and the guide's fixtures)."""
import copy
import functools
import io
import re

import pytest

from app import stock_pages
from app.intel import theme_data as TD
from tests.test_export import texts
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

DEFENCE_PARTS = ["Specialty alloys and forged components", "Electronics and sub-systems", "Explosives and missile makers",
                 "Aircraft and helicopter manufacturing", "Naval shipbuilding", "Precision aerospace components and drones",
                 "Contract manufacturing", "Project and consulting services"]
BARS = ["Peninsula Land Ltd", "Consolidated Construction Consortium Ltd", "Modis Navnirman Ltd", "Omaxe Ltd", "Mahindra Lifespace Developers Ltd",
        "Nila Infrastructures Ltd", "Puravankara Ltd", "Property Share Investment Trust - PropShare Platina", "Nimbus Projects Ltd",
        "Eldeco Housing & Industries Ltd", "AMJ Land Holdings Ltd", "Pansari Developers Ltd", "Ravinder Heights Ltd", "National Standard (India) Ltd"]


def bad(findings, kinds=("cut", "source", "ellipsis", "rows", "overflow", "broken")):
    return [f for f in findings if f["kind"] in kinds]


def realty_valuation(v):
    v = copy.deepcopy(v)
    val = v["sections"]["valuation"]
    wide = {"sector": 20, "sector_theme": 20}
    val["pe"] = {"n": 38, "median": 17.8, "min": 5.0, "max": 60.0, "p10": 9.1, "p90": 30.8}
    val.update(n=81, losses=14, no_pe_profit=29, pb={"n": 77, "median": 1.8, "min": 0.4, "max": 9.0, "p10": 0.8, "p90": 5.3},
               ev_ebitda={"n": 64, "median": 23.6, "min": 3.0, "max": 200.0, "p10": 9.2, "p90": 83.1},
               market_pe={"n": 2579, "median": 19.8}, market_pb={"n": 2500, "median": 1.7}, price_at="2026-12-10")
    val["peers"] = {"pe": {"n": 21, "theme": 17.0, "peers": 16.6, "sets": {"sector": 1, "sector_theme": 20}, "none": 17, "premium": 2.4, "like": True},
                    "sales_3y": {"n": 42, "theme": 10.9, "peers": 23.0, "sets": {"sector": 16, "sector_theme": 26}},
                    "roce": {"n": 69, "theme": 7.6, "peers": 7.9, "sets": wide}}
    return v


# ---------- 3. a lone half of a size split ----------
def renamed(v, swap):
    def walk(o):
        if isinstance(o, str):
            for a, b in swap.items():
                o = o.replace(a, b)
            return o
        if isinstance(o, dict):
            return {walk(k): walk(x) for k, x in o.items()}
        if isinstance(o, list):
            return [walk(x) for x in o]
        return o
    return walk(copy.deepcopy(v))


# ---------- 4. P/E from too few companies ----------
def thin_pe(v, n=1):
    v = copy.deepcopy(v)
    val = v["sections"]["valuation"]
    val["pe"] = {"n": n, "median": 10.2, "min": 10.2, "max": 10.2}
    val.update(n=12, losses=0, no_pe_profit=12 - n, market_pe={"n": 2579, "median": 19.8},
               own_5y={"median": 8.3, "n": 4, "since": "2026-11-18"},
               history=[{"d": d, "pe": p, "n": 12} for d, p in (("2026-11-18", 8.3), ("2026-11-26", 8.2), ("2026-12-02", 8.2), ("2026-12-11", 10.2))])
    val["peers"] = {"pe": {"n": 0, "sets": {"none": n}, "none": n}}
    return v


def test_a_weekly_point_keeps_its_count_and_none_of_too_few_is_a_median():
    pts = [{"d": f"2026-1{m}-0{d}", "pe": 9.0, "pe_n": 1} for m in (0, 1) for d in range(1, 8)]
    from datetime import date
    assert TD.own_pe_median(pts, date(2026, 12, 11)) is None
    assert TD.own_pe_median([{**p, "pe_n": 5} for p in pts], date(2026, 12, 11))["n"] == len(pts)
    assert TD.own_pe_median([{k: x for k, x in p.items() if k != "pe_n"} for p in pts], date(2026, 12, 11))["n"] == len(pts)   # kept points of before


def test_a_banks_other_income_never_makes_its_pe_gain_driven():
    yr = {"year": "Mar 2026", "sales": 466000.0, "profit": 70900.0, "other_income": 61000.0, "pbt": 95000.0}
    bank = {"region": "IN", "pe": 10.2, "market_cap": 723000.0, "years": [yr], "bank": True}
    assert stock_pages.pe_problem(bank) is None and stock_pages.shown_pe(bank) == 10.2
    other = {**bank, "bank": False}
    assert "gain-driven" in stock_pages.pe_problem(other)                      # a company of another kind keeps the test

