"""rel217 (the owner, 24 Dec: "all sheets in it are empty ... make a option of basic dcf and complex dcf and check that everything is given
properly"): the two DCF sheets of a company's Excel model (docs/workbook_dcf.py) over every golden company, Indian and US.

- never empty: no DCF result is blank, no sheet is mostly blank, no cell is an error, every figure fits its column;
- both sheets open on today's price wherever a growth from -20% to 60% a year gives it, and say so in words where none does;
- the full model's answer is what a separate working of the company's own figures gives, at its start, in every case, by either ending, year-end
  or mid-year; the tables around the inputs are the model run again at those inputs;
- a line that is not filed has a stated stand-in; years with a gap between them are never read as following each other;
- the page's calculator (frontend lib/dcf.ts) gives the same answers: this file writes and checks the figures its unit test reads
  (frontend/unit/fixtures/rel217-dcf.json; REGEN=1 writes them again)."""
import json
import os
from pathlib import Path

import pytest

from app import xlsx_book as X
from app.company_engine.docs import workbook as W
from app.company_engine.docs import workbook_dcf as D
from app.company_engine.gates.advice import banned_in
from app.company_engine.model import build as MB
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-24T00:00:00+00:00"
SHARED = Path(__file__).resolve().parents[3] / "frontend" / "unit" / "fixtures" / "rel217-dcf.json"
CASH, BOOK = ("maruti", "msft", "tcs", "tatapower", "sunpharma"), ("hdfcbank", "bajfinance")


@pytest.fixture(scope="module")
def models():
    return {s: MB.build(FX.golden_with_capex(s), BUILT_AT) for s in FX.slugs()}


def made(m, audience="pro"):
    b = W._Builder(m, audience, 83.2, "2026-12-18T10:00:00+00:00")
    book = b.build()
    book.calculate()
    return b, book


def where(cell: str) -> tuple[int, int]:
    return W._cell(cell.rpartition("!")[2])


class Try:
    """A workbook with some of its yellow cells changed: `at(sheet, cell)` reads a cell worked out again."""

    def __init__(self, b, **cells):
        self.b, self.was = b, []
        for k, v in cells.items():
            r, c = where(b.dcf.full[k])
            self.put(D.FULL, r, c, v)

    def put(self, sheet, r, c, v):
        cell = self.b.book.get(sheet).cells[(r, c)]
        self.was.append((cell, cell.value, cell.formula))
        cell.value, cell.formula = v, None

    def __enter__(self):
        self.ev = X.Evaluator(self.b.book)
        return self

    def __exit__(self, *a):
        for cell, v, f in reversed(self.was):
            cell.value, cell.formula = v, f

    def __call__(self, name, sheet=D.FULL):
        return self.ev.cell(sheet, *where((self.b.dcf.full if sheet == D.FULL else self.b.dcf.basic)[name]))


# ---------- never empty ----------
@pytest.mark.parametrize("slug", FX.slugs())
def test_never_empty_never_an_error_and_every_figure_fits(models, slug):
    m = models[slug]
    b, book = made(m)
    priced = m.valuation.close.price and m.valuation.cap is not None and m.valuation.cap.usable()
    assert priced and {D.BASIC, D.FULL} <= {s.name for s in book.sheets}
    for sh in book.sheets:
        blank = full = 0
        merged = {(r, c) for x in sh.merges for (a, z) in [[W._cell(y) for y in x.split(":")]] for r in range(a[0], z[0] + 1) for c in range(a[1], z[1] + 1)}
        for (r, c), cell in sh.cells.items():
            v = cell.value
            assert not isinstance(v, X.XErr) and v == v and str(v).lower() != "nan", (sh.name, X.ref(r, c), v)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                full += 1
                if (r, c) not in merged:
                    assert W.figure_width(v, cell.style) <= sh.widths[c] + 0.05, (sh.name, X.ref(r, c), X.shown(v, cell.style.fmt))
            elif (cell.formula is not None or cell.style.fill == W.MISSING_FILL) and v in (None, ""):
                blank += 1
                assert not sh.name.startswith("DCF"), (sh.name, X.ref(r, c), cell.formula)      # not one blank result on either DCF sheet
            if isinstance(v, str):
                assert not banned_in(v), v
        if sh.name != "Cover":
            assert full > 0 and blank <= full, (sh.name, full, blank)


