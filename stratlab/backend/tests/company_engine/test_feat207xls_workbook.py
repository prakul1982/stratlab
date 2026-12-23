"""feat207xls: a company's model as an Excel workbook (company_engine/docs/workbook.py, GET /research/deep/{symbol}/workbook), built from
two golden companies' frozen inputs: a bank (HDFCBANK) and a car maker (MARUTI).

- its sheets, in order, and how each looks (frozen headers, number formats with negatives in red, inputs blue on yellow);
- every ratio is a live formula over the statement cells, and working them out (the writer's evaluator; LibreOffice too where it is
  installed) gives the company model's own figures, so the workbook's ratios are the deck's;
- what the price assumes is the deck's grid, and the cash-flow (or, for the bank, book-value) arithmetic gives what a separate working of
  the same inputs gives, the growth it finds making the price add up;
- a figure not stored is a blank on grey with a note, never a zero, and the ratios over it are blank too;
- a bank has no EBITDA, debt or cash-conversion rows and its valuation is on book value; the car maker's is on cash flows;
- no provider's name and none of the banned words in any cell; the valuation arithmetic only for the deck's page-13 audience;
- the route: a company deck's plan rules, counted as the company's deck once a file is sent."""
import io
import math

import openpyxl  # noqa: E402  (the test reader only: the CI installs it beside pytest)
import pytest

from app import xlsx_book as X
from app.company_engine.docs import workbook as W
from app.company_engine.gates.advice import banned_in
from app.company_engine.model import build as MB
from app.company_engine.model import ratios as RT
from tests import xlsx_recalc
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine.test_cdeck1b_serve import built, settings  # noqa: F401  (settings: the settings-table fixture)

BUILT_AT = "2026-12-16T00:00:00+00:00"
# (changed on purpose, feat207xls review: the search for the growth the price needs is on a Workings sheet of its own, in the copy of the
# deck's page-13 audience; others' copies have no Workings)
SHEETS = ["Cover", "Annual P&L", "Balance sheet", "Cash flow", "Quarters", "Ratios", "Industry measures", "Valuation", "DCF", "Workings", "Sources"]
# (changed on purpose, R211, the owner 24 Dec: the cash-flow arithmetic has its own sheet, DCF, in every reader's copy; outside the page-13
# audience its assumptions are blank for the reader to fill)
SHEETS_OTHERS = SHEETS
PCT_IDS = ("ebitda_margin", "net_margin", "roe", "cfo_to_profit", "fcf_margin", "cwip_share", "other_income_share_of_pbt")
X_IDS = ("capex_to_dep", "debt_equity", "debt_ebitda", "interest_cover")


@pytest.fixture(scope="module")
def models():
    return {s: MB.build(FX.golden(s), BUILT_AT) for s in ("maruti", "hdfcbank")}


def made(m, audience="admin", usd=(83.2, "2026-12-18T10:00:00+00:00")):
    b = W._Builder(m, audience, *usd)
    book = b.build()
    book.calculate()
    return b, book


def val(book: X.Book, sheet: str, r: int, c: int):
    cell = book.get(sheet).cells.get((r, c))
    return cell.value if cell is not None else None


def at(b, key, line):
    return b.at[(key, line)]


def cell_of(ref: str) -> tuple[int, int]:
    m = X._CELL.fullmatch(ref.replace("$", ""))
    return int(m.group(2)), X.col_index(m.group(1))


def texts(book: X.Book) -> list[str]:
    return [str(c.value) for s in book.sheets for c in s.cells.values() if isinstance(c.value, str)]


