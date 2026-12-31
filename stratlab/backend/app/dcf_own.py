"""The reader's own figures in a company's Excel model (GET /research/deep/{symbol}/workbook with the page's own address parameters).

"Value it yourself" keeps what a reader changed in its address, `dcf` for the basic sum and `dcffull` for the full one, each as `name~figure` one after
another (frontend lib/viewState.ts writeInputs), only the figures that differ from where the sum opens. This reads them back, holds each to the limits
its box has on the page (LIMITS here is lib/dcf.ts's table of the same name: tests/test_dcf_own.py holds the two together), types them into the yellow
cells of the workbook the engine builds, and says on its first sheet that they are the reader's and what each opened at. Every other cell stays the
formula it was, so the file answers what the page answers and still moves with any change.

A file with a reader's figures is made for that request alone and kept nowhere."""
from __future__ import annotations

import math
import re

from . import xlsx_book as X
from .company_engine import serve
from .company_engine.docs import workbook as W
from .company_engine.docs import workbook_dcf as D

GROWTH, SHARE_OF = (-20, 60), (0, 60)
FREE = (-1e12, 1e12)                      # an amount in the filing's unit: taken as typed on the page, so only a figure no company has is refused
# per sum: the figures its boxes take, in the page's own units (% and amounts), each with its name, its limits and the unit it is said in
LIMITS: dict[str, dict[str, tuple[str, tuple[float, float], str]]] = {
    "basic": {"g1": ("Sales growth a year, years 1 to 5", GROWTH, "%"), "g2": ("Sales growth a year, years 6 to 10", GROWTH, "%"),
              "margin": ("Free cash flow, share of sales", (-10, 60), "%"), "rate": ("Discount rate", (4, 25), "%"),
              "forever": ("Growth for good after year ten", (0, 10), "%"), "sales": ("Sales", FREE, ""), "netDebt": ("Borrowings less cash", FREE, "")},
    "book": {"roe": ("Return on equity", (-10, 60), "%"), "g1": ("Book value growth a year, years 1 to 5", GROWTH, "%"),
             "g2": ("Book value growth a year, years 6 to 10", GROWTH, "%"), "rate": ("Cost of equity", (4, 25), "%"),
             "forever": ("Growth for good after year ten", (0, 10), "%"), "book": ("Book value", FREE, "")},
    "full": {"g1": ("Sales growth a year, years 1 to 5", GROWTH, "%"), "g2": ("Sales growth a year, years 6 to 10", GROWTH, "%"),
             "margin": ("EBITDA margin", (-20, 90), "%"), "tax": ("Tax rate", SHARE_OF, "%"), "dep": ("Depreciation, share of sales", SHARE_OF, "%"),
             "capex": ("Capital spending, share of sales, year 1", (0, 80), "%"), "capexEnd": ("Capital spending by year ten", (0, 80), "%"),
             "wc": ("Working capital, share of new sales", (-40, 60), "%"), "rf": ("Risk-free rate", (0, 15), "%"), "beta": ("Beta", (0, 3), ""),
             "erp": ("Extra return asked of shares", (0, 15), "%"), "kd": ("Cost of borrowing, before tax", (0, 25), "%"),
             "forever": ("Growth for good after year ten", (0, 10), "%"), "multiple": ("EV/EBITDA at year ten", (0, 60), "x"),
             "sales": ("Sales", FREE, ""), "debt": ("Borrowings", FREE, ""), "cash": ("Cash", FREE, "")},
}
WORDS = {"after": {"growth": D.AFTER[0], "exit": D.AFTER[1]}, "timing": {"end": D.TIMING[0], "mid": D.TIMING[1]}}
WORD_NAMES = {"after": "the years after year ten by", "timing": "each year's cash counted at"}
ABOVE_NIL = ("sales", "book")
LONGEST = 600                             # characters of one sum's figures in the address: every figure of the full one, typed, is under half of it


class OwnError(ValueError):
    """A figure in the address its box on the page would not take, in words for the reader."""


def said(v: float, unit: str) -> str:
    n = f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1000 else f"{v:,.0f}"
    return f"{n}{unit}"