@pytest.mark.parametrize("slug", FX.slugs())
def test_both_sheets_open_on_todays_price_or_say_why_not(models, slug):
    b, book = made(models[slug])
    price = models[slug].valuation.close.price
    for name, cells in ((D.BASIC, b.dcf.basic), (D.FULL, b.dcf.full)):
        sh = book.get(name)
        share, say = sh.cells[where(cells["share"])].value, sh.cells[(3, 1)].value
        need = b.dcf.val(cells["need"])
        assert isinstance(share, float)
        if need is None:
            assert say.startswith("No ") and "a round 10% a year: a starting number" in say
        else:
            assert share == pytest.approx(price, rel=1e-6) and say.startswith("It opens at the ") and D.GROWTH[0] < need < D.GROWTH[1]
        for k in ("mid", "mid1", "mid2"):                               # the tables' shaded cells are the sheet's own answer
            if k in cells:
                assert sh.cells[where(cells[k])].value == pytest.approx(share, rel=1e-9), k


# ---------- the full model, worked out apart ----------
def filed(m, line, i):
    xs = m.statements.lines.get(line) or []
    return xs[i].value if len(xs) >= -i and xs[i].usable() else None


def start(m):
    """rel225: (sales, borrowings, cash) the cash sheets start from: the last four quarters' and the newest balance sheet's where filed after the year."""
    n = m.newest
    owed = n.at and n.debt is not None and n.cash is not None
    return (n.sales if n.to and n.sales else filed(m, "sales", -1), n.debt if owed else filed(m, "borrowings", -1) or 0.0,
            n.cash + (n.short_term_investments or 0.0) if owed else filed(m, "cash", -1) or 0.0)


def unlevered(p, growth, g_ever, after="growth", multiple=0.0, early=0.0):
    """Ten years of free cash flow to the business and after, with plain loops: p the drivers, `growth` a list of ten."""
    r, sales, total = p["wacc"], p["sales"], 0.0
    for n, g in enumerate(growth, 1):
        new = sales * (1 + g)
        capex = p["capex"] + (p["capex_end"] - p["capex"]) * (n - 1) / 9
        ebitda, dep = new * p["margin"], new * p["dep"]
        fcf = (ebitda - dep) - max(0.0, ebitda - dep) * p["tax"] + dep - new * capex - (new - sales) * p["wc"]
        total += fcf / (1 + r) ** (n - early)
        sales = new
    if after == "exit":
        total += sales * p["margin"] * multiple / (1 + r) ** 10
    else:
        new = sales * (1 + g_ever)
        op = new * (p["margin"] - p["dep"])
        fcf = op - max(0.0, op) * p["tax"] + new * p["dep"] - new * p["capex_end"] - (new - sales) * p["wc"]
        total += fcf / (r - g_ever) / (1 + r) ** (10 - early)
    return total - p["debt"] + p["cash"]