# ---------- the sheets ----------
@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_the_sheets_in_order_open_in_a_spreadsheet_reader(models, slug):
    b, book = made(models[slug])
    assert [s.name for s in book.sheets] == SHEETS
    wb = openpyxl.load_workbook(io.BytesIO(book.to_bytes()))
    assert wb.sheetnames == SHEETS
    for name in ("Annual P&L", "Balance sheet", "Cash flow", "Ratios", "Quarters"):
        assert wb[name].freeze_panes == "C5", name                 # the years' header and the labels stay in view
    pl = wb["Annual P&L"]
    assert [pl.cell(4, c).value for c in range(3, 3 + len(b.years))] == b.years == [y.label for y in models[slug].statements.years][-11:]
    assert pl["A5"].value in ("Sales", "Revenue") and pl["B5"].value == "₹ crore"
    assert pl["C5"].number_format == W.MONEY and "[Red]" in W.MONEY and "[Red]" in W.PCT
    assert pl.column_dimensions["A"].width >= 40
    # a ratio is a formula over the statement cells, not a pasted number
    rt = wb["Ratios"]
    row = at(b, "rt", "net_margin")[1]
    f = rt.cell(row, 4).value
    assert f.startswith("=") and "'Annual P&L'!D" in f and "/" in f


# ---------- the ratios are the model's ----------
def _ratio_cells_match(b, book, m, rid, line, scale):
    sheet, row = at(b, "rt", line)
    for i, y in enumerate(b.years):
        fv = m.ratios.series[rid][b.off + i]
        got = val(book, sheet, row, W.C0 + i)
        if fv.usable():
            assert isinstance(got, float) and got * scale == pytest.approx(fv.value, abs=6e-5), (rid, y, got, fv.value)
        elif fv.state == "not_meaningful":
            assert got == "n.m.", (rid, y, got)
        elif fv.state == "n.a.":
            assert got in ("n.a.", None), (rid, y, got)
        else:
            assert got in ("", None), (rid, y, got)          # not stated: blank, never a zero


@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_every_ratio_formula_works_out_to_the_company_models_figure(models, slug):
    m = models[slug]
    b, book = made(m)
    checked = []
    for rid in PCT_IDS + X_IDS:
        if ("rt", rid) not in b.at:
            continue
        _ratio_cells_match(b, book, m, rid, rid, 100.0 if rid in PCT_IDS else 1.0)
        checked.append(rid)
    for rid, line in (("effective_tax", "tax_pct"), ("dividend_payout", "dividend_payout")):
        _ratio_cells_match(b, book, m, rid, line, 100.0)
        checked.append(rid)
    if slug == "maruti":
        assert set(checked) >= set(PCT_IDS + X_IDS)            # every ratio the deck prints for a company that is not a lender
    else:
        assert set(checked) & {"ebitda_margin", "debt_equity", "debt_ebitda", "interest_cover", "cfo_to_profit", "capex_to_dep"} == set()
        assert {"net_margin", "roe", "other_income_share_of_pbt"} <= set(checked)
    # growth compounded over 3, 5 and 10 years, and the cumulative cash conversion: the model's figures
    vals = m.ratios.values
    pairs = [(f"{line}_{n}y", f"{base}_cagr_{n}y") for line, base in (("sales", "sales"), ("profit", "profit")) for n in (3, 5, 10)]
    pairs += [("shares_5y", "share_count_growth_5y")]
    if slug == "maruti":
        pairs += [("cfo_to_profit_5y", "cfo_to_profit_5y"), ("cfo_to_profit_10y", "cfo_to_profit_10y")]
    for line, rid in pairs:
        sheet, row = b.at[("g", line)]
        got, fv = val(book, sheet, row, W.C0), vals[rid]
        if fv.usable():
            assert got * 100 == pytest.approx(fv.value, abs=6e-5), (line, got, fv.value)
        else:
            assert got in ("n.m.", "", None), (line, got, fv.state)
    for n in (3, 5, 10):                                        # book value growth: the bank's delivered growth on the deck's page 13
        sheet, row = b.at[("g", f"net_worth_{n}y")]
        fv = RT.growth(m.statements, "net_worth", n, f"book_cagr_{n}y")
        assert val(book, sheet, row, W.C0) * 100 == pytest.approx(fv.value, abs=6e-5)


