"""val248 (the owner, 26 Dec: "there should be more models like DCF ... the top models which are used by these analysts and valuation people"): the
other models of a company's Excel workbook, each on the company's own stored figures, each live, each opening with an answer.

- Model inputs: the one place the models below start from: price, market value, shares (from the DCF sheets), sales, EBITDA, profit, dividends, book value,
  borrowings, cash, the growth it opens at, the rates. A figure changed there moves every sheet that uses it.
- Peers (trading comparables): each stored peer's figures, the low quartile, the middle and the high quartile of each multiple, and what each gives on
  this company's own figures. Under it an empty yellow table for past deals (precedent transactions): StratLab holds no deals, so none is printed.
- Own multiples: what its own past multiples give on today's figures; and the multiples its own return, growth and cost of equity can justify (P/B, P/E, PEG).
- Cash to shareholders (FCFE), Dividend discount, Residual income: ten years and after, laid out as the basic DCF sheet is, each with a table around it.
- Assets and no growth: earnings power value, and what its books hold (book, tangible book, net cash, assets marked down).
- Sum of the parts, Buyout (LBO), Scenarios (bear, base, bull, and one input moved at a time), Health checks (Altman, Piotroski, DuPont, ROIC).
- Football field: a row a method, low, middle and high a share, a yes or no each, and the bars drawn beside today's price.

What applies to whom is decided from the company's own figures and the accounts it files, never by its name. A method that cannot be used is not left
out in silence: its row on the football field says why in a few words. Every price a share is guarded: where the shares come to nil or less, the cell says
n.m. and the method leaves the chart, so a loss-maker never shows a price below nil and no cell divides by nil.

Starting numbers. As filed wherever the line is stored. Growth: what the company delivered, kept between 0% and 15% a year (Workings holds the wider range
the DCF's own case uses), then half way to the growth for good. Rates: the DCF sheet's own. Round numbers stand in elsewhere and the note beside the cell
says so. Nothing here is a view: every title says what a method gives at these inputs. Nothing here reads a store or a source."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from ... import xlsx_book as X
from ...branding import public_text
from ...xlsx_styles import (FACTOR, INK, MONEY, MUTED, NUM2, PCT, PRICE, S_FOOT, S_HEAD, S_HEAD_L, S_LABEL, S_LABEL_B, S_LINK, S_NOTE, S_OUT, S_SECTION, S_SHARE,
                            S_SUBTOTAL, S_TEXT, S_TOTAL, S_YOURS, TIMES)
from . import workbook_dcf as D
from .sections.market import PEER_COLS
from .workbook_dcf import AMBER, FOREVER_STEPS, GREEN, N, RATE_STEPS, next_years, num, signed, when

FIELD, INPUTS, PEERS, OWN, FCFE, DDM, RI, ASSETS, PARTS, LBO, CASES3, HEALTH = (
    "Football field", "Model inputs", "Peers", "Own multiples", "Cash to shareholders", "Dividend discount", "Residual income", "Assets and no growth", "Sum of the parts",
    "Buyout", "Scenarios", "Health checks")
ORDER = (FIELD, INPUTS, PEERS, OWN, D.BASIC, D.FULL, FCFE, DDM, RI, ASSETS, PARTS, LBO, CASES3, HEALTH, D.WORK)       # after Valuation
GROWTH_IN = (0.0, 0.15)                # the growth a model opens at: what the company delivered, kept in this range
ROUND_PAYOUT, ROUND_KEEP = 0.30, 0.50  # a round payout; a round share of EBITDA left as cash
TURNS, YEARS_HELD, RETURN = 4.0, 5, 0.20                 # a buyout's round starts: debt, years, the yearly return asked
RETURN_STEPS, TURN_STEPS = (-0.05, -0.025, 0, 0.025, 0.05), (-2, -1, 0, 1, 2)
MARK_DOWN = {"cash": 0.80, "book": 0.99}                 # what assets other than cash are marked at, a round number; a lender's are loans
MIN_PEERS = 3                          # model/peers.MIN_PEERS: a quartile of fewer says nothing
DEALS = 5
YES, NO = "Yes", "No"
PASS, FAIL, NONE = "Pass", "Fail", "Not filed"
LIGHT, DARK, LINE = "9DB7DD", "2F5597", "C00000"        # a bar from low to middle, from middle to high; today's price
MAKERS = frozenset(("autos", "auto_components", "capital_goods", "cement", "chemicals", "durables", "fmcg", "metals", "paper", "pharma", "medtech", "semiconductors", "textiles",
                    "tech_hardware", "electronic_components", "defense", "refiners", "life_science_tools"))       # Altman's version for makers of goods
CYCLICAL = frozenset(("airlines", "autos", "auto_components", "capital_goods", "cement", "chemicals", "metals", "oil_gas", "oil_majors", "oil_services", "refiners", "paper",
                      "semiconductors", "homebuilders", "real_estate", "hotels", "logistics", "trucking", "equipment_rental", "mortgage_reits", "power_producers", "shipping"))
OWN_ANSWER = "Your inputs, your answer: StratLab puts no value on any share."


@dataclass
class Method:
    """A row of the football field: its cells (as another sheet names them), its switch's start, and its words."""
    label: str
    sheet: str
    low: str | None = None
    mid: str | None = None
    high: str | None = None
    on: bool = True
    what: str = ""                     # shown while it is on the chart
    off: str = "Switched off"          # shown while its switch says No
    nil: str = "Needs a figure that isn't stored"       # shown while it gives no price a share
    dead: str = ""                     # the method does not apply to this company at all, and why