def drivers(m):
    """The full model's start from the company's own statements: three years together, by hand."""
    us = m.header.region == "US"
    s = [filed(m, "sales", i) for i in (-3, -2, -1)]
    share = lambda k: round(sum(filed(m, k, i) for i in (-3, -2, -1)) / sum(s) + 1e-12, 3)  # noqa: E731
    dep = share("dep")
    if any((x.usable() for x in m.statements.lines.get("capex") or [])):
        capex = [filed(m, "capex", i) for i in (-3, -2, -1)]
    else:
        capex = None                # (changed on purpose, Release 236: none filed starts where year ten ends, never from the balance sheet's rise)
    tax = 0.21 if us else round(max(0.1, min(0.4, sum(filed(m, "tax_pct", i) for i in (-3, -2, -1)) / 300)) + 1e-12, 3)
    days = [filed(m, "wc_days", i) for i in (-3, -2, -1)]
    wc = 0.05 if None in days else max(-0.1, min(0.4, sum(days) / 3 / 365))
    cap, year_debt = m.valuation.cap.value, filed(m, "borrowings", -1) or 0.0
    now, debt, cash = start(m)
    rf, erp, kd, lo, hi = (0.045, 0.05, 0.055, 0.02, 0.10) if us else (0.065, 0.055, 0.09, 0.04, 0.14)
    if filed(m, "interest", -1) is not None:
        rate = filed(m, "interest", -1) / ((year_debt + filed(m, "borrowings", -2)) / 2)
        kd = round(rate + 1e-12, 3) if lo <= rate <= hi else kd
    w = cap / (cap + debt)
    return {"sales": now, "margin": share("ebitda"), "dep": dep, "tax": tax, "capex": round(sum(capex) / sum(s) + 1e-12, 3) if capex else round(1.2 * dep + 1e-12, 3), "capex_end": round(1.2 * dep + 1e-12, 3),
            "wc": round(abs(wc) + 1e-12, 3) * (1 if wc >= 0 else -1), "debt": debt, "cash": cash, "wacc": w * (rf + erp) + (1 - w) * kd * (1 - tax), "cap": cap}


@pytest.mark.parametrize("slug", ["maruti", "msft"])
def test_the_full_model_is_what_a_separate_working_gives(models, slug):
    m = models[slug]
    b, _book = made(m)
    p, tg = drivers(m), 0.02 if slug == "msft" else 0.04
    price, shares = m.valuation.close.price, m.valuation.cap.value / m.valuation.close.price
    with Try(b) as t:
        assert t("r") == pytest.approx(p["wacc"], rel=1e-12)
        need = b.dcf.val(b.dcf.full["need"])
        assert unlevered(p, [need] * 10, tg) == pytest.approx(p["cap"], rel=1e-8) and t("share") == pytest.approx(price, rel=1e-8)
    # its own record, fading to the growth for good
    n = min(5, len(m.statements.years) - 1)
    own = (filed(m, "sales", -1) / filed(m, "sales", -1 - n)) ** (1 / n) - 1
    fade = [max(-0.1, min(0.3, own)) + (tg - max(-0.1, min(0.3, own))) * i / 9 for i in range(10)]
    with Try(b, case="Own record") as t:
        assert t("share") == pytest.approx(unlevered(p, fade, tg) / shares, rel=1e-9)
    # the reader's own, an exit multiple, mid-year cash
    with Try(b, case="My own", after_by="Exit multiple", mult=15.0, timing="Mid-year") as t:
        assert t("share") == pytest.approx(unlevered(p, [0.10] * 10, tg, "exit", 15.0, 0.5) / shares, rel=1e-9)
    with Try(b, case="My own", timing="Mid-year", tg=0.03) as t:
        assert t("share") == pytest.approx(unlevered(p, [0.10] * 10, 0.03, "growth", 0, 0.5) / shares, rel=1e-9)
        table = b.dcf.full["tables"]
        # the tables: discount rate two points up and the growth for good a point down; growth a point up and the margin two points down
        assert t.ev.cell(D.FULL, table + 5, 3) == pytest.approx(unlevered({**p, "wacc": p["wacc"] + 0.02}, [0.10] * 10, 0.02, "growth", 0, 0.5) / shares, rel=1e-9)
        assert t.ev.cell(D.FULL, table + 4, 10) == pytest.approx(unlevered({**p, "margin": p["margin"] - 0.02}, [0.11] * 10, 0.03, "growth", 0, 0.5) / shares, rel=1e-9)
    # one change in a driver's first year carries to the rest
    b2, book = made(m)
    sh, F = book.get(D.FULL), b2.dcf.full
    sh.cells[(F["m_row"], F["P0"])].value, sh.cells[(F["m_row"], F["P0"])].formula = 0.2, None
    with Try(b2, case="My own") as t:
        assert t("share") == pytest.approx(unlevered({**p, "margin": 0.2}, [0.10] * 10, tg) / shares, rel=1e-9)