@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_no_formula_gives_an_error_and_every_formula_reads(models, slug):
    for audience in ("admin", ""):
        b, book = made(models[slug], audience)
        got = X.evaluate(book)
        assert got and not [k for k, v in got.items() if isinstance(v, X.XErr)]


@pytest.mark.parametrize("slug", FX.slugs())
def test_every_golden_companys_workbook_builds_with_no_formula_error(slug):
    """Every golden company (lenders, an insurer, a US company with five years and no capex stored): the workbook builds, no formula
    gives an error, and an input whose stated figure is not stored starts blank and says so."""
    m = MB.build(FX.golden(slug), BUILT_AT)
    b, book = made(m)
    got = X.evaluate(book)
    assert not [k for k, v in got.items() if isinstance(v, X.XErr)]
    for name, row in b.input_rows:
        v = book.get(name)
        if got.get((name, row, 2), v.cells[(row, 2)].value) in (None, ""):
            assert v.cells[(row, 4)].value.startswith(("Not stored for the company", "No growth from -50% to 100%")), (slug, v.cells[(row, 1)].value)
    # where no growth makes the arithmetic give today's market value, no per-share figure shows until the reader types inputs
    if b.search_cell and got[("DCF", *cell_of(b.search_cell))] in ("n.m.", ""):
        assert got[("DCF", *cell_of(b.value_cell))] == "", slug
    elif b.value_cell and m.valuation.cap is not None and m.valuation.cap.usable() and m.valuation.close.price:
        assert got[("DCF", *cell_of(b.value_cell))] == pytest.approx(m.valuation.close.price,
                                                                            rel=1e-6), slug


# ---------- what the price assumes ----------
@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_the_grid_is_the_decks_what_the_price_assumes(models, slug):
    m = models[slug]
    b, book = made(m)
    grid = m.valuation.assumes.grid
    assert grid and len(b.grid_cells) == len(grid)
    got = sorted(val(book, "Valuation", r, c) * 100 for r, c in b.grid_cells)
    assert got == pytest.approx(sorted(g.implied_growth_10y for g in grid), abs=6e-5)
    v = book.get("Valuation")
    words = " ".join(str(c.value) for c in v.cells.values() if isinstance(c.value, str))
    assert "not a forecast" in words and "What today's price assumes" in words
    assert ("book value growth" in words) == (slug == "hdfcbank")


def _inputs(b, book):
    """The DCF sheet's input cells by their labels (blue on yellow, in column B)."""
    v = book.get("DCF")
    out = {}
    for (r, c), cell in v.cells.items():
        if c == 2 and cell.style.fill == W.INPUT_FILL and isinstance(v.cells.get((r, 1), X.Cell()).value, str):
            out[v.cells[(r, 1)].value] = (r, cell.value)
    return out


def _cash(m, s0, mg, r, tg):
    def ev(gr):
        pv = sum(s0 * (1 + gr) ** t * mg / (1 + r) ** t for t in range(1, 11))
        return pv + s0 * (1 + gr) ** 10 * mg * (1 + tg) / (r - tg) / (1 + r) ** 10
    return ev


