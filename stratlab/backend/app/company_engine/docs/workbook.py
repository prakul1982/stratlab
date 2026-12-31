"""feat207xls: a company's model as an Excel workbook (GET /research/deep/{symbol}/workbook), built from the same CompanyModel its deck
is drawn from (serve.v2_workbook picks the version the deck serves), so a figure in the workbook is the figure on the deck's page.

Sheets (a sheet with nothing to hold is left out, and the cover says why):
- Cover: the company, its key figures, what each sheet holds (each a link), how to read the workbook, what the stored filings do not hold
  (the model's data gaps) and the deck's own disclaimer.
- Annual P&L, Balance sheet, Cash flow: the statement lines a year (up to YEARS_MAX year-ends: ten years of change, so a ten-year growth
  rate works out in the sheet), each figure as stored with its source on the Sources sheet. A total that the stored lines add up to is a
  formula over them; a lender's liabilities are not added up (its deposits are not among the stored lines). Where capital spending is not
  among the stored lines it is estimated by the company page's own rule (deepdive.numbers): the change in fixed assets and work in progress
  plus the year's depreciation, no figure where that comes to under half the depreciation.
- Quarters: the stored quarters, with the net margin and the change on the same quarter a year before as formulas.
- Ratios: every ratio as a live formula over the statement cells (EBITDA margin is the P&L's EBITDA cell over its sales cell), with the
  company model's rules (model/ratios.py): blank where an input is not stated, "n.m." on a nil or negative denominator, a lender's EBITDA,
  debt and cash-conversion ratios left out (K7); the growth rates compounded over 3, 5 and 10 calendar years with the model's tiny-base rule;
  the ratios the source states (ROCE and the working-capital days) as stated. A test works every formula out and checks it against the
  model's own figure.
- Industry measures: the lens family's own measures as the deck's industry page chooses them (docs/sections/lens.measures): the latest value,
  its period, the family median, what was looked for and not found; and every stored period of each.
- Valuation: the market today (the last close, the market value, today's multiples beside their month-end history: the deck's page 12) and,
  for the readers the deck's page 13 is drawn for (COMPANY_ASSUMES_AUDIENCE, assumes.allowed), the deck's grid as formulas: the growth a year
  over ten years today's multiple needs at each discount rate and exit multiple.
- DCF (basic), DCF (full) and Workings (workbook_dcf.py): in every reader's copy, filled in and live, opening on today's price.
- Football field, Model inputs, Peers, Own multiples, Cash to shareholders, Dividend discount, Residual income, Assets and no growth, Sum of the parts,
  Buyout, Scenarios, Health checks (workbook_models.py, val248): the other models analysts use, each on the company's own figures, summed up on the
  football field right after Valuation. A sheet that does not apply to the company is left out and the football field says why.
- Sources: a row a line of a sheet: its periods, the kind of source, the line as filed and the day it was read.

rel217 (the owner, 24 Dec: "all sheets in it are empty and its all not that properly formatted"): a line no year of which is stored is left
out, and named once in a note under its table; the unit is said once, under the title; what a row's figures are is a numbered note under the
table, never a column beside it; totals are ruled; every column is as wide as its longest figure (`widen`); every sheet prints one page wide
with its header row on each page.

A single year that is missing is a blank cell on a grey fill, never a zero. Growth and changes are over calendar years, never a count of
columns (rel217, ABB: stored years of 2011, 2012, 2024 and 2025 gave a "three-year" rate over fourteen). Facts only: no figure is called good
or bad and no word says to buy or sell. Provider names never appear (branding.public_text). Nothing here reads a store or a source."""
from __future__ import annotations

import re
from datetime import date

from ... import half_years
from ... import xlsx_book as X
from ...branding import HIDDEN_LINKS, public_text
from ...data_rules import OTHER_INCOME, growth_means
from ...xlsx_styles import (DAYS, INPUT_BLUE, INPUT_FILL, MISSING_FILL, MONEY, MUTED, NAVY, NUM2, PCT, PCT2, PRICE, S_BAND, S_BAND_SUB,
                            S_FOOT, S_HEAD, S_HEAD_L, S_LABEL, S_LABEL_B, S_LINK, S_MARK, S_MISSING, S_NOTE, S_SECTION, S_SHARE,
                            S_STATE, S_SUBTOTAL, S_TEXT, S_TOTAL, S_UNIT, S_YOURS, TIMES)
from ..contracts import CompanyModel
from ..model import ratios as RT
from . import refs as R
from . import workbook_dcf as D
from . import workbook_models as V
from .sections import assumes as A_SEC
from .sections import lens as L_SEC
from .sections.base import DISCLAIMER, Ctx

VERSION = 5                        # part of the kept file's key (serve.v2_workbook): raised when what a workbook holds or looks like changes
YEARS_MAX = 11                     # ten years of change and the year before the first (the model keeps eleven: figures/long.YEARS_KEPT)
QUARTERS_MAX = 13
GAPS_MOST = 8                      # the data gaps the cover lists
OUR_WORDS = ("long piece", "build's inputs", "were parsed")      # a gap told in the store's own words says nothing to a reader: not on the cover
BOOK_FAMILIES = ("banks", "nbfc", "insurance", "life_insurance", "mortgage_insurance")
# a band's basis ends with where its closes came from (model/valuation.band): the feeds are not named in print, so that part is left out
BAND_SOURCES = re.compile(r"\s*\((?:kept month-end closes|the month ends of the stored daily closes).*\)\s*$")

# wb211: the colours, number formats and styles are shared with a theme's workbook (app/xlsx_styles.py)
KIND_FMT = {"amt": MONEY, "pct": PCT, "chg": PCT, "x": TIMES, "price": PRICE, "whole": DAYS, "num": NUM2, "count": "#,##0"}
SOURCE_WORDS = {
    "company:long": "the company's annual statements as filed",
    "screener:kept": "the company's statements as filed",
    "page": "the company's statements as filed",
    "ratios": "worked out once by StratLab's company model from the statements",
    "valuation": "worked out from the stored month-end closes and the statements",
    "peers": "the median of the company's peers' stored figures",
    "sector_metrics": "the company's filed sector disclosures",
    "document_read": "read from the company's own documents",
    "deepdive": "read from the company's own documents",
    "presentation": "the company's investor presentation",
    "business": "the company's monthly business update as filed",
    "business_update": "the company's monthly business update as filed",
    "results_xbrl": "the company's quarterly results as filed",
    "kpi_collect": "collected from the company's investor presentations",
}
TABLE_WORDS = {"pl": "profit and loss", "balance": "balance sheet", "cashflow": "cash flow", "ratios_table": "ratios", "quarters": "quarters"}


# ov r1 (i3 Verticals: its market value and P/E of 22 Dec 2026 told as "the company's statements as filed"): a figure of a day's close is both
AT_A_CLOSE = "worked out from the exchange's close and the company's statements"
A_DAY = re.compile(r"\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]{2} \d{4}")


def _when(label: str) -> tuple:
    """A period label's place in time ("Dec 2025" before "22 Dec 2026"): a line's periods read from the earliest to the latest."""
    from datetime import datetime
    for f in ("%d %b %Y", "%b %Y"):
        try:
            d = datetime.strptime(str(label), f)
            return (d.year, d.month, d.day if f[1] == "d" else 31)
        except ValueError:
            continue
    return ()


def source_words(kind: str) -> str:
    return SOURCE_WORDS.get(kind, kind.replace("_", " ").replace(":", ", ") if kind else "")


def _public_ref(ref: str) -> str:
    """A source's reference as printed: the line as it is filed ("profit and loss: Net Profit" for "IN:MARUTI:consolidated:pl:Net Profit"), a
    document's address as it is, never a provider's own address (branding.HIDDEN_LINKS) or name, and none of the store's own keys."""
    t = str(ref or "")
    if any(h in t.lower() for h in HIDDEN_LINKS):
        return ""
    if t.startswith(("http://", "https://")):
        return public_text(t)
    bits = t.split(":")
    if len(bits) >= 5 and bits[0] in ("IN", "US") and bits[3] in TABLE_WORDS:
        return public_text(f"{TABLE_WORDS[bits[3]]}: {':'.join(bits[4:])}")
    return ""


def _day(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso or "")[:10])
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------- the statement lines ----------
# (line, label, a lender's label (None: does not apply to it), kind, look: "" plain, "b" bold, "sub" ruled above, "total" ruled twice, "share"
# a share under its amount)
PL = (("sales", "Sales", "Revenue", "amt", "b"), ("expenses", "Expenses", "Expenses", "amt", ""),
      ("ebitda", "Operating profit (EBITDA)", None, "amt", "sub"), ("opm", "EBITDA margin, as stated", None, "pct", "share"),
      ("other_income", OTHER_INCOME, "Other income", "amt", ""), ("interest", "Interest", "Interest", "amt", ""),
      ("dep", "Depreciation", "Depreciation", "amt", ""), ("operating_income", "Operating income, after depreciation", None, "amt", ""), ("pbt", "Profit before tax", "Profit before tax", "amt", "sub"),
      ("tax_pct", "Tax rate, as stated", "Tax rate, as stated", "pct", "share"), ("profit", "Net profit", "Net profit", "amt", "total"),
      ("profit_owners", "Net profit to shareholders", "Net profit to shareholders", "amt", ""),
      ("eps", "Earnings a share (EPS)", "Earnings a share (EPS)", "price", ""),
      ("dividend_payout", "Dividend payout, as stated", "Dividend payout, as stated", "pct", "share"))
BS_LIAB = (("equity_capital", "Equity capital", ""), ("reserves", "Reserves", ""), ("net_worth", "Net worth", "sub"),
           ("borrowings", "Borrowings", ""), ("other_liabilities", "Other liabilities", ""))
BS_ASSETS = (("fixed_assets", "Fixed assets", ""), ("cwip", "Capital work in progress", ""), ("investments", "Investments", ""),
             ("other_assets", "Other assets", ""))
CF = (("cfo", "Cash from operations", "b"), ("cfi", "Cash from investing", ""), ("cff", "Cash from financing", ""))
STATED = (("roce", "Return on capital employed (ROCE)", "pct"), ("receivable_days", "Receivable days", "whole"),
          ("inventory_days", "Inventory days", "whole"), ("payable_days", "Payable days", "whole"),
          ("ccc", "Cash conversion cycle, days", "whole"), ("wc_days", "Working capital days", "whole"))
QUARTER_ROWS = (("sales", "Sales", "Revenue", "amt", "b"), ("opm", "EBITDA margin, as stated", None, "pct", "share"),
                ("operating_margin", "Operating margin, after depreciation", None, "pct", "share"),
                ("other_income", OTHER_INCOME, "Other income", "amt", ""), ("exceptional", "Exceptional items", "Exceptional items", "amt", ""),
                ("profit", "Net profit", "Net profit", "amt", "total"), ("eps", "Earnings a share (EPS)", "Earnings a share (EPS)", "price", ""))
# rel225: lines only some companies have (a US filer's operating income, a group with other owners), never named as missing where there are none
ONLY_WHERE_FILED = ("operating_income", "profit_owners", "operating_margin")
LOOKS = {"": X.PLAIN, "b": S_LABEL_B, "sub": S_SUBTOTAL, "total": S_TOTAL, "share": S_SHARE}

FIRST = 5                          # the first data row of a table sheet (title, subtitle, a blank row, the header row)
LABEL, C0 = 1, 2                   # the label column and the first period column (rel217: the unit is said once, not in a column of its own)
NOT_FILED = "not in the stored filings"


