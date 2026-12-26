"""depth210 (the owner's MARUTI deck: graded A 100 over an industry page of "not stored yet" and "not disclosed", while the company files its units
sold every month and its cost lines every quarter): the industry's own measures matched to what the filings state, worked out from the
company's own filed figures with the arithmetic said, drawn over their months, asked for once on demand, and a gate that lists a page without them.
The figures are the filings' own: MARUTI's updates of 1 Dec 2026 and its results for the quarter to Sep 2026, HDFC Bank's, Bajaj Finance's and
UltraTech's results in XBRL."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app import biz_updates as B
from app.company_engine import contracts as K
from app.company_engine import measure_reads as MR
from app.company_engine import reads as RD
from app.company_engine.docs import deck
from app.company_engine.docs.sections import lens as L
from app.company_engine.figures import results_xbrl as RX
from app.company_engine.figures import sector as S
from app.company_engine.figures import worked as W
from app.company_engine.gates import reading, run
from app.theme_engine import best
from app.theme_engine.contracts import CompanyFigures, FigureValue, Period, Segment, SourceRef
from app.theme_engine.figures import measures as M
from app.theme_engine.figures import segment_splits, sector_reads
from app.theme_engine.gates import design
from app.theme_engine.lens import library
from tests.company_engine import fake_company as F

SALES, MADE = "https://nsearchives.nseindia.com/corporate/MARUTI_01122026_sales.pdf", "https://nsearchives.nseindia.com/corporate/MARUTI_01122026_prod.pdf"
MONTHS = [f"{y}-{m:02d}" for y, m in [(2025, 11), (2025, 12)] + [(2026, m) for m in range(1, 12)]]
TOTAL = dict(zip(MONTHS, (229021, 217854, 236963, 213995, 225251, 239646, 242688, 200390, 241421, 219312, 235921, 276190, 235478)))
EXPORT = dict(zip(MONTHS, (46057, 25739, 51020, 25000, 47123, 40000, 42000, 42900, 37300, 40900, 42500, 49900, 35319)))


def measure(name, value, points, url=SALES, unit="units", segment=None, head=False, period="2026-11", change=None, span="month"):
    pts = [{"period": p, "value": v, "filed_later": False, "source": {"at": "2026-12-01", "url": url}} for p, v in points.items()]
    return {"key": name, "metric": name, "segment": segment, "unit": unit, "basis": span, "span": span, "headline": head, "own": True, "step": span,
            "latest": {"period": period, "value": value, "source": {"at": "2026-12-01", "url": url, "page": 1, "quote": name}}, "prev": None,
            "year_ago": None, "change_prev": None, "change_year": change, "points": pts}


def maruti_measures():
    """The order production serves: the production filing's twelve lines first, so the sales filing's totals come after the twelfth."""
    made = [measure(f"Production: line {i}", 1000 + i, {"2026-11": 1000 + i}, MADE) for i in range(12)]
    return made + [measure("Total Domestic Passenger Vehicle Sales (PV)", 189123, {"2026-11": 189123}),
                   measure("Total export sales", 35319, EXPORT, change=-23.3), measure("Total sales", 235478, TOTAL, head=True, change=2.8),
                   measure("Utility vehicles", 84776, {"2026-10": 100000, "2026-11": 84776})]


def filing(end="2026-09-30", start="2026-04-01", basis="standalone", q=None, ytd=None, cost=None, cost_ytd=None, balance=None, named=None):
    return {"end": end, "start": None, "ytd_start": start, "basis": basis, "kind": "INDAS", "filed": "2026-10-27T19:29", "reader": RX.READER,
            "url": f"https://nsearchives.nseindia.com/corporate/xbrl/{basis}_{end}.xml", "q": q or {}, "ytd": ytd or {}, "segments": [], "audit": None,
            "rpt": None, "cost": cost or {}, "cost_ytd": cost_ytd or {}, "balance": balance or {}, "named": named or []}


def inputs(docs, **kw):
    return {"region": "IN", "symbol": "MARUTI", "as_of": "2026-12-23", "filed": {"rows": [], "docs": {d["url"]: d for d in docs}}, **kw}


MARUTI_Q = {"revenue": 53340.4, "expenses": 51500.0, "dep": 1712.9, "finance_costs": 54.3, "other_income": 429.8}


# ---------- what the updates state ----------
def test_every_measure_of_an_update_reaches_the_engine_not_the_first_twelve():
    row = B.row_of(maruti_measures())
    assert len(row["measures"]) == B.MAX_FIGURES and not any(m["metric"] == "Total export sales" for m in row["measures"])    # the dive's list is as it was
    names = {m.name: m for m in M.from_business_row(row)}
    assert names["Total export sales"].change == -23.3 and names["Total sales"].value == 235478
    got = sector_reads.read_company("autos", "MARUTI", "IN", row)["ops"]
    assert got["unit_sales"].value == 235478 and got["export_units_share"].value == 15.0
    assert got["uv_share"].value == 44.83                       # utility vehicles over the passenger vehicles sold at home, one filing


def test_a_day_of_a_date_is_never_a_figure():
    q = "Customer franchise as of 31 December 2024 stood at 97.12 MM as compared to 80.41 MM as of 31 December 2023."      # Bajaj Finance, kept as 31.0
    assert (B.day_read({"value": 31.0, "prior": None, "quote": q})["value"], B.day_read({"value": 31.0, "prior": None, "quote": q})["prior"]) == (97.12, 80.41)
    assert B.own_column(97.12, 80.41, q, "31 December 2024 31 December 2023", "2024-12") == (97.12, 80.41)
    same = {"value": 28.0, "prior": None, "quote": "28 stores added in the quarter to 31 March 2025"}
    assert B.day_read(same) == same
    assert B.day_read({"value": 31.0, "quote": "Position as of 31 March 2026"})["value"] is None


def test_a_measure_with_no_words_of_its_own_never_takes_the_whole_split():
    segs = [Segment(name=n, share_pct=s) for n, s in (("Passenger cars", 51.7), ("Utility vehicles", 44.4), ("Vans", 3.9))]
    assert segment_splits.share_kpis(segs, "autos") == {}        # was "unit sales growth 100.0%" and "export share of units 100.0%"


def test_the_units_of_a_quarter_come_from_its_own_document_when_no_update_is_stored():
    src = {"at": "2026-10-27", "kind": "presentation", "title": "Investor Presentation", "url": "https://x/p.pdf"}
    doc = {"measures": [{"name": n, "value": v, "period": p, "change": c, "quote": "", "source": src} for n, v, p, c in (
        ("Total sales volume", "696,654 units", "Q2 FY'27", "26.5% vs Q2 FY'26"), ("Domestic sales volume", "588,535 units", "Q2 FY'27", ""),
        ("Export sales volume", "108,119 units", "Q2 FY'27", ""), ("Total sales volume", "1,379,378 units", "H1 FY'27", "27.9% vs H1 FY'26"))]}
    got = sector_reads.read_company("autos", "MARUTI", "IN", None, doc)["ops"]
    assert (got["unit_sales"].value, got["unit_sales"].period.label) == (696654, "Quarter to Sep 2026")
    assert got["unit_sales_growth"].value == 26.5 and got["export_units_share"].value == 15.52


def test_units_and_signs_of_other_filings_wordings():
    from app.theme_engine.figures import kpi_catalog as KC
    def one(name, value, unit, key):
        m = M.Measure(name, None, value, unit, M.month_end(2026, 9), "quarter", SourceRef(kind="business_update"))
        return M.pick(KC.BY_KEY[key], [m])
    assert one("Net cash position", 15200, "₹ crore", "net_debt").value == -15200          # DLF: was a net debt of the same size
    assert one("Coal offtake", 69.2, "million tonnes", "sales_volume").value == 69.2
    assert one("Tata Steel India delivery volume", 5.97, "million tons", "sales_volume").value == 5.97
    assert one("Polymer sales volume", 218, "TMT", "sales_volume").value == 0.218
    assert M.period_of(M.Measure("Store count", None, 522, "stores", M.month_end(2026, 11), "quarter", SourceRef(kind="x"))).label == "Nov 2026"


# ---------- worked out ----------
def test_revenue_a_vehicle_from_three_months_units_and_the_standalone_results():
    row = B.row_of(maruti_measures())
    fig = CompanyFigures(symbol="MARUTI", region="IN")
    fig = sector_reads.merged(fig, sector_reads.read_company("autos", "MARUTI", "IN", row))
    work = W.worked(inputs([filing(q=MARUTI_Q, cost={"materials": 37488.4, "purchases": 5936.9, "stock_change": -2838.7}),
                            filing(basis="consolidated", q={**MARUTI_Q, "revenue": 99999.0})]), "autos", fig, row, S.ranges("autos"))
    p = work["realisation"].points[-1]
    assert round(p.value) == round(53340.4e7 / 696654) and p.end == "2026-09-30"           # Jul + Aug + Sep, never the consolidated revenue
    assert p.words == ("Revenue ", " over ", " vehicles sold") and [x[1] for x in p.parts] == [53340.4, 696654]
    assert round(work["rm_share"].points[-1].value, 1) == 76.1
    assert [x.end[:7] for x in work["export_units_share"].points][-1] == "2026-11" and len(work["export_units_share"].points) == 13
    # two of the three months read: no quarter, so no figure
    short = B.row_of([measure("Total sales", 235478, {k: v for k, v in TOTAL.items() if k != "2026-08"}, head=True)])
    assert "realisation" not in W.worked(inputs([filing(q=MARUTI_Q)]), "autos", fig, short, None)
    # tractors sold are in the revenue and not in the vehicle total (M&M): no figure
    mm = B.row_of([measure("Total vehicle sales", 103401, TOTAL, unit="vehicles", head=True), measure("Total tractor sales", 40592, {"2026-11": 40592})])
    assert "realisation" not in W.worked(inputs([filing(q=MARUTI_Q)]), "autos", fig, mm, None)


def test_lenders_ratios_from_their_own_filed_lines_a_half_year_s_rate_annualised():
    hdfc = filing(cost={"operating_expenses": 18966.78, "interest_earned": 83426.6, "interest_expended": 48807.42}, q={"other_income": 13831.02},
                  balance={"advances": 3195566.06, "deposits": 3327448.93})
    work = W.from_results("banks", W.filings(inputs([hdfc])))
    assert round(work["cost_income"].points[0].value, 1) == 39.1 and round(work["cd_ratio"].points[0].value, 1) == 96.0
    now = filing(basis="consolidated", ytd={"finance_costs": 16543.82}, cost_ytd={"interest_earned": 42449.12},
                 balance={"loans": 574174.44, "borrowings": 186672.39, "debt_securities": 244830.95, "subordinated": 724.82, "deposits": 69753.7})
    was = filing(end="2026-03-31", start="2025-04-01", basis="consolidated", balance={"loans": 498943.54, "borrowings": 435112.49})
    work = W.from_results("nbfc", W.filings(inputs([now, was])))
    assert round(work["yield_loans"].points[-1].value, 2) == 15.82 and round(work["cost_of_funds"].points[-1].value, 2) == 7.06
    assert round(work["spread"].points[-1].value, 2) == 8.76 and work["yield_loans"].points[-1].words[-1] == "), annualised"
    assert "yield_loans" not in W.from_results("nbfc", W.filings(inputs([now])))           # no opening balance: nothing


def test_a_bank_s_credit_to_deposits_from_the_balances_its_filed_growth_is_of():
    piece = {"end": "2026-09-30", "metrics": {"advances_growth": {"v": 15.6, "base": [1161000.0, 1342693.0]}, "deposit_growth_f": {"v": 9.9, "base": [1617000.0, 1777097.0]}}}
    got = W.worked({"region": "IN", "symbol": "PNB", "sector_metrics": piece}, "banks", CompanyFigures(symbol="PNB", region="IN"))["cd_ratio"].points
    assert [(p.end, round(p.value, 1)) for p in got] == [("2025-09-30", 71.8), ("2026-09-30", 75.6)]


def test_a_cement_maker_s_costs_a_tonne_only_over_the_same_quarter_s_volume_and_a_result_out_of_range_is_none():
    d = filing(basis="consolidated", q={"revenue": 23295.07, "expenses": 21338.88, "dep": 1213.35, "finance_costs": 551.75},
               named=[{"name": "Power and Fuel Expense", "v": 5511.06}, {"name": "Freight and Forwarding Expense", "v": 4809.65}])
    def fig(end, v=38.22):
        f = CompanyFigures(symbol="ULTRACEMCO", region="IN")
        fv = FigureValue(key="cem_volume", value=v, unit="million tonnes", period=Period(label="Quarter", end=end, months=3))
        return f.model_copy(update={"ops": f.ops.model_copy(update={"kpis": {"cem_volume": fv}})})
    got = W.worked(inputs([d]), "cement", fig("2026-09-30"), None, S.ranges("cement"))
    assert {k: round(w.points[-1].value) for k, w in got.items()} == {"cem_realisation": 6095, "cem_cost_t": 5121, "fuel_t": 1442, "freight_t": 1258}
    assert W.worked(inputs([d]), "cement", fig("2026-06-30"), None, S.ranges("cement")) == {}
    assert W.worked(inputs([d]), "cement", fig("2026-09-30", 0.5), None, S.ranges("cement")) == {}          # ₹4.7 lakh a tonne is no figure


def test_a_figure_the_company_states_comes_before_one_worked_out():
    f = CompanyFigures(symbol="X", region="IN")
    said = FigureValue(key="gross_margin", value=51.0, unit="%", period=Period(label="Quarter to Sep 2026", end="2026-09-30", months=3))
    f = f.model_copy(update={"ops": f.ops.model_copy(update={"kpis": {"gross_margin": said}})})
    work = W.worked(inputs([filing(basis="consolidated", q={"revenue": 100.0}, cost={"materials": 40.0, "purchases": 5.0})]), "fmcg", f)
    assert round(work["gross_margin"].points[0].value) == 55
    kept = W.applied(f, work).ops.kpis["gross_margin"]
    assert kept.value == 51.0 and W.of(work, ["gross_margin"], kept) is None


# ---------- the filings' reader ----------
XML = """<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:in-capmkt="x" xmlns:xbrldi="y">
<context id="q"><entity/><period><startDate>2026-07-01</startDate><endDate>2026-09-30</endDate></period></context>
<context id="i"><entity/><period><instant>2026-09-30</instant></period></context>
<context id="e1"><entity><segment><xbrldi:explicitMember dimension="in-capmkt:OtherExpensesAxis">in-capmkt:OtherExpenses1Member</xbrldi:explicitMember></segment></entity>
<period><startDate>2026-07-01</startDate><endDate>2026-09-30</endDate></period></context>
<context id="e2"><entity><segment><xbrldi:explicitMember dimension="in-capmkt:OtherExpensesAxis">in-capmkt:OtherExpenses2Member</xbrldi:explicitMember></segment></entity>
<period><startDate>2026-07-01</startDate><endDate>2026-09-30</endDate></period></context>
<in-capmkt:RevenueFromOperations contextRef="q">182260000000</in-capmkt:RevenueFromOperations>
<in-capmkt:CostOfMaterialsConsumed contextRef="q">64080000000</in-capmkt:CostOfMaterialsConsumed>
<in-capmkt:PurchasesOfStockInTrade contextRef="q">36540000000</in-capmkt:PurchasesOfStockInTrade>
<in-capmkt:ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade contextRef="q">-5070000000</in-capmkt:ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade>
<in-capmkt:BorrowingsNoncurrent contextRef="i">0</in-capmkt:BorrowingsNoncurrent><in-capmkt:CashAndCashEquivalents contextRef="i">17980000000</in-capmkt:CashAndCashEquivalents>
<in-capmkt:DescriptionOfOtherExpenses contextRef="e1">Advertising and promotion</in-capmkt:DescriptionOfOtherExpenses><in-capmkt:OtherExpenses contextRef="e1">14810000000</in-capmkt:OtherExpenses>
<in-capmkt:DescriptionOfOtherExpenses contextRef="e2">Others</in-capmkt:DescriptionOfOtherExpenses><in-capmkt:OtherExpenses contextRef="e2">22490000000</in-capmkt:OtherExpenses>
</xbrl>"""


def test_the_filing_s_cost_lines_balances_and_named_expenses_are_kept():
    d = RX.parse(XML)
    assert d["cost"] == {"materials": 6408.0, "purchases": 3654.0, "stock_change": -507.0}
    assert d["balance"] == {"borrowings_long": 0.0, "cash": 1798.0} and d["named"] == [{"name": "Advertising and promotion", "v": 1481.0}]
    kept = RX.compact(d, {"end": "2026-09-30", "basis": "consolidated", "url": "https://x/1.xml"})
    f = W.Filing(kept)
    assert round(W.gross_margin(f)[0], 1) == 47.6 and round(W.ad_share(f)[0], 1) == 8.1


def test_a_raised_reader_reads_again_newest_first_and_never_empties_what_is_kept(monkeypatch):
    rows = [{"end": e, "basis": "consolidated", "kind": "INDAS", "url": f"https://x/{e}.xml", "filed": e} for e in ("2026-09-30", "2026-06-30", "2026-03-31")]
    old = {"docs": {r["url"]: {"end": r["end"], "basis": "consolidated", "url": r["url"], "reader": RX.READER - 1, "q": {"revenue": 1.0}} for r in rows}}
    monkeypatch.setattr(RX, "list_rows", lambda data: rows)
    read, kept = [], {}

    class Nse:
        def _get(self, *a, **k):
            return []
    got = RX.refresh("IN", "X", Nse(), fetch=lambda url: read.append(url) or XML, limit=1, get=lambda r, s: old, put=lambda r, s, v: kept.update(v) or True,
                     sleep=lambda s: None)
    assert read == ["https://x/2026-09-30.xml"] and got["left"] == 2 and len(kept["docs"]) == 3
    assert [d["reader"] for d in RX.docs_of(kept)] == [RX.READER - 1, RX.READER - 1, RX.READER]


# ---------- the lens: why a measure has none, its months ----------
def test_a_measure_no_document_was_asked_for_is_not_read_yet_and_an_old_figure_is_not_current():
    kpi = library.load()["retail"].kpi("retail_area")
    fv = FigureValue(key="retail_area", state="unavailable", flags=["not disclosed: looked for in its business updates"])
    assert S._why(fv, kpi)[0] == "not_read_yet" and S._why(fv, kpi, frozenset({"retail_area"}))[0] == "not_disclosed"
    f = CompanyFigures(symbol="OLAELEC", region="IN")
    def at(end):
        return f.model_copy(update={"ops": f.ops.model_copy(update={"kpis": {"unit_sales": FigureValue(
            key="unit_sales", value=23430, unit="units", period=Period(label="x", end=end), source=SourceRef(kind="business_update"))}})})
    assert S.current_only(at("2025-03-31"), "2026-12-23").ops.kpis["unit_sales"].value is None
    assert S.current_only(at("2026-03-31"), "2026-12-23").ops.kpis["unit_sales"].value == 23430
    assert S.current_only(at("2025-03-31"), "").ops.kpis["unit_sales"].value == 23430


def test_a_monthly_measure_and_its_growth_are_drawn_over_their_months():
    row = B.row_of(maruti_measures())
    sp = library.load()["autos"]
    now = FigureValue(key="unit_sales", value=235478, unit="units", period=Period(label="Nov 2026", end="2026-11-30"), source=SourceRef(kind="business_update"))
    pts = S.kpi_history(sp.kpi("unit_sales"), now, {}, row)
    assert len(pts) == S.HISTORY_MAX and [p.period.label for p in pts][-2:] == ["Oct 2026", "Nov 2026"] and pts[-1].value == 235478
    g = now.model_copy(update={"key": "unit_sales_growth", "value": 2.8, "unit": "%"})
    assert [(p.period.label, p.value) for p in S.kpi_history(sp.kpi("unit_sales_growth"), g, {}, row)] == [("Nov 2026", 2.8)]


# ---------- the page and its gate ----------
QUARTERS = [("Quarter to Dec 2025", "2025-12-31"), ("Quarter to Mar 2026", "2026-03-31"), ("Quarter to Jun 2026", "2026-06-30"), ("Quarter to Sep 2026", "2026-09-30")]


def _autos(populated: int, over_time: bool = False, words=("Exports ", " over units sold ", "")):
    """A carmaker's model whose industry page lists the autos measures, `populated` of them with a figure; the first worked out."""
    m = F.cement()
    base = library.load()["autos"].kpis
    kpis = []
    for i, k in enumerate(x for x in base if x.source_kind != "page"):
        fv = FigureValue(key=k.figure[0].key, value=15.0 + i, unit=k.unit, period=Period(label="Quarter to Sep 2026", end="2026-09-30", months=3), source=SourceRef(kind="results_xbrl"))
        kw = dict(id=k.id, name=k.name, unit=k.unit, definition=k.definition, source_kind=k.source_kind)
        if i < populated:
            worked = K.WorkedOut(words=list(words), parts=[
                FigureValue(key="part:0", value=35319, unit="units", period=fv.period), FigureValue(key="part:1", value=235478, unit="units", period=fv.period)]) if i == 0 else None
            kpis.append(K.LensKpi(**kw, values=[fv], status="populated", worked=worked, history=[
                fv.model_copy(update={"period": Period(label=lab, end=end, months=3)}) for lab, end in (QUARTERS if over_time else QUARTERS[-1:])]))
        else:
            kpis.append(K.LensKpi(**kw, values=[FigureValue(key=k.figure[0].key, state="unavailable", flags=["not stored yet: x"])], gap="not_read_yet"))
    return m.model_copy(update={"header": m.header.model_copy(update={"family": "autos"}), "lens": m.lens.model_copy(update={"family": "autos", "kpis": kpis})})