# (changed on purpose, feat207xls review: the cash-flow block leads with the growth today's market value needs, and the growth input starts
# at it, so the sheet opens on today's market value and no per-share figure reads as StratLab's)
def test_the_car_makers_cash_flow_block_leads_with_the_growth_its_price_needs_and_opens_on_todays_market_value(models):
    m = models["maruti"]
    b, book = made(m)
    inp = _inputs(b, book)
    s0, mg = inp["Starting sales"][1], inp["Free cash flow margin"][1]
    r, tg = inp["Discount rate"][1], inp["Terminal growth after year 10"][1]
    # each starts at a stated figure: the latest sales, the five-year average free cash flow margin as filed, 12%, the RBI's 4%
    assert s0 == m.statements.lines["sales"][-1].value
    fm = [x.value for x in m.ratios.series["fcf_margin"][-5:] if x.usable()]
    assert mg * 100 == pytest.approx(sum(fm) / len(fm), abs=6e-5)
    assert (r, tg) == (0.12, 0.04)
    st = m.statements.lines
    nd = st["borrowings"][-1].value - st["cash"][-1].value
    # (rel207: the share count behind today's market value, so the sheet opens at the last close)
    shares, cap = m.valuation.cap.value / m.valuation.close.price, m.valuation.cap.value
    ev = _cash(m, s0, mg, r, tg)
    need = val(book, "DCF", *cell_of(b.search_cell))
    assert isinstance(need, float) and -0.5 < need < 1.0
    assert ev(need) - nd == pytest.approx(cap, rel=1e-6)          # at that growth the arithmetic gives today's market value
    assert inp["Sales growth a year, years 1 to 10"][1] == need       # the growth input starts there
    assert val(book, "DCF", *cell_of(b.value_cell)) == pytest.approx(cap / shares, rel=1e-6)
    # the growth asked of the price sits beside the growth delivered (the lead), and the 40 halvings are on Workings
    v = book.get("DCF")
    lead_row = cell_of(b.search_cell)[0]
    assert v.cells[(lead_row + 2, 1)].value == "Sales growth the company delivered a year, 5 years"
    assert "Workings" in [s.name for s in book.sheets] and not any(c.value == "Step" for c in v.cells.values())
    # what is behind the margin: the same years' cash from operations and capex over sales, and the words when capex took half or more
    behind = {c.value: r_ for (r_, col), c in v.cells.items() if col == 1 and isinstance(c.value, str) and c.value.startswith("Behind it")}
    cfo = val(book, "DCF", behind["Behind it: cash from operations over sales, last 5 years added up"], 2)
    cx = val(book, "DCF", behind["Behind it: capex over sales, last 5 years added up"], 2)
    assert cfo == pytest.approx(sum(x.value for x in st["cfo"][-5:]) / sum(x.value for x in st["sales"][-5:]))
    assert cx == pytest.approx(sum(x.value for x in st["capex"][-5:]) / sum(x.value for x in st["sales"][-5:]))
    words = val(book, "DCF", max(behind.values()) + 1, 4)
    assert (cx >= cfo / 2) == words.startswith("Capex took half or more")
    # the per-share line never says "value" on its own
    labels = [c.value for c in v.cells.values() if isinstance(c.value, str)]
    assert any(t.startswith("A share, from the arithmetic on the inputs above") for t in labels)
    assert not any(t.lower().startswith(("value a share", "fair value")) for t in labels)


def test_the_banks_book_value_block_leads_with_the_growth_its_price_needs(models):
    m = models["hdfcbank"]
    b, book = made(m)
    inp = _inputs(b, book)
    b0, roe = inp["Book value today (net worth)"][1], inp["Return on equity"][1]
    r, tg = inp["Cost of equity (discount rate)"][1], inp["Terminal growth after year 10"][1]
    roes = [x.value for x in m.ratios.series["roe"][-5:]]
    assert roe * 100 == pytest.approx(sum(roes) / 5, abs=6e-5) and b0 == m.statements.lines["net_worth"][-1].value

    def value(gr):
        pv = sum(b0 * (1 + gr) ** (t - 1) * (roe - r) / (1 + r) ** t for t in range(1, 11))
        return b0 + pv + b0 * (1 + gr) ** 10 * (roe - r) / (r - tg) / (1 + r) ** 10
    need = val(book, "DCF", *cell_of(b.search_cell))
    assert value(need) == pytest.approx(m.valuation.cap.value, rel=1e-6)
    assert inp["Book value growth a year, years 1 to 10"][1] == need
    shares = m.valuation.cap.value / m.valuation.close.price
    assert val(book, "DCF", *cell_of(b.value_cell)) == pytest.approx(m.valuation.cap.value / shares, rel=1e-6)
    v = book.get("DCF")
    v.set(inp["Book value growth a year, years 1 to 10"][0], 2, 0.15, v.cells[(inp["Book value growth a year, years 1 to 10"][0], 2)].style)
    got = X.evaluate(book)
    assert got[("DCF", *cell_of(b.value_cell))] == pytest.approx(value(0.15) / shares, rel=1e-9)     # the reader's own growth
    words = " ".join(texts(book))
    assert "What today's market value assumes, by book value" in words and "by cash flows" not in words


