"""val248 (the owner, 26 Dec: "there should be more models like DCF ... some football field thing ... the top models which are used by these analysts and
valuation people"): the other models of a company's Excel download (docs/workbook_models.py), over every golden company and a loss-maker.

- every model stands on the company's own figures, is live, and never shows an error, a price below nil, or advice;
- each method is on the football field with a low, a middle and a high, or says in words why not;
- the answers are what a separate working in Python gives from the same inputs; LibreOffice gives them too, where it is installed;
- the football field's chart is one stack of pieces that add up to each bar, with today's price marked in every row;
- a missing market value is price times shares, worked out in one place; past deals are the reader's own, never ours."""
import io
import re

import openpyxl
import pytest

from app import xlsx_book as X
from app.company_engine.docs import workbook as W
from app.company_engine.docs import workbook_dcf as D
from app.company_engine.docs import workbook_models as V
from app.company_engine.gates.advice import banned_in
from app.company_engine.model import build as MB
from tests import xlsx_recalc
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine.test_cfix193_peers import _peer_reader

BUILT_AT = "2026-12-24T00:00:00+00:00"
LENDERS = {"hdfcbank", "bajfinance", "hdfclife"}


def with_peers(slug):
    inp = FX.golden_with_capex(slug)
    return MB.build(inp, BUILT_AT, readers=MB.Readers(peer_facts=_peer_reader(inp)))


def loss_maker(m):
    """An airline's shape on a stored company: a loss, thin net worth, heavy borrowings, no cash line, and no market value stored."""
    last = {"sales": 84962, "ebitda": 12037, "interest": 5944, "dep": 10808, "pbt": -1960, "profit": -2394, "profit_owners": -2394, "net_worth": 6971, "borrowings": 77749, "cash": None,
            "cfo": 23470, "capex": 22239, "fcf": 1231, "eps": -61.87, "shares": 38.694, "reserves": 6584, "equity_capital": 387, "investments": 27675, "other_liabilities": 51282,
            "fixed_assets": 63157, "other_assets": 45111, "cwip": 28, "dividend_payout": 0, "opm": 14, "roe": -30.0}
    st, lines = m.statements, {}
    for k, fvs in st.lines.items():
        fvs = list(fvs)
        if k in last:
            v = last[k]
            fvs[-1] = fvs[-1].model_copy(update={"value": None if v is None else float(v), "state": "unavailable" if v is None else "ok"})
        lines[k] = fvs
    v = m.valuation

    def gone(x, state="unavailable"):
        return None if x is None else x.model_copy(update={"value": None, "state": state})
    val = v.model_copy(update={"close": v.close.model_copy(update={"price": 5300.0}), "cap": gone(v.cap), "pe": gone(v.pe, "not_meaningful"), "ev_ebitda": gone(v.ev_ebitda),
                               "pb": v.pb.model_copy(update={"value": 41.1}), "div_yield": gone(v.div_yield), "history": {}})
    price = m.price.model_copy(update={"range_52w": m.price.range_52w.model_copy(update={"low": 4100.0, "high": 6200.0})})
    now = m.newest.model_copy(update={"sales": 93858.0, "ebitda": 11352.0, "debt": 77749.0, "cash": None, "short_term_investments": None, "equity": 4991.0})
    return m.model_copy(update={"statements": st.model_copy(update={"lines": lines}), "valuation": val, "price": price, "newest": now})


def bare(m):
    st = m.statements.model_copy(update={"years": [], "lines": {}, "capex_reported": [], "restated": [], "not_comparable": []})
    return m.model_copy(update={"statements": st, "ratios": m.ratios.model_copy(update={"values": {}, "series": {}}), "quarterly": m.quarterly.model_copy(update={"quarters": []})})


@pytest.fixture(scope="module")
def models():
    out = {s: with_peers(s) for s in FX.slugs()}
    out["lossmaker"] = loss_maker(out["maruti"])
    return out


class Book:
    """A company's workbook, worked out: `at(sheet, name)` is a model's cell by its name, `row(method)` its football field row."""

    def __init__(self, m):
        self.b = W._Builder(m, "pro", 83.2, "2026-12-18T10:00:00+00:00")
        self.book = self.b.build()
        self.book.calculate()
        self.m, self.v = m, self.b.models

    def cell(self, sheet, ref):
        return self.book.get(sheet).cells[W._cell(ref)]

    def at(self, sheet, name):
        return self.cell(sheet, self.v.at[sheet][name]).value

    def p(self, name):
        sheet, _, ref = self.v.P[name].rpartition("!")
        return self.cell(sheet.strip("'"), ref).value

    def row(self, method):
        r = self.v.placed[method]
        sh = self.book.get(V.FIELD)
        return [sh.cells[(r, c)].value for c in range(1, 8)]

    def put(self, sheet, ref, value):
        c = self.cell(sheet, ref)
        c.value, c.formula = value, None
        self.book.calculate()

    def dead(self):
        return {x.label: x.dead for x in self.v.methods if x.dead}

    def names(self):
        return [s.name for s in self.book.sheets]