def test_the_page_says_a_worked_out_figure_s_arithmetic_with_figures_of_the_model():
    m = _autos(3)
    sec = next(s for s in deck.build(m).sections if s.kind == "lens")
    tile = next(b for b in sec.blocks if b.kind == "kpi_tiles").meta["tiles"][0]
    refs = [x["ref"] for x in tile["sub"] if x.get("ref")]
    assert refs == ["kpi:unit_sales:part:0", "kpi:unit_sales:part:1"]
    assert "".join(x["text"] for x in tile["sub"]) == "Quarter to Sep 2026: exports 35,319 over units sold 235,478"
    row = next(b for b in sec.blocks if b.id == "lens_rest").rows[0]["cells"]["what"]
    assert "".join(x["text"] for x in row) == "Exports 35,319 over units sold 235,478"
    assert (L._was("Units sold"), L._was("Cost of funds"), L._was("NII / assets"), L._was("Deal wins (total contract value)"), L._was("Gross NPA")) == (
        "were", "was", "was", "were", "was")


def _lens(m):
    return next(s for s in deck.build(m).sections if s.kind == "lens")


def _said(spans):
    return "".join(x["text"] for x in spans)


def test_a_page_with_charts_names_at_most_six_measures_without_a_figure():
    names = [k.name for k in _autos(3).lens.kpis if k.gap]
    assert len(names) > L.NAMES_MOST + 1
    said = _said(next(b for b in _lens(_autos(3, over_time=True)).blocks if b.id == "lens_missing").rows[0]["spans"])
    assert " and others." in said and names[L.NAMES_MOST - 1] in said and names[L.NAMES_MOST] not in said
    assert " and others" not in _said(next(b for b in _lens(_autos(7, over_time=True)).blocks if b.id == "lens_missing").rows[0]["spans"])