def test_a_lenders_two_sheets_are_what_a_separate_working_gives(models):
    m = models["hdfcbank"]
    b, book = made(m)
    b0, cap, price = filed(m, "net_worth", -1), m.valuation.cap.value, m.valuation.close.price
    roe = round(sum(x.value for x in m.ratios.series["roe"][-5:]) / 500 + 1e-12, 3)

    def book_value(growth, roe=roe, r=0.12, tg=0.04, pb=None):
        at, total = b0, b0
        for n, g in enumerate(growth, 1):
            total += at * (roe - r) / (1 + r) ** n
            at *= 1 + g
        return total + (at * (pb - 1) if pb else at * (roe - r) / (r - tg)) / (1 + r) ** 10
    for cells in (b.dcf.basic, b.dcf.full):
        need = b.dcf.val(cells["need"])
        assert book_value([need] * 10) == pytest.approx(cap, rel=1e-8)
    with Try(b, case="My own", rf=0.07) as t:
        assert t("share") == pytest.approx(book_value([0.10] * 10, r=0.125) / cap * price, rel=1e-9)
        table = b.dcf.full["tables"]
        assert t.ev.cell(D.FULL, table + 1, 7) == pytest.approx(book_value([0.10] * 10, r=0.105, tg=0.05) / cap * price, rel=1e-9)
        assert t.ev.cell(D.FULL, table + 5, 14) == pytest.approx(book_value([0.12] * 10, r=0.125, roe=roe + 0.02) / cap * price, rel=1e-9)
    with Try(b, case="My own", after_by="Exit multiple", mult=2.5) as t:
        assert t("share") == pytest.approx(book_value([0.10] * 10, pb=2.5) / cap * price, rel=1e-9)
    sh, B = book.get(D.BASIC), b.dcf.basic
    for k, v in (("g1", 0.15), ("g2", 0.08), ("r", 0.13)):
        sh.cells[where(B[k])].value = v
    assert X.Evaluator(book).cell(D.BASIC, *where(B["share"])) == pytest.approx(book_value([0.15] * 5 + [0.08] * 5, r=0.13) / cap * price, rel=1e-9)
    words = " ".join(str(c.value) for c in book.get(D.FULL).cells.values() if isinstance(c.value, str))
    assert "isn't valued on free cash flow" in words and "EBITDA" not in words


def test_the_basic_sheet_is_the_pages_calculator_and_a_changed_input_moves_it(models):
    """lib/dcf.ts `opening`: three years' free cash flow over their sales to a tenth of a percent, 12%, 4%, borrowings less cash, one growth."""
    m = models["maruti"]
    b, book = made(m)
    B, sh = b.dcf.basic, book.get(D.BASIC)
    got = lambda k: sh.cells[where(B[k])].value  # noqa: E731
    f, s = (sum(filed(m, k, i) for i in (-3, -2, -1)) for k in ("fcf", "sales"))
    first, owed, held = start(m)
    nd = owed - held
    assert (got("m"), got("r"), got("tg"), got("nd")) == (round(f / s, 3), 0.12, 0.04, nd) and got("g1") == got("g2") == b.dcf.val(B["need"])
    assert all(sh.cells[where(B[k])].style.fill == W.INPUT_FILL for k in ("s0", "m", "g1", "g2", "r", "tg", "nd", "cap", "close"))
    for k, v in (("g1", 0.15), ("g2", 0.08), ("r", 0.14)):
        sh.cells[where(B[k])].value = v
    sales, total = first, 0.0
    for n in range(1, 11):
        sales *= 1.15 if n <= 5 else 1.08
        total += sales * got("m") / 1.14 ** n
    total += sales * got("m") * 1.04 / 0.10 / 1.14 ** 10
    share = X.Evaluator(book).cell(D.BASIC, *where(B["share"]))
    assert share == pytest.approx((total - nd) / m.valuation.cap.value * m.valuation.close.price, rel=1e-9)
    assert X.Evaluator(book).cell(D.BASIC, *where(B["need_here"])) > got("g1")       # at 14%, today's price needs more growth than the reader put in


