"""rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf and check that everything is given properly"): the two DCF sheets of a
company's Excel model, both filled in for every reader and both live.

"DCF (basic)", one printed page: the page's own calculator (frontend lib/dcf.ts `opening`), cell for cell: the latest year's sales, the free
cash flow margin of the last three years together, 12% a year, the inflation the central bank aims for after year ten, borrowings less cash. The
growth cells open at the one growth a year that makes the sum equal today's price, typed in as numbers, so a change to any yellow cell moves
the answer as it does on the page; the growth today's price needs is worked out beside them all the while.

"DCF (full)", the model an analyst builds: the filed years beside ten projected ones and the year that stands for all the years after, a row a
driver (sales growth, EBITDA margin, depreciation, tax, capital spending, working capital), each year a cell of its own; the build-up from sales
to free cash flow; the discount rate built from its parts; year-end or mid-year cash; the years after year ten by growth for good or an exit
multiple; three growth cases, the first being the growth today's price needs, solved live on Workings, so the sheet opens on the price; two
tables around the inputs; checks; two charts.

A lender or an insurer (its cash flow moves with its loans and deposits) has the same two sheets on book value: what the book earns above the
cost of equity, for ten years and after.

StratLab puts no value of its own on a share: both sheets open on today's price wherever a growth from -20% to 60% a year gives it. Where none
does, or a filed line a start needs is missing, a round number stands in and one sentence at the top says so: a sheet is never blank for want of
a line. The order of the fall-backs: EBITDA as filed, else sales times the stated operating margin, else depreciation plus 10% of sales; capital spending as filed,
else 1.2 times depreciation (never the change in fixed assets, which also counts companies bought and leases); free cash flow as filed, else cash from operations less that, else 5% of
sales. Only a company with no sales at all (or a lender with no book value) waits for a figure typed in the yellow cell."""
from __future__ import annotations

from ... import xlsx_book as X
from ...branding import public_text
from ...data_rules import growth_means
from ...xlsx_styles import (FACTOR, INK, INPUT_FILL, MONEY, MUTED, NUM2, PCT, PCT2, PRICE, S_FOOT, S_HEAD, S_HEAD_L, S_LABEL, S_LABEL_B, S_NOTE, S_OUT, S_SAY,
                            S_SECTION, S_SHARE, S_SUBTOTAL, S_TOTAL, S_YOURS, TIMES)
from ..model import ratios as RT

BASIC, FULL, WORK = "DCF (basic)", "DCF (full)", "Workings"
N = 10                                 # the years projected (frontend lib/dcf.ts DCF_YEARS)
GROWTH = (-0.2, 0.6)                   # the growth searched over: lib/dcf.ts GROWTH
ROUND_GROWTH, ROUND_MARGIN = 0.10, 0.05      # lib/dcf.ts's round starts: where no growth gives the price; where free cash flow was below nil
DISCOUNT_START = 0.12                  # the page's round rate
TERMINAL = {"IN": (0.04, "4%: the RBI's inflation aim"), "US": (0.02, "2%: the Fed's inflation aim")}
# the full model's round starts, a market each: risk-free rate, beta, equity risk premium, cost of debt, tax, and the range a filed cost of debt is
# taken in (outside it the year's interest and borrowings do not belong together)
RATES = {"IN": {"rf": 0.065, "beta": 1.0, "erp": 0.055, "debt": 0.09, "tax": 0.25, "debt_in": (0.04, 0.14)},
         "US": {"rf": 0.045, "beta": 1.0, "erp": 0.05, "debt": 0.055, "tax": 0.21, "debt_in": (0.02, 0.10)}}
ROUND = {"ebitda": 0.10, "dep": 0.03, "wc": 0.05, "roe": 0.14, "multiple": 10.0, "pb": 2.0}
TAX_IN, WC_IN, CAPEX_MOST, OWN_IN = (0.10, 0.40), (-0.10, 0.40), 0.60, (-0.10, 0.30)
SETTLED = 1.2                          # capital spending once it settles: depreciation and a fifth more
CASES = ("Price needs", "Own record", "My own")
TIMING = ("Year end", "Mid-year")
AFTER = ("Growth for good", "Exit multiple")
RATE_STEPS, FOREVER_STEPS, POINT_STEPS = (-0.02, -0.01, 0, 0.01, 0.02), (-0.01, -0.005, 0, 0.005, 0.01), (-0.02, -0.01, 0, 0.01, 0.02)
STEPS = 40                             # halvings of the growth's range: 80 points / 2^40
OK, CHECK = "OK", "Check"
GREEN, AMBER = "2E7D32", "B45309"
CENTER = S_YOURS.but(align="center")


def next_years(label: str, n: int = N) -> list[str]:
    """"Mar 2026" -> ["Mar 2027", ...]; "Year 1" ... when the label is no month and year."""
    parts = str(label or "").split()
    if len(parts) >= 2 and parts[1].isdigit():
        return [f"{parts[0]} {int(parts[1]) + i}" for i in range(1, n + 1)]
    return [f"Year {i}" for i in range(1, n + 1)]


def num(*refs: str | None) -> str:
    """The test that every cell named holds a number."""
    xs = [f"ISNUMBER({r})" for r in refs if r]
    return xs[0] if len(xs) == 1 else f"AND({','.join(xs)})"


def when(cond: str, then: str, other: str = '""') -> str:
    return f"IF({cond},{then},{other})"


def link(src: str | None) -> str | None:
    return None if src is None else f'IF(ISNUMBER({src}),{src},"")'


def signed(ref: str, step: float) -> str:
    return f"{ref}{step:+g}" if step else ref