def test_arithmetic_too_long_for_a_tile_over_the_charts_is_in_the_appendix_and_the_tile_says_so():
    def tile(m):
        return _said(next(b for b in _lens(m).blocks if b.kind == "kpi_tiles").meta["tiles"][0]["sub"])
    long = ("Exports of every kind of vehicle ", " over all of the units sold at home and abroad ", "")
    short_, long_ = _autos(7, over_time=True), _autos(7, over_time=True, words=long)
    assert tile(short_) == "Quarter to Sep 2026: exports 35,319 over units sold 235,478"
    assert not [b for b in _lens(short_).blocks if b.id == "lens_worked_more"]
    assert tile(long_) == "Quarter to Sep 2026, worked out"
    assert L.WORKED_LINE in _said(next(b for b in _lens(long_).blocks if b.id == "lens_missing").rows[0]["spans"])
    more = next(b for b in _lens(long_).blocks if b.id == "lens_worked_more")
    assert _said(more.rows[0]["cells"]["how"]) == "Exports of every kind of vehicle 35,319 over all of the units sold at home and abroad 235,478"
    assert tile(_autos(3, words=long)).startswith("Quarter to Sep 2026: exports of every kind")          # no charts on the page: said on it
    five = _lens(_autos(5, words=long))                                                   # a full row of tiles: the table's row under them says it
    assert tile(_autos(5, words=long)) == "Quarter to Sep 2026"
    assert _said(next(b for b in five.blocks if b.id == "lens_rest").rows[0]["cells"]["what"]).startswith("Exports of every kind")