# ---------- a line not filed, years with a gap, no years at all ----------
def without(m, *lines, years=None, sign=None):
    st = m.statements
    new = {k: ([v.model_copy(update={"value": None, "state": "unavailable"}) for v in fvs] if k in lines else fvs) for k, fvs in st.lines.items()}
    if sign:
        new = {k: ([v.model_copy(update={"value": -abs(v.value)}) if v.value is not None else v for v in fvs] if k in sign else fvs) for k, fvs in new.items()}
    if years is not None:
        new = {k: [fvs[i] for i in years] for k, fvs in new.items()}
        st = st.model_copy(update={"years": [st.years[i] for i in years], "capex_reported": [st.capex_reported[i] for i in years] if st.capex_reported else []})
    return m.model_copy(update={"statements": st.model_copy(update={"lines": new})})


def test_a_line_not_filed_has_a_stated_stand_in(models):
    m = models["maruti"]
    # (changed on purpose, Release 236: it held an estimate from the balance sheet) no capital spending: none is worked out from the balance sheet, no
    # free cash flow either, and both sheets start from a round number, said so, with the reader's own asked for
    b, book = made(without(m, "capex", "fcf"))
    assert b.a("cf", "capex", W.C0 + len(b.years) - 1) is None and b.a("cf", "fcf", W.C0 + len(b.years) - 1) is None
    assert any("put in your own if you know it" in str(c.value) for c in book.get(D.FULL).cells.values())
    assert any("Not in the stored filings: Capital spending, free cash flow" in str(c.value) for c in book.get("Cash flow").cells.values())
    say = book.get(D.BASIC).cells[(3, 1)].value
    assert "isn't in the stored filings" in say and book.get(D.BASIC).cells[where(b.dcf.basic["m"])].value == 0.05
    assert isinstance(book.get(D.BASIC).cells[where(b.dcf.basic["share"])].value, float) and isinstance(book.get(D.FULL).cells[where(b.dcf.full["share"])].value, float)
    # EBITDA not filed: sales times the stated operating margin; neither: depreciation plus a round 10%
    b, _ = made(without(m, "ebitda"))
    assert b.dcf.filed("ebitda", len(b.years) - 1) == pytest.approx(filed(m, "sales", -1) * filed(m, "opm", -1) / 100)
    b, book = made(without(m, "ebitda", "opm"))
    assert "its depreciation plus a round 10% of sales" in book.get(D.FULL).cells[(3, 1)].value
    # below nil: the same round numbers, said so, and nothing blank
    b, book = made(without(m, sign=("ebitda", "fcf")))
    assert "was below nil" in book.get(D.FULL).cells[(3, 1)].value and "round 5%" in book.get(D.BASIC).cells[(3, 1)].value
    assert not [k for k, c in book.get(D.FULL).cells.items() if c.formula and c.value in (None, "")]
    # a line with no stored year is left out of its sheet and named once under it
    b, book = made(without(m, "interest", "tax_pct"))
    words = [str(c.value) for c in book.get("Annual P&L").cells.values() if isinstance(c.value, str)]
    assert not any(w.startswith("Interest") for w in words) and sum("Not in the stored filings: Interest, tax rate" in w for w in words) == 1