def test_an_input_drives_the_outputs_and_a_blank_input_blanks_them(models):
    m = models["maruti"]
    b, book = made(m)
    inp = _inputs(b, book)
    v = book.get("DCF")
    need0 = val(book, "DCF", *cell_of(b.search_cell))
    rate = inp["Discount rate"][0]
    v.set(rate, 2, 0.14, v.cells[(rate, 2)].style)
    got = X.evaluate(book)
    assert got[("DCF", *cell_of(b.search_cell))] > need0              # a higher rate asks more growth of today's price
    shares, cap = m.valuation.cap.value / m.valuation.close.price, m.valuation.cap.value
    assert got[("DCF", *cell_of(b.value_cell))] == pytest.approx(cap / shares, rel=1e-6)   # still today's market value
    g_row = inp["Sales growth a year, years 1 to 10"][0]
    v.set(g_row, 2, 0.10, v.cells[(g_row, 2)].style)                       # the reader's own growth moves it
    got = X.evaluate(book)
    st = m.statements.lines
    ev = _cash(m, inp["Starting sales"][1], inp["Free cash flow margin"][1], 0.14, 0.04)
    nd = st["borrowings"][-1].value - st["cash"][-1].value
    assert got[("DCF", *cell_of(b.value_cell))] == pytest.approx((ev(0.10) - nd) / shares, rel=1e-9)
    v.set(rate, 2, None, v.cells[(rate, 2)].style)
    got = X.evaluate(book)
    assert got[("DCF", *cell_of(b.value_cell))] == "" and got[("DCF", *cell_of(b.search_cell))] == ""


# ---------- missing is blank, never zero ----------
def test_a_figure_not_stored_is_a_blank_on_grey_with_a_note_and_the_ratios_over_it_are_blank(models):
    m = models["maruti"]
    lines = dict(m.statements.lines)
    sales = list(lines["sales"])
    sales[-2] = sales[-2].model_copy(update={"value": None, "state": "unavailable"})
    m2 = m.model_copy(update={"statements": m.statements.model_copy(update={"lines": {**lines, "sales": sales}})})
    b, book = made(m2)
    y = b.years[-2]
    sheet, row = at(b, "pl", "sales")
    col = b.ycol[y]
    cell = book.get(sheet).cells[(row, col)]
    assert cell.value is None and cell.style.fill == W.MISSING_FILL
    note = book.get(sheet).cells[(row, b.notes_col)].value
    assert y in note and "not in the stored filings" in note
    for line in ("net_margin", "ebitda_margin", "sales_growth"):
        s, r = at(b, "rt", line)
        assert val(book, s, r, col) == "", line                  # never 0 and never an error
    s, r = at(b, "rt", "sales_growth")
    assert val(book, s, r, col + 1) == ""                         # the next year's growth has no base either
    wb = openpyxl.load_workbook(io.BytesIO(book.to_bytes()), data_only=True)
    assert wb["Annual P&L"].cell(row, col).value is None