@pytest.fixture(scope="module")
def books(models):
    return {s: Book(m) for s, m in models.items()}


ALL = [*FX.slugs(), "lossmaker"]


# ---------- every company ----------
@pytest.mark.parametrize("slug", ALL)
def test_every_method_gives_a_range_or_says_why_and_nothing_is_an_error_or_advice(books, slug):
    k = books[slug]
    names = k.names()
    assert names.index(V.FIELD) == names.index("Valuation") + 1 and [n for n in V.ORDER if n in names] == [n for n in names if n in V.ORDER] and names[-1] == "Sources"
    for sh in k.book.sheets:
        for (r, c), cell in sh.cells.items():
            v = cell.value
            assert not isinstance(v, X.XErr) and v == v, (sh.name, X.ref(r, c), v)
            if isinstance(v, str):
                assert not banned_in(v) and not set(v) & set("§†‡¶") and not re.search(r"#(DIV|VALUE|REF|NAME|NUM|N/A)", v), v
                if sh.name in V.ORDER:
                    assert not re.search(r"\b(fair|intrinsic) value\b|\brating\b|screener|yahoo|finnhub", v, re.I), v
    sh = k.book.get(V.FIELD)
    a, z = map(int, k.v.at[V.FIELD]["rows"].split(":"))
    close, shown = k.m.valuation.close.price, 0
    for r in range(a, z + 1):
        label, on, low, mid, high, gap, words = (sh.cells[(r, c)].value for c in range(1, 8))
        assert on in (V.YES, V.NO) and words and len(words) <= 90, label
        if isinstance(mid, float):
            assert 0 <= low <= mid <= high and mid > 0 and gap == pytest.approx(mid / close - 1, abs=0.00051), label
            shown += on == V.YES
        else:
            assert (low, mid, high, gap) == ("–",) * 4, label
    assert shown >= 3 and sh.cells[W._cell(k.v.at[V.FIELD]["price"])].value == close
    # every method is there once: on the field, or listed with its reason
    labels = [x.label for x in k.v.methods]
    assert len(set(labels)) == len(labels) and set(k.v.placed) | set(k.dead()) == set(labels) and all(k.dead().values())
    # the cover lists each sheet in plain words, and says which suit it
    cover = " ".join(str(c.value) for c in k.book.get("Cover").cells.values() if c.value)
    assert all(n in cover for n in names if n != "Cover") and "Which models suit this company" in cover


@pytest.mark.parametrize("slug", ALL)
def test_a_models_figures_are_live_formulas(books, slug):
    """Nothing in a model is a pasted answer: outside the yellow cells, the peers' stored multiples, the parts' filed figures and a table's years, a number is a formula."""
    k = books[slug]
    for name in V.ORDER:
        if name not in k.names() or name in (D.BASIC, D.FULL, D.WORK):
            continue
        sh = k.book.get(name)
        for (r, c), cell in sh.cells.items():
            if isinstance(cell.value, (int, float)) and cell.formula is None and cell.style.fill != W.INPUT_FILL:
                assert name in (V.PEERS, V.PARTS) or (name == V.CASES3 and cell.style.fmt == "0") or cell.value == 0, (name, X.ref(r, c), cell.value)


def test_who_gets_what(books):
    lender, loss = books["hdfcbank"], books["lossmaker"]
    assert not {V.FCFE, V.RI, V.LBO} & set(lender.names()) and {"Cash to shareholders (FCFE)", "Residual income (book plus excess)", "Buyout (LBO)"} <= set(lender.dead())
    assert "DCF on book value (full)" in lender.v.placed and "Peers' P/B" in lender.v.placed and not any("EV/" in x for x in [*lender.v.placed, *lender.dead()])
    assert loss.row("Peers' P/E")[3] == "–" and loss.row("Peers' P/E")[6] == "Its profit is nil or below"
    assert loss.row("Peers' EV/sales")[1] == V.YES and books["tcs"].row("Peers' EV/sales")[1] == V.NO              # sales multiples lead only without a profit
    assert V.DDM not in loss.names() and "pays no dividend" in loss.dead()["Dividend discount"]
    kinds = {s: [x[0] for x in books[s].v.kinds] for s in books}
    assert kinds["hdfcbank"][0] == "A lender or an insurer" and "A loss-maker" in kinds["lossmaker"] and "A dividend payer" in kinds["itc"] and "A cyclical company" in kinds["maruti"]
    assert V.PARTS not in books["maruti"].names() and {V.PARTS} <= set(books["tcs"].names()) & set(books["itc"].names()) & set(books["msft"].names())
    # a year filed long before today's price is said, not hidden
    assert "Its last filed year here is Mar 2024" in books["gensoleng"].cell(V.FIELD, "A3").value and "last filed year" not in books["tcs"].cell(V.FIELD, "A3").value


