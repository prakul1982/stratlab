"""Release 265 (round 47): year ends that moved, in the last three places that took a growth rate by the column's number or order."""
from datetime import date

import pytest

from app import data_rules, year_ends
from app.company_engine.contracts import NotComparable, Statements, YearCol
from app.company_engine.figures import sector
from app.company_engine.model import ratios as R
from app.intel import grounding, sec
from app.theme_engine.contracts import FigureValue, Period


def line(*xs):
    """[(label, last day, months, value)] as a statement line."""
    return [FigureValue(key="sales", value=v, period=Period(label=n, end=e, months=m)) for n, e, m, v in xs]


MOVED = line(("Sep 2020", "2020-09-30", 12, 100.0), ("Sep 2021", "2021-09-30", 12, 120.0), ("Dec 2022", "2022-12-31", 12, 150.0), ("Dec 2023", "2023-12-31", 12, 165.0))
SHORT = line(("Jun 2024", "2024-06-30", 12, 100.0), ("Mar 2025", "2025-03-31", 9, 80.0), ("Mar 2026", "2026-03-31", 12, 110.0))


def test_a_last_day_is_a_month_as_its_column_is():
    assert year_ends.month("2021-09-30") == year_ends.month("Sep 2021") and year_ends.month("2021") is None and year_ends.month("2021-13-01") is None
    assert year_ends.apart("2021-09-30", "2022-12-31") is False and year_ends.apart("2023-12-30", "2024-12-28") and year_ends.apart("2022-12-31", "2024-01-03")


def test_a_years_change_is_over_a_year_or_it_is_none():
    got = lambda xs, *a: [None if g is None else round(g, 1) for g, _ in R.yearly(xs, *a)]          # noqa: E731
    assert got(MOVED) == [20.0, None, 10.0] and got(SHORT) == [None, None]
    assert got(MOVED, {"Sep 2021"}) == [None, None, 10.0]          # a demerger's year


def test_a_measures_history_and_a_peers_hold_no_growth_over_a_moved_year_end():
    from types import SimpleNamespace as N
    key = next(k for k, v in sector.PAGE_SERIES.items() if v[0] == "growth")
    kpi = N(id="growth", unit="%", figure=(N(bucket="figures", key=key),))
    years = [YearCol(label=x.period.label, end=x.period.end, months=12) for x in MOVED]
    left = [NotComparable(year="Dec 2023", why="a demerger")]
    of = lambda nc: {p.period.label: round(p.value, 1) for p in sector.page_points(kpi, Statements(years=years, lines={sector.PAGE_SERIES[key][1]: MOVED}, not_comparable=nc), None, None, 12)}          # noqa: E731
    assert of([]) == {"Sep 2021": 20.0, "Dec 2023": 10.0} and of(left) == {"Sep 2021": 20.0}
    kpi.figure = (N(bucket="figures", key="sales_1y"),)
    peer = {"figures": N(history={sector.PEER_SERIES["sales_1y"]: MOVED})}
    assert sector.peer_history(kpi, peer) == {"2021-09": 20.0, "2023-12": 10.0}


def test_a_reads_growth_is_held_to_years_a_year_apart():
    rows = lambda *ys: [{"y": y, "v": v} for y, v in ys]          # noqa: E731
    f = grounding.PageFacts({"annual_trend": {"unit": "$ m", "revenue": rows(("Sep 2020", 100), ("Sep 2021", 120), ("Dec 2022", 150), ("Dec 2023", 165))}}, "US", date(2026, 1, 1))
    assert round(f.yoy("revenue", 2021)) == 20 and f.yoy("revenue", 2022) is None and round(f.yoy("revenue", 2023)) == 10
    assert f.cagr("revenue", 2020, 2023) is None and f.cagr("revenue", 2022, 2023) is not None
    plain = grounding.PageFacts({"annual_trend": {"unit": "$ m", "revenue": rows(("FY24", 100), ("FY25", 120))}}, "US", date(2026, 1, 1))
    assert round(plain.yoy("revenue", 2025)) == 20          # a column that names no month: nothing says otherwise