def test_growth_is_over_calendar_years_never_a_count_of_columns(models):
    """ABB, 24 Dec: stored years of 2011, 2012, 2024 and 2025 printed a "3 years" growth over fourteen."""
    m = models["maruti"]
    b, book = made(without(m, years=[0, 1, 9, 10]))
    assert len(b.years) == 4 and b.at_growth.keys() & {("sales", 3), ("sales", 5)} == set()
    assert [k for k in b.at_growth if k[0] == "sales"] == [("sales", 10)]                      # Mar 2016 is ten years before Mar 2026
    assert b.dcf.hist == [2, 3] and b.dcf.own_growth()[1] == "Mar 2025 to Mar 2026"
    s, r = b.at[("rt", "sales_growth")]
    assert book.get(s).cells[(r, W.C0 + 2)].value in (None, "")                                # Mar 2025's year before is not stored
    assert any("3 or 5 years before Mar 2026 is not stored" in str(c.value) for c in book.get("Ratios").cells.values())


def test_a_company_with_no_yearly_figures_still_opens(models):
    """embassy, ltim and tatamotors (24 Dec: IndexError): the cover says plainly what is missing, and the basic sheet waits for typed figures."""
    m = models["maruti"]
    st = m.statements.model_copy(update={"years": [], "lines": {}, "capex_reported": [], "restated": [], "not_comparable": []})
    bare = m.model_copy(update={"statements": st, "ratios": m.ratios.model_copy(update={"values": {}, "series": {}}),
                                "quarterly": m.quarterly.model_copy(update={"quarters": []})})
    b, book = made(bare)
    names = [s.name for s in book.sheets]
    assert names[0] == "Cover" and D.BASIC in names and not {"Annual P&L", "Ratios", D.FULL} & set(names)
    assert any("yearly statements are not stored yet" in str(c.value) for c in book.get("Cover").cells.values())
    assert "Type a figure in the first yellow cell" in book.get(D.BASIC).cells[(3, 1)].value
    book.get(D.BASIC).cells[where(b.dcf.basic["s0"])].value = 1000.0
    assert isinstance(X.Evaluator(book).cell(D.BASIC, *where(b.dcf.basic["share"])), float)      # and it works itself out
    # accounts in one currency and a share in another are never set against each other
    b, book = made(m.model_copy(update={"header": m.header.model_copy(update={"currency": "EUR"})}))
    assert "It files its accounts in EUR" in book.get(D.FULL).cells[(3, 1)].value
    assert book.get(D.FULL).cells[where(b.dcf.full["share"])].value == "–" and isinstance(book.get(D.FULL).cells[where(b.dcf.full["ev"])].value, float)


# ---------- the page's calculator gives the same answers ----------
def facts(m, b) -> dict:
    """The page's own facts (app/dcf_inputs.py) as this workbook's cells hold them."""
    n = len(b.years)
    look = lambda key, line, i, k=1.0: (None if (v := b.dcf.val(b.dcf.a(key, line, i))) is None else round(v * k, 6))  # noqa: E731
    years = [{"year": b.years[i], "sales": look("pl", "sales", i), "fcf": look("cf", "fcf", i), "op": look("pl", "ebitda", i), "dep": look("pl", "dep", i),
              "tax_pct": look("pl", "tax_pct", i, 100), "capex": look("cf", "capex", i), "interest": look("pl", "interest", i), "debt": look("bs", "borrowings", i),
              "wc_days": look("rt", "wc_days", i)} for i in range(max(0, n - 5), n)]
    cap, price = m.valuation.cap.value, m.valuation.close.price
    return {"ok": True, "symbol": m.header.symbol, "region": m.header.region, "name": m.header.name, "currency": m.header.currency, "unit": b.unit, "years": years, "price": price,
            "price_at": m.valuation.close.date, "market_cap": cap, "shares": cap / price, "debt": years[-1]["debt"], "cash": look("bs", "cash", n - 1),
            **({"now": {"sales": m.newest.sales, "ebitda": m.newest.ebitda, "to": m.newest.to}} if m.newest.to else {}),
            **({"balance_at": m.newest.at, "debt": start(m)[1], "cash": start(m)[2]} if m.newest.at and m.newest.debt is not None else {})}