def read(raw: str | None) -> dict[str, float | str]:
    """The figures and words of one sum as the address holds them; a part that is neither is left out, as the page leaves it out."""
    out: dict[str, float | str] = {}
    for part in str(raw or "")[:LONGEST].split("_"):
        k, sep, v = part.partition("~")
        if not sep or not v:
            continue
        if k in WORDS:
            if v in WORDS[k]:
                out[k] = v
            continue
        try:
            n = float(v)
        except ValueError:
            continue
        if math.isfinite(n):
            out[k] = n
    return out


def held(kind: str, got: dict[str, float | str], most: dict[str, float] | None = None) -> dict[str, float | str]:
    """The figures this sum takes, each inside its box's limits (`most`: a limit the company's own figure raises); OwnError names one that isn't."""
    out: dict[str, float | str] = {}
    for k, v in got.items():
        if k in WORDS:
            if kind == "full":
                out[k] = v
            continue
        if k not in LIMITS[kind]:
            continue
        name, (lo, hi), unit = LIMITS[kind][k]
        hi = max(hi, (most or {}).get(k, hi))
        if k in ABOVE_NIL and not v > 0:
            raise OwnError(f"{name} has to be above nil.")
        if not lo <= v <= hi:
            raise OwnError(f"{name} can't be {said(v, unit)}: " + ("no company's figure is that large." if (lo, hi) == FREE else f"it takes {said(lo, unit)} to {said(hi, unit)}."))
        out[k] = v
    return out


def asked(dcf: str | None, full: str | None) -> dict[str, dict] | None:
    """What a reader typed, by sum, or None when nothing was: the workbook is then the one everybody gets. The limits no company changes are checked
    here, before anything is built (`dcf` is held to both sums it can be of: which one is the company's is known once it is)."""
    a, z = read(dcf), read(full)
    a = held("book" if "roe" in a or "book" in a else "basic", a)
    z = {**held("full", {k: v for k, v in z.items() if k != "multiple"}), **({"multiple": z["multiple"]} if "multiple" in z else {})}
    got = {k: v for k, v in (("dcf", a), ("full", z)) if v}
    if not got:
        return None
    return got