def test_a_documents_growth_is_worked_out_again_from_the_same_month_only():
    from app import adds_up
    cells = [{"text": str(v), "ref": f"st:sales@{y}", "value": float(v), "state": "ok"} for y, v in (("Sep 2020", 100), ("Sep 2021", 120), ("Dec 2022", 150), ("Dec 2023", 165))]
    doc = lambda xs: adds_up._worked(adds_up.Doc("company", {"header": {"symbol": "X"}}, {c["ref"]: c for c in xs}))          # noqa: E731
    assert doc(cells)["co:X:sales_cagr_3y"][0] is None          # Sep 2020 is three columns back and 39 months
    cells[0]["ref"] = "st:sales@Dec 2020"
    assert round(doc(cells)["co:X:sales_cagr_3y"][0], 1) == 18.2


def report(day, accn, form="10-K", **lines):
    """Facts of one report: {concept: [(start, end, $ m)]} as rows for year()-style facts."""
    return {c: [{"start": a, "end": e, "val": round(v * 1e6), "form": form, "filed": day, "accn": accn} for a, e, v in rows] for c, rows in lines.items()}


def filed(*reports, unit="USD"):
    got = {}
    for r in reports:
        for c, rows in r.items():
            got.setdefault(c, []).extend(rows)
    return {"us-gaap": {c: {"units": {unit: rows}} for c, rows in got.items()}}


Y = {y: (f"{y}-01-01", f"{y}-12-31") for y in range(2021, 2027)}


def test_a_net_line_proved_in_one_year_stands_in_the_next():
    """Borealis Foods: 30.1 of 2025 after its discounts is its result and its costs; 2024's 27.7 comes to its gross profit and cost alone, and stood as the 29.1 before them."""
    f = filed(report("2026-06-02", "b", Revenues=[(*Y[2024], 29.1), (*Y[2025], 31.476)], RevenuesNetOfInterestExpense=[(*Y[2024], 27.669), (*Y[2025], 30.08)],
                     GrossProfit=[(*Y[2024], 2.19), (*Y[2025], 3.512)], CostOfGoodsAndServicesSold=[(*Y[2024], 25.479), (*Y[2025], 26.568)],
                     OperatingIncomeLoss=[(*Y[2025], -11.036)], CostsAndExpenses=[(*Y[2025], 41.116)]))
    got = sec.revenue(f, "annual")
    assert {e[:4]: round(v / 1e6, 2) for e, v in got.items()} == {"2024": 27.67, "2025": 30.08}
    del f["us-gaap"]["CostsAndExpenses"]
    assert round(sec.revenue(f, "annual")["2024-12-31"] / 1e6, 1) == 29.1          # a gross profit alone may be of a part of the sales


def test_sales_of_accounts_since_replaced_dont_stand_beside_the_new_loss():
    """CONCORD: its amended report takes the hospitals out of 2024 and 2025, and gives no sales for 2025."""
    first = report("2026-04-29", "a", "20-F", Revenues=[(*Y[2023], 537.4), (*Y[2024], 384.0), (*Y[2025], 460.5)], NetIncomeLoss=[(*Y[2023], -297.7), (*Y[2024], -308.2), (*Y[2025], -92.8)])
    amended = report("2026-12-23", "b", "20-F/A", Revenues=[(*Y[2023], 537.4), (*Y[2024], 6.3)], NetIncomeLoss=[(*Y[2023], -297.7), (*Y[2024], 3640.5), (*Y[2025], -1532.6)])
    rev = {Y[y][1]: 1e6 for y in (2023, 2024, 2025)}
    assert sec.sales_superseded(filed(first, amended), "USD", rev) == {"2025-12-31"}
    assert sec.sales_superseded(filed(first), "USD", rev) == set()
    same = report("2026-12-23", "b", "20-F/A", Revenues=[(*Y[2024], 384.0)], NetIncomeLoss=[(*Y[2025], -93.1)])
    assert sec.sales_superseded(filed(first, same), "USD", rev) == set()          # the loss as it was: the sales are of the same accounts