# ---------- against a separate working ----------
def ladder(k, sheet):
    return lambda n: k.at(sheet, n)


@pytest.mark.parametrize("slug", ["tcs", "itc", "msft", "lossmaker"])
def test_the_start_is_the_companys_own_figures(books, slug):
    k = books[slug]
    m = k.m
    last = {x: v[-1].value for x, v in m.statements.lines.items()}
    n = m.newest
    assert k.p("close") == m.valuation.close.price and k.p("book") == last["net_worth"]
    assert k.p("sales") == pytest.approx((n.sales if n and n.sales else None) or last["sales"])
    assert k.p("n") == pytest.approx(k.p("cap") / k.p("close"))
    assert k.p("nd") == pytest.approx(k.p("debt") - k.p("cash"))
    if m.valuation.pe is not None and m.valuation.pe.usable():
        assert k.p("profit") == pytest.approx(k.p("cap") / m.valuation.pe.value)
    assert 0 <= k.p("g1") <= 0.15 and k.p("sg") == pytest.approx(round(min(0.15, max(0, k.p("roe") * (1 - k.p("pay")))), 3))


def test_a_missing_market_value_is_price_times_shares_in_one_place(books, models):
    k = books["lossmaker"]
    assert k.p("cap") == pytest.approx(5300 * 38.694)
    words = {c.value: k.book.get("Valuation").cells[(r, 2)] for (r, col), c in k.book.get("Valuation").cells.items() if col == 1 and isinstance(c.value, str)}
    assert "Market value: price times shares" in words and "Balance sheet" in words["Market value: price times shares"].formula
    assert "Market value: price times shares" not in {c.value for c in books["tcs"].book.get("Valuation").cells.values()}            # a stored one is used as it is
    # accounts in another currency than the price: never multiplied together
    m = models["lossmaker"]
    k = Book(m.model_copy(update={"header": m.header.model_copy(update={"currency": "EUR"})}))
    assert k.p("cap") in ("", None, "–") and not any(isinstance(k.row(x)[3], float) for x in k.v.placed)
    assert "two currencies" in k.dead()["Its price, last 52 weeks"]
    assert "Needs a price and a market value" in k.row("DCF, free cash flow (full)")[6]


@pytest.mark.parametrize("slug", ["tcs", "itc", "hdfcbank"])
def test_dividend_discount(books, slug):
    k = books[slug]
    d, g, r, tg = (k.at(V.DDM, x) for x in ("d0", "g", "r", "tg"))

    def worth(r):
        return (sum(d * (1 + g) ** t / (1 + r) ** t for t in range(1, 11)) + d * (1 + g) ** 10 * (1 + tg) / (r - tg) / (1 + r) ** 10) / k.p("n")
    assert k.at(V.DDM, "share") == pytest.approx(worth(r))
    assert k.row("Dividend discount")[2:5] == pytest.approx([worth(r + 0.01), worth(r), worth(r - 0.01)])


@pytest.mark.parametrize("slug", ["tcs", "itc", "msft", "lossmaker"])
def test_cash_to_shareholders_and_residual_income(books, slug):
    k = books[slug]
    s0, mg, g1, g2, r, tg, debt, i, cash = (k.at(V.FCFE, x) for x in ("s0", "m", "g1", "g2", "r", "tg", "debt", "i", "cash"))
    # interest is in India's financing cash flow, so it comes off here; a US filer's is already off its operating cash flow
    assert i == pytest.approx(0 if slug == "msft" else k.p("kd") * (1 - k.p("tax")))

    def fcfe(r):
        s, pv = s0, 0
        for t in range(1, 11):
            s *= 1 + (g1 if t <= 5 else g2)
            pv += (s * mg - debt * i) / (1 + r) ** t
        return (pv + (s * (1 + tg) * mg - debt * i) / (r - tg) / (1 + r) ** 10 + (cash or 0)) / k.p("n")
    if fcfe(r) > 0:
        assert k.at(V.FCFE, "share") == pytest.approx(fcfe(r), rel=1e-9)
        assert k.row("Cash to shareholders (FCFE)")[2:5] == pytest.approx([fcfe(r + 0.01), fcfe(r), fcfe(r - 0.01)])
    else:                                                    # interest takes all of it: no price below nil, and the words why
        assert slug == "lossmaker" and k.at(V.FCFE, "share") == "n.m."
        assert k.row("Cash to shareholders (FCFE)")[2:7] == ["–"] * 4 + ["Nothing left for shareholders at these inputs"]

    b0, roe, end, g, r, tg = (k.at(V.RI, x) for x in ("b0", "roe", "roet", "g", "r", "tg"))
    book, pv = b0, 0
    for t in range(1, 11):
        pv += book * (roe + (end - roe) * (t - 1) / 10 - r) / (1 + r) ** t
        book *= 1 + g
    assert end == r and k.at(V.RI, "share") == pytest.approx((b0 + pv) / k.p("n"))           # after year ten it earns its cost, no more