def answers(m) -> dict:
    b, book = made(m)
    F, B = b.dcf.full, b.dcf.basic
    out = {"facts": facts(m, b), "basic": {"growth": b.dcf.val(B["need"]), "margin": book.get(D.BASIC).cells[where(B["m"])].value,
                                            "share": book.get(D.BASIC).cells[where(B["share"])].value}}
    P0 = F["P0"]
    sh = book.get(D.FULL)
    at = lambda row, c: sh.cells[(F[row], c)].value  # noqa: E731
    out["full"] = {"growth": b.dcf.val(F["need"]), "share": sh.cells[where(F["share"])].value, "rate": sh.cells[where(F["r"])].value,
                   "start": {"margin": at("m_row", P0), "dep": at("d_row", P0), "tax": at("tx_row", P0), "capex": at("cx_row", P0), "capexEnd": at("cx_row", F["T"]), "wc": at("wc_row", P0),
                             "kd": sh.cells[where(F["kd"])].value}}
    mine = lambda t: (t.put(D.FULL, F["mine_row"], P0, 0.12), t.put(D.FULL, F["mine_row"], P0 + 5, 0.07))  # noqa: E731
    t = Try(b, case="My own")
    mine(t)
    with t:
        out["full"]["own"] = {"share": t("share"), "ten": t("pv"), "tail": t("tv")}
        q = F["tables"]
        out["full"]["corner"] = t.ev.cell(D.FULL, q + 1, 3)             # two points less on the rate, one less on the growth for good
    t = Try(b, case="My own", after_by="Exit multiple", mult=14.0, timing="Mid-year")
    mine(t)
    with t:
        out["full"]["exit"] = {"share": t("share"), "tail": t("tv")}
    return out


def test_the_pages_full_view_is_held_to_the_workbooks_answers(models):
    got = {s: answers(models[s]) for s in CASH}
    if os.environ.get("REGEN"):
        SHARED.parent.mkdir(exist_ok=True)
        SHARED.write_text(json.dumps(got, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    kept = json.loads(SHARED.read_text())
    assert kept.keys() == got.keys()

    def same(a, z, at):
        if isinstance(a, dict):
            assert a.keys() == z.keys(), at
            for k in a:
                same(a[k], z[k], f"{at}.{k}")
        elif isinstance(a, list):
            assert len(a) == len(z), at
            for i, (x, y) in enumerate(zip(a, z)):
                same(x, y, f"{at}[{i}]")
        elif isinstance(a, float) or isinstance(z, float):
            assert (a is None) == (z is None) and a == pytest.approx(z, rel=1e-9), at
        else:
            assert a == z, at
    same(got, kept, "")


# ---------- another spreadsheet program ----------
@pytest.mark.parametrize("slug,changed", [("msft", {}), ("tatapower", {"case": "Own record", "after_by": "Exit multiple", "timing": "Mid-year"}), ("bajfinance", {"case": "My own"})])
def test_libreoffice_gives_the_same_answers_where_installed(models, slug, changed):
    """A US company, a changed case, ending and timing, and a lender: LibreOffice works every formula out to the figures stored in the file."""
    import io

    import openpyxl

    from tests import xlsx_recalc
    if not xlsx_recalc.available():
        pytest.skip("LibreOffice is not installed here")
    b, book = made(models[slug])
    with Try(b, **changed):
        mine = X.evaluate(book)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(book.to_bytes(cached=False))), data_only=True)
    bad = []
    for (sheet, r, c), v in mine.items():
        got = wb[sheet].cell(r, c).value
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if not isinstance(got, (int, float)) or got != pytest.approx(v, rel=1e-6, abs=1e-6):
                bad.append((sheet, X.ref(r, c), v, got))
        elif (got or "") != (v or ""):
            bad.append((sheet, X.ref(r, c), v, got))
    assert not bad, bad[:10]