def test_a_profit_misdated_in_a_later_report_takes_no_sales_away():
    """Nutanix: its report of 2026, whose income statement starts at 2024, files 1,506.8 under the year to Jul 2023, a loss of 254.6 in the three reports before it; its sales of 1,862.9 stand."""
    first = report("2023-09-21", "a", Revenues=[(*Y[2022], 1580.8), (*Y[2023], 1862.9)], NetIncomeLoss=[(*Y[2022], -797.5), (*Y[2023], -254.6)])
    later = report("2026-09-18", "b", Revenues=[(*Y[2024], 2148.8), (*Y[2025], 2537.9), (*Y[2026], 2955.0)], NetIncomeLoss=[(*Y[2023], 1506.8), (*Y[2024], -124.8), (*Y[2025], 188.4)])
    assert sec.sales_superseded(filed(first, later), "USD", {Y[2023][1]: 1862.9e6}) == set()
    assert "another basis" in sec.superseded_note(["Dec 2025"]) and sec.superseded_note([]) == ""


def test_interest_earned_is_no_cost_when_its_line_has_a_minus():
    """Finance of America's 2024: -16.7 as interest cost outside its operations and 16.7 as net interest income are one figure."""
    of = lambda net: filed(report("2026-03-13", "b", InterestExpenseNonoperating=[(*Y[2024], -16.7), (*Y[2025], 57.6)], InterestIncomeExpenseNonoperatingNet=[(*Y[2024], net), (*Y[2025], -57.6)],          # noqa: E731
                                  InterestExpenseDebt=[(*Y[2024], 41.4), (*Y[2025], 57.5)], InterestExpenseOperating=[(*Y[2024], 1637.0), (*Y[2025], 1659.0)]))
    assert {e[:4]: round(v / 1e6, 1) for e, v in sec.interest_cost(of(16.7), "annual").items()} == {"2024": 41.4, "2025": 57.6}
    assert round(sec.interest_cost(of(-16.7), "annual")["2024-12-31"] / 1e6, 1) == 16.7          # a cost by its other line: only the minus is one too many


def test_a_shells_years_go_when_the_company_it_took_in_reports():
    """Citius Oncology went public by a shell: its year to Sep 2023 (-12.7) is its own, those to Dec 2022 and 2023 (0.4, 2.4) are the shell's."""
    shell = report("2024-04-16", "a", NetIncomeLoss=[(*Y[2022], 0.4), (*Y[2023], 2.4)])
    own = report("2024-12-27", "b", NetIncomeLoss=[("2022-10-01", "2023-09-30", -12.7), ("2023-10-01", "2024-09-30", -21.2)])
    def left(*reports, rev=None):
        f = filed(*reports)
        ni, op = sec.flows(f, ("NetIncomeLoss",), "annual", "USD"), {"2022-12-31": 1.0, "2023-09-30": 1.0}
        sec._another_companys_years(f, "USD", [rev or {}, ni, op])
        assert set(op) <= set(ni)
        return sorted(ni)
    assert left(shell, own) == ["2023-09-30", "2024-09-30"]
    near = report("2024-12-27", "b", NetIncomeLoss=[("2022-10-01", "2023-09-30", 1.9), ("2023-10-01", "2024-09-30", -21.2)])
    assert len(left(shell, near)) == 4          # a year end moved: its own year, and near in size
    assert len(left(shell, own, rev={"2023-12-31": 5e6})) == 4          # (two with sales: one_calendar's)


def test_a_shareholders_loss_is_asked_of_their_other_lines():
    end = "2025-12-31"
    f = filed(report("2026-03-01", "b", ComprehensiveIncomeNetOfTax=[(*Y[2025], -3.5)]))
    said = sec.lost_by(f, "USD", lambda cs: sec.flows(f, cs, "annual", "USD"), (340, 380))
    assert said(end, -3.9e6) and not said(end, -30e6) and not said("2024-12-31", -3.9e6)
    f = {"us-gaap": {"RetainedEarningsAccumulatedDeficit": {"units": {"USD": [{"end": e, "val": v, "form": "10-K", "filed": "2026-03-01"} for e, v in (("2024-12-31", -20e6), (end, -24e6))]}}}}
    said = sec.lost_by(f, "USD", lambda cs: {}, (340, 380))
    assert said(end, -3.95e6) and not said(end, -2e6)
    assert sec.either_note(["Dec 2025"]).startswith("Net profit isn't shown for Dec 2025") and sec.either_note([]) == ""