class Typed:
    """The reader's figures typed into a built workbook (`b`: the engine's builder, its DCF sheets' cells by name in b.dcf)."""

    def __init__(self, b) -> None:
        self.b, self.s = b, b.dcf
        self.told: dict[str, list[str]] = {}                 # the reader's figures in words, by sheet: what the first sheet lists

    # ---------- cells ----------
    @staticmethod
    def at(cell: str) -> tuple[int, int]:
        return W._cell(cell.rpartition("!")[2])

    def put(self, sheet: str, cell, v, yours: bool = True) -> None:
        r, c = cell if isinstance(cell, tuple) else self.at(cell)
        x = self.b.book.get(sheet).cells[(r, c)]
        x.value, x.formula = v, None
        if yours and x.style.fill != D.INPUT_FILL:
            x.style = x.style.but(fill=D.INPUT_FILL, color=D.S_YOURS.color)

    def val(self, sheet: str, cell) -> float | None:
        r, c = cell if isinstance(cell, tuple) else self.at(cell)
        return self.s.val(self.s.there(sheet, X.ref(r, c, True)))

    def note(self, sheet: str, row: int, col: int, words: str) -> None:
        x = self.b.book.get(sheet).cells.get((row, col))
        if x is not None:
            x.value, x.formula = words, None

    def tell(self, kind: str, k: str, v, opened) -> str:
        name, _l, unit = LIMITS[kind][k]
        was = "" if opened is None else f" (it opened at {said(opened, unit)})"
        self.told.setdefault(D.FULL if kind == "full" else D.BASIC, []).append(f"{name[:1].lower() + name[1:] if name[1:2].islower() else name}: {said(v, unit)}{was}")
        return f"Yours{'' if opened is None else '; opened at ' + said(opened, unit)}"

    def say(self, sheet: str, words: str) -> None:
        self.note(sheet, 3, 1, words)

    # ---------- the two sums ----------
    def basic(self, got: dict) -> None:
        """The basic sheet: a figure a cell, the rest of the sheet formulas over them."""
        s = self.s
        kind = "book" if s.basis == "book" else "basic"
        got = held(kind, got)
        cells = {"g1": "g1", "g2": "g2", "rate": "r", "forever": "tg", **({"roe": "m", "book": "s0"} if kind == "book" else {"margin": "m", "sales": "s0", "netDebt": "nd"})}
        for k, v in got.items():
            pct = LIMITS[kind][k][2] == "%"
            cell = s.basic[cells[k]]
            was = self.val(D.BASIC, cell)
            self.put(D.BASIC, cell, v / 100 if pct else v)
            self.note(D.BASIC, self.at(cell)[0], 3, self.tell(kind, k, v, None if was is None else was * 100 if pct else was))
        if "g1" in got and "g2" not in got:                 # its words were "the same" as the cell just typed over
            self.note(D.BASIC, self.at(s.basic["g2"])[0], 3, "Opens at what today's price needs")
        if got:
            self.say(D.BASIC, "It holds the figures you typed on the page, so its answer is yours, not today's price. Each cell you changed says what it opened at.")

    def opens(self) -> dict[str, float]:
        """Where the page's full sum opens, in the workbook's units, from the workbook's own cells (the engine's tests hold the two together)."""
        s, F, P0 = self.s, self.s.full, self.s.full["P0"]
        g = s.val(F["need"])
        of = lambda c: self.val(D.FULL, c)  # noqa: E731
        got = {"g1": g if g is not None else D.ROUND_GROWTH, "margin": of((F["m_row"], P0)), "dep": of((F["d_row"], P0)), "tax": of((F["tx_row"], P0)), "capex": of((F["cx_row"], P0)),
               "capexEnd": of((F["cx_row"], F["T"])), "wc": of((F["wc_row"], P0)), "forever": of(F["tg"]), "rf": of(F["rf"]), "beta": of(F["beta"]), "erp": of(F["erp"]),
               "kd": of(F["kd"]), "sales": s.val(s.start()[0]), "debt": of(F["debt_v"]) or 0, "cash": of(F["cash_v"]) or 0}
        got["g2"] = got["g1"]
        # the multiple the page opens at is today's, on the profit the sum starts from; the sheet's own may be the share's median over its years
        ttm = s.market.get("ttm_ebitda") if s.start()[0] == s.market.get("ttm_sales") else None
        ebitda, cap = s.val(ttm) if s.val(ttm) else self.val(D.FULL, (F["at"]["e"], P0 - 1)), of(F["cap"])
        got["multiple"] = X._round((cap + got["debt"] - got["cash"]) / ebitda, 1) if ebitda and ebitda > 0 and cap else D.ROUND["multiple"]
        return got

    def full(self, got: dict) -> None:
        """The full sheet. The page holds every figure where it opened until the reader moves it, so the case is the reader's own growth, and a cell that
        would have followed a changed one keeps the figure the page shows."""
        s, F = self.s, self.s.full
        if s.basis != "cash" or not F:                       # a lender's page has no full sum, so there is nothing typed to carry
            return
        first = self.opens()
        got = held("full", got, {"multiple": first["multiple"]})
        if not got:
            return
        P0, T, sheet = F["P0"], F["T"], self.b.book.get(D.FULL)
        now = {**first, **{k: v / 100 if LIMITS["full"][k][2] == "%" else v for k, v in got.items() if k not in WORDS}}
        for k, v in got.items():
            if k in WORDS:
                self.put(D.FULL, F["after_by" if k == "after" else "timing"], WORDS[k][v], yours=False)
                self.told.setdefault(D.FULL, []).append(f"{WORD_NAMES[k]} {WORDS[k][v].lower()}")
        self.put(D.FULL, F["case"], D.CASES[2], yours=False)
        self.put(D.FULL, (F["mine_row"], P0), now["g1"])
        self.put(D.FULL, (F["mine_row"], P0 + 5), now["g2"])
        rows = {"margin": F["m_row"], "dep": F["d_row"], "tax": F["tx_row"], "capex": F["cx_row"], "wc": F["wc_row"]}
        cells = {**{k: (r, P0) for k, r in rows.items()}, "capexEnd": (F["cx_row"], T), **{k: F[c] for k, c in (
            ("forever", "tg"), ("rf", "rf"), ("beta", "beta"), ("erp", "erp"), ("kd", "kd"), ("debt", "debt_v"), ("cash", "cash_v"), ("multiple", "mult"))}}
        if "debt" in got:                                    # its weight in the discount rate moves with it, as on the page
            cap, d = F["cap"], F["debt_v"]
            sheet.cells[self.at(F["we"])].formula = D.when(D.num(cap), f"IF({cap}+{d}>0,{cap}/({cap}+{d}),1)", "1")
        for k, cell in cells.items():
            if k in got:
                self.put(D.FULL, cell, now[k])
        if "sales" in got:
            self.sales(now["sales"])
        for k, cell in cells.items():
            if k not in got and (k != "multiple" or got.get("after") == "exit") and k not in ("debt", "cash"):
                v = self.val(D.FULL, cell)
                if v is None or abs(v - now[k]) > 1e-12:
                    self.put(D.FULL, cell, now[k])
        for k in got:
            if k not in WORDS:
                unit = 100 if LIMITS["full"][k][2] == "%" else 1
                words = self.tell("full", k, got[k], first[k] * unit)
                if k in rows and len(words) <= 24:
                    self.note(D.FULL, rows[k], 2, words)
                elif k in rows:
                    self.note(D.FULL, rows[k], 2, "Yours")
        self.note(D.FULL, F["mine_row"], 2, "Yours")
        self.say(D.FULL, f"It holds the figures you typed on the page, so its answer is yours, not today's price. The growth case is \"{D.CASES[2]}\"; pick "
                         f"\"{D.CASES[0]}\" to see the growth today's price needs at your other figures.")

    def sales(self, v: float) -> None:
        """The sales the first year grows from: a filed cell on the sheet, so the reader's own stands in a yellow cell of its own and the years read that."""
        s, F, sheet = self.s, self.s.full, self.b.book.get(D.FULL)
        was = F["s0"]
        mine = s.pair(sheet, 17, 4, 8, "Sales the first year grows from (yours)", v, None, D.S_YOURS.but(fmt=D.MONEY))
        swap = lambda f, a, z: re.sub(re.escape(a) + r"(?!\d)", lambda _m: z, f)  # noqa: E731
        for k in ("s", "wc"):
            cell = sheet.cells[(F["at"][k], F["P0"])]
            cell.formula = swap(cell.formula, was, mine)
        there = was if "!" in was else s.there(D.FULL, was)
        for cell in self.b.book.get(D.WORK).cells.values():
            if cell.formula:
                cell.formula = swap(cell.formula, there, s.there(D.FULL, mine))

    def cover(self) -> None:
        sh = self.b.book.get("Cover")
        self.b.para(sh, 3, 1, 4, "Your own figures are in this file. The DCF sheets hold what you typed on the page, not StratLab's figures: " + " ".join(f"{sheet}: {'; '.join(xs)}." for sheet, xs in self.told.items())
                    + " Everything else is as the model opens for every reader.", X.Style(color="1B1F24", fill="FFF9E8", wrap=True, valign="center"))