@pytest.mark.parametrize("slug", ["tcs", "msft", "lossmaker"])
def test_buyout(books, slug):
    k = books[slug]
    e, g, keep, turns, i, t, x, r, nd = (k.at(V.LBO, n) for n in ("e0", "g", "keep", "turns", "i", "t", "x", "r", "nd"))
    assert (turns, r) == (4, 0.2)

    def pay(r):
        debt, eb = turns * e, e
        for _ in range(5):
            eb *= 1 + g
            debt += max(0, debt) * i * (1 - t) - eb * keep
        return ((eb * x - debt) / (1 + r) ** 5 + turns * e - nd) / k.p("n"), eb * x - debt
    assert k.at(V.LBO, "share") == pytest.approx(pay(r)[0])
    assert k.row("Buyout (LBO)")[2:5] == pytest.approx([pay(0.25)[0], pay(0.2)[0], pay(0.15)[0]])
    paid = k.p("cap") + nd - turns * e
    assert k.at(V.LBO, "irr") == pytest.approx((pay(r)[1] / paid) ** 0.2 - 1)


@pytest.mark.parametrize("slug", ["tcs", "msft", "lossmaker", "hdfcbank"])
def test_scenarios_and_what_moves_the_answer(books, slug):
    k = books[slug]
    sh = k.book.get(V.CASES3)
    lender = slug in LENDERS
    keys = ("g", "m", "x", "r") if lender else ("g", "m", "k", "x", "r")
    cols = [{n: sh.cells[(7 + j, c)].value for j, n in enumerate(keys)} for c in (2, 3, 4)]

    def share(v):
        s0 = k.p("book" if lender else "sales")
        pv, s = 0, s0
        for t in range(1, 6):
            pv += (s * (v["m"] - v["g"]) if lender else s * (1 + v["g"]) * v["m"] * v["k"]) / (1 + v["r"]) ** t
            s *= 1 + v["g"]
        return (pv + s * (1 if lender else v["m"]) * v["x"] / (1 + v["r"]) ** 5 - (0 if lender else k.p("nd"))) / k.p("n")
    got = [k.at(V.CASES3, n) for n in ("bear", "base", "bull")]
    assert got == pytest.approx([share(v) for v in cols]) and got == sorted(got)
    assert k.at(V.CASES3, "weighted") == pytest.approx(got[0] * 0.25 + got[1] * 0.5 + got[2] * 0.25)
    a, z = map(int, k.v.at[V.CASES3]["tornado"].split(":"))
    spreads = []
    for r in range(a, z + 1):
        label = sh.cells[(r, 1)].value
        n = keys[next(j for j in range(len(keys)) if sh.cells[(7 + j, 1)].value == label)]
        low, high = (share({**cols[1], n: v[n]}) for v in (cols[0], cols[2]))
        assert [sh.cells[(r, c)].value for c in (2, 3, 4, 5)] == pytest.approx([low, got[1], high, abs(high - low)])
        spreads.append(abs(high - low))
    assert spreads == sorted(spreads, reverse=True) and len(spreads) == len(keys)


@pytest.mark.parametrize("slug", ["maruti", "tcs", "hdfcbank", "msft", "lossmaker"])
def test_the_base_future_opens_on_todays_price_and_past_growth_only_where_none_gives_it(books, slug):
    """On past growth the base read +72% over the price for Maruti: a view, and we hold none."""
    k = books[slug]
    sh = k.book.get(V.CASES3)
    low, base, high = (sh.cells[(7, c)].value for c in (2, 3, 4))
    assert (low, high) == pytest.approx((base - 0.03, base + 0.03)) and "Price needs this" in sh.cells[(7, 5)].value
    assert k.at(V.CASES3, "base") == pytest.approx(k.p("close"), rel=0.002) and abs(sh.cells[(9, 11)].value) <= 0.002
    assert sh.cells[(7, 3)].formula is None and sh.cells[(7, 3)].style.fill == W.INPUT_FILL          # typed, so another margin still moves the answer
    assert "today's price" in k.row("Scenarios: bear, base, bull")[6]