def test_a_combined_companys_old_words_are_never_said_of_it(monkeypatch):
    """REalloys, rare-earth metals, "provides its subscribing members with a fully interactive audio and text based social media platform": its last annual report is the
    business's it was. None of its stored words is read for any page while the page says that the years filed are another company's."""
    from app import what_it_does as W
    from app.intel import routes, theme_routes as T
    words = {"about": "REalloys provides its subscribing members with a fully interactive audio and text based social media platform.", "was_about": "x y z", "at": "2026-12-01T00:00:00+00:00"}
    pages = {"ALOY": {"no_numbers": f"Since its report of 13 Nov 2026 {sec.ANOTHERS_YEARS}"}, "KO": {}}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: pages.get(s))
    monkeypatch.setattr(routes, "index_rows", lambda r: [{"symbol": "KO", "name": "Coca-Cola", "sales": 1.0}])
    monkeypatch.setattr(T, "FORMER_CACHE", T.TTLCache(max_items=10, max_bytes=10_000))
    monkeypatch.setattr(T, "_with_years", {"at": 0.0, "syms": set()})
    monkeypatch.setattr(T, "own_filings", lambda r, s: "")
    got, cut = T.own_got("US", "ALOY", words, "REalloys Inc.")
    assert cut and not got["about"] and "was_about" not in got and got["other"].startswith("REalloys provides")
    assert T.evidence_reader("US", {"ALOY": "REalloys Inc."})(["ALOY"])[0].get("ALOY") is None          # and nothing is read for it again
    W._cache.clear()
    assert W.said("US", "ALOY", words["about"], name="REalloys Inc.") is None
    kept = {"about": "The Coca-Cola Company makes soft drinks.", "at": words["at"]}
    assert T.own_got("US", "KO", kept, "Coca-Cola")[0]["about"] and not T.of_former_business("US", "KO") and not T.of_former_business("IN", "ALOY")


def test_a_margins_page_names_the_year_its_figures_are_of():
    """GCT Semiconductor: "Margins and returns" over lines that end at Dec 2024, in a deck of Dec 2025."""
    from tests.company_engine import fake_company as F
    from app.company_engine.narrative import headlines as H
    m = F.cement()
    was, last = [y.label for y in m.statements.years][-2:]
    def title(*none):
        series = {k: [*v[:-1], None] if k in none else v for k, v in m.ratios.series.items()}
        return H.joined(H.margins(m.model_copy(update={"ratios": m.ratios.model_copy(update={"series": series})}), m.header.symbol, last, False))
    assert title().startswith("The EBITDA margin was ") and f"in {last}" in title()
    t = title(*m.ratios.series)
    assert f" in {was}; the figures of {last} give none that can be read" in t and t.startswith("The EBITDA margin was ")


def india(years: dict, quarters: list, last="Sep 2026"):
    """An Indian company's tables: yearly sales by column, quarterly ones up to `last`."""
    m = year_ends.month(last)
    name = lambda x: f"{'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[(x - 1) % 12]} {(x - 1) // 12}"          # noqa: E731
    cols = [name(m - 3 * i) for i in range(len(quarters))][::-1]
    return {"pl": {"cols": [*years, "TTM"], "rows": {"Sales": [*years.values(), 1.0], "Net Profit": [1.0] * (len(years) + 1)}}, "growth": {"sales": {"3 Years": -19.0}, "profit": {}, "roe": {"3 Years": 9.0}},
            "cashflow": {"cols": list(years), "rows": {"Cash from Operating Activity": [2.0] * len(years)}}, "quarters": {"cols": cols, "rows": {"Sales": quarters}}}