class Sheets:
    """The DCF sheets and their Workings, on a company workbook's builder `b` (workbook._Builder): its book, the statement cells it placed, the
    Valuation sheet's price and market value."""

    def __init__(self, b) -> None:
        self.b, self.m, self.region = b, b.m, b.region if b.region in RATES else "IN"
        self.book, self.unit, self.px = b.book, b.unit, b.px
        self.rates = RATES[self.region]
        self.basis = "book" if b.book_based else "cash"
        self.i_last = len(b.years) - 1
        self.run = b.run_of_years()                          # the filed years up to the latest with none missing between (positions in b.years)
        self.hist = self.run[-5:]
        self.market = b.market
        filed = str(self.m.header.currency or "")            # the page's own rule (dcf_inputs.CURRENCY)
        self.priced = bool(self.val(self.market.get("cap")) and self.val(self.market.get("close")))
        self.mixed = bool(filed) and filed != ("USD" if b.region == "US" else "INR")
        if self.mixed:
            self.market, self.priced = {}, False
            self.px = b.filed_px                             # the price it asks for and the answer it gives are in the accounts' money
        self.basic: dict[str, str] = {}                      # the cells of each sheet, by name (tests and Workings read them)
        self.full: dict[str, str] = {}
        self.say_cells: list[tuple] = []                     # each sheet's first sentence, written once the searches are done
        self.said: list[str] = []                            # the round numbers a sheet starts from, in words

    # ---------- small helpers ----------
    def start(self) -> tuple[str | None, str]:
        """rel225: (the sales the cash sheets start from, the period in words): the last four quarters' where they are filed after the year, else the year's."""
        ttm = self.market.get("ttm_sales") or (self.b.market.get("ttm_sales") if self.mixed else None)
        if self.i_last >= 0 and self.val(ttm):
            return ttm, f"12 months to {self.m.newest.to}"
        return self.a("pl", "sales"), f"year to {self.b.years[-1]}" if self.b.years else ""

    def owed(self) -> tuple[str | None, str | None, str]:
        """rel225: (borrowings, cash with its short-term investments, the balance sheet's date): the newest filed, all of one date, else the year's."""
        d, c, s = (self.b.market.get(k) for k in ("debt_now", "cash_now", "sti_now"))
        if self.i_last >= 0 and self.val(d) is not None and self.val(c) is not None:
            return d, f"({c}+{s})" if s and self.val(s) else c, self.m.newest.at
        return self.a("bs", "borrowings"), self.a("bs", "cash"), ""

    def holds(self, ref: str | None) -> bool:
        """Whether every cell a reference (or a sum of two) names holds a number."""
        return bool(ref) and all(self.val(x) is not None for x in ref.strip("()").split("+"))

    def a(self, key: str, line: str, i: int | None = None) -> str | None:
        """The statement cell of a line in year position `i` (the latest when None), as another sheet names it; None when the line is not printed."""
        if self.i_last < 0:
            return None
        return self.b.a(key, line, self.b.C0 + (self.i_last if i is None else i), True)

    def val(self, ref: str | None):
        """The number a cell holds now (a filed figure, or a formula worked out), None when it holds none."""
        if not ref:
            return None
        sheet, _, at = ref.rpartition("!")
        m = X._CELL.fullmatch(at)
        v = X.Evaluator(self.book).cell(sheet[1:-1].replace("''", "'"), int(m.group(2)), X.col_index(m.group(1)))
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def there(self, sheet: str, cell: str) -> str:
        return f"{X.quoted(sheet)}!{cell}"

    def sec(self, sh: X.Sheet, row: int, title: str, c1: int, c2: int) -> int:
        for c in range(c1, c2 + 1):
            sh.set(row, c, title if c == c1 else None, S_SECTION)
        sh.heights[row] = 18
        return row + 1

    def pair(self, sh: X.Sheet, row: int, c1: int, c2: int, label: str, value=None, formula: str | None = None, style: X.Style = X.PLAIN,
             bold: bool = False, border: str | None = None, fill: str | None = None) -> str:
        """A label (merged from column c1 to the one before c2) and its figure in column c2; the figure's fixed cell. An answer still waiting for a figure
        the reader has to type shows a dash, never nothing."""
        if style.fill != INPUT_FILL:
            style = style.but(align=style.align or "right")
            if formula and formula.endswith(',"")'):
                formula = formula[:-3] + '"–")'
        lab = (S_LABEL_B if bold else S_LABEL).but(border=border, fill=fill)
        for c in range(c1, c2):
            sh.set(row, c, public_text(label) if c == c1 else None, lab)
        if c2 - c1 > 1:
            sh.merges.append(f"{X.col_name(c1)}{row}:{X.col_name(c2 - 1)}{row}")
        sh.set(row, c2, value, style, formula=formula)
        return X.ref(row, c2, True)

    def words(self, sh: X.Sheet, row: int, c1: int, c2: int, text: str | None = None, formula: str | None = None, style: X.Style = S_SAY,
              longest: str = "") -> int:
        """A sentence across columns c1 to c2, its row tall enough for it."""
        for c in range(c1, c2 + 1):
            sh.set(row, c, public_text(text) if c == c1 and text else None, style, formula=formula if c == c1 else None)
        sh.merges.append(f"{X.col_name(c1)}{row}:{X.col_name(c2)}{row}")
        wide = sum(sh.widths.get(c, 9) for c in range(c1, c2 + 1)) * (1.12 if (style.size or 11) >= 11 else 1.25)
        lines = -(-len(text or longest) // max(10, int(wide)))
        sh.heights[row] = max(18 if style is S_SAY else 14, (15 if style is S_SAY else 13.5) * lines + (5 if style is S_SAY else 1))
        return row + 1

    def at_share(self, equity: str, cap: str, price: str) -> str:
        """A table's cell: a share's figure from the whole's, or the whole's until a market value and a price are there (none stored: the reader's to type)."""
        return f"({equity})/{cap}*{price}" if self.priced else f"IF({num(cap, price)},({equity})/{cap}*{price},{equity})"

    def table_title(self, sh: X.Sheet, row: int, cap: str, price: str, words: str) -> None:
        if not self.priced:
            sh.cells[(row, 1)].value = None
            sh.cells[(row, 1)].formula = f'IF({num(cap, price)},"A share ({self.px}) {words}","All its shares together ({self.unit}) {words}")'

    def notes(self, sh: X.Sheet, row: int, last: int, items: list[str]) -> int:
        row = self.sec(sh, row, "Notes", 1, last)
        for t in items:
            if t:
                row = self.words(sh, row, 1, last, t, style=S_FOOT)
        return row

    def open_sheet(self, name: str, tab: str, title: str, sub: str, last: int) -> X.Sheet:
        sh = self.book.sheet(name, tab)
        sh.grid = False
        self.b.band(sh, f"{self.b.h.name} ({self.b.h.symbol}): {title}", sub, last)
        return sh

    def issued_note(self) -> str:
        """rel207: as the deck's page says it (docs/sections/assumes.py), where the years of growth hold a merger or a large issue."""
        got = RT.share_jumps(self.m.statements)
        return "" if not got else (f"New shares were issued in the year to {' and '.join(got[-2:])} (a merger or a large issue): the growth over "
                                   "windows holding it is of the whole company, faster than a share's.")

    def own_growth(self) -> tuple[str | None, str, int]:
        """The growth a year the company delivered over the longest run of filed years up to five: (formula, "Mar 2021 to Mar 2026", years)."""
        key, line = ("bs", "net_worth") if self.basis == "book" else ("pl", "sales")
        span = min(5, len(self.run) - 1)
        while span >= 1:
            a, z = self.a(key, line, self.i_last - span), self.a(key, line)
            if (self.val(a) or 0) > 0 and (self.val(z) or 0) > 0:
                return (f'IF({num(a, z)},IF(AND({a}>0,{z}>0),({z}/{a})^(1/{span})-1,"n.m."),"")',
                        f"{self.b.years[self.i_last - span]} to {self.b.years[self.i_last]}", span)
            span -= 1
        return None, "", 0

    # ---------- the sheets ----------
    def build(self) -> None:
        self.basic_book() if self.basis == "book" else self.basic_cash()
        if self.i_last >= 0:
            self.full_sheet()
        else:                                                # no filed year: Workings holds the basic sheet's search alone
            self.R = {**self.R, "search": 8}
        self.workings()
        # the basic sheet's two growth cells open at the growth today's price needs, typed as numbers (as the page's calculator opens)
        g = self.val(self.there(WORK, self.basic["need"].rpartition("!")[2])) if self.basic.get("need") else None
        sh = self.book.get(BASIC)
        for k in ("g1", "g2"):
            m = X._CELL.fullmatch(self.basic[k])
            sh.cells[(int(m.group(2)), X.col_index(m.group(1)))].value = ROUND_GROWTH if g is None else g
            if g is None:
                sh.cells[(int(m.group(2)), 3)].value = "A round number: none gives the price" if self.priced else "A round number"

    # ---------- the basic sheet ----------
    def basic_frame(self, title: str, sub: str) -> tuple[X.Sheet, int]:
        last = N + 1
        sh = self.open_sheet(BASIC, "548235", title, sub, last)
        sh.width(1, 40)
        for c in range(2, last + 1):
            sh.width(c, 11.5)
        sh.one_page = True
        self.b.same.setdefault(BASIC, []).append((2, last))
        return sh, last

    def market_pairs(self) -> tuple[str | None, str | None, str]:
        cap, close = self.market.get("cap"), self.market.get("close")
        if self.mixed:                                       # its market value is in one currency and its accounts in another: never set against each other
            return None, None, ""
        return cap if self.val(cap) else None, close if self.val(close) else None, self.b.day(self.m.valuation.close.date)

    def put_input(self, sh: X.Sheet, row: int, label: str, fmt: str, note: str, value=None, formula: str | None = None, note_to: int = 5) -> str:
        """An input: its label, its yellow cell, and where it starts from in a few words beside it."""
        at = self.pair(sh, row, 1, 2, label, value, formula, S_YOURS.but(fmt=fmt))
        for c in range(3, note_to + 1):
            sh.set(row, c, public_text(note) if c == 3 else None, S_NOTE.but(size=10, wrap=False, valign="center", align="left", indent=1))
        sh.merges.append(f"C{row}:{X.col_name(note_to)}{row}")
        self.b.input_rows.append((sh.name, row))
        return at

    def basic_cash(self) -> None:
        b, B = self.b, self.basic
        sh, last = self.basic_frame("DCF, basic", f"{self.unit} unless a row says otherwise. Yellow cells are yours to change; everything else follows. "
                                                    "Arithmetic on your inputs, not a forecast and not advice.")
        years = b.years[-5:]
        i0 = len(b.years) - len(years)
        yl = b.years[-1] if b.years else ""
        # the filed record first in the working, last on the page: the margin's years are read from it
        fc = {i: self.a("cf", "fcf", i) for i in range(i0, i0 + len(years))}
        sl = {i: self.a("pl", "sales", i) for i in range(i0, i0 + len(years))}
        used = [i for i in fc if (self.val(sl[i]) or 0) > 0 and self.val(fc[i]) is not None][-3:]
        f_sum = sum(self.val(fc[i]) for i in used)
        row = 5
        self.sec(sh, row, "Your inputs", 1, 5)
        self.sec(sh, row, "What it comes to", 7, last)
        cap, close, day = self.market_pairs()
        tg, tg_words = TERMINAL[self.region]
        rec = 35                                             # the filed record's first row (its header)
        col = {i: 2 + k for k, i in enumerate(fc)}
        if used:
            ss, ff = (",".join(X.ref(rec + d, col[i], True) for i in used) for d in (1, 2))
            margin = f"IF(SUM({ff})>0,ROUND(SUM({ff})/SUM({ss}),3),{ROUND_MARGIN})"
        span = "" if not used else b.years[used[0]] if len(used) == 1 else f"{b.years[used[0]]} to {b.years[used[-1]]} together"
        sales0, since = self.start()
        B["s0"] = self.put_input(sh, 6, f"Sales, {since}" if since else "Sales, latest year", MONEY, "As filed" if self.val(sales0) else "Type its yearly sales here",
                                 formula=link(sales0) if self.val(sales0) else None)
        self.margin_filed, self.margin_below = bool(used) and f_sum > 0, bool(used) and f_sum <= 0          # val248: the other models start from it too
        if used and f_sum > 0:
            words = f"As filed, {span}"
        elif used:
            words = "A round number: it was below nil"
            self.said.append(f"Its free cash flow was below nil in {span}, so the margin starts at a round 5% of sales.")
        else:
            words = "A round number: none is filed"
            self.said.append("Its yearly free cash flow isn't in the stored filings, so the margin starts at a round 5% of sales.")
        B["m"] = self.put_input(sh, 7, "Free cash flow, share of sales", PCT, words, None if used else ROUND_MARGIN, margin if used else None)
        B["g1"] = self.put_input(sh, 8, "Sales growth a year, years 1 to 5", PCT, "Opens at what today's price needs")
        B["g2"] = self.put_input(sh, 9, "Sales growth a year, years 6 to 10", PCT, "Opens at the same")
        B["r"] = self.put_input(sh, 10, "Discount rate", PCT, "A round number: the return you want", DISCOUNT_START)
        B["tg"] = self.put_input(sh, 11, "Growth for good after year ten", PCT, tg_words, tg)
        debt, cash, held = self.owed()
        hd, hc = self.val(debt) is not None, self.holds(cash)
        nd = f"{debt}-{cash}" if hd and hc else debt if hd else f"-{cash}" if hc else None
        B["nd"] = self.put_input(sh, 12, "Borrowings less cash", MONEY, (f"As filed, {held}" + (", short-term investments counted as cash" if cash.startswith("(") else "") if held else "As filed") if hd and hc else "Borrowings alone: cash isn't filed here" if hd else
                                 "Cash alone: borrowings aren't filed here" if hc else "Neither is filed here: nil", None if nd else 0, nd)
        self.market_inputs(sh, 13, cap, close, day)
        s0, mg, g1, g2, r, tgc, ndc, capc, pr = (B[k] for k in ("s0", "m", "g1", "g2", "r", "tg", "nd", "cap", "close"))
        # the ten years, across
        head = 18
        self.sec(sh, head - 1, "The next ten years", 1, last)
        sh.set(head, 1, "Year to", S_HEAD_L)
        for t, y in enumerate(next_years(yl), 1):
            sh.set(head, 1 + t, y, S_HEAD.but(align="right"))
        rows = {k: head + 1 + i for i, k in enumerate(("g", "s", "f", "d", "pv"))}
        for k, lab, st in (("g", "Sales growth", S_LABEL), ("s", "Sales", S_LABEL), ("f", "Free cash flow", S_LABEL_B),
                           ("d", "Discount factor", S_LABEL), ("pv", "Free cash flow, worth today", S_LABEL_B.but(**_total()))):
            sh.set(rows[k], 1, lab, st)
        for t in range(1, N + 1):
            c = 1 + t
            at = lambda k, c=c: X.ref(rows[k], c)  # noqa: E731
            before = s0 if t == 1 else X.ref(rows["s"], c - 1)
            sh.set(rows["g"], c, None, X.Style(fmt=PCT, color=MUTED), formula=g1 if t <= 5 else g2)
            sh.set(rows["s"], c, None, X.Style(fmt=MONEY), formula=when(num(before), f"{before}*(1+{at('g')})"))
            sh.set(rows["f"], c, None, X.Style(fmt=MONEY, bold=True), formula=when(num(at("s")), f"{at('s')}*{mg}"))
            sh.set(rows["d"], c, None, X.Style(fmt=FACTOR, color=MUTED), formula=f"1/(1+{r})^{t}")
            sh.set(rows["pv"], c, None, S_TOTAL.but(fmt=MONEY), formula=when(num(at("f")), f"{at('f')}*{at('d')}"))
        ends = lambda k: f"{X.ref(rows[k], 2)}:{X.ref(rows[k], last)}"  # noqa: E731
        f10, d10 = X.ref(rows["f"], last), X.ref(rows["d"], last)
        P = lambda i, *a, **k: self.pair(sh, 6 + i, 7, last, *a, **k)  # noqa: E731
        B["pv"] = P(0, "Ten years of free cash flow, worth today", formula=when(num(s0), f"SUM({ends('pv')})"), style=X.Style(fmt=MONEY))
        B["tv"] = P(1, "The years after them, worth today", formula=when(num(f10), f'IF({r}>{tgc},{f10}*(1+{tgc})/({r}-{tgc})*{d10},"n.m.")'), style=X.Style(fmt=MONEY))
        B["ev"] = P(2, "The whole business", formula=when(num(B["pv"], B["tv"]), f"{B['pv']}+{B['tv']}"), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        P(3, "Take off borrowings less cash", formula=when(num(ndc), ndc, "0"), style=X.Style(fmt=MONEY))
        B["eq"] = P(4, "All its shares together", formula=when(num(B["ev"]), f"{B['ev']}-{ndc}"), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        self.share_pairs(P, 5, B, "the business", "tv", "ev")

        def equity(rr: str, tt: str) -> str:
            pvs = f"SUMPRODUCT({X.ref(rows['f'], 2, True)}:{X.ref(rows['f'], last, True)}/(1+{rr})^{self.there(WORK, '$C$5:$L$5')})"
            return f"{pvs}+{X.ref(rows['f'], last, True)}*(1+{tt})/({rr}-{tt})/(1+{rr})^{N}-{ndc}"
        self.lower(sh, 25, last, "sales", "Sales growth", equity, "Discount rate", rec, years, i0,
                   (("Sales", sl, MONEY, S_LABEL), ("Free cash flow", fc, MONEY, S_LABEL_B)), "Free cash flow, share of sales")
        self.basic_notes(sh, rec + 5, last, [
            "Free cash flow is cash from operations less capital spending, both as filed.",
            "The years after year ten: that year's free cash flow grown once at the growth for good, over the discount rate less that growth."])
        self.basic_say(sh, last, "sales")

    def market_inputs(self, sh: X.Sheet, row: int, cap: str | None, close: str | None, day: str) -> None:
        B = self.basic
        B["cap"] = self.put_input(sh, row, "Today's market value", MONEY, f"At {day}" if cap and day else "Stored" if cap else "Not stored just now: type it here", formula=link(cap))
        B["close"] = self.put_input(sh, row + 1, f"Today's price ({self.px})", PRICE, f"Last close, {day}" if close and day else "Stored" if close else "Not stored just now: type it here",
                                    formula=link(close))

    def share_pairs(self, P, i: int, S: dict, whole: str, tail: str, of: str) -> None:
        """The last rows of an answer's block: the shares, a share, today's price and the two set against each other."""
        cap, pr = S["cap"], S["close"]
        S["n"] = P(i, f"Shares ({'crore' if self.region == 'IN' else 'million'}): market value over price", formula=when(num(cap, pr), f'IF({pr}>0,{cap}/{pr},"")'),
                   style=X.Style(fmt=NUM2))
        S["share"] = P(i + 1, f"A share at these inputs ({self.px})", formula=when(num(S["eq"], S["n"]), f'IF({S["n"]}>0,{S["eq"]}/{S["n"]},"")'),
                       style=S_OUT.but(fmt=PRICE, align="right"), bold=True, border="top", fill=S_OUT.fill)
        P(i + 2, f"Today's price ({self.px})", formula=link(pr), style=X.Style(fmt=PRICE))
        S["gap"] = P(i + 3, "Your figure over today's price", formula=when(num(S["share"], pr), f"ROUND({S['share']}/{pr}-1,6)"), style=X.Style(fmt=PCT))
        S["after"] = P(i + 4, f"Of {whole}, from after year ten", formula=when(num(S[tail], S[of]), f'IF({S[of]}>0,{S[tail]}/{S[of]},"n.m.")'),
                       style=X.Style(fmt=PCT, align="right"))

    def lower(self, sh: X.Sheet, row: int, last: int, line: str, what: str, equity, rate_word: str, rec: int, years: list, i0: int, filed: tuple, share: str) -> None:
        """The basic sheet's lower half: the table around the reader's inputs, the growth the price needs beside the growth delivered, the record."""
        B = self.basic
        cap, pr, r, tgc = B["cap"], B["close"], B["r"], B["tg"]
        self.sec(sh, row, f"A share ({self.px}) at rates around yours", 1, 6)
        self.sec(sh, row, f"{what} a year: asked and delivered", 8, last)
        sh.set(row + 1, 1, f"{rate_word} down, growth for good across", S_HEAD_L)
        for j, d in enumerate(FOREVER_STEPS):
            sh.set(row + 1, 2 + j, None, S_HEAD.but(fmt="0.0%", align="right"), formula=signed(tgc, d))
        for i, d in enumerate(RATE_STEPS):
            q = row + 2 + i
            sh.set(q, 1, None, X.Style(fmt="0.0%", bold=True, align="right"), formula=signed(r, d))
            for j, e in enumerate(FOREVER_STEPS):
                rr, tt = f"$A{q}", f"{X.col_name(2 + j)}${row + 1}"
                sh.set(q, 2 + j, None, X.Style(fmt=PRICE, align="right", bold=not d and not e, fill=S_OUT.fill if not d and not e else None),
                       formula=when(num(cap, pr, B["eq"]) if self.priced else num(B["eq"]), f'IF({rr}>{tt},{self.at_share(equity(rr, tt), cap, pr)},"n.m.")'))
        self.table_title(sh, row, cap, pr, "at rates around yours")
        B["mid"] = X.ref(row + 4, 4, True)
        q = row + 1
        B["need_here"] = self.pair(sh, q, 8, last, "Today's price needs, at these inputs", formula=None, style=S_OUT.but(fmt=PCT, align="right"), bold=True)
        q += 1
        for yrs in (3, 5, 10):
            g = self.b.at_growth.get((("net_worth" if line == "book" else line), yrs))
            if g is None or self.val(g[0]) is None:
                continue
            self.pair(sh, q, 8, last, f"It delivered, {g[1]}", formula=link(g[0]), style=X.Style(fmt=PCT))
            q += 1
        got = self.own_growth()
        if q == row + 2 and got[0]:
            self.pair(sh, q, 8, last, f"It delivered, {got[1]}", formula=got[0], style=X.Style(fmt=PCT, align="right"))
            q += 1
        if q == row + 2:
            self.words(sh, q, 8, last, "Fewer than two years are filed here, so there is no growth to set beside it.", style=S_FOOT)
        # what it filed
        self.sec(sh, rec - 1, "What it filed", 1, last)
        sh.set(rec, 1, "Year to", S_HEAD_L)
        for c in range(2, last + 1):
            sh.set(rec, c, years[c - 2] if c - 2 < len(years) else None, S_HEAD.but(align="right"))
        if not years:
            self.words(sh, rec + 1, 1, last, "No yearly figures are stored for the company yet.", style=S_FOOT)
            return
        for d, (lab, refs, fmt, st) in enumerate(filed, 1):
            sh.set(rec + d, 1, lab, st)
            for k, i in enumerate(refs):
                if self.val(refs[i]) is not None:
                    sh.set(rec + d, 2 + k, None, X.Style(fmt=fmt, bold=st.bold), formula=link(refs[i]))
        if share:
            sh.set(rec + 3, 1, share, S_SHARE)
            for k, i in enumerate(filed[0][1]):
                a, z = X.ref(rec + 2, 2 + k), X.ref(rec + 1, 2 + k)
                if self.val(filed[1][1][i]) is not None and (self.val(filed[0][1][i]) or 0) > 0:
                    sh.set(rec + 3, 2 + k, None, S_SHARE.but(fmt=PCT, align="right"), formula=when(num(a, z), f'IF({z}>0,{a}/{z},"n.m.")'))

    def basic_notes(self, sh: X.Sheet, row: int, last: int, items: list[str]) -> None:
        self.notes(sh, row, last, [*items, self.issued_note(), growth_means("cash", book=self.basis == "book"), "Your inputs, your answer: StratLab puts no value on any share. A point on either rate moves the result a lot. "
                                                               "The full sheet builds the same sum from its parts."])

    def basic_say(self, sh: X.Sheet, last: int, what: str) -> None:
        """The sheet's first sentence: that it opens on today's price, or the round numbers it starts from and why."""
        head = f"It opens at the {what} growth that makes the sum equal today's price. Change any yellow cell to your own view and the answer follows."
        self.say_cells.append((BASIC, last, head, list(self.said), what))
        self.said = []

    def write_say(self, name: str, last: int, head: str, said: list[str], what: str, found: bool, priced: bool, based: bool, full: bool = False) -> None:
        sh = self.book.get(name)
        base = "book value" if what == "book value" else "yearly sales"
        if not based:
            text = f"Its {base} {'is' if what == 'book value' else 'are'}n't in the stored filings. Type a figure in the first yellow cell and the sheet works itself out."
        elif not priced and self.mixed:
            text = (f"It files its accounts in {self.m.header.currency} and its share trades in {'dollars' if self.region == 'US' else 'rupees'}, so the two are not set against each other here. "
                    f"Type its market value and its price in {self.m.header.currency} in the yellow cells; until then the {what} growth is a round 10% a year.")
        elif not priced and found and self.val(self.market.get("cap")):
            # ov r1 (Kite Realty: "the sales growth starts at a round 10% a year" over a cell of 37.2%): the growth is found from the market value; the
            # price only turns the answer into a share's
            text = (f"It opens at the {what} growth that makes the sum equal today's market value. Change any yellow cell to your own view and the answer "
                    "follows. Today's price isn't stored just now: type it in its yellow cell to see a share's figure against it.")
        elif not priced:
            gone = [w for w, k in (("market value", "cap"), ("price", "close")) if not self.val(self.market.get(k))]
            text = (f"Today's {' and '.join(gone)} {'is' if len(gone) == 1 else 'are'}n't stored just now, so the {what} growth starts at a round 10% a year. Type "
                    f"{'it in its yellow cell' if len(gone) == 1 else 'both in their yellow cells'} to see a share's figure against the price.")
        elif found:
            text = head
        else:
            text = (f"No {what} growth from -20% to 60% a year gives today's price at these inputs, so the growth starts at a round 10% a year: a starting number, "
                    "not a view. Change any yellow cell to your own.")
        self.words(sh, 3, 1, last, " ".join([text, *said]))

    def basic_book(self) -> None:
        b, B = self.b, self.basic
        sh, last = self.basic_frame("DCF, basic, on book value",
                                    f"{self.unit} unless a row says otherwise. Yellow cells are yours to change; everything else follows. Arithmetic on your inputs, "
                                    "not a forecast and not advice.")
        years = b.years[-5:]
        i0 = len(b.years) - len(years)
        yl = b.years[-1] if b.years else ""
        nw = {i: self.a("bs", "net_worth", i) for i in range(i0, i0 + len(years))}
        ro = {i: self.a("rt", "roe", i) for i in nw}
        used = [i for i in ro if self.val(ro[i]) is not None]
        self.sec(sh, 5, "Your inputs", 1, 5)
        self.sec(sh, 5, "What it comes to", 7, last)
        cap, close, day = self.market_pairs()
        tg, tg_words = TERMINAL[self.region]
        rec = 35
        formula, words = self.book_today()
        B["s0"] = self.put_input(sh, 6, f"Book value, {yl}" if yl else "Book value, latest year", MONEY, words, formula=formula)
        mean = sum(self.val(ro[i]) for i in used) / len(used) if used else 0
        col = {i: 2 + k for k, i in enumerate(ro)}
        if mean > 0:
            cells = ",".join(X.ref(rec + 2, col[i], True) for i in used)
            B["m"] = self.put_input(sh, 7, "Return on equity (ROE)", PCT, f"As filed, {len(used)}-year average" if len(used) > 1 else f"As filed, {b.years[used[0]]}",
                                    formula=f"ROUND(AVERAGE({cells}),3)")
        else:
            B["m"] = self.put_input(sh, 7, "Return on equity (ROE)", PCT, "A round number: " + ("it was below nil" if used else "none is filed"), ROUND["roe"])
            self.said.append(f"Its return on equity {'was below nil' if used else 'is not in the stored filings'}, so it starts at a round 14%.")
        B["g1"] = self.put_input(sh, 8, "Book value growth a year, years 1 to 5", PCT, "Opens at what today's price needs")
        B["g2"] = self.put_input(sh, 9, "Book value growth a year, years 6 to 10", PCT, "Opens at the same")
        B["r"] = self.put_input(sh, 10, "Cost of equity (discount rate)", PCT, "A round number: the return you want", DISCOUNT_START)
        B["tg"] = self.put_input(sh, 11, "Growth for good after year ten", PCT, tg_words, tg)
        self.market_inputs(sh, 12, cap, close, day)
        s0, roe, g1, g2, r, tgc = (B[k] for k in ("s0", "m", "g1", "g2", "r", "tg"))
        head = 18
        self.sec(sh, head - 1, "The next ten years", 1, last)
        sh.set(head, 1, "Year to", S_HEAD_L)
        for t, y in enumerate(next_years(yl), 1):
            sh.set(head, 1 + t, y, S_HEAD.but(align="right"))
        rows = {k: head + 1 + i for i, k in enumerate(("g", "s", "p", "f", "pv"))}
        for k, lab, st in (("g", "Book value growth", S_LABEL), ("s", "Book value at the year's start", S_LABEL), ("p", "Profit: ROE on it", S_LABEL),
                           ("f", "Profit above the cost of equity", S_LABEL_B), ("pv", "That, worth today", S_LABEL_B.but(**_total()))):
            sh.set(rows[k], 1, lab, st)
        for t in range(1, N + 1):
            c = 1 + t
            at = lambda k, c=c: X.ref(rows[k], c)  # noqa: E731
            sh.set(rows["g"], c, None, X.Style(fmt=PCT, color=MUTED), formula=g1 if t <= 5 else g2)
            sh.set(rows["s"], c, None, X.Style(fmt=MONEY), formula=link(s0) if t == 1 else when(num(X.ref(rows["s"], c - 1)), f"{X.ref(rows['s'], c - 1)}*(1+{X.ref(rows['g'], c - 1)})"))
            sh.set(rows["p"], c, None, X.Style(fmt=MONEY), formula=when(num(at("s")), f"{at('s')}*{roe}"))
            sh.set(rows["f"], c, None, X.Style(fmt=MONEY, bold=True), formula=when(num(at("s")), f"{at('p')}-{at('s')}*{r}"))
            sh.set(rows["pv"], c, None, S_TOTAL.but(fmt=MONEY), formula=when(num(at("f")), f"{at('f')}/(1+{r})^{t}"))
        ends = f"{X.ref(rows['pv'], 2)}:{X.ref(rows['pv'], last)}"
        s10 = f"{X.ref(rows['s'], last, True)}*(1+{X.ref(rows['g'], last, True)})"
        P = lambda i, *a, **k: self.pair(sh, 6 + i, 7, last, *a, **k)  # noqa: E731
        P(0, "Book value today", formula=link(s0), style=X.Style(fmt=MONEY))
        B["pv"] = P(1, "Ten years above the cost of equity, worth today", formula=when(num(s0), f"SUM({ends})"), style=X.Style(fmt=MONEY))
        B["tv"] = P(2, "The years after them, worth today", formula=when(num(s0), f'IF({r}>{tgc},{s10}*({roe}-{r})/({r}-{tgc})/(1+{r})^{N},"n.m.")'), style=X.Style(fmt=MONEY))
        B["eq"] = P(3, "All its shares together", formula=when(num(s0, B["pv"], B["tv"]), f"{s0}+{B['pv']}+{B['tv']}"), style=S_SUBTOTAL.but(fmt=MONEY), bold=True, border="top")
        self.share_pairs(P, 4, B, "that sum", "tv", "eq")

        def equity(rr: str, tt: str) -> str:
            starts = f"{X.ref(rows['s'], 2, True)}:{X.ref(rows['s'], last, True)}"
            return (f"{s0}+({roe}-{rr})*(SUMPRODUCT({starts}/(1+{rr})^{self.there(WORK, '$C$5:$L$5')})+{s10}/({rr}-{tt})/(1+{rr})^{N})")
        self.lower(sh, 25, last, "book", "Book value growth", equity, "Cost of equity", rec, years, i0,
                   (("Book value (net worth)", nw, MONEY, S_LABEL), ("Return on equity (ROE)", ro, PCT, S_LABEL_B)), "")
        self.basic_notes(sh, rec + 4, last, [
            "A bank, a lender or an insurer isn't valued on free cash flow: its cash moves with its loans, deposits and policies. This sum starts from its book value and adds what "
            "the book earns above the cost of equity.",
            "The years after year ten: the next year's profit above the cost of equity, over the cost of equity less the growth for good."])
        self.basic_say(sh, last, "book value")

    def book_today(self) -> tuple[str | None, str]:
        """The latest book value: as filed, else today's market value over the stated P/B, else the profit at a round return, else the reader's to type."""
        nw = self.a("bs", "net_worth")
        if self.val(nw):
            return link(nw), "As filed"
        cap, pb = self.market.get("cap"), self.market.get("pb")
        if self.val(cap) and (self.val(pb) or 0) > 0:
            return f'IF({num(cap, pb)},{cap}/{pb},"")', "Market value over the stated P/B"
        profit = self.a("pl", "profit")
        if (self.val(profit) or 0) > 0:
            self.said.append("Its book value isn't in the stored filings: it starts at the profit a 14% return would give, a round starting number.")
            return f"{profit}/{ROUND['roe']}", "Its profit at a round 14% return"
        return None, "Type its book value here"

    # ---------- the full sheet ----------
    def full_sheet(self) -> None:
        b, F = self.b, self.full
        cash = self.basis == "cash"
        h = len(self.hist)
        H0, P0 = 3, 3 + h
        P1, T = P0 + N - 1, P0 + N
        last = max(T, 14)
        F.update(h=h, P0=P0, T=T)
        sh = self.open_sheet(FULL, "375623", "DCF, full" if cash else "DCF, full, on book value",
                             f"{self.unit} unless a row says otherwise. Yellow cells are yours to change; black cells are formulas. Arithmetic on your inputs, not a "
                             "forecast and not advice.", last)
        sh.width(1, 38)
        sh.width(2, 19)
        for c in range(3, last + 1):
            sh.width(c, 10.5)
        self.b.same.setdefault(FULL, []).append((3, last))
        n1 = self.choices(sh, cash)
        n2 = self.rate_block(sh, cash)
        self.head_rows = 6 + max(n1, n2, 12 if cash else 10) + 1
        years = [b.years[i] for i in self.hist]
        row = self.head_rows
        # the years' two bands, and their header
        self.sec(sh, row, "Assumptions, a year at a time", 1, 2)
        for c1, c2, t in ((H0, P0 - 1, "As filed"), (P0, P1, "The next ten years"), (T, T, "After")):
            for c in range(c1, c2 + 1):
                sh.set(row, c, t if c == c1 else None, S_SECTION.but(align="center"))
            if c2 > c1:
                sh.merges.append(f"{X.ref(row, c1)}:{X.ref(row, c2)}")
        self.year_head(sh, row + 1, "Change the first year and the rest follow", "Starts at", years, H0, P0, T)
        F["head"] = row + 1
        row = self.drivers_cash(sh, row + 2, H0, P0, T) if cash else self.drivers_book(sh, row + 2, H0, P0, T)
        row = self.build_cash(sh, row + 1, years, H0, P0, T) if cash else self.build_book(sh, row + 1, years, H0, P0, T)
        self.value_block(sh, cash, P0, T)
        row = self.tables(sh, row + 1, last, cash)
        sh.breaks.append(row)
        row = self.checks(sh, row + 1, last, cash)
        row = self.charts(sh, row + 1, last, cash, H0, P1)
        self.full_notes(sh, row + 1, last, cash)
        self.say_cells.append((FULL, last, f"It opens at the one {'sales' if cash else 'book value'} growth a year that makes this model equal today's price (the case "
                                           f"\"{CASES[0]}\"). In that case the growth moves so the answer stays on the price; pick \"{CASES[1]}\" or \"{CASES[2]}\" to see the answer move.",
                               list(self.said), "sales" if cash else "book value"))
        self.said = []

    def year_head(self, sh: X.Sheet, row: int, a: str, bword: str, years: list, H0: int, P0: int, T: int) -> None:
        sh.set(row, 1, a, S_HEAD_L)
        sh.set(row, 2, bword, S_HEAD)
        for k, y in enumerate(years):
            sh.set(row, H0 + k, y, S_HEAD.but(color=MUTED, align="right"))
        for k, y in enumerate(next_years(years[-1] if years else "")):
            sh.set(row, P0 + k, y, S_HEAD.but(align="right"))
        sh.set(row, T, "For good", S_HEAD.but(align="right"))

    def choice(self, sh: X.Sheet, row: int, label: str, value=None, formula=None, fmt: str | None = None, pick: tuple | None = None) -> str:
        at = self.pair(sh, row, 1, 2, label, value, formula, CENTER if pick else S_YOURS.but(fmt=fmt))
        if pick:
            sh.pick.append((X.ref(row, 2), list(pick)))
        else:
            self.b.input_rows.append((sh.name, row))
        return at

    def choices(self, sh: X.Sheet, cash: bool) -> int:
        F = self.full
        self.sec(sh, 5, "Your choices", 1, 2)
        cap, close, day = self.market_pairs()
        tg, _w = TERMINAL[self.region]
        r = 6
        F["case"] = self.choice(sh, r, "Growth case", CASES[0], pick=CASES); r += 1
        if cash:
            F["timing"] = self.choice(sh, r, "Each year's cash counted at", TIMING[0], pick=TIMING); r += 1
        F["after_by"] = self.choice(sh, r, "The years after year ten, by", AFTER[0], pick=AFTER); r += 1
        F["tg"] = self.choice(sh, r, "Growth for good", tg, fmt=PCT); r += 1
        F["mult_row"] = r
        F["mult"] = self.choice(sh, r, f"Exit multiple, {'EV/EBITDA' if cash else 'P/B'}", fmt=TIMES); r += 1
        F["inv_on"] = None
        inv = self.a("bs", "investments") if cash else None
        if self.val(inv):
            F["inv_on"] = self.choice(sh, r, "Count its investments as cash", "No", pick=("No", "Yes")); r += 1
        F["inv"] = inv if self.val(inv) else None
        F["cap"] = self.choice(sh, r, "Today's market value", formula=link(cap), fmt=MONEY); r += 1
        F["close"] = self.choice(sh, r, f"Today's price ({self.px})" + (f", {day}" if close and day else ""), formula=link(close), fmt=PRICE); r += 1
        F["need_here"] = self.pair(sh, r, 1, 2, "Growth a year today's price needs", None, None, S_OUT.but(fmt=PCT, align="right"), bold=True); r += 1
        got, words, _n = self.own_growth()
        F["own"] = self.pair(sh, r, 1, 2, f"It delivered, {words}" if got else "It delivered: too few years filed", None if got else "n.a.", got, X.Style(fmt=PCT, align="right"))
        F["own_words"] = words
        return r - 5

    def rate_block(self, sh: X.Sheet, cash: bool) -> int:
        F, R = self.full, self.rates
        self.sec(sh, 5, "Discount rate" if cash else "Cost of equity", 4, 8)
        P = lambda i, *a, **k: self.pair(sh, 6 + i, 4, 8, *a, **k)  # noqa: E731
        Y = lambda fmt: S_YOURS.but(fmt=fmt)  # noqa: E731
        F["rf"] = P(0, "Risk-free rate (government bonds)", R["rf"], style=Y(PCT))
        F["beta"] = P(1, "Beta (1 moves with the market)", R["beta"], style=Y("0.00"))
        F["erp"] = P(2, "Extra return asked of shares", R["erp"], style=Y(PCT))
        F["coe"] = P(3, "Cost of equity", formula=f"{F['rf']}+{F['beta']}*{F['erp']}", style=(S_SUBTOTAL if cash else S_OUT).but(fmt=PCT, align="right"), bold=True, border="top",
                     fill=None if cash else S_OUT.fill)
        if not cash:
            F["r"] = F["coe"]
            pb = P(5, "P/B today, at these figures", None, None, X.Style(fmt=TIMES, align="right"))
            F["pb_now"] = pb
            return 6
        debt, before = self.a("bs", "borrowings"), self.a("bs", "borrowings", self.i_last - 1) if len(self.run) > 1 else None
        interest = self.a("pl", "interest")
        lo, hi = R["debt_in"]
        self.has_debt = self.val(debt) is not None
        if self.val(interest) is not None and self.has_debt:
            avg = f"AVERAGE({debt},{before})" if before and self.val(before) is not None else debt
            got = f"IF({avg}>0,IF(AND({interest}/{avg}>={lo},{interest}/{avg}<={hi}),ROUND({interest}/{avg},3),{R['debt']}),{R['debt']})"
            dv = self.val(before) if before else None
            a_ = (self.val(debt) + (dv if dv is not None else self.val(debt))) / 2
            self.debt_filed = a_ > 0 and lo <= self.val(interest) / a_ <= hi
        else:
            got, self.debt_filed = None, False
        F["kd"] = P(4, "Cost of borrowing, before tax", None if got else R["debt"], got, Y(PCT))
        F["kt"] = P(5, "Tax rate on it", None, None, X.Style(fmt=PCT))
        F["kn"] = P(6, "Cost of borrowing, after tax", formula=f"{F['kd']}*(1-{F['kt']})", style=S_SUBTOTAL.but(fmt=PCT), bold=True, border="top")
        owed = self.owed()[0]                                # what it owes now, beside today's market value; its cost above is the filed year's
        F["debt"] = owed if self.val(owed) is not None else None
        d = F["debt"] or "0"
        F["we"] = P(7, "Shares' part of its money, at market value", formula=when(num(F["cap"]), f"IF({F['cap']}+{d}>0,{F['cap']}/({F['cap']}+{d}),1)", "1"), style=X.Style(fmt=PCT))
        F["wd"] = P(8, "Borrowings' part", formula=f"1-{F['we']}", style=X.Style(fmt=PCT))
        F["r"] = P(9, "Discount rate (WACC)", formula=f"{F['we']}*{F['coe']}+{F['wd']}*{F['kn']}", style=S_OUT.but(fmt=PCT, align="right"), bold=True, border="top", fill=S_OUT.fill)
        return 10

    def row_label(self, sh: X.Sheet, row: int, label: str, start: str = "", st: X.Style = S_LABEL) -> None:
        sh.set(row, 1, public_text(label), st)
        sh.set(row, 2, public_text(start) if start else None, S_NOTE.but(size=10, wrap=False, valign="center", align="center", border=st.border, fill=st.fill))

    def driver(self, sh: X.Sheet, row: int, P0: int, first_value=None, first_formula: str | None = None, after: str | None = None, t_value=None, fmt: str = PCT,
               step=None) -> None:
        """A driver's ten yellow cells: the first as given, each of the rest the one before it (so one change carries on), or `step(n)`."""
        for t in range(1, N + 1):
            c = P0 + t - 1
            f = first_formula if t == 1 else step(t) if step else X.ref(row, c - 1)
            sh.set(row, c, first_value if t == 1 and not f else None, S_YOURS.but(fmt=fmt, bold=False), formula=f)
        if after is not None or t_value is not None:
            sh.set(row, P0 + N, t_value, S_YOURS.but(fmt=fmt, bold=False), formula=after)

    def growth_rows(self, sh: X.Sheet, row: int, P0: int, T: int, label: str) -> None:
        F = self.full
        F["g_row"], F["mine_row"] = row, row + 1
        self.row_label(sh, row, label, "The case you pick", S_LABEL_B)
        self.row_label(sh, row + 1, f"Your own growth (the case \"{CASES[2]}\")", "A round number")
        self.driver(sh, row + 1, P0, ROUND_GROWTH)
        W = lambda k: self.there(WORK, self.W[k])  # noqa: E731
        for t in range(1, N + 1):
            c = P0 + t - 1
            fade = f"{W('own')}+({F['tg']}-{W('own')})*{t - 1}/{N - 1}" if t > 1 else W("own")
            sh.set(row, c, None, X.Style(fmt=PCT, bold=True), formula=f'IF({F["case"]}="{CASES[2]}",{X.ref(row + 1, c)},IF({F["case"]}="{CASES[1]}",{fade},{W("found")}))')
        sh.set(row, T, None, X.Style(fmt=PCT, bold=True), formula=F["tg"])

    # Workings' own cells the full sheet reads (fixed places: Workings is laid out after it)
    W = {"n": "$C$5:$L$5", "half": "$B$8", "found": "$B$9", "own": "$B$10", "tvk": "$B$11", "dft": "$B$12", "bridge": "$B$13"}

    def hist_cells(self, line_row: int, H0: int, idx: list[int]) -> str:
        return ",".join(X.ref(line_row, H0 + self.hist.index(i), True) for i in idx)

    def drivers_cash(self, sh: X.Sheet, row: int, H0: int, P0: int, T: int) -> int:
        F, R, b = self.full, self.rates, self.b
        g, mine, m, d, tx, cx, wc = range(row, row + 7)
        F.update(m_row=m, d_row=d, tx_row=tx, cx_row=cx, wc_row=wc)
        build = wc + 4                                       # the build-up's first row (sales), below its band and header
        S, E, D, CX = build, build + 1, build + 2, build + 7
        F.update(S=S)
        self.growth_rows(sh, g, P0, T, "Sales growth")
        got = {k: [i for i in self.hist if self.filed(k, i) is not None and (self.filed("sales", i) or 0) > 0][-3:] for k in ("ebitda", "dep", "capex", "tax", "wc")}
        span = lambda xs: "" if not xs else b.years[xs[0]].split()[-1] if len(xs) == 1 else f"{b.years[xs[0]].split()[-1]} to {b.years[xs[-1]].split()[-1]}"  # noqa: E731
        ratio = lambda r_, xs: f"SUM({self.hist_cells(r_, H0, xs)})/SUM({self.hist_cells(S, H0, xs)})"  # noqa: E731
        tot = lambda k: sum(self.filed(k, i) for i in got[k])  # noqa: E731
        # EBITDA margin
        good = bool(got["ebitda"]) and tot("ebitda") > 0
        self.row_label(sh, m, "EBITDA margin", f"Filed, {span(got['ebitda'])}" if good else "Depreciation plus 10%")
        self.driver(sh, m, P0, None, f"ROUND({ratio(E, got['ebitda'])},3)" if good else f"{X.ref(d, P0)}+{ROUND['ebitda']}", after=X.ref(m, P0 + N - 1))
        if not good:
            self.said.append(f"Its EBITDA was below nil in {span(got['ebitda'])}, so the margin starts at its depreciation plus a round 10% of sales." if got["ebitda"] else
                             "Its EBITDA isn't in the stored filings, so the margin starts at its depreciation plus a round 10% of sales.")
        self.row_label(sh, d, "Depreciation, share of sales", f"Filed, {span(got['dep'])}" if got["dep"] else "A round 3%")
        self.driver(sh, d, P0, None if got["dep"] else ROUND["dep"], f"ROUND({ratio(D, got['dep'])},3)" if got["dep"] else None, after=X.ref(d, P0 + N - 1))
        lo, hi = TAX_IN
        self.row_label(sh, tx, "Tax rate", f"Filed, {span(got['tax'])}" if got["tax"] else f"A round {R['tax']:.0%}")
        self.driver(sh, tx, P0, None if got["tax"] else R["tax"], f"ROUND(MAX({lo},MIN({hi},AVERAGE({self.hist_cells(tx, H0, got['tax'])}))),3)" if got["tax"] else None,
                    after=X.ref(tx, P0 + N - 1))
        sh.cells[(11, 8)].formula = X.ref(tx, P0, True)      # the tax rate on borrowing's cost (rate_block)
        self.row_label(sh, cx, "Capital spending, share of sales", f"Filed, {span(got['capex'])}" if got["capex"] else "As after year ten")
        x1, xt = X.ref(cx, P0, True), X.ref(cx, T, True)
        self.driver(sh, cx, P0, None, f"ROUND(MAX(0,MIN({CAPEX_MOST},{ratio(CX, got['capex'])})),3)" if got["capex"] else xt, after=f"ROUND({SETTLED}*{X.ref(d, T)},3)",
                    step=lambda t: f"{x1}+({xt}-{x1})*{t - 1}/{N - 1}")
        lo, hi = WC_IN
        self.row_label(sh, wc, "Working capital, share of new sales", f"Filed days, {span(got['wc'])}" if got["wc"] else "A round 5%")
        self.driver(sh, wc, P0, None if got["wc"] else ROUND["wc"], f"ROUND(MAX({lo},MIN({hi},AVERAGE({self.hist_cells(wc, H0, got['wc'])}))),3)" if got["wc"] else None,
                    after=X.ref(wc, P0 + N - 1))
        # what it filed, on the left
        look = X.Style(fmt=PCT, color=MUTED, align="right")
        for k, i in enumerate(self.hist):
            c = H0 + k
            s = X.ref(S, c)
            prev = X.ref(S, c - 1) if k else self.a("pl", "sales", i - 1) if (i - 1) in self.run else None
            if prev:
                sh.set(g, c, None, look, formula=when(num(s, prev), f'IF({prev}>0,{s}/{prev}-1,"n.m.")'))
            for r_, line, key in ((m, E, "ebitda"), (d, D, "dep"), (cx, CX, "capex")):
                if self.filed(key, i) is not None:
                    sh.set(r_, c, None, look, formula=when(num(X.ref(line, c), s), f'IF({s}>0,{X.ref(line, c)}/{s},"n.m.")'))
            sh.set(tx, c, None, look, formula=link(self.a("pl", "tax_pct", i)) if self.filed("tax", i) is not None else X.ref(tx, P0, True))
            if self.filed("wc", i) is not None:
                w = self.a("rt", "wc_days", i)
                sh.set(wc, c, None, look, formula=when(num(w), f"{w}/365"))
        self.wc_filed = bool(got["wc"])
        self.tax_filed = bool(got["tax"])
        return wc + 1

    def filed(self, key: str, i: int) -> float | None:
        """A filed year's figure the full model reads: EBITDA as filed, else sales times the stated operating margin."""
        k = ("filed", key, i)
        memo = self.__dict__.setdefault("_filed", {})
        if k not in memo:
            memo[k] = self.val(self.filed_ref(key, i)) if key != "ebitda" or self.val(self.a("pl", "ebitda", i)) is not None else \
                (lambda s, o: s * o if s is not None and o is not None else None)(self.val(self.a("pl", "sales", i)), self.val(self.a("pl", "opm", i)))
        return memo[k]

    def filed_ref(self, key: str, i: int) -> str | None:
        return self.a(*{"sales": ("pl", "sales"), "ebitda": ("pl", "ebitda"), "dep": ("pl", "dep"), "tax": ("pl", "tax_pct"), "capex": ("cf", "capex"), "fcf": ("cf", "fcf"),
                        "wc": ("rt", "wc_days"), "profit": ("pl", "profit"), "nw": ("bs", "net_worth"), "roe": ("rt", "roe")}[key], i)

    def build_cash(self, sh: X.Sheet, row: int, years: list, H0: int, P0: int, T: int) -> int:
        F = self.full
        self.sec(sh, row, "From sales to free cash flow", 1, T)
        self.year_head(sh, row + 1, f"{self.unit}, year to", "", years, H0, P0, T)
        keys = ("s", "e", "d", "ebit", "tax", "nopat", "dep", "capex", "wc", "fcf", "share", "df", "pv")
        at = {k: row + 2 + i for i, k in enumerate(keys)}
        assert at["s"] == F["S"], "the drivers read the build-up's rows"
        F["at"] = at
        s0, since = self.start()
        F["s0"] = s0 if self.market.get("ttm_sales") and s0 == self.market["ttm_sales"] else X.ref(at["s"], P0 - 1, True)
        if self.i_last >= 0 and not since.startswith("year"):
            self.said.append(f"The first year grows from the {since} on the Valuation sheet, not from the filed year beside it.")
        labels = {"s": "Sales", "e": "EBITDA", "d": "Less depreciation", "ebit": "Operating profit (EBIT)", "tax": "Less tax on it", "nopat": "Operating profit after tax (NOPAT)",
                  "dep": "Add back depreciation", "capex": "Less capital spending", "wc": "Less working capital", "fcf": "Free cash flow", "share": "Free cash flow, share of sales",
                  "df": "Discount factor", "pv": "Free cash flow, worth today"}
        looks = {"s": S_LABEL_B, "ebit": S_SUBTOTAL, "nopat": S_SUBTOTAL, "fcf": S_TOTAL, "pv": S_TOTAL, "share": S_SHARE}
        starts = {"wc": "Filed: all else too"}
        for k in keys:
            self.row_label(sh, at[k], labels[k], starts.get(k, ""), looks.get(k, S_LABEL))
        fm = {"share": PCT, "df": FACTOR}
        st = lambda k: (looks[k] if k in looks else X.Style(color=INK)).but(fmt=fm.get(k, MONEY), align="right" if k == "share" else None)  # noqa: E731
        dr = lambda r_, c: X.ref(F[r_], c)  # noqa: E731
        for k in ("fcf", "pv"):                              # the total's band runs the whole width
            for c in range(H0, T + 1):
                sh.set(at[k], c, None, st(k))
        for k in ("ebit", "nopat"):
            for c in range(H0, T + 1):
                sh.set(at[k], c, None, st(k))

        def common(c: int, tax: str) -> None:
            r_ = lambda k: X.ref(at[k], c)  # noqa: E731
            put = lambda k, need, f: sh.set(at[k], c, None, st(k), formula=when(num(*need), f))  # noqa: E731
            put("ebit", (r_("e"), r_("d")), f"{r_('e')}-{r_('d')}")
            put("tax", (r_("ebit"),), f"MAX(0,{r_('ebit')})*{tax}")
            put("nopat", (r_("ebit"),), f"{r_('ebit')}-{r_('tax')}")
            put("dep", (r_("d"),), r_("d"))

        def share(c: int) -> None:
            f, s = X.ref(at["fcf"], c), X.ref(at["s"], c)
            sh.set(at["share"], c, None, st("share"), formula=when(num(f, s), f'IF({s}>0,{f}/{s},"n.m.")'))
        for k, i in enumerate(self.hist):
            c = H0 + k
            r_ = lambda k, c=c: X.ref(at[k], c)  # noqa: E731
            sh.set(at["s"], c, None, st("s"), formula=link(self.a("pl", "sales", i)))
            if self.filed("ebitda", i) is not None:
                e, o = self.a("pl", "ebitda", i), self.a("pl", "opm", i)
                sh.set(at["e"], c, None, st("e"), formula=link(e) if self.val(e) is not None else when(num(o, r_("s")), f"{r_('s')}*{o}"))
            for key, r2 in (("dep", "d"), ("capex", "capex"), ("fcf", "fcf")):
                if self.filed(key, i) is not None:
                    sh.set(at[r2], c, None, st(r2), formula=link(self.filed_ref(key, i)))
            if self.filed("ebitda", i) is not None and self.filed("dep", i) is not None:
                common(c, X.ref(F["tx_row"], c))
                if self.filed("fcf", i) is not None and self.filed("capex", i) is not None:
                    sh.set(at["wc"], c, None, st("wc"), formula=when(num(r_("nopat"), r_("capex"), r_("fcf")), f"{r_('nopat')}+{r_('dep')}-{r_('capex')}-{r_('fcf')}"))
            if self.filed("fcf", i) is not None:
                share(c)
        W = lambda k: self.there(WORK, self.W[k])  # noqa: E731
        for t in range(1, N + 2):
            c = P0 + t - 1
            r_ = lambda k, c=c: X.ref(at[k], c)  # noqa: E731
            before = F["s0"] if t == 1 else X.ref(at["s"], c - 1)
            sh.set(at["s"], c, None, st("s"), formula=when(num(before), f"{before}*(1+{dr('g_row', c)})"))
            put = lambda k, f, c=c: sh.set(at[k], c, None, st(k), formula=when(num(X.ref(at["s"], c)), f))  # noqa: E731
            put("e", f"{r_('s')}*{dr('m_row', c)}")
            put("d", f"{r_('s')}*{dr('d_row', c)}")
            put("capex", f"{r_('s')}*{dr('cx_row', c)}")
            put("wc", f"({r_('s')}-{before})*{dr('wc_row', c)}")
            common(c, dr("tx_row", c))
            sh.set(at["fcf"], c, None, st("fcf"), formula=when(num(r_("nopat")), f"{r_('nopat')}+{r_('dep')}-{r_('capex')}-{r_('wc')}"))
            share(c)
            if t <= N:
                sh.set(at["df"], c, None, st("df"), formula=f"1/(1+{F['r']})^({t}-{W('half')})")
                sh.set(at["pv"], c, None, st("pv"), formula=when(num(r_("fcf")), f"{r_('fcf')}*{r_('df')}"))
        return at["pv"] + 1

    def drivers_book(self, sh: X.Sheet, row: int, H0: int, P0: int, T: int) -> int:
        F = self.full
        g, _mine, ro = range(row, row + 3)
        F.update(m_row=ro)
        self.growth_rows(sh, g, P0, T, "Book value growth")
        used = [i for i in self.hist if self.filed("roe", i) is not None]
        good = bool(used) and sum(self.filed("roe", i) for i in used) > 0
        self.row_label(sh, ro, "Return on equity (ROE)", f"Filed, {len(used)}-year average" if good and len(used) > 1 else "As filed" if good else "A round 14%")
        self.driver(sh, ro, P0, None if good else ROUND["roe"], f"ROUND(AVERAGE({self.hist_cells(ro, H0, used)}),3)" if good else None, after=X.ref(ro, P0 + N - 1))
        if not good:
            self.said.append(f"Its return on equity {'was below nil' if used else 'is not in the stored filings'}, so it starts at a round 14%.")
        look = X.Style(fmt=PCT, color=MUTED, align="right")
        for k, i in enumerate(self.hist):
            c = H0 + k
            if self.filed("roe", i) is not None:
                sh.set(ro, c, None, look, formula=link(self.filed_ref("roe", i)))
            now, prev = self.a("bs", "net_worth", i), self.a("bs", "net_worth", i - 1) if (i - 1) in self.run else None
            if prev and self.val(now) is not None and self.val(prev) is not None:
                sh.set(g, c, None, look, formula=when(num(now, prev), f'IF({prev}>0,{now}/{prev}-1,"n.m.")'))
        return ro + 1

    def build_book(self, sh: X.Sheet, row: int, years: list, H0: int, P0: int, T: int) -> int:
        F = self.full
        self.sec(sh, row, "From book value to what it earns above the cost of equity", 1, T)
        self.year_head(sh, row + 1, f"{self.unit}, year to", "", years, H0, P0, T)
        keys = ("s", "p", "keep", "paid", "payout", "charge", "fcf", "df", "pv")
        at = {k: row + 2 + i for i, k in enumerate(keys)}
        F["at"] = at
        labels = {"s": "Book value at the year's start", "p": "Profit: ROE on it", "keep": "Kept in the business (book value growth)", "paid": "Paid out (below nil: new money raised)",
                  "payout": "Paid out, share of profit", "charge": "Cost of equity on the book", "fcf": "Profit above the cost of equity", "df": "Discount factor",
                  "pv": "That, worth today"}
        looks = {"s": S_LABEL_B, "fcf": S_TOTAL, "pv": S_TOTAL, "payout": S_SHARE}
        for k in keys:
            self.row_label(sh, at[k], labels[k], "Filed: as filed" if k == "p" else "", looks.get(k, S_LABEL))
        fm = {"payout": PCT, "df": FACTOR}
        st = lambda k: (looks[k] if k in looks else X.Style(color=INK)).but(fmt=fm.get(k, MONEY), align="right" if k == "payout" else None)  # noqa: E731
        for k in ("fcf", "pv"):
            for c in range(H0, T + 1):
                sh.set(at[k], c, None, st(k))

        def common(c: int) -> None:
            r_ = lambda k: X.ref(at[k], c)  # noqa: E731
            put = lambda k, need, f: sh.set(at[k], c, None, st(k), formula=when(num(*need), f))  # noqa: E731
            put("paid", (r_("p"), r_("keep")), f"{r_('p')}-{r_('keep')}")
            put("payout", (r_("paid"),), f'IF({r_("p")}>0,{r_("paid")}/{r_("p")},"n.m.")')
            put("charge", (r_("s"),), f"{r_('s')}*{F['r']}")
            put("fcf", (r_("p"), r_("charge")), f"{r_('p')}-{r_('charge')}")
        for k, i in enumerate(self.hist):
            c = H0 + k
            now, prev = self.a("bs", "net_worth", i), self.a("bs", "net_worth", i - 1) if (i - 1) in self.run else None
            if self.filed("profit", i) is not None:
                sh.set(at["p"], c, None, st("p"), formula=link(self.a("pl", "profit", i)))
            if prev and self.val(prev) is not None and self.val(now) is not None:
                sh.set(at["s"], c, None, st("s"), formula=link(prev))
                sh.set(at["keep"], c, None, st("keep"), formula=when(num(now, prev), f"{now}-{prev}"))
                if self.filed("profit", i) is not None:
                    common(c)
        F["b0"] = self.there(BASIC, self.basic["s0"])
        for t in range(1, N + 2):
            c = P0 + t - 1
            r_ = lambda k, c=c: X.ref(at[k], c)  # noqa: E731
            before, gb = X.ref(at["s"], c - 1), X.ref(F["g_row"], c - 1)
            sh.set(at["s"], c, None, st("s"), formula=(link(F["b0"]) if t == 1 else when(num(before), f"{before}*(1+{gb})")))
            put = lambda k, f, c=c: sh.set(at[k], c, None, st(k), formula=when(num(X.ref(at["s"], c)), f))  # noqa: E731
            put("p", f"{r_('s')}*{X.ref(F['m_row'], c)}")
            put("keep", f"{r_('s')}*{X.ref(F['g_row'], c)}")
            common(c)
            if t <= N:
                sh.set(at["df"], c, None, st("df"), formula=f"1/(1+{F['r']})^{t}")
                sh.set(at["pv"], c, None, st("pv"), formula=when(num(r_("fcf")), f"{r_('fcf')}*{r_('df')}"))
        return at["pv"] + 1

    def value_block(self, sh: X.Sheet, cash: bool, P0: int, T: int) -> None:
        F, at = self.full, self.full["at"]
        P1 = T - 1
        self.sec(sh, 5, "What it comes to", 10, 14)
        P = lambda i, *a, **k: self.pair(sh, 6 + i, 10, 14, *a, **k)  # noqa: E731
        W = lambda k: self.there(WORK, self.W[k])  # noqa: E731
        money = X.Style(fmt=MONEY)
        pvs = f"{X.ref(at['pv'], P0)}:{X.ref(at['pv'], P1)}"
        s10, f_t, r, tg = X.ref(at["s"], P1), X.ref(at["fcf"], T), F["r"], F["tg"]
        sub = {"style": S_SUBTOTAL.but(fmt=MONEY), "bold": True, "border": "top"}
        if cash:
            e10 = X.ref(at["e"], P1)
            F["pv"] = P(0, "Years 1 to 10", formula=when(num(s10), f"SUM({pvs})"), style=money)
            F["tv"] = P(1, "After year ten", formula=when(num(s10), f'IF({F["after_by"]}="{AFTER[1]}",{e10}*{F["mult"]},IF({r}>{tg},{f_t}/({r}-{tg}),"n.m."))'), style=money)
            sh.cells[(7, 14)].formula = when(num(s10), f'IF({F["after_by"]}="{AFTER[1]}",{e10}*{F["mult"]}*{W("dft")},IF({r}>{tg},{f_t}/({r}-{tg})*{W("dft")},"n.m."))')
            F["ev"] = P(2, "The whole business (EV)", formula=when(num(F["pv"], F["tv"]), f"{F['pv']}+{F['tv']}"), **sub)
            i = 3
            parts = []
            cash_ = self.owed()[1]
            for k, lab, ref, on in (("debt_v", "Less borrowings", F["debt"], None), ("cash_v", "Plus cash", cash_ if self.holds(cash_) else None, None),
                                    ("inv_v", "Plus investments (your choice)", F["inv"], F["inv_on"])):
                if ref is None and k == "inv_v":
                    continue
                f = None if ref is None else f'IF({on}="Yes",{ref},0)' if on else ref if ref.startswith("(") else link(ref)
                F[k] = P(i, lab + ("" if ref else ": not filed here, nil"), None if ref else 0, f, money)
                parts.append(("+" if k == "debt_v" else "-") + F[k])
                i += 1
            F["parts"] = parts
            F["eq"] = P(i, "All its shares together", formula=when(num(F["ev"]), F["ev"] + "".join(("-" if p[0] == "+" else "+") + p[1:] for p in parts)), **sub)
            of, whole = "ev", "the business"
            F["rows"] = i
        else:
            F["b0_v"] = P(0, "Book value today", formula=link(F["b0"]), style=money)
            F["pv"] = P(1, "Above the cost of equity, years 1 to 10", formula=when(num(s10), f"SUM({pvs})"), style=money)
            b10 = f"{s10}*(1+{X.ref(F['g_row'], P1)})"
            f11 = f"{b10}*({X.ref(F['m_row'], T)}-{r})"
            F["tv"] = P(2, "Above it, after year ten", formula=when(num(s10), f'IF({F["after_by"]}="{AFTER[1]}",{b10}*({F["mult"]}-1)*{W("dft")},IF({r}>{tg},{f11}/({r}-{tg})*{W("dft")},"n.m."))'),
                        style=money)
            F["eq"] = P(3, "All its shares together", formula=when(num(F["b0_v"], F["pv"], F["tv"]), f"{F['b0_v']}+{F['pv']}+{F['tv']}"), **sub)
            i, of, whole = 3, "eq", "that sum"
        self.share_pairs(P, i + 1, F, whole, "tv", of)
        # the exit multiple's start: its own median over its history, else today's at these figures
        r_m = F["mult_row"]
        own = self.market.get("ev_ebitda_median" if cash else "pb_median")
        cap = F["cap"]
        h_last = (self.market.get("ttm_ebitda") if F.get("s0") == self.market.get("ttm_sales") and self.val(self.market.get("ttm_ebitda")) else X.ref(at["e"], P0 - 1, True)) if cash else None
        if cash:
            have = (self.filed("ebitda", self.i_last) or 0) > 0 and self.val(self.market.get("cap"))
            ev_now = f"{cap}" + "".join(p for p in F["parts"][:2])
            now = f"IF({num(cap, h_last)},IF({h_last}>0,ROUND(({ev_now})/{h_last},1),{ROUND['multiple']:g}),{ROUND['multiple']:g})" if have else None
        else:
            have = self.val(F["b0"]) and self.val(self.market.get("cap"))
            now = f"IF({num(cap, F['b0'])},IF({F['b0']}>0,ROUND({cap}/{F['b0']},1),{ROUND['pb']:g}),{ROUND['pb']:g})" if have else None
            sh.cells[(11, 8)].formula = when(num(cap, F["b0"]), f'IF({F["b0"]}>0,{cap}/{F["b0"]},"n.m.")', '"–"')
        cell = sh.cells[(r_m, 2)]
        if self.val(own):
            cell.formula, self.mult_from = link(own), "its own median over its stored month ends"
        elif now:
            cell.formula, self.mult_from = now, "today's, at these figures"
        else:
            cell.value, self.mult_from = (ROUND["multiple"] if cash else ROUND["pb"]), "a round number"

    def tables(self, sh: X.Sheet, row: int, last: int, cash: bool) -> int:
        """The two tables around the inputs: rate by growth for good, and growth by the margin (or the return on equity); every cell is live."""
        F, at = self.full, self.full["at"]
        P0, T = F["P0"], F["T"]
        P1 = T - 1
        W = lambda k: self.there(WORK, self.W[k])  # noqa: E731
        cap, pr, r, tg = F["cap"], F["close"], F["r"], F["tg"]
        self.sec(sh, row, f"A share ({self.px}) around your inputs", 1, last)
        q = row + 1
        head = S_HEAD.but(fmt="0.0%", align="right")
        rate_word = "Discount rate" if cash else "Cost of equity"
        by = "EBITDA margin" if cash else "ROE"
        sh.set(q, 1, "How to read them", S_HEAD_L)
        for i, t in enumerate((f"Left table: {rate_word.lower()} by growth for good.", f"Right table: {'sales' if cash else 'book value'} growth a year over the",
                               f"ten years (down) by {by} (across).", "The shaded cell is your inputs' own answer.", "")):
            sh.set(q + 1 + i, 1, t or None, S_NOTE.but(size=10, wrap=False, valign="center"))
        sh.set(q, 2, rate_word, S_HEAD)
        sh.set(q, 9, "Growth", S_HEAD)
        for j, d in enumerate(FOREVER_STEPS):
            sh.set(q, 3 + j, None, head, formula=signed(tg, d))
        for j, d in enumerate(POINT_STEPS):
            sh.set(q, 10 + j, None, head, formula=signed(X.ref(F["m_row"], P0, True), d))
        fx = lambda k, a, z: f"{X.ref(at[k], a, True)}:{X.ref(at[k], z, True)}"  # noqa: E731
        s10, bridge, n_ = X.ref(at["s"], P1, True), W("bridge"), W("n")
        self.t1, self.t2 = {}, {}
        for i, d in enumerate(RATE_STEPS):
            p = q + 1 + i
            sh.set(p, 2, None, X.Style(fmt="0.0%", bold=True, align="center"), formula=signed(r, d))
            sh.set(p, 9, None, X.Style(fmt="0.0%", bold=True, align="center"), formula=self.there(WORK, X.ref(self.R["paths"] + i, 2, True)))
            for j, e in enumerate(FOREVER_STEPS):
                rr, tt = f"$B{p}", f"{X.col_name(3 + j)}${q}"
                if cash:
                    a_t, w_t = (self.there(WORK, X.ref(self.R[k], 13, True)) for k in ("a", "w"))
                    tail = (f'IF({F["after_by"]}="{AFTER[1]}",{X.ref(at["e"], P1, True)}*{F["mult"]}/(1+{rr})^{N},'
                            f'{s10}*((1+{tt})*{a_t}-{w_t}*{tt})/({rr}-{tt})/(1+{rr})^({N}-{W("half")}))')
                    eq = f"SUMPRODUCT({fx('fcf', P0, P1)}/(1+{rr})^({n_}-{W('half')}))+{tail}-{bridge}"
                else:
                    b10 = f"{s10}*(1+{X.ref(F['g_row'], P1, True)})"
                    roes = f"{X.ref(F['m_row'], P0, True)}:{X.ref(F['m_row'], P1, True)}"
                    tail = f'{b10}*IF({F["after_by"]}="{AFTER[1]}",{F["mult"]}-1,({X.ref(F["m_row"], T, True)}-{rr})/({rr}-{tt}))/(1+{rr})^{N}'
                    eq = f"{F['b0_v']}+SUMPRODUCT({fx('s', P0, P1)}*({roes}-{rr})/(1+{rr})^{n_})+{tail}"
                mid = not d and not e
                sh.set(p, 3 + j, None, X.Style(fmt=PRICE, align="right", bold=mid, fill=S_OUT.fill if mid else None),
                       formula=when(num(cap, pr, F["eq"]) if self.priced else num(F["eq"]), f'IF({rr}>{tt},{self.at_share(eq, cap, pr)},"n.m.")'))
            for j, e in enumerate(POINT_STEPS):
                s_row, a_row = self.R["paths"] + i, self.R["marg"] + j
                wr = lambda r_, a, z: f"{X.quoted(WORK)}!{X.ref(r_, a, True)}:{X.ref(r_, z, True)}"  # noqa: E731
                df = wr(self.R["df"], 3, 12)
                tvk = self.there(WORK, X.ref(a_row, 14, True))
                if cash:
                    eq = (f"SUMPRODUCT({df},{wr(s_row, 4, 13)},{wr(a_row, 3, 12)})-SUMPRODUCT({df},{wr(self.R['w'], 3, 12)},{wr(s_row, 4, 13)}-{wr(s_row, 3, 12)})"
                          f"+{self.there(WORK, X.ref(s_row, 13, True))}*{tvk}*{W('dft')}-{bridge}")
                else:
                    eq = (f"{F['b0_v']}+SUMPRODUCT({df},{wr(s_row, 3, 12)},{wr(a_row, 3, 12)})+{self.there(WORK, X.ref(s_row, 13, True))}*{tvk}*{W('dft')}")
                mid = not d and not e
                sh.set(p, 10 + j, None, X.Style(fmt=PRICE, align="right", bold=mid, fill=S_OUT.fill if mid else None),
                       formula=when(num(cap, pr, F["eq"], tvk) if self.priced else num(F["eq"], tvk), self.at_share(eq, cap, pr)))
        self.table_title(sh, row, cap, pr, "around your inputs")
        F["mid1"], F["mid2"] = X.ref(q + 3, 5, True), X.ref(q + 3, 12, True)
        F["tables"] = q
        return q + 6

    # Workings' rows (columns: A names, B single cells, C.. the years)
    R = {"n": 5, "df": 6, "one": 8, "a": 15, "w": 16, "paths": 19, "marg": 26, "search": 34}

    def workings(self) -> None:
        B, F, R = self.basic, self.full, self.R
        cash = self.basis == "cash"
        sh = self.open_sheet(WORK, "A5A5A5", "workings", "How the two DCF sheets find the growth today's price needs, and the figures behind their tables. Nothing here is yours to change.", 14)
        sh.width(1, 58)
        sh.width(2, 13)
        for c in range(3, 15):
            sh.width(c, 11.5)
        self.b.same.setdefault(WORK, []).append((3, 14))
        look = lambda fmt: X.Style(fmt=fmt, color=INK)  # noqa: E731
        sh.set(4, 1, "The full sheet, a year at a time" if F else "The ten years", S_HEAD_L)
        sh.set(4, 2, None, S_HEAD)
        for t in range(1, N + 1):
            sh.set(4, 2 + t, f"Year {t}", S_HEAD)
        sh.set(4, 13, "For good", S_HEAD)
        sh.set(4, 14, "After, a unit", S_HEAD)
        sh.set(R["n"], 1, "Year's number", S_LABEL)
        for t in range(1, N + 1):
            sh.set(R["n"], 2 + t, t, look("0"))
        fr = lambda r_, c: self.there(FULL, X.ref(r_, c, True))  # noqa: E731
        if F:
            P0, at = F["P0"], F["at"]
            V = {k: self.there(FULL, F[k]) for k in ("case", "after_by", "tg", "mult", "cap", "close", "own", "r")}
            years_f = lambda r_, name, fmt, f, tail=True: (sh.set(r_, 1, name, S_LABEL), [sh.set(r_, 3 + k, None, look(fmt), formula=f(P0 + k)) for k in range(N + (1 if tail else 0))])  # noqa: E731
            years_f(R["df"], "Discount factor", FACTOR, lambda c: fr(at["df"], c), False)
            one = lambda r_, name, fmt, f: (sh.set(r_, 1, name, S_LABEL), sh.set(r_, 2, None, look(fmt), formula=f))  # noqa: E731
            sh.set(7, 1, "Single figures", S_SECTION)
            for c in range(2, 15):
                sh.set(7, c, None, S_SECTION)
            one(8, "Half a year taken off, when mid-year is picked", "0.0", f'IF({self.there(FULL, F["timing"])}="{TIMING[1]}",0.5,0)' if cash else "0")
            res = X.ref(R["search"] + 2 + STEPS, 11, True)
            one(9, f"Growth used by \"{CASES[0]}\": found below, else a round 10%", PCT2, f"IF(ISNUMBER({res}),{res},{ROUND_GROWTH})")
            one(10, f"Growth \"{CASES[1]}\" starts from: held to -10% to 30%", PCT2, f"IF(ISNUMBER({V['own']}),MAX({OWN_IN[0]},MIN({OWN_IN[1]},{V['own']})),{ROUND_GROWTH})")
            one(12, "What 1 at year ten's end is worth today", FACTOR, f'IF({V["after_by"]}="{AFTER[1]}",1/(1+{V["r"]})^{N},1/(1+{V["r"]})^({N}-B8))')
            one(13, "Borrowings less what is counted as cash", MONEY, "".join(p[0] + self.there(FULL, p[1:]) for p in F["parts"]).lstrip("+") if cash else "0")
            m, d, tx, cx, wc = (F.get(k) for k in ("m_row", "d_row", "tx_row", "cx_row", "wc_row"))

            def kept(c: int, step: float = 0) -> str:
                """Free cash flow before working capital, of 1 of sales (cash); the return above the cost of equity, of 1 of book value."""
                if not cash:
                    return f"{signed(fr(m, c), step)}-{V['r']}"
                mm = signed(fr(m, c), step)
                return f"{mm}-MAX(0,{mm}-{fr(d, c)})*{fr(tx, c)}-{fr(cx, c)}"

            def unit(a: str, w: str, step: float = 0) -> str:
                """What the years after year ten are worth at year ten's end, of 1 of year ten's sales (or book value)."""
                gordon = f"((1+{V['tg']})*{a}-{w}*{V['tg']})/({V['r']}-{V['tg']})" if cash else f"{a}/({V['r']}-{V['tg']})"
                exit_ = f"({signed(fr(m, P0 + N - 1), step)})*{V['mult']}" if cash else f"{V['mult']}-1"
                return f'IF({V["after_by"]}="{AFTER[1]}",{exit_},IF({V["r"]}>{V["tg"]},{gordon},"n.m."))'
            years_f(R["a"], "Free cash flow before working capital, of 1 of sales" if cash else "Return above the cost of equity, of 1 of book value", "0.0000;[Red]-0.0000", kept)
            if cash:
                years_f(R["w"], "Working capital, of 1 of new sales", "0.0000;[Red]-0.0000", lambda c: fr(wc, c))
            w_t = X.ref(R["w"], 13, True)
            one(11, "The years after year ten, of 1 of year ten's sales" if cash else "The years after year ten, of 1 of book value then", "0.0000;[Red]-0.0000",
                unit(X.ref(R["a"], 13, True), w_t))
            sh.set(14, 1, "What each year keeps", S_SECTION)
            for c in range(2, 15):
                sh.set(14, c, None, S_SECTION)
            # the tables' paths
            sh.set(R["paths"] - 1, 1, ("Sales" if cash else "Book value") + " at other growth rates (points added to every year)", S_HEAD_L)
            sh.set(R["paths"] - 1, 2, "A year", S_HEAD)
            for k in range(N + 1):
                sh.set(R["paths"] - 1, 3 + k, "Today" if not k else f"Year {k}", S_HEAD)
            sh.set(R["paths"] - 1, 14, None, S_HEAD)
            s0 = (F["s0"] if "!" in F["s0"] else fr(at["s"], P0 - 1)) if cash else fr(at["s"], P0)
            for i, e in enumerate(POINT_STEPS):
                r_ = R["paths"] + i
                sh.set(r_, 1, "As the sheet has it" if not e else f"{abs(e) * 100:.0f} point{'s' if abs(e) > 0.01 else ''} {'more' if e > 0 else 'less'} a year", S_LABEL)
                sh.set(r_, 2, None, look(PCT), formula=when(num(X.ref(r_, 13), X.ref(r_, 3)), f'IF({X.ref(r_, 3)}>0,({X.ref(r_, 13)}/{X.ref(r_, 3)})^(1/{N})-1,"")'))
                sh.set(r_, 3, None, look(MONEY), formula=link(s0))
                for k in range(N):
                    p = X.ref(r_, 3 + k)
                    sh.set(r_, 4 + k, None, look(MONEY), formula=when(num(p), f"{p}*(1+{signed(fr(F['g_row'], P0 + k), e)})"))
            sh.set(R["marg"] - 1, 1, ("What each year keeps at other EBITDA margins" if cash else "Return above the cost of equity at other ROEs") + " (points added)", S_HEAD_L)
            sh.set(R["marg"] - 1, 2, None, S_HEAD)
            for k in range(N):
                sh.set(R["marg"] - 1, 3 + k, f"Year {k + 1}", S_HEAD)
            sh.set(R["marg"] - 1, 13, "For good", S_HEAD)
            sh.set(R["marg"] - 1, 14, "After, a unit", S_HEAD)
            for j, e in enumerate(POINT_STEPS):
                r_ = R["marg"] + j
                sh.set(r_, 1, "As the sheet has it" if not e else f"{abs(e) * 100:.0f} point{'s' if abs(e) > 0.01 else ''} {'more' if e > 0 else 'less'}", S_LABEL)
                for k in range(N + 1):
                    sh.set(r_, 3 + k, None, look("0.0000;[Red]-0.0000"), formula=kept(P0 + k, e))
                sh.set(r_, 14, None, look("0.0000;[Red]-0.0000"), formula=unit(X.ref(r_, 13, True), w_t, e))
        # the two searches, side by side
        row = R["search"]
        self.sec(sh, row - 1, f"The growth today's price needs: the range from -20% to 60% a year, halved {STEPS} times, keeping the half the price is in", 1, 14)
        S = lambda k: self.there(BASIC, B[k])  # noqa: E731

        def gap_basic(g: str) -> str:
            q = f"((1+{g})/(1+{S('r')}))"
            years = f"IF(ABS({q}-1)<1E-12,{N},{q}*(1-{q}^{N})/(1-{q}))"
            if cash:
                body = f"{S('s0')}*{S('m')}*({years}+{q}^{N}*(1+{S('tg')})/({S('r')}-{S('tg')}))-{S('nd')}"
            else:
                body = f"{S('s0')}+({S('m')}-{S('r')})*{S('s0')}*({years}/(1+{g})+{q}^{N}/({S('r')}-{S('tg')}))"
            return when(num(g, S("s0"), S("cap")), f'IF({S("r")}>{S("tg")},{body}-{S("cap")},"")')

        def gap_full(g: str) -> str:
            n_, df, a, w = (f"$C${R[k]}:$L${R[k]}" for k in ("n", "df", "a", "w"))
            s0 = (F["s0"] if "!" in F["s0"] else fr(at["s"], P0 - 1)) if cash else fr(at["s"], P0)
            if cash:
                body = f"{s0}*(SUMPRODUCT({df}*(1+{g})^{n_}*({a}-{w}*{g}/(1+{g})))+(1+{g})^{N}*$B$11*$B$12)-$B$13"
            else:
                body = f"{s0}*(1+SUMPRODUCT({df}*(1+{g})^({n_}-1)*{a})+(1+{g})^{N}*$B$11*$B$12)"
            return when(num(g, s0, V["cap"], "$B$11"), f"{body}-{V['cap']}")
        found = {}
        for c0, name, gap in ((2, "basic", gap_basic), (8, "full", gap_full if F else None)):
            if gap is None:
                continue
            for k, t in enumerate(("Low", "High", "Middle", "Sum less price")):
                sh.set(row, c0 + k, f"{'Basic' if name == 'basic' else 'Full'}: {t.lower()}", S_HEAD)
            q = row + 1
            for k in range(STEPS):
                r_ = q + k
                lo, hi, mid, g_ = (X.ref(r_, c0 + j) for j in range(4))
                if k == 0:
                    sh.set(r_, c0, GROWTH[0], look(PCT2))
                    sh.set(r_, c0 + 1, GROWTH[1], look(PCT2))
                else:
                    pl, ph, pm, pg = (X.ref(r_ - 1, c0 + j) for j in range(4))
                    sh.set(r_, c0, None, look(PCT2), formula=when(num(pg), f"IF({pg}<0,{pm},{pl})"))
                    sh.set(r_, c0 + 1, None, look(PCT2), formula=when(num(pg), f"IF({pg}<0,{ph},{pm})"))
                sh.set(r_, c0 + 2, None, look(PCT2), formula=when(num(lo, hi), f"({lo}+{hi})/2"))
                sh.set(r_, c0 + 3, None, look(MONEY), formula=gap(mid))
            end = q + STEPS
            sh.set(end, c0, None, look(MONEY), formula=gap(X.ref(q, c0)))
            sh.set(end, c0 + 1, None, look(MONEY), formula=gap(X.ref(q, c0 + 1)))
            sh.set(end + 1, c0 + 3, None, S_OUT.but(fmt=PCT2, align="right"),
                   formula=when(num(X.ref(end, c0), X.ref(end, c0 + 1)), f'IF(AND({X.ref(end, c0)}<0,{X.ref(end, c0 + 1)}>0),{X.ref(end - 1, c0 + 2)},"n.m.")'))
            found[name] = X.ref(end + 1, c0 + 3, True)
        sh.set(row, 1, "Step", S_HEAD_L)
        for c in (6, 7, 12, 13, 14):
            sh.set(row, c, None, S_HEAD)
        for k in range(STEPS):
            sh.set(row + 1 + k, 1, k + 1, X.Style(fmt="0", align="left", color=MUTED))
        end = row + 1 + STEPS
        sh.set(end, 1, "Sum less price at the range's two ends", S_LABEL)
        sh.set(end + 1, 1, "The growth found (n.m.: none in the range gives the price)", S_LABEL_B)
        for c in range(2, 15):
            if (end + 1, c) not in sh.cells:
                sh.set(end + 1, c, None, S_OUT)
        sh.freeze = (4, 1)
        # the answers, back on the two sheets
        B["need"] = self.there(WORK, found["basic"])
        sb = self.book.get(BASIC)
        self._fill(sb, B["need_here"], self.words_or(B["need"]))
        have = {BASIC: self.val(B["need"]) is not None}
        if F:
            F["need"] = self.there(WORK, found["full"])
            self._fill(self.book.get(FULL), F["need_here"], self.words_or(F["need"]))
            have[FULL] = self.val(F["need"]) is not None
        priced = self.priced
        based = bool(self.val(self.there(BASIC, B["s0"])))
        for name, last, head, said, what in self.say_cells:
            self.write_say(name, last, head, said, what, have[name], priced, based)
        self.found = have

    @staticmethod
    def words_or(src: str) -> str:
        return f'IF(ISNUMBER({src}),{src},IF({src}="n.m.","none does","–"))'

    @staticmethod
    def _fill(sh: X.Sheet, cell: str, formula: str) -> None:
        m = X._CELL.fullmatch(cell)
        sh.cells[(int(m.group(2)), X.col_index(m.group(1)))].formula = formula

    def checks(self, sh: X.Sheet, row: int, last: int, cash: bool) -> int:
        F, at, b = self.full, self.full["at"], self.b
        row = self.sec(sh, row, "Checks", 1, last)
        first = row
        P0 = F["P0"]

        def add(label: str, formula: str | None, words: str) -> None:
            nonlocal row
            sh.set(row, 1, label, S_LABEL)
            sh.set(row, 2, None if formula else "Not filed", X.Style(align="center", color=None if formula else MUTED, bold=bool(formula)), formula=formula)
            for c in range(3, last + 1):
                sh.set(row, c, public_text(words) if c == 3 else None, S_NOTE.but(size=10, wrap=False, valign="center"))
            sh.merges.append(f"C{row}:{X.col_name(last)}{row}")
            row += 1
        yes = lambda cond: f'IF({cond},"{OK}","{CHECK}")'  # noqa: E731
        case1 = f'{F["case"]}="{CASES[0]}"'
        near = yes(f"ABS({F['share']}/{F['close']}-1)<0.005")
        add("Opens on today's price", when(num(F["share"], F["close"]), f'IF({case1},{near},"Your case")', f'"{CHECK}"'),
            "In the case \"" + CASES[0] + "\", a share comes to the last close. Check: no growth from -20% to 60% a year gives the price.")
        add(f"{'Discount rate' if cash else 'Cost of equity'} above the growth for good", yes(f"{F['r']}>{F['tg']}+0.02"),
            "By two points or more. Closer than that, the years after year ten swamp the sum.")
        add("Weight of the years after year ten", when(num(F["after"]), yes(f"{F['after']}<=0.75"), f'"{CHECK}"'),
            f"Three quarters of {'the business' if cash else 'the sum'} or less. Check: most of the answer rests on what happens after year ten.")
        if cash:
            tl, ta = b.at.get(("bs", "total_liab")), b.at.get(("bs", "total_assets"))
            lr, ar = (self.a("bs", k) for k in ("total_liab", "total_assets"))
            both = tl and ta and self.val(lr) is not None and self.val(ar) is not None
            add(f"Assets equal liabilities, {b.years[-1]}", when(num(lr, ar), yes(f"ABS({lr}-{ar})<=MAX(2,0.001*{ar})"), f'"{CHECK}"') if both else None,
                "The filed balance sheet's two sides." if both else "The two sides' lines are not all in the stored filings.")
            fl = P0 - 1
            r_ = lambda k: X.ref(at[k], fl)  # noqa: E731
            if self.filed("fcf", self.i_last) is not None and self.filed("ebitda", self.i_last) is not None and self.filed("dep", self.i_last) is not None:
                prev = X.ref(at["s"], fl - 1) if len(self.hist) > 1 else r_("s")
                built = f"{r_('nopat')}+{r_('dep')}-{r_('capex')}-({r_('s')}-{prev})*{X.ref(F['wc_row'], P0)}"
                add(f"Free cash flow built and filed, {b.years[-1]}", when(num(r_("nopat"), r_("fcf"), r_("capex")), yes(f"ABS({built}-{r_('fcf')})<=0.05*{r_('s')}"), f'"{CHECK}"'),
                    "This sheet's way of building the last filed year, within 5% of sales of the filed figure. Check: interest, other income or working capital moved it.")
            else:
                add("Free cash flow built and filed", None, "The last year's free cash flow is not in the stored filings.")
        else:
            add("ROE above the cost of equity", yes(f"{X.ref(F['m_row'], P0)}>{F['r']}"), "Check: at a return below the cost of equity, growth takes value away and no growth may give the price.")
        sh.flags += [(f"B{first}:B{row - 1}", OK, GREEN), (f"B{first}:B{row - 1}", CHECK, AMBER)]
        F["checks"] = (first, row - 1)
        return row

    def charts(self, sh: X.Sheet, row: int, last: int, cash: bool, H0: int, P1: int) -> int:
        F, at = self.full, self.full["at"]
        self.sec(sh, row, "In pictures", 1, last)
        here = X.quoted(FULL)
        rng = lambda r1, c1, r2, c2: f"{here}!{X.ref(r1, c1, True)}:{X.ref(r2, c2, True)}"  # noqa: E731
        k = next((i for i, j in enumerate(self.hist) if self.filed("fcf" if cash else "profit", j) is not None), len(self.hist))
        c1 = H0 + k
        line = "fcf" if cash else "p"
        sh.charts.append(X.Chart("column", f"{'Free cash flow' if cash else 'Profit'} by year, {self.unit}: filed, then at your inputs", [
            ("Free cash flow" if cash else "Profit", rng(F["head"], c1, F["head"], P1), rng(at[line], c1, at[line], P1), "2F5597", None)], (row + 2, 1), (820, 290), "#,##0;-#,##0;"))
        sh.charts.append(X.Chart("bar", f"Where the answer comes from, {self.unit}", [
            ("Worth today", rng(6, 10, 6 + (2 if cash else 3), 10), rng(6, 14, 6 + (2 if cash else 3), 14), "548235", None)], (row + 2, 9), (430, 290), "#,##0;-#,##0;"))
        for r_ in range(row + 1, row + 19):
            sh.heights[r_] = 15
        return row + 18

    def full_notes(self, sh: X.Sheet, row: int, last: int, cash: bool) -> None:
        R, F, b = self.rates, self.full, self.b
        tgw = TERMINAL[self.region][1]
        yr = b.years[-1]
        items = [f"Round starting numbers, yours to change: risk-free rate {R['rf']:.1%}, beta {R['beta']:g}, extra return asked of shares {R['erp']:.1%}, growth for good {tgw}. "
                 "The basic sheet uses one round 12% in place of these."]
        if cash:
            cost = (f"interest over the average borrowings of {yr} and the year before" if self.debt_filed else
                    f"a round {R['debt']:.1%}, as its filed interest and borrowings do not give one")
            items += [
                f"Cost of borrowing: {cost}. "
                f"Shares and borrowings are weighed at today's market value and the borrowings filed at {yr}.",
                "\"Filed\" beside a row means its last three years together, or as many as are filed. The tax rate is kept between 10% and 40%, capital spending under 60% of sales.",
                f"Capital spending moves in a straight line from its record to {SETTLED:g} times depreciation, enough to replace what wears out and grow a little. "
                + ("" if b.at.get(("cf", "capex")) else "Its yearly capital spending isn't in the stored filings, so it starts there: put in your own if you know it. "),
                ("Working capital starts from its filed working capital days over 365. " if self.wc_filed else "") + "In the filed years that row also holds interest, tax timing and other income: it "
                "is what is left between the build-up and the filed free cash flow.",
                f"\"{CASES[1]}\" starts at the growth it delivered ({F['own_words'] or 'too few years are filed, so a round 10%'}), kept between -10% and 30%, and fades in a straight line to the growth for "
                f"good by year ten. The exit multiple starts at {self.mult_from}; it counts only when you pick it."]
            if F["inv"]:
                items.append(f"Its investments ({yr}) are left out unless you say yes: part of them may not be easy to turn into cash. Minority owners' share is not taken off.")
        else:
            items += ["A bank, a lender or an insurer isn't valued on free cash flow: its cash moves with its loans, deposits and policies. This model starts from its book value and adds what the book earns "
                      "above the cost of equity.",
                      "Profit is the return on equity times the book at the year's start. What is not kept for growth is paid out; a figure below nil means new money raised to grow that fast.",
                      f"\"{CASES[1]}\" starts at the growth it delivered ({F['own_words'] or 'too few years are filed, so a round 10%'}), kept between -10% and 30%, and fades in a straight line to the growth for "
                      f"good by year ten. The exit multiple starts at {self.mult_from}; it counts only when you pick it."]
        items += [self.issued_note(), growth_means("cash", book=not cash), "Your inputs, your answer: StratLab puts no value on any share. Not investment advice."]
        self.notes(sh, row, last, items)


def _total() -> dict:
    return {"fill": S_TOTAL.fill, "border": S_TOTAL.border}