@pytest.mark.parametrize("have, listed", [(5, True), (6, False), (0, True)])
def test_an_industry_page_without_half_its_figures_is_listed_and_held_under_a(have, listed):
    m = _autos(have)                                             # twelve measures of its own
    spec = deck.build(m)
    js = reading._doc(spec)
    # (changed on purpose, R211: with none read the page is left out, and the check still counts what was looked for, from the model)
    assert reading.industry_measures(js, None if have else m) == (have, 12)
    got = [f for f in run.docs(m, spec, laid=False).findings if f.code == "W8"]
    assert bool(got) is listed
    if listed:
        assert got[0].severity == "P1" and f"{have or 'none'} of the 12 measures" in got[0].message       # never a P0: the deck is still served
        from app.theme_engine.gates.run import grade
        r = run.held_under_a(grade(got))
        assert (r.grade, r.score, r.passed) == ("B", run.HELD_SCORE if have else run.EMPTY_SCORE, True)


def test_a_theme_s_industry_page_without_half_its_figures_is_listed():
    from types import SimpleNamespace as NS
    def model(n):
        rows = [{"id": str(i), "core": True, "status": "populated" if i < n else "not_disclosed"} for i in range(10)]
        return NS(lens=NS(family="autos", kpi_status={"autos": rows + [{"id": "x", "core": False, "status": "not_disclosed"}]}))
    s = {"kind": "sector_lens", "id": "sector_lens"}
    assert design.lens_findings(model(5), "analysis:sector_lens", s) == []
    f, = design.lens_findings(model(4), "analysis:sector_lens", s)
    assert (f.code, f.severity) == ("D24", "P1") and "4 of the 10 measures" in f.message
    assert design.lens_findings(model(0), "analysis:layer:x", {"kind": "layer", "id": "layer:x"}) == []


