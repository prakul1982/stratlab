"""Release 46 (lane vf46, the outside review of the live R45 decks).

P0: every checked figure (verified, not reconciled, invalid) carries a source record: the document its year comes from (an Indian company's
annual results, consolidated or standalone; a US company's annual report filed with the SEC, its form and filing day), the period, the stored
page it was read from and the day that page was built, and the statement lines used with their values in the filing's unit. The data-confidence
page's "Verified figures" row names each figure's document, and an appendix page ("Figure sources") lists every record so a reader can work each
figure out again. A part the page doesn't hold is said "not stored", never filled in.

P1: a net margin above the EBITDA margin (17 Real estate companies, Bosch's 13.8% net on a 13% EBITDA margin) is reconciled line by line from
the year's stored statement: income outside operations, other items before tax (exceptional items), a tax credit, and net profit beyond profit
before tax less its tax (a share of associates or joint ventures). R44 checked other income alone, and the stored pages kept no profit before
tax, tax or operating profit (and pages built before 8 Nov no other income either), so a gap any of those covers stayed "not reconciled". The
pages now keep those lines (stock_pages.FACTS_VERSION 10 rebuilds the pages stored before), and each company not reconciled says which line is
not stored. Every company here is synthetic.

P2: a short "Questions the figures raise" card goes under the part's chart, the chart made shorter, instead of alone on a page.
"""
import copy
import re

from app import deepdive, stock_pages
from app.intel import theme_data as D
from scripts import deck_check
from tests.test_export import texts
from tests.test_theme1 import facts
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

BUILT = "2026-11-10T05:00:00+00:00"


def dev(sym, name, profit, lines=None, sales=1000.0, opm=12.0, basis="consolidated"):
    """A developer's four years to Mar 2026, the latest with `profit` of net profit on ₹1,000 crore of revenue at a 12% EBITDA margin, and the
    latest year's statement lines as the page stores them (`lines`; None: a page built before R46, which keeps none of them)."""
    f = facts(sym, name, [sales * 0.8, sales * 0.85, sales * 0.9, sales], [opm] * 4, [profit * 0.24, profit * 0.26, profit * 0.28, profit],
              industry=("Realty",), basis=basis, built_at=BUILT)
    if lines:
        f["years"][-1].update(lines)
    return f


# the year's lines: operating profit ₹120 crore (12%), then other income, interest, depreciation, profit before tax and its tax rate
ASSOC = {"op": 120.0, "other_income": 50.0, "interest": 30.0, "dep": 10.0, "pbt": 130.0, "tax_pct": 25.0}       # PAT 97.5; net 250: 152.5 after tax
CREDIT = {"op": 120.0, "other_income": 20.0, "interest": 10.0, "dep": 10.0, "pbt": 120.0, "tax_pct": -100.0}    # a tax credit of 120: PAT 240
EXCEPT = {"op": 120.0, "other_income": 10.0, "interest": 10.0, "dep": 10.0, "pbt": 280.0, "tax_pct": 10.0}      # 170 before tax beyond the lines


# ---------- P1: net above EBITDA reconciled line by line ----------
def test_a_share_of_associates_covers_net_above_ebitda_and_the_figure_is_verified_and_kept():
    r = D.company_row("IN", "DEV1", dev("DEV1", "Estate Bridge Ltd", 250.0, ASSOC))
    rec = r["verify"]["net"]
    # before R46 other income (₹50 crore) was the only line checked against the ₹130 crore gap: not reconciled, out of the median
    assert r["net"] == 25.0 and not r["one_off"] and rec["state"] == D.VERIFIED and D.in_median(r, "net") == 25.0
    assert ("above its 12% EBITDA margin (operating profit ₹120 crore) by ₹130 crore, covered by income outside operations of ₹50 crore and "
            "net profit beyond profit before tax less its tax (a share of associates' or joint ventures' profit, or another item after tax) of "
            "₹152 crore") in rec["why"]
    assert rec["bridge"]["items"] == [{"key": "other_income", "value": 50.0}, {"key": "after_tax", "value": 152.5}]
    # the source record: the document, period and stored page, and the lines with their values in the filing's unit
    assert r["source"] == {"document": "annual results, consolidated", "period": "Mar 2026", "filed": None, "page": "/stocks/in/DEV1",
                           "built": "2026-11-10", "unit": "₹ crore"}
    lines = {x["key"]: x["value"] for x in D.source_lines(r["filed"])}
    assert lines == {"sales": 1000.0, "profit": 250.0, "op": 120.0, "opm": 12.0, "other_income": 50.0, "interest": 30.0, "dep": 10.0,
                     "pbt": 130.0, "tax_pct": 25.0}