def build(model, got: dict[str, dict], audience: str = "", usd_inr: float | None = None, usd_at: str | None = None):
    """(the engine's builder, its book) with the reader's figures typed in. Raises OwnError."""
    b = W._Builder(model, audience, usd_inr, usd_at)
    b.build()
    t = Typed(b)
    if got.get("dcf"):
        t.basic(got["dcf"])
    if got.get("full"):
        t.full(got["full"])
    if t.told:
        t.cover()
        b.widen()
    return b


def workbook(r: str, sym: str, name: str, got: dict[str, dict], audience: str = "", last_good: bool = False,
             usd: tuple[float | None, str | None] = (None, None)) -> bytes | dict | serve.Final:
    """serve.v2_workbook with the reader's figures in it: the same version of the model, the same waits and refusals, and the same check of the finished
    file. Raises OwnError for a figure outside its limits."""
    plain = serve.v2_workbook(r, sym, name, audience=audience, last_good=last_good, usd=usd)
    if not isinstance(plain, bytes):
        return plain
    from . import engine_door
    from .theme_engine.store import Store
    try:
        pick = serve._pick(r, sym, name, Store(), None, serve.CLICK_WAIT, None, last_good)
        if not isinstance(pick, serve.Picked):
            return pick if isinstance(pick, (dict, serve.Final)) else serve.workbook_not_ready(name, sym)
        body = build(pick.model, got, audience, *(usd if r == "IN" else (None, None))).book.to_bytes()
        if bad := engine_door.workbook(body, serve.workbook_holds(pick.model)):
            print("own workbook:", sym, str(bad[:2])[:200])
            return serve.workbook_not_ready(name, sym)
        return engine_door.checked(body)
    except OwnError:
        raise
    except Exception as e:
        print("own workbook failed:", sym, str(e)[:200])
        return serve.workbook_not_ready(name, sym)