# ---------- a bank and a company that is not a lender ----------
def test_a_bank_has_no_ebitda_debt_or_cash_conversion_rows_and_a_car_maker_has_them(models):
    bb, bank = made(models["hdfcbank"])
    cb, car = made(models["maruti"])
    bank_labels = {c.value for c in bank.get("Annual P&L").cells.values() if isinstance(c.value, str)}
    assert "Revenue" in bank_labels and "Operating profit (EBITDA)" not in bank_labels
    assert not any(("rt", k) in bb.at for k in ("ebitda_margin", "debt_equity", "debt_ebitda", "interest_cover", "cfo_to_profit"))
    assert ("bs", "total_liab") not in bb.at and ("bs", "total_assets") in bb.at
    assert ("rt", "roa") in bb.at
    assert all(("rt", k) in cb.at for k in ("ebitda_margin", "debt_equity", "interest_cover", "roce"))
    # the car maker's liabilities and assets each add up, and the two totals agree
    s, r1 = cb.at[("bs", "total_liab")]
    _s, r2 = cb.at[("bs", "total_assets")]
    for c in range(W.C0, W.C0 + len(cb.years)):
        a, z = val(car, s, r1, c), val(car, s, r2, c)
        if isinstance(a, float) and isinstance(z, float):
            assert abs(a - z) <= 2.0
    assert "What today's market value assumes, by cash flows" in " ".join(texts(car))


# ---------- words ----------
@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_no_providers_name_and_none_of_the_banned_words(models, slug):
    b, book = made(models[slug])
    for t in texts(book):
        assert not banned_in(t), t
        low = t.lower()
        assert not any(w in low for w in ("screener", "kite", "yahoo", "zerodha", "finnhub", "gemini", "mistral")), t


# (changed on purpose, R211, the owner 24 Dec: "give a filled excel ... leaving the assumptions for the customer to do dcf": every copy has the
# DCF sheet; outside the page-13 audience the deck's grid is still left out and each assumption is blank, so no value a share is there)
def test_the_decks_grid_is_only_for_its_audience_and_others_fill_the_dcf_themselves(models, monkeypatch):
    monkeypatch.delenv("COMPANY_ASSUMES_AUDIENCE", raising=False)
    for slug, want in (("maruti", ["Free cash flow margin", "Discount rate", "Terminal growth after year 10"]),
                       ("hdfcbank", ["Return on equity", "Cost of equity (discount rate)", "Terminal growth after year 10"])):
        m = models[slug]
        for audience in ("pro", "basic", ""):
            b, book = made(m, audience)
            words = " ".join(texts(book))
            assert "What today's price assumes" not in words and "The market today" in words
            assert [x.name for x in book.sheets] == SHEETS_OTHERS
            inp, d = _inputs(b, book), book.get("DCF")
            for k in want:
                assert d.cells[(inp[k][0], 2)].formula is None and inp[k][1] is None, k
                assert d.cells[(inp[k][0], 4)].value.startswith("Yours to fill")
            assert val(book, "DCF", *cell_of(b.value_cell)) == "" and val(book, "DCF", *cell_of(b.search_cell)) == ""
        filed = {"maruti": ("Starting sales", "sales"), "hdfcbank": ("Book value today (net worth)", "net_worth")}[slug]
        assert inp[filed[0]][1] == m.statements.lines[filed[1]][-1].value                       # what is filed is filled in
        # its own record stands beside the first assumption; filled in as the admin's copy starts, the two sheets agree
        ab, abook = made(m, "admin")
        start = _inputs(ab, abook)
        assert val(book, "DCF", inp[want[0]][0], 3) == pytest.approx(start[want[0]][1])
        for k in want:
            d.set(inp[k][0], 2, start[k][1], d.cells[(inp[k][0], 2)].style)
        got = X.evaluate(book)
        assert not [k for k, v in got.items() if isinstance(v, X.XErr)]
        assert got[("DCF", *cell_of(b.value_cell))] == pytest.approx(val(abook, "DCF", *cell_of(ab.value_cell)), rel=1e-9)


@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_the_values_around_the_readers_inputs_hold_their_own_in_the_middle(models, slug):
    b, book = made(models[slug])
    d = book.get("DCF")
    head = next(r for (r, c), x in d.cells.items() if c == 1 and x.value == "Discount rate (rows) by terminal growth (columns)")
    table = [[val(book, "DCF", head + 1 + i, 2 + j) for j in range(3)] for i in range(5)]
    assert all(isinstance(x, float) for row in table for x in row)
    assert table[2][1] == pytest.approx(val(book, "DCF", *cell_of(b.value_cell)), rel=1e-9)
    if slug == "maruti":
        assert table[0][1] > table[2][1] > table[4][1] and table[2][0] < table[2][2]