def test_a_grade_of_older_checks_never_keeps_an_older_build_served():
    old = {"id": "good", "grade": "A", "score": 100, "counts": {"P0": 0}}                     # kept before W8 existed
    new = {"id": "new", "grade": "B", "score": 94, "counts": {"P0": 0}, "gates_v": 9}
    got = best.choose([new, old])
    assert got["served"] == "new" and "is the newest data" in got["why"]
    # (changed on purpose, rel247): of one version, the new build too
    assert best.choose([new, {**old, "gates_v": 9}])["served"] == "new"
    assert best.choose([{**new, "counts": {"P0": 1}}, old])["served"] == "good"              # never one with a P0
    from app.company_engine import switch, versions
    assert switch.summary(run.docs(_autos(7), deck.build(_autos(7)), laid=False))["gates_v"] == versions.version("gates")


# ---------- asked for once, on demand ----------
@pytest.fixture
def asked(monkeypatch):
    monkeypatch.setenv("MEASURE_READS", "1")
    MR.forget()
    RD.forget()
    from app.intel import kpi_collect as C
    said = {"wants": True, "reads": [], "updates": []}
    monkeypatch.setattr(C, "wants", lambda sym, fam="", now=None: said["wants"])
    monkeypatch.setattr(C, "read_now", lambda sym, fam, segments=False, now=None: said["reads"].append((sym, fam, segments)) or {"outcome": "read"})
    monkeypatch.setattr(MR, "_updates_due", lambda sym, now: True)
    monkeypatch.setattr(MR, "_read_updates", lambda sym, now: said["updates"].append(sym) or {"found": 1, "read": 1})
    monkeypatch.setattr(MR, "_family", lambda r, sym: ("autos", True))
    yield said
    MR.forget()
    RD.forget()


def test_a_deck_s_click_reads_its_measures_sources_once(asked):
    fn = MR.runners("IN", "MARUTI")["measures"]
    assert "measures" in RD.KINDS and RD.WORDS["measures"]
    got = fn()
    assert asked["reads"] == [("MARUTI", "autos", True)] and asked["updates"] == ["MARUTI"] and got["presentation"]["outcome"] == "read"
    assert MR.landed_at("IN", "MARUTI") > 0 and MR.runners("IN", "MARUTI") == {}             # remembered: not looked at again for AGAIN
    assert MR.due("IN", "MARUTI", datetime.now(timezone.utc) + timedelta(hours=7))
    asked["wants"] = False
    MR.forget()
    MR.run("IN", "TCS")
    assert asked["reads"] == [("MARUTI", "autos", True)]                                    # its presentation was read: no AI read


def test_a_page_s_open_queues_the_company_within_the_decks_daily_budget(asked, monkeypatch):
    monkeypatch.setattr(MR.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda self: None})())
    monkeypatch.setenv("COMPANY_READS_PER_DAY", "2")
    assert MR.want("IN", "MARUTI") and not MR.want("IN", "MARUTI") and MR.want("IN", "TCS")
    assert not MR.want("IN", "INFY")                                                         # the day's companies are spent
    assert MR._q == [("IN", "MARUTI"), ("IN", "TCS")]
    MR._work()                                                                               # one at a time, then the worker stops
    assert [x[0] for x in asked["reads"]] == ["MARUTI", "TCS"] and MR._worker["on"] is False


def test_the_switch_turns_the_reads_off_and_a_read_that_brings_nothing_builds_nothing_again(asked, monkeypatch):
    assert MR.gained({"presentation": {"outcome": "rows"}}) and MR.gained({"updates": {"read": 1}})
    assert not MR.gained({"updates": {"found": 0, "read": 0}, "presentation": None})
    monkeypatch.setenv("MEASURE_READS", "0")
    assert MR.runners("IN", "MARUTI") == {} and not MR.want("IN", "MARUTI")


def test_a_failed_read_leaves_the_other_and_raises_nothing(asked, monkeypatch):
    def down(sym, now):
        raise RuntimeError("the exchange turned the read away")
    monkeypatch.setattr(MR, "_read_updates", down)
    got = MR.run("IN", "MARUTI")
    assert "not read" in got["updates"] and asked["reads"]


def test_filings_an_earlier_reader_read_are_read_again_with_the_click(monkeypatch):
    piece = {"docs": {"a": {"end": "2026-09-30", "reader": RX.READER - 1}, "b": {"end": "2026-06-30", "reader": RX.READER - 1}}}
    monkeypatch.setattr(RX, "stored", lambda r, s: piece)
    assert RD.old_filings("IN", "MARUTI")
    piece["docs"]["a"]["reader"] = RX.READER
    assert not RD.old_filings("IN", "MARUTI")                    # the newest is read: the rest are the idle turn's
    monkeypatch.setattr(RX, "stored", lambda r, s: None)
    assert not RD.old_filings("IN", "MARUTI")


# ---------- the collector ----------
IST = timezone(timedelta(hours=5, minutes=30))


class Kv:
    def __init__(self):
        self.d = {}

    def get_setting(self, k):
        return self.d.get(k)

    def set_setting(self, k, v):
        self.d[k] = v