def test_the_base_future_falls_back_on_past_growth_and_says_so(models):
    m = models["maruti"]
    v = m.valuation
    k = Book(m.model_copy(update={"valuation": v.model_copy(update={"cap": v.cap.model_copy(update={"value": v.cap.value * 50}), "close": v.close.model_copy(update={"price": v.close.price * 50})})}))
    sh = k.book.get(V.CASES3)
    assert sh.cells[(7, 3)].value == k.p("g1") and sh.cells[(7, 3)].formula and sh.cells[(7, 5)].value.startswith("Its past growth")
    assert "No growth between -20% and 60% a year gives today's price here" in " ".join(str(c.value) for c in sh.cells.values())


def words_of(k, name):
    return " ".join(str(c.value) for c in k.book.get(name).cells.values() if c.value is not None)


def test_the_pb_says_which_book_value_it_stands_on_and_the_pb_methods_use_it(books, models):
    """IndiGo's 41.1 is 5,300 over the 129 of Sep 2026; the sheet listed the 180 of Mar 2026 beside it and said nothing."""
    k = books["lossmaker"]
    said = words_of(k, "Valuation")
    assert "newest balance sheet, ₹128.99 at Sep 2026" in said and "Book value a share, newest" in said and "book value of Sep 2026" in words_of(k, "Cover")
    for slug in ("lossmaker", "maruti", "hdfcbank", "tcs"):
        k = books[slug]
        assert k.p("mbook") == k.m.newest.equity and k.p("close") * k.p("n") / k.p("mbook") == pytest.approx(k.m.valuation.pb.value, rel=0.03)
        assert "book value of Sep 2026" in k.row("Peers' P/B")[6] and "On its book value of Sep 2026" in words_of(k, V.OWN) and "Book value, Sep 2026" in words_of(k, V.INPUTS)
    # no newer balance sheet stored: the year's where the P/B is on it, else the page's own, and no date is made up
    m = models["maruti"]
    v, st = m.valuation, m.statements
    bare_now = m.newest.model_copy(update={"equity": None})
    year = v.close.price / (st.lines["net_worth"][-1].value / st.lines["shares"][-1].value)
    k = Book(m.model_copy(update={"newest": bare_now, "valuation": v.model_copy(update={"pb": v.pb.model_copy(update={"value": round(year, 1)})})}))
    assert "book value a share of Mar 2026" in words_of(k, "Valuation") and k.p("mbook") == pytest.approx(k.p("cap") / round(year, 1))
    k = Book(m.model_copy(update={"newest": bare_now, "valuation": v.model_copy(update={"pb": v.pb.model_copy(update={"value": 9.9})})}))
    assert "The date of that balance sheet isn't stored here" in words_of(k, "Valuation") and k.row("Peers' P/B")[6] == "Its book value at the peers' multiples"
    # a balance sheet the P/B is plainly not on is never named as the one behind it
    k = Book(m.model_copy(update={"valuation": v.model_copy(update={"pb": v.pb.model_copy(update={"value": 9.9})})}))
    assert "newest balance sheet" not in words_of(k, "Valuation").replace("Borrowings, newest balance sheet", "").replace("Cash, newest balance sheet", "")


def test_the_football_field_prints_on_one_upright_page(books):
    wb = openpyxl.load_workbook(io.BytesIO(books["maruti"].book.to_bytes()))
    ws = wb[V.FIELD]
    assert (ws.page_setup.orientation, int(ws.page_setup.fitToWidth), int(ws.page_setup.fitToHeight)) == ("portrait", 1, 1) and ws.sheet_properties.pageSetUpPr.fitToPage
    assert wb["Annual P&L"].page_setup.orientation == "landscape"


def test_weights_must_add_up(models):
    k = Book(models["tcs"])
    k.put(V.CASES3, "J10", 0.5)
    assert k.at(V.CASES3, "weighted") == "Weights must add up to 100%"


def quartile(xs, q):
    xs = sorted(xs)
    i = (len(xs) - 1) * q / 4
    lo = int(i)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (i - lo)


@pytest.mark.parametrize("slug", ["tcs", "hdfcbank", "msft", "lossmaker"])
def test_peers_multiples_on_its_own_figures(books, slug):
    k = books[slug]
    peers = [p for p in k.m.peers.members if p.figures.get("pe") is not None and p.figures["pe"].usable()]
    assert len(peers) >= 3
    base = {"pe": k.p("profit"), "pb": k.p("mbook" if "mbook" in k.v.P else "book"), "ev_ebitda": None}
    if slug not in LENDERS:
        base["ev_ebitda"] = k.p("mebitda" if "mebitda" in k.v.P else "ebitda")
    for key, name in (("pe", "P/E"), ("pb", "P/B"), ("ev_ebitda", "EV/EBITDA")):
        if f"Peers' {name}" not in k.v.placed:
            assert slug in LENDERS and key == "ev_ebitda"
            continue
        xs = [p.figures[key].value for p in peers]
        off = k.p("nd") if key == "ev_ebitda" else 0
        want = [(base[key] * quartile(xs, q) - off) / k.p("n") for q in (1, 2, 3)]
        got = k.row(f"Peers' {name}")[2:5]
        assert got == (["–"] * 3 if want[1] <= 0 else pytest.approx(want)), name