def test_a_tax_credit_or_items_before_tax_cover_the_gap():
    c = D.company_row("IN", "DEV2", dev("DEV2", "Estate Credit Ltd", 240.0, CREDIT))
    assert c["verify"]["net"]["state"] == D.VERIFIED and not c["one_off"]
    assert "a tax credit of ₹120 crore" in c["verify"]["net"]["why"]
    e = D.company_row("IN", "DEV3", dev("DEV3", "Estate Sale Ltd", 250.0, EXCEPT))
    assert e["verify"]["net"]["state"] == D.VERIFIED and not e["one_off"]
    assert "other items before tax (exceptional items) of ₹170 crore" in e["verify"]["net"]["why"]


def test_a_page_without_the_lines_says_which_line_is_not_stored_and_the_figure_stays_out():
    old = D.company_row("IN", "DEV4", dev("DEV4", "Estate Old Ltd", 250.0, {"other_income": 50.0}))
    rec = old["verify"]["net"]
    assert old["one_off"] and rec["state"] == D.UNVERIFIED and D.in_median(old, "net") is None
    # (updated on purpose, ex49: which line is still missing, and why, per company)
    assert rec["why"].endswith("income outside operations of ₹50 crore covers part of it; still missing: profit before tax and tax rate (the "
                               "stored page was built before profit before tax and tax rate were kept; read again once it is rebuilt)")
    # the source gives no profit before tax (the line kept, empty): not stored, said without the page's age
    none = D.company_row("IN", "DEV6", dev("DEV6", "Estate Blank Ltd", 250.0, {"op": 120.0, "other_income": 50.0, "interest": 30.0, "dep": 10.0,
                                                                              "pbt": None, "tax_pct": None}))
    assert none["one_off"] and none["verify"]["net"]["why"].endswith("still missing: profit before tax and tax rate (none stored for the year)")
    # the stored lines would add up, the net profit filed on another basis: never kept on a guess
    assert D.company_row("IN", "DEV7", dev("DEV7", "Estate Plain Ltd", 250.0))["verify"]["net"]["state"] == D.UNVERIFIED


def test_a_whole_point_ebitda_margin_is_checked_against_the_years_operating_profit():
    # Bosch-like: 13.8% net beside an EBITDA margin filed as 13%, the year's operating profit 13.9% of revenue
    lines = {"op": 2780.0, "other_income": None, "interest": 40.0, "dep": 500.0, "pbt": None, "tax_pct": None}
    r = D.company_row("IN", "AUTO", dev("AUTO", "Auto Parts Ltd", 2760.0, lines, sales=20000.0, opm=13.0))
    assert r["ebitda"] == 13.0 and r["net"] == 13.8 and not r["one_off"] and r["verify"]["net"]["state"] == D.VERIFIED
    assert "at or below its 13% EBITDA margin (operating profit ₹2,780 crore): net profit ₹2,760 crore against operating profit ₹2,780 crore" \
        in r["verify"]["net"]["why"]
    # the same year on a page with no operating profit stored: the whole point leaves it not reconciled
    assert D.company_row("IN", "AUTO", dev("AUTO", "Auto Parts Ltd", 2760.0, sales=20000.0, opm=13.0))["one_off"]