def test_a_company_the_exchange_could_not_be_asked_about_at_night_is_due_when_the_night_ends(monkeypatch):
    from app.intel import kpi_collect as C
    kv, asked_ = Kv(), []
    monkeypatch.setattr(C, "_db", lambda: kv)
    monkeypatch.setattr(C, "from_exchange", lambda sym, today, problems: asked_.append(sym) or (None, ""))
    C.setup(feed=lambda: object(), docs=lambda: object())
    try:
        kv.set_setting(C.WANT_KEY, json.dumps({"MARUTI": {"fam": "autos", "rev": 1.0, "rank": 0, "seg": False, "themes": ["t"], "day": "2026-12-22"}}))
        night = datetime(2026, 12, 23, 2, 0, tzinfo=IST)
        ask = lambda s, t: "{}"                                  # noqa: E731
        C.tick(night, None, ask)
        assert asked_ == [] and "not looked up yet" in C.stored("MARUTI")["none"]
        C.tick(night + timedelta(hours=3), None, ask)            # still night: not looked at again
        assert asked_ == []
        C.tick(datetime(2026, 12, 23, 7, 5, tzinfo=IST), None, ask)      # was: 20 hours later, at night again, for good
        assert asked_ == ["MARUTI"]
        C.tick(datetime(2026, 12, 23, 12, 0, tzinfo=IST), None, ask)
        assert asked_ == ["MARUTI"]
    finally:
        C.setup()


def test_the_results_season_s_presentation_is_read_before_an_investor_day_s():
    from app.intel import kpi_collect as C
    docs = [{"url": "day", "filed_at": "2026-12-07"}, {"url": "results", "filed_at": "2026-10-23"}, {"url": "last", "filed_at": "2026-07-24"}]
    assert [d["url"] for d in C.prefer(docs)] == ["results", "day", "last"]
    assert C.prefer([{"url": "q3", "filed_at": "2027-01-20"}, *docs])[0]["url"] == "q3"       # a newer quarter's always first


def test_a_click_s_own_read_is_one_ai_read_counted_apart(monkeypatch):
    from app.intel import kpi_collect as C
    from tests.fake_doc_store import MemoryDocStore
    kv = Kv()
    monkeypatch.setattr(C, "_db", lambda: kv)
    C.setup()
    st = MemoryDocStore()
    text = "Q2 FY'27 Q2 FY'26 Change\nSales Volume 696,654 550,874 26.5%\nKey Financial Ratios (% of Net Sales)\nMaterial Cost 79.9% 75.7% 420 bps"
    for u, d in (("https://x/results.pdf", "2026-10-27"), ("https://x/day.pdf", "2026-12-07")):
        st.save({"url": u, "link": u, "title": "Investor Presentation", "filed_at": d, "kind": "presentation", "region": "IN", "symbol": "MARUTI"}, [(1, text)])
    calls = []

    def ask(system, t):
        calls.append(t)
        return json.dumps({"figures": [{"key": "rm_share", "value": "79.9", "unit": "%", "period": "Q2 FY27", "quote": "Material Cost 79.9% 75.7% 420 bps"}]})
    now = datetime(2026, 12, 23, 12, 0, tzinfo=IST)
    assert C.wants("MARUTI", "autos", now) and C.read_now("MARUTI", "autos", now=now, store=st, ask=ask)["outcome"] == "read"
    rec = C.stored("MARUTI")
    assert len(calls) == 1 and rec["doc"]["url"] == "https://x/results.pdf"
    assert C.used(now) == {"reads": 0, "lookups": 0, "again": 0, "click": 1}
    assert [(m["key"], m["v"]) for m in rec["measures"]] == [("rm_share", 79.9)]
    assert not C.wants("MARUTI", "autos", now) and C.read_now("MARUTI", "autos", now=now, store=st, ask=ask) is None and len(calls) == 1


# ---------- the theme reads the same figure ----------
def test_a_member_s_measure_is_worked_out_as_on_its_own_deck():
    from types import SimpleNamespace as NS
    from app.theme_engine import pipeline
    piece = {"docs": {"u": filing(basis="consolidated", q={"revenue": 18226.0}, cost={"materials": 6408.0, "purchases": 3654.0, "stock_change": -507.0})}}
    fig = CompanyFigures(symbol="HINDUNILVR", region="IN")
    got = pipeline._worked("IN", "HINDUNILVR", "fmcg", fig, None, None, NS(filed=lambda s: piece))
    assert round(got.ops.kpis["gross_margin"].value, 1) == 47.6
    assert pipeline._worked("IN", "HINDUNILVR", "fmcg", fig, None, None, NS()) is fig


# ---------- found on the sample's own pages ----------
def test_a_stated_figure_stands_against_a_later_one_worked_out_for_half_a_year():
    f = CompanyFigures(symbol="DLF", region="IN")
    def at(end):
        fv = FigureValue(key="net_debt", value=-15200.0, unit="₹ crore", period=Period(label="x", end=end), source=SourceRef(kind="business_update"))
        return f.model_copy(update={"ops": f.ops.model_copy(update={"kpis": {"net_debt": fv}})})
    d = filing(basis="consolidated", balance={"borrowings_long": 200.0, "borrowings_short": 114.0, "cash": 3966.0})
    work = W.worked(inputs([d]), "real_estate", f)
    assert work["net_debt"].points[0].value == -3652.0
    assert W.applied(at("2026-06-30"), work).ops.kpis["net_debt"].value == -15200.0
    assert W.applied(at("2025-12-31"), work).ops.kpis["net_debt"].value == -3652.0


def test_a_net_debt_without_the_leases_says_so_in_its_name():
    """26 Dec, IndiGo's live deck: "Net debt" of net cash on one page beside borrowings that are mostly aircraft leases on another."""
    from app.company_engine.contracts import LensKpi, WorkedOut
    from app.company_engine.docs.sections.lens import said_name
    work = W.worked(inputs([filing(basis="consolidated", balance={"borrowings_long": 200.0, "borrowings_short": 114.0, "cash": 3966.0})]), "airlines",
                    CompanyFigures(symbol="INDIGO", region="IN"))
    k = LensKpi(id="net_debt", name="Net debt", worked=WorkedOut(words=list(work["net_debt"].points[-1].words)))
    assert said_name("Net debt", k) == "Net debt, leases left out" and said_name(said_name("Net debt", k), k) == "Net debt, leases left out"
    assert said_name("Net debt", LensKpi(id="net_debt")) == said_name("Net debt", None) == "Net debt"      # the company's own figure, its own words