@pytest.mark.parametrize("name,years,quarters,first_year,first_quarter", [
    ("VEDL", {"Mar 2023": 147308, "Mar 2024": 143727, "Mar 2025": 62717, "Mar 2026": 78437},
     [38945, 35541, 35509, 35764, 37634, 17063, 16686, 15754, 16736, 21337, 24609, 24205, 26356], "Mar 2025", "Dec 2024"),
    ("TMPV", {"Mar 2023": 345967, "Mar 2024": 434016, "Mar 2025": 366094, "Mar 2026": 335582},
     [105129, 110577, 119033, 107102, 83656, 94472, 98377, 87677, 72349, 70108, 105447, 95799, 96920], "Mar 2025", "Sep 2024"),
    ("QUESS", {"Mar 2023": 17158, "Mar 2024": 13695, "Mar 2025": 14967, "Mar 2026": 15305}, [4748, 4842, 3537, 3587, 3705, 4019, 3656, 3651, 3832, 3930, 3892, 4182, 4396], "Mar 2024", "Mar 2024"),
    ("COALINDIA", {"Mar 2023": 138252, "Mar 2024": 144762, "Mar 2025": 169177, "Mar 2026": 168400},
     [32776, 36154, 38213, 36465, 31182, 36859, 43962, 42919, 36553, 34924, 46490, 46255, 44179], "Mar 2025", "Jun 2025"),
    ("POONAWALLA", {"Mar 2023": 2177, "Mar 2024": 5418, "Mar 2025": 4190, "Mar 2026": 6790}, [739, 763, 915, 978, 989, 1057, 1166, 1314, 1542, 1818, 2115, 2330, 2624], "Mar 2025", "Sep 2023"),
    ("GODIGIT", {"Mar 2023": 7243, "Mar 2024": 8147, "Mar 2025": 9370, "Mar 2026": 10005}, [1905, 2286, 2256, 2105, 2234, 2436, 2594, 2236, 3300, 2570, 2711, 3624, 3089], "Mar 2023", "Jun 2025"),
    ("SHRIRAMFIN", {"Mar 2023": 30508, "Mar 2024": 36388, "Mar 2025": 43941, "Mar 2026": 48135},          # a few per cent apart: its years stay, and the page says so
     [8555, 8922, 9484, 9605, 10090, 10698, 11454, 11536, 11912, 12171, 12513, 13400, 13792], "Mar 2023", "Sep 2023"),
    ("moved with its quarters", {"Mar 2023": 90, "Mar 2024": 1200, "Mar 2025": 1320, "Mar 2026": 1210},          # both years as first filed, and their quarters without the business
     [250, 250, 250, 275, 275, 275, 275, 300, 300, 300, 310, 320, 320], "Mar 2026", "Jun 2025"),
    ("ONGC", {"Mar 2023": 632291, "Mar 2024": 601581, "Mar 2025": 612064, "Mar 2026": 608663},          # before and after excise duty in every year: no break
     [147614, 167357, 172137, 168968, 159331, 167213, 167749, 163106, 157914, 167423, 173801, 204987, 198263], "Mar 2023", "Sep 2023"),
    ("HDFCBANK", {"Mar 2023": 170754, "Mar 2024": 283649, "Mar 2025": 336367, "Mar 2026": 348615}, [75039, 78008, 79434, 81546, 83002, 85040, 86779, 87372, 86994, 87067, 87182, 90575, 95132], "Mar 2023", "Sep 2023"),
    ("BEL", {"Mar 2023": 17734, "Mar 2024": 20268, "Mar 2025": 23769, "Mar 2026": 27000},          # most of its year comes in one quarter
     [4009, 4162, 8564, 4244, 4605, 5771, 9149, 4440, 5792, 7154, 9614, 5500, 6400], "Mar 2023", "Sep 2023")])
def test_nothing_is_compared_across_two_bases_of_an_indian_companys_sales(name, years, quarters, first_year, first_quarter):
    p = india(years, quarters)
    got = data_rules.one_basis(p)
    assert (got["pl"]["cols"][0], got["quarters"]["cols"][0]) == (first_year, first_quarter), name
    assert all(len(v) == len(got[t]["cols"]) for t in ("pl", "cashflow", "quarters") for v in got[t]["rows"].values()) and got["pl"]["cols"][-1] == "TTM"
    gone = got.get("basis_gone", "")
    assert (got is p) == (not gone) and (first_year == "Mar 2023" or f"the years before {first_year}" in gone and not got["growth"]["sales"] and got["growth"]["roe"] and got["cashflow"]["cols"][0] == first_year)
    assert first_quarter == "Sep 2023" or f"the quarters before {first_quarter}" in gone