def test_the_page_13_audience_can_be_opened(models, monkeypatch):
    m = models["maruti"]
    monkeypatch.setenv("COMPANY_ASSUMES_AUDIENCE", "pro")
    b, book = made(m, "pro")
    assert "What today's price assumes" in " ".join(texts(book))


def test_industry_measures_are_the_decks_and_sources_name_each_figure(models):
    b, book = made(models["hdfcbank"])
    ms = book.get("Industry measures")
    names: dict = {}
    for (r, col), c in sorted(ms.cells.items()):                # each measure's first row: the table of the latest values
        if col == 1 and isinstance(c.value, str):
            names.setdefault(c.value, r)
    r = names["Gross NPA"]
    assert ms.cells[(r, 3)].value == pytest.approx(0.0111) and ms.cells[(r, 6)].value == "Shown"
    # (changed on purpose, depth210: no read asked its presentation for it, so it is not found yet)
    assert ms.cells[(names["Provision coverage"], 6)].value == "Not found yet" and ms.cells[(names["Provision coverage"], 3)].value is None
    src = book.get("Sources")
    rows = {}
    for (r, c), cell in src.cells.items():
        rows.setdefault(r, {})[c] = cell.value
    sales = [x for x in rows.values() if x.get(1) == "Annual P&L" and x.get(2) == "Revenue"]
    assert len(sales) == len(b.years) and all(x.get(6) and x.get(8) for x in sales)
    assert any(x.get(1) == "Industry measures" and x.get(2) == "Gross NPA" for x in rows.values())


@pytest.mark.parametrize("slug", ["maruti", "hdfcbank"])
def test_libreoffice_works_every_formula_out_as_the_workbook_says_where_installed(models, slug):
    """Where LibreOffice is installed, it opens the workbook with no stored results, works every formula out, and gets the answers stored
    in the file (the evaluator's): the cached figures a phone's preview shows are the ones Excel calculates. (Where it is not, as on the CI
    runner, the evaluator's answers are checked against the company model above.)"""
    b, book = made(models[slug])
    mine = X.evaluate(book)
    assert mine
    if not xlsx_recalc.available():
        return
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(book.to_bytes(cached=False))), data_only=True)
    bad = []
    for (sheet, r, c), v in mine.items():
        got = wb[sheet].cell(r, c).value
        if isinstance(v, float):
            if not (isinstance(got, (int, float)) and math.isclose(got, v, rel_tol=1e-6, abs_tol=1e-6)):
                bad.append((sheet, r, c, v, got))
        elif isinstance(v, bool):
            if got != v:
                bad.append((sheet, r, c, v, got))
        elif (got or "") != (v or ""):
            bad.append((sheet, r, c, v, got))
    assert not bad, bad[:10]


# ---------- serving it ----------
def test_the_workbook_is_built_from_the_version_the_deck_serves_and_kept_in_memory(settings, monkeypatch):  # noqa: F811
    from app.company_engine import serve
    from app.theme_engine.store import MemoryBackend, Store
    store = Store(MemoryBackend())
    got = serve.v2_workbook("IN", "ACME", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(), wait=30, audience="admin")
    assert isinstance(got, bytes) and got[:2] == b"PK"
    wb = openpyxl.load_workbook(io.BytesIO(got))
    assert wb.sheetnames == SHEETS and "Acme Cement Ltd (ACME)" in wb["Cover"]["B2"].value
    again = serve.v2_workbook("IN", "ACME", "Acme Cement Ltd", store=store, builder=lambda r, s, st: pytest.fail("built again"), wait=30,
                              audience="admin", last_good=True)
    assert again == got                                             # the same version: the kept file
    monkeypatch.setattr("app.company_engine.docs.workbook.to_bytes", lambda *a, **k: 1 / 0)
    serve._files.clear()
    bad = serve.v2_workbook("IN", "ACME", "Acme Cement Ltd", store=store, wait=0, last_good=True)
    assert isinstance(bad, serve.Final) and (bad.status, bad.code) == (503, "workbook_not_ready") and "Excel model" in bad.message