def test_a_general_insurer_is_not_asked_a_life_insurer_s_measures():
    off = S.other_kind({"sector_metrics": {"kind": "GI"}}, "insurance")
    assert "vnb_margin" in off and "combined_ratio" not in off and "solvency" not in off
    assert "combined_ratio" in S.other_kind({"sector_metrics": {"kind": "LI"}}, "insurance") and S.other_kind({"sector_metrics": {"kind": "LI"}}, "banks") == {}
    lz, _ = S.company_lens(CompanyFigures(symbol="ICICIGI", region="IN"), "insurance", False, True, "IN", "ICICIGI", off=off)
    assert next(k for k in lz.kpis if k.id == "vnb_margin").gap == "source_unavailable"
    assert next(k for k in lz.kpis if k.id == "combined_ratio").gap == "not_read_yet"


def test_a_us_company_lists_no_measure_only_indian_filings_state():
    ids = {m["id"] for m in L.family_measures("fmcg", "US")}
    assert "rural_share" not in ids and "gross_margin" in ids and "rural_share" in {m["id"] for m in L.family_measures("fmcg", "IN")}
    assert "india_share" not in {m["id"] for m in L.family_measures("pharma", "US")}


# ---------- a US company, out of the SEC's company facts ----------
def _facts(**series):
    """Company facts: {tag: {period end: value in $ million}}, a quarter's flow or (a tag in capitals of BAL) a balance."""
    from datetime import date
    out = {}
    for tag, (kind, vals) in series.items():
        rows = []
        for end, v in vals.items():
            e = date.fromisoformat(end)
            start = {"q": e - timedelta(days=91), "y": e - timedelta(days=364)}.get(kind)
            rows.append({"end": end, "val": v * 1e6, "filed": end, "form": "10-K" if kind == "y" else "10-Q", **({"start": start.isoformat()} if start else {})})
        out[tag] = {"units": {"USD": rows}}
    return {"facts": {"us-gaap": out}}


QS = ("2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")


def test_a_us_bank_s_and_a_us_maker_s_measures_from_their_filed_quarters():
    from app.company_engine.figures import us_lines as U
    q = lambda *v: ("q", dict(zip(QS, v)))                       # noqa: E731
    b = lambda *v: ("i", dict(zip(QS, v)))                       # noqa: E731
    docs = U.docs_from(_facts(InterestIncomeExpenseNet=q(23966, 24500, 25200, 26100, 27036), NoninterestIncome=q(22000, 21000, 23000, 24000, 23136),
                              NoninterestExpense=q(24000, 24500, 25000, 26000, 27295), Deposits=b(2548476, 2600000, 2650000, 2700000, 2780793),
                              Assets=b(4560205, 4600000, 4800000, 5015000, 5091545), RevenuesNetOfInterestExpense=q(45966, 45500, 48200, 50100, 50172),
                              FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss=b(1409488, 1430000, 1470000, 1520000, 1558369)))
    piece = {"docs": docs}
    fig = CompanyFigures(symbol="JPM", region="US")
    # (changed on purpose, R211: these are a theme's member's, read by the theme's lens; the company's own deck: test_usmeas211)
    work = W.worked({"region": "US", "symbol": "JPM", "filed": piece}, "banks", fig, None, S.ranges("banks"), member=True)
    now = {k: round(w.points[-1].value, 1) for k, w in work.items()}
    assert now == {"cost_income": 54.4, "cd_ratio": 56.0, "nii_assets": 2.1, "nii_growth": 12.8, "deposit_growth": 9.1, "advances_growth": 10.6}
    assert work["cost_income"].points[-1].parts[0] == ("Costs other than interest", 27295.0, "$ million")
    ko = U.docs_from(_facts(Revenues=q(12455, 11822, 12472, 12535, 13380), CostOfGoodsAndServicesSold=q(4600, 4500, 4700, 4800, 4930), GrossProfit=q(7855, 7322, 7772, 7735, 8450)))
    got = W.worked({"region": "US", "symbol": "KO", "filed": {"docs": ko}}, "fmcg", CompanyFigures(symbol="KO", region="US"), member=True)
    assert round(got["gross_margin"].points[-1].value, 1) == 63.2 and len(got["gross_margin"].points) == 5


def test_a_us_company_s_lines_are_read_once_a_week(monkeypatch):
    from app.company_engine.figures import us_lines as U
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    kept = {}

    class Sec:
        def cik(self, s):
            return 21344

        def _json(self, path):
            assert path == "/api/xbrl/companyfacts/CIK0000021344.json"
            return _facts(Revenues=("q", dict(zip(QS, (1.0, 2.0, 3.0, 4.0, 5.0)))))

        def submissions(self, cik):
            return {}

        # changed on purpose, R211: the lines are read through the SEC client's one reader of a company's facts (sec.SEC.facts_of), which adds the
        # quarterly reports the company facts lack; the document asked for is the same
        # changed on purpose, Release 234: the ticker asked for goes with it, so a company under a new parent still finds its earlier reports
        def facts_of(self, cik, subs, symbol=""):
            assert symbol == "KO"
            return {"facts": self._json(f"/api/xbrl/companyfacts/CIK{cik:010d}.json"), "before": None, "filed_with": None}
    got = U.refresh("KO", Sec(), now, put=lambda r, s, v: kept.update({(r, s): v}) or True)
    assert got["read"] == 1 and got["kept"] and len(kept[("US", "KO")]["docs"]) == 5
    assert not U.due("KO", now + timedelta(days=2), kept[("US", "KO")]) and U.due("KO", now + timedelta(days=8), kept[("US", "KO")])
    monkeypatch.setattr(RX, "stored", lambda r, s: None)
    assert U.due("KO", now) and RD.filings_missing("US", "KO", now)


# ---------- the collector's reading of a chart ----------
CHART = ("CONSOLIDATED HIGHLIGHTS\nSales Volume (MnT)\n16.6 17.1 16.5\nQ2FY’26 Q1FY’27 Q2FY’27\nNSP (₹/bag Cement)\n258 257 255\nQ2FY’26 Q1FY’27 Q2FY’27\n")