class Models:
    """The models' sheets on a company workbook's builder, over its DCF sheets `s` (workbook_dcf.Sheets): their inputs, helpers and rates."""

    def __init__(self, s: D.Sheets) -> None:
        self.s, self.b, self.m = s, s.b, s.m
        self.book, self.px, self.unit = s.book, s.px, s.unit
        self.lender = s.basis == "book"
        self.full = bool(s.full)                             # yearly figures are stored, so there is a full DCF to start from
        self.P: dict[str, str] = {}                          # Model inputs' cells by name, as another sheet names them
        self.at: dict[str, dict[str, str]] = {}              # each sheet's own cells by name (the tests read them)
        self.methods: list[Method] = []
        self.i = s.i_last
        self.payer = False
        self.on_price = False                                # the scenarios' base opens at the growth today's price needs
        self.peg_span = ""
        self.kinds: list[tuple[str, str]] = []               # the kinds of company it is and the methods that suit one (the cover's block too)
        self.word = "crore" if s.region == "IN" else "million"

    # ---------- small helpers ----------
    def ok(self, ref: str | None) -> bool:
        return ref is not None and self.s.val(ref) is not None

    def pos(self, ref: str | None) -> bool:
        return ref is not None and (self.s.val(ref) or 0) > 0

    def dcf(self, k: str) -> str | None:
        """A cell of the full DCF sheet (or of the basic one where no year is filed), by name."""
        S = self.s
        at, name = (S.full, D.FULL) if self.full else (S.basic, D.BASIC)
        return self.s.there(name, at[k]) if at.get(k) else None

    def frame(self, name: str, tab: str, title: str, say: str, last: int = N + 1, first: float = 40, rest: float = 11.5) -> X.Sheet:
        """A model's sheet, laid out as the basic DCF: the band, what the method is and when it is used, then its blocks."""
        sh = self.s.open_sheet(name, tab, title, f"{self.unit} unless a row says otherwise. Yellow cells are yours to change; everything else follows. Arithmetic on your inputs, not a "
                                                 "forecast and not advice.", last)
        sh.width(1, first)
        for c in range(2, last + 1):
            sh.width(c, rest)
        sh.one_page = True
        self.b.same.setdefault(name, []).append((2, last))
        self.s.words(sh, 3, 1, last, say)
        self.at[name] = {}
        return sh

    def share(self, equity: str) -> str:
        """A price a share from what all the shares come to: n.m. at nil or below."""
        return when(num(equity, self.P["n"]), f'IF({equity}>0,{equity}/{self.P["n"]},"n.m.")')

    def foot(self, sh: X.Sheet, row: int, c1: int, c2: int, equity: str, answer: str = "A share at these inputs") -> str:
        """An answer's last rows: all its shares, a share, today's price and the two set against each other."""
        P = self.P
        S = self.s
        eq = S.pair(sh, row, c1, c2, "All its shares together", formula=equity, style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        got = S.pair(sh, row + 1, c1, c2, f"{answer} ({self.px})", formula=self.share(eq), style=S_OUT.but(fmt=PRICE, align="right"), bold=True, border="top", fill=S_OUT.fill)
        S.pair(sh, row + 2, c1, c2, f"Today's price ({self.px})", formula=when(num(P["close"]), P["close"]), style=X.Style(fmt=PRICE))
        S.pair(sh, row + 3, c1, c2, "Your figure over today's price", formula=when(num(got, P["close"]), f"ROUND({got}/{P['close']}-1,3)"), style=X.Style(fmt=PCT))
        self.at[sh.name].update(eq=eq, share=got)
        return got

    def table(self, sh: X.Sheet, row: int, title: str, down: str, r: str, r_steps, c: str, c_steps, equity, c_fmt: str = "0.0%", r_fmt: str = "0.0%",
              guard=lambda rr, cc: f"{rr}>{cc}") -> tuple[str, str, str]:
        """A price a share around the inputs, every cell live: `equity(rate cell, across cell)`. Returns the cells a step above and below the rate, and the middle:
        the low, the middle and the high the football field reads."""
        self.s.sec(sh, row, title, 1, 6)
        sh.set(row + 1, 1, down, S_HEAD_L)
        for j, d in enumerate(c_steps):
            sh.set(row + 1, 2 + j, None, S_HEAD.but(fmt=c_fmt, align="right"), formula=signed(c, d))
        base = self.at[sh.name]["eq"]
        cells = {}
        for i, d in enumerate(r_steps):
            q = row + 2 + i
            sh.set(q, 1, None, X.Style(fmt=r_fmt, bold=True, align="right"), formula=signed(r, d))
            for j, e in enumerate(c_steps):
                rr, cc = f"$A{q}", f"{X.col_name(2 + j)}${row + 1}"
                mid = not d and not e
                worth = f"MAX(0,({equity(rr, cc)})/{self.P['n']})"
                sh.set(q, 2 + j, None, X.Style(fmt=PRICE, align="right", bold=mid, fill=S_OUT.fill if mid else None),
                       formula=when(num(base, self.P["n"]), f'IF({guard(rr, cc)},{worth},"n.m.")' if guard else worth, '"–"'))
                cells[(i, j)] = X.ref(q, 2 + j, True)
        return cells[(3, 2)], cells[(2, 2)], cells[(1, 2)]

    def put(self, name: str, **cells: str) -> None:
        self.at[name].update(cells)

    def add(self, label: str, name: str, trio: tuple | None = None, **kw) -> None:
        if trio is not None:
            kw.update(zip(("low", "mid", "high"), (self.s.there(name, x) for x in trio)))
        self.methods.append(Method(label, name, **kw))

    def notes(self, sh: X.Sheet, row: int, items: list[str], last: int = N + 1) -> int:
        return self.s.notes(sh, row, last, [*items, OWN_ANSWER])

    def years_across(self, sh: X.Sheet, row: int, title: str, rows: list[tuple], last: int = N + 1, n: int = N) -> dict[str, int]:
        """The years ahead, one a column: (key, label, format, make(column, the column before or None, year number), look)."""
        self.s.sec(sh, row, title, 1, last)
        sh.set(row + 1, 1, "Year to", S_HEAD_L)
        for t, y in enumerate(next_years(self.b.years[-1] if self.b.years else "", n), 1):
            sh.set(row + 1, 1 + t, y, S_HEAD.but(align="right"))
        at = {r[0]: row + 2 + i for i, r in enumerate(rows)}
        self._rows = at
        for key, label, fmt, make, look in rows:
            total = look is S_TOTAL
            sh.set(at[key], 1, label, S_TOTAL if total else look)
            for t in range(1, n + 1):
                c = 1 + t
                st = S_TOTAL.but(fmt=fmt) if total else X.Style(fmt=fmt, bold=look is S_LABEL_B, color=MUTED if key in ("g", "df", "yr") else None)
                sh.set(at[key], c, None, st, formula=make(c, c - 1 if t > 1 else None, t))
        return at

    @staticmethod
    def rng(row: int, c1: int = 2, c2: int = N + 1) -> str:
        return f"{X.ref(row, c1, True)}:{X.ref(row, c2, True)}"

    # ---------- the sheets ----------
    def build(self) -> None:
        self.inputs()
        self.low_high()
        self.peers()
        self.own()
        self.dcf_row()
        self.fcfe()
        self.ddm()
        self.ri()
        self.assets()
        self.parts()
        self.lbo()
        self.scenarios()
        self.health()
        self.field()
        self.arrange()

    def arrange(self) -> None:
        """The models in the order a reader meets them, right after Valuation; Sources stays last."""
        b = self.book
        by = {s.name: s for s in b.sheets}
        first = [s for s in b.sheets if s.name not in ORDER]
        cut = next((i + 1 for i, s in enumerate(first) if s.name == "Valuation"), len(first))
        b.sheets[:] = first[:cut] + [by[n] for n in ORDER if n in by] + first[cut:]

    # ---------- Model inputs ----------
    def inputs(self) -> None:
        S, b, P = self.s, self.b, self.P
        last = 6
        sh = S.open_sheet(INPUTS, "BF8F00", "what the models start from",
                          f"{self.unit} unless a row says otherwise. Change a yellow cell here and every model below moves with it.", last)
        for c, w in zip(range(1, last + 1), (50, 16, 18, 18, 18, 18)):
            sh.width(c, w)
        sh.one_page = True
        S.words(sh, 3, 1, last, "Each model's own yellow cells open at the figures here. The price, the market value, the cost of equity and the growth for good come from the DCF "
                                "sheets: change them there.")
        row = 5

        def sec(title: str) -> None:
            nonlocal row
            row = S.sec(sh, row, title, 1, last)

        def black(k: str, label: str, fmt: str, note: str, formula: str | None) -> None:
            nonlocal row
            at = S.pair(sh, row, 1, 2, label, None if formula else "–", formula, X.Style(fmt=fmt))
            say(note)
            P[k] = S.there(INPUTS, at)

        def say(note: str) -> None:
            nonlocal row
            for c in range(3, last + 1):
                sh.set(row, c, public_text(note) if c == 3 else None, S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
            sh.merges.append(f"C{row}:{X.col_name(last)}{row}")
            row += 1

        def yellow(k: str, label: str, fmt: str, note: str, formula: str | None = None, value=None) -> None:
            nonlocal row
            at = S.put_input(sh, row, label, fmt, note, value, formula, note_to=last)
            P[k] = S.there(INPUTS, at)
            row += 1
        link = D.link
        where = D.FULL if self.full else D.BASIC
        sec("The market")
        day = b.day(self.m.valuation.close.date)
        black("close", f"Today's price ({self.px})", PRICE, f"Last close, {day}" if S.priced and day else f"From the sheet {where}", when(num(self.dcf("close")), self.dcf("close")))
        black("cap", "Market value", MONEY, f"From the sheet {where}", when(num(self.dcf("cap")), self.dcf("cap")))
        black("n", f"Shares ({self.word})", NUM2, "Market value over price", when(num(self.dcf("n")), self.dcf("n")))
        if not self.full:
            self.start_no_years(yellow, sec)
            S.notes(sh, row + 1, last, ["Its yearly statements are not stored yet, so the models over them are left out. The football field says which.", OWN_ANSWER])
            return
        i, a, mk = self.i, S.a, S.market
        yr = b.years[-1]
        s0, since = S.start()
        sec("Its figures")
        yellow("sales", "Revenue" if self.lender else "Sales", MONEY, f"As filed, {since}" if self.pos(s0) else "Not filed here: type it", link(s0) if self.pos(s0) else None)
        if not self.lender:
            ttm = mk.get("ttm_ebitda") or (b.market.get("ttm_ebitda") if S.mixed else None)
            e = ttm if self.ok(ttm) else a("pl", "ebitda") if S.val(a("pl", "ebitda")) is not None else None
            if e:
                yellow("ebitda", "EBITDA: profit before interest, tax and depreciation", MONEY, f"As filed, {since if e == ttm else 'year to ' + yr}", link(e))
            elif S.filed("ebitda", i) is not None:
                yellow("ebitda", "EBITDA: profit before interest, tax and depreciation", MONEY, "Sales times the operating margin it states", f"{a('pl', 'sales')}*{a('pl', 'opm')}")
            else:
                yellow("ebitda", "EBITDA: profit before interest, tax and depreciation", MONEY, "Not filed here: type it")
        own, prof, pe = a("pl", "profit_owners"), a("pl", "profit"), mk.get("pe")
        src = own if self.ok(own) else prof
        if self.pos(pe) and S.priced:
            yellow("profit", "Net profit, shareholders' part", MONEY, "Behind today's P/E: market value over it", when(num(P["cap"], pe), f"{P['cap']}/{pe}"))
        else:
            yellow("profit", "Net profit, shareholders' part", MONEY, f"As filed, year to {yr}" if self.ok(src) else "Not filed here: type it", link(src) if self.ok(src) else None)
        yellow("book", "Book value (net worth)", MONEY, "As the DCF sheet has it" if self.lender else f"As filed, {yr}" if self.ok(a("bs", "net_worth")) else "Not filed here: type it",
               link(S.there(D.BASIC, S.basic["s0"])) if self.lender else link(a("bs", "net_worth")) if self.ok(a("bs", "net_worth")) else None)
        dy, pay = mk.get("div_yield"), a("pl", "dividend_payout")
        if self.pos(dy) and S.priced:
            yellow("div", "Dividends a year", MONEY, "Today's dividend yield times the market value", when(num(P["cap"], dy), f"{P['cap']}*{dy}"))
        elif self.pos(pay) and self.pos(src):
            yellow("div", "Dividends a year", MONEY, f"As filed, year to {yr}: payout times profit", f"{pay}*{src}")
        else:
            yellow("div", "Dividends a year", MONEY, "None is stored", value=0)
        self.payer = (S.val(P["div"]) or 0) > 0
        roes = [j for j in S.hist if S.filed("roe", j) is not None][-3:]
        mean = sum(S.filed("roe", j) for j in roes) / len(roes) if roes else 0
        if mean > 0:
            yellow("roe", "Return on equity (ROE)", PCT, f"As filed, {len(roes)}-year average" if len(roes) > 1 else "As filed", f"ROUND(AVERAGE({','.join(a('rt', 'roe', j) for j in roes)}),3)")
        else:
            yellow("roe", "Return on equity (ROE)", PCT, "A round number: " + ("it was below nil" if roes else "none is filed"), value=D.ROUND["roe"])
        if not self.lender:
            debt, cash, held = S.owed()
            yellow("debt", "Borrowings", MONEY, f"As filed, {held or yr}" if self.ok(debt) else "Not filed here: nil until you type it", link(debt) if self.ok(debt) else None, None if self.ok(debt) else 0)
            hc = S.holds(cash)
            yellow("cash", "Cash" + (" and short-term investments" if hc and cash.startswith("(") else ""), MONEY, f"As filed, {held or yr}" if hc else "Not filed here: nil until you type it",
                   (cash.strip("()") if cash.startswith("(") else link(cash)) if hc else None, None if hc else 0)
            black("nd", "Borrowings less cash (net debt)", MONEY, "A figure below nil means more cash than borrowings", when(num(P["debt"], P["cash"]), f"{P['debt']}-{P['cash']}"))
            F = S.full
            m1 = S.there(D.FULL, X.ref(F["m_row"], F["P0"], True))
            fm = S.there(D.BASIC, S.basic["m"])
            if S.margin_filed:
                yellow("keep", "Of EBITDA, left as free cash flow", PCT, "Free cash flow over EBITDA, kept in 10% to 90%", f"IF({m1}>0,ROUND(MAX(0.1,MIN(0.9,{fm}/{m1})),3),{ROUND_KEEP})")
            else:
                yellow("keep", "Of EBITDA, left as free cash flow", PCT, "A round half: its free cash flow " + ("was below nil" if S.margin_below else "isn't stored"), value=ROUND_KEEP)
        self.behind(black)
        sec("Its growth")
        own_g = S.there(D.WORK, S.W["own"])
        words = S.full.get("own_words") or ""
        lo, hi = GROWTH_IN
        what = "book value" if self.lender else "sales"
        yellow("g1", "Growth a year, years 1 to 5", PCT, f"Its {what} growth, {words}, kept in 0% to 15%" if words else "A round 10%: too few years are filed", f"ROUND(MAX({lo:g},MIN({hi:g},{own_g})),3)")
        yellow("g2", "Growth a year, years 6 to 10", PCT, "Half way from that to the growth for good", f"ROUND(({P['g1']}+{self.dcf('tg')})/2,3)")
        if self.ok(pay) and self.pos(pay):
            yellow("pay", "Of its profit, paid as dividends", PCT, f"As filed, year to {yr}, kept to 100%", f"MAX(0,MIN(1,{pay}))")
        elif self.payer and self.pos(P["profit"]):
            yellow("pay", "Of its profit, paid as dividends", PCT, "Dividends over profit, kept to 100%", when(num(P["div"], P["profit"]), f"IF({P['profit']}>0,ROUND(MAX(0,MIN(1,{P['div']}/{P['profit']})),3),{ROUND_PAYOUT})"))
        else:
            yellow("pay", "Of its profit, paid as dividends", PCT, "A round number: none is stored", value=ROUND_PAYOUT)
        yellow("sg", "Growth it can pay for itself", PCT, "ROE times the part of profit it keeps, 0% to 15%", f"ROUND(MAX({lo:g},MIN({hi:g},{P['roe']}*(1-{P['pay']}))),3)")
        sec("Rates, from the DCF sheets")
        black("coe", "Cost of equity: the return shareholders ask", PCT, f"From the sheet {D.FULL}", self.dcf("coe"))
        if not self.lender:
            black("wacc", "Discount rate for the whole business (WACC)", PCT, f"From the sheet {D.FULL}", self.dcf("r"))
            black("kd", "Cost of borrowing, before tax", PCT, f"From the sheet {D.FULL}", self.dcf("kd"))
        black("tg", "Growth for good after year ten", PCT, D.TERMINAL[S.region][1], self.dcf("tg"))
        tx = S.full.get("tx_row")
        yellow("tax", "Tax rate", PCT, f"From the sheet {D.FULL}" if tx else "A round number", S.there(D.FULL, X.ref(tx, S.full["P0"], True)) if tx else None, None if tx else S.rates["tax"])
        S.notes(sh, row + 1, last, [S.issued_note(), OWN_ANSWER])

    def behind(self, black) -> None:
        """The figures today's stored multiples are worked on (the newest balance sheet and four quarters, as the exchange page has them): a multiple moved on them
        gives today's price at today's multiple, so a past or a peer's multiple is set against the same thing."""
        P, mk = self.P, self.s.market
        if self.pos(mk.get("book_now")):                     # the newest balance sheet's, which the page's P/B stands on
            black("mbook", f"Book value, {self.m.newest.at}", MONEY, "As filed, the newest balance sheet: the P/B methods use this one", mk["book_now"])
        elif self.s.priced and self.pos(mk.get("pb")):
            black("mbook", "Book value behind today's P/B", MONEY, "Market value over the P/B: the P/B methods use this one", when(num(P["cap"], mk["pb"]), f"{P['cap']}/{mk['pb']}"))
        if self.s.priced and self.pos(mk.get("ev_ebitda")) and not self.lender and "nd" in P:
            black("mebitda", "EBITDA behind today's EV/EBITDA", MONEY, "Market value plus net debt, over it: other income may be in it",
                  when(num(P["cap"], P["nd"], mk["ev_ebitda"]), f"({P['cap']}+{P['nd']})/{mk['ev_ebitda']}"))

    def start_no_years(self, yellow, sec) -> None:
        P, mk = self.P, self.s.market
        rows = [("profit", "Net profit, shareholders' part", "pe", "P/E"), ("book", "Book value (net worth)", "pb", "P/B")]
        if any(self.pos(mk.get(k)) for _a, _b, k, _w in rows) and self.s.priced:
            sec("Its figures")
            for key, label, k, w in rows:
                if k == "pb" and self.pos(mk.get("book_now")):
                    yellow(key, label, MONEY, f"As filed, {self.m.newest.at}: the newest balance sheet", D.link(mk["book_now"]))
                elif self.pos(mk.get(k)):
                    yellow(key, label, MONEY, f"Behind today's {w}: market value over it", when(num(P["cap"], mk[k]), f"{P['cap']}/{mk[k]}"))

    # ---------- 52 weeks and the DCF ----------
    def low_high(self) -> None:
        mk = self.b.market
        lo, hi = mk.get("low_52"), mk.get("high_52")
        if self.s.mixed:
            self.methods.append(Method("Its price, last 52 weeks", "Valuation", dead="Its price and its accounts are in two currencies"))
        elif self.ok(lo) and self.ok(hi):
            self.methods.append(Method("Its price, last 52 weeks", "Valuation", lo, f"({lo}+{hi})/2", hi, what="What it traded at: a fact, not a method"))
        else:
            self.methods.append(Method("Its price, last 52 weeks", "Valuation", dead="No year of prices is stored"))

    def dcf_row(self) -> None:
        S, F = self.s, self.s.full
        what = "Opens on today's price: change its growth to see it move" if S.found.get(D.FULL if self.full else D.BASIC) else "No growth gives today's price here, so it starts at a round 10%"
        nil = "Nothing left for shareholders at these inputs"
        if self.full:
            t = F["tables"]
            self.add("DCF on book value (full)" if self.lender else "DCF, free cash flow (full)", D.FULL, (X.ref(t + 1 + 3, 5, True), F["share"], X.ref(t + 1 + 1, 5, True)), what=what, nil=nil)
        else:
            B = S.basic
            r_, _, c_ = B["mid"].strip("$").rpartition("$")
            self.add("DCF on book value (basic)" if self.lender else "DCF, free cash flow (basic)", D.BASIC, (f"${r_}${int(c_) + 1}", B["share"], f"${r_}${int(c_) - 1}"), what=what,
                     nil="Type its yearly sales, market value and price there" if not self.lender else "Type its book value, market value and price there")

    # ---------- Peers ----------
    def multiple_rows(self) -> list[tuple]:
        """The multiples a price a share is worked from: (id, name, its own figure behind it, whether net debt comes off, the words of that figure)."""
        P = self.P
        rows = [("pe", "P/E", P.get("profit"), False, "Net profit")]
        if not self.lender:
            rows += [("ev_ebitda", "EV/EBITDA", P.get("mebitda") or P.get("ebitda"), True, "EBITDA"), ("ev_sales", "EV/sales", P.get("sales"), True, "Sales")]
        return rows + [("pb", "P/B", P.get("mbook") or P.get("book"), False, self.book_words())]

    def book_words(self) -> str:
        """The book value the P/B methods stand on, with its date where it is known."""
        return "Book value" + (f" of {self.b.pb_of}" if self.b.pb_of else f" of {self.m.newest.at}" if self.pos(self.s.market.get("book_now")) else "")

    @staticmethod
    def mid(words: str) -> str:
        """A figure's name inside a sentence."""
        return words if words.startswith("EBITDA") else words[:1].lower() + words[1:]

    def at_multiple(self, base: str, mult: str, ev: bool) -> str:
        """A price a share from a multiple: over the shares, net debt taken off first where the multiple is of the whole business."""
        P = self.P
        eq = f"{base}*{mult}" + (f"-{P['nd']}" if ev else "")
        return when(num(base, mult, P["n"], P["nd"] if ev else None), f'IF(AND({base}>0,{eq}>0),({eq})/{P["n"]},"n.m.")', '"–"')

    def peers(self) -> None:
        S, P, m = self.s, self.P, self.m
        fv = lambda p, k: (lambda x: x if x is not None and x.usable() else None)(p.figures.get(k))  # noqa: E731
        members = [p for p in m.peers.members if any(fv(p, k) for k in ("pe", "pb", "ev_ebitda"))]
        apply_ = [r for r in self.multiple_rows() if self.ok(r[2])]
        self.quart: dict[str, tuple[str, str, str]] = {}
        dead = "Fewer than three peers have stored figures"
        if not apply_ or (not members and not self.full):
            for _k, name, _b, _e, _w in self.multiple_rows():
                self.methods.append(Method(f"Peers' {name}", PEERS, dead=dead if not members else "Its own figures aren't stored yet"))
            return
        cols = [("cap", "Market value", MONEY)]
        if self.lender:
            cols += [("rev", "Revenue", MONEY), ("pe", "P/E", TIMES), ("pb", "P/B", TIMES), ("g", "Sales growth a year, 3 years", PCT), ("net_margin", "Net margin", PCT), ("roe", "ROE", PCT)]
        else:
            cols += [("ev", "EV: with net debt", MONEY), ("rev", "Sales", MONEY), ("pe", "P/E", TIMES), ("ev_ebitda", "EV/EBITDA", TIMES), ("ev_sales", "EV/sales", TIMES), ("pb", "P/B", TIMES),
                     ("g", "Sales growth a year, 3 years", PCT), ("ebitda_margin", "EBITDA margin", PCT), ("net_margin", "Net margin", PCT), ("roe", "ROE", PCT)]
        last = max(1 + len(cols), 10)
        sh = self.frame(PEERS, "7030A0", "its peers' multiples (trading comparables)",
                        "What other listed companies of its kind trade at, and what those multiples give on this company's own figures. Analysts use it to see how a share stands beside its peers. "
                        "To leave a peer out, clear its multiples.", last, 38, 12.5)
        row = S.sec(sh, 5, "The peers, from their stored pages", 1, last)
        col = {k: 2 + j for j, (k, _t, _f) in enumerate(cols)}
        sh.set(row, 1, "Company", S_HEAD_L)
        for c in range(2, last + 1):
            sh.set(row, c, cols[c - 2][1] if c - 2 < len(cols) else None, S_HEAD.but(align="right", size=10))
        sh.heights[row] = 42
        row += 1
        a, unit = row, (self.unit or "")
        for p in members:
            sh.set(row, 1, public_text(p.name or p.symbol), S_LABEL)
            put = lambda k, v, f=None, row=row: sh.set(row, col[k], v, X.Style(fmt=cols[col[k] - 2][2]), formula=f)  # noqa: E731
            here = lambda k, row=row: X.ref(row, col[k])  # noqa: E731
            money = {k: x for k, x in (("cap", fv(p, "cap")), ("rev", fv(p, "revenue"))) if x is not None and (not x.unit or x.unit == unit)}
            for k, x in money.items():
                put(k, x.value)
            for k, key, scale in (("pe", "pe", 1), ("pb", "pb", 1), ("ev_ebitda", "ev_ebitda", 1), ("g", "sales_cagr_3y", 100), ("ebitda_margin", "ebitda_margin", 100), ("net_margin", "net_margin", 100),
                                  ("roe", "roe", 100)):
                x = fv(p, key)
                if k in col and x is not None:
                    put(k, x.value / scale)
            if not self.lender and fv(p, "ev_ebitda") and fv(p, "ebitda_margin"):
                put("ev_sales", None, when(num(here("ev_ebitda"), here("ebitda_margin")), f"{here('ev_ebitda')}*{here('ebitda_margin')}", '"–"'))
                if "rev" in money:
                    put("ev", None, when(num(here("ev_sales"), here("rev")), f"{here('ev_sales')}*{here('rev')}", '"–"'))
            for k, x in p.figures.items():
                if x.usable():
                    self.b.source(PEERS, public_text(p.name or p.symbol), x.period.label, x, x.unit, dict(PEER_COLS).get(k, ""))
            row += 1
        z = row - 1
        if members:
            for q, label in ((1, "Low quartile: a quarter are below"), (2, "The middle one (median)"), (3, "High quartile: a quarter are above")):
                sh.set(row, 1, label, S_LABEL_B.but(border="top" if q == 1 else None, fill=S_OUT.fill if q == 2 else None))
                for c in range(2, last + 1):
                    k = cols[c - 2][0] if c - 2 < len(cols) else None
                    r_ = f"{X.ref(a, c, True)}:{X.ref(z, c, True)}"
                    f = None if k in (None, "cap", "ev", "rev") else f'IF(COUNT({r_})>={MIN_PEERS},QUARTILE({r_},{q}),"–")'
                    sh.set(row, c, None, X.Style(fmt=cols[c - 2][2] if k else None, bold=True, align="right", border="top" if q == 1 else None, fill=S_OUT.fill if q == 2 else None), formula=f)
                row += 1
            for k in ("pe", "ev_ebitda", "ev_sales", "pb"):
                if k in col and self.ok(S.there(PEERS, X.ref(row - 2, col[k], True))):
                    self.quart[k] = tuple(X.ref(row - 3 + q, col[k], True) for q in range(3))
        sh.set(row, 1, f"{self.b.h.name}, today", S_LABEL_B)
        mk = S.market
        own = {"cap": P["cap"], "ev": f"{P['cap']}+{P['nd']}" if "nd" in P else None, "rev": P.get("sales"), "pe": mk.get("pe"), "ev_ebitda": mk.get("ev_ebitda"), "pb": mk.get("pb"), "roe": P.get("roe"),
               "ev_sales": f"({P['cap']}+{P['nd']})/{P['sales']}" if "nd" in P and self.pos(P.get("sales")) else None, "g": (self.b.at_growth.get(("sales", 3)) or (None,))[0]}
        for k in ("ebitda_margin", "net_margin"):
            own[k] = S.a("rt", k) if self.full else None
        # a multiple that isn't stored is worked out from the figures the models start from
        if not self.ok(own["pe"]) and self.pos(P.get("profit")):
            own["pe"] = f"{P['cap']}/{P['profit']}"
        if not self.ok(own["ev_ebitda"]) and "nd" in P and self.pos(P.get("ebitda")):
            own["ev_ebitda"] = f"({P['cap']}+{P['nd']})/{P['ebitda']}"
        for k, _t, f_ in cols:
            src = own.get(k)
            sh.set(row, col[k], "–", X.Style(bold=True, align="right"))
            if src and (self.ok(src) if "!" in src and not any(x in src for x in "+/") else S.priced):
                parts = [P["cap"], *([P["nd"]] if k != "pe" else [])] if "+" in src or "/" in src else [src]
                sh.set(row, col[k], None, X.Style(fmt=f_, bold=True, align="right"), formula=when(num(*parts), src, '"–"'))
        row += 1
        if not members:
            names = ", ".join(public_text(p.name or p.symbol) for p in m.peers.members[:8])
            row = S.words(sh, row, 1, last, (f"Its peers here are {names}: none has stored multiples just now." if names else "No peers are stored for it yet.")
                          + " The table of past deals below still works.", style=S_FOOT)
        if self.quart:
            row = S.sec(sh, row + 1, "What the peers' multiples give on its own figures", 1, last)
            heads = ["Multiple", "Its own figure", "Low", "Middle", "High", "Less net debt", f"A share ({self.px}), at the low", f"A share ({self.px}), at the middle", f"A share ({self.px}), at the high"]
            for c in range(1, last + 1):
                sh.set(row, c, heads[c - 1] if c <= len(heads) else None, S_HEAD_L if c == 1 else S_HEAD.but(align="right", size=10))
            sh.heights[row] = 30
            row += 1
            for k, name, base, ev, words in apply_:
                if k not in self.quart:
                    continue
                sh.set(row, 1, f"{name}, on its {self.mid(words)}", S_LABEL_B)
                sh.set(row, 2, None, X.Style(fmt=MONEY), formula=when(num(base), base, '"–"'))
                for j in range(3):
                    sh.set(row, 3 + j, None, X.Style(fmt=TIMES), formula=self.quart[k][j])
                sh.set(row, 6, None if ev else "–", X.Style(fmt=MONEY, align="right"), formula=when(num(P["nd"]), P["nd"], '"–"') if ev else None)
                for j in range(3):
                    sh.set(row, 7 + j, None, S_OUT.but(fmt=PRICE, align="right", border=None), formula=self.at_multiple(X.ref(row, 2, True), X.ref(row, 3 + j, True), ev))
                self.put(PEERS, **{k: X.ref(row, 8, True)})
                loss = k in ("pe",)
                self.add(f"Peers' {name}", PEERS, tuple(X.ref(row, 7 + j, True) for j in range(3)), on=k != "ev_sales" or not self.earns(), what=f"Its {self.mid(words)} at the peers' multiples",
                         off="Used for a company with no profit yet" if k == "ev_sales" else "Switched off", nil=("Its profit is nil or below" if loss else f"Its {self.mid(words)}{' less net debt' if ev else ''} comes to nil or below"))
                row += 1
        have = {x.label for x in self.methods}
        for k, name, base, _e, _w in self.multiple_rows():
            if f"Peers' {name}" not in have:
                self.methods.append(Method(f"Peers' {name}", PEERS, dead=dead if k not in self.quart else "Its own figure isn't stored"))
        row = self.deals(sh, row + 1, last)
        self.notes(sh, row + 1, [
            "P/E and P/B only: a lender's borrowings are its raw material, so EV says nothing here." if self.lender else "EV is what the whole business costs: market value plus borrowings less cash. A peer's is worked back from its EV/EBITDA, sales and EBITDA margin.",
            f"A quartile needs {MIN_PEERS} peers with the figure. Multiples of a company with no profit are not stored, so they are not counted.",
            "Peers differ in growth, returns and debt: the columns on the right show how much."], last)

    def earns(self) -> bool:
        return self.pos(self.P.get("profit"))

    def deals(self, sh: X.Sheet, row: int, last: int) -> int:
        """Past deals (precedent transactions): none is stored, so the table waits for the reader's own."""
        S, P = self.s, self.P
        row = S.sec(sh, row, "Past deals (precedent transactions): yours to type", 1, last)
        row = S.words(sh, row, 1, last, "StratLab holds no figures of company takeovers, so none is shown. If you know what was paid for companies like this one, type them here: the football field picks them up.", style=S_FOOT)
        heads = ["The company bought", "Year", "Paid for all its shares", "Its net profit", "Its book value", "P/E the deal paid", "P/B the deal paid"] if self.lender else \
            ["The company bought", "Year", "Paid, with its net debt", "Its sales", "Its EBITDA", "EV/sales the deal paid", "EV/EBITDA the deal paid"]
        for c in range(1, last + 1):
            sh.set(row, c, heads[c - 1] if c <= len(heads) else None, S_HEAD_L if c == 1 else S_HEAD.but(align="right", size=10))
        sh.heights[row] = 30
        a = row + 1
        for r in range(a, a + DEALS):
            sh.set(r, 1, None, S_YOURS.but(align="left"))
            for c, f_ in ((2, "0"), (3, MONEY), (4, MONEY), (5, MONEY)):
                sh.set(r, c, None, S_YOURS.but(fmt=f_))
            for c, of in ((6, 4), (7, 5)):
                sh.set(r, c, None, X.Style(fmt=TIMES, align="right"), formula=when(num(X.ref(r, 3), X.ref(r, of)), f'IF({X.ref(r, of)}>0,{X.ref(r, 3)}/{X.ref(r, of)},"n.m.")', '"–"'))
        z = a + DEALS - 1
        r_ = f"$G${a}:$G${z}"
        base, ev = (P.get("mbook") or P.get("book"), False) if self.lender else (P.get("mebitda") or P.get("ebitda"), True)
        cells = []
        for q, (label, fn) in enumerate((("Lowest deal", "MIN"), ("Middle deal", "MEDIAN"), ("Highest deal", "MAX"))):
            r = z + 1 + q
            sh.set(r, 1, f"{label}, a share ({self.px})", S_LABEL_B)
            for c in range(2, 6):
                sh.set(r, c, None, X.PLAIN)
            sh.set(r, 7, None, X.Style(fmt=TIMES, align="right", bold=True), formula=f'IF(COUNT({r_})>0,{fn}({r_}),"–")')
            sh.set(r, 8, None, S_OUT.but(fmt=PRICE, align="right", border=None), formula=self.at_multiple(base, X.ref(r, 7, True), ev) if self.ok(base) else None, )
            if not self.ok(base):
                sh.cells[(r, 8)].value = "–"
            cells.append(X.ref(r, 8, True))
        self.put(PEERS, deals=f"A{a}:G{z}")
        self.add("Past deals", PEERS, tuple(cells), what="Its own figures at the multiples you typed", nil="No deals typed yet: StratLab holds none")
        return z + 4

    # ---------- Own multiples ----------
    def own(self) -> None:
        S, P, mk = self.s, self.P, self.s.market
        rows = [r for r in self.multiple_rows() if r[0] != "ev_sales" and self.ok(mk.get(f"{r[0]}_median")) and self.pos(r[2])]
        named = [r for r in self.multiple_rows() if r[0] != "ev_sales"]
        why = "Fewer than 36 month ends of it are stored"
        for k, name, *_r in named:
            if k not in {r[0] for r in rows}:
                self.methods.append(Method(f"Its own past {name}", OWN, dead=("Its price and its accounts are in two currencies" if S.mixed else "Its profit is nil or below, or none is stored" if k == "pe" and not self.earns() else "Its own figure isn't stored" if not self.pos(_r[0])
                                                                              else why)))
        if not rows and not self.full:
            self.methods.append(Method("Multiples its return can justify", OWN, dead="No yearly figures are stored yet"))
            return
        last = 9
        sh = self.frame(OWN, "7030A0", "its own multiples, past and justified",
                        "First: today's figures at the multiples it traded at in the past. Second: the multiple a company with its return, growth and cost of equity can justify, by arithmetic. "
                        "Both suit a steady company more than one that has changed.", last, 40, 13)
        row = S.sec(sh, 5, "Today's figures at its own past multiples", 1, last)
        heads = ["Multiple", "Its own figure", "Today", "Low tenth", "Median", "High tenth", f"Low, a share ({self.px})", "Median, a share", "High, a share"]
        if rows:
            for c, t in enumerate(heads, 1):
                sh.set(row, c, t, S_HEAD_L if c == 1 else S_HEAD.but(align="right", size=10))
            sh.heights[row] = 30
            row += 1
        shown = [*rows]
        if P.get("div") and self.pos(mk.get("div_yield")) and self.ok(mk.get("div_yield_median")) and self.pos(mk.get("div_yield_low")):
            shown.append(("div_yield", "Dividend yield", P["div"], False, "Dividends"))
        for k, name, base, ev, words in shown:
            sh.set(row, 1, f"{name}, on its {self.mid(words)}", S_LABEL_B)
            sh.set(row, 2, None, X.Style(fmt=MONEY), formula=when(num(base), base, '"–"'))
            f_ = PCT if k == "div_yield" else TIMES
            sh.set(row, 3, None if self.ok(mk.get(k)) else "–", X.Style(fmt=f_, bold=True, align="right"), formula=mk[k] if self.ok(mk.get(k)) else None)
            for j, part in enumerate(("low", "median", "high")):
                sh.set(row, 4 + j, None, X.Style(fmt=f_), formula=mk[f"{k}_{part}"])
            for j in range(3):
                x = X.ref(row, 4 + (2 - j if k == "div_yield" else j), True)
                f = self.at_multiple(X.ref(row, 2, True), x, ev) if k != "div_yield" else when(num(X.ref(row, 2), x, P["n"]), f'IF({x}>0,{X.ref(row, 2)}/{x}/{P["n"]},"n.m.")', '"–"')
                sh.set(row, 7 + j, None, S_OUT.but(fmt=PRICE, align="right", border=None), formula=f)
            if k != "div_yield":
                self.add(f"Its own past {name}", OWN, tuple(X.ref(row, 7 + j, True) for j in range(3)), what=f"Today's {self.mid(words)} at its past multiples",
                         nil="Its profit is nil or below" if k == "pe" else f"Its {self.mid(words)} comes to nil or below")
                self.put(OWN, **{k: X.ref(row, 8, True)})
            row += 1
        if not rows and not shown:
            row = S.words(sh, row, 1, last, "Fewer than 36 month ends of its multiples are stored, so there is no past range to use yet.", style=S_FOOT)
        items = ["Low tenth and high tenth: a tenth of its past month ends were below the one, and a tenth above the other. A share at today's multiple comes to about today's price, as multiples are rounded."] if rows else []
        if len(shown) > len(rows):
            items.append("A high dividend yield goes with a low price, so that row runs the other way: its low share price is at the high tenth.")
        if self.full:
            row = self.justified(sh, row + 1, last)
            items += ["P/B a return can justify: (ROE less growth) over (cost of equity less growth). P/E: the part of profit it can pay out while growing, times one plus growth, over the same. "
                      "Both take one steady growth for good, so a fast grower comes out low.",
                      f"PEG: the P/E over the growth in profit a year{', ' + self.peg_span if self.peg_span else ''}, in per cent. It says how many times its growth a share trades at, and nothing about risk or returns."]
        else:
            self.methods.append(Method("Multiples its return can justify", OWN, dead="No yearly figures are stored yet"))
        self.notes(sh, row + 1, items, last)

    def justified(self, sh: X.Sheet, row: int, last: int) -> int:
        S, P = self.s, self.P
        S.sec(sh, row, "The multiples its own return can justify", 1, 4)
        S.sec(sh, row, "What that comes to", 6, last)
        q = row + 1
        put = lambda i, label, fmt, note, f: S.put_input(sh, q + i, label, fmt, note, None, f, note_to=4)  # noqa: E731
        roe = put(0, "Return on equity (ROE)", PCT, "From Model inputs", P["roe"])
        g = put(1, "Growth for good", PCT, "From the DCF sheets", P["tg"])
        r = put(2, "Cost of equity", PCT, "From the DCF sheets", P["coe"])
        keep = put(3, "Of profit, free to pay out", PCT, "1 less growth over ROE", f"IF({roe}>0,MAX(0,1-{g}/{roe}),0)")
        good = f"AND({r}>{g},{roe}>{g})"
        A = lambda i, *a, **k: S.pair(sh, q + i, 6, last, *a, **k)  # noqa: E731
        pb = A(0, "P/B it can justify", formula=f'IF({good},({roe}-{g})/({r}-{g}),"n.m.")', style=S_OUT.but(fmt=TIMES, align="right"), bold=True)
        pe = A(1, "P/E it can justify", formula=f'IF({good},{keep}*(1+{g})/({r}-{g}),"n.m.")', style=S_OUT.but(fmt=TIMES, align="right"), bold=True)
        mk = S.market
        A(2, "P/B and P/E today", formula=when(num(mk.get("pb"), mk.get("pe")), f'ROUND({mk["pb"]},2)&"x and "&ROUND({mk["pe"]},1)&"x"') if self.ok(mk.get("pb")) and self.ok(mk.get("pe")) else None,
          value=None if self.ok(mk.get("pb")) and self.ok(mk.get("pe")) else "Not both stored", style=X.Style(align="right"))
        gr = next((x for y in (5, 3) if (x := self.b.at_growth.get(("profit", y))) and self.ok(x[0])), None)
        if gr and self.pos(mk.get("pe")):
            peg = A(3, "PEG: P/E over its profit growth", formula=when(num(mk["pe"], gr[0]), f'IF({gr[0]}>0,{mk["pe"]}/({gr[0]}*100),"n.m.")'), style=X.Style(fmt=TIMES, align="right"))
            self.put(OWN, peg=peg)
            self.peg_span = gr[1]
        else:
            A(3, "PEG: P/E over its profit growth", "n.m.", style=X.Style(align="right"))
        t = q + 5
        for c, w in enumerate(("Cost of equity", f"On its {self.mid(self.book_words())}, a share ({self.px})", f"On its profit, a share ({self.px})"), 1):
            sh.set(t, c, w, S_HEAD_L if c == 1 else S_HEAD.but(align="right", size=10))
        sh.heights[t] = 42
        B, E = P.get("mbook") or P["book"], P["profit"]
        for i, d in enumerate((0.01, 0, -0.01)):
            rr = f"$A{t + 1 + i}"
            sh.set(t + 1 + i, 1, None, X.Style(fmt="0.0%", bold=True, align="right"), formula=signed(r, d))
            for c, base, mult in ((2, B, f"({roe}-{g})/({rr}-{g})"), (3, E, f"{keep}*(1+{g})/({rr}-{g})")):
                sh.set(t + 1 + i, c, None, X.Style(fmt=PRICE, align="right", bold=not d, fill=S_OUT.fill if not d else None),
                       formula=when(num(base, P["n"]), f'IF(AND({rr}>{g},{roe}>{g},{base}>0),{base}*{mult}/{P["n"]},"n.m.")', '"–"'))
        cells = []
        for i, (label, fn) in enumerate((("Low: the lower of the two, a point above", "MIN"), ("Middle: their average", "AVERAGE"), ("High: the higher, a point below", "MAX"))):
            r_ = f"$B${t + 1 + i}:$C${t + 1 + i}"
            cells.append(S.pair(sh, t + 1 + i, 5, 9, label, formula=f'IF(COUNT({r_})>0,{fn}({r_}),"–")', style=S_OUT.but(fmt=PRICE, align="right")))
        self.put(OWN, jpb=pb, jpe=pe, justified=cells[1])
        self.add("Multiples its return can justify", OWN, tuple(cells), what="The P/B and P/E its ROE and growth support by arithmetic", nil="Its return on equity is below the growth for good")
        return t + 4

    # ---------- ten years and after: three models laid out alike ----------
    def in_rows(self, sh: X.Sheet, rows: list[tuple]) -> dict[str, str]:
        """The yellow cells at the left: (key, label, format, note, formula, value)."""
        self.s.sec(sh, 5, "Your inputs", 1, 5)
        out = {}
        for i, (k, label, fmt, note, formula, value) in enumerate(rows):
            if isinstance(value, tuple):                     # a choice
                out[k] = self.s.put_input(sh, 6 + i, label, "General", note, value[0])
                sh.cells[(6 + i, 2)].style = D.CENTER
                sh.pick.append((X.ref(6 + i, 2), list(value)))
            else:
                out[k] = self.s.put_input(sh, 6 + i, label, fmt, note, value, formula)
        self.at[sh.name].update(out)
        return out

    def filed_rows(self, sh: X.Sheet, row: int, rows: list[tuple], last: int = N + 1) -> int:
        """What it filed, up to five years: (label, format, look, make(position of the year) -> a formula or None)."""
        S = self.s
        S.sec(sh, row, "What it filed", 1, last)
        sh.set(row + 1, 1, "Year to", S_HEAD_L)
        for c in range(2, last + 1):
            k = c - 2
            sh.set(row + 1, c, self.b.years[S.hist[k]] if k < len(S.hist) else None, S_HEAD.but(align="right"))
        q = row + 2
        for label, fmt, look, make in rows:
            cells = {2 + k: f for k, i in enumerate(S.hist) if (f := make(i)) is not None}
            if not cells:
                continue
            sh.set(q, 1, label, look)
            for c, f in cells.items():
                sh.set(q, c, None, X.Style(fmt=fmt, bold=look.bold, italic=look.italic, color=look.color if look is S_SHARE else None, size=look.size), formula=f)
            q += 1
        return q

    def fcfe(self) -> None:
        name, label = FCFE, "Cash to shareholders (FCFE)"
        if self.lender:
            self.methods.append(Method(label, name, dead="A lender's cash moves with its loans and deposits"))
            return
        if not self.full:
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet"))
            return
        S, P = self.s, self.P
        sh = self.frame(name, "548235", "cash to shareholders (FCFE)",
                        "The cash left for shareholders after interest and borrowings are dealt with, for ten years and after, worth today at the cost of equity. It is the DCF seen from the "
                        "shareholders' side. Used when borrowings are steady; it swings where they are heavy.")
        home = S.region == "IN"                              # in India interest is paid out of financing cash flow; in the US it is taken off in operating cash flow
        I = self.in_rows(sh, [  # noqa: E741
            ("s0", "Sales to start from", MONEY, "From Model inputs", D.link(P["sales"]), None),
            ("m", "Free cash flow, share of sales", PCT, f"As on the sheet {D.BASIC}", S.there(D.BASIC, S.basic["m"]), None),
            ("g1", "Sales growth a year, years 1 to 5", PCT, "From Model inputs", P["g1"], None), ("g2", "Sales growth a year, years 6 to 10", PCT, "From Model inputs", P["g2"], None),
            ("r", "Cost of equity (discount rate)", PCT, "From the DCF sheets", P["coe"], None), ("tg", "Growth for good after year ten", PCT, "From the DCF sheets", P["tg"], None),
            ("debt", "Borrowings", MONEY, "From Model inputs", D.link(P["debt"]), None),
            ("i", "Interest on them, after tax", PCT, "Cost of borrowing less its tax" if home else "Nil: already taken off as filed", f"{P['kd']}*(1-{P['tax']})" if home else None, None if home else 0),
            ("grow", "New borrowing grows with sales", "", "No: borrowings stay as they are", None, (NO, YES)), ("cash", "Cash it holds", MONEY, "From Model inputs", D.link(P["cash"]), None)])
        A = lambda k, c: X.ref(self._rows[k], c)  # noqa: E731
        opening = lambda c, p: I["debt"] if p is None else A("d", p)  # noqa: E731
        T = self.years_across(sh, 18, "The next ten years", [
            ("g", "Sales growth", PCT, lambda c, p, t: I["g1"] if t <= 5 else I["g2"], S_LABEL),
            ("s", "Sales", MONEY, lambda c, p, t: when(num(I["s0"] if p is None else A("s", p)), f"{I['s0'] if p is None else A('s', p)}*(1+{A('g', c)})"), S_LABEL),
            ("f", "Free cash flow", MONEY, lambda c, p, t: when(num(A("s", c)), f"{A('s', c)}*{I['m']}"), S_LABEL),
            ("x", "Less interest after tax", MONEY, lambda c, p, t: when(num(opening(c, p)), f"{opening(c, p)}*{I['i']}", "0"), S_LABEL),
            ("n", "Plus new borrowing", MONEY, lambda c, p, t: when(num(A("d", c), opening(c, p)), f"{A('d', c)}-{opening(c, p)}", "0"), S_LABEL),
            ("d", "Borrowings at the year's end", MONEY, lambda c, p, t: when(num(opening(c, p)), f'{opening(c, p)}*IF({I["grow"]}="{YES}",1+{A("g", c)},1)', "0"), S_LABEL),
            ("e", "Cash to shareholders", MONEY, lambda c, p, t: when(num(A("f", c)), f"{A('f', c)}-{A('x', c)}+{A('n', c)}"), S_LABEL_B),
            ("pv", "That, worth today", MONEY, lambda c, p, t: when(num(A("e", c)), f"{A('e', c)}/(1+{I['r']})^{t}"), S_TOTAL)])
        z = N + 1
        s10, d10 = X.ref(T["s"], z, True), X.ref(T["d"], z, True)
        after = lambda rr, tt: f"({s10}*(1+{tt})*{I['m']}-{d10}*{I['i']}+IF({I['grow']}=\"{YES}\",{d10}*{tt},0))/({rr}-{tt})/(1+{rr})^{N}"  # noqa: E731
        S.sec(sh, 5, "What it comes to", 7, z)
        V = lambda i, *a, **k: S.pair(sh, 6 + i, 7, z, *a, **k)  # noqa: E731
        pv = V(0, "Ten years of it, worth today", formula=when(num(I["s0"]), f"SUM({self.rng(T['pv'])})"), style=X.Style(fmt=MONEY))
        tv = V(1, "The years after them, worth today", formula=when(num(I["s0"]), f'IF({I["r"]}>{I["tg"]},{after(I["r"], I["tg"])},"n.m.")'), style=X.Style(fmt=MONEY))
        ca = V(2, "Plus the cash it holds", formula=when(num(I["cash"]), I["cash"], "0"), style=X.Style(fmt=MONEY))
        self.foot(sh, 9, 7, z, when(num(pv, tv), f"{pv}+{tv}+{ca}"))
        year_n = lambda rr: f"SUMPRODUCT({self.rng(T['e'])}/(1+{rr})^{S.there(D.WORK, '$C$5:$L$5')})"  # noqa: E731
        trio = self.table(sh, 29, f"A share ({self.px}) around your inputs", "Cost of equity down, growth for good across", I["r"], RATE_STEPS, I["tg"], FOREVER_STEPS,
                          lambda rr, tt: f"{year_n(rr)}+{after(rr, tt)}+{ca}")
        a = S.a
        own = lambda i: self.has(a("cf", "fcf", i))  # noqa: E731

        def debt_move(i: int) -> str | None:
            now, before = a("bs", "borrowings", i), a("bs", "borrowings", i - 1) if (i - 1) in S.run else None
            return when(num(now, before), f"{now}-{before}") if self.ok(now) and self.ok(before) else None
        q = self.filed_rows(sh, 37, [
            ("Free cash flow", MONEY, S_LABEL, own), ("Interest paid, after tax at the rate it paid", MONEY, S_LABEL, lambda i: when(num(a("pl", "interest", i)), f"{a('pl', 'interest', i)}*(1-{P['tax']})")
                                                      if home and self.ok(a("pl", "interest", i)) else None),
            ("Change in borrowings", MONEY, S_LABEL, debt_move)])
        self.notes(sh, q + 1, [
            "Free cash flow is cash from operations less capital spending. " + ("In India's accounts interest is paid out of financing cash flow, so it is taken off here." if home else
                                                                                 "In US accounts interest is already taken off in cash from operations, so it is not taken off again."),
            "The free cash flow after capital spending may already count lease rent as borrowings repaid: a company with large leases comes out high here." if home else "",
            "0.00 in the table means nothing is left for shareholders at those rates. The football field reads a point more and a point less on the cost of equity."])
        self.add(label, name, trio, on=S.margin_filed, what="Cash after interest, ten years and after",
                 off="Off at the start: a round 5% stands in, as its free cash flow " + ("was below nil" if S.margin_below else "isn't stored"), nil="Nothing left for shareholders at these inputs")

    def has(self, ref: str | None) -> str | None:
        return D.link(ref) if self.ok(ref) else None

    def ddm(self) -> None:
        name, label = DDM, "Dividend discount"
        if not self.full:
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet"))
            return
        if not self.payer:
            self.methods.append(Method(label, name, dead="It pays no dividend, or none is stored"))
            return
        S, P = self.s, self.P
        sh = self.frame(name, "548235", "dividend discount, in two stages",
                        "What the dividends alone are worth today: ten years growing at one rate, then for good at another. Used for steady payers such as utilities, banks and consumer companies. "
                        "A company that keeps most of its profit to grow comes out low, by design.")
        I = self.in_rows(sh, [  # noqa: E741
            ("d0", "Dividends a year, today", MONEY, "From Model inputs", D.link(P["div"]), None),
            ("g", "Dividend growth a year, years 1 to 10", PCT, "ROE times the profit it keeps, to 15%", P["sg"], None),
            ("r", "Cost of equity (discount rate)", PCT, "From the DCF sheets", P["coe"], None), ("tg", "Growth for good after year ten", PCT, "From the DCF sheets", P["tg"], None)])
        A = lambda k, c: X.ref(self._rows[k], c)  # noqa: E731
        T = self.years_across(sh, 13, "The next ten years", [
            ("d", "Dividends", MONEY, lambda c, p, t: when(num(I["d0"] if p is None else A("d", p)), f"{I['d0'] if p is None else A('d', p)}*(1+{I['g']})"), S_LABEL_B),
            ("df", "Discount factor", FACTOR, lambda c, p, t: f"1/(1+{I['r']})^{t}", S_LABEL),
            ("pv", "Dividends, worth today", MONEY, lambda c, p, t: when(num(A("d", c)), f"{A('d', c)}*{A('df', c)}"), S_TOTAL)])
        z = N + 1
        d10 = X.ref(T["d"], z, True)
        after = lambda rr, tt: f"{d10}*(1+{tt})/({rr}-{tt})/(1+{rr})^{N}"  # noqa: E731
        S.sec(sh, 5, "What it comes to", 7, z)
        V = lambda i, *a, **k: S.pair(sh, 6 + i, 7, z, *a, **k)  # noqa: E731
        pv = V(0, "Ten years of dividends, worth today", formula=when(num(I["d0"]), f"SUM({self.rng(T['pv'])})"), style=X.Style(fmt=MONEY))
        tv = V(1, "The years after them, worth today", formula=when(num(I["d0"]), f'IF({I["r"]}>{I["tg"]},{after(I["r"], I["tg"])},"n.m.")'), style=X.Style(fmt=MONEY))
        self.foot(sh, 8, 7, z, when(num(pv, tv), f"{pv}+{tv}"))
        trio = self.table(sh, 20, f"A share ({self.px}) around your inputs", "Cost of equity down, growth for good across", I["r"], RATE_STEPS, I["tg"], FOREVER_STEPS,
                          lambda rr, tt: f"SUMPRODUCT({self.rng(T['d'])}/(1+{rr})^{S.there(D.WORK, '$C$5:$L$5')})+{after(rr, tt)}")
        a = S.a
        paid = lambda i: when(num(a("pl", "dividend_payout", i), a("pl", "profit", i)), f"{a('pl', 'dividend_payout', i)}*{a('pl', 'profit', i)}") \
            if self.ok(a("pl", "dividend_payout", i)) and self.ok(a("pl", "profit", i)) else None  # noqa: E731
        q = 28
        if any(paid(i) for i in S.hist):
            q = self.filed_rows(sh, 28, [("Net profit", MONEY, S_LABEL, lambda i: self.has(a("pl", "profit", i))), ("Of it, paid as dividends", PCT, S_SHARE, lambda i: self.has(a("pl", "dividend_payout", i))),
                                         ("Dividends", MONEY, S_LABEL_B, paid)]) + 1
        pay = S.val(P["pay"]) or 0
        self.notes(sh, q, ["Growth starts at what the company can pay for itself: its return on equity times the part of profit it keeps, held to 15%.",
                           "Buybacks are not counted: a company that returns cash that way comes out low.",
                           "The football field reads a point more and a point less on the cost of equity."])
        self.add(label, name, trio, on=pay >= 0.25, what="Its dividends alone, ten years and after", off="Off at the start: it pays out under a quarter of its profit",
                 nil="Nothing at these inputs: the growth for good is too near the rate")

    def ri(self) -> None:
        name, label = RI, "Residual income (book plus excess)"
        if self.lender:
            self.methods.append(Method(label, D.FULL, dead="Its two DCF sheets are this method already"))
            return
        if not self.full or not self.pos(self.P["book"]):
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet" if not self.full else "Its book value is nil, below nil or not stored"))
            return
        S, P = self.s, self.P
        sh = self.frame(name, "548235", "residual income: book value plus what it earns above its cost",
                        "Starts from what the books hold and adds each year's profit above the return shareholders ask. Used for banks, and where cash flow is lumpy but book value is sound. "
                        "Its return moves in a straight line to the one you set for good.")
        I = self.in_rows(sh, [  # noqa: E741
            ("b0", "Book value today", MONEY, "From Model inputs", D.link(P["book"]), None),
            ("roe", "Return on equity (ROE), year 1", PCT, "From Model inputs", P["roe"], None),
            ("roet", "Return on equity after year ten", PCT, "The cost of equity: no lasting edge", P["coe"], None),
            ("g", "Book value growth a year, to year 10", PCT, "ROE times the profit it keeps, to 15%", P["sg"], None),
            ("r", "Cost of equity (discount rate)", PCT, "From the DCF sheets", P["coe"], None), ("tg", "Growth for good after year ten", PCT, "From the DCF sheets", P["tg"], None)])
        A = lambda k, c: X.ref(self._rows[k], c)  # noqa: E731
        T = self.years_across(sh, 14, "The next ten years", [
            ("b", "Book value at the year's start", MONEY, lambda c, p, t: D.link(I["b0"]) if p is None else when(num(A("b", p)), f"{A('b', p)}*(1+{I['g']})"), S_LABEL),
            ("q", "Return on equity", PCT, lambda c, p, t: f"{I['roe']}+({I['roet']}-{I['roe']})*{t - 1}/{N}", S_LABEL),
            ("p", "Profit", MONEY, lambda c, p, t: when(num(A("b", c)), f"{A('b', c)}*{A('q', c)}"), S_LABEL),
            ("k", "Kept to grow the book", MONEY, lambda c, p, t: when(num(A("b", c)), f"{A('b', c)}*{I['g']}"), S_LABEL),
            ("e", "Profit above the cost of equity", MONEY, lambda c, p, t: when(num(A("b", c)), f"{A('p', c)}-{A('b', c)}*{I['r']}"), S_LABEL_B),
            ("pv", "That, worth today", MONEY, lambda c, p, t: when(num(A("e", c)), f"{A('e', c)}/(1+{I['r']})^{t}"), S_TOTAL)])
        z = N + 1
        b11 = f"{X.ref(T['b'], z, True)}*(1+{I['g']})"
        S.sec(sh, 5, "What it comes to", 7, z)
        V = lambda i, *a, **k: S.pair(sh, 6 + i, 7, z, *a, **k)  # noqa: E731
        b0 = V(0, "Book value today", formula=when(num(I["b0"]), I["b0"]), style=X.Style(fmt=MONEY))
        pv = V(1, "Ten years above the cost of equity, worth today", formula=when(num(I["b0"]), f"SUM({self.rng(T['pv'])})"), style=X.Style(fmt=MONEY))
        after = lambda rr, e: f"{b11}*({I['roet']}{e}-{rr})/({rr}-{I['tg']})/(1+{rr})^{N}"  # noqa: E731
        tv = V(2, "The years after them, worth today", formula=when(num(I["b0"]), f'IF({I["r"]}>{I["tg"]},{after(I["r"], "")},"n.m.")'), style=X.Style(fmt=MONEY))
        self.foot(sh, 9, 7, z, when(num(b0, pv, tv), f"{b0}+{pv}+{tv}"))
        n_ = S.there(D.WORK, "$C$5:$L$5")

        def equity(rr: str, q: str) -> str:
            e = f"+{q}-{I['roe']}"
            return f"{b0}+SUMPRODUCT({self.rng(T['b'])}*({self.rng(T['q'])}{e}-{rr})/(1+{rr})^{n_})+{after(rr, e)}"
        trio = self.table(sh, 24, f"A share ({self.px}) around your inputs", "Cost of equity down, return on equity across (all years move)", I["r"], RATE_STEPS, I["roe"], D.POINT_STEPS, equity,
                          guard=lambda rr, cc: f"{rr}>{I['tg']}")
        a = S.a
        q = self.filed_rows(sh, 32, [("Book value (net worth)", MONEY, S_LABEL, lambda i: self.has(a("bs", "net_worth", i))), ("Net profit", MONEY, S_LABEL, lambda i: self.has(a("pl", "profit", i))),
                                     ("Return on equity (ROE)", PCT, S_LABEL_B, lambda i: self.has(a("rt", "roe", i)))])
        self.notes(sh, q + 1, ["After year ten the return starts at the cost of equity, so those years add nothing: most companies' extra return wears away. Raise it if you think this one's lasts.",
                               "The football field reads a point more and a point less on the cost of equity."])
        self.add(label, name, trio, what="Book value plus ten years of extra return", nil="Nothing left for shareholders at these inputs")

    # ---------- no growth, and what the books hold ----------
    def assets(self) -> None:
        name = ASSETS
        labels = ("No-growth value (earnings power)", "Asset value (book, marked down)")
        if not self.full or not (self.pos(self.P["sales"]) or self.pos(self.P["book"])):
            for t in labels:
                self.methods.append(Method(t, name, dead="No yearly figures are stored yet"))
            return
        S, P, a = self.s, self.P, self.s.a
        last = N + 1
        sh = self.frame(name, "806000", "no growth, and what its books hold",
                        "Left: what its profit supports if it only ever earns what it earns in a normal year (earnings power value). Right: what its books hold, with and without a mark-down. Both are "
                        "floors to think from: the gap up to today's price is what the market pays for growth.")
        S.sec(sh, 5, "No growth: a normal year, for good", 1, 5)
        In = lambda i, *x, **k: S.put_input(sh, 6 + i, *x, **k)  # noqa: E731
        V = lambda i, *x, **k: S.pair(sh, i, 1, 2, *x, **k)  # noqa: E731
        money, F = X.Style(fmt=MONEY), S.full
        if self.lender:
            b0 = In(0, "Book value", MONEY, "From Model inputs", formula=D.link(P["book"]))
            roe = In(1, "Return on equity in a normal year", PCT, "From Model inputs", formula=P["roe"])
            r = In(2, "Cost of equity", PCT, "From the DCF sheets", formula=P["coe"])
            eq = V(10, "Profit in a normal year", formula=when(num(b0), f"{b0}*{roe}"), style=money)
            worth = lambda rr: f"{eq}/{rr}"  # noqa: E731
            row = 11
        else:
            s0 = In(0, "Sales", MONEY, "From Model inputs", formula=D.link(P["sales"]))
            m = In(1, "Operating margin in a normal year", PCT, "EBITDA margin less depreciation, as filed",
                   formula=f"{S.there(D.FULL, X.ref(F['m_row'], F['P0'], True))}-{S.there(D.FULL, X.ref(F['d_row'], F['P0'], True))}")
            t = In(2, "Tax rate", PCT, "From Model inputs", formula=P["tax"])
            r = In(3, "Discount rate (WACC)", PCT, "From the DCF sheets", formula=P["wacc"])
            nd = In(4, "Borrowings less cash", MONEY, "From Model inputs", formula=P["nd"])
            e = V(12, "Operating profit after tax, a normal year", formula=when(num(s0), f"{s0}*{m}*(1-{t})"), style=money)
            V(13, "The whole business: that over the rate", formula=when(num(e), f"{e}/{r}"), style=money)
            worth = lambda rr: f"{e}/{rr}-{nd}"  # noqa: E731
            eq, row = e, 14
        got = self.foot(sh, row, 1, 2, when(num(eq), worth(r)))
        rest = V(row + 4, "Of today's price, resting on growth", formula=when(num(got, P["close"]), f'IF({P["close"]}>0,1-{got}/{P["close"]},"n.m.")'), style=X.Style(fmt=PCT))
        self.put(name, epv=got, rest=rest)
        base = self.at[name]["eq"]
        q = row + 6
        sh.set(q, 1, "At these rates", S_HEAD_L)
        sh.set(q + 1, 1, f"A share ({self.px})", S_LABEL_B)
        for j, d in enumerate(RATE_STEPS):
            sh.set(q, 2 + j, None, S_HEAD.but(fmt="0.0%", align="right"), formula=signed(r, d))
            sh.set(q + 1, 2 + j, None, X.Style(fmt=PRICE, align="right", bold=not d, fill=S_OUT.fill if not d else None),
                   formula=when(num(base, P["n"]), f"MAX(0,({worth(X.ref(q, 2 + j))})/{P['n']})", '"–"'))
        self.add(labels[0], name, (X.ref(q + 1, 5, True), got, X.ref(q + 1, 3, True)), what="A normal year's profit for good, with no growth", nil="Nothing left for shareholders without growth")
        # what the books hold
        S.sec(sh, 5, "What its books hold", 7, last)
        R = lambda i, *x, **k: S.pair(sh, 6 + i, 7, last, *x, **k)  # noqa: E731
        bv = R(0, "Book value (net worth)", formula=when(num(P["book"]), P["book"]), style=money)
        gw = R(1, "Less goodwill and other intangibles: type them", 0, style=S_YOURS.but(fmt=MONEY))
        tb = R(2, "Tangible book value", formula=when(num(bv), f"{bv}-{gw}"), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        ta, cash = a("bs", "total_assets"), None if self.lender else P["cash"]
        has = self.ok(ta)
        keep = R(3, "Its other assets would fetch, of their book figure", MARK_DOWN["book" if self.lender else "cash"], style=S_YOURS.but(fmt=PCT))
        other = R(4, f"Its other assets, {self.b.years[-1]}" if has else "Its other assets: not in the stored filings", formula=when(num(ta), f"MAX(0,{ta}-{gw}{'-' + cash if cash else ''})") if has else None,
                  value=None if has else "–", style=money)
        low = R(5, "Tangible book with them marked down", formula=when(num(tb), f"{tb}-(1-{keep})*{other}") if has else when(num(tb), tb), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        shares = [("Book value, a share", bv), ("Tangible book value, a share", tb), ("Marked down, a share", low)]
        cells = []
        for i, (t, ref) in enumerate(shares):
            cells.append(R(6 + i, f"{t} ({self.px})", formula=when(num(ref, P["n"]), f"MAX(0,{ref}/{P['n']})"), style=S_OUT.but(fmt=PRICE, align="right", border=None), bold=True, fill=S_OUT.fill))
        i = 9
        if not self.lender:
            nc = R(i, f"Net cash, a share ({self.px}): cash less borrowings", formula=when(num(P["nd"], P["n"]), f"-{P['nd']}/{P['n']}"), style=X.Style(fmt=PRICE))
            self.put(name, netcash=nc)
            i += 1
        R(i, f"Today's price ({self.px})", formula=when(num(P["close"]), P["close"]), style=X.Style(fmt=PRICE))
        self.put(name, book=cells[0], tangible=cells[1], marked=cells[2])
        mid = R(i + 1, "Half way between book and marked down", formula=when(num(cells[0], cells[2]), f"({cells[0]}+{cells[2]})/2"), style=X.Style(fmt=PRICE))
        self.add(labels[1], name, (cells[2], mid, cells[0]), on=self.lender, what="Its book value, and that marked down", off="Off at the start: a floor if it stopped, not a business that runs",
                 nil="Its book value is nil, below nil or not stored")
        self.notes(sh, max(q + 3, 20), [
            "Goodwill (what it paid for companies above their own books) and other intangibles are not in the stored filings, so tangible book equals book until you type them.",
            f"Other assets start at a round {MARK_DOWN['book' if self.lender else 'cash']:.0%} of their book figure" + (": a small loss on its loans and investments." if self.lender else ": a quick sale rarely fetches the full figure.")
            + ("" if has else " Its total assets are not in the stored filings, so no mark-down is taken."),
            "0.00 means those it owes would take all of it first. No growth is a thought test, not a forecast" + (": all its profit is taken as free to pay out." if self.lender else ": capital spending is taken as equal to depreciation.")])

    # ---------- Sum of the parts ----------
    def parts_filed(self) -> tuple[list[tuple], str]:
        """(name, sales, result) of each filed segment, and the period in words: the last four quarters added up, else the latest quarter times four, else the
        latest year's; ([], why) when fewer than two parts have sales."""
        why = "Fewer than two parts with sales are in the stored filings"
        if self.s.mixed:
            return [], "Its price and its accounts are in two currencies"
        filed = self.m.results_filed
        quarters = []
        for q in (filed.segments if filed else []):
            if q.basis != "revenue" or not q.period_end or (q.unit and q.unit != self.unit):
                continue
            got: dict[str, list] = {}
            for s in q.segments:
                if _not_a_part(s.name):
                    continue
                x = got.setdefault(_part_key(s.name), [_part_name(s.name), None, None])
                x[1], x[2] = s.revenue if x[1] is None else x[1], s.ebit if x[2] is None else x[2]
            quarters.append((q.period_end, q.label, _no_totals({k: v for k, v in got.items() if v[1] is not None and v[1] > 0})))
        quarters = sorted(quarters, key=lambda x: x[0])[-4:]
        if quarters and len(quarters[-1][2]) >= 2:
            latest = quarters[-1]
            for _e, _l, g in quarters[:-1]:                  # one part renamed within the year ("Other banking business", "... operations"): the same part
                gone, new = set(latest[2]) - set(g), set(g) - set(latest[2])
                if len(gone) == len(new) == 1:
                    g[gone.pop()] = g.pop(new.pop())
            months = [int(e[:4]) * 12 + int(e[5:7]) for e, _l, _g in quarters]
            whole = len(quarters) == 4 and all(b - a == 3 for a, b in zip(months, months[1:])) and all(set(g) == set(latest[2]) for _e, _l, g in quarters)
            out = []
            for k, (name, rev, res) in latest[2].items():
                if whole:
                    rs = [g[k][2] for _e, _l, g in quarters]
                    out.append((name, sum(g[k][1] for _e, _l, g in quarters), sum(rs) if all(x is not None for x in rs) else None))
                else:
                    out.append((name, rev * 4, None if res is None else res * 4))
            return out, f"the four quarters to {latest[1]}" if whole else f"the quarter to {latest[1]}, times four: a round stand-in for a year"
        for p in reversed(self.m.segments.periods if self.m.segments.state == "ok" else []):
            rows = [(s.name, s.revenue, s.ebit) for s in p.segments if s.revenue and s.revenue > 0 and not _not_a_part(s.name)] if p.unit == self.unit else []
            if len(rows) >= 2:
                return rows, f"the year to {p.label}" if p.label else "its latest report"
            shares = [(s.name, s.share_pct) for s in p.segments if s.share_pct and not _not_a_part(s.name)]
            total = self.s.val(self.P.get("sales"))
            if p.share_of == "revenue" and len(shares) >= 2 and 90 <= sum(x for _n, x in shares) <= 102 and total:
                return [(n, x / 100, None) for n, x in shares], "share"
        return [], why

    def parts(self) -> None:
        name, label = PARTS, "Sum of the parts"
        if not self.full:
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet"))
            return
        got, period = self.parts_filed()
        if not got:
            self.methods.append(Method(label, name, dead=period))
            return
        S, P, L = self.s, self.P, self.lender
        if L and any(x[2] is None for x in got):             # a lender's part is worth its profit: sales alone say nothing
            self.methods.append(Method(label, name, dead="The profit of each part isn't in the stored filings"))
            return
        by_share = period == "share"
        # the multiple each part starts at: the peers' middle one, else today's own, else a round number
        mk = S.market
        pick = lambda k: (S.there(PEERS, self.quart[k][1]), "the peers' middle one") if k in self.quart else (mk[k], "its own today, as no three peers have one stored") if self.pos(mk.get(k)) else (None, "")  # noqa: E731
        main, main_from = pick("pe" if L else "ev_ebitda")
        if main is None and not L and self.pos(P["ebitda"]) and S.priced:
            main, main_from = f"({P['cap']}+{P['nd']})/{P['ebitda']}", "its own today, as no three peers have one stored"
        side, side_from = pick("ev_sales")
        if side is None and self.pos(P["sales"]) and S.priced and not L:
            side, side_from = f"({P['cap']}+{P['nd']})/{P['sales']}", "its own today, as no three peers have one stored"
        if main is None and (L or side is None):
            main, main_from = str(D.ROUND["multiple"]), "a round 10 times, as none is stored"
        last = 9
        sh = self.frame(name, "806000", "sum of the parts",
                        "Each business it reports on its own is given its own multiple, and the parts are added up. Used for groups whose businesses are unlike each other, where one multiple for the whole "
                        "hides the mix.", last, 44, 14)
        heads = ["Part", "Revenue" if L else "Sales", "Of the total", "Result, as filed", "Less tax" if L else "Plus depreciation, by sales", "Profit after tax" if L else "EBITDA, estimated", "Set the multiple on",
                 "Multiple", "Worth"]
        row = S.sec(sh, 5, f"The parts: {'shares of sales, of ' + S.start()[1] if by_share else period}", 1, last)
        for c, t in enumerate(heads, 1):
            sh.set(row, c, t, S_HEAD_L if c == 1 else S_HEAD.but(align="right" if c != 7 else "center", size=10))
        sh.heights[row] = 30
        a, z = row + 1, row + len(got)
        choices = ("Profit",) if L else ("EBITDA", "Sales")
        dep = S.a("pl", "dep")
        dep = dep if self.ok(dep) else None
        for i, (part, rev, res) in enumerate(got):
            r = a + i
            c = lambda k, r=r: X.ref(r, k)  # noqa: E731
            sh.set(r, 1, public_text(part)[:60], S_LABEL)
            sh.set(r, 2, None if by_share else rev, X.Style(fmt=MONEY), formula=f"{P['sales']}*{rev:g}" if by_share else None)
            sh.set(r, 3, None, X.Style(fmt=PCT, color=MUTED), formula=f"{c(2)}/SUM($B${a}:$B${z})")
            sh.set(r, 4, res if res is not None else "Not filed", X.Style(fmt=MONEY, align="right", color=None if res is not None else MUTED))
            if L:
                sh.set(r, 5, None, X.Style(fmt=MONEY, align="right"), formula=when(num(c(4)), f"MAX(0,{c(4)})*{P['tax']}", '"–"'))
                sh.set(r, 6, None, X.Style(fmt=MONEY, align="right"), formula=when(num(c(4), c(5)), f"{c(4)}-{c(5)}", '"–"'))
            else:
                sh.set(r, 5, None, X.Style(fmt=MONEY, align="right"), formula=when(num(dep), f"{dep}*{c(3)}", '"–"') if dep else "0")
                sh.set(r, 6, None, X.Style(fmt=MONEY, align="right"), formula=when(num(c(4)), f"{c(4)}+{c(5)}", '"–"'))
            on = "Profit" if L else "EBITDA" if res is not None and res > 0 and main is not None else "Sales"
            sh.set(r, 7, on, D.CENTER if not L else X.Style(align="center"))
            if not L:
                sh.pick.append((X.ref(r, 7), list(choices)))
            mult = main if L or side is None else side if main is None else f'IF({c(7)}="Sales",{side},{main})'
            sh.set(r, 8, None, S_YOURS.but(fmt=TIMES), formula=mult)
            on_ = c(6) if L or side is None else f'IF({c(7)}="Sales",{c(2)},{c(6)})'
            sh.set(r, 9, None, X.Style(fmt=MONEY, bold=True, align="right"), formula=when(num(on_, c(8)), f"MAX(0,{on_}*{c(8)})", '"–"'))
            self.b.sources.append([PARTS, public_text(part)[:60], "" if by_share else period, rev, "%" if by_share else self.unit, "its results as filed with the exchange" if self.region_in() else "its filed report", "", "", ""])
        q = z + 1
        for c in range(1, last + 1):
            none = c in (4, 6) and all(x[2] is None for x in got)            # no part's result is filed: no total of nothing
            sh.set(q, c, "All the parts" if c == 1 else "–" if none else None, S_TOTAL.but(fmt=MONEY if c not in (3,) else PCT, align="right" if c > 1 else None),
                   formula=f"SUM({X.ref(a, c)}:{X.ref(z, c)})" if c in (2, 3, 4, 5, 6, 9) and not none else None)
        total = X.ref(q, 9, True)
        q += 2
        V = lambda i, *x, **k: S.pair(sh, q + i, 1, 2, *x, **k)  # noqa: E731
        S.sec(sh, q, "What it comes to", 1, 2)
        V(1, "All the parts", formula=total, style=X.Style(fmt=MONEY))
        whole, off = P["profit"] if L else P["ebitda"], None
        filed = [x for x in got if x[2] is not None]
        if len(filed) == len(got) and self.ok(whole) and main is not None:
            gap = V(2, f"{'Profit' if L else 'EBITDA'} not in any part (head office)", formula=when(num(whole), f"MIN(0,{whole}-{X.ref(z + 1, 6, True)})", "0"), style=X.Style(fmt=MONEY))
            off = V(3, "That, at the same multiple", formula=f"{gap}*{main}", style=X.Style(fmt=MONEY))
            i = 4
        else:
            i = 2
        nd = None if L else V(i, "Less net debt", formula=when(num(P["nd"]), P["nd"], "0"), style=X.Style(fmt=MONEY))
        i += 0 if L else 1
        eq = when(num(total), total + (f"+{off}" if off else "") + (f"-{nd}" if nd else ""))
        self.foot(sh, q + i, 1, 2, eq)
        # the range: every multiple moved together
        S.sec(sh, q, "Every multiple moved together", 4, last)
        for c, t in enumerate(("Move", "", f"A share ({self.px})"), 4):
            sh.set(q + 1, c, t or None, S_HEAD.but(align="right"))
        k = "pe" if L else "ev_ebitda"
        wide = k in self.quart
        cells = []
        for j, (t, x) in enumerate((("To the peers' low quartile" if wide else "A round fifth lower", 0), ("As above", 1), ("To the peers' high quartile" if wide else "A round fifth higher", 2))):
            r = q + 2 + j
            f = "1" if x == 1 else f"{S.there(PEERS, self.quart[k][x])}/{S.there(PEERS, self.quart[k][1])}" if wide else ("0.8" if x == 0 else "1.2")
            sh.set(r, 4, None, S_YOURS.but(fmt="0%"), formula=f)
            body = f"({total}{'+' + off if off else ''})*{X.ref(r, 4, True)}" + (f"-{nd}" if nd else "")
            sh.set(r, 5, None, X.PLAIN)
            sh.set(r, 6, None, S_OUT.but(fmt=PRICE, align="right", border=None), formula=when(num(total, P["n"]), f"MAX(0,({body})/{P['n']})", '"–"'))
            sh.set(r, 7, t, S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
            cells.append(X.ref(r, 6, True))
        self.put(name, first=f"{a}", last=f"{z}")
        items = [f"Each part's multiple starts at {main_from if main is not None else side_from}: put in the one that suits each business. Where a part has no filed profit, it is set on its sales."
                 if not L else f"Each part's P/E starts at {main_from}: put in the one that suits each business.",
                 "A part's result is before interest and tax, as filed. " + ("Its EBITDA adds the group's yearly depreciation, shared by sales: an estimate, as companies do not file it by part." if not L else
                                                                            "Tax is taken at one rate."),
                 "Sales between the parts are inside their figures, so the parts can add up to more than the company's own sales. A stake in a listed company is worth what the market says: type it in as a part's multiple if you know it."]
        self.notes(sh, max(q + i + 5, q + 7), items, last)
        self.add(label, name, tuple(cells), on=L or bool([x for x in got if x[2] is not None]) or not self.earns(), what="Each business at its own multiple, added up",
                 off="Off at the start: no part's profit is filed, so it rests on sales alone", nil="The parts less net debt come to nil or below")

    def region_in(self) -> bool:
        return self.s.region == "IN"

    # ---------- Buyout ----------
    def lbo(self) -> None:
        name, label = LBO, "Buyout (LBO)"
        if self.lender:
            self.methods.append(Method(label, name, dead="A lender can't be loaded with buyout debt"))
            return
        if not self.full:
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet"))
            return
        if not self.pos(self.P["ebitda"]):
            self.methods.append(Method(label, name, dead="Its EBITDA is nil, below nil or not stored: no debt to carry"))
            return
        S, P = self.s, self.P
        n = YEARS_HELD
        sh = self.frame(name, "806000", "what a buyout firm could pay (LBO)",
                        "A firm takes the whole company over, mostly with borrowed money, uses its cash to pay the debt down and sells after five years. This works back from the yearly return the firm "
                        "wants to the most it could pay. Analysts read it as a floor for companies with steady cash and little debt.")
        I = self.in_rows(sh, [  # noqa: E741
            ("e0", "EBITDA today", MONEY, "From Model inputs", D.link(P["ebitda"]), None), ("g", "EBITDA growth a year", PCT, "From Model inputs", P["g1"], None),
            ("keep", "Of EBITDA, left as cash before interest", PCT, "From Model inputs", P["keep"], None), ("turns", "New debt, times EBITDA", TIMES, "A round 4 times", None, TURNS),
            ("i", "Interest on it", PCT, "The DCF's cost of borrowing, 2 points more", f"{P['kd']}+2%", None), ("t", "Tax rate", PCT, "From Model inputs", P["tax"], None),
            ("x", "Sold after five years at, EV/EBITDA", TIMES, "The DCF's exit multiple", self.dcf("mult"), None), ("r", "Yearly return the firm wants", PCT, "A round 20%", None, RETURN),
            ("nd", "Its own net debt, paid off", MONEY, "From Model inputs", D.link(P["nd"]), None)])
        A = lambda k, c: X.ref(self._rows[k], c)  # noqa: E731
        new = f"{I['turns']}*{I['e0']}"
        opening = lambda c, p: new if p is None else A("d", p)  # noqa: E731
        T = self.years_across(sh, 17, "The five years it is held", [
            ("e", "EBITDA", MONEY, lambda c, p, t: when(num(I["e0"]), f"{I['e0']}*(1+{I['g']})^{t}"), S_LABEL_B),
            ("k", "Cash left before interest", MONEY, lambda c, p, t: when(num(A("e", c)), f"{A('e', c)}*{I['keep']}"), S_LABEL),
            ("x", "Less interest, after tax", MONEY, lambda c, p, t: when(num(I["e0"]), f"MAX(0,{opening(c, p)})*{I['i']}*(1-{I['t']})"), S_LABEL),
            ("d", "Debt left at the year's end", MONEY, lambda c, p, t: when(num(A("k", c), A("x", c)), f"{opening(c, p)}-{A('k', c)}+{A('x', c)}"), S_TOTAL)], 1 + n, n)
        z = N + 1
        e5, d5 = X.ref(T["e"], 1 + n, True), X.ref(T["d"], 1 + n, True)
        S.sec(sh, 5, "What the firm could pay", 7, z)
        V = lambda i, *a, **k: S.pair(sh, 6 + i, 7, z, *a, **k)  # noqa: E731
        money = X.Style(fmt=MONEY)
        out = V(0, "Sold in five years, whole business", formula=when(num(e5), f"{e5}*{I['x']}"), style=money)
        left = V(1, "Left for the firm, after the debt", formula=when(num(out), f"{out}-{d5}"), style=money)
        put = V(2, "Worth today, at the return it wants", formula=when(num(left), f"{left}/(1+{I['r']})^{n}"), style=money)
        debt = V(3, "Plus the new debt it raises", formula=when(num(I["e0"]), new), style=money)
        ev = V(4, "The most it could pay for the business", formula=when(num(put, debt), f"{put}+{debt}"), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        V(5, "Less its own net debt, paid off", formula=when(num(I["nd"]), I["nd"], "0"), style=money)
        self.foot(sh, 12, 7, z, when(num(ev), f"{ev}-{I['nd']}"), "A share it could pay")
        own = f"({P['cap']}+{I['nd']}-{debt})"
        now = S.pair(sh, 25, 1, 2, "Its yearly return, paying today's price", formula=when(num(P["cap"], left), f'IF(AND({own}>0,{left}>0),({left}/{own})^(1/{n})-1,"n.m.")'), style=S_OUT.but(fmt=PCT, align="right"), bold=True)
        self.put(name, irr=now, ev=ev, left=left, debt=debt, put=put)
        trio = self.table(sh, 27, f"A share ({self.px}) around your inputs", "Yearly return down, multiple it is sold at across", I["r"], RETURN_STEPS, I["x"], TURN_STEPS,
                          lambda rr, x: f"({e5}*{x}-{d5})/(1+{rr})^{n}+{debt}-{I['nd']}", c_fmt=TIMES, r_fmt="0.0%", guard=lambda rr, x: f"AND({rr}>0,{x}>0)")
        # the range is a return 5 points either side
        lowest, highest = X.ref(27 + 2 + 4, 4, True), X.ref(27 + 2, 4, True)
        self.notes(sh, 35, ["The new debt pays off the company's own. Fees are left out. Debt below nil means it is all repaid and cash has built up.",
                            f"The football field reads a return {-RETURN_STEPS[0] * 100:.0f} points higher (the low) and {-RETURN_STEPS[0] * 100:.0f} points lower (the high).",
                            "Few listed companies here are ever taken over this way: read it as what steady cash and borrowed money could support, not as an offer."])
        self.add(label, name, (lowest, trio[1], highest), what="What a firm wanting 15% to 25% a year could pay", nil="Nothing left after the debt at these inputs")

    # ---------- Scenarios ----------
    def scenarios(self) -> None:
        name, label = CASES3, "Scenarios: bear, base, bull"
        if not self.full or not self.pos(self.P["book" if self.lender else "sales"]):
            self.methods.append(Method(label, name, dead="No yearly figures are stored yet" if not self.full else "It has no sales or book value stored to start from"))
            return
        S, P, L = self.s, self.P, self.lender
        n = YEARS_HELD
        sh = self.frame(name, "C55A11", "scenarios, and what moves the answer most",
                        "Three futures side by side, five years each: growth, " + ("return on equity" if L else "margin") + " and the multiple at the end. Weigh them as you see fit. Under it, one input is moved at a "
                        "time, so you see which one your answer rests on.", 12, 40, 12)
        F = S.full
        S.sec(sh, 5, "Your three futures", 1, 7)
        for c, t in enumerate(("Yellow cells are yours", "Bear", "Base", "Bull", "Where they start"), 1):
            sh.set(6, c, t, S_HEAD_L.but(align="left", indent=1 if c == 5 else None) if c in (1, 5) else S_HEAD.but(align="right"))
        for c in (6, 7):
            sh.set(6, c, None, S_HEAD)
        base_m = P["roe"] if L else S.there(D.FULL, X.ref(F["m_row"], F["P0"], True))
        sh.merges += ["E6:G6", "H6:I6"]
        rows = [("g", "Book value growth a year" if L else "Sales growth a year", PCT, "{b}-3%", P["g1"], "{b}+3%", "Its past growth; 3 points each way"),
                ("m", "Return on equity" if L else "EBITDA margin", PCT, "{b}*0.9", base_m, "{b}*1.1", "As filed; a tenth each way")]
        if not L:
            rows.append(("k", "Of EBITDA, left as cash", PCT, "{b}*0.95", P["keep"], "MIN(1,{b}*1.05)", "Model inputs; a twentieth each way"))
        rows += [("x", "Multiple at the end, " + ("P/B" if L else "EV/EBITDA"), TIMES, "{b}*0.85", self.dcf("mult"), "{b}*1.15", "The DCF's; 15% of it each way"),
                 ("r", "Cost of equity" if L else "Discount rate", PCT, "{b}+1%", P["coe" if L else "wacc"], "{b}-1%", "The DCF's; a point each way")]
        I: dict[str, list[str]] = {}
        for i, (k, t, fmt, lo, mid, hi, note) in enumerate(rows):
            q = 7 + i
            sh.set(q, 1, t, S_LABEL)
            b = X.ref(q, 3, True)
            for c, f in ((2, lo.format(b=b)), (3, mid), (4, hi.format(b=b))):
                sh.set(q, c, None, S_YOURS.but(fmt=fmt), formula=f)
            sh.set(q, 5, note, S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
            self.b.input_rows.append((sh.name, q))
            I[k] = [X.ref(q, c, True) for c in (2, 3, 4)]
        q = 7 + len(rows)
        s0 = P["book" if L else "sales"]
        years = f"$B${q + 1}:$F${q + 1}"
        sh.set(q + 1, 1, "Year", S_HEAD_L)
        for t in range(1, n + 1):
            sh.set(q + 1, 1 + t, t, S_HEAD.but(fmt="0", align="right"))
        sh.set(q, 1, None, X.PLAIN)
        for j, w in enumerate(("Bear", "Base", "Bull")):
            sh.set(q + 2 + j, 1, f"{'Book value' if L else 'Sales'}, {w.lower()}", S_LABEL_B if j == 1 else S_LABEL)
            for t in range(1, n + 1):
                sh.set(q + 2 + j, 1 + t, None, X.Style(fmt=MONEY, bold=j == 1), formula=when(num(s0), f"{s0}*(1+{I['g'][j]})^{t}"))

        def equity(v: dict[str, str]) -> str:
            g, m, x, r = v["g"], v["m"], v["x"], v["r"]
            if L:                                            # what is paid out each year (or new money put in), and the book at the end at its multiple
                return f"{s0}*(({m}-{g})*SUMPRODUCT((1+{g})^({years}-1)/(1+{r})^{years})+(1+{g})^{n}*{x}/(1+{r})^{n})"
            return f"{s0}*{m}*({v['k']}*SUMPRODUCT(((1+{g})/(1+{r}))^{years})+((1+{g})/(1+{r}))^{n}*{x})-{P['nd']}"
        # the base opens as the DCF does, on today's price: the growth that price needs over these five years at this margin, multiple and rate (the DCF's own
        # is over ten years with another ending, and put here it lands far from the price), typed as a number so the sheet's other cells still move the answer
        got = X.Evaluator(self.book)
        gap = equity({k: "{g}" if k == "g" else xs[1] for k, xs in I.items()}) + f"-{P['cap']}"
        need = root(lambda g: got.ev(X.parse(gap.replace("{g}", f"({g:.12f})")), name)) if S.priced else None
        self.on_price = need is not None
        if need is not None:
            sh.set(7, 3, round(need, 4), S_YOURS.but(fmt=PCT))
            sh.cells[(7, 5)].value = "Price needs this; 3 points each way"
        # the answers, beside the inputs
        S.sec(sh, 5, "What each comes to", 8, 12)
        for c, t in ((8, "At these inputs"), (9, None), (10, "Bear"), (11, "Base"), (12, "Bull")):
            sh.set(6, c, t, S_HEAD_L if c < 10 else S_HEAD.but(align="right"))
        out = {}
        lines = [("eq", "All its shares together", MONEY), ("share", f"A share ({self.px})", PRICE), ("gap", "Over today's price", PCT), ("w", "Your weight", PCT)]
        for i, (k, t, fmt) in enumerate(lines):
            q2 = 7 + i
            big = k == "share"
            sh.set(q2, 8, t, S_LABEL_B if big else S_LABEL)
            sh.set(q2, 9, None, X.PLAIN)
            for j in range(3):
                c = 10 + j
                v = {kk: xs[j] for kk, xs in I.items()}
                eq = X.ref(7, c, True)
                f = {"eq": when(num(s0), equity(v), '"–"'), "share": when(num(eq, P["n"]), f'IF({eq}>0,{eq}/{P["n"]},"n.m.")', '"–"'),
                     "gap": when(num(X.ref(8, c), P["close"]), f"ROUND({X.ref(8, c)}/{P['close']}-1,3)", '"–"'), "w": None}[k]
                sh.set(q2, c, (0.25, 0.5, 0.25)[j] if k == "w" else None, S_YOURS.but(fmt="0%") if k == "w" else (S_OUT if big else X.Style()).but(fmt=fmt, align="right"), formula=f)
                out[(k, j)] = X.ref(q2, c, True)
        sh.merges += [f"H{7 + i}:I{7 + i}" for i in range(4)]
        w = ",".join(out[("w", j)] for j in range(3))
        whole = f"ROUND(SUM({w}),4)=1"
        S.pair(sh, 11, 8, 12, f"By your weights, a share ({self.px})", formula=f'IF({whole},IF(COUNT({",".join(out[("share", j)] for j in range(3))})=3,' + "+".join(f"{out[('share', j)]}*{out[('w', j)]}" for j in range(3))
               + ',"n.m."),"Weights must add up to 100%")', style=S_OUT.but(fmt=PRICE, align="right"), bold=True, fill=S_OUT.fill)
        self.put(name, bear=out[("share", 0)], base=out[("share", 1)], bull=out[("share", 2)], weighted="$L$11", eq=out[("eq", 1)])
        # one at a time
        t0 = q + 6
        S.sec(sh, t0, "One input at a time: the others stay at Base", 1, 7)
        for c, t in enumerate(("Input", "At its bear figure", "At base", "At its bull figure", "Between them", None, None), 1):
            sh.set(t0 + 1, c, t, S_HEAD_L if c == 1 else S_HEAD.but(align="right", size=10))
        sh.heights[t0 + 1] = 30
        ev = X.Evaluator(self.book)
        order = []
        for k, t, *_r in rows:
            fs = []
            for j in (0, 2):
                v = {kk: xs[j if kk == k else 1] for kk, xs in I.items()}
                fs.append(when(num(s0, P["n"]), f"MAX(0,({equity(v)})/{P['n']})", '"–"'))
            got = [ev.ev(X.parse(f), name) for f in fs]
            order.append((abs(got[1] - got[0]) if all(isinstance(x, float) for x in got) else 0.0, t, fs))
        order.sort(key=lambda x: -x[0])                      # the widest first, as it opens
        for i, (_w, t, fs) in enumerate(order):
            r = t0 + 2 + i
            sh.set(r, 1, t, S_LABEL)
            for c, f in ((2, fs[0]), (3, when(num(out[("share", 1)]), out[("share", 1)], '"–"')), (4, fs[1]), (5, when(num(X.ref(r, 2), X.ref(r, 4)), f"ABS({X.ref(r, 4)}-{X.ref(r, 2)})", '"–"'))):
                sh.set(r, c, None, X.Style(fmt=PRICE, align="right", bold=c == 5), formula=f)
        a, z = t0 + 2, t0 + 1 + len(order)
        self.put(name, tornado=f"{a}:{z}")
        lo_hi = [(f"$A${r}", f"MIN($B${r},$D${r})", f"$C${r}", f"MAX($B${r},$D${r})") for r in range(a, z + 1)]
        self.floating(sh, "tornado", f"One input at a time, a share ({self.px}): from its bear to its bull figure. Red: today's price", lo_hi, name, (z + 2, 1), (980, 80 + 40 * len(order)), False)
        rows_high = -(-(80 + 40 * len(order)) // 20)
        for r in range(z + 2, z + 2 + rows_high):
            sh.heights[r] = 15
        self.notes(sh, z + 3 + rows_high, [
            ("Each future: book value grows five years, what the return earns above that growth is paid out, and the book is then worth the multiple. All of it is brought back at the cost of equity." if L else
             "Each future: sales grow five years at the margin given, part of EBITDA is left as cash each year, and the business is then worth the multiple. All of it is brought back at the discount rate, less net debt."),
            ("Base opens on today's price: the growth that price needs over these five years, " + ("return" if L else "margin") + " and multiple as above. The DCF's is over ten years with another ending, so the two differ." if self.on_price else
             "No growth between -20% and 60% a year gives today's price here, so Base opens on its past growth." if S.priced else ""),
            "The weights are yours: 25%, 50% and 25% are round numbers, not odds. The three futures are arithmetic, not forecasts."], 12)
        self.add(label, name, (out[("share", 0)], out[("share", 1)], out[("share", 2)]), what="Base opens on today's price: bear and bull are 3 points each way" if self.on_price else "Five years, three futures: yours to set", nil="Nothing left for shareholders in the base future")

    # ---------- the floating bars ----------
    def floating(self, sh: X.Sheet, key: str, title: str, rows: list[tuple], home: str, at: tuple[int, int], size: tuple[int, int], words: bool) -> None:
        """A chart of floating bars, light from low to middle and dark from middle to high, with today's price marked in red on every row. Its figures stand on
        Workings: each bar cut into pieces wherever the price falls, so the mark is a piece of the same stack. `rows`: (name, low, middle, high), cells of the sheet
        `home`; a row with no figures keeps the price's mark alone."""
        wk = self.book.get(D.WORK)
        top = max(r for r, _c in wk.cells) + 2
        self.s.sec(wk, top, "The football field's bars, cut where today's price falls" if key == "field" else "The one-at-a-time chart's bars, cut where today's price falls", 1, 14)
        heads = ["Bar", "Low", "Middle", "High", "Gap", "Price below", "Gap", "Light", "Price", "Light", "Dark", "Price", "Dark", "Gap"]
        for c, t in enumerate(heads, 1):
            wk.set(top + 1, c, t, S_HEAD_L if c == 1 else S_HEAD)
        look = X.Style(fmt=PRICE, color=INK)
        P = self.P["close"]
        a, z = top + 3, top + 2 + len(rows)
        wk.set(top + 2, 1, "Today's price, and how thick its mark is", S_LABEL)
        wk.set(top + 2, 2, None, look, formula=when(num(P), P, "0"))
        wk.set(top + 2, 3, None, look, formula=f"IF($B${top + 2}>0,0.005*MAX($D${a}:$D${z},$B${top + 2}),0)")
        p, w = f"$B${top + 2}", f"$C${top + 2}"
        # the title says the price too, and follows it
        wk.set(top + 2, 6, None, X.Style(color=INK, wrap=False), formula=f'"{title}"&IF({p}>0,", "&TEXT({p},"#,##0.00"),"")')
        title = f"={X.quoted(D.WORK)}!$F${top + 2}"
        most = None
        if words:                                            # one far bar must not squeeze the rest: it is cut short, its name still says the whole range
            e = f"{X.quoted(home)}!{rows[0][3]}:{rows[-1][3]}"
            f = f"{X.quoted(home)}!{rows[0][1]}:{rows[-1][1]}"
            wk.set(top + 2, 4, None, look, formula=f"IF(COUNT({e})>0,MAX(3*{p},2*MEDIAN({e}),1.1*MAX({f})),0)")
            most = f"$D${top + 2}"
        qual = lambda f: re.sub(r"(?<![!A-Za-z$'])\$([A-Z]+)\$(\d+)", lambda m: f"{X.quoted(home)}!${m.group(1)}${m.group(2)}", f)  # noqa: E731
        fmt = "#,##0" if (self.s.val(P) or 0) >= 100 else "0.00"
        for i, (label, lo, mid, hi) in enumerate(rows):
            r = a + i
            L_, M_, H_ = (f"$B{r}", f"$C{r}", f"$D{r}")
            lo, mid, hi = (qual(x) for x in (lo, mid, hi))
            there = f"ISNUMBER({mid})"
            name = qual(label)
            wk.set(r, 1, None, S_LABEL, formula=(f'{name}&IF({there},": "&TEXT({lo},"{fmt}")&" to "&TEXT({hi},"{fmt}"),"")' if words else name))
            for c, x in ((2, lo), (3, mid), (4, hi)):
                wk.set(r, c, None, look, formula=f"IF({there},{f'MIN({x},{most})' if most else x},0)")
            q = lambda x: f"ROUND({p}-{x},4)"  # noqa: E731  (a price that is a bar's own end, but for the last binary digit, is on it)
            below, first, second, over = f"{q(L_)}<0", f"AND({q(L_)}>=0,{q(M_)}<0)", f"AND({q(M_)}>=0,{q(H_)}<=0)", f"{q(H_)}>0"
            pieces = [f"IF({there},MIN({L_},{p}),{p})", f"IF(OR(NOT({there}),{below}),{w},0)", f"IF(AND({there},{below}),MAX(0,{L_}-{p}-{w}),0)",
                      f"IF({there},IF({first},MAX(0,{p}-{L_}),{M_}-{L_}),0)", f"IF(AND({there},{first}),{w},0)", f"IF(AND({there},{first}),MAX(0,{M_}-{p}-{w}),0)",
                      f"IF({there},IF({second},MAX(0,{p}-{M_}),{H_}-{M_}),0)", f"IF(AND({there},{second}),{w},0)", f"IF(AND({there},{second}),MAX(0,{H_}-{p}-{w}),0)",
                      f"IF(AND({there},{over}),{p}-{H_},0)"]
            for c, f in enumerate(pieces, 5):
                wk.set(r, c, None, look, formula=f)
            wk.set(r, 15, None, look, formula=f"IF(AND({there},{over}),{w},0)")
        wk.set(top + 1, 15, "Price above", S_HEAD)
        wk.set(top, 15, None, S_SECTION)
        wk.width(15, wk.widths.get(14, 11.5))
        here = X.quoted(D.WORK)
        cats = f"{here}!$A${a}:$A${z}"
        col = lambda c: f"{here}!{X.ref(a, c, True)}:{X.ref(z, c, True)}"  # noqa: E731
        colours = (None, LINE, None, LIGHT, LINE, LIGHT, DARK, LINE, DARK, None, LINE)
        names = ("Gap", "Today's price", "Gap", "Low to middle", "Today's price", "Low to middle", "Middle to high", "Today's price", "Middle to high", "Gap", "Today's price")
        sh.charts.append(X.Chart("range", title, [(nm, cats, col(5 + i), colour, None) for i, (nm, colour) in enumerate(zip(names, colours))], at, size, fmt))
        self.at.setdefault(D.WORK, {})[key] = f"{a}:{z}"

    # ---------- Health checks ----------
    def health(self) -> None:
        if not self.full:
            self.b.left_out.append("Health checks: no yearly figures are stored yet.")
            return
        S, L = self.s, self.lender
        last = 8
        sh = S.open_sheet(HEALTH, "2E7D32", "health checks", f"{self.unit} unless a row says otherwise. The checks analysts run on filed accounts, each with the figures behind it. Arithmetic, not an opinion.", last)
        for c, w in zip(range(1, last + 1), (46, 13, 13, 13, 13, 13, 3, 68)):
            sh.width(c, w)
        self.b.same.setdefault(HEALTH, []).append((2, 7))
        self.at[HEALTH] = {}
        S.words(sh, 3, 1, last, "They ask whether profit is backed by cash, where the return comes from, and how much strain the balance sheet is under. They say nothing about the share's price.")
        row, blocks, out = 5, 0, []
        for make in (self.dupont, self.roic, self.piotroski, self.altman):
            got = make(sh, row, last)
            blocks += got > row
            if got == row and not (L and make == self.altman):
                out.append({self.dupont: "DuPont", self.roic: "return against cost", self.piotroski: "the Piotroski score", self.altman: "the Altman Z score"}[make])
            row = got
        if not blocks:
            self.book.sheets.remove(sh)
            self.b.left_out.append("Health checks: too few of its yearly lines are stored.")
            self.at.pop(HEALTH)
            return
        self.notes(sh, row, ["A check that needs a line the stored filings do not hold says so and is not counted. One year can mislead: look at the run of years.",
                             "None of them was made for every kind of company: each says whom it suits.",
                             f"Left out, as the lines they need are not in the stored filings: {', '.join(out)}." if out else ""], last)

    def year_rows(self, sh: X.Sheet, row: int, title: str, last: int, rows: list[tuple]) -> tuple[int, dict[str, int]]:
        """Lines a year for the last filed years: (key, label, format, look, make(position) -> a formula or None, what it says)."""
        S = self.s
        idx = S.hist
        cells: dict[str, dict[int, str]] = {}
        at: dict[str, int] = {}
        q = row + 2
        for key, label, fmt, look, make, note in rows:
            self._at = at
            got = {k: f for k, i in enumerate(idx) if (f := make(i, 2 + k)) is not None}
            if not got:
                continue
            at[key], cells[key] = q, got
            q += 1
        if not cells:
            return row, {}
        S.sec(sh, row, title, 1, last)
        sh.set(row + 1, 1, "Year to", S_HEAD_L)
        for c in range(2, last + 1):
            sh.set(row + 1, c, self.b.years[idx[c - 2]] if c - 2 < len(idx) else "What it says" if c == last else None, S_HEAD.but(align="right") if c < last else S_HEAD_L)
        for key, label, fmt, look, _make, note in rows:
            if key not in at:
                continue
            r = at[key]
            sh.set(r, 1, label, look)
            for k, f in cells[key].items():
                sh.set(r, 2 + k, None, (look if look is S_TOTAL else X.Style(bold=look.bold)).but(fmt=fmt, align="right"), formula=f)
            if look is S_TOTAL:
                for c in range(2, last + 1):
                    if (r, c) not in sh.cells:
                        sh.set(r, c, None, S_TOTAL)
            sh.set(r, last, note or None, S_NOTE.but(size=10, wrap=False, valign="center", fill=look.fill, border=look.border))
        return q + 1, at

    def dupont(self, sh: X.Sheet, row: int, last: int) -> int:
        a, L, ok = self.s.a, self.lender, self.ok
        need = lambda *refs: all(ok(r) for r in refs)  # noqa: E731
        over = lambda x, y: when(num(x, y), f'IF({y}>0,{x}/{y},"n.m.")', '"–"')  # noqa: E731
        both = lambda x, y: when(num(x, y), f'IF(AND({x}>0,{y}>0),{x}/{y},"n.m.")', '"–"')  # noqa: E731
        fil = lambda k, ln: lambda i, c: a(k, ln, i) if need(a(k, ln, i)) else None  # noqa: E731
        A = lambda k, c: X.ref(self._at[k], c) if k in self._at else None  # noqa: E731
        pair = lambda f, x, y: lambda i, c: f(A(x, c), A(y, c)) if x in self._at and y in self._at and self.line(x, i) and self.line(y, i) else None  # noqa: E731

        def ebit(i: int, c: int) -> str | None:
            p, t = a("pl", "pbt", i), a("pl", "interest", i)
            return when(num(p, t), f"{p}+{t}", '"–"') if need(p, t) else None
        rows = [("sales", "Revenue" if L else "Sales", MONEY, S_LABEL, fil("pl", "sales"), ""), ("ebit", "Operating profit (before interest and tax)", MONEY, S_LABEL, None if L else ebit, "Other income is in it"),
                ("pbt", "Profit before tax", MONEY, S_LABEL, fil("pl", "pbt"), ""), ("profit", "Net profit", MONEY, S_LABEL, fil("pl", "profit"), ""),
                ("ta", "Total assets", MONEY, S_LABEL, fil("bs", "total_assets"), ""), ("nw", "Book value (net worth)", MONEY, S_LABEL, fil("bs", "net_worth"), ""),
                ("tb", "1. Kept after tax: net profit over profit before tax", PCT, S_LABEL_B, pair(both, "profit", "pbt"), "A jump here is a tax change, not better business")]
        if not L:
            rows += [("ib", "2. Kept after interest: that over operating profit", PCT, S_LABEL_B, pair(both, "pbt", "ebit"), "Low means lenders take much of the profit"),
                     ("om", "3. Operating profit of each 1 of sales", PCT, S_LABEL_B, pair(over, "ebit", "sales"), "The business itself")]
        else:
            rows += [("om", "2. Profit before tax of each 1 of revenue", PCT, S_LABEL_B, pair(over, "pbt", "sales"), "A lender's interest is its main cost, so it is not split out")]
        k = 3 if L else 4
        rows += [("at", f"{k}. {'Revenue' if L else 'Sales'} for each 1 of assets", TIMES, S_LABEL_B, pair(over, "sales", "ta"), "How hard its assets work"),
                 ("lv", f"{k + 1}. Assets for each 1 of its own money", TIMES, S_LABEL_B, pair(over, "ta", "nw"), "How much rests on other people's money")]
        parts = [x for x in ("tb", "ib", "om", "at", "lv") if not (L and x == "ib")]

        def roe(i: int, c: int) -> str | None:
            if any(p not in self._at for p in parts) or not all(self.line(x, i) for x in (("sales", "pbt", "profit", "ta", "nw") + (() if L else ("ebit",)))):
                return None
            refs = [A(p, c) for p in parts]
            return when(num(*refs), "*".join(refs), '"n.m."')
        rows.append(("roe", "All multiplied: return on the year-end book", PCT, S_TOTAL, roe, "The Ratios sheet's ROE is on the average book, so it differs a little"))
        rows = [r for r in rows if r[4] is not None]
        q, at = self.year_rows(sh, row, f"Where its return on equity comes from (DuPont, {'four' if L else 'five'} parts). Suits every company", last, rows)
        if "roe" not in at:                                  # the parts do not all stand: nothing to multiply
            for (r, c) in [k_ for k_ in sh.cells if k_[0] >= row]:
                del sh.cells[(r, c)]
            sh.heights = {r: h for r, h in sh.heights.items() if r < row}
            return row
        self.put(HEALTH, dupont=X.ref(at["roe"], 1 + len(self.s.hist), True))
        return q

    def line(self, k: str, i: int) -> bool:
        """Whether a year's figure behind a check is stored."""
        a = self.s.a
        refs = {"sales": [a("pl", "sales", i)], "pbt": [a("pl", "pbt", i)], "profit": [a("pl", "profit", i)], "ta": [a("bs", "total_assets", i)], "nw": [a("bs", "net_worth", i)],
                "ebit": [a("pl", "pbt", i), a("pl", "interest", i)]}[k]
        return all(self.ok(x) for x in refs)

    def roic(self, sh: X.Sheet, row: int, last: int) -> int:
        S, a, L, ok, P = self.s, self.s.a, self.lender, self.ok, self.P
        A = lambda k, c: X.ref(self._at[k], c)  # noqa: E731
        if L:
            roe = lambda i, c: D.link(a("rt", "roe", i)) if ok(a("rt", "roe", i)) else None  # noqa: E731
            rows = [("roic", "Return on equity (ROE)", PCT, S_LABEL_B, roe, "On the average of the book at the year's two ends"),
                    ("cost", "Cost of equity, today's", PCT, S_LABEL, lambda i, c: P["coe"] if roe(i, c) else None, "From the DCF sheets: today's rate beside every year"),
                    ("gap", "Return less its cost, points", PCT, S_TOTAL, lambda i, c: when(num(A("roic", c)), f"{A('roic', c)}-{A('cost', c)}", '"–"') if roe(i, c) else None, "Above nil: growth adds to what each share holds")]
            q, at = self.year_rows(sh, row, "Does it earn more than its money costs? (ROE against the cost of equity)", last, rows)
        else:
            def nopat(i: int, c: int) -> str | None:
                p, t = a("pl", "pbt", i), a("pl", "interest", i)
                tx = a("pl", "tax_pct", i)
                rate = f"MAX(0,MIN(0.4,{tx}))" if ok(tx) else P["tax"]
                if ok(p) and ok(t):
                    return when(num(p, t), f"({p}+{t})*(1-{rate})", '"–"')
                if S.filed("ebitda", i) is not None and S.filed("dep", i) is not None and ok(a("pl", "ebitda", i)):
                    return when(num(a("pl", "ebitda", i), a("pl", "dep", i)), f"({a('pl', 'ebitda', i)}-{a('pl', 'dep', i)})*(1-{rate})", '"–"')
                return None

            def money(i: int, c: int) -> str | None:
                nw, d, cash = a("bs", "net_worth", i), a("bs", "borrowings", i), a("bs", "cash", i)
                return when(num(nw, d), f"{nw}+{d}" + (f"-{cash}" if ok(cash) else ""), '"–"') if ok(nw) and ok(d) else None
            have = lambda i, c: nopat(i, c) and money(i, c)  # noqa: E731
            rows = [("nopat", "Operating profit after tax (NOPAT)", MONEY, S_LABEL, nopat, "Before interest: what the business earns for all who fund it"),
                    ("cap", "Money put in: book value plus borrowings, less cash", MONEY, S_LABEL, money, "At the year's end. Cash is left in where it is not filed"),
                    ("roic", "Return on the money put in (ROIC)", PCT, S_LABEL_B, lambda i, c: when(num(A("nopat", c), A("cap", c)), f'IF({A("cap", c)}>0,{A("nopat", c)}/{A("cap", c)},"n.m.")', '"–"') if have(i, c) else None, "What each 1 put into the business earns in a year"),
                    ("cost", "What that money costs today (WACC)", PCT, S_LABEL, lambda i, c: P["wacc"] if have(i, c) else None, "From the DCF sheets: today's rate beside every year"),
                    ("gap", "Return less its cost, points", PCT, S_TOTAL, lambda i, c: when(num(A("roic", c)), f"{A('roic', c)}-{A('cost', c)}", '"n.m."') if have(i, c) else None, "Above nil: growth adds value. Below nil: growth takes it away")]
            q, at = self.year_rows(sh, row, "Does it earn more than its money costs? (ROIC against WACC). Suits every company that is not a lender", last, rows)
            if "gap" not in at and at:
                for (r, c) in [k_ for k_ in sh.cells if k_[0] >= row]:
                    del sh.cells[(r, c)]
                return row
        if at:
            self.put(HEALTH, roic=X.ref(at["roic"], 1 + len(S.hist), True), gap=X.ref(at["gap"], 1 + len(S.hist), True))
        return q

    def piotroski(self, sh: X.Sheet, row: int, last: int) -> int:
        S, a, L, ok = self.s, self.s.a, self.lender, self.ok
        i, j = self.i, self.i - 1 if (self.i - 1) in S.run else None
        now = lambda k, ln: a(k, ln, i) if ok(a(k, ln, i)) else None  # noqa: E731
        was = lambda k, ln: a(k, ln, j) if j is not None and ok(a(k, ln, j)) else None  # noqa: E731
        ratio = lambda x, y: f"{x}/{y}" if x and y else None  # noqa: E731
        ta1, ta0 = now("bs", "total_assets"), was("bs", "total_assets")
        prof, cfo = now("pl", "profit"), now("cf", "cfo")
        no = "Does not apply to a lender"
        tests = [
            ("1. It made a profit", MONEY, prof, None, "{a}>0", "Net profit above nil", None),
            ("2. Cash came in from operations", MONEY, cfo, None, "{a}>0", "Cash from operations above nil", no if L else None),
            ("3. Return on assets rose", PCT, ratio(prof, ta1), ratio(was("pl", "profit"), ta0), "{a}>{b}", "Net profit over total assets", None),
            ("4. Cash came to more than profit", MONEY, cfo, prof, "{a}>{b}", "Cash from operations beside net profit", no if L else None),
            ("5. Borrowings fell against assets", PCT, ratio(now("bs", "borrowings"), ta1), ratio(was("bs", "borrowings"), ta0), "{a}<={b}", "Borrowings over total assets; level counts as a pass", no if L else None),
            ("6. Short-term cover rose (current ratio)", TIMES, None, None, "", "Current assets and liabilities are not in the stored filings", no if L else None),
            ("7. No new shares were issued", NUM2, now("bs", "shares"), was("bs", "shares"), "{a}<={b}*1.001", f"Shares, {self.word}; a bonus issue or a split is adjusted for", None),
            ("8. Margin rose", PCT, now("rt", "ebitda_margin"), was("rt", "ebitda_margin"), "{a}>{b}", "EBITDA margin stands in for gross margin, which is not stored", no if L else None),
            ("9. Assets worked harder", TIMES, ratio(now("pl", "sales"), ta1), ratio(was("pl", "sales"), ta0), "{a}>{b}", "Sales over total assets", None)]
        can = [t for t in tests if t[2] and (t[3] or "{b}" not in t[4]) and not t[6]]
        if len(can) < 3:
            return row
        S.sec(sh, row, "Is it getting stronger? (Piotroski score, nine tests)" + (": the five made for other companies are left out for a lender" if L else ". Suits companies that are not lenders"), 1, last)
        yr = self.b.years
        for c, t in enumerate(("Test", yr[i], yr[j] if j is not None else "Year before", "Result", None, None, None, "What it reads"), 1):
            sh.set(row + 1, c, t, S_HEAD_L if c in (1, last) else S_HEAD.but(align="center" if c == 4 else "right"))
        q = row + 2
        for label, fmt, x, y, rule, words, out in tests:
            sh.set(q, 1, label, S_LABEL)
            runs = bool(x and rule and (y or "{b}" not in rule) and not out)
            if x and not out:
                sh.set(q, 2, None, X.Style(fmt=fmt, align="right"), formula=x)
            if y and not out:
                sh.set(q, 3, None, X.Style(fmt=fmt, align="right"), formula=y)
            if runs:
                sh.set(q, 4, None, X.Style(bold=True, align="center"), formula=f'IF({num(X.ref(q, 2), X.ref(q, 3) if "{b}" in rule else None)},IF({rule.format(a=X.ref(q, 2), b=X.ref(q, 3))},"{PASS}","{FAIL}"),"{NONE}")')
            else:
                sh.set(q, 4, "Left out" if out else NONE, X.Style(align="center", color=MUTED))
            sh.set(q, last, out or words, S_NOTE.but(size=10, wrap=False, valign="center"))
            q += 1
        r_ = f"$D${row + 2}:$D${q - 1}"
        for c in range(1, last + 1):
            sh.set(q, c, "Passed" if c == 1 else "Of" if c == 3 else None, S_TOTAL.but(align="right" if c == 3 else None))
        sh.set(q, 2, None, S_TOTAL.but(fmt="0", align="right"), formula=f'COUNTIFS({r_},"{PASS}")')
        sh.set(q, 4, None, S_TOTAL.but(fmt="0", align="center"), formula=f'COUNTIFS({r_},"{PASS}")+COUNTIFS({r_},"{FAIL}")')
        sh.set(q, last, "Of the tests that apply. The published lines are set on all nine, so they do not fit here" if L else "Of the tests that could be run. The published score: 8 or 9 is strong, 0 to 2 weak", S_TOTAL.but(size=10, bold=False, color=MUTED))
        sh.flags += [(f"D{row + 2}:D{q - 1}", PASS, GREEN), (f"D{row + 2}:D{q - 1}", FAIL, AMBER)]
        self.put(HEALTH, score=X.ref(q, 2, True), of=X.ref(q, 4, True))
        return q + 2

    def altman(self, sh: X.Sheet, row: int, last: int) -> int:
        S, a, ok, P = self.s, self.s.a, self.ok, self.P
        ta, nw = a("bs", "total_assets"), a("bs", "net_worth")
        if self.lender or not (ok(ta) and ok(nw) and ok(a("pl", "sales"))):
            return row
        maker = self.b.h.family in MAKERS
        S.sec(sh, row, "How near is it to trouble? (Altman Z score). Not made for lenders", 1, last)
        kind = S.pair(sh, row + 1, 1, 2, "Which version", "Makes goods" if maker else "Does not", style=D.CENTER)
        sh.pick.append((X.ref(row + 1, 2), ["Makes goods", "Does not"]))
        sh.set(row + 1, 3, "The first version was made for listed makers of goods; the second for everyone else but lenders", S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
        is_maker = f'{kind}="Makes goods"'
        wcd, res = a("rt", "wc_days"), a("bs", "reserves")
        wc = S.pair(sh, row + 2, 1, 2, "Working capital", None if ok(wcd) else 0, f"{wcd}*{a('pl', 'sales')}/365" if ok(wcd) else None, S_YOURS.but(fmt=MONEY))
        sh.set(row + 2, 3, "Its stated working capital days times a day's sales: a stand-in, as current assets are not stored" if ok(wcd) else "Not in the stored filings: nil until you type it",
               S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
        pbt, it = a("pl", "pbt"), a("pl", "interest")
        ebit = f"{pbt}+{it}" if ok(pbt) and ok(it) else f"{a('pl', 'ebitda')}-{a('pl', 'dep')}" if ok(a("pl", "ebitda")) and ok(a("pl", "dep")) else None
        if ebit is None:
            for (r, c) in [k_ for k_ in sh.cells if k_[0] >= row]:
                del sh.cells[(r, c)]
            sh.merges = [m for m in sh.merges if int(re.sub(r"\D", "", m.split(":")[0])) < row]
            sh.pick = [x for x in sh.pick if int(re.sub(r"\D", "", x[0])) < row]
            return row
        head = row + 3
        for c, t in enumerate(("Part", "Amount", "Over", "Ratio", "Weight", "Points", None, "What it reads"), 1):
            sh.set(head, c, t, S_HEAD_L if c in (1, last) else S_HEAD.but(align="right"))
        parts = [("Working capital over total assets", wc, ta, 1.2, 6.56, "Room to pay the next year's bills"),
                 ("Profit kept over the years, over total assets", res if ok(res) else None, ta, 1.4, 3.26, "Reserves: money paid in above face value is in them too" if ok(res) else "Reserves are not in the stored filings: nil points"),
                 ("Operating profit over total assets", ebit, ta, 3.3, 6.72, "What the assets earn before interest and tax"),
                 ("Its shares over all it owes", f"IF({is_maker},{P['cap']},{nw})", f"{ta}-{nw}", 0.6, 1.05, "Makers: at market value. Others: at book value"),
                 ("Sales over total assets", a("pl", "sales"), ta, 1.0, 0.0, "Counted for makers of goods only")]
        q = head + 1
        for label, x, y, w1, w2, words in parts:
            sh.set(q, 1, label, S_LABEL)
            sh.set(q, 2, None if x else 0, X.Style(fmt=MONEY, align="right"), formula=x)
            sh.set(q, 3, None, X.Style(fmt=MONEY, align="right"), formula=y)
            A, B = X.ref(q, 2), X.ref(q, 3)
            sh.set(q, 4, None, X.Style(fmt=NUM2, align="right"), formula=when(num(A, B), f'IF({B}>0,{A}/{B},"n.m.")', '"–"'))
            sh.set(q, 5, None, X.Style(fmt=NUM2, align="right", color=MUTED), formula=f"IF({is_maker},{w1:g},{w2:g})")
            sh.set(q, 6, None, X.Style(fmt=NUM2, align="right", bold=True), formula=when(num(X.ref(q, 4)), f"{X.ref(q, 4)}*{X.ref(q, 5)}", "0"))
            sh.set(q, last, words, S_NOTE.but(size=10, wrap=False, valign="center"))
            q += 1
        for c in range(1, last + 1):
            sh.set(q, c, "Z score" if c == 1 else None, S_TOTAL)
        sh.set(q, 6, None, S_TOTAL.but(fmt=NUM2, align="right"), formula=f"SUM({X.ref(head + 1, 6)}:{X.ref(q - 1, 6)})")
        z = X.ref(q, 6, True)
        sh.set(q, last, None, S_TOTAL.but(size=10), formula=f'IF({z}>IF({is_maker},2.99,2.6),"Above the line of the formula\'s safe group",IF({z}<IF({is_maker},1.81,1.1),"In the formula\'s strained group","In between the formula\'s two groups"))')
        S.words(sh, q + 1, 1, last, style=S_FOOT, formula=f'IF({is_maker},"Its lines: above 2.99 safe, below 1.81 strained, from companies of the 1960s.","Its lines: above 2.6 safe, below 1.1 strained.")', longest="Its lines: above 2.99 safe")
        self.put(HEALTH, z=z, wc=wc)
        return q + 3

    # ---------- Football field ----------
    def field(self) -> None:
        S, P = self.s, self.P
        last = 8
        self.kinds = self.suits() if self.full else []
        live = [m for m in self.methods if not m.dead]
        dead = [m for m in self.methods if m.dead]
        good = lambda m: isinstance(X.Evaluator(self.book).ev(X.parse(m.mid), FIELD), float) and X.Evaluator(self.book).ev(X.parse(m.mid), FIELD) > 0  # noqa: E731
        ready = {id(m): good(m) for m in live}
        # on the chart first; then those switched off, then those with no figure yet
        live.sort(key=lambda m: (not ready[id(m)], not m.on))
        if not any(ready.values()) and not (live and self.full):
            self.b.left_out.append("Football field: " + ("its accounts and its share price are in two currencies, so no method gives a price a share until you type its market value and price on the DCF sheets."
                                                         if S.mixed else "no method has a price a share yet: type its market value and price on the DCF sheets."))
            return
        day = self.b.day(self.m.valuation.close.date)
        sh = S.open_sheet(FIELD, "C00000", "the football field: every method on one page",
                          f"A share, in {self.px}. What each method gives at these inputs, beside today's price. Arithmetic, not a forecast, not a view and not advice.", last)
        for c, w in zip(range(1, last + 1), (36, 10, 13, 13, 13, 13, 58, 22)):
            sh.width(c, w)
        sh.one_page = sh.tall = True
        old = self.stale()
        say = (f"Its last filed year here is {old}, long before today's price: a method on its yearly figures reads an older company. " if old else "") + (
            "How to read it: each bar runs from a method's low to its high; the colour changes at its middle. The red marks are today's price. Methods disagree because each looks at "
            "something different: a wide spread is normal. Set a yellow cell to No to take a method off; open its sheet to change what it starts from.")
        S.words(sh, 3, 1, last, say)
        n = len(live)
        high = max(300, 90 + 26 * n)
        rows_high = -(-high // 20) + 1
        for r in range(4, 4 + rows_high):
            sh.heights[r] = 15
        row = 4 + rows_high + 1
        S.sec(sh, row, "The methods", 1, last)
        for c, t in enumerate(("Method", "On the chart", "Low", "Middle", "High", "Middle over today's price", "What it is, or why it is not on the chart", "Its sheet"), 1):
            sh.set(row + 1, c, t, S_HEAD_L.but(align="left", indent=1 if c == 7 else None) if c in (1, 7, 8) else S_HEAD.but(align="center" if c == 2 else "right"))
        sh.heights[row + 1] = 30
        a = row + 2
        have = num(P["close"], P["n"])
        for i, m in enumerate(live):
            r = a + i
            sh.set(r, 1, m.label, S_LABEL_B)
            sh.set(r, 2, YES if m.on else NO, D.CENTER)
            sh.pick.append((X.ref(r, 2), [YES, NO]))
            self.b.input_rows.append((FIELD, r))
            quote = lambda t: t.replace('"', "")  # noqa: E731
            valid = f"IF(ISNUMBER({m.mid}),{m.mid}>0,FALSE)"
            sh.set(r, 4, None, X.Style(fmt=PRICE, bold=True, align="right"), formula=f'IF({valid},{m.mid},"–")')
            D_ = f"$D{r}"
            lohi = lambda f, m=m, D_=D_: f'IF(ISNUMBER({D_}),MAX(0,{f}({m.low},{D_},{m.high})),"–")'  # noqa: E731
            # nothing left at the low end is nil, not the middle
            sh.set(r, 3, None, X.Style(fmt=PRICE, align="right"), formula=f'IF({m.low}="n.m.",IF(ISNUMBER({D_}),0,"–"),{lohi("MIN")})')
            sh.set(r, 5, None, X.Style(fmt=PRICE, align="right"), formula=lohi("MAX"))
            sh.set(r, 6, None, X.Style(fmt=PCT, align="right"), formula=when(num(D_, P["close"]), f"ROUND({D_}/{P['close']}-1,3)", '"–"'))
            sh.set(r, 7, None, S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1), formula=f'IF(NOT(ISNUMBER({D_})),IF({have},"{quote(m.nil)}","Needs a price and a market value: type them on the DCF sheets"),IF($B{r}="{NO}","{quote(m.off)}","{quote(m.what)}"))')
            self.to(sh, r, m.sheet)
        z = a + n - 1
        r = z + 1
        for c in range(1, last + 1):
            sh.set(r, c, f"Today's price{', ' + day if day and S.priced else ''}" if c == 1 else None, S_TOTAL.but(fmt=PRICE, align="right" if c == 4 else None))
        sh.cells[(r, 4)].formula = when(num(P["close"]), P["close"], '"–"')
        sh.set(r, 7, None, S_TOTAL.but(size=10, bold=False, color=MUTED, align="left", indent=1),
               formula=f'COUNTIFS($B${a}:$B${z},"{YES}",$C${a}:$C${z},"<="&$D${r},$E${a}:$E${z},">="&$D${r})&" of the "&COUNTIFS($B${a}:$B${z},"{YES}",$D${a}:$D${z},">0")&" bars on the chart hold today\'s price"' if S.priced else '"Type its market value and price on the DCF sheets"')
        self.at[FIELD] = {"rows": f"{a}:{z}", "price": X.ref(r, 4, True)}
        self.placed = {m.label: a + i for i, m in enumerate(live)}
        r += 2
        if dead:
            S.sec(sh, r, "Not used for this company, and why", 1, last)
            r += 1
            for m in dead:
                sh.set(r, 1, m.label, S_LABEL)
                for c in range(2, last + 1):
                    sh.set(r, c, m.dead if c == 2 else None, S_NOTE.but(size=10, wrap=False, valign="center"))
                sh.merges.append(f"B{r}:{X.col_name(last)}{r}")
                r += 1
            r += 1
        shown = lambda q, col: f"IF(AND($B${q}=\"{YES}\",ISNUMBER($D${q})),${col}${q},\"\")"  # noqa: E731
        bars = [(f"$A${q}", f"$C${q}", shown(q, "D"), f"$E${q}") for q in range(a, z + 1)]
        self.floating(sh, "field", f"What each method gives a share ({self.px}): low, middle and high at these inputs. Red: today's price", bars, FIELD,
                      (4, 1), (1240, high), True)
        if self.kinds:
            S.sec(sh, r, "Which methods suit this kind of company", 1, last)
            r += 1
        for k, t in self.kinds:
            sh.set(r, 1, k, S_LABEL_B.but(valign="top"))
            S.b.para(sh, r, 2, last, t, S_TEXT)
            r += 1
        dcf = bool(S.found.get(D.FULL if self.full else D.BASIC))
        opens = "DCF and the scenarios' base open" if dcf and self.on_price else "DCF opens" if dcf else "scenarios' base opens" if self.on_price else ""
        self.notes(sh, r + 1, ["The low and high of a multiple are the peers' quartiles, or a tenth from either end of its own past. Of a DCF-like method, one point more and one point less on the rate. The sheets say how each is set.",
                               f"The {opens} at the growth today's price needs, so the middle starts on the price: it is there to be moved, not to agree." if opens else "",
                               "A method that comes to nil or less gives no price a share and leaves the chart. A bar far longer than the rest is cut short on the chart; its label has the whole range."], last)

    def stale(self) -> str:
        """The last filed year in words, where it closed more than eighteen months before the price's day; else nothing."""
        day, years = str(self.m.valuation.close.date or ""), self.b.years
        if not years or len(day) < 7:
            return ""
        try:
            end = datetime.strptime(years[-1], "%b %Y")
        except ValueError:
            return ""
        return years[-1] if (int(day[:4]) - end.year) * 12 + int(day[5:7]) - end.month > 18 else ""

    def to(self, sh: X.Sheet, r: int, name: str) -> None:
        there = any(s.name == name for s in self.book.sheets)
        sh.set(r, 8, name if there else None, S_LINK)
        if there:
            sh.links.append((f"H{r}", f"{X.quoted(name)}!A1", f"Go to {name}"))

    def suits(self) -> list[tuple[str, str]]:
        """What kind of company it is, by its own figures and industry, and the methods analysts lean on for one."""
        out, P, S = [], self.P, self.s
        if self.lender:
            out.append(("A lender or an insurer", "Look first at P/B beside its return on equity, the DCF on book value and, if it pays steadily, the dividend discount. EV, EBITDA and free cash flow say little for it."))
        profit = S.val(S.a("pl", "profit")) if self.full else None
        loss = (profit is not None and profit <= 0) or (self.full and P.get("profit") and (S.val(P["profit"]) or 0) <= 0)
        if loss:
            out.append(("A loss-maker", "P/E does not work without a profit. Look at EV/sales, EV/EBITDA if that is above nil, the DCF and the scenarios. The health checks matter more than usual."))
        if self.payer and (S.val(P.get("pay")) or 0) >= 0.25:
            out.append(("A dividend payer", "The dividend discount and its own past dividend yield tell you what the payouts alone are worth."))
        if self.b.h.family in CYCLICAL:
            out.append(("A cyclical company", "Its profit rises and falls with prices or orders, so one year's P/E misleads: lowest at the top of the cycle. Look at EV/EBITDA and P/B over many years, and the no-growth value of a normal year."))
        if any(m.label == "Sum of the parts" and not m.dead for m in self.methods):
            out.append(("More than one business", "The sum of the parts lets each business have its own multiple."))
        if not self.lender and not loss and self.b.h.family not in CYCLICAL:
            # ov r1 (Kite Realty, "A steady company" on one filed year): steady is said of three years and more of profit
            ps = [v for v in self.m.statements.lines.get("profit") or [] if v is not None and v.value is not None]
            out.insert(0, ("A steady company" if len(ps) >= 3 and all(v.value > 0 for v in ps) else "A company with a profit", "P/E and EV/EBITDA beside its peers and its own past, and the DCF, are the usual three. The others are cross-checks."))
        return out


_PREFIX = re.compile(r"^\s*(?:segment\b[\s:–-]*)?(?:\(?[a-z0-9]{1,2}[).:]\s*|[a-z0-9]\s*[-–(]\s*)*", re.I)
_OUT = re.compile(r"\b(inter[\s-]*segment|eliminat\w*|un-?allocat\w*|un-?allocable|total|consolidat\w*|discontinued|corporate cent\w+)\b", re.I)


def _part_name(name: str) -> str:
    """A segment's name without its list mark ("a) Paints", "Segment A - Paints", "Segment - A (Paints)")."""
    t = " ".join(str(name or "").split())
    out = _PREFIX.sub("", t, count=1).strip(" -–:")
    if out.endswith(")") and out.count(")") > out.count("("):
        out = out[:-1].strip()
    return out or t


def _part_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _part_name(name).lower().replace("&", "and"))


def _not_a_part(name: str) -> bool:
    return bool(_OUT.search(str(name or "")))


def _no_totals(got: dict[str, list]) -> dict[str, list]:
    """The parts without a line that is only two or more of the others added up (a group's own subtotal)."""
    out = dict(got)
    for k, v in got.items():
        head = v[0].split("-")[0].strip().lower()
        kids = [x for j, x in got.items() if j != k and x[0].lower().startswith(head + " -")]
        if len(kids) >= 2 and abs(sum(x[1] for x in kids) - v[1]) <= 0.02 * v[1]:
            out.pop(k)
    return out


def root(f, lo: float = D.GROWTH[0], hi: float = D.GROWTH[1]) -> float | None:
    """The growth a year between -20% and 60% (the DCF's own range) at which `f`, which rises with it, is nil; None where there is none."""
    a, b = f(lo), f(hi)
    if not isinstance(a, float) or not isinstance(b, float) or a > 0 or b < 0:
        return None
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return (lo + hi) / 2


def what(models: Models) -> dict[str, str]:
    """What each model's sheet is and when it is used, for the cover's list."""
    L = models.lender
    return {
        FIELD: "Start here. Every method on one page as a bar, beside today's price, with a yes or no for each.",
        INPUTS: "The figures the models share. Change one here and all of them move.",
        PEERS: "What companies of its kind trade at, and what that gives here. The most used method of all. Past deals: type your own.",
        OWN: "Its own past P/E and P/B on today's figures, for a steady company. And the multiple its return and growth can justify, and its PEG." if L else
             "Its own past multiples on today's figures, for a steady company. And the multiple its return and growth can justify, and its PEG.",
        FCFE: "The DCF from the shareholders' side: cash after interest and borrowings. For companies whose debt is steady.",
        DDM: "What its dividends alone are worth. For steady payers.",
        RI: "Book value plus what it earns above its cost. For companies whose books mean something and whose cash is lumpy.",
        ASSETS: "What its profit supports with no growth at all, and what its books hold. Floors to think from, most used for lenders and asset-heavy companies.",
        PARTS: "Each business at its own multiple, added up. For groups with unlike businesses.",
        LBO: "What a firm using borrowed money could pay. For steady cash and little debt.",
        CASES3: "Bear, base and bull side by side with your own weights, and which input moves the answer most.",
        HEALTH: "Where its return comes from, and whether it beats the cost of equity. The tests made for other companies are left out." if L else
                "Altman, Piotroski, DuPont and return against cost: is profit real, and is the balance sheet under strain?"}