class _Builder:
    C0 = C0

    def __init__(self, model: CompanyModel, audience: str = "", usd_inr: float | None = None, usd_at: str | None = None,
                 env: dict | None = None) -> None:
        self.m = model
        self.h = model.header
        self.region = self.h.region or "IN"
        self.book = X.Book()
        self.audience = audience
        self.assumes = A_SEC.allowed(audience, env)
        self.usd_inr, self.usd_at = usd_inr, usd_at
        st = model.statements
        self.all_years = [y.label for y in st.years]
        self.years = self.all_years[-YEARS_MAX:]
        self.off = len(self.all_years) - len(self.years)
        self.ycol = {y: C0 + i for i, y in enumerate(self.years)}
        self.notes_col = C0 + len(self.years)
        self.lender = any(fv.state == "n.a." for fv in model.ratios.series.get("ebitda_margin") or [])
        a = model.valuation.assumes
        self.book_based = a.grows == "book" or a.metric == "pb" or (not a.metric and (self.lender or self.h.family in BOOK_FAMILIES))
        self.unit = R.amount_unit(model)
        self.px = R.price_unit(model)
        # ov252: a filer in yuan: its price and its market value are in dollars, its accounts and what they hold a share in yuan
        self.filed_px, self.cap_unit = R.filed_price_unit(model).strip(), R.market_unit(model)
        self.at: dict[tuple[str, str], tuple[str, int]] = {}         # (sheet key, line) -> (sheet name, row)
        self.at_growth: dict[tuple[str, int], tuple[str, str]] = {}  # (line, years) -> (its cell as another sheet names it, "Mar 2021 to Mar 2026")
        self.sources: list[list] = []
        self.feet: dict[str, list[str]] = {}                  # a sheet's numbered notes
        self.absent: dict[str, list[str]] = {}                # a sheet's lines with no stored year, by their labels
        self.same: dict[str, list[tuple[int, int]]] = {}      # a sheet's runs of columns kept one width (widen)
        self.grid_cells: list[tuple[int, int]] = []           # the deck's grid on the Valuation sheet (row, col), for the tests
        self.input_rows: list[tuple[str, int]] = []           # (sheet, row) of each input (the input in column B)
        self.pb_of = ""                                      # the date of the book value a share today's P/B stands on, where it is known
        self.market: dict[str, str] = {}                      # the Valuation sheet's market cells the DCF sheets read, by name
        self.left_out: list[str] = []                         # the sheets this company has nothing for, and why (the cover)

    # ---------- helpers ----------
    day = staticmethod(_day)

    def a(self, key: str, line: str, col: int, fixed: bool = False) -> str | None:
        """A cell of another sheet as a formula names it: 'Annual P&L'!C5."""
        got = self.at.get((key, line))
        if got is None:
            return None
        return f"{X.quoted(got[0])}!{X.ref(got[1], col, fixed)}"

    def back(self, i: int, years: int) -> int | None:
        """The position in `years` of the year-end exactly `years` years before position i's (rel217: by its date, never a count of columns); None
        when that year is not stored."""
        ys = self.m.statements.years[self.off:]
        end = str(ys[i].end or "") if 0 <= i < len(ys) else ""
        if len(end) < 7:
            return i - years if i - years >= 0 else None
        want = (int(end[:4]) - years) * 12 + int(end[5:7])
        for j in range(i - 1, -1, -1):
            e = str(ys[j].end or "")
            if len(e) >= 7 and abs(int(e[:4]) * 12 + int(e[5:7]) - want) <= 1:
                return j
        return None

    def prev(self, col: int) -> int | None:
        """The column of the year before a column's, None when it is not stored."""
        j = self.back(col - C0, 1)
        return None if j is None else C0 + j

    def run_of_years(self) -> list[int]:
        """The stored years up to the latest with none missing between them, as positions in `years`."""
        if not self.years:
            return []
        out = [len(self.years) - 1]
        while (j := self.back(out[0], 1)) is not None:
            out.insert(0, j)
        return out

    def band(self, sh: X.Sheet, text: str, sub: str, last: int) -> None:
        """The sheet's title in the band across its top, and under it what its figures are in: said once."""
        for c in range(1, last + 1):
            sh.set(1, c, public_text(text) if c == 1 else None, S_BAND)
            sh.set(2, c, public_text(sub) if c == 1 else None, S_BAND_SUB)
        sh.heights[1], sh.heights[2] = 26, 18
        sh.footer = f"StratLab. {self.h.name} ({self.h.symbol}). Not investment advice"

    def header(self, sh: X.Sheet, row: int, heads: list[str], first: str = "", mark: bool = True) -> None:
        sh.set(row, LABEL, first or None, S_HEAD_L)
        for i, h in enumerate(heads):
            sh.set(row, C0 + i, h, S_HEAD.but(align="right"))
        if mark:
            sh.set(row, C0 + len(heads), "Note", S_HEAD.but(size=9, wrap=False))
        sh.heights[row] = 20

    def mark(self, sh: X.Sheet, row: int, *texts: str) -> None:
        """A row's notes, said once each under the table: their numbers in the narrow last column."""
        feet = self.feet.setdefault(sh.name, [])
        ids = []
        for t in texts:
            t = " ".join(str(t or "").split())
            if not t:
                continue
            if t not in feet:
                feet.append(t)
            ids.append(str(feet.index(t) + 1))
        if ids:
            sh.set(row, self.notes_at(sh), ", ".join(ids), S_MARK.but(fill=sh.cells[(row, LABEL)].style.fill, border=sh.cells[(row, LABEL)].style.border))

    def notes_at(self, sh: X.Sheet) -> int:
        return max((c for (r, c), x in sh.cells.items() if r == 4 and x.value == "Note"), default=self.notes_col)

    def finish(self, sh: X.Sheet, row: int, last: int) -> int:
        """The table's foot: the lines no year of which is stored, named once, then the numbered notes."""
        items = []
        if self.absent.get(sh.name):
            xs = self.absent[sh.name]
            items.append(f"Not in the stored filings: {', '.join([xs[0], *[x[:1].lower() + x[1:] if x[1:2].islower() else x for x in xs[1:]]])}.")
        items += [f"{i}. {t}" for i, t in enumerate(self.feet.get(sh.name, []), 1)]
        for t in items:
            self.para(sh, row, 1, last, t, S_FOOT)
            row += 1
        return row

    def para(self, sh: X.Sheet, row: int, c1: int, c2: int, text: str, style: X.Style = S_FOOT) -> None:
        """Words across columns c1 to c2, the row tall enough for them to wrap into (Excel does not size a row to a merged cell's words)."""
        for c in range(c1, c2 + 1):
            sh.set(row, c, public_text(text) if c == c1 else None, style)
        if c2 > c1:
            sh.merges.append(f"{X.col_name(c1)}{row}:{X.col_name(c2)}{row}")
        self.tall(sh, row, text, sum(sh.widths.get(c, 9) for c in range(c1, c2 + 1)), style.size or 11)

    @staticmethod
    def tall(sh: X.Sheet, row: int, text: str, width: float, size: float = 11) -> None:
        lines = -(-len(text) // max(8, int(width * (1.12 if size >= 11 else 1.25))))
        sh.heights[row] = max(sh.heights.get(row, 0), min(400, (15 if size >= 11 else 13.5) * lines + 1))

    def source(self, sheet: str, line: str, period: str, fv, kind: str, what: str = "") -> None:
        """`what`: the figure's own name, where the row is a peer's and holds many (ov r1, round 33; Marathon Bancorp under "As filed": "moved +19.2 pts on
        the year", with no word of what moved)."""
        s = getattr(fv, "source", None)
        note = public_text(fv.note or "") if fv is not None else ""
        if note and what and not note.lower().startswith(what.lower()):
            note = f"{what} {note}"
        period = _day(period) if re.fullmatch(r"\d{4}-\d\d-\d\d", str(period or "")) else period
        words = source_words(s.kind if s else "")
        if words.endswith("statements as filed") and A_DAY.fullmatch(str(period or "")):
            words = AT_A_CLOSE
        self.sources.append([sheet, line, period, fv.value if fv is not None else None, kind, words,
                             _public_ref(s.ref if s else ""), _day(s.as_of if s else None), note])

    def put_figure(self, sh: X.Sheet, row: int, col: int, fv, kind: str, label: str, period: str, scale: float = 1.0,
                   look: X.Style = X.PLAIN) -> str | None:
        """A stored figure in its cell (a percentage as Excel holds one: 12.5 as 0.125), its source kept; None when it is a plain value: else
        the cell is left blank on the grey fill and the reason returned for the row's note."""
        fmt = KIND_FMT.get(kind, NUM2)
        if fv is not None and fv.usable():
            sh.set(row, col, fv.value / scale, look.but(fmt=fmt, align="right"))
            self.source(sh.name, label, period, fv, fv.unit or kind)
            return None
        sh.set(row, col, None, S_MISSING.but(border=look.border))
        if fv is None:
            return NOT_FILED
        if fv.state == "n.a.":
            return "does not apply"
        if fv.value is not None:
            return f"held by a check ({public_text(fv.note or (fv.flags[0] if fv.flags else fv.state))})"
        if fv.state == "not_meaningful":
            return "not meaningful"
        return NOT_FILED

    # ---------- the annual sheets ----------
    def lines_block(self, sh: X.Sheet, key: str, row: int, lines: list[tuple]) -> int:
        """A row a line, each year its cell; a line with no year stored is left out and named under the table."""
        st = self.m.statements
        for line, label, kind, look in lines:
            fvs = st.lines.get(line) or []
            vals = [fvs[self.off + i] if self.off + i < len(fvs) else None for i in range(len(self.years))]
            if vals and all(v is not None and v.state == "n.a." for v in vals):
                continue                                   # a line that does not apply to the company (a lender's EBITDA): left out
            if not any(v is not None and v.usable() for v in vals):
                if line not in ONLY_WHERE_FILED:
                    self.absent.setdefault(sh.name, []).append(label.removesuffix(", as stated"))
                continue
            unit = {"price": f", {self.filed_px}", "num": f", {'crore' if self.region == 'IN' else 'million'}"}.get(kind, "")
            lk = LOOKS[look]
            sh.set(row, LABEL, label + unit, lk.but(color=lk.color or "1B1F24", align="left", indent=1 if look == "share" else 0))
            why: dict[str, list[str]] = {}
            for i, y in enumerate(self.years):
                r = self.put_figure(sh, row, C0 + i, vals[i], kind, label, y, 100.0 if kind == "pct" else 1.0, lk)
                if r:
                    why.setdefault(r, []).append(y)
            sh.set(row, self.notes_col, None, lk.but(fmt=None))
            extra = [f"Grey, {', '.join(ys)}: {r}." for r, ys in why.items()]
            if line == "capex" and st.capex_reported:
                est = [y for i, y in enumerate(self.years) if self.off + i < len(st.capex_reported) and not st.capex_reported[self.off + i]
                       and vals[i] is not None and vals[i].usable()]
                if est:
                    extra.append(f"Worked out, not as filed ({_span(est, self.years)}).")
            for rs in st.restated:
                if rs.line == line and rs.year in self.years:
                    extra.append(f"{label}, {rs.year}: restated by the company, first filed {rs.before:,.0f}, now {rs.now:,.0f}."
                                 if rs.before is not None and rs.now is not None else f"{label}, {rs.year}: restated by the company.")
            self.mark(sh, row, *extra)
            self.at[(key, line)] = (sh.name, row)
            row += 1
        return row

    def worked_row(self, sh: X.Sheet, key: str, row: int, line: str, label: str, fmt: str, make, note: str = "", look: str = "") -> int:
        """A row of formulas, one a year: make(col) -> the formula (None leaves the cell empty). A row that works out to nothing in every year is
        not printed."""
        cells = {C0 + i: f for i in range(len(self.years)) if (f := make(C0 + i)) is not None}
        ev = X.Evaluator(self.book)
        if not any(ev.ev(X.parse(f), sh.name) not in (None, "") for f in cells.values()):
            return row
        lk = LOOKS[look]
        sh.set(row, LABEL, label, lk.but(color=lk.color or "1B1F24"))
        for i in range(len(self.years)):
            sh.set(row, C0 + i, None, lk.but(fmt=fmt, align="right"), formula=cells.get(C0 + i))
        sh.set(row, self.notes_col, None, lk.but(fmt=None))
        self.mark(sh, row, note)
        self.at[(key, line)] = (sh.name, row)
        return row + 1

    def part(self, sh: X.Sheet, row: int, title: str, last: int | None = None) -> int:
        """A small heading across a table."""
        for c in range(1, (last or self.notes_col) + 1):
            sh.set(row, c, title if c == 1 else None, S_SECTION)
        return row + 1

    def annual_sheet(self, name: str, title: str, tab: str, sub: str = "") -> X.Sheet:
        sh = self.book.sheet(name, tab)
        basis = self.h.basis or "consolidated"
        self.band(sh, f"{self.h.name} ({self.h.symbol}): {title}", sub or f"{self.unit}, {basis} statements, by the month the year ends in. Red is below nil.",
                  self.notes_col)
        self.header(sh, 4, self.years)
        sh.freeze, sh.repeat = (4, 1), (1, 4)
        sh.width(LABEL, 42)
        for i in range(len(self.years)):
            sh.width(C0 + i, 10.5)
        sh.width(self.notes_col, 7)
        self.same[name] = [(C0, self.notes_col - 1)]
        return sh

    def pl_sheet(self) -> None:
        sh = self.annual_sheet("Annual P&L", "profit and loss by year", "2F5597")
        lines = [(line, lend if self.lender and lend else label, kind, look) for line, label, lend, kind, look in PL if not (self.lender and lend is None)]
        row = self.lines_block(sh, "pl", FIRST, lines)
        if self.lender:
            self.feet.setdefault(sh.name, []).append("EBITDA and its margin do not apply to a lender or an insurer, so they are left out.")
        self.finish(sh, row + 1, self.notes_col)

    def bs_sheet(self) -> None:
        sh = self.annual_sheet("Balance sheet", "balance sheet by year", "548235")
        row = self.part(sh, FIRST, "Equity and liabilities")
        first = row
        row = self.lines_block(sh, "bs", row, [(k, lab, "amt", look) for k, lab, look in BS_LIAB])
        cols = lambda c: [self.a("bs", k, c) for k in ("equity_capital", "reserves", "borrowings", "other_liabilities")]  # noqa: E731
        if not self.lender and all(self.at.get(("bs", k)) for k in ("equity_capital", "reserves", "borrowings", "other_liabilities")):
            row = self.worked_row(sh, "bs", row, "total_liab", "Total equity and liabilities", MONEY, lambda c: _sum_if_all(cols(c)),
                                  "Added up here: equity capital, reserves, borrowings and other liabilities.", "total")
        elif self.region == "US" and all(self.at.get(("bs", k)) for k in ("net_worth", "borrowings", "other_liabilities")):
            # R217: a US filing gives equity as one line; what is owed but not borrowed is its total assets less equity and borrowings
            row = self.worked_row(sh, "bs", row, "total_liab", "Total equity and liabilities", MONEY,
                                  lambda c: _sum_if_all([self.a("bs", k, c) for k in ("net_worth", "borrowings", "other_liabilities")]),
                                  "Added up here: net worth, borrowings and other liabilities (all else it owes"
                                  + (", a lender's deposits among them)." if self.lender else ")."), "total")
        if row == first:
            self._drop(sh, first - 1)
            row = first - 1
        start = row
        row = self.part(sh, row, "Assets")
        first = row
        row = self.lines_block(sh, "bs", row, [(k, lab, "amt", look) for k, lab, look in BS_ASSETS])
        acols = lambda c: [self.a("bs", k, c) for k in ("fixed_assets", "cwip", "investments", "other_assets")]  # noqa: E731
        if all(self.at.get(("bs", k)) for k in ("fixed_assets", "cwip", "investments", "other_assets")):
            row = self.worked_row(sh, "bs", row, "total_assets", "Total assets", MONEY, lambda c: _sum_if_all(acols(c)),
                                  "Added up here: fixed assets, work in progress, investments and other assets."
                                  + (" A lender's deposits are not among the stored lines, so its liabilities are not added up." if self.lender else ""), "total")
        elif self.region == "US" and self.at.get(("bs", "other_assets")):
            fx = lambda c: self.a("bs", "fixed_assets", c) if self.at.get(("bs", "fixed_assets")) else "0"  # noqa: E731
            row = self.worked_row(sh, "bs", row, "total_assets", "Total assets", MONEY,
                                  lambda c: f'IF(ISNUMBER({self.a("bs", "other_assets", c)}),{self.a("bs", "other_assets", c)}+IF(ISNUMBER({fx(c)}),{fx(c)},0),"")',
                                  "Added up here: fixed assets and other assets (all else it owns, cash among it).", "total")
        if row == first:
            self._drop(sh, start)
            row = start
        start = row
        row = self.part(sh, row, "Also filed")
        first = row
        row = self.lines_block(sh, "bs", row, [("cash", "Cash and equivalents", "amt", ""), ("shares", "Shares", "num", "")])
        if self.at.get(("bs", "shares")) and self.at.get(("bs", "net_worth")):
            row = self.worked_row(sh, "bs", row, "bvps", f"Book value a share, {self.px}", PRICE, lambda c: _div_f(self.a("bs", "net_worth", c), self.a("bs", "shares", c)),
                                  "Net worth over the shares; the shares are net profit over EPS, the year's average.")
        if row == first:
            self._drop(sh, start)
            row = start
        self.finish(sh, row + 1, self.notes_col)

    @staticmethod
    def _drop(sh: X.Sheet, row: int) -> None:
        for k in [k for k in sh.cells if k[0] == row]:
            del sh.cells[k]

    def cf_sheet(self) -> None:
        sh = self.annual_sheet("Cash flow", "cash flow by year", "BF8F00")
        row = self.lines_block(sh, "cf", FIRST, [(k, lab, "amt", look) for k, lab, look in CF])
        parts = lambda c: [self.a("cf", k, c) for k in ("cfo", "cfi", "cff")]  # noqa: E731
        if all(self.at.get(("cf", k)) for k in ("cfo", "cfi", "cff")):
            row = self.worked_row(sh, "cf", row, "net", "Net cash flow", MONEY, lambda c: _sum_if_all(parts(c)), "The three cash flows added up here.", "sub")
        if not self.lender:
            head = row
            row = self.part(sh, row, "What is left after capital spending")
            first = row
            st = self.m.statements
            stored = lambda k: any(fv.usable() for fv in (st.lines.get(k) or [])[self.off:])  # noqa: E731
            if stored("capex"):
                row = self.lines_block(sh, "cf", row, [("capex", "Capital spending", "amt", "")])
            else:
                # Release 236: never worked out from the balance sheet: its rise also counts companies bought, goodwill and leases
                self.absent.setdefault(sh.name, []).append("Capital spending")
            if stored("fcf"):
                row = self.lines_block(sh, "cf", row, [("fcf", "Free cash flow", "amt", "total")])
            else:
                before = row
                if self.at.get(("cf", "cfo")) and self.at.get(("cf", "capex")):
                    row = self.worked_row(sh, "cf", row, "fcf", "Free cash flow", MONEY, lambda c: _sum_if_all([self.a("cf", "cfo", c), f"-{self.a('cf', 'capex', c)}"]),
                                          "Cash from operations less capital spending.", "total")
                if row == before:
                    self.absent.setdefault(sh.name, []).append("Free cash flow")
            if self.at.get(("cf", "fcf")) and self.at.get(("pl", "sales")):
                row = self.worked_row(sh, "cf", row, "fcf_share", "Share of sales", PCT, lambda c: _div_f(self.a("cf", "fcf", c), self.a("pl", "sales", c)), "", "share")
            if row == first:
                self._drop(sh, head)
                row = head
        self.finish(sh, row + 1, self.notes_col)

    # ---------- quarters ----------
    def quarters_sheet(self) -> None:
        qs = self.m.quarterly.quarters[-QUARTERS_MAX:]
        n, word = len(qs), half_years.word(self.m.quarterly.months)
        if not any(getattr(q, f, None) is not None for q in qs for f in ("sales", "profit")):
            self.left_out.append(f"{word.capitalize()}s: none are stored for the company yet.")
            return
        sh = self.book.sheet(f"{word.capitalize()}s", "7030A0")
        labels = [q.label for q in qs]
        last = C0 + n
        self.band(sh, f"{self.h.name} ({self.h.symbol}): the {word}s",
                  f"{self.unit}, {self.m.quarterly.basis or self.h.basis or 'consolidated'} results, by the month the {word} ends in. Red is below nil.", last)
        sh.freeze, sh.repeat = (4, 1), (1, 4)
        self.header(sh, 4, labels)
        sh.width(LABEL, 42)
        for i in range(n):
            sh.width(C0 + i, 10.5)
        sh.width(last, 7)
        self.same[sh.name] = [(C0, last - 1)]
        row = FIRST
        at: dict[str, int] = {}
        for field, label, lend, kind, look in QUARTER_ROWS:
            vals = [getattr(q, field, None) for q in qs]
            if self.lender and lend is None:
                continue
            label = lend if self.lender and lend else label
            if all(v is None or (field in ("sales", "profit") and q.state != "ok") for q, v in zip(qs, vals)):
                if field not in ONLY_WHERE_FILED:
                    self.absent.setdefault(sh.name, []).append(label.removesuffix(", as stated"))
                continue
            lk = LOOKS[look]
            sh.set(row, LABEL, label + (f", {self.filed_px}" if kind == "price" else ""), lk.but(color=lk.color or "1B1F24", align="left", indent=1 if look == "share" else 0))
            blank = []
            for i, (q, v) in enumerate(zip(qs, vals)):
                if v is None or (field in ("sales", "profit") and q.state != "ok"):
                    sh.set(row, C0 + i, None, S_MISSING.but(border=lk.border))
                    blank.append(q.label)
                    continue
                sh.set(row, C0 + i, v / 100 if kind == "pct" else v, lk.but(fmt=KIND_FMT[kind], align="right"))
                src = self.m.quarterly.source
                self.sources.append([sh.name, label, q.label, v, {"pct": "%", "amt": self.unit, "price": self.filed_px}[kind], source_words(src.kind if src else ""),
                                     _public_ref(src.ref if src else ""), _day(src.as_of if src else None), ""])
            sh.set(row, last, None, lk.but(fmt=None))
            self.mark(sh, row, f"Grey, {', '.join(blank)}: {NOT_FILED}." if blank else "")
            at[field] = row
            row += 1
        S = lambda f, i: f"{X.ref(at[f], C0 + i)}" if f in at else None  # noqa: E731
        ends = {q.period_end: i for i, q in enumerate(qs) if q.period_end}
        ev = X.Evaluator(self.book)

        def worked(label: str, make, note: str) -> None:
            nonlocal row
            fs = [make(i) for i in range(n)]
            if not any(f is not None and ev.ev(X.parse(f), sh.name) not in (None, "") for f in fs):
                return
            sh.set(row, LABEL, label, S_LABEL)
            for i, f in enumerate(fs):
                if f is not None:
                    sh.set(row, C0 + i, None, X.Style(fmt=PCT, align="right"), formula=f)
            self.mark(sh, row, note)
            row += 1
        row = self.part(sh, row, "Worked out", last)
        first = row
        if "sales" in at and "profit" in at:
            worked("Net margin", lambda i: _div_f(S("profit", i), S("sales", i), -RT.LOSS_MAX, RT.MARGIN_MAX), "Net profit over sales; n.m. " + NO_MARGIN)
        for field, label in (("sales", "Revenue" if self.lender else "Sales"), ("profit", "Net profit")):
            if field not in at:
                continue
            back = lambda q: ends.get(_months_back(q.period_end, 12)) if q.period_end else None  # noqa: E731
            worked(f"{label}, change on the year", lambda i, field=field: None if (j := back(qs[i])) is None else _yoy_f(S(field, i), S(field, j)),
                   f"Against the {word} ending twelve months before; blank where that one is not stored; n.m. from a loss or nil, or beyond 1,000%.")
        if row == first:
            self._drop(sh, first - 1)
            row = first - 1
        self.finish(sh, row + 1, last)

    # ---------- ratios ----------
    def ratios_sheet(self) -> None:
        sh = self.annual_sheet("Ratios", "ratios by year", "C55A11", "Live formulas over the statement sheets. n.m.: not meaningful, over a nil or negative figure or one too small to measure by.")
        P = lambda line, c: self.a("pl", line, c) if c is not None else None  # noqa: E731
        B = lambda line, c: self.a("bs", line, c) if c is not None else None  # noqa: E731
        C = lambda line, c: self.a("cf", line, c) if c is not None else None  # noqa: E731
        prev = self.prev
        row = FIRST
        W = lambda row, *a: self.worked_row(sh, "rt", row, *a)  # noqa: E731

        def block(row: int, title: str, fill) -> int:
            """A headed part of the table: left out, heading and all, when none of its rows works out."""
            start = self.part(sh, row, title)
            end = fill(start)
            if end == start:
                self._drop(sh, row)
                return row
            return end
        grow = "Revenue" if self.lender else "Sales"
        since = "Over the year before's, less one; n.m. from a loss or nil, or beyond 1,000%; blank where the year before is not stored."

        def growth(row: int) -> int:
            for line, get, key, label in (("sales", P, "sales_growth", grow), ("profit", P, "profit_growth", "Net profit"), ("net_worth", B, "book_growth", "Net worth")):
                if get(line, C0):
                    row = W(row, key, f"{label} growth", PCT, lambda c, get=get, line=line: _yoy_f(get(line, c), get(line, prev(c))), since)
            return row
        row = block(row, "Growth on the year before", growth)

        def returns(row: int) -> int:
            if not self.lender and P("ebitda", C0) and P("sales", C0):
                row = W(row, "ebitda_margin", "EBITDA margin", PCT, lambda c: _div_f(P("ebitda", c), P("sales", c), low=-RT.LOSS_MAX), "EBITDA over sales; n.m. where sales are nil or below, or a loss is more than twice the sales.")
            if P("profit", C0) and P("sales", C0):
                row = W(row, "net_margin", "Net margin", PCT, lambda c: _div_f(P("profit", c), P("sales", c), -RT.LOSS_MAX, RT.MARGIN_MAX), "Net profit over sales; n.m. " + NO_MARGIN)
            if P("profit", C0) and B("net_worth", C0):
                row = W(row, "roe", "Return on equity (ROE)", PCT, lambda c: _roe_f(_own_f(P("profit_owners", c), P("profit", c)), B("net_worth", c), self._worth_before(c)),
                        ("The shareholders' profit" if P("profit_owners", C0) else "Net profit") + " over the average of the year's and the year before's net worth (the year's own where the year before is not stored)."
                        + (f" {self.years[0]} takes {self.all_years[self.off - 1]}'s, a year before the first column." if self.off and self.years else ""))
            if not self.lender:
                if C("cfo", C0) and P("profit", C0):
                    row = W(row, "cfo_to_profit", "Cash from operations over net profit", PCT, lambda c: _div_f(C("cfo", c), P("profit", c), -RT.TIMES_PROFIT, RT.TIMES_PROFIT))
                if C("capex", C0) and P("dep", C0):
                    row = W(row, "capex_to_dep", "Capital spending over depreciation", TIMES, lambda c: _div_f(C("capex", c), P("dep", c)))
                if P("sales", C0) and (C("fcf", C0) or (C("cfo", C0) and C("capex", C0))):
                    row = W(row, "fcf_margin", "Free cash flow margin", PCT, lambda c: _div_f(_fcf_e(C("fcf", c), C("cfo", c), C("capex", c)), P("sales", c), low=-RT.LOSS_MAX),
                            "Free cash flow (cash from operations less capital spending) over sales.")
            return row
        row = block(row, "Margins and returns", returns)

        def debt(row: int) -> int:
            if self.lender:
                return row
            if B("borrowings", C0) and B("net_worth", C0):
                row = W(row, "debt_equity", "Debt to equity", TIMES, lambda c: _div_f(B("borrowings", c), B("net_worth", c)), "Borrowings over net worth at the year's end.")
            if B("borrowings", C0) and P("ebitda", C0):
                row = W(row, "debt_ebitda", "Debt to EBITDA", TIMES, lambda c: _div_f(B("borrowings", c), P("ebitda", c)), "Borrowings at the year's end over the year's EBITDA.")
            if P("pbt", C0) and P("interest", C0):
                row = W(row, "interest_cover", "Interest cover", TIMES, lambda c: _cover_f(P("pbt", c), P("interest", c)),
                        "Profit before tax and interest over interest; n.a. in a year with no interest paid.")
            return row
        row = block(row, "Debt", debt)

        def other(row: int) -> int:
            if not self.lender and B("cwip", C0) and B("fixed_assets", C0):
                row = W(row, "cwip_share", "Work in progress over fixed assets", PCT, lambda c: _div_f(B("cwip", c), B("fixed_assets", c)))
            if P("other_income", C0) and P("pbt", C0):
                row = W(row, "other_income_share_of_pbt", "Other income over profit before tax", PCT, lambda c: _div_f(P("other_income", c), P("pbt", c), -RT.TIMES_PROFIT, RT.TIMES_PROFIT))
            for line, label in (("tax_pct", "Tax rate, as stated"), ("dividend_payout", "Dividend payout, as stated")):
                if P(line, C0):
                    row = W(row, line, label, PCT, lambda c, line=line: _link_f(P(line, c)))
            if B("bvps", C0):
                row = W(row, "bvps", f"Book value a share, {self.px}", PRICE, lambda c: _link_f(B("bvps", c)))
            return row
        row = block(row, "Other", other)
        # the ratios the source states (never re-derived: model/ratios.py)
        if not self.lender:
            st = self.m.statements
            row = block(row, "As the filed ratios table states them", lambda row: self.lines_block(sh, "rt", row, [
                (k, lab, kind, "") for k, lab, kind in STATED if any(fv.usable() for fv in (st.lines.get(k) or [])[self.off:])]))
        roa = self.m.ratios.series.get("roa") or []
        if self.lender and roa and roa[-1].usable() and roa[-1].period.label in self.ycol:
            sh.set(row, LABEL, "Return on assets (ROA), as stated", S_LABEL)
            sh.set(row, self.ycol[roa[-1].period.label], roa[-1].value / 100, X.Style(fmt=PCT, align="right"))
            self.source(sh.name, "Return on assets (ROA), as stated", roa[-1].period.label, roa[-1], "%")
            self.mark(sh, row, "The latest year only, as stated for a lender.")
            self.at[("rt", "roa")] = (sh.name, row)
            row += 1
        end = self.growth_block(sh, row + 1)
        if end > row + 1:                     # the last block's columns are spans of years, not the years of the header above: on a page of its own
            sh.breaks.append(row)
            sh.repeat = (1, 2)
            row = end
        self.finish(sh, row + 1, self.notes_col)

    def _worth_before(self, c: int) -> str | None:
        """The year before's net worth for a return on equity: its cell, or its value where that year is stored but is no column here."""
        p = self.prev(c)
        if p is not None:
            return self.a("bs", "net_worth", p)
        if c != C0 or not self.off:
            return None
        nw, ys = self.m.statements.lines.get("net_worth") or [], self.m.statements.years
        fv = nw[self.off - 1] if self.off - 1 < len(nw) else None
        a, z = str(ys[self.off - 1].end or ""), str(ys[self.off].end or "")
        near = len(a) < 7 or len(z) < 7 or abs((int(z[:4]) - int(a[:4])) * 12 + int(z[5:7]) - int(a[5:7]) - 12) <= 1
        return repr(float(fv.value)) if fv is not None and fv.usable() and near else None

    def growth_block(self, sh: X.Sheet, row: int) -> int:
        """Growth a year to the latest year over 3, 5 and 10 calendar years, and the ratios of several years together (model/ratios.py's rules).
        rel217: a window's first year is the year-end that many years before the latest; where it is not stored the cell is blank on grey and the
        note says so."""
        n = len(self.years)
        if n < 2:
            return row
        last, i_last, Y = C0 + n - 1, n - 1, self.years[-1]
        starts = {yrs: self.back(i_last, yrs) for yrs in (3, 5, 10)}
        whole = lambda yrs: (j := self.back(i_last, yrs - 1)) is not None and i_last - j == yrs - 1  # noqa: E731  (that many years, none missing)
        shown = [yrs for yrs in (3, 5, 10) if starts[yrs] is not None or whole(yrs)]
        gone = [f"{yrs}" for yrs, j in starts.items() if j is None]
        away = "" if not gone else (f"The year-end {' or '.join([', '.join(gone[:-1]), gone[-1]] if len(gone) > 1 else gone)} years before {Y} is not stored, so there is no rate over "
                                    "it here.")
        if not shown:
            self.feet.setdefault(sh.name, []).append(away)
            return row
        sh.set(row, LABEL, f"Over several years, to {Y}", S_HEAD_L)
        for k, yrs in enumerate(shown):
            sh.set(row, C0 + k, f"{yrs} years", S_HEAD.but(align="right"))
        for c in range(C0 + len(shown), self.notes_col + 1):
            sh.set(row, c, None, S_HEAD)
        row += 1
        nc = {x.year for x in self.m.statements.not_comparable}
        sales_ref = lambda c: self.a("pl", "sales", c)  # noqa: E731
        items = [("sales", "pl", "Revenue growth a year" if self.lender else "Sales growth a year", (3, 5, 10)), ("profit", "pl", "Net profit growth a year", (3, 5, 10)),
                 ("net_worth", "bs", "Net worth growth a year", (3, 5, 10)), ("eps", "pl", "EPS growth a year", (3, 5, 10)), ("shares", "bs", "Share count growth a year", (5,))]
        for line, key, label, spans in items:
            if not self.a(key, line, C0):
                continue
            sh.set(row, LABEL, label, S_LABEL)
            notes = ["Compounded between the two year-ends; n.m. from a loss or nil at either end, or from a tiny first year."]
            notes.append(away if len(spans) > 1 or starts[spans[0]] is None else "")
            for k, yrs in enumerate(shown):
                if yrs not in spans:
                    continue
                j = starts[yrs]
                c = C0 + k
                if j is None:
                    sh.set(row, c, None, S_MISSING)
                    continue
                y0 = self.years[j]
                if y0 in nc or Y in nc:
                    sh.set(row, c, "n.c.", S_STATE)
                    notes.append("n.c.: not comparable, an end of the window is a part year or a demerger year.")
                else:
                    f = _cagr_f(self.a(key, line, last), self.a(key, line, C0 + j), yrs, sales_ref(C0 + j) if line == "profit" else None)
                    sh.set(row, c, None, X.Style(fmt=PCT, bold=True, align="right"), formula=f)
                    self.at_growth[(line, yrs)] = (f"{X.quoted(sh.name)}!{X.ref(row, c, True)}", f"{y0} to {Y}")
            self.mark(sh, row, *dict.fromkeys(notes))
            row += 1

        def several(label: str, spans: tuple, make, note: str, name: str) -> None:
            nonlocal row
            got = {yrs: make(yrs) for yrs in spans if whole(yrs)}
            ev = X.Evaluator(self.book)
            if not any(ev.ev(X.parse(f), sh.name) not in (None, "") for f in got.values()):
                return
            sh.set(row, LABEL, label, S_LABEL)
            for k, yrs in enumerate(shown):
                if yrs in got:
                    sh.set(row, C0 + k, None, X.Style(fmt=PCT, bold=True, align="right"), formula=got[yrs])
                    self.at_growth[(name, yrs)] = (f"{X.quoted(sh.name)}!{X.ref(row, C0 + k, True)}", f"{self.years[i_last - yrs + 1]} to {Y}")
                elif yrs in spans:
                    sh.set(row, C0 + k, None, S_MISSING)
            self.mark(sh, row, note, "" if len(got) == len(spans) else "Grey: not every one of those years is stored.")
            row += 1
        if not self.lender and self.a("cf", "cfo", C0) and self.a("pl", "profit", C0):
            def cash(yrs: int) -> str:
                c1 = last - yrs + 1
                cf_r = f"{self.a('cf', 'cfo', c1)}:{X.ref(self.at[('cf', 'cfo')][1], last)}"
                p_r = f"{self.a('pl', 'profit', c1)}:{X.ref(self.at[('pl', 'profit')][1], last)}"
                return f'IF(COUNT({cf_r})+COUNT({p_r})<{2 * yrs},"",IF(SUM({p_r})<=0,"n.m.",SUM({cf_r})/SUM({p_r})))'
            several("Cash from operations over net profit, added up", (5, 10), cash, "The years' cash from operations over their net profit, each added up.", "cfo_to_profit")
        for key, label, need in (("fcf_margin", "Free cash flow margin, average", 3), ("roe", "Return on equity, average", 5)):
            at = self.at.get(("rt", key))
            if at:
                rg = lambda yrs, at=at: f"{X.ref(at[1], last - yrs + 1)}:{X.ref(at[1], last)}"  # noqa: E731
                several(label, (5,), lambda yrs, rg=rg, need=need: f'IF(COUNT({rg(yrs)})<{need},"",AVERAGE({rg(yrs)}))', "The average of the yearly figures above.", key)
        return row

    # ---------- industry measures ----------
    def measures_sheet(self) -> None:
        fam = L_SEC.family_word(self.h.family, self.h.region) if self.h.family else ""
        try:
            ms = L_SEC.measures(Ctx(self.m))
        except Exception:
            ms = []
        shown, gone = [m for m in ms if m["shown"]], [m for m in ms if not m["shown"]]
        if not shown:
            names = ", ".join(public_text(m["name"]) for m in gone[:12])
            self.left_out.append(f"Industry measures: none read for the company yet. Looked for: {names}." if names
                                 else "Industry measures: its industry has none of its own here.")
            return
        sh = self.book.sheet("Industry measures", "00B0F0")
        last = 6
        self.band(sh, f"{self.h.name} ({self.h.symbol}): the industry's own measures",
                  (f"The measures its industry is read by ({fam}). " if fam else "") + "The latest value, its period and the family median; every stored period below.", last)
        for c, w in zip(range(1, last + 1), (38, 14, 12, 26, 16, 66)):
            sh.width(c, w)
        for i, t in enumerate(["Measure", "Latest", "Unit", "Period", "Family median", "What it is"]):
            sh.set(4, 1 + i, t, S_HEAD_L.but(indent=int(i == 5)) if i in (0, 5) else S_HEAD if i in (2, 3) else S_HEAD.but(align="right"))
        sh.heights[4] = 20
        sh.freeze, sh.repeat = (4, 1), (1, 4)
        row = FIRST
        long_rows = []
        for m in shown:
            k, unit = m.get("kpi"), m.get("unit") or ""
            fmt, scale = _unit_fmt(unit), 100.0 if unit in ("%", "% chg") else 1.0
            last_ = m["labels"][-1]
            v = R.value(self.m, f"kpi:{m['id']}@{last_}")
            sh.set(row, 1, public_text(m["name"]), S_LABEL_B.but(wrap=True))
            sh.set(row, 2, v / scale if isinstance(v, (int, float)) else None, X.Style(fmt=fmt, bold=True))
            sh.set(row, 3, unit, S_UNIT)
            sh.set(row, 4, L_SEC.period_words(last_), S_UNIT.but(wrap=True))
            if m["median"]:
                mv = R.value(self.m, m["median_ref"])
                sh.set(row, 5, mv / scale if isinstance(mv, (int, float)) else None, X.Style(fmt=fmt))
            else:
                sh.set(row, 5, "–", S_UNIT.but(align="right"))
            d = " ".join(str(m.get("definition") or "").split())
            sh.set(row, 6, public_text(d) or None, S_NOTE.but(valign="center", align="left", indent=1))
            for t, w in ((d, 66), (m["name"], 36), (L_SEC.period_words(last_), 24)):
                self.tall(sh, row, t, w)
            for lab in m["labels"]:
                pfv = _kpi_fv(k, lab)
                med = R.value(self.m, f"kpi:{m['id']}:median@{lab}") if R.usable(self.m, f"kpi:{m['id']}:median@{lab}") else None
                long_rows.append((m["name"], unit, L_SEC.period_words(lab), R.value(self.m, f"kpi:{m['id']}@{lab}"), med, pfv, fmt, scale))
                if pfv is not None:
                    self.source(sh.name, m["name"], lab, pfv, unit)
            row += 1
        if any(not m["median"] for m in shown):
            self.para(sh, row, 1, last, "–: fewer than three companies of its family have the measure, so there is no median.")
            row += 1
        if gone:
            row = self.part(sh, row + 1, "Looked for, and not in this table", last)
            reasons: dict[tuple[str, str], list[str]] = {}           # one row a reason, the measures it holds for beside it
            for m in gone:
                reasons.setdefault((L_SEC.STATUS.get(m["gap"] or "not_disclosed", L_SEC.NOT_DISCLOSED), m["why"][:1].upper() + m["why"][1:] + "."), []).append(m["name"])
            for (status, why), names in reasons.items():
                sh.set(row, 1, status, S_LABEL_B)
                self.para(sh, row, 2, 5, ", ".join(names), S_NOTE.but(valign="center", size=10))
                sh.set(row, 6, public_text(why), S_NOTE.but(valign="center", size=10, align="left", indent=1))
                self.tall(sh, row, why, 64, 10)
                row += 1
        row += 1
        self.part(sh, row, "Every stored period of the measures above", last)
        row += 1
        for i, t in enumerate(["Measure", "Value", "Unit", "Period", "Family median", "Read on, and from"]):
            sh.set(row, 1 + i, t, S_HEAD_L.but(indent=int(i == 5)) if i in (0, 5) else S_HEAD if i in (2, 3) else S_HEAD.but(align="right"))
        row += 1
        before = None
        for name, unit, period, v, med, pfv, fmt, scale in long_rows:
            top = {"border": "top"} if name != before and before is not None and len(long_rows) > len(shown) else {}
            sh.set(row, 1, public_text(name) if name != before else None, S_LABEL.but(**top))
            sh.set(row, 2, v / scale if isinstance(v, (int, float)) else None, (X.Style(fmt=fmt) if isinstance(v, (int, float)) else S_MISSING).but(**top))
            sh.set(row, 3, unit, S_UNIT.but(**top))
            sh.set(row, 4, period, S_UNIT.but(wrap=True, **top))
            self.tall(sh, row, period, 24)
            sh.set(row, 5, med / scale if isinstance(med, (int, float)) else "–", (X.Style(fmt=fmt) if isinstance(med, (int, float)) else S_UNIT.but(align="right")).but(**top))
            src = pfv.source if pfv is not None else None
            words = ", ".join(x for x in (_day(src.as_of), source_words(src.kind)) if x) if src else ""
            sh.set(row, 6, public_text(words) or None, S_NOTE.but(valign="center", wrap=False, size=10, align="left", indent=1, **top))
            before = name
            row += 1

    # ---------- valuation ----------
    def valuation_sheet(self) -> None:
        v = self.m.valuation
        cl, cap = v.close, v.cap
        sh = self.book.sheet("Valuation", "C00000")
        sh.grid = False
        last = 7
        self.band(sh, f"{self.h.name} ({self.h.symbol}): valuation",
                  "Today's price and multiples beside their own month-end history. Arithmetic on today's price, not a forecast and not a valuation by StratLab.", last)
        for c, w in zip(range(1, last + 1), (46, 15, 15, 15, 15, 13, 30)):
            sh.width(c, w)
        row = self.part(sh, 4, "The market today", last)
        at: dict[str, str] = {}

        def line(label: str, value=None, formula=None, fmt: str = MONEY, unit: str = "", when: str = "", bold: bool = False) -> str:
            nonlocal row
            sh.set(row, 1, label, S_LABEL_B if bold else S_LABEL)
            sh.set(row, 2, value, X.Style(fmt=fmt, bold=bold), formula=formula)
            sh.set(row, 3, unit or None, S_UNIT)
            sh.set(row, 4, when or None, S_UNIT)
            row += 1
            return X.ref(row - 1, 2, True)
        if cl.price:
            at["close"] = line("Last close", cl.price, None, PRICE, self.px, _day(cl.date), True)
            self.sources.append([sh.name, "Last close", _day(cl.date), cl.price, self.px, "the exchange's closing price, stored", "", _day(cl.date), ""])
        if cap is not None and cap.usable():
            at["cap"] = line("Market value", cap.value, None, MONEY, self.cap_unit, _day(cap.period.end) or _day(cl.date), True)
            self.source(sh.name, "Market value", cap.period.label or _day(cl.date), cap, self.cap_unit)
            if self.region == "IN" and self.usd_inr:
                rate = line("Rupees a dollar", self.usd_inr, None, "0.00", "₹ a $", _day(self.usd_at))
                self.sources.append([sh.name, "Rupees a dollar", _day(self.usd_at), self.usd_inr, "₹ a $", "the day's stored rupee-dollar reference rate", "", _day(self.usd_at), ""])
                line("Market value in dollars", None, f'IF(AND(ISNUMBER({at["cap"]}),ISNUMBER({rate}),{rate}>0),{at["cap"]}*10/{rate},"")', MONEY, "$ million")
        elif (worked := self.market_value(at.get("close"))) is not None:
            at["cap"] = line("Market value: price times shares", None, worked, MONEY, self.cap_unit, f"Shares of {self.years[-1]}", True)
        year = self.m.price.range_52w
        for name, label, val in (("low_52", "Lowest price, last 52 weeks", year.low), ("high_52", "Highest price, last 52 weeks", year.high)) if year is not None else ():
            if val:
                at[name] = line(label, val, None, PRICE, self.px, _day(cl.date))
                self.sources.append([sh.name, label, _day(cl.date), val, self.px, "the exchange's prices, stored", "", _day(cl.date), ""])
        missing = [w for w, k in (("last close", "close"), ("market value", "cap")) if k not in at]
        if missing:
            self.para(sh, row, 1, last, f"Its {' and '.join(missing)} {'is' if len(missing) == 1 else 'are'}n't stored just now. Type {'it' if len(missing) == 1 else 'them'} on the DCF "
                                        "sheets to set a share against the price.", S_NOTE)
            row += 1
        ylast = C0 + len(self.years) - 1
        for key, name, label, fmt, unit in (("bs", "shares", "Shares", NUM2, "crore" if self.region == "IN" else "million"), ("pl", "eps", "Earnings a share", PRICE, self.filed_px),
                                            ("bs", "bvps", "Book value a share", PRICE, self.filed_px), ("bs", "borrowings", "Borrowings", MONEY, self.unit),
                                            ("bs", "cash", "Cash and equivalents", MONEY, self.unit)):
            if self.lender and name in ("borrowings", "cash") or not self.years:
                continue
            src = self.a(key, name, ylast, True)
            if not src or X.Evaluator(self.book).ev(X.parse(src), sh.name) in (None, ""):
                continue
            at[name] = line(label, None, _link_f(src), fmt, unit, self.years[-1])
        if "borrowings" in at and "cash" in at:
            at["net_debt"] = line("Net debt: borrowings less cash", None, _sum_if_all([at["borrowings"], f"-{at['cash']}"]), MONEY, self.unit, self.years[-1])
        # rel225: the newest figures filed after the year, for the DCF sheets to start from (app/latest_figures.py)
        n = self.m.newest
        newest = {}
        if (got := self.book_now(at.get("close"), at.get("cap"))) is not None:
            newest["book_now"] = line("Book value, newest balance sheet", n.equity, None, MONEY, self.unit, n.at)
            self.sources.append([sh.name, "Book value, newest balance sheet", n.at, n.equity, self.unit, source_words(self.m.statements.source.kind if self.m.statements.source else ""), "", n.at, ""])
            if got:
                line("Book value a share, newest", None, f'IF(AND(ISNUMBER({at["cap"]}),ISNUMBER({at["close"]})),{newest["book_now"]}*{at["close"]}/{at["cap"]},"")', PRICE, self.px, n.at)
        if not self.lender:
            last12 = "last four quarters" if self.m.quarterly.months == 3 else "last two half-years"
            for name, label, val, when in (("ttm_sales", f"Sales, {last12}", n.sales, n.to), ("ttm_ebitda", f"EBITDA, {last12}", n.ebitda, n.to),
                                           ("debt_now", "Borrowings, newest balance sheet", n.debt, n.at), ("cash_now", "Cash, newest balance sheet", n.cash, n.at),
                                           ("sti_now", "Short-term investments, newest balance sheet", n.short_term_investments, n.at)):
                if val is None or not when or (name.endswith("_now") and (n.debt is None or n.cash is None)):
                    continue
                newest[name] = line(label, val, None, MONEY, self.unit, when)
                self.sources.append([sh.name, label, when, val, self.unit, source_words(self.m.statements.source.kind if self.m.statements.source else ""), "", when, ""])
        row += 1
        metrics = [(k, getattr(v, k), v.history.get(k)) for k in ("pe", "pb", "ev_ebitda", "div_yield")]
        rows = [(k, now if now is not None and now.usable() else None, b) for k, now, b in metrics
                if (now is not None and now.usable()) or (b is not None and b.state == "ok")]
        mult_at: dict[str, tuple[str, str | None]] = {}
        tenths: dict[str, str] = {}
        notes: list[str] = []
        if rows:
            banded = any(b is not None and b.state == "ok" for _k, _n, b in rows)
            heads = ["Multiples", "Today"] + (["Median", "Low tenth", "High tenth", "Month ends", "Over"] if banded else [])
            for i in range(last):
                t = heads[i] if i < len(heads) else None
                sh.set(row, 1 + i, t, S_HEAD_L if i == 0 else S_HEAD if i > 4 else S_HEAD.but(align="right"))
            sh.heights[row] = 20
            row += 1
            names = {"pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "div_yield": "Dividend yield"}
            for metric, now, b in rows:
                fmt, scale = (PCT2, 100.0) if metric == "div_yield" else (TIMES, 1.0)
                sh.set(row, 1, names[metric], S_LABEL_B)
                if now is not None:
                    sh.set(row, 2, now.value / scale, X.Style(fmt=fmt, bold=True))
                    self.source(sh.name, f"{names[metric]}, today", now.period.label, now, now.unit)
                else:
                    sh.set(row, 2, "n.m." if getattr(v, metric) is not None and getattr(v, metric).state == "not_meaningful" else None, S_STATE)
                ok = b is not None and b.state == "ok"
                if ok:
                    for c, part in ((3, "median"), (4, "p10"), (5, "p90")):
                        fv = getattr(b, part, None)
                        if fv is not None and fv.usable():
                            sh.set(row, c, fv.value / scale, X.Style(fmt=fmt))
                    sh.set(row, 6, b.months, X.Style(fmt="0", align="center"))
                    sh.set(row, 7, f"{_month(b.since)} to {_month(b.until)}" if b.since and b.until else None, S_UNIT)
                    basis = BAND_SOURCES.sub("", b.basis or "")
                    if basis:
                        notes.append(f"{names[metric]}{', past month ends' if metric == 'pb' else ''}: {basis[:1].lower() + basis[1:]}.")
                else:
                    if banded:
                        sh.set(row, 3, "Too few month ends are stored for a history yet", S_NOTE.but(size=10, wrap=False, valign="center"))
                        sh.merges.append(f"C{row}:G{row}")
                mult_at[metric] = (X.ref(row, 2, True) if now is not None else None, X.ref(row, 3, True) if ok else None)
                if ok:
                    tenths.update({f"{metric}_{k}": X.ref(row, c, True) for k, c in (("low", 4), ("high", 5)) if (row, c) in sh.cells})
                row += 1
            if v.pb is not None and v.pb.usable():
                notes.insert(0, self.pb_rests_on(at.get("close"), at.get("cap")))
            if not banded:
                notes.append("Too few month ends are stored for a history of these yet: a median needs 36.")
            if any(b is not None and b.state == "ok" for _k, _n, b in rows):
                notes.append("Low tenth, high tenth: a tenth of its month ends were below the one, and a tenth above the other.")
        for t in notes:
            self.para(sh, row, 1, last, t)
            row += 1
        if self.assumes:
            row = self.assumes_block(sh, row + 1, mult_at)
        here = X.quoted(sh.name)
        self.market = {k: f"{here}!{x}" for k, x in at.items() if k in ("close", "cap", "net_debt", "low_52", "high_52")}
        self.market.update({k: f"{here}!{x}" for k, x in {**newest, **tenths}.items()})
        for k, (now, med) in mult_at.items():
            if now:
                self.market[k] = f"{here}!{now}"
            if med:
                self.market[f"{k}_median"] = f"{here}!{med}"
        if not at and not rows:                  # not one figure to show
            self.book.sheets.remove(sh)
            self.market = {}
            self.left_out.append("Valuation: no price, market value or multiple is stored for the company yet.")

    def market_value(self, close: str | None) -> str | None:
        """val248: the market value where none is stored: today's price times the shares of the latest filed year, as a formula (rupees times crore shares is
        rupees crore; dollars times million shares, $ million). None where either is missing, or where its accounts are in another currency than its
        price (a share listed abroad may stand for several, or for part of one). The one place it is worked out: every sheet reads this cell."""
        filed = str(self.h.currency or "")
        if not close or not self.years or (filed and filed != ("USD" if self.region == "US" else "INR")):
            return None
        shares = self.a("bs", "shares", C0 + len(self.years) - 1, True)
        got = X.Evaluator(self.book).ev(X.parse(shares), "Valuation") if shares else None
        return f"{close}*{shares}" if isinstance(got, (int, float)) and got > 0 else None

    def book_now(self, close: str | None, cap: str | None) -> float | None:
        """val248: whether the newest balance sheet's book value is the one the company page's P/B stands on (the page's book value a share is of its latest
        balance sheet, half a year after the last filed year for an Indian company): its book value a share, 0.0 where no price or market value is there to
        work one out, None where none is stored, where it is the filed year's own, or where the page's P/B is plainly of another book."""
        n, v = self.m.newest, self.m.valuation
        filed = str(self.h.currency or "")
        if not n.at or not (n.equity or 0) > 0 or n.at == (self.years[-1] if self.years else "") or (filed and filed != ("USD" if self.region == "US" else "INR")):
            return None
        ev = X.Evaluator(self.book)
        c, m = (ev.ev(X.parse(x), "Valuation") if x else None for x in (close, cap))
        if not all(isinstance(x, (int, float)) and x > 0 for x in (c, m)):
            return 0.0
        a_share = n.equity * c / m
        return a_share if v.pb is None or not v.pb.usable() or same_multiple(v.pb.value, c / a_share) else None

    def pb_rests_on(self, close: str | None, cap: str | None) -> str:
        """The book value a share today's P/B stands on and its date, in a sentence; sets `self.pb_of`, that date, where it is known."""
        n, now, c = self.m.newest, self.m.valuation.pb.value, self.m.valuation.close.price
        got = self.book_now(close, cap)
        if got:
            self.pb_of = n.at
            return f"P/B today: the price over the book value a share of the newest balance sheet, {self.px}{got:,.2f} at {n.at}."
        src = self.a("bs", "bvps", C0 + len(self.years) - 1, True) if self.years else None
        year = X.Evaluator(self.book).ev(X.parse(src), "Valuation") if src else None
        if c and isinstance(year, (int, float)) and year > 0 and same_multiple(now, c / year):
            self.pb_of = self.years[-1]
            return f"P/B today: the price over the book value a share of {self.years[-1]}, {self.px}{year:,.2f}."
        return (f"P/B today: the price over a book value of about {self.px}{c / now:,.2f} a share, the one on the company's page. " if c and now > 0 else "P/B today is the company page's own. ") + "The date of that balance sheet isn't stored here."

    def assumes_block(self, sh: X.Sheet, row: int, mult_at: dict) -> int:
        a = self.m.valuation.assumes
        last = 7
        metric = a.metric or ("pb" if self.book_based else "pe")
        word = {"pe": "P/E", "pb": "P/B"}.get(metric, metric)
        grow = "book value growth" if metric == "pb" else "profit growth"
        row = self.part(sh, row, "What today's price assumes: the deck's arithmetic", last)
        exits = list(a.exits.items())
        now_src = mult_at.get(metric, (None, None))[0]
        start = a.start.value if a.start is not None and a.start.usable() else None
        if not exits or not (now_src or start):
            self.para(sh, row, 1, last, (f"Today's {word} is nil, below nil or not stored, so there is no growth to work out from it." if exits else
                                         "No exit multiple is stored for the company: the peers' median needs three peers with figures, its own median 36 month ends."), S_NOTE)
            return row + 1
        self.para(sh, row, 1, last, f"The {grow} a year at which today's {word}, held for the years below and discounted, ends at the exit multiple. Dividends not counted. "
                                    "Arithmetic on today's price, not a forecast. Blue on yellow is yours to change.", S_NOTE)
        row += 1
        self.para(sh, row, 1, last, growth_means("multiple", book=metric == "pb"), S_NOTE)
        row += 1
        sh.set(row, 1, f"Today's {word}", S_LABEL)
        sh.set(row, 2, None if now_src else start, S_YOURS.but(fmt=TIMES), formula=_link_f(now_src) if now_src else None)
        self.input_rows.append((sh.name, row))
        now = X.ref(row, 2, True)
        row += 1
        sh.set(row, 1, "Years", S_LABEL)
        sh.set(row, 2, a.years or 10, S_YOURS.but(fmt="0"))
        years = X.ref(row, 2, True)
        row += 2
        sh.set(row, 1, "Discount rate down, exit multiple across", S_HEAD_L)
        for j, (k, _fv) in enumerate(exits):
            sh.set(row, 2 + j, {"own_median": f"Own {word} median", "family_median": f"Peers' {word} median", "family_low": "Peers' lower quarter",
                                "family_high": "Peers' upper quarter", "own_low": "Own low tenth", "own_high": "Own high tenth"}.get(k, "Exit"), S_HEAD)
        sh.heights[row] = 32
        row += 1
        sh.set(row, 1, "Exit multiple", S_LABEL)
        ex_cells = []
        for j, (k, fv) in enumerate(exits):
            src = mult_at.get(metric, (None, None))[1] if k == "own_median" else None
            sh.set(row, 2 + j, None if src else fv.value, S_YOURS.but(fmt=TIMES), formula=_link_f(src) if src else None)
            ex_cells.append(X.ref(row, 2 + j, True))
            if k == "family_median":
                self.source(sh.name, f"Peers' {word} median", fv.period.label, fv, "x")
        row += 1
        grid_at = []
        for rate in (a.discount_rates or [10.0, 12.0, 14.0]):
            sh.set(row, 1, rate / 100, S_YOURS.but(fmt="0.0%"))
            r_cell = X.ref(row, 1)
            for j, ex in enumerate(ex_cells):
                sh.set(row, 2 + j, None, X.Style(fmt=PCT, bold=True, align="right"),
                       formula=f'IF(AND(ISNUMBER({now}),ISNUMBER({ex}),ISNUMBER({r_cell}),ISNUMBER({years})),'
                               f'IF(AND({now}>0,{ex}>0,{years}>0),(({now}/{ex})*(1+{r_cell})^{years})^(1/{years})-1,"n.m."),"")')
                grid_at.append((row, 2 + j))
            row += 1
        self.grid_cells = grid_at
        row += 1
        sh.set(row, 1, f"The {grow} it delivered", S_HEAD_L)
        sh.set(row, 2, "A year", S_HEAD.but(align="right"))
        sh.set(row, 3, "Over", S_HEAD)
        sh.set(row, 4, None, S_HEAD)
        sh.merges.append(f"C{row}:D{row}")
        row += 1
        for yrs in (3, 5, 10):
            g = self.at_growth.get(("net_worth" if metric == "pb" else "profit", yrs))
            if not g:
                continue
            sh.set(row, 1, f"{yrs} years", S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=PCT, align="right"), formula=_state_f(g[0]))
            sh.set(row, 3, g[1], S_UNIT)
            sh.merges.append(f"C{row}:D{row}")
            row += 1
        fam = a.family_median
        if fam is not None and fam.usable():
            sh.set(row, 1, "Peers' median, five years", S_LABEL)
            sh.set(row, 2, fam.value / 100, X.Style(fmt=PCT))
            sh.set(row, 3, fam.period.label, S_UNIT)
            sh.merges.append(f"C{row}:D{row}")
            self.source(sh.name, "Peers' median profit growth, five years", fam.period.label, fam, "%")
            row += 1
        return row

    # ---------- cover and sources ----------
    def sources_sheet(self) -> None:
        """A row a line of a sheet: the periods it holds, the kind of source, the line as filed, the day it was read (rel217: it was a row a cell)."""
        if not self.sources:
            return
        sh = self.book.sheet("Sources", "7F7F7F")
        last = 7
        self.band(sh, f"{self.h.name} ({self.h.symbol}): where each figure comes from",
                  "A row for each line this workbook prints as stored. Every other cell is a formula over these.", last)
        for c, w in zip(range(1, last + 1), (18, 40, 27, 9, 44, 48 if any(s[6] or s[8] for s in self.sources) else 9, 13)):
            sh.width(c, w)
        noted, filed = any(s[8] and not s[6] for s in self.sources), any(s[6] for s in self.sources)
        sixth = ("As filed, or a note" if filed else "Note") if noted else "As filed" if filed else None
        for i, t in enumerate(["Sheet", "Line", "Periods", "Figures", "Source", sixth, "Read on"]):
            sh.set(4, 1 + i, t, S_HEAD if i in (3, 6) else S_HEAD_L)
        sh.heights[4] = 20
        sh.freeze, sh.repeat = (4, 0), (1, 4)
        groups: dict[tuple, list] = {}
        for s in self.sources:
            groups.setdefault((s[0], s[1]), []).append(s)
        row, before = FIRST, None
        for (sheet, line), xs in groups.items():
            uniq = lambda i, xs=xs: list(dict.fromkeys(x[i] for x in xs if x[i]))  # noqa: E731
            per = uniq(2)
            per = sorted(per, key=_when) if all(map(_when, per)) else per
            days = [x[7] for x in xs if x[7]]
            new = sheet != before
            top = {"border": "top"} if new and before is not None else {}
            said = uniq(5)
            if AT_A_CLOSE in said and any(w.endswith("statements as filed") for w in said):          # a peer's line: its year and its multiples together
                said = ["the company's statements as filed and the exchange's close"] + [w for w in said if w != AT_A_CLOSE and not w.endswith("statements as filed")]
            words = "; ".join(said[:2])
            refs = "; ".join(uniq(6)[:2]) or ("" if not uniq(8) else uniq(8)[0])
            for c, (t, st) in enumerate(((sheet if new else None, S_LABEL_B), (line, S_LABEL), (per[0] if len(per) == 1 else f"{per[0]} to {per[-1]}" if per else None, S_LABEL),
                                         (len(xs), X.Style(fmt="0", align="center", color=MUTED)), (words, S_NOTE.but(valign="center", size=10)),
                                         (refs, S_NOTE.but(valign="center", size=10)), (days[-1] if days else None, S_UNIT)), 1):
                sh.set(row, c, public_text(t) if isinstance(t, str) else t, st.but(wrap=c in (3, 5, 6), **top))
            self.tall(sh, row, per[0] if len(per) == 1 else "", 25)
            self.tall(sh, row, words, 46, 10)
            self.tall(sh, row, refs, 30 if "://" in refs else 48, 10)       # an address breaks only at its slashes
            before = sheet
            row += 1

    def cover_sheet(self) -> None:
        """Written last (it names the sheets there are), placed first."""
        h, m, last = self.h, self.m, 4
        made = [s.name for s in self.book.sheets]
        sh = self.book.sheet("Cover", NAVY)
        self.book.sheets.insert(0, self.book.sheets.pop())
        sh.grid = False
        for c, w in zip(range(1, last + 1), (30, 18, 20, 62)):
            sh.width(c, w)
        self.band(sh, f"{h.name} ({h.symbol})", "Its model in Excel, from StratLab's stored filings: the figures its deck is drawn from.", last)
        sh.heights[1] = 34
        row = self.part(sh, 4, "The company", last)
        fam = L_SEC.family_word(h.family, h.region) if h.family else ""
        n_q, each = len(m.quarterly.quarters[-QUARTERS_MAX:]), half_years.word(m.quarterly.months) + "s"
        facts = [("Market", "United States" if self.region == "US" else (f"{h.exchange}, " if h.exchange else "") + "India"),
                 ("Industry", fam[:1].upper() + fam[1:] if fam else "Not placed in one yet"),
                 ("Statements", f"{(h.basis or 'consolidated').capitalize()}, {self.unit}; a share's figures in {self.filed_px}" + (f"; its price and market value in {self.px}" if self.filed_px != self.px else "") + (f". {h.basis_note}" if h.basis_note else "")),
                 (f"Years and {each}", (f"{len(self.years)} year-ends, {self.years[0]} to {self.years[-1]}" if len(self.years) > 1 else f"One year-end, {self.years[0]}" if self.years else "No yearly figures are stored yet")
                  + (f"; {n_q} {each}" if n_q else "")),
                 ("Prices as of", _day(h.prices_as_of)), ("Figures as of", _day(h.figures_as_of)), ("Latest filing read", _day(h.latest_filing_at)), ("Made on", _day(h.built_at))]
        for k, v in facts:
            if v:
                sh.set(row, 1, k, S_LABEL_B.but(valign="top"))
                self.para(sh, row, 2, last, v, S_TEXT.but(valign="top"))
                row += 1
        if not self.years:
            self.para(sh, row, 1, last, "The company's yearly statements are not stored yet, so the sheets over them are left out. The basic DCF sheet is here: type its yearly sales, "
                                        "its market value and its price in the yellow cells and it works itself out.", X.Style(color="1B1F24", fill="FFF9E8", wrap=True))
            row += 1
        row = self.key_figures(sh, row + 1, last)
        row = self.part(sh, row + 1, "The sheets", last)
        what = {"Annual P&L": "Profit and loss a year, as filed.", "Balance sheet": "What it owns and owes at each year's end.",
                "Cash flow": "Cash from operations, investing and financing; capital spending and free cash flow.",
                "Quarters": "The stored quarters, with the change on the year.", "Half-years": "The stored half-years, with the change on the year.", "Ratios": "Every ratio as a live formula, and growth over 3, 5 and 10 years.",
                "Industry measures": "The measures its industry is read by, with every stored period.",
                "Valuation": "Today's price and multiples beside their history" + ("; what today's price assumes." if self.assumes else "."),
                D.BASIC: "Value it yourself on one page: " + ("book value" if self.book_based else "cash flow") + " for ten years and after. " + ("Filled in, opening on today's price." if self.years else "It waits for the figures you type."),
                D.FULL: "The same built from its parts, a year at a time: " + ("return on equity, growth and the cost of equity." if self.book_based
                                                                              else "growth, margin, tax, capital spending, working capital and the discount rate."),
                **V.what(self.models),
                D.WORK: "How the DCF sheets find the growth today's price needs, and the charts' own figures. Nothing to change.", "Sources": "Where each figure comes from and when it was read."}
        for name in made:
            sh.set(row, 1, name, S_LINK.but(valign="top"))
            sh.links.append((f"A{row}", f"{X.quoted(name)}!A1", f"Go to {name}"))
            self.para(sh, row, 2, last, what.get(name, ""), S_TEXT.but(valign="top"))
            row += 1
        if self.models.kinds:
            row = self.part(sh, row + 1, "Which models suit this company", last)
            for k, t in self.models.kinds:
                sh.set(row, 1, k, S_LABEL_B.but(valign="top"))
                self.para(sh, row, 2, last, t, S_TEXT.but(valign="top"))
                row += 1
        row = self.part(sh, row + 1, "How to read it", last)
        for k, v, st in (("Blue on yellow", "Yours to change (the model sheets" + (" and Valuation" if self.assumes else "") + "). Everything else follows.", X.Style(bold=True, color=INPUT_BLUE, fill=INPUT_FILL)),
                         ("Black", "Filed figures and formulas over them.", S_LABEL_B), ("Red", "A figure below nil.", S_LABEL_B.but(color="C00000")),
                         ("Grey cell", "Not in the stored filings for that year, or does not apply. Never a nil.", S_LABEL_B.but(fill=MISSING_FILL)),
                         ("n.m.", "Not meaningful: a ratio over a nil or negative figure or one too small to measure by (a profit above the sales, a loss of more than twice them), or growth from a loss or a tiny first year.", S_LABEL_B)):
            sh.set(row, 1, k, st)
            self.para(sh, row, 2, last, v, S_TEXT)
            row += 1
        gaps = [*self.left_out, *self.model_gaps()]
        if gaps:
            row = self.part(sh, row + 1, "Not in the stored filings yet", last)
            for t in gaps[:GAPS_MOST]:
                self.para(sh, row, 1, last, t, S_NOTE)
                row += 1
            if len(gaps) > GAPS_MOST:
                self.para(sh, row, 1, last, f"And {len(gaps) - GAPS_MOST} more: the deck's method page lists them.", S_NOTE)
                row += 1
        self.para(sh, row + 1, 1, last, DISCLAIMER + " The model sheets are arithmetic on inputs you can change: not a forecast.", S_NOTE)

    def key_figures(self, sh: X.Sheet, row: int, last: int) -> int:
        """The latest year at a glance, each a link to its cell."""
        ev = X.Evaluator(self.book)
        c = C0 + len(self.years) - 1
        y = self.years[-1] if self.years else ""
        items = [("Last close", self.market.get("close"), PRICE, f"{self.px}, {_day(self.m.valuation.close.date)}"), ("Market value", self.market.get("cap"), MONEY, self.cap_unit),
                 ("P/E", self.market.get("pe"), TIMES, ""), ("P/B", self.market.get("pb"), TIMES, f"book value of {self.pb_of}" if self.pb_of else "")]
        if self.years:
            items += [("Revenue" if self.lender else "Sales", self.a("pl", "sales", c), MONEY, f"{self.unit}, {y}"), ("Net profit", self.a("pl", "profit", c), MONEY, f"{self.unit}, {y}"),
                      ("EBITDA margin", self.a("rt", "ebitda_margin", c), PCT, y), ("Return on equity", self.a("rt", "roe", c), PCT, y),
                      ("Free cash flow", self.a("cf", "fcf", c), MONEY, f"{self.unit}, {y}")]
        for yrs in (3, 5):
            g = self.at_growth.get(("sales", yrs))
            if g:
                items.append((f"{'Revenue' if self.lender else 'Sales'} growth a year, {yrs} years", g[0], PCT, g[1]))
        items = [x for x in items if x[1] and isinstance(ev.ev(X.parse(x[1]), sh.name), (int, float))]
        if not items:
            return row
        row = self.part(sh, row, "At a glance", last)
        for label, src, fmt, words in items:
            sh.set(row, 1, label, S_LABEL_B)
            sh.set(row, 2, None, X.Style(fmt=fmt, align="right", bold=True), formula=_link_f(src))
            sh.set(row, 3, words or None, S_UNIT.but(align="left", indent=1))
            sh.merges.append(f"C{row}:D{row}")
            row += 1
        return row

    def model_gaps(self) -> list[str]:
        from .sections import closing
        out = []
        for g in self.m.data_gaps:
            if g.section in closing.OWN_TABLES or (g.section == "assumes" and not self.assumes):          # the industry's measures: each with why on its own sheet
                continue
            t = closing._plain(public_text(g.what))       # the deck's method page's words for a gap (no figure, none of the banned words)
            if not t or any(w in t for w in OUR_WORDS):
                continue
            t = closing._cut(t, 160)
            why = closing.GAP_WORDS.get(g.why, "")
            line = t[:1].upper() + t[1:] + ("" if not why or why.lower() in t.lower() else f": {why}") + "."
            if line not in out:
                out.append(line)
        return out

    def build(self) -> X.Book:
        if self.years:
            self.pl_sheet()
            self.bs_sheet()
            self.cf_sheet()
        self.quarters_sheet()
        if self.years:
            self.ratios_sheet()
        for name in [s.name for s in self.book.sheets]:       # a statement with no stored line at all (rel217): said on the cover, never an empty sheet
            sh = self.book.get(name)
            if not any(r > 4 and (c.formula or isinstance(c.value, (int, float))) for (r, _c), c in sh.cells.items()):
                self.book.sheets.remove(sh)
                self.left_out.append(f"{name}: none of its lines is stored for the company yet.")
        self.measures_sheet()
        self.valuation_sheet()
        self.dcf = D.Sheets(self)
        self.dcf.build()
        self.models = V.Models(self.dcf)
        self.models.build()
        self.sources_sheet()
        self.cover_sheet()
        self.widen()
        return self.book

    def widen(self) -> None:
        """Every column as wide as the longest figure in it, so none prints as #####, a table's year columns all one width; a line of room is left
        for the bigger figures a reader's own inputs give on the DCF sheets."""
        ev = X.Evaluator(self.book)
        for sh in self.book.sheets:
            need: dict[int, float] = {}
            merged = {tuple(_cell(x) for x in m.split(":")) for m in sh.merges}
            inside = {(r, c) for (a, b) in merged for r in range(a[0], b[0] + 1) for c in range(a[1], b[1] + 1)}
            for (r, c), cell in sh.cells.items():
                if (r, c) in inside:
                    continue
                v = ev.cell(sh.name, r, c) if cell.formula is not None else cell.value
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    need[c] = max(need.get(c, 0), figure_width(v, cell.style))
            room = 1.5 if sh.name in V.ORDER and sh.name not in (V.INPUTS, D.WORK) else 0
            for c, w in need.items():
                sh.widths[c] = max(sh.widths.get(c, 9), round(w + room, 1))
            for c1, c2 in self.same.get(sh.name, []):
                w = max(sh.widths.get(c, 9) for c in range(c1, c2 + 1))
                for c in range(c1, c2 + 1):
                    sh.widths[c] = w


def same_multiple(shown: float, worked: float) -> bool:
    """Whether a multiple printed to one decimal is the one worked out: its rounding, and a fiftieth for a rounded share count or market value."""
    return abs(shown - worked) <= 0.05 + 0.02 * abs(worked)


def figure_width(v: float, style: X.Style) -> float:
    """The column width a figure needs to print whole (Excel's unit is a digit's width; a bold one is a little wider; the cell's own margins)."""
    return len(X.shown(v, style.fmt)) * (1.08 if style.bold else 1.0) * (style.size or 11) / 11 + 1.4


def _cell(at: str) -> tuple[int, int]:
    m = X._CELL.fullmatch(at)
    return int(m.group(2)), X.col_index(m.group(1))


def _span(ys: list[str], among: list[str]) -> str:
    """Year labels said short: "Mar 2017 to Mar 2026" when they run on, else each."""
    i = [among.index(y) for y in ys]
    return f"{ys[0]} to {ys[-1]}" if len(ys) > 2 and i == list(range(i[0], i[0] + len(i))) else ", ".join(ys)


# ---------- formula pieces ----------
def _state_f(src: str) -> str:
    """Another cell's answer as it is: its number, or its "n.m."; blank when it is blank."""
    return f'IF(ISNUMBER({src}),{src},IF({src}="n.m.","n.m.",""))'


def _sum_if_all(refs: list[str | None]) -> str | None:
    if any(r is None for r in refs):
        return None
    bare = [r.lstrip("-") for r in refs]
    return f'IF(AND({",".join(f"ISNUMBER({b})" for b in bare)}),{"+".join(refs).replace("+-", "-")},"")'


# ov r37 (Nimbus Projects: ₹53 cr of profit on ₹2 cr of sales, "n.m.", under a note that spoke of nil sales only): the rule of the margins, whole
NO_MARGIN = "where sales are nil or below, the profit is above the sales or a loss is more than twice the sales."


def _div_f(a: str | None, b: str | None, low: float | None = None, high: float | None = None) -> str | None:
    """a over b: blank where either is not stated, n.m. where b is nil or negative (model/ratios._div), or where the answer in percent is
    past `low` or `high`: the deck's own limits (model/ratios: MARGIN_MAX, LOSS_MAX, TIMES_PROFIT), so the two never print two answers."""
    if a is None or b is None:
        return None
    past = "".join(f",{a}{op}{lim / 100:g}*{b}" for op, lim in (("<", low), (">", high)) if lim is not None)
    nm = f"OR({b}<=0{past})" if past else f"{b}<=0"
    return f'IF(OR(NOT(ISNUMBER({a})),NOT(ISNUMBER({b}))),"",IF({nm},"n.m.",{a}/{b}))'


def _fcf_e(fcf: str | None, cfo: str | None, capex: str | None) -> str | None:
    if fcf and cfo and capex:
        return f'IF(ISNUMBER({fcf}),{fcf},IF(AND(ISNUMBER({cfo}),ISNUMBER({capex})),{cfo}-{capex},""))'
    if fcf:
        return fcf
    if cfo and capex:
        return f'IF(AND(ISNUMBER({cfo}),ISNUMBER({capex})),{cfo}-{capex},"")'
    return None


def _yoy_f(now: str | None, before: str | None) -> str | None:
    """The change on a period before: blank where either is not stated, n.m. from a loss or nil base, or beyond ±1,000%
    (model/ratios.no_change)."""
    if now is None or before is None:
        return None
    from ... import stock_pages
    most = f"{stock_pages.NOT_MEANINGFUL / 100:g}"
    return f'IF(OR(NOT(ISNUMBER({now})),NOT(ISNUMBER({before}))),"",IF({before}<=0,"n.m.",IF(ABS({now}/{before}-1)>{most},"n.m.",{now}/{before}-1)))'


def _own_f(owners: str | None, profit: str | None) -> str | None:
    """rel225: the shareholders' part of a group's net profit where the year has it, else the net profit (model/ratios.compute's roe)."""
    return f"IF(ISNUMBER({owners}),{owners},{profit})" if owners and profit else profit


def _roe_f(profit: str | None, nw: str | None, nw_before: str | None) -> str | None:
    """Net profit over the average of the year's and the year before's net worth (model/ratios.compute's roe)."""
    if profit is None or nw is None:
        return None
    if nw_before is None:
        return f'IF(OR(NOT(ISNUMBER({profit})),NOT(ISNUMBER({nw}))),"",IF({nw}<=0,"n.m.",{profit}/{nw}))'
    return (f'IF(NOT(ISNUMBER({profit})),"",IF(AND(NOT(ISNUMBER({nw})),NOT(ISNUMBER({nw_before}))),"",'
            f'IF(OR(AND(ISNUMBER({nw}),{nw}<=0),AND(ISNUMBER({nw_before}),{nw_before}<=0)),"n.m.",{profit}/AVERAGE({nw},{nw_before}))))')


def _cover_f(pbt: str | None, interest: str | None) -> str | None:
    if pbt is None or interest is None:
        return None
    return (f'IF(OR(NOT(ISNUMBER({pbt})),NOT(ISNUMBER({interest}))),"",IF({interest}=0,"n.a.",({pbt}+{interest})/{interest}))')


def _link_f(src: str | None) -> str | None:
    if src is None:
        return None
    return f'IF(ISNUMBER({src}),{src},"")'


def _cagr_f(new: str | None, old: str | None, years: int, sales_old: str | None = None) -> str | None:
    """Compound growth a year from `old` to `new` with the company model's rules: blank where an end is not stated; n.m. from a loss or
    nil at either end, or from a tiny base (deepdive.tiny_base: twenty times or more at 100% a year or faster, and for a profit a base under
    3% of that year's sales)."""
    if new is None or old is None:
        return None
    rate = f"({new}/{old})^(1/{years})-1"
    tiny = f"AND({new}/{old}>=20,{rate}>=1)"
    if sales_old:
        tiny = f"AND({tiny},ISNUMBER({sales_old}),{sales_old}<>0,{old}/{sales_old}<0.03)"
    return (f'IF(OR(NOT(ISNUMBER({new})),NOT(ISNUMBER({old}))),"",IF(OR({new}<=0,{old}<=0),"n.m.",IF({tiny},"n.m.",{rate})))')


def _months_back(end: str | None, months: int) -> str | None:
    from ..model.ratios import _months_back as mb
    return mb(end, months) if end else None


def _month(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso or "")[:10])
    except ValueError:
        return ""
    return d.strftime("%b %Y")


def _unit_fmt(unit: str) -> str:
    if unit in ("%", "% chg"):
        return PCT2
    if unit == "x":
        return TIMES
    if unit in ("days", "count", "units"):
        return "#,##0;[Red]-#,##0"
    return NUM2


def _kpi_fv(k, label: str):
    if k is None:
        return None
    for fv in list(k.values) + list(k.history):
        if fv.period.label == label:
            return fv
    return None


def build(model: CompanyModel, audience: str = "", usd_inr: float | None = None, usd_at: str | None = None,
          env: dict | None = None) -> X.Book:
    """The company's workbook (see the module's note); `audience` as the deck's ("admin" | "owner" | "pro" | "basic" | ""): the
    valuation arithmetic is in it only where assumes.allowed(audience)."""
    return _Builder(model, audience, usd_inr, usd_at, env).build()


def to_bytes(model: CompanyModel, audience: str = "", usd_inr: float | None = None, usd_at: str | None = None, env: dict | None = None) -> bytes:
    return build(model, audience, usd_inr, usd_at, env).to_bytes()