def test_a_chart_s_row_is_read_by_the_axis_under_it():
    from datetime import date
    from app.intel import kpi_collect as C
    it = next(i for i in C.items_for("cement") if i.key == "cem_volume")
    filed, packed = date(2026, 10, 29), C.compact(CHART)
    def read(value, quote="Sales Volume (MnT) 16.6 17.1 16.5", period="Q2 FY27"):
        return C.check_figure(it, {"value": value, "unit": "MnT", "period": period, "quote": quote}, CHART, packed, filed)
    fig, why = read("16.5")
    assert (fig["v"], fig["period"]) == (16.5, "Q2 FY27")                                   # was held: "headings name Q2 FY27 nowhere"
    assert [(x["period"], x["v"]) for x in C.stated_periods(it, fig, CHART, packed, filed)] == [("Q2 FY26", 16.6), ("Q1 FY27", 17.1)]
    assert read("16.6")[0] is None and "not in Q2 FY27's column" in read("16.6")[1]         # the year-ago bar is never this quarter's
    assert read("16.5", quote="16.6 17.1 16.5")[0]["quote"] == "Sales Volume (MnT) 16.6 17.1 16.5"      # quoted without its title
    assert read("257", quote="258 257 255")[0] is None                                      # another chart's row: its title is not this measure's
    assert C.period_of("Q2-2027")[0].isoformat() == "2026-09-30" and C.period_of("30-Sept-2026")[0].isoformat() == "2026-09-30"


def test_a_document_an_earlier_reader_left_mostly_unread_is_read_once_more():
    from app.intel import kpi_collect as C
    asked = [i.key for i in C.items_for("nbfc")]
    rec = {"doc": {"url": "u", "filed_at": "2026-12-07"}, "asked": asked, "measures": [], "family": "nbfc"}
    assert C._due(rec, "u", set(asked), 0.0) and not C._due({**rec, "reader": C.READER}, "u", set(asked), 0.0)
    assert not C._due({**rec, "measures": [{}] * len(asked)}, "u", set(asked), 0.0)


# ---------- the pictures the coordinator read: a title's unit, tiles of one size in even rows, words a reader knows ----------
@pytest.mark.parametrize("unit, name, want", [
    ("million tonnes", "Crude throughput", ("", " million tonnes")), ("million sq ft", "Area sold", ("", " million sq ft")), ("MW", "Installed capacity", ("", " MW")),
    ("days", "Average stay", ("", " days")), ("days", "Inventory days", ("", "")), ("units", "Units sold", ("", "")), ("million", "Subscribers", ("", " million")),
    ("₹ a month", "ARPU", ("₹", " a month")), ("₹ lakh", "EBITDA per bed", ("₹", " lakh")), ("₹", "Revenue per vehicle", ("₹", "")), ("$ a barrel", "Gross refining margin", ("$", " a barrel")),
    ("MTPA", "Cement capacity", ("", " million tonnes a year")), ("₹ crore", "Order book", ("", "")), ("%", "CASA ratio", ("", "")), ("x", "Book-to-bill", ("", "")), ("count", "Stores", ("", ""))])
def test_a_title_says_the_unit_its_figure_does_not_print(unit, name, want):
    assert L.unit_around(unit, name) == want


def test_every_lens_unit_is_said_by_the_figure_or_by_the_title():
    from app.theme_engine.docs import fmt
    for u in {k.unit for sp in library.load().values() for k in sp.kpis if k.unit}:
        printed = fmt.kind_of("x_measure", unit=u) in ("pct", "chg", "x", "amt") or u == "count"
        assert printed or L.unit_around(u, "Measure") != ("", ""), u


def test_a_title_reads_as_a_sentence_with_its_unit():
    m = {"id": "throughput", "name": "Crude throughput", "unit": "million tonnes", "labels": ["Sep 2025", "Quarter to Sep 2026"], "median_ref": ""}
    words = "".join(x if isinstance(x, str) else "20.6" for x in L.titled(m, "was"))
    assert words == "Crude throughput was 20.6 million tonnes in the quarter to Sep 2026"
    arpu = {**m, "name": "ARPU", "unit": "₹ a month"}
    assert "".join(x if isinstance(x, str) else "219" for x in L.titled(arpu, "was", first="Sep 2025")) == "ARPU was ₹219 a month in the quarter to Sep 2026, from ₹219 in Sep 2025"


def test_tiles_print_their_figures_at_one_size_and_fill_even_rows():
    from app.theme_engine.layout import checks
    from app.theme_engine.viz import tiles as T
    assert [T.rows_of(n, 3) for n in (1, 3, 4, 5, 7)] == [[1], [3], [2, 2], [3, 2], [3, 2, 2]] and T.rows_of(7, 4) == [4, 3] and T.rows_of(4, 4) == [4]
    ts = [{"label": "Crude throughput (million tonnes)", "value": "20.6", "sub": "Quarter to Sep 2026", "series": [20.8, 20.6]},
          {"label": "Net debt", "value": "₹1.25 lakh cr", "sub": "Sep 2026, worked out", "series": [1, 2, 3]},
          {"label": "Retail area (million sq ft)", "value": "78.4", "sub": "Quarter to Jun 2026"},
          {"label": "Order inflow growth", "value": "+37.8%", "sub": "Quarter to Sep 2026: orders won ₹6,230 cr, against ₹4,520 cr a year before"},
          {"label": "ARPU", "value": "219", "sub": "Quarter to Sep 2026"}]
    for n, w, h in ((4, 12.0, 2.6), (4, 9.0, 3.1), (5, 12.0, 3.1)):
        sc = T.kpi_tiles(ts[:n], w=w, h=h)
        figures = [x for x in sc.texts() if x.role == "number"] if callable(getattr(sc, "texts", None)) else [x for x in sc.items if getattr(x, "role", "") == "number"]
        assert len(figures) == n and len({x.size for x in figures}) == 1
        boxes = [x for x in sc.items if getattr(x, "role", "") == "tile"]
        for top in {round(b.y, 3) for b in boxes}:
            row = [b for b in boxes if round(b.y, 3) == top]
            assert max(b.x + b.w for b in row) == pytest.approx(max(b.x + b.w for b in boxes)) and min(b.x for b in row) == pytest.approx(min(b.x for b in boxes))
        assert checks.check_scene(sc) == []


def test_the_page_says_not_found_in_the_documents_read_so_far():
    sec = _lens(_autos(7, over_time=True))
    line = _said(next(b for b in sec.blocks if b.id == "lens_missing").rows[0]["spans"])
    assert line.startswith("Not found in the documents read so far: ") and "stored" not in line
    table = next(b for b in sec.blocks if b.id == "lens_table")
    assert all(r["cells"]["why"]["text"] != "–" for r in table.rows if not r["cells"]["latest"].get("ref"))            # the reason stays in the table
    assert "tored yet" not in str(deck.build(_autos(0)).model_dump()) + str(_lens(_autos(3)))      # (R211: with none read the page is left out)