def test_a_share_at_todays_own_multiple_is_todays_price_and_its_past_gives_the_rest(books):
    k = books["tcs"]
    h = k.m.valuation.history
    for key, name in (("pe", "P/E"), ("pb", "P/B"), ("ev_ebitda", "EV/EBITDA")):
        now, b = getattr(k.m.valuation, key).value, h[key]
        ev, nd = key == "ev_ebitda", k.p("nd")
        whole = k.p("cap") + (nd if ev else 0)
        # (changed on purpose, 26 Dec: the P/B stands on the newest balance sheet's own book value, not on the market value over a P/B rounded to one decimal)
        behind = k.m.newest.equity if key == "pb" else whole / now
        want = [(behind * x.value - (nd if ev else 0)) / k.p("n") for x in (b.p10, b.median, b.p90)]
        assert k.row(f"Its own past {name}")[2:5] == pytest.approx(want)


@pytest.mark.parametrize("slug", ["tcs", "hdfcbank", "msft"])
def test_justified_multiples_and_no_growth(books, slug):
    k = books[slug]
    roe, g, r = k.p("roe"), k.p("tg"), k.p("coe")
    pb, pe = (roe - g) / (r - g), (1 - g / roe) * (1 + g) / (r - g)
    assert (k.at(V.OWN, "jpb"), k.at(V.OWN, "jpe")) == pytest.approx((pb, pe))
    assert k.at(V.OWN, "justified") == pytest.approx((pb * k.p("mbook") + pe * k.p("profit")) / 2 / k.p("n"))
    if slug in LENDERS:
        assert k.at(V.ASSETS, "epv") == pytest.approx(k.p("book") * roe / r / k.p("n"))
        return
    sh = k.book.get(V.ASSETS)
    s, mg, t, w, nd = (sh.cells[(q, 2)].value for q in range(6, 11))
    assert k.at(V.ASSETS, "epv") == pytest.approx((s * mg * (1 - t) / w - nd) / k.p("n")) and s == k.p("sales") and w == k.p("wacc")
    assert k.at(V.ASSETS, "book") == pytest.approx(k.p("book") / k.p("n"))


def test_sum_of_the_parts(books):
    k = books["tcs"]
    sh = k.book.get(V.PARTS)
    a, z = int(k.v.at[V.PARTS]["first"]), int(k.v.at[V.PARTS]["last"])
    rows = [[sh.cells[(r, c)].value for c in range(1, 10)] for r in range(a, z + 1)]
    assert len(rows) >= 2 and sum(r[1] for r in rows) == pytest.approx(k.p("sales"), rel=0.02)          # four quarters of its parts are its four quarters
    peers = quartile([p.figures["ev_ebitda"].value for p in k.m.peers.members], 2)
    dep = k.m.statements.lines["dep"][-1].value
    total = 0
    for _n, sales, share, res, d, e, on, mult, worth in rows:
        assert on == "EBITDA" and mult == pytest.approx(peers) and share == pytest.approx(sales / sum(r[1] for r in rows))
        assert d == pytest.approx(dep * share) and e == pytest.approx(res + d) and worth == pytest.approx(e * mult)
        total += e
    head_office = min(0, k.p("ebitda") - total)
    assert k.at(V.PARTS, "share") == pytest.approx(((total + head_office) * peers - k.p("nd")) / k.p("n"))