def test_a_piece_kept_before_the_rule_is_read_by_it_and_its_deck_says_so(monkeypatch):
    from app import computed
    from app.company_engine.figures import keep
    from app.intel import screener
    p = india({"Mar 2023": 147308, "Mar 2024": 143727, "Mar 2025": 62717, "Mar 2026": 78437}, [38945, 35541, 35509, 35764, 37634, 17063, 16686, 15754, 16736, 21337, 24609, 24205, 26356])
    was = {"hash": "h", "tables": {k: p[k] for k in ("pl", "cashflow", "quarters")}}
    monkeypatch.setattr(computed, "get", lambda *a, **k: {"value": was})
    got = keep.ComputedStore().get("IN", "VEDL")
    assert got["years_apart"] and got["hash"] == "h" and got["tables"]["pl"]["cols"] == ["Mar 2025", "Mar 2026", "TTM"] and was["tables"]["pl"]["cols"][0] == "Mar 2023"
    assert keep.ComputedStore().get("US", "X") is was
    assert keep.on_one_basis(got) == got          # read again, nothing more goes
    page = screener.told(p | {"basis": "consolidated", "name": "Vedanta Ltd"})
    assert page["restated_note"].startswith("Not shown: the years before Mar 2025 and the quarters before Dec 2024.") and "basis_gone" not in page
    assert keep.piece_of(page, "IN", "VEDL")["years_apart"]
    assert keep.piece_of(page, "IN", "VEDL")["tables"]["pl"]["cols"] == ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026", "TTM"]          # the store keeps every year, its reader the comparable ones
    assert not any(c.isdigit() for c in data_rules.ONE_BASIS_PLAIN)


def test_the_statements_keep_every_year_and_take_no_growth_over_the_change(monkeypatch):
    """The owner: nothing important is removed. Vedanta's and Coal India's ten years were down to two in the statements; the figures that compare years leave them out, the tables don't."""
    from app import company_tables as T, computed
    from app.intel import screener
    sales = [38945, 35541, 35509, 35764, 37634, 17063, 16686, 15754, 16736, 21337, 24609, 24205, 26356]
    p = india({"Mar 2023": 147308, "Mar 2024": 143727, "Mar 2025": 62717, "Mar 2026": 78437}, sales)
    p["quarters"]["rows"]["YoY Sales growth"] = [5.0] * 13
    p["pl"]["rows"]["Sales growth"] = [11.0, -2.0, -56.0, 25.0, 9.0]          # the source's own row of the years (Release 266)
    page = screener.told(p | {"basis": "consolidated", "name": "Vedanta Ltd", "unit": "₹ Cr"})
    assert page["pl"]["cols"][0] == "Mar 2025" and page["quarters"]["rows"]["YoY Sales growth"][:5] == [None, None, None, None, 5.0]
    see = {"full": True, "export": True}
    v = T.statements_view(page, "IN", "VEDL", see, ["consolidated"])
    rows = {r["label"]: r["values"] for s in v["sections"] for r in s["rows"]}
    assert v["cols"] == ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"] and v["years_stored"] == 4
    assert rows["Sales"] == [147308, 143727, 62717, 78437] and rows["Sales growth %"] == [None, -2.4, None, 25.1]
    assert rows["Sales growth"] == [11.0, -2.0, None, 25.0] and page["pl"]["rows"]["Sales growth"] == [None, 25.0, 9.0]
    q = {r["label"]: r["values"] for r in v["quarters"]["rows"]}
    assert v["quarters"]["cols"][0] == "Dec 2023" and q["Sales"] == sales[1:] and q["YoY Sales growth"] == [5.0] * 4 + [None] * 4 + [5.0] * 4
    said = " ".join(v["said"])
    assert "The years before Mar 2025 and the quarters before Dec 2024 were filed on another basis" in said and "Not shown" not in said
    # the same from the kept piece, while the source is busy
    piece = {**screener_piece(page), "fetched_at": "2026-12-30T05:00:00+00:00"}
    monkeypatch.setattr(computed, "get", lambda *a, **k: {"value": piece})
    monkeypatch.setattr("app.company_engine.figures.keep.current", lambda *a, **k: True)
    again = T.statements_view(T.kept_page("VEDL"), "IN", "VEDL", see, ["consolidated"])
    assert again["cols"] == v["cols"] and again["said"] == v["said"] and {r["label"]: r["values"] for s in again["sections"] for r in s["rows"]} == rows


def screener_piece(page):
    from app.company_engine.figures import keep
    return keep.piece_of(page, "IN", "VEDL")
