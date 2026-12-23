"""depth210, second part: a presentation's own table rows read by rule with no AI (intel/kpi_rows), a conglomerate's reported businesses asked
their industry's measures (company_engine/figures/parts), and the press release of the results where no presentation is filed."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from app.company_engine.figures import parts as P
from app.company_engine.figures import sector as S
from app.company_engine.figures import worked as W
from app.company_engine.model import build as MB
from app.intel import kpi_collect as C
from app.intel import kpi_rows as R
from app.theme_engine.contracts import CompanyFigures
from app.theme_engine.figures import sector_reads as SR
from tests.company_engine import cdeck1a_fixtures as FX

FILED = date(2026, 11, 25)
ORDERS = """Q2 FY 2027 Summary of Consolidated Financials
Siemens Limited (Continuing Operations) 3M Sep 2025 3M Sep 2026 % Change (y-o-y)
Order Backlog 419.8 470.3 +12.0%
New Orders 45.2 62.3 +37.8%
Revenue 49.0 57.3 +17.0%
Values in INR Billions
6M FY 2027 Summary of Consolidated Financials
Siemens Limited (Continuing Operations) 6M Sep 2025 6M Sep 2026 % Change (y-o-y)
Order Backlog 419.8 470.3 +12.0%
New Orders 99.5 125.6 +26.2%
"""


def read(text, family, filed=FILED):
    its = C.items_for(family)
    pk, by = C.compact(text), {i.key: i for i in its}
    return {f["key"]: C.check_figure(by[f["key"]], f, text, pk, filed)[0] for f in R.figures(text, its, filed)}


def test_a_table_s_rows_are_read_in_the_quarter_s_column_with_the_unit_the_page_says():
    got = read(ORDERS, "capital_goods")
    assert (got["orders_held"]["v"], got["orders_held"]["period"]) == (47030, "Q2 FY27")
    assert (got["orders_won"]["v"], got["orders_won"]["period"]) == (6230, "Q2 FY27")             # never the six months' 125.6


@pytest.mark.parametrize("text, family, want", [
    ("Volume (in MMT) Q2 FY26 Q2 FY27\nThroughput 20.8 20.6\n", "oil_gas", {"crude_throughput": 20.6}),
    ("RJIL Q2 FY27 Q1 FY27 Q2 FY26\nTotal Customer Base (Mn) 542.4 533.3 506.4\nARPU (₹ / month) 218.8 215.6 211.4\n", "telecom", {"subscribers": 542.4, "arpu": 218.8}),
    ("Key ratios\nQ2FY26 Q1FY27 Q2FY27\nCASA (%) 34 32 33\n", "banks", {"casa": 33}),              # the unit said once, in the row's name
    ("ORDER BOOK\n₹ 8535 bn\nREVENUE\n", "capital_goods", {"orders_held": 853500}),                # a tile: its name over its figure
    ("Q2 FY27 Q1 FY27\nGMV ₹ Lakh Cr 7.1 5.7\n", "payments", {"tpv": 710000}),
])
def test_rows_and_tiles_as_companies_print_them(text, family, want):
    assert {k: v["v"] for k, v in read(text, family).items()} == want


@pytest.mark.parametrize("text, family", [
    ("EPC PROJECTS\nOrder Inflow\n34\nEPC PROJECTS\n", "capital_goods"),                           # a page's number, no unit of its own
    ("42%\nCASA\n33%\nNIM\n", "banks"),                                                            # figures over or under their names: can't be told
    ("Collections (INR Crores)\n1,983\n2,010\n2,344\n", "real_estate"),                            # a chart's run
    ("Agriculture NPA (%) 10.24%\n", "banks"), ("Occupancy 60%\n", "hospitals"),                   # another measure; one hospital's
    ("Net Debt INR 18,420 cr\n", "real_estate"),                                                   # a subsidiary's, for all the page says
    ("Q2 FY27 Q2 FY26\nCD ratio (excl. refinance) 80% 81%\n", "banks"),
    ("We expect order inflow of ₹ 500 crore next year from new projects\n", "capital_goods"),
])
def test_what_can_not_be_told_is_left_out(text, family):
    assert read(text, family) == {}


def test_a_row_of_parts_gives_the_whole_s_size_and_no_share_they_disagree_on():
    text = "Q2 FY27 Q2 FY26\nDeliveries (million tonnes) 5.2 5.0\nIndia\nDeliveries (million tonnes) 8.1 7.9\nEBITDA per tonne (₹) 9,100 8,800\nEBITDA per tonne (₹) 4,100 3,800\n"
    assert {k: v["v"] for k, v in read(text, "metals").items()} == {"sales_volume": 8.1}


def test_a_part_s_figure_is_never_the_whole_s_when_the_whole_s_row_can_not_be_read():
    whole = "Amount in ₹ crore\nFY25 FY26\nCapex 48,926 42,290 11,362 11,786 12,466\n"           # columns no rule can place
    part = "Amount in ₹ crore\nQ2 FY27 Q2 FY26\nCapex 3,599 4,270\n"
    assert {k: v["v"] for k, v in read(part, "telecom").items()} == {"capex_q": 3599}
    assert read(whole + part, "telecom") == {}
    agrees = whole.replace("12,466", "3,599")                                                 # ... unless that row holds this very figure
    assert {k: v["v"] for k, v in read(agrees + part, "telecom").items()} == {"capex_q": 3599}


def test_the_rows_are_kept_with_no_ai_and_never_over_a_figure_already_read():
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    doc = {"title": "Investor Presentation", "filed_at": "2026-11-25", "kind": "presentation"}
    rec = {"none": "x"}
    assert C.read_rows(rec, doc, "https://x/p.pdf", ORDERS, "capital_goods", now) == 2
    assert [p["v"] for p in rec["series"]["orders_won"]] == [4520, 6230] and rec["doc"]["url"] == "https://x/p.pdf" and "none" not in rec
    assert not rec.get("asked")                              # the AI's read of the document is still to be made
    held = {"measures": [{"key": "orders_held", "v": 1.0, "end": "2026-09-30", "period": "Q2 FY27"}], "asked": ["orders_held"]}
    assert C.read_rows(held, doc, "https://x/p.pdf", ORDERS, "capital_goods", now) == 1 and held["measures"][0]["v"] == 1.0


def test_orders_over_revenue_and_against_the_year_before():
    filed = {"docs": {"u": {"end": "2026-09-30", "basis": "consolidated", "url": "u", "reader": 2, "q": {"revenue": 5734.0}}}}
    pts = [{"end": e, "span": "quarter", "v": v, "source": {"url": "p", "at": "2026-11-25"}} for e, v in (("2025-09-30", 4520), ("2026-09-30", 6230))]
    got = W.worked({"region": "IN", "symbol": "SIEMENS", "filed": filed, "kpi_collect": {"series": {"orders_won": pts}}}, "capital_goods",
                   CompanyFigures(symbol="SIEMENS", region="IN"))
    assert round(got["book_to_bill"].points[-1].value, 2) == 1.09 and round(got["inflow_growth"].points[-1].value, 1) == 37.8


def test_a_document_read_s_order_book_is_read_by_its_name():
    doc = {"measures": [{"name": n, "value": v, "period": "Q1 FY27", "source": {"at": "2026-07-28", "url": "u"}} for n, v in
                        (("Order Book", "₹ 7790 bn"), ("Order Inflow", "₹ 1080 bn"), ("Order book of the Middle East", "₹ 3000 bn"))]}
    got = SR.read_company("capital_goods", "LT", "IN", None, doc)["ops"]
    assert (got["orders_held"].value, got["orders_won"].value) == (779000, 108000)


# ---------- a conglomerate's own reported businesses ----------
def conglomerate():
    seg = [("Oil to Chemicals (O2C)", 231601.0), ("Retail", 91717.0), ("Digital Services", 48486.0), ("Oil and Gas", 6020.0)]
    docs = {"u": {"end": "2026-09-30", "basis": "consolidated", "url": "u", "reader": 2, "q": {"revenue": 332861.0},
                  "segments": [{"name": n, "revenue": v} for n, v in seg]}}
    inp = FX.capture(industry=("Refineries & Marketing",), long_piece={"about": "Refining, retail and a telecom network.", "tables": {}})
    return {**inp, "filed": {"docs": docs, "rows": []}}


def test_a_reported_business_is_asked_its_own_industry_s_measures():
    inp = conglomerate()
    assert P.businesses(inp, "oil_gas") == [("retail", "Retail"), ("telecom", "Digital Services")]
    assert P.asked_family(inp, "oil_gas") == "oil_gas+retail+telecom"
    keys = [i.key for i in C.items_for("oil_gas+retail+telecom")]
    assert {"grm", "crude_throughput", "stores", "arpu", "subscribers"} <= set(keys) and "capex_q" not in keys and len(keys) == len(set(keys))
    no_words = {**inp, "long_piece": {"about": "Refining and retail.", "tables": {}}}
    assert P.businesses(no_words, "oil_gas") == [("retail", "Retail")]               # "Digital Services" alone says no industry


def test_no_measure_both_the_group_and_a_business_have_is_a_business_s():
    for fam in ("telecom", "retail", "nbfc", "power", "metals", "capital_goods", "real_estate"):
        assert P.keys_of(fam) and not set(P.keys_of(fam)) & {"net_debt", "capacity_util", "volume_growth", "gross_margin", "capex_q"}


def test_the_page_lists_each_business_s_measures_with_whose_they_are():
    inp = conglomerate()
    src = {"at": "2026-10-30", "url": "https://x/p.pdf", "kind": "presentation"}
    inp["business"] = {"read": {"business": {"measures": [{"name": "ARPU", "value": "₹ 218.8", "period": "Q2 FY27", "source": src},
                                                          {"name": "Refinery throughput", "value": "20.6 million tonnes", "period": "Q2 FY27", "source": src}]}}}
    m = MB.build(inp)
    got = {k.id: k for k in m.lens.kpis}
    assert m.header.family == "oil_gas" and got["throughput"].values[0].value == 20.6
    assert got["arpu"].part == "Digital Services" and got["arpu"].values[0].value == 218.8
    assert got["stores"].part == "Retail" and got["stores"].gap == "not_read_yet"
    from app.company_engine.docs import deck
    sec = next(s for s in deck.build(m).sections if s.kind == "lens")
    assert "Digital Services: ARPU" in str(sec.model_dump())


def test_a_diversified_company_s_stated_measure_is_printed_and_the_group_s_accounts_are_no_business_s():
    from app.theme_engine.contracts import FigureValue, Ops, Period, SourceRef
    def fig(key, kind, v):
        return FigureValue(key=key, value=v, unit="x", period=Period(label="Sep 2026", end="2026-09-30"), source=SourceRef(kind=kind))
    f = CompanyFigures(symbol="LT", region="IN", ops=Ops(kpis={"orders_held": fig("orders_held", "document_read", 853500.0), "order_cover": fig("order_cover", "results_xbrl", 2.7)}))
    lz, _ = S.company_lens(f, "capital_goods", True, False, "IN", "LT")
    got = {k.id: k for k in lz.kpis}
    assert got["orders_held"].status == "populated" and got["order_cover"].status == "not_disclosed"
    assert not [k.id for k in lz.kpis if k.gap == "source_unavailable"]


# ---------- the document read ----------
def test_a_results_press_release_is_read_where_no_presentation_of_the_quarter_is_filed():
    items = [{"at": "2026-10-15T16:00", "subject": "Press Release", "text": "a press release titled Q2 results", "url": "r", "category": "results"},
             {"at": "2026-11-20T10:00", "subject": "Press Release", "text": "a press release on a new plant", "url": "n", "category": "other"}]
    assert [d["url"] for d in C.results_releases(items, [{"at": "2026-08-04T10:00"}])] == ["r"]
    assert C.results_releases(items, [{"at": "2026-10-16T10:00"}]) == []


def test_a_presentation_comes_before_a_later_meeting_s_notice():
    docs = [{"url": "notice", "filed_at": "2026-11-02", "title": "Analysts/Institutional Investor Meet/Con. Call Updates"},
            {"url": "deck", "filed_at": "2026-10-30", "title": "Investor Presentation"}]
    assert C.prefer(docs)[0]["url"] == "deck"