def test_health_checks_show_their_figures(books):
    k = books["tcs"]
    x = {n: [v.value for v in fvs] for n, fvs in k.m.statements.lines.items()}
    ta = k.b.a("bs", "total_assets", W.C0 + len(k.b.years) - 1, True)
    ta = X.Evaluator(k.book).ev(X.parse(ta), "Cover")
    assert k.at(V.HEALTH, "dupont") == pytest.approx(x["profit"][-1] / x["net_worth"][-1])                # the five parts multiply back to it
    tax = x["tax_pct"][-1] / 100
    nopat = (x["pbt"][-1] + x["interest"][-1]) * (1 - tax)
    roic = nopat / (x["net_worth"][-1] + x["borrowings"][-1] - x["cash"][-1])
    assert k.at(V.HEALTH, "roic") == pytest.approx(roic) and k.at(V.HEALTH, "gap") == pytest.approx(roic - k.p("wacc"))
    ta0 = X.Evaluator(k.book).ev(X.parse(k.b.a("bs", "total_assets", W.C0 + len(k.b.years) - 2, True)), "Cover")
    em = [x["ebitda"][i] / x["sales"][i] for i in (-2, -1)]
    tests = [x["profit"][-1] > 0, x["cfo"][-1] > 0, x["profit"][-1] / ta > x["profit"][-2] / ta0, x["cfo"][-1] > x["profit"][-1], x["borrowings"][-1] / ta <= x["borrowings"][-2] / ta0,
             x["shares"][-1] <= x["shares"][-2] * 1.001, em[1] > em[0], x["sales"][-1] / ta > x["sales"][-2] / ta0]
    assert (k.at(V.HEALTH, "score"), k.at(V.HEALTH, "of")) == (sum(tests), 8)                            # the ninth, the current ratio, is not in the filings
    wc = x["wc_days"][-1] * x["sales"][-1] / 365
    z = 6.56 * wc / ta + 3.26 * x["reserves"][-1] / ta + 6.72 * (x["pbt"][-1] + x["interest"][-1]) / ta + 1.05 * x["net_worth"][-1] / (ta - x["net_worth"][-1])
    assert k.at(V.HEALTH, "z") == pytest.approx(z)
    # a maker of goods has the first version; a lender none
    m = books["maruti"]
    assert "Makes goods" in {c.value for c in m.book.get(V.HEALTH).cells.values()} and "z" in m.v.at[V.HEALTH]
    assert "z" not in books["hdfcbank"].v.at[V.HEALTH] and "score" in books["hdfcbank"].v.at[V.HEALTH]
    text = " ".join(str(c.value) for c in books["msft"].book.get(V.HEALTH).cells.values() if c.value)
    assert "Left out, as the lines they need are not in the stored filings: DuPont, the Altman Z score." in text


# ---------- the reader's own changes ----------
def test_a_switch_a_typed_deal_and_a_changed_input_move_the_field(models):
    k = Book(models["tcs"])
    field = k.book.get(V.FIELD)
    q = k.v.placed["Peers' P/E"]
    a = int(k.v.at[V.FIELD]["rows"].split(":")[0])
    bar = int(k.v.at[D.WORK]["field"].split(":")[0]) + q - a
    wk = k.book.get(D.WORK)
    assert wk.cells[(bar, 2)].value > 0 and wk.cells[(bar, 1)].value.startswith("Peers' P/E: ")
    k.put(V.FIELD, f"B{q}", V.NO)
    assert wk.cells[(bar, 2)].value == wk.cells[(bar, 4)].value == 0 and wk.cells[(bar, 1)].value == "Peers' P/E"      # off the chart, its figures still in the table
    assert isinstance(field.cells[(q, 4)].value, float) and field.cells[(q, 7)].value == "Switched off"
    # past deals: none held, none shown; the reader's own appear
    assert k.row("Past deals")[3] == "–" and "StratLab holds none" in k.row("Past deals")[6]
    r = int(re.match(r"A(\d+)", k.v.at[V.PEERS]["deals"]).group(1))
    for i, ebitda in enumerate((100.0, 80.0)):
        for c, v in ((1, "A deal"), (2, 2024.0), (3, 1600.0), (4, 500.0), (5, ebitda)):
            k.book.get(V.PEERS).cells[(r + i, c)].value = v
    k.book.calculate()
    e, nd, n = k.p("mebitda" if "mebitda" in k.v.P else "ebitda"), k.p("nd"), k.p("n")
    assert k.row("Past deals")[2:5] == pytest.approx([(e * x - nd) / n for x in (16, 18, 20)])
    # a figure changed on Model inputs moves every model over it
    before = {x: k.row(x)[3] for x in ("Dividend discount", "Cash to shareholders (FCFE)", "Scenarios: bear, base, bull")}
    k.put(V.INPUTS, k.v.P["g1"].rpartition("!")[2], 0.02)
    k.put(V.INPUTS, k.v.P["div"].rpartition("!")[2], 10000.0)
    # the scenarios' own growth is typed (the growth today's price needs), so they move on the figures they start from
    k.put(V.INPUTS, k.v.P["sales"].rpartition("!")[2], k.p("sales") * 0.9)
    assert all(k.row(x)[3] < v for x, v in before.items())


def test_no_yearly_figures_and_nothing_at_all(models):
    m = bare(models["maruti"])
    k = Book(m)
    assert V.FIELD in k.names() and not {V.FCFE, V.DDM, V.RI, V.LBO, V.CASES3, V.HEALTH} & set(k.names())
    assert isinstance(k.row("Its own past P/E")[3], float) and k.dead()["Buyout (LBO)"] == "No yearly figures are stored yet"
    v = m.valuation
    none = m.model_copy(update={"valuation": v.model_copy(update={"close": v.close.model_copy(update={"price": None}), "cap": None, "pe": None, "pb": None, "ev_ebitda": None,
                                                                  "div_yield": None, "history": {}}), "price": m.price.model_copy(update={"range_52w": None})})
    k = Book(none)
    assert V.FIELD not in k.names() and any("no method has a price a share yet" in x for x in k.b.left_out)
    assert "no method has a price a share yet" in " ".join(str(c.value) for c in k.book.get("Cover").cells.values())