def test_the_workbooks_answers_while_building_and_with_nothing_stored_name_the_workbook(settings, monkeypatch):  # noqa: F811
    from app.company_engine import reads, serve
    from app.theme_engine.store import MemoryBackend, Store
    monkeypatch.setattr(serve, "_pick", lambda *a, **k: serve.preparing("Acme Cement Ltd"))
    got = serve.v2_workbook("IN", "ACME", "Acme Cement Ltd", store=Store(MemoryBackend()))
    assert got["preparing"] is True and got["message"] == "Preparing Acme Cement Ltd's Excel model: building its figures."
    monkeypatch.setattr(serve, "_pick", lambda *a, **k: serve.not_stored("Acme Cement Ltd", "ACME"))
    got = serve.v2_workbook("IN", "ACME", "Acme Cement Ltd", store=Store(MemoryBackend()))
    assert (got.status, got.code) == (404, "figures_not_stored") and "no Excel model for it yet" in got.message
    reads.forget()


def test_the_route_follows_a_company_decks_plan_rules_and_counts_only_a_file_sent(settings, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import db, main
    from app.auth import current_profile
    from app.company_engine import serve
    counted = []
    monkeypatch.setattr(db, "add_usage", lambda uid, k: counted.append(k))
    monkeypatch.setattr(main, "check_deep", lambda profile, kind, sym, region, mark=None: f"{kind}:IN:{sym}")
    seen = {}
    answer = [serve.not_stored("Acme Cement Ltd", "ACME")]

    def fake(r, sym, name="", **k):
        seen.update(k, sym=sym)
        return answer[0]
    monkeypatch.setattr(main.company_serve, "v2_workbook", fake)
    who = [{"id": "u1", "plan": "free", "_plan": "free"}]
    main.app.dependency_overrides[current_profile] = lambda: who[0]
    try:
        c = TestClient(main.app)
        r = c.get("/research/deep/ACME/workbook")
        assert r.status_code == 402 and "Excel model is on Basic" in r.text and counted == []     # Free makes no company deck
        who[0] = {"id": "u2", "plan": "pro", "_plan": "pro"}
        assert c.get("/research/deep/ACME/workbook").status_code == 404 and counted == []
        answer[0] = serve.preparing("Acme Cement Ltd")
        r = c.get("/research/deep/ACME/workbook")
        assert r.status_code == 202 and r.headers["retry-after"] and counted == []
        answer[0] = b"PK-workbook"
        r = c.get("/research/deep/ACME/workbook")
        assert r.status_code == 200 and r.content == b"PK-workbook" and r.headers["content-type"].startswith(serve.XLSX_MIME)
        assert 'filename="ACME-model.xlsx"' in r.headers["content-disposition"]
        assert sorted(counted) == sorted(["deepdive", "deepdive:IN:ACME", "deck", "deck:IN:ACME"])      # the company's deck of the month
        assert seen["sym"] == "ACME" and seen["audience"] == "pro"
    finally:
        main.app.dependency_overrides.pop(current_profile, None)


def test_growth_delivered_says_when_new_shares_were_issued(models):
    """rel207 (HDFC Bank: its five years hold the July 2023 merger, paid in new shares): said beside the growth delivered, as the deck says it."""
    from app.company_engine.model import ratios as RT
    seen = set()
    for m in models.values():
        b, book = made(m)
        said = any(isinstance(c.value, str) and c.value.startswith("New shares were issued in the year to") for c in book.get("DCF").cells.values())
        jumps = bool(RT.share_jumps(m.statements)) and b.value_cell is not None
        assert said == jumps, m.header.symbol if hasattr(m.header, "symbol") else m
        seen.add(said)
    assert True in seen