def test_the_theme_net_margin_over_time_keeps_a_year_its_lines_reconcile():
    rows = [D.company_row("IN", s, dev(s, n, 250.0, x)) for s, n, x in
            (("DEV1", "Estate Bridge Ltd", ASSOC), ("DEV4", "Estate Old Ltd", {"other_income": 50.0}))]
    rows += [D.company_row("IN", f"P{i}", dev(f"P{i}", f"Plain {i} Ltd", 80.0)) for i in range(2)]
    h = D.layer_history(rows)
    assert h["one_off"] == ["DEV4"] and h["net_n"] == 3


# ---------- P0: the stored page keeps the lines; the US record names its form ----------
def test_the_stored_page_keeps_each_years_statement_lines_and_older_pages_are_rebuilt():
    p = {"region": "IN", "pl": {"cols": ["Mar 2025", "Mar 2026"], "rows": {
        "Sales": [900.0, 1000.0], "Expenses": [790.0, 880.0], "Operating Profit": [110.0, 120.0], "OPM %": [12.0, 12.0], "Other Income": [40.0, 50.0],
        "Interest": [25.0, 30.0], "Depreciation": [9.0, 10.0], "Profit before tax": [116.0, 130.0], "Tax %": [25.0, 25.0], "Net Profit": [200.0, 250.0]}}}
    y = deepdive.numbers(p)["years"][-1]
    assert {k: y[k] for k in ("op", "other_income", "interest", "dep", "pbt", "tax_pct")} == ASSOC
    f = stock_pages.facts("IN", "DEV1", {"name": "Estate Bridge Ltd"}, deepdive.numbers(p), {}, None, None, [], "NSE")
    assert {k: f["years"][-1][k] for k in ASSOC} == ASSOC
    assert stock_pages.FACTS_VERSION == 11 and f["v"] == 11          # (changed on purpose, val154: 11, each year's ROE and equity kept); a page kept before these lines is built again (the screens' sweep)


def test_a_us_record_names_the_annual_report_and_says_when_its_form_is_not_stored():
    f = facts("CHIP", "Chip Co", [80, 90, 95, 100], [30] * 4, [8, 9, 9, 70], region="US", unit="$ million", annual_form="10-K",
              annual_filed="2026-10-28", built_at=BUILT)
    src = D.company_row("US", "CHIP", f)["source"]
    assert src["document"] == "10-K annual report filed with the SEC" and src["filed"] == "2026-10-28" and src["page"] == "/stocks/us/CHIP"
    f.pop("annual_form")
    assert D.company_row("US", "CHIP", f)["source"]["document"] == "annual report filed with the SEC (its form is not stored on the page)"
    g = facts("PLAIN", "Plain Co", [80, 90, 95, 100], [30] * 4, [8, 9, 9, 70])
    assert D.company_row("IN", "PLAIN", g)["source"]["document"] == "annual results (consolidated or standalone is not stored on the page)"


# ---------- P0 and P1 in the deck ----------
def realty_theme():
    cos = [("DEV1", "Estate Bridge Ltd", 250.0, ASSOC), ("DEV2", "Estate Credit Ltd", 240.0, CREDIT), ("DEV3", "Estate Sale Ltd", 250.0, EXCEPT),
           ("DEV4", "Estate Old Ltd", 250.0, {"other_income": 50.0})] + [(f"P{i}", f"Plain Homes {i} Ltd", 60.0 + 10 * i, None) for i in range(4)]
    f = {s: dev(s, n, p, x) for s, n, p, x in cos}
    m = {"sector": "Real estate", "value_chain": [{"layer": "Residential developers", "description": "Builds and sells homes.",
                                                    "companies": [{"name": n, "ticker": s, "what": "builds and sells homes"} for s, n, _, _ in cos]}],
         "sub_themes": [], "placements": {"checked": True, "pending": 0, "left_out": 0, "placed": len(cos)}}
    return m, f