def test_without_three_peers_the_peers_sheet_says_so_and_its_rows_leave_the_field(books):
    k = Book(MB.build(FX.golden_with_capex("maruti"), BUILT_AT))                                         # the peers' own pages are not stored
    assert V.PEERS in k.names() and k.dead()["Peers' P/E"] == "Fewer than three peers have stored figures" and "Past deals" in k.v.placed
    assert books["itc"].dead()["Peers' P/E"] == "Fewer than three peers have stored figures"


# ---------- the chart ----------
@pytest.mark.parametrize("slug", ["tcs", "hdfcbank", "msft", "gensoleng", "lossmaker"])
def test_the_bars_are_pieces_of_one_stack_with_the_price_marked_in_each(books, slug):
    k = books[slug]
    wk = k.book.get(D.WORK)
    for key in ("field", "tornado"):
        a, z = map(int, k.v.at[D.WORK][key].split(":"))
        price, thick = wk.cells[(a - 1, 2)].value, wk.cells[(a - 1, 3)].value
        assert price == k.p("close") and thick > 0
        for r in range(a, z + 1):
            low, mid, high, *pieces = (wk.cells[(r, c)].value for c in range(2, 16))
            assert all(p >= 0 for p in pieces) and sum(p == thick for p in (pieces[1], pieces[4], pieces[7], pieces[10])) == 1, (r, pieces)
            assert sum(pieces) == pytest.approx(max(high, price), abs=2.5 * thick)
            # the mark starts at the price, whichever piece it is
            at = next(i for i in (1, 4, 7, 10) if pieces[i] == thick)
            assert sum(pieces[:at]) == pytest.approx(price, abs=1e-6 * price), r
            if high:
                assert sum(pieces[:3]) == pytest.approx(low, abs=1.01 * thick) and sum(pieces[3:9]) == pytest.approx(high - low, abs=1.01 * thick)
    data = k.book.to_bytes()
    wb = openpyxl.load_workbook(io.BytesIO(data))
    assert len(wb[V.FIELD]._charts) == 1 and len(wb[V.CASES3]._charts) == 1
    ch = wb[V.FIELD]._charts[0]
    assert ch.title.tx.strRef.f.startswith("'Workings'!") or ch.title.tx.strRef.f.startswith("Workings!")          # its title reads the price from a cell
    assert ch.title.tx.strRef.strCache.pt[0].v.endswith(f"Red: today's price, {k.p('close'):,.2f}")
    assert ch.type == "bar" and ch.grouping == "stacked" and ch.overlap == 100 and len(ch.series) == 11
    assert [s.graphicalProperties.noFill for s in ch.series][:3] == [True, False, True]                  # the first series is not drawn: the bars float


# ---------- another spreadsheet program ----------
@pytest.mark.skipif(not xlsx_recalc.available(), reason="LibreOffice is not installed here")
@pytest.mark.parametrize("slug", ["tcs", "hdfcbank", "msft", "gensoleng", "lossmaker"])
def test_libreoffice_gives_the_same_answers(books, slug):
    k = books[slug]
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(k.book.to_bytes())), data_only=True)
    assert wb.sheetnames == k.names()
    for sh in k.book.sheets:
        ws = wb[sh.name]
        for (r, c), cell in sh.cells.items():
            theirs = ws.cell(r, c).value
            assert not (isinstance(theirs, str) and re.match(r"#(DIV|VALUE|REF|NAME|NUM|N/A)|Err:", theirs)), (sh.name, X.ref(r, c), theirs, cell.formula)
            if cell.formula is None or sh.name not in V.ORDER:
                continue
            ours = cell.value
            if isinstance(ours, float):
                assert isinstance(theirs, (int, float)) and abs(theirs - ours) <= max(1e-6, 1e-7 * abs(ours)), (sh.name, X.ref(r, c), ours, theirs, cell.formula)
            else:
                assert (theirs or "") == (ours or ""), (sh.name, X.ref(r, c), ours, theirs)


def test_the_two_functions_the_models_needed():
    book = X.Book()
    sh = book.sheet("A")
    for r, v in enumerate((3.0, 1.0, 4.0, 1.5), 1):
        sh.set(r, 1, v)
    ev = X.Evaluator(book)
    get = lambda f: ev.ev(X.parse(f), "A")  # noqa: E731
    assert [get(f"QUARTILE(A1:A4,{q})") for q in range(5)] == pytest.approx([1.0, 1.375, 2.25, 3.25, 4.0])
    assert (get('TEXT(1234.5,"#,##0")'), get('TEXT(8.913,"0.00")')) == ("1,235", "8.91")
