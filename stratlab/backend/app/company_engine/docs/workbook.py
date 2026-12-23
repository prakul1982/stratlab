"""feat207xls: a company's model as an Excel workbook (GET /research/deep/{symbol}/workbook), built from the same CompanyModel its deck
is drawn from (serve.v2_workbook picks the version the deck serves), so a figure in the workbook is the figure on the deck's page.

Sheets:
- Cover: the company, its basis and unit, the dates its prices and figures are as of, what each sheet holds, how to read the workbook, what
  the stored filings do not hold (the model's data gaps) and the deck's own disclaimer.
- Annual P&L, Balance sheet, Cash flow: the statement lines a year (up to YEARS_MAX year-ends: ten years of change, so a ten-year growth
  rate works out in the sheet), each figure as stored with its source on the Sources sheet. A total that the stored lines add up to is a
  formula over them ("worked out"); a lender's liabilities are not added up (its deposits are not among the stored lines).
- Quarters: the stored quarters, with the net margin and the change on the same quarter a year before as formulas.
- Ratios: every ratio as a live formula over the statement cells (EBITDA margin is the P&L's EBITDA cell over its sales cell), with the
  company model's rules (model/ratios.py): blank where an input is not stated, "n.m." on a nil or negative denominator, a lender's EBITDA,
  debt and cash-conversion ratios left out (K7); the growth rates compounded over 3, 5 and 10 years with the model's tiny-base rule; the
  ratios the source states (ROCE and the working-capital days) as stated. A test works every formula out and checks it against the
  model's own figure.
- Industry measures: the lens family's own measures as the deck's page 4 chooses them (docs/sections/lens.measures): the latest value, its
  period, the family median, or why there is none; and every stored period of each.
- DCF (R211, in every copy): the cash-flow arithmetic below on a sheet of its own, the filed figures filled in; for a reader outside the
  deck's page-13 audience its assumptions are blank cells to fill, the company's own five-year average beside them.
- Valuation: the market today (the last close, the market value, today's multiples beside their month-end history: the deck's page 12) and,
  for the readers the deck's page 13 is drawn for (COMPANY_ASSUMES_AUDIENCE, assumes.allowed), the arithmetic of what the price assumes:
  the deck's grid as formulas (the growth a year over ten years today's multiple needs at each discount rate and exit multiple), and a
  cash-flow arithmetic (for a lender or an insurer, one on book value and the return on equity) whose inputs are blue cells on a yellow
  fill: the growth, the margin, the discount rate and the terminal growth. Its outputs are formulas, the value a share at those inputs and
  the growth today's market value needs at them (found by halving, 40 steps laid out on the sheet). Every input starts at a stated figure:
  the company's own five-year growth and margin as filed, the deck's middle discount rate, and the central bank's inflation target for the
  terminal growth (no growth above inflation after year ten). Labelled "arithmetic on your inputs, not a forecast".
- Sources: every stored figure the workbook prints, with its sheet, line, period, the kind of source, its reference and its as-of date.

What is missing is a blank cell on a grey fill with a note saying why, never a zero. Facts only: no figure is called good or bad and no word
says to buy or sell. Provider names never appear (branding.public_text). Nothing here reads a store or a source: the model only."""
from __future__ import annotations

import re
from datetime import date

from ... import xlsx_book as X
from ...branding import HIDDEN_LINKS, public_text
from ..contracts import CompanyModel
from ..model import ratios as RT
from . import refs as R
from .sections import assumes as A_SEC
from .sections import lens as L_SEC
from .sections.base import DISCLAIMER, Ctx

YEARS_MAX = 11                     # ten years of change and the year before the first (the model keeps eleven: figures/long.YEARS_KEPT)
QUARTERS_MAX = 13
GAPS_MOST = 12                     # the data gaps the cover lists
STEPS = 40                         # halvings in the search for the growth today's market value needs (from a 150-point range: 1e-12)
SEARCH = (-0.5, 1.0)               # the growth searched over: -50% to 100% a year
DCF_YEARS = 10
DISCOUNT_START = 0.12              # the deck's middle discount rate (model/valuation.DISCOUNT_RATES)
TERMINAL = {"IN": (0.04, "4%, the consumer-price inflation the Reserve Bank of India's policy aims for: no growth above inflation after "
                         "year ten"),
            "US": (0.02, "2%, the inflation the Federal Reserve's policy aims for: no growth above inflation after year ten")}
BOOK_FAMILIES = ("banks", "nbfc", "insurance", "life_insurance", "mortgage_insurance")
# a band's basis ends with where its closes came from (model/valuation.band): the feeds are not named in print, so that part is left out
BAND_SOURCES = re.compile(r"\s*\((?:kept month-end closes|the month ends of the stored daily closes).*\)\s*$")

# colours (RGB) and styles
NAVY, INK, MUTED, RED_ = "1F3A5F", "1B1F24", "5F6B7A", "C00000"
HEAD_FILL, INPUT_FILL, MISSING_FILL, OUT_FILL, SECTION_FILL = "E8EEF5", "FFF2CC", "EDEDED", "E2F0D9", "F4F6F9"
INPUT_BLUE = "0000FF"
MONEY = "#,##0;[Red]-#,##0"
PRICE = "#,##0.00;[Red]-#,##0.00"
PCT = "0.0%;[Red]-0.0%"
PCT2 = "0.00%;[Red]-0.00%"
TIMES = '0.00"x";[Red]-0.00"x"'
DAYS = "0;[Red]-0"
NUM2 = "#,##0.00;[Red]-#,##0.00"
FACTOR = "0.0000"

S_TITLE = X.Style(bold=True, size=15, color=NAVY)
S_SUB = X.Style(color=MUTED, italic=True)
S_HEAD = X.Style(bold=True, color=NAVY, fill=HEAD_FILL, border="bottom", align="center", valign="center", wrap=True)
S_HEAD_L = S_HEAD.but(align="left")
S_SECTION = X.Style(bold=True, color=NAVY, fill=SECTION_FILL)
S_LABEL = X.Style(color=INK)
S_LABEL_B = X.Style(bold=True, color=INK)
S_WORKED = X.Style(color=INK, italic=True)
S_UNIT = X.Style(color=MUTED, align="center")
S_NOTE = X.Style(color=MUTED, wrap=True, valign="top")
S_TEXT = X.Style(color=INK, wrap=True)
S_MISSING = X.Style(fill=MISSING_FILL)
S_STATE = X.Style(color=MUTED, italic=True, align="right")
S_INPUT = X.Style(color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom")
S_OUT = X.Style(bold=True, fill=OUT_FILL, border="top")

KIND_FMT = {"amt": MONEY, "pct": PCT, "chg": PCT, "x": TIMES, "price": PRICE, "whole": DAYS, "num": NUM2, "count": "#,##0"}
SOURCE_WORDS = {
    "company:long": "the company's annual statements as filed, kept from its fundamentals page",
    "screener:kept": "the company's statements as filed, kept from its fundamentals page",
    "page": "the company's stored fundamentals page",
    "ratios": "worked out once by StratLab's company model from the statements",
    "valuation": "worked out from the stored month-end closes and the statements",
    "peers": "the median of the company's peers' stored figures",
    "sector_metrics": "the company's filed sector disclosures (results and regulatory filings)",
    "document_read": "read from the company's own documents (its results, presentation or call)",
    "deepdive": "read from the company's own documents for the deep dive",
    "presentation": "the company's investor presentation",
    "business": "the company's monthly business update as filed",
    "kpi_collect": "collected from the company's investor presentations",
}


def source_words(kind: str) -> str:
    return SOURCE_WORDS.get(kind, kind.replace("_", " ").replace(":", ", ") if kind else "")


def _public_ref(ref: str) -> str:
    """A source's reference as printed: never a provider's own address (branding.HIDDEN_LINKS), never a provider's name."""
    t = str(ref or "")
    if any(h in t.lower() for h in HIDDEN_LINKS):
        return ""
    return public_text(t)


def _day(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso or "")[:10])
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------- the statement lines ----------
PL = (("sales", "Sales", "Revenue", "amt"), ("expenses", "Expenses", "Expenses", "amt"),
      ("ebitda", "Operating profit (EBITDA)", None, "amt"), ("opm", "Operating margin, as stated", None, "pct"),
      ("other_income", "Other income", "Other income", "amt"), ("interest", "Interest", "Interest", "amt"),
      ("dep", "Depreciation", "Depreciation", "amt"), ("pbt", "Profit before tax", "Profit before tax", "amt"),
      ("tax_pct", "Tax rate, as stated", "Tax rate, as stated", "pct"), ("profit", "Net profit", "Net profit", "amt"),
      ("eps", "Earnings a share (EPS)", "Earnings a share (EPS)", "price"),
      ("dividend_payout", "Dividend payout, as stated", "Dividend payout, as stated", "pct"))
BS_LIAB = (("equity_capital", "Equity capital"), ("reserves", "Reserves"), ("net_worth", "Net worth (equity capital and reserves)"),
           ("borrowings", "Borrowings"), ("other_liabilities", "Other liabilities"))
BS_ASSETS = (("fixed_assets", "Fixed assets"), ("cwip", "Capital work in progress"), ("investments", "Investments"),
             ("other_assets", "Other assets"))
CF = (("cfo", "Cash from operations"), ("cfi", "Cash from investing"), ("cff", "Cash from financing"))
STATED = (("roce", "Return on capital employed (ROCE), as stated", "pct"), ("receivable_days", "Receivable days, as stated", "whole"),
          ("inventory_days", "Inventory days, as stated", "whole"), ("payable_days", "Payable days, as stated", "whole"),
          ("ccc", "Cash conversion cycle, as stated", "whole"), ("wc_days", "Working capital days, as stated", "whole"))
QUARTER_ROWS = (("sales", "Sales", "Revenue", "amt"), ("profit", "Net profit", "Net profit", "amt"), ("opm", "Operating margin, as stated", None, "pct"),
                ("other_income", "Other income", "Other income", "amt"), ("exceptional", "Exceptional items", "Exceptional items", "amt"),
                ("eps", "Earnings a share (EPS)", "Earnings a share (EPS)", "price"))

FIRST = 5                          # the first data row of a table sheet (title, subtitle, a blank row, the header row)
LABEL, UNIT, C0 = 1, 2, 3          # the label column, the unit column and the first period column


class _Builder:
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
        self.at: dict[tuple[str, str], tuple[str, int]] = {}         # (sheet key, line) -> (sheet name, row)
        self.sources: list[list] = []
        self.missing: list[str] = []
        self.grid_cells: list[tuple[int, int]] = []           # the deck's grid on the Valuation sheet (row, col), for the tests
        self.value_cell: str | None = None                    # the value a share at the inputs
        self.search_cell: str | None = None                   # the growth today's market value needs
        self.input_rows: list[tuple[str, int]] = []           # (sheet, row) of each input (the input in column B, its note in D)
        self.blank_words: dict[tuple[str, int], str] = {}     # an input row's own words when it starts blank
        self.market: dict[str, str] = {}                      # the Valuation sheet's market cells the DCF sheet reads, by name

    # ---------- helpers ----------
    def a(self, key: str, line: str, col: int, fixed: bool = False) -> str | None:
        """A cell of another sheet as a formula names it: 'Annual P&L'!C5."""
        got = self.at.get((key, line))
        if got is None:
            return None
        return f"{X.quoted(got[0])}!{X.ref(got[1], col, fixed)}"

    def title(self, sh: X.Sheet, text: str, sub: str, last_col: int) -> None:
        sh.set(1, 1, public_text(text), S_TITLE)
        sh.heights[1] = 22
        sh.set(2, 1, public_text(sub), S_SUB)

    def header(self, sh: X.Sheet, row: int, heads: list[str], first: str = "Line", unit: str = "Unit", notes: bool = True) -> None:
        sh.set(row, LABEL, first, S_HEAD_L)
        sh.set(row, UNIT, unit, S_HEAD)
        for i, h in enumerate(heads):
            sh.set(row, C0 + i, h, S_HEAD)
        if notes:
            sh.set(row, C0 + len(heads), "Notes", S_HEAD_L)
        sh.heights[row] = 30

    def table_widths(self, sh: X.Sheet, n: int, label_w: float = 44) -> None:
        sh.width(LABEL, label_w)
        sh.width(UNIT, 11)
        for i in range(n):
            sh.width(C0 + i, 12.5)
        sh.width(C0 + n, 70)

    def note(self, sh: X.Sheet, row: int, col: int, parts: list[str], to: int | None = None, style: X.Style = S_NOTE) -> None:
        """Words in a cell (merged across to column `to` when given), the row made tall enough for them to wrap into (Excel does not
        size a row to its wrapped text when it opens a file)."""
        t = " ".join(p for p in parts if p)
        if not t:
            return
        sh.set(row, col, public_text(t), style)
        if to and to > col:
            sh.merges.append(f"{X.col_name(col)}{row}:{X.col_name(to)}{row}")
        fit(sh, row, t, sum(sh.widths.get(c, 9) for c in range(col, (to or col) + 1)))

    def source(self, sheet: str, line: str, period: str, fv, kind: str) -> None:
        s = getattr(fv, "source", None)
        self.sources.append([sheet, line, period, fv.value if fv is not None else None, kind, source_words(s.kind if s else ""),
                             _public_ref(s.ref if s else ""), _day(s.as_of if s else None), public_text(fv.note or "") if fv is not None else ""])

    def put_figure(self, sh: X.Sheet, sheet_key: str, row: int, col: int, fv, kind: str, label: str, period: str,
                   scale: float = 1.0) -> str | None:
        """A stored figure in its cell (a percentage as Excel holds one: 12.5 as 0.125), its source kept; None when it is not a plain
        value: the cell is left blank on the grey fill and the reason returned for the row's note."""
        fmt = KIND_FMT.get(kind, NUM2)
        if fv is not None and fv.usable():
            sh.set(row, col, fv.value / scale, X.Style(fmt=fmt))
            self.source(sh.name, label, period, fv, fv.unit or kind)
            return None
        sh.set(row, col, None, S_MISSING)
        if fv is None:
            return "not stored"
        if fv.state == "n.a.":
            return "does not apply"
        if fv.value is not None:
            return f"held by a check ({public_text(fv.note or (fv.flags[0] if fv.flags else fv.state))})"
        if fv.state == "not_meaningful":
            return "not meaningful"
        return "not in the stored filings"

    def missing_note(self, why: dict[str, list[str]]) -> str:
        out = []
        for reason, periods in why.items():
            if periods:
                out.append(f"Blank in {', '.join(periods)}: {reason}.")
        return " ".join(out)

    # ---------- the annual sheets ----------
    def lines_block(self, sh: X.Sheet, key: str, row: int, lines: list[tuple[str, str, str]]) -> int:
        st = self.m.statements
        for line, label, kind in lines:
            fvs = st.lines.get(line) or []
            vals = [fvs[self.off + i] if self.off + i < len(fvs) else None for i in range(len(self.years))]
            if vals and all(v is not None and v.state == "n.a." for v in vals):
                continue                                   # a line that does not apply to the company (a lender's EBITDA): left out
            sh.set(row, LABEL, label, S_LABEL)
            unit = (fvs[-1].unit if fvs and fvs[-1].unit else "") if kind == "num" else {"amt": self.unit, "pct": "%", "price": self.px,
                                                                                          "whole": "days", "x": "x"}.get(kind, "")
            sh.set(row, UNIT, unit, S_UNIT)
            why: dict[str, list[str]] = {}
            for i, y in enumerate(self.years):
                r = self.put_figure(sh, key, row, C0 + i, vals[i], kind, label, y, 100.0 if kind == "pct" else 1.0)
                if r:
                    why.setdefault(r, []).append(y)
            extra = []
            if line == "capex" and st.capex_reported:
                est = [y for i, y in enumerate(self.years) if self.off + i < len(st.capex_reported) and not st.capex_reported[self.off + i]
                       and vals[i] is not None and vals[i].usable()]
                if est:
                    extra.append(("Estimated from the balance sheet (the change in fixed assets and work in progress, with depreciation "
                                  f"added back), not reported in the cash flow: {', '.join(est)}."))
            for rs in st.restated:
                if rs.line == line and rs.year in self.years:
                    extra.append(f"Restated by the company for {rs.year}: first filed {rs.before:,.0f}, now {rs.now:,.0f}."
                                 if rs.before is not None and rs.now is not None else f"Restated by the company for {rs.year}.")
            self.note(sh, row, self.notes_col, [self.missing_note(why), *extra])
            if why:
                self.missing.append(f"{sh.name}: {label}")
            self.at[(key, line)] = (sh.name, row)
            row += 1
        return row

    def worked_row(self, sh: X.Sheet, key: str, row: int, line: str, label: str, unit: str, fmt: str, make, note: str) -> int:
        """A row of formulas, one a year: make(col) -> the formula (None leaves the cell empty)."""
        sh.set(row, LABEL, label, S_WORKED)
        sh.set(row, UNIT, unit, S_UNIT)
        for i, _y in enumerate(self.years):
            f = make(C0 + i)
            if f is not None:
                sh.set(row, C0 + i, None, X.Style(fmt=fmt, align="right"), formula=f)
        self.note(sh, row, self.notes_col, [note])
        self.at[(key, line)] = (sh.name, row)
        return row + 1

    def annual_sheet(self, name: str, key: str, title: str, lines, tab: str) -> X.Sheet:
        sh = self.book.sheet(name, tab)
        basis = self.h.basis or "consolidated"
        self.title(sh, f"{self.h.name} ({self.h.symbol}): {title}",
                   f"{basis.capitalize()} statements, {self.unit} unless the unit column says otherwise; years by the month they end in. "
                   "Blank on grey: not in the stored filings (never a zero). Negative numbers in red. Sources: the Sources sheet.",
                   self.notes_col)
        self.header(sh, 4, self.years)
        sh.freeze = (4, 2)
        self.table_widths(sh, len(self.years))
        return sh

    def pl_sheet(self) -> None:
        sh = self.annual_sheet("Annual P&L", "pl", "profit and loss by year", None, "2F5597")
        lines = [(line, lend if self.lender and lend else label, kind) for line, label, lend, kind in PL if not (self.lender and lend is None)]
        row = self.lines_block(sh, "pl", FIRST, lines)
        if self.lender:
            self.note(sh, row + 1, LABEL, ["A lender's statements: EBITDA and the operating margin do not apply to a lender, so they are left out "
                                           "(the company model's rule K7)."])

    def bs_sheet(self) -> None:
        sh = self.annual_sheet("Balance sheet", "bs", "balance sheet by year", None, "548235")
        row = self.lines_block(sh, "bs", FIRST, [(k, lab, "amt") for k, lab in BS_LIAB])
        cols = lambda c: [self.a("bs", k, c) for k in ("equity_capital", "reserves", "borrowings", "other_liabilities")]  # noqa: E731
        if not self.lender and all(self.at.get(("bs", k)) for k in ("equity_capital", "reserves", "borrowings", "other_liabilities")):
            row = self.worked_row(sh, "bs", row, "total_liab", "Total liabilities (worked out)", self.unit, MONEY,
                                  lambda c: _sum_if_all(cols(c)), "Worked out: equity capital, reserves, borrowings and other liabilities "
                                                                  "added up; blank when one of them is not stored.")
        row = self.lines_block(sh, "bs", row + 1, [(k, lab, "amt") for k, lab in BS_ASSETS])
        acols = lambda c: [self.a("bs", k, c) for k in ("fixed_assets", "cwip", "investments", "other_assets")]  # noqa: E731
        if all(self.at.get(("bs", k)) for k in ("fixed_assets", "cwip", "investments", "other_assets")):
            row = self.worked_row(sh, "bs", row, "total_assets", "Total assets (worked out)", self.unit, MONEY, lambda c: _sum_if_all(acols(c)),
                                  "Worked out: fixed assets, work in progress, investments and other assets added up."
                                  + (" A lender's deposits are not among the stored lines, so its liabilities are not added up here."
                                     if self.lender else ""))
        row = self.lines_block(sh, "bs", row + 1, [("cash", "Of which cash and equivalents", "amt"),
                                                   ("shares", "Shares", "num")])
        if self.at.get(("bs", "shares")) and self.at.get(("bs", "net_worth")):
            row = self.worked_row(sh, "bs", row, "bvps", "Book value a share (worked out)", self.px, PRICE,
                                  lambda c: _div_f(self.a("bs", "net_worth", c), self.a("bs", "shares", c)),
                                  "Worked out: net worth over the shares (the shares are net profit over EPS, as the company model keeps them).")

    def cf_sheet(self) -> None:
        sh = self.annual_sheet("Cash flow", "cf", "cash flow by year", None, "BF8F00")
        row = self.lines_block(sh, "cf", FIRST, [(k, lab, "amt") for k, lab in CF])
        parts = lambda c: [self.a("cf", k, c) for k in ("cfo", "cfi", "cff")]  # noqa: E731
        if all(self.at.get(("cf", k)) for k in ("cfo", "cfi", "cff")):
            row = self.worked_row(sh, "cf", row, "net", "Net cash flow (worked out)", self.unit, MONEY, lambda c: _sum_if_all(parts(c)),
                                  "Worked out: the three cash flows added up.")
        self.lines_block(sh, "cf", row + 1, [("capex", "Capital expenditure", "amt"), ("fcf", "Free cash flow", "amt")])

    # ---------- quarters ----------
    def quarters_sheet(self) -> None:
        qs = self.m.quarterly.quarters[-QUARTERS_MAX:]
        sh = self.book.sheet("Quarters", "7030A0")
        labels = [q.label for q in qs]
        n = len(labels)
        self.title(sh, f"{self.h.name} ({self.h.symbol}): the quarters",
                   f"{(self.m.quarterly.basis or self.h.basis or 'consolidated').capitalize()} results, {self.unit} unless the unit column "
                   "says otherwise; quarters by the month they end in. Blank on grey: not in the stored filings.", C0 + n)
        sh.freeze = (4, 2)
        if not qs:
            self.note(sh, FIRST, LABEL, ["No quarters are stored for the company yet."])
            sh.width(LABEL, 60)
            return
        self.header(sh, 4, labels, "Line")
        self.table_widths(sh, n, 36)
        row = FIRST
        at: dict[str, int] = {}
        for field, label, lend, kind in QUARTER_ROWS:
            vals = [getattr(q, field, None) for q in qs]
            if all(v is None for v in vals):
                continue
            label = lend if self.lender and lend else label
            sh.set(row, LABEL, label, S_LABEL)
            sh.set(row, UNIT, {"amt": self.unit, "pct": "%", "price": self.px}[kind], S_UNIT)
            blank = []
            for i, (q, v) in enumerate(zip(qs, vals)):
                if v is None or (field in ("sales", "profit") and q.state != "ok"):
                    sh.set(row, C0 + i, None, S_MISSING)
                    blank.append(q.label)
                    continue
                sh.set(row, C0 + i, v / 100 if kind == "pct" else v, X.Style(fmt=KIND_FMT[kind]))
                src = self.m.quarterly.source
                self.sources.append([sh.name, label, q.label, v, {"pct": "%", "amt": self.unit, "price": self.px}[kind],
                                     source_words(src.kind if src else ""), _public_ref(src.ref if src else ""),
                                     _day(src.as_of if src else None), ""])
            self.note(sh, row, C0 + n, [f"Blank in {', '.join(blank)}: not in the stored filings." if blank else ""])
            at[field] = row
            row += 1
        S = lambda f, i: f"{X.ref(at[f], C0 + i)}" if f in at else None  # noqa: E731
        if "sales" in at and "profit" in at:
            sh.set(row, LABEL, "Net margin (worked out)", S_WORKED)
            sh.set(row, UNIT, "%", S_UNIT)
            for i in range(n):
                sh.set(row, C0 + i, None, X.Style(fmt=PCT, align="right"), formula=_div_f(S("profit", i), S("sales", i)))
            self.note(sh, row, C0 + n, ["Worked out: net profit over sales; n.m. where sales are nil or negative."])
            row += 1
        ends = {q.period_end: i for i, q in enumerate(qs) if q.period_end}
        for field, label in (("sales", "Sales change on the same quarter a year before (worked out)"),
                             ("profit", "Net profit change on the same quarter a year before (worked out)")):
            if field not in at:
                continue
            if self.lender and field == "sales":
                label = "Revenue change on the same quarter a year before (worked out)"
            sh.set(row, LABEL, label, S_WORKED)
            sh.set(row, UNIT, "%", S_UNIT)
            for i, q in enumerate(qs):
                prev = ends.get(_months_back(q.period_end, 12)) if q.period_end else None
                if prev is None:
                    continue
                sh.set(row, C0 + i, None, X.Style(fmt=PCT, align="right"), formula=_yoy_f(S(field, i), S(field, prev)))
            self.note(sh, row, C0 + n, ["Worked out against the quarter ending twelve months before, matched by its end; blank where that "
                                        "quarter is not among those stored; n.m. from a loss or nil."])
            row += 1

    # ---------- ratios ----------
    def ratios_sheet(self) -> None:
        sh = self.annual_sheet("Ratios", "rt", "ratios by year, as live formulas", None, "C55A11")
        sh.set(2, 1, public_text(
            "Every ratio here is a formula over the statement sheets' cells, worked out by the company model's rules: blank where an input is "
            "not stated, n.m. where the denominator is nil or negative (never a zero). Change a statement figure and the ratios follow."), S_SUB)
        P = lambda line, c: self.a("pl", line, c)  # noqa: E731
        B = lambda line, c: self.a("bs", line, c)  # noqa: E731
        C = lambda line, c: self.a("cf", line, c)  # noqa: E731
        prev = lambda c: c - 1 if c > C0 else None  # noqa: E731
        row = FIRST
        sh.set(row, LABEL, "Growth on the year", S_SECTION)
        row += 1
        grow = "Revenue" if self.lender else "Sales"
        if P("sales", C0):
            row = self.worked_row(sh, "rt", row, "sales_growth", f"{grow} growth on the year", "%", PCT,
                                  lambda c: _yoy_f(P("sales", c), P("sales", prev(c))) if prev(c) else None,
                                  f"{grow} over the year before's, less one; n.m. from a loss or nil base; the first year has no year before here.")
        if P("profit", C0):
            row = self.worked_row(sh, "rt", row, "profit_growth", "Net profit growth on the year", "%", PCT,
                                  lambda c: _yoy_f(P("profit", c), P("profit", prev(c))) if prev(c) else None,
                                  "Net profit over the year before's, less one; n.m. from a loss or nil base.")
        if B("net_worth", C0):
            row = self.worked_row(sh, "rt", row, "book_growth", "Net worth growth on the year", "%", PCT,
                                  lambda c: _yoy_f(B("net_worth", c), B("net_worth", prev(c))) if prev(c) else None,
                                  "Net worth over the year before's, less one.")
        row += 1
        sh.set(row, LABEL, "Margins and returns", S_SECTION)
        row += 1
        if not self.lender and P("ebitda", C0) and P("sales", C0):
            row = self.worked_row(sh, "rt", row, "ebitda_margin", "EBITDA margin", "%", PCT, lambda c: _div_f(P("ebitda", c), P("sales", c)),
                                  "EBITDA over sales.")
        if P("profit", C0) and P("sales", C0):
            row = self.worked_row(sh, "rt", row, "net_margin", "Net margin", "%", PCT, lambda c: _div_f(P("profit", c), P("sales", c)),
                                  "Net profit over sales.")
        if P("profit", C0) and B("net_worth", C0):
            def roe(c):
                first = c == C0 and self.off == 0
                return _roe_f(P("profit", c), B("net_worth", c), None if first else (B("net_worth", c - 1) if c > C0 else None))
            row = self.worked_row(sh, "rt", row, "roe", "Return on equity (ROE)", "%", PCT, roe,
                                  "Net profit over the average of the year's and the year before's net worth (the year's own in the first "
                                  "year stored); n.m. where net worth is nil or negative.")
            if self.off:              # the first column's ROE needs the year before it, which is not a column here
                self._roe_first(sh, row - 1)
        if not self.lender:
            if C("cfo", C0) and P("profit", C0):
                row = self.worked_row(sh, "rt", row, "cfo_to_profit", "Cash from operations over net profit", "%", PCT,
                                      lambda c: _div_f(C("cfo", c), P("profit", c)), "Cash from operations over net profit.")
            if C("capex", C0) and P("dep", C0):
                row = self.worked_row(sh, "rt", row, "capex_to_dep", "Capex over depreciation", "x", TIMES,
                                      lambda c: _div_f(C("capex", c), P("dep", c)), "Capital expenditure over depreciation.")
            if P("sales", C0) and (C("fcf", C0) or (C("cfo", C0) and C("capex", C0))):
                row = self.worked_row(sh, "rt", row, "fcf_margin", "Free cash flow margin", "%", PCT,
                                      lambda c: _div_f(_fcf_e(C("fcf", c), C("cfo", c), C("capex", c)), P("sales", c)),
                                      "Free cash flow over sales (cash from operations less capex where free cash flow is not stated).")
            row += 1
            sh.set(row, LABEL, "Debt", S_SECTION)
            row += 1
            if B("borrowings", C0) and B("net_worth", C0):
                row = self.worked_row(sh, "rt", row, "debt_equity", "Debt to equity", "x", TIMES,
                                      lambda c: _div_f(B("borrowings", c), B("net_worth", c)), "Borrowings over net worth at the year's end.")
            if B("borrowings", C0) and P("ebitda", C0):
                row = self.worked_row(sh, "rt", row, "debt_ebitda", "Debt to EBITDA", "x", TIMES,
                                      lambda c: _div_f(B("borrowings", c), P("ebitda", c)), "Borrowings at the year's end over the year's EBITDA.")
            if P("pbt", C0) and P("interest", C0):
                row = self.worked_row(sh, "rt", row, "interest_cover", "Interest cover", "x", TIMES,
                                      lambda c: _cover_f(P("pbt", c), P("interest", c)),
                                      "Profit before tax and interest over interest; n.a. in a year with no interest paid.")
        row += 1
        sh.set(row, LABEL, "Other", S_SECTION)
        row += 1
        if not self.lender and B("cwip", C0) and B("fixed_assets", C0):
            row = self.worked_row(sh, "rt", row, "cwip_share", "Work in progress over fixed assets", "%", PCT,
                                  lambda c: _div_f(B("cwip", c), B("fixed_assets", c)), "Capital work in progress over fixed assets.")
        if P("other_income", C0) and P("pbt", C0):
            row = self.worked_row(sh, "rt", row, "other_income_share_of_pbt", "Other income over profit before tax", "%", PCT,
                                  lambda c: _div_f(P("other_income", c), P("pbt", c)), "Other income over profit before tax.")
        for line, label in (("tax_pct", "Tax rate, as stated"), ("dividend_payout", "Dividend payout, as stated")):
            if P(line, C0):
                row = self.worked_row(sh, "rt", row, line, label, "%", PCT, lambda c, line=line: _link_f(P(line, c)),
                                      "The P&L's figure as the source states it.")
        if B("bvps", C0):
            row = self.worked_row(sh, "rt", row, "bvps", "Book value a share", self.px, PRICE, lambda c: _link_f(B("bvps", c)),
                                  "From the balance sheet sheet.")
        # the ratios the source states (never re-derived: model/ratios.py)
        stated = [(k, lab, kind) for k, lab, kind in STATED if not self.lender]
        st = self.m.statements
        if any((st.lines.get(k) or []) and any(fv.usable() for fv in st.lines.get(k)) for k, _l, _k in stated):
            row += 1
            sh.set(row, LABEL, "As the source's ratios table states them", S_SECTION)
            row += 1
            row = self.lines_block(sh, "rt", row, [(k, lab, kind) for k, lab, kind in stated
                                                   if any(fv.usable() for fv in st.lines.get(k) or [])])
        roa = self.m.ratios.series.get("roa") or []
        if self.lender and roa and roa[-1].usable() and roa[-1].period.label in self.ycol:
            row += 1
            sh.set(row, LABEL, "Return on assets (ROA), as stated", S_LABEL)
            sh.set(row, UNIT, "%", S_UNIT)
            c = self.ycol[roa[-1].period.label]
            sh.set(row, c, roa[-1].value / 100, X.Style(fmt=PCT))
            self.source(sh.name, "Return on assets (ROA), as stated", roa[-1].period.label, roa[-1], "%")
            self.note(sh, row, self.notes_col, ["The latest year only, as the stored page states a lender's return on assets."])
            self.at[("rt", "roa")] = (sh.name, row)
            row += 1
        self.growth_block(sh, row + 1)

    def _roe_first(self, sh: X.Sheet, row: int) -> None:
        """The first column's ROE when an earlier year is stored but not shown: the year before's net worth as a value of its own, beside."""
        st = self.m.statements
        nw = st.lines.get("net_worth") or []
        before = nw[self.off - 1] if self.off - 1 < len(nw) else None
        c = C0
        P = self.a("pl", "profit", c)
        B = self.a("bs", "net_worth", c)
        cell = sh.cells[(row, c)]
        bv = before.value if before is not None and before.usable() else None
        if bv is None:
            cell.formula = _roe_f(P, B, None)
        else:
            cell.formula = _roe_f(P, B, repr(float(bv)))
            self.note(sh, row, self.notes_col, [(sh.cells.get((row, self.notes_col)).value if sh.cells.get((row, self.notes_col)) else ""),
                                                f"The first year's average takes {self.all_years[self.off - 1]}'s net worth, "
                                                f"{bv:,.0f}, a year before the first column."])

    def growth_block(self, sh: X.Sheet, row: int) -> None:
        """Growth a year compounded to the latest year over 3, 5 and 10 years, and the cumulative cash conversion (model/ratios.py's rules)."""
        n = len(self.years)
        last = C0 + n - 1
        Y = self.years[-1] if self.years else ""
        sh.set(row, LABEL, f"Growth a year, compounded to {Y}", S_SECTION)
        sh.set(row, UNIT, "", S_SECTION)
        sh.set(row, C0, "Value", S_HEAD)
        sh.set(row, C0 + 1, "From", S_HEAD)
        sh.set(row, C0 + 2, "To", S_HEAD)
        row += 1
        nc = {x.year for x in self.m.statements.not_comparable}
        sales_ref = lambda c: self.a("pl", "sales", c)  # noqa: E731
        items = []
        for line, key, label, sales_base in (("sales", "pl", "Sales" if not self.lender else "Revenue", False), ("profit", "pl", "Net profit", True),
                                             ("net_worth", "bs", "Net worth (book value)", False), ("eps", "pl", "Earnings a share", False)):
            if not self.a(key, line, C0):
                continue
            for yrs in (3, 5, 10):
                items.append((line, key, label, yrs, sales_base))
        if self.a("bs", "shares", C0):
            items.append(("shares", "bs", "Share count", 5, False))
        for line, key, label, yrs, sales_base in items:
            sh.set(row, LABEL, f"{label}, {yrs} years", S_WORKED)
            sh.set(row, UNIT, "%", S_UNIT)
            if n <= yrs:
                sh.set(row, C0, None, S_MISSING)
                self.note(sh, row, self.notes_col, [f"{n} year-ends stored: a {yrs}-year rate needs {yrs + 1}."])
            else:
                c_old = last - yrs
                y_old, y_new = self.years[c_old - C0], Y
                sh.set(row, C0 + 1, y_old, S_UNIT)
                sh.set(row, C0 + 2, y_new, S_UNIT)
                if y_old in nc or y_new in nc:
                    sh.set(row, C0, "n.c.", S_STATE)
                    self.note(sh, row, self.notes_col, ["Not comparable: an end of the window is a part year or a demerger year, kept out of "
                                                        "growth rates."])
                else:
                    f = _cagr_f(self.a(key, line, last), self.a(key, line, c_old), yrs, sales_ref(c_old) if sales_base else None)
                    sh.set(row, C0, None, X.Style(fmt=PCT, bold=True, align="right"), formula=f)
                    self.note(sh, row, self.notes_col, ["Compounded a year between the two year-ends; n.m. from a loss or nil at either end, or "
                                                        "from a tiny base (the latest twenty times the first or more, at 100% a year or faster"
                                                        + (", the first year's profit under 3% of its sales" if sales_base else "") + ")."])
            self.at[("g", f"{line}_{yrs}y")] = (sh.name, row)
            row += 1
        if not self.lender and self.a("cf", "cfo", C0) and self.a("pl", "profit", C0):
            for yrs in (5, 10):
                sh.set(row, LABEL, f"Cash from operations over net profit, {yrs} years added up", S_WORKED)
                sh.set(row, UNIT, "%", S_UNIT)
                if n < yrs:
                    sh.set(row, C0, None, S_MISSING)
                    self.note(sh, row, self.notes_col, [f"{n} years stored: {yrs} needed."])
                else:
                    c1 = last - yrs + 1
                    cf_r = f"{self.a('cf', 'cfo', c1)}:{X.ref(self.at[('cf', 'cfo')][1], last)}"
                    p_r = f"{self.a('pl', 'profit', c1)}:{X.ref(self.at[('pl', 'profit')][1], last)}"
                    sh.set(row, C0 + 1, self.years[c1 - C0], S_UNIT)
                    sh.set(row, C0 + 2, Y, S_UNIT)
                    sh.set(row, C0, None, X.Style(fmt=PCT, bold=True, align="right"),
                           formula=f'IF(COUNT({cf_r})+COUNT({p_r})<{2 * yrs},"",IF(SUM({p_r})<=0,"n.m.",SUM({cf_r})/SUM({p_r})))')
                    self.note(sh, row, self.notes_col, ["The years' cash from operations over their net profit, each added up; blank when a "
                                                        "year's figure is not stated."])
                self.at[("g", f"cfo_to_profit_{yrs}y")] = (sh.name, row)
                row += 1
        fm = self.at.get(("rt", "fcf_margin"))
        if fm and n >= 5:
            c1 = last - 4
            f_r = f"{X.ref(fm[1], c1)}:{X.ref(fm[1], last)}"
            sh.set(row, LABEL, "Free cash flow margin, average of the last 5 years", S_WORKED)
            sh.set(row, UNIT, "%", S_UNIT)
            sh.set(row, C0 + 1, self.years[c1 - C0], S_UNIT)
            sh.set(row, C0 + 2, Y, S_UNIT)
            sh.set(row, C0, None, X.Style(fmt=PCT, bold=True, align="right"), formula=f'IF(COUNT({f_r})<3,"",AVERAGE({f_r}))')
            self.note(sh, row, self.notes_col, ["The average of the free cash flow margins above over the last five years, the years with a "
                                                "figure (three at least; the cash-flow arithmetic on the Valuation sheet starts from it)."])
            self.at[("g", "fcf_margin_5y")] = (sh.name, row)
            row += 1
        roe = self.at.get(("rt", "roe"))
        if roe and n >= 5:
            r_r = f"{X.ref(roe[1], last - 4)}:{X.ref(roe[1], last)}"
            sh.set(row, LABEL, "Return on equity, average of the last 5 years", S_WORKED)
            sh.set(row, UNIT, "%", S_UNIT)
            sh.set(row, C0 + 1, self.years[last - 4 - C0], S_UNIT)
            sh.set(row, C0 + 2, Y, S_UNIT)
            sh.set(row, C0, None, X.Style(fmt=PCT, bold=True, align="right"), formula=f'IF(COUNT({r_r})<5,"",AVERAGE({r_r}))')
            self.note(sh, row, self.notes_col, ["The average of the five years' return on equity above; blank when one is not a number."])
            self.at[("g", "roe_5y")] = (sh.name, row)
            row += 1
        sh.width(C0 + 1, 12.5)

    # ---------- industry measures ----------
    def measures_sheet(self) -> None:
        sh = self.book.sheet("Industry measures", "00B0F0")
        fam = L_SEC.family_word(self.h.family, self.h.region) if self.h.family else ""
        self.title(sh, f"{self.h.name} ({self.h.symbol}): the industry's own measures",
                   (f"The measures the {fam} family is read by, as the deck's industry page chooses them: " if fam else "The industry's measures: ")
                   + "the latest value, its period and the family median, or why there is none. Every stored period is below.", 9)
        try:
            ms = L_SEC.measures(Ctx(self.m))
        except Exception:
            ms = []
        heads = ["Measure", "Unit", "Latest", "Period", "Family median", "Status", "Why not shown", "Definition", "Source"]
        for i, t in enumerate(heads):
            sh.set(4, 1 + i, t, S_HEAD_L if i in (0, 6, 7, 8) else S_HEAD)
        sh.heights[4] = 30
        sh.freeze = (4, 1)
        for c, w in zip(range(1, 10), (34, 9, 12, 30, 13, 15, 40, 60, 44)):
            sh.width(c, w)
        row = FIRST
        if not ms:
            self.note(sh, row, 1, ["The company has no industry family with measures of its own, so the deck draws no industry page."])
            return
        long_rows = []
        for m in ms:
            k = m.get("kpi")
            unit = m.get("unit") or ""
            fmt = _unit_fmt(unit)
            scale = 100.0 if unit in ("%", "% chg") else 1.0
            sh.set(row, 1, public_text(m["name"]), S_LABEL)
            sh.set(row, 2, unit, S_UNIT)
            if m["shown"]:
                last = m["labels"][-1]
                v = R.value(self.m, f"kpi:{m['id']}@{last}")
                sh.set(row, 3, v / scale if isinstance(v, (int, float)) else None, X.Style(fmt=fmt, bold=True))
                sh.set(row, 4, L_SEC.period_words(last), S_TEXT)
                if m["median"]:
                    mv = R.value(self.m, m["median_ref"])
                    sh.set(row, 5, mv / scale if isinstance(mv, (int, float)) else None, X.Style(fmt=fmt))
                else:
                    sh.set(row, 5, None, S_MISSING)
                sh.set(row, 6, "Shown", S_TEXT)
                fv = _kpi_fv(k, last)
                src = fv.source if fv is not None else None
                sh.set(row, 9, public_text(f"{source_words(src.kind)}{', as of ' + _day(src.as_of) if src and src.as_of else ''}") if src else "",
                       S_NOTE)
                for lab in m["labels"]:
                    pv = R.value(self.m, f"kpi:{m['id']}@{lab}")
                    med = R.value(self.m, f"kpi:{m['id']}:median@{lab}") if R.usable(self.m, f"kpi:{m['id']}:median@{lab}") else None
                    pfv = _kpi_fv(k, lab)
                    long_rows.append((m["name"], unit, L_SEC.period_words(lab), pv, med, pfv, fmt, scale))
                    if pfv is not None:
                        self.source(sh.name, m["name"], lab, pfv, unit)
            else:
                for c in (3, 4, 5):
                    sh.set(row, c, None, S_MISSING)
                sh.set(row, 6, L_SEC.STATUS.get(m["gap"] or "not_disclosed", L_SEC.NOT_DISCLOSED), S_TEXT)
                sh.set(row, 7, public_text(m["why"][:1].upper() + m["why"][1:] + "."), S_NOTE)
            d = " ".join(str(m.get("definition") or "").split())
            sh.set(row, 8, public_text(d), S_NOTE)
            fit(sh, row, d, 60)
            fit(sh, row, m.get("why") or "", 40)
            row += 1
        row += 1
        sh.set(row, 1, "Every stored period of each measure shown", S_SECTION)
        row += 1
        for i, t in enumerate(["Measure", "Unit", "Value", "Period", "Family median then", "As of", "Source"]):
            sh.set(row, 1 + i, t, S_HEAD_L if i in (0, 6) else S_HEAD)
        sh.merges.append(f"G{row}:H{row}")
        row += 1
        if not long_rows:
            self.note(sh, row, 1, ["None of these measures has a stored value yet: each row above says why."], to=6)
        for name, unit, period, v, med, pfv, fmt, scale in long_rows:
            sh.set(row, 1, public_text(name), S_LABEL)
            sh.set(row, 2, unit, S_UNIT)
            sh.set(row, 3, v / scale if isinstance(v, (int, float)) else None, X.Style(fmt=fmt) if isinstance(v, (int, float)) else S_MISSING)
            sh.set(row, 4, period, S_TEXT)
            sh.set(row, 5, med / scale if isinstance(med, (int, float)) else None, X.Style(fmt=fmt))
            src = pfv.source if pfv is not None else None
            sh.set(row, 6, _day(src.as_of) if src else "", S_UNIT)
            sh.set(row, 7, public_text(source_words(src.kind)) if src else "", S_NOTE)
            sh.merges.append(f"G{row}:H{row}")
            row += 1

    # ---------- valuation ----------
    def valuation_sheet(self) -> None:
        m, v = self.m, self.m.valuation
        sh = self.book.sheet("Valuation", "FF0000")
        sh.grid = False
        self.title(sh, f"{self.h.name} ({self.h.symbol}): valuation",
                   "Today's price and multiples beside their own month-end history" + (", and the arithmetic of what the price assumes, on inputs "
                                                                                       "you can change (blue on yellow)" if self.assumes else "")
                   + ". Arithmetic on today's price, not a forecast and not a valuation by StratLab.", 8)
        for c, w in zip(range(1, 9), (60, 16, 16, 16, 16, 16, 14, 60)):
            sh.width(c, w)
        row = 4
        sh.set(row, 1, "The market today", S_SECTION)
        for c in range(2, 9):
            sh.style(row, c, S_SECTION)
        row += 1
        cl = v.close
        at: dict[str, str] = {}
        sh.set(row, 1, "Last close", S_LABEL)
        sh.set(row, 2, cl.price, X.Style(fmt=PRICE) if cl.price else S_MISSING)
        sh.set(row, 3, self.px, S_UNIT)
        sh.set(row, 4, _day(cl.date), S_TEXT)
        at["close"] = X.ref(row, 2, True)
        if cl.price:
            self.sources.append([sh.name, "Last close", _day(cl.date), cl.price, self.px, "the exchange's closing price, stored", "", _day(cl.date), ""])
        else:
            self.note(sh, row, 8, ["Not stored for the company yet: no close, so nothing on this sheet is priced."])
        row += 1
        cap = v.cap
        sh.set(row, 1, "Market value", S_LABEL)
        if cap is not None and cap.usable():
            sh.set(row, 2, cap.value, X.Style(fmt=MONEY))
            self.source(sh.name, "Market value", cap.period.label or _day(cl.date), cap, self.unit)
        else:
            sh.set(row, 2, None, S_MISSING)
            self.note(sh, row, 8, ["Not on the stored page yet."])
        sh.set(row, 3, self.unit, S_UNIT)
        at["cap"] = X.ref(row, 2, True)
        row += 1
        if self.region == "IN" and self.usd_inr and cap is not None and cap.usable():
            sh.set(row, 1, "Rupees a dollar (the stored reference rate)", S_LABEL)
            sh.set(row, 2, self.usd_inr, X.Style(fmt="0.00"))
            sh.set(row, 3, "₹ a $", S_UNIT)
            sh.set(row, 4, _day(self.usd_at), S_TEXT)
            rate = X.ref(row, 2, True)
            self.sources.append([sh.name, "Rupees a dollar", _day(self.usd_at), self.usd_inr, "₹ a $", "the day's stored rupee-dollar reference rate",
                                 "", _day(self.usd_at), ""])
            row += 1
            sh.set(row, 1, "Market value in dollars (worked out)", S_WORKED)
            sh.set(row, 2, None, X.Style(fmt=MONEY), formula=f'IF(AND(ISNUMBER({at["cap"]}),ISNUMBER({rate}),{rate}>0),{at["cap"]}*10/{rate},"")')
            sh.set(row, 3, "$ million", S_UNIT)
            self.note(sh, row, 8, ["₹ crore times ten is ₹ million, over the rupees a dollar."])
            row += 1
        last = C0 + len(self.years) - 1
        for key, line, label, fmt, unit in (("bs", "shares", "Shares, latest year", NUM2, "crore" if self.region == "IN" else "million"),
                                            ("pl", "eps", "Earnings a share, latest year", PRICE, self.px),
                                            ("bs", "bvps", "Book value a share, latest year", PRICE, self.px),
                                            ("bs", "borrowings", "Borrowings, latest year", MONEY, self.unit),
                                            ("bs", "cash", "Cash and equivalents, latest year", MONEY, self.unit)):
            if self.lender and line in ("borrowings", "cash"):
                continue
            src = self.a(key, line, last, True)
            if not src or not self.years:
                continue
            sh.set(row, 1, label, S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=fmt), formula=_link_f(src))
            sh.set(row, 3, unit, S_UNIT)
            sh.set(row, 4, self.years[-1], S_TEXT)
            at[line] = X.ref(row, 2, True)
            row += 1
        if "borrowings" in at and "cash" in at:
            sh.set(row, 1, "Net debt (worked out: borrowings less cash)", S_WORKED)
            sh.set(row, 2, None, X.Style(fmt=MONEY), formula=_sum_if_all([at["borrowings"], f"-{at['cash']}"]))
            sh.set(row, 3, self.unit, S_UNIT)
            at["net_debt"] = X.ref(row, 2, True)
            self.note(sh, row, 8, ["Investments are not counted against the debt here."])
            row += 1
        row += 1
        heads = ["Multiple", "Today", "Median", "Low (10th percentile)", "High (90th percentile)", "Month ends", "", "Over"]
        for i, t in enumerate(heads):
            if t:
                sh.set(row, 1 + i, t, S_HEAD_L if i in (0, 7) else S_HEAD)
        sh.heights[row] = 30
        row += 1
        mult_at: dict[str, tuple[str, str]] = {}
        for metric in ("pe", "pb", "ev_ebitda", "div_yield"):
            now = getattr(v, metric)
            band = v.history.get(metric)
            if (now is None or now.state == "n.a.") and band is None:
                continue
            fmt = PCT2 if metric == "div_yield" else TIMES
            scale = 100.0 if metric == "div_yield" else 1.0
            sh.set(row, 1, {"pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "div_yield": "Dividend yield"}[metric], S_LABEL_B)
            if now is not None and now.usable():
                sh.set(row, 2, now.value / scale, X.Style(fmt=fmt, bold=True))
                self.source(sh.name, f"{metric}: today", now.period.label, now, now.unit)
            else:
                sh.set(row, 2, None, S_MISSING)
            for c, part in ((3, "median"), (4, "p10"), (5, "p90")):
                fv = getattr(band, part, None) if band is not None else None
                if fv is not None and fv.usable() and band.state == "ok":
                    sh.set(row, c, fv.value / scale, X.Style(fmt=fmt))
                else:
                    sh.set(row, c, None, S_MISSING)
            if band is None:
                self.note(sh, row, 8, ["No month-end history of it is stored yet" + ("" if now is not None and now.usable() else
                                                                                       ", and it is not on the stored page") + "."])
            if band is not None:
                sh.set(row, 6, band.months, X.Style(fmt="0", align="center"))
                span = f"{_month(band.since)} to {_month(band.until)}" if band.since and band.until else ""
                words = (span + ". " if span else "") + ("" if band.state == "ok" else (public_text(band.note) or "Not read yet") + ". ")
                basis = BAND_SOURCES.sub("", band.basis or "")
                self.note(sh, row, 8, [words + (basis[:1].upper() + basis[1:] + "." if basis else "")])
            mult_at[metric] = (X.ref(row, 2, True), X.ref(row, 3, True))
            row += 1
        if self.assumes:
            self.assumes_block(sh, row + 1, mult_at)
        self.market = {k: f"{X.quoted(sh.name)}!{v}" for k, v in at.items() if k in ("close", "cap", "net_debt")}

    def dcf_sheet(self) -> None:
        """R211 (the owner, 24 Dec: "give a filled excel with inputs and everything, leaving the assumptions for the customer to do dcf"): the
        cash-flow arithmetic (for a lender or an insurer, the one on book value) on a sheet of its own, in every reader's copy. What is filed is
        filled in. The deck's page-13 audience has the assumptions started at stated figures, as before; every other reader finds them blank, the
        company's own record beside them, so no value a share is there until the reader sets them."""
        what = "book value" if self.book_based else "cash flow"
        sh = self.book.sheet("DCF", "548235")
        sh.grid = False
        self.title(sh, f"{self.h.name} ({self.h.symbol}): value it yourself, by discounted {what}",
                   "The filed figures are filled in. " + ("Every assumption is a blue cell on yellow, yours to change." if self.assumes else
                                                          "The assumptions are the blank yellow cells: fill them and the sheet works itself out.")
                   + " Arithmetic on your inputs, not a forecast, not advice and not a valuation by StratLab.", 8)
        for c, w in zip(range(1, 9), (60, 16, 16, 16, 16, 16, 14, 60)):
            sh.width(c, w)
        row = self._section(sh, 4, "What the filings and the market say (filled in)")
        at: dict[str, str] = {}
        for key, label, unit, fmt in (("close", "Last close", self.px, PRICE), ("cap", "Market value", self.unit, MONEY),
                                      ("net_debt", "Net debt (borrowings less cash)", self.unit, MONEY)):
            if key not in self.market or key == "net_debt" and self.book_based:
                continue
            sh.set(row, 1, label, S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=fmt), formula=_link_f(self.market[key]))
            sh.set(row, 3, unit, S_UNIT)
            self.note(sh, row, 4, ["From the Valuation sheet."], to=8)
            at[key] = X.ref(row, 2, True)
            row += 1
        row = self.cash_block(sh, row + 1, at) if not self.book_based else self.book_block(sh, row + 1, at)

    def _own(self, items: list[tuple]) -> list[tuple]:
        """The input rows for a reader who sets the assumptions: the filed figure stays filled, each assumption is blank, with what the
        filings say of it as a guide."""
        words = {"m": "the share of sales you expect to be left as free cash flow", "roe": "the return on equity you expect",
                 "r": "the return a year you want for holding the share", "tg": "growth a year for good after year ten, below the discount rate"}
        return [it if it[1] not in words else (it[0], it[1], None, None, it[4], words[it[1]], it[3]) for it in items]

    def _nearby(self, sh: X.Sheet, row: int, title: str, equity, r: str, tgc: str, at: dict) -> int:
        """The value a share at discount rates and terminal growths around the reader's: `equity(r, tg)` the arithmetic as one formula."""
        cap, close = at.get("cap"), at.get("close")
        if not (cap and close):
            return row
        row = self._section(sh, row, title)
        sh.set(row, 1, "Discount rate (rows) by terminal growth (columns)", S_HEAD_L)
        for j, d in enumerate((-0.01, 0, 0.01)):
            sh.set(row, 2 + j, None, S_HEAD.but(fmt="0.0%"), formula=f'IF(ISNUMBER({tgc}),{tgc}{d:+g},"")' if d else _link_f(tgc))
        head = row
        row += 1
        for d in (-0.02, -0.01, 0, 0.01, 0.02):
            sh.set(row, 1, None, X.Style(fmt="0.0%", bold=True, align="right"), formula=f'IF(ISNUMBER({r}),{r}{d:+g},"")' if d else _link_f(r))
            for j in range(3):
                rr, tt = X.ref(row, 1), X.ref(head, 2 + j)
                sh.set(row, 2 + j, None, X.Style(fmt=PRICE, align="right"),
                       formula=f'IF(AND(ISNUMBER({rr}),ISNUMBER({tt})),IF({rr}>{tt},IF(ISNUMBER({equity(rr, tt)}),{equity(rr, tt)}/{cap}*{close},""),"n.m."),"")')
            row += 1
        self.note(sh, row, 1, [f"A share ({self.px}) at rates around your own, at the growth above. A point on either rate moves it a lot."], to=8)
        return row + 2

    def assumes_block(self, sh: X.Sheet, row: int, mult_at: dict) -> int:
        a = self.m.valuation.assumes
        metric = a.metric or ("pb" if self.book_based else "pe")
        word = {"pe": "P/E", "pb": "P/B"}.get(metric, metric)
        grow = "book value growth" if metric == "pb" else "profit growth"
        sh.set(row, 1, "What today's price assumes: the deck's arithmetic", S_SECTION)
        for c in range(2, 9):
            sh.style(row, c, S_SECTION)
        row += 1
        self.note(sh, row, 1, [f"Today's {word} times (1 + the discount rate) to the power of the years equals the exit multiple times (1 + the "
                               f"{grow}) to the same power: the {grow} a year today's {word} needs to equal the discounted value at the exit "
                               "multiple. Dividends not counted. Change any blue cell."], to=8)
        row += 1
        sh.set(row, 1, f"Today's {word}", S_LABEL)
        now_src = mult_at.get(metric, (None, None))[0]
        sh.set(row, 2, None if now_src else (a.start.value if a.start is not None and a.start.usable() else None),
               X.Style(fmt=TIMES).but(**{k: getattr(S_INPUT, k) for k in ("color", "fill", "bold", "border")}),
               formula=_link_f(now_src) if now_src else None)
        self.note(sh, row, 4, ["From the table above; type another to try it."], to=8)
        self.input_rows.append((sh.name, row))
        now = X.ref(row, 2, True)
        row += 1
        sh.set(row, 1, "Years", S_LABEL)
        sh.set(row, 2, a.years or 10, X.Style(fmt="0").but(color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom"))
        years = X.ref(row, 2, True)
        row += 2
        exits = list(a.exits.items())
        if not exits:
            self.note(sh, row, 1, ["No exit multiple is stored for the company: the peers' median needs three peers with figures, the company's "
                                   "own median needs 36 month ends of history."])
            return row + 1
        sh.set(row, 1, "Discount rate (rows) by exit multiple (columns)", S_HEAD_L)
        for j, (k, fv) in enumerate(exits):
            sh.set(row, 2 + j, {"own_median": f"Own {word} median", "family_median": f"Peers' {word} median"}.get(k, k), S_HEAD)
        sh.heights[row] = 30
        row += 1
        sh.set(row, 1, "Exit multiple", S_LABEL)
        ex_cells = []
        for j, (k, fv) in enumerate(exits):
            src = mult_at.get(metric, (None, None))[1] if k == "own_median" else None
            sh.set(row, 2 + j, None if src else fv.value, X.Style(fmt=TIMES, color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom"),
                   formula=_link_f(src) if src else None)
            ex_cells.append(X.ref(row, 2 + j, True))
            if k == "family_median":
                self.source(sh.name, f"Peers' {word} median", fv.period.label, fv, "x")
        self.note(sh, row, 3 + len(exits), ["The company's own median over its month-end history, and the peers' median where three or more "
                                            "peers have the figure."], to=8)
        row += 1
        grid_at = []
        for rate in (a.discount_rates or [10.0, 12.0, 14.0]):
            sh.set(row, 1, rate / 100, X.Style(fmt="0.0%", color=INPUT_BLUE, fill=INPUT_FILL, bold=True, align="right"))
            r_cell = X.ref(row, 1)
            for j, ex in enumerate(ex_cells):
                sh.set(row, 2 + j, None, X.Style(fmt=PCT, bold=True, align="right"),
                       formula=f'IF(AND(ISNUMBER({now}),ISNUMBER({ex}),ISNUMBER({r_cell}),ISNUMBER({years})),'
                               f'IF(AND({now}>0,{ex}>0,{years}>0),(({now}/{ex})*(1+{r_cell})^{years})^(1/{years})-1,"n.m."),"")')
                grid_at.append((row, 2 + j))
            row += 1
        self.grid_cells = grid_at
        self.note(sh, row, 1, [f"Each cell: the {grow} a year for the years above that would make today's price add up at that discount rate "
                               "(blue, left) and exit multiple (blue, top). Arithmetic on today's price, not a forecast."], to=8)
        row += 2
        sh.set(row, 1, f"The {grow} the company delivered", S_HEAD_L)
        sh.set(row, 2, "A year", S_HEAD)
        sh.set(row, 3, "Over", S_HEAD)
        row += 1
        line = "net_worth" if metric == "pb" else "profit"
        for yrs in (3, 5, 10):
            g = self.at.get(("g", f"{line}_{yrs}y"))
            if not g:
                continue
            sh.set(row, 1, f"Delivered, {yrs} years", S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=PCT, align="right"), formula=_link_f(f"{X.quoted(g[0])}!{X.ref(g[1], C0)}"))
            g_from = sh_cells_text(self.book, g, C0 + 1)
            sh.set(row, 3, f"{g_from} to {self.years[-1]}" if g_from and self.years else "", S_TEXT)
            sh.merges.append(f"C{row}:D{row}")
            row += 1
        fam = a.family_median
        if fam is not None and fam.usable():
            sh.set(row, 1, "Peers' median, five years", S_LABEL)
            sh.set(row, 2, fam.value / 100, X.Style(fmt=PCT))
            sh.set(row, 3, fam.period.label, S_TEXT)
            sh.merges.append(f"C{row}:D{row}")
            self.source(sh.name, "Peers' median profit growth, five years", fam.period.label, fam, "%")
            row += 1
        return row

    def _inputs(self, sh: X.Sheet, row: int, items: list[tuple]) -> tuple[int, dict]:
        """Input rows (label, key, value or formula, fmt, where it starts from): blue on yellow, the words beside them one column apart
        (column C left empty, so the text never touches the figure)."""
        got = {}
        for label, key, value, formula, fmt, start, *guide in items:
            sh.set(row, 1, label, S_LABEL_B)
            sh.set(row, 2, value, X.Style(fmt=fmt, color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom", align="right"),
                   formula=formula)
            if guide:                   # R211: the reader's own to set; what the filings say of it stands beside it
                if guide[0]:
                    sh.set(row, 3, None, X.Style(fmt=fmt, color=MUTED, align="right"), formula=guide[0])
                words = f"Yours to fill: {start}." + (" Beside it: the company's own average of the last five years, as filed." if guide[0] else "")
                self.note(sh, row, 4, [words], to=8)
                self.blank_words[(sh.name, row)] = words
            else:
                self.note(sh, row, 4, [f"Starts at {start}."], to=8)
            self.input_rows.append((sh.name, row))
            got[key] = X.ref(row, 2, True)
            row += 1
        return row, got

    def _section(self, sh: X.Sheet, row: int, title: str) -> int:
        sh.set(row, 1, title, S_SECTION)
        for c in range(2, 9):
            sh.style(row, c, S_SECTION)
        return row + 1

    def _delivered(self, sh: X.Sheet, row: int, line: str, what: str) -> int:
        for yrs in (3, 5, 10):
            g = self.at.get(("g", f"{line}_{yrs}y"))
            if not g:
                continue
            sh.set(row, 1, f"{what} the company delivered a year, {yrs} years", S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=PCT, align="right"), formula=_link_f(f"{X.quoted(g[0])}!{X.ref(g[1], C0, True)}"))
            g_from = sh_cells_text(self.book, g, C0 + 1)
            if g_from and self.years:
                sh.set(row, 4, f"{g_from} to {self.years[-1]}, as filed (the Ratios sheet)", S_NOTE)
                sh.merges.append(f"D{row}:H{row}")
            row += 1
        issued = RT.share_jumps(self.m.statements)
        if issued:          # rel207: as the deck's page says it (docs/sections/assumes.py)
            self.note(sh, row, 4, [f"New shares were issued in the year to {' and '.join(issued[-2:])} (a merger or a large issue): the growth "
                                   "over windows holding it is of the whole company, faster than a share's."], to=8)
            row += 1
        return row

    def _lead(self, sh: X.Sheet, row: int, label: str, result: str | None, words: str) -> int:
        """The section's answer first, as the deck's page leads: the growth today's market value needs at the inputs above."""
        sh.set(row, 1, label, S_LABEL_B)
        sh.set(row, 2, None, S_OUT.but(fmt=PCT, align="right"), formula=result)
        self.note(sh, row, 4, [words], to=8)
        self.search_cell = X.ref(row, 2)
        return row + 1

    def cash_block(self, sh: X.Sheet, row: int, at: dict) -> int:
        row = self._section(sh, row, "What today's market value assumes, by cash flows")
        self.note(sh, row, 1, ["Today's market value plus net debt, set equal to ten years of free cash flow and the cash flow after them, each "
                               "discounted: the sales growth a year that makes the two add up at the margin, discount rate and terminal growth "
                               "below, beside the growth the company delivered. Arithmetic on today's price, not a forecast: StratLab puts no "
                               "value on the share."], to=8)
        row += 1
        tg, tg_words = TERMINAL.get(self.region, TERMINAL["IN"])
        n = len(self.years)
        last = C0 + n - 1
        sales0 = self.a("pl", "sales", last, True)
        fcf5 = self.at.get(("g", "fcf_margin_5y"))
        items = [("Starting sales", "s0", None, _link_f(sales0) if sales0 else None, MONEY, f"the latest year's sales ({self.years[-1]})"),
                 ("Free cash flow margin", "m", None, _link_f(f"{X.quoted(fcf5[0])}!{X.ref(fcf5[1], C0, True)}") if fcf5 else None, PCT,
                  "the company's own free cash flow margin, the average of the last five years, from the Ratios sheet"),
                 ("Discount rate", "r", DISCOUNT_START, None, PCT, "12%, the middle of the deck's three discount rates"),
                 ("Terminal growth after year 10", "tg", tg, None, PCT, tg_words)]
        row, inp = self._inputs(sh, row, items if self.assumes else self._own(items))
        for key, fmt in (("s0", MONEY), ("m", PCT)):
            if sh.cells[(_row_of(inp[key]), 2)].formula is None:
                sh.set(_row_of(inp[key]), 2, None, X.Style(fmt=fmt, color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom", align="right"))
        # what is behind the margin: the same five years' cash from operations and capex, each over their sales
        if n >= 5 and all(self.a(k, ln, C0) for k, ln in (("cf", "cfo"), ("cf", "capex"), ("pl", "sales"))):
            c1 = last - 4
            rng = lambda k, ln: f"{self.a(k, ln, c1)}:{X.ref(self.at[(k, ln)][1], last)}"  # noqa: E731
            s_r = rng("pl", "sales")
            rows = {}
            for key, label, k, ln in (("cfo", "Behind it: cash from operations over sales, last 5 years added up", "cf", "cfo"),
                                      ("capex", "Behind it: capex over sales, last 5 years added up", "cf", "capex")):
                r_ = rng(k, ln)
                sh.set(row, 1, label, S_WORKED)
                sh.set(row, 2, None, X.Style(fmt=PCT, align="right"),
                       formula=f'IF(COUNT({r_})+COUNT({s_r})<10,"",IF(SUM({s_r})<=0,"n.m.",SUM({r_})/SUM({s_r})))')
                rows[key] = X.ref(row, 2, True)
                row += 1
            sh.set(row, 4, None, S_NOTE, formula=(f'IF(AND(ISNUMBER({rows["cfo"]}),ISNUMBER({rows["capex"]})),IF({rows["capex"]}>={rows["cfo"]}/2,'
                                                   '"Capex took half or more of the cash from operations in these years, so the free cash flow '
                                                   'margin is low beside the operating cash flow: the margin above is what was left after it.",'
                                                   '"The free cash flow margin is the cash from operations less the capex, over sales."),"")'))
            sh.merges.append(f"D{row}:H{row}")
            fit(sh, row, "Capex took half or more of the cash from operations in these years, so the free cash flow margin is low beside the "
                         "operating cash flow: the margin above is what was left after it.", 80)
            row += 1
        row += 1
        s0, mg, r, tgc = inp["s0"], inp["m"], inp["r"], inp["tg"]
        V = lambda ref: f"{X.quoted(sh.name)}!{ref}"  # noqa: E731
        nd, cap = at.get("net_debt"), at.get("cap")
        result = None
        if nd and cap:
            def gap(gc: str) -> str:
                q = f"((1+{gc})/(1+{V(r)}))"
                return (f'IF(AND(ISNUMBER({gc}),ISNUMBER({V(s0)}),ISNUMBER({V(mg)}),ISNUMBER({V(r)}),ISNUMBER({V(tgc)}),ISNUMBER({V(nd)}),'
                        f'ISNUMBER({V(cap)})),IF({V(r)}>{V(tgc)},{V(s0)}*{V(mg)}*(IF(ABS({q}-1)<1E-12,{DCF_YEARS},{q}*(1-{q}^{DCF_YEARS})/(1-{q}))'
                        f'+{q}^{DCF_YEARS}*(1+{V(tgc)})/({V(r)}-{V(tgc)}))-{V(nd)}-{V(cap)},""),"")')
            result = self.workings(gap, "the sales growth a year for ten years today's market value needs (the DCF sheet's inputs)")
        row = self._lead(sh, row, "Sales growth a year for ten years that today's market value needs", result,
                         "At the margin, discount rate and terminal growth above; worked out on the Workings sheet. n.m. where no growth from "
                         "-50% to 100% a year makes it add up; blank until every input above has a figure.")
        res = self.search_cell
        row = self._delivered(sh, row, "sales", "Sales growth")
        row += 1
        row = self._section(sh, row, "The arithmetic year by year, on the inputs above")
        row, g_inp = self._inputs(sh, row, [("Sales growth a year, years 1 to 10", "g", None, f'IF(ISNUMBER({res}),{res},"")', PCT,
                                             "the growth today's market value needs (above), so the arithmetic opens on today's market value; "
                                             "type your own to see where it goes")])
        g = g_inp["g"]
        self.blank_words[(sh.name, _row_of(g))] = ("No growth from -50% to 100% a year makes the arithmetic give today's market value at these inputs, "
                                        "so it starts blank: type a growth to see the arithmetic.")
        row += 1
        for i, t in enumerate(["Year", "Sales", "Free cash flow", "Discount factor", "Present value"]):
            sh.set(row, 1 + i, t, S_HEAD_L if i == 0 else S_HEAD)
        row += 1
        first = row
        ok = f"AND(ISNUMBER({s0}),ISNUMBER({g}),ISNUMBER({mg}),ISNUMBER({r}))"
        for t in range(1, DCF_YEARS + 1):
            sh.set(row, 1, f"Year {t}", S_LABEL)
            prev = s0 if t == 1 else X.ref(row - 1, 2)
            sh.set(row, 2, None, X.Style(fmt=MONEY), formula=f'IF({ok},{prev}*(1+{g}),"")')
            sh.set(row, 3, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER({X.ref(row, 2)}),{X.ref(row, 2)}*{mg},"")')
            sh.set(row, 4, None, X.Style(fmt=FACTOR), formula=f'IF(ISNUMBER({r}),1/(1+{r})^{t},"")')
            sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(AND(ISNUMBER({X.ref(row, 3)}),ISNUMBER({X.ref(row, 4)})),{X.ref(row, 3)}*{X.ref(row, 4)},"")')
            row += 1
        lastr = row - 1
        sh.set(row, 1, "Present value of years 1 to 10", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(COUNT(E{first}:E{lastr})={DCF_YEARS},SUM(E{first}:E{lastr}),"")')
        pv10 = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Cash flow after year 10, at year 10", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY),
               formula=f'IF(AND(ISNUMBER(C{lastr}),ISNUMBER({r}),ISNUMBER({tgc})),IF({r}>{tgc},C{lastr}*(1+{tgc})/({r}-{tgc}),"n.m."),"")')
        tv = X.ref(row, 5, True)
        self.note(sh, row, 7, ["Year ten's free cash flow grown once at the terminal growth, over the discount rate less that growth; n.m. "
                               "unless the discount rate is above the terminal growth."], to=8)
        row += 1
        sh.set(row, 1, "Its present value", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(AND(ISNUMBER({tv}),ISNUMBER(D{lastr})),{tv}*D{lastr},"")')
        pvtv = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Enterprise value from the arithmetic", S_LABEL_B)
        sh.set(row, 5, None, X.Style(fmt=MONEY, bold=True), formula=f'IF(AND(ISNUMBER({pv10}),ISNUMBER({pvtv})),{pv10}+{pvtv},"")')
        ev = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Less net debt (from the table above)", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=_link_f(nd) if nd else None)
        ndc = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Equity from the arithmetic on the inputs above", S_LABEL_B)
        sh.set(row, 5, None, X.Style(fmt=MONEY, bold=True), formula=f'IF(AND(ISNUMBER({ev}),ISNUMBER({ndc})),{ev}-{ndc},"")')
        eq = X.ref(row, 5, True)
        row += 1
        row = self._per_share(sh, row, eq, at)

        def equity(rr: str, tt: str) -> str:
            q = f"((1+{g})/(1+{rr}))"
            return (f"({s0}*{mg}*(IF(ABS({q}-1)<1E-12,{DCF_YEARS},{q}*(1-{q}^{DCF_YEARS})/(1-{q}))+{q}^{DCF_YEARS}*(1+{tt})/({rr}-{tt}))-{nd})")
        if nd:
            row = self._nearby(sh, row, "Around your inputs", self._when((s0, mg, g, nd), equity), r, tgc, at)
        return row

    @staticmethod
    def _when(cells: tuple, equity):
        """`equity` as a formula that is a number only while every cell it stands on is one (a blank assumption blanks the table)."""
        ready = ",".join(f"ISNUMBER({c})" for c in cells)
        return lambda rr, tt: f'IF(AND({ready}),{equity(rr, tt)},"")'

    def _per_share(self, sh: X.Sheet, row: int, eq: str, at: dict) -> int:
        sh.set(row, 1, f"Today's market value ({self.unit}), for reference", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=_link_f(at["cap"]) if at.get("cap") else None)
        row += 1
        cap, close = at.get("cap"), at.get("close")
        sh.set(row, 1, f"A share, from the arithmetic on the inputs above ({self.px})", S_LABEL_B)
        # rel207: by today's market value a share (the close), never over the statements' share count: that one is net profit over EPS, the
        # year's average (HDFC Bank opened at 842.94 against a close of 876.45)
        sh.set(row, 5, None, S_OUT.but(fmt=PRICE), formula=(f'IF(AND(ISNUMBER({eq}),ISNUMBER({cap}),ISNUMBER({close}),{cap}>0),{eq}/{cap}*{close},"")'
                                                            if cap and close else None))
        self.value_cell = X.ref(row, 5)
        self.note(sh, row, 7, ["The equity above over today's market value, times the last close: arithmetic on the inputs above, not a value "
                               "StratLab puts on the share. At the growth today's market value needs, it is the last close."], to=8)
        row += 1
        sh.set(row, 1, f"Last close ({self.px}), for reference", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=PRICE), formula=_link_f(at["close"]))
        return row + 2

    def book_block(self, sh: X.Sheet, row: int, at: dict) -> int:
        row = self._section(sh, row, "What today's market value assumes, by book value")
        self.note(sh, row, 1, ["For a lender or an insurer, whose cash flows are its business: today's market value set equal to today's book "
                               "value and what the book earns above the cost of equity for ten years and after, discounted (a residual-income "
                               "arithmetic): the book value growth a year that makes the two add up at the return on equity, cost of equity and "
                               "terminal growth below, beside the growth the company delivered. Arithmetic on today's price, not a forecast: "
                               "StratLab puts no value on the share."], to=8)
        row += 1
        tg, tg_words = TERMINAL.get(self.region, TERMINAL["IN"])
        last = C0 + len(self.years) - 1
        nw0 = self.a("bs", "net_worth", last, True)
        roe5 = self.at.get(("g", "roe_5y"))
        items = [("Book value today (net worth)", "b0", None, _link_f(nw0) if nw0 else None, MONEY, f"the latest year's net worth ({self.years[-1]})"),
                 ("Return on equity", "roe", None, _link_f(f"{X.quoted(roe5[0])}!{X.ref(roe5[1], C0, True)}") if roe5 else None, PCT,
                  "the company's own return on equity, the average of the last five years, from the Ratios sheet"),
                 ("Cost of equity (discount rate)", "r", DISCOUNT_START, None, PCT, "12%, the middle of the deck's three discount rates"),
                 ("Terminal growth after year 10", "tg", tg, None, PCT, tg_words)]
        row, inp = self._inputs(sh, row, items if self.assumes else self._own(items))
        for key, fmt in (("b0", MONEY), ("roe", PCT)):
            if sh.cells[(_row_of(inp[key]), 2)].formula is None:
                sh.set(_row_of(inp[key]), 2, None, X.Style(fmt=fmt, color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom", align="right"))
        row += 1
        b0, roe, r, tgc = inp["b0"], inp["roe"], inp["r"], inp["tg"]
        V = lambda ref: f"{X.quoted(sh.name)}!{ref}"  # noqa: E731
        cap = at.get("cap")
        result = None
        if cap:
            def gap(gc: str) -> str:
                q = f"((1+{gc})/(1+{V(r)}))"
                return (f'IF(AND(ISNUMBER({gc}),ISNUMBER({V(b0)}),ISNUMBER({V(roe)}),ISNUMBER({V(r)}),ISNUMBER({V(tgc)}),ISNUMBER({V(cap)})),'
                        f'IF({V(r)}>{V(tgc)},{V(b0)}+({V(roe)}-{V(r)})*{V(b0)}/(1+{V(r)})*IF(ABS({q}-1)<1E-12,{DCF_YEARS},(1-{q}^{DCF_YEARS})/(1-{q}))'
                        f'+({V(roe)}-{V(r)})*{V(b0)}*{q}^{DCF_YEARS}/({V(r)}-{V(tgc)})-{V(cap)},""),"")')
            result = self.workings(gap, "the book value growth a year for ten years today's market value needs (the DCF sheet's inputs)")
        row = self._lead(sh, row, "Book value growth a year for ten years that today's market value needs", result,
                         "At the return on equity, cost of equity and terminal growth above; worked out on the Workings sheet. n.m. where no "
                         "growth from -50% to 100% a year makes it add up (a return on equity close to the cost of equity leaves growth "
                         "adding nothing); blank until every input above has a figure.")
        res = self.search_cell
        row = self._delivered(sh, row, "net_worth", "Book value growth")
        row += 1
        row = self._section(sh, row, "The arithmetic year by year, on the inputs above")
        row, g_inp = self._inputs(sh, row, [("Book value growth a year, years 1 to 10", "g", None, f'IF(ISNUMBER({res}),{res},"")', PCT,
                                             "the growth today's market value needs (above), so the arithmetic opens on today's market value; "
                                             "type your own to see where it goes")])
        g = g_inp["g"]
        self.blank_words[(sh.name, _row_of(g))] = ("No growth from -50% to 100% a year makes the arithmetic give today's market value at these inputs, "
                                        "so it starts blank: type a growth to see the arithmetic.")
        row += 1
        for i, t in enumerate(["Year", "Book value at the start", "Profit (return on equity)", "Above the cost of equity", "Present value"]):
            sh.set(row, 1 + i, t, S_HEAD_L if i == 0 else S_HEAD)
        sh.heights[row] = 30
        row += 1
        first = row
        ok = f"AND(ISNUMBER({b0}),ISNUMBER({g}),ISNUMBER({roe}),ISNUMBER({r}))"
        for t in range(1, DCF_YEARS + 1):
            sh.set(row, 1, f"Year {t}", S_LABEL)
            sh.set(row, 2, None, X.Style(fmt=MONEY), formula=f'IF({ok},{b0}*(1+{g})^{t - 1},"")')
            sh.set(row, 3, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER({X.ref(row, 2)}),{X.ref(row, 2)}*{roe},"")')
            sh.set(row, 4, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER({X.ref(row, 2)}),{X.ref(row, 2)}*({roe}-{r}),"")')
            sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER({X.ref(row, 4)}),{X.ref(row, 4)}/(1+{r})^{t},"")')
            row += 1
        lastr = row - 1
        sh.set(row, 1, "Present value of years 1 to 10", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(COUNT(E{first}:E{lastr})={DCF_YEARS},SUM(E{first}:E{lastr}),"")')
        pv10 = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Book value after year 10", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER(B{lastr}),B{lastr}*(1+{g}),"")')
        b10 = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Return above the cost of equity after year 10, at year 10", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY),
               formula=f'IF(AND(ISNUMBER({b10}),ISNUMBER({tgc})),IF({r}>{tgc},{b10}*({roe}-{r})/({r}-{tgc}),"n.m."),"")')
        tv = X.ref(row, 5, True)
        self.note(sh, row, 7, ["Year eleven's return above the cost of equity, over the cost of equity less the terminal growth; n.m. unless "
                               "the cost of equity is above the terminal growth."], to=8)
        row += 1
        sh.set(row, 1, "Its present value", S_LABEL)
        sh.set(row, 5, None, X.Style(fmt=MONEY), formula=f'IF(ISNUMBER({tv}),{tv}/(1+{r})^{DCF_YEARS},"")')
        pvtv = X.ref(row, 5, True)
        row += 1
        sh.set(row, 1, "Equity from the arithmetic on the inputs above", S_LABEL_B)
        sh.set(row, 5, None, X.Style(fmt=MONEY, bold=True), formula=f'IF(AND(ISNUMBER({b0}),ISNUMBER({pv10}),ISNUMBER({pvtv})),{b0}+{pv10}+{pvtv},"")')
        eq = X.ref(row, 5, True)
        row += 1
        row = self._per_share(sh, row, eq, at)

        def equity(rr: str, tt: str) -> str:
            q = f"((1+{g})/(1+{rr}))"
            return (f"({b0}+({roe}-{rr})*{b0}/(1+{rr})*IF(ABS({q}-1)<1E-12,{DCF_YEARS},(1-{q}^{DCF_YEARS})/(1-{q}))"
                    f"+({roe}-{rr})*{b0}*{q}^{DCF_YEARS}/({rr}-{tt}))")
        return self._nearby(sh, row, "Around your inputs", self._when((b0, roe, g), equity), r, tgc, at)

    def workings(self, gap, what: str) -> str:
        """The search for the growth that makes the arithmetic give today's market value, on a sheet of its own (Workings): the range from
        -50% to 100% a year halved STEPS times, keeping the half where the gap changes sign. Returns the result cell, as another sheet names
        it."""
        sh = self.book.sheet("Workings", "A5A5A5")
        self.title(sh, f"{self.h.name} ({self.h.symbol}): workings",
                   f"How the DCF sheet finds {what}: the gap is the arithmetic less today's market value, at a growth; the range below is "
                   f"halved {STEPS} times, keeping the half where the gap changes sign. Nothing here is an input.", 6)
        for c, w in zip(range(1, 7), (10, 14, 14, 14, 20, 20)):
            sh.width(c, w)
        for i, t in enumerate(["Step", "Low", "High", "Middle", "Gap at the low end", "Gap at the middle"]):
            sh.set(4, 1 + i, t, S_HEAD_L if i == 0 else S_HEAD)
        sh.heights[4] = 30
        sh.freeze = (4, 0)
        row = first = FIRST
        for k in range(STEPS):
            sh.set(row, 1, k + 1, X.Style(fmt="0", align="left", color=MUTED))
            if k == 0:
                sh.set(row, 2, SEARCH[0], X.Style(fmt=PCT2, color=MUTED))
                sh.set(row, 3, SEARCH[1], X.Style(fmt=PCT2, color=MUTED))
            else:
                p = row - 1
                keep = f"AND(ISNUMBER(E{p}),ISNUMBER(F{p}))"
                sh.set(row, 2, None, X.Style(fmt=PCT2, color=MUTED), formula=f'IF({keep},IF(SIGN(E{p})*SIGN(F{p})<=0,B{p},D{p}),"")')
                sh.set(row, 3, None, X.Style(fmt=PCT2, color=MUTED), formula=f'IF({keep},IF(SIGN(E{p})*SIGN(F{p})<=0,D{p},C{p}),"")')
            sh.set(row, 4, None, X.Style(fmt="0.0000%", color=MUTED), formula=f'IF(AND(ISNUMBER(B{row}),ISNUMBER(C{row})),(B{row}+C{row})/2,"")')
            sh.set(row, 5, None, X.Style(fmt=MONEY, color=MUTED), formula=gap(f"B{row}"))
            sh.set(row, 6, None, X.Style(fmt=MONEY, color=MUTED), formula=gap(f"D{row}"))
            row += 1
        row += 1
        lo0, hi0 = gap(f"B{first}"), gap(f"C{first}")
        sh.set(row, 1, "The growth found", S_LABEL_B)
        sh.merges.append(f"A{row}:C{row}")
        sh.set(row, 4, None, S_OUT.but(fmt=PCT2, align="right"),
               formula=f'IF(AND(ISNUMBER({lo0}),ISNUMBER({hi0})),IF(SIGN({lo0})*SIGN({hi0})>0,"n.m.",D{row - 2}),"")')
        self.note(sh, row, 5, ["n.m. when the gap has the same sign at both ends of the range: no growth in it makes the arithmetic add up."],
                  to=6)
        return f"{X.quoted(sh.name)}!{X.ref(row, 4, True)}"

    # ---------- cover and sources ----------
    def sources_sheet(self) -> None:
        sh = self.book.sheet("Sources", "7F7F7F")
        self.title(sh, f"{self.h.name} ({self.h.symbol}): where each figure comes from",
                   "Every stored figure this workbook prints, with its period, the kind of source, its reference and the day it was read. "
                   "Worked-out cells are formulas: their inputs are these.", 9)
        heads = ["Sheet", "Line", "Period", "Value", "Unit", "Source", "Reference", "As of", "Note"]
        for i, t in enumerate(heads):
            sh.set(4, 1 + i, t, S_HEAD_L)
        sh.freeze = (4, 0)
        for c, w in zip(range(1, 10), (18, 44, 24, 14, 12, 72, 52, 13, 50)):
            sh.width(c, w)
        row = FIRST
        for s in self.sources:
            for i, v in enumerate(s):
                if i == 3:
                    sh.set(row, 4, v if isinstance(v, (int, float)) else None, X.Style(fmt="#,##0.####;[Red]-#,##0.####"))
                else:
                    sh.set(row, 1 + i, public_text(str(v)) if v not in (None, "") else None, S_LABEL)
            row += 1

    def cover_sheet(self) -> None:
        sh = self.book.sheet("Cover", NAVY)
        sh.grid = False
        sh.width(1, 3)
        sh.width(2, 34)
        sh.width(3, 90)
        h, m = self.h, self.m
        sh.set(2, 2, public_text(f"{h.name} ({h.symbol})"), S_TITLE.but(size=18))
        sh.heights[2] = 28
        sh.set(3, 2, "A company model in Excel, from StratLab's stored filings: the figures its deck is drawn from.", S_SUB)
        row = 5
        sh.set(row, 2, "The company", S_SECTION)
        sh.style(row, 3, S_SECTION)
        row += 1
        fam = L_SEC.family_word(h.family, h.region) if h.family else ""
        facts = [("Market", (f"{h.exchange}, " if h.exchange else "") + ("India" if self.region == "IN" else "United States")),
                 ("Industry family (how its figures are read)", fam[:1].upper() + fam[1:] if fam else "Not placed in a family"),
                 ("Basis", f"{(h.basis or 'consolidated').capitalize()} statements" + (f": {h.basis_note}" if h.basis_note else "")),
                 ("Amounts in", f"{self.unit}; a share's figures in {self.px}"),
                 ("Prices as of", _day(h.prices_as_of)), ("Figures as of", _day(h.figures_as_of)),
                 ("Latest filing read", _day(h.latest_filing_at)), ("Model built", _day(h.built_at)),
                 ("Years and quarters", f"{len(self.years)} year-ends ({self.years[0]} to {self.years[-1]}), {len(m.quarterly.quarters[-QUARTERS_MAX:])} quarters"
                  if self.years else "No years stored")]
        for k, v in facts:
            sh.set(row, 2, k, S_LABEL_B)
            sh.set(row, 3, public_text(v) if v else "–", S_TEXT.but(valign="center"))
            row += 1
        row += 1
        sh.set(row, 2, "The sheets", S_SECTION)
        sh.style(row, 3, S_SECTION)
        row += 1
        sheets = [("Annual P&L", "Profit and loss a year, as filed."), ("Balance sheet", "What it owns and owes at each year's end, with the totals "
                                                                                          "worked out."),
                  ("Cash flow", "Cash from operations, investing and financing a year; capex and free cash flow."),
                  ("Quarters", "The stored quarters, with the net margin and the change on the year as formulas."),
                  ("Ratios", "Every ratio as a live formula over the statement cells, and growth compounded over 3, 5 and 10 years."),
                  ("Industry measures", "The family's own measures as the deck's industry page shows them, with every stored period."),
                  ("Valuation", "Today's price and multiples beside their month-end history"
                   + ("; what today's price assumes: the deck's arithmetic, on inputs you can change." if self.assumes else ".")),
                  ("DCF", "Value it yourself by discounted " + ("book value" if self.book_based else "cash flow") + ": the filed figures are "
                   "filled in, " + ("the assumptions are yours to change" if self.assumes else "the assumptions are blank yellow cells for you to fill")
                   + ", and the growth today's market value needs stands beside the growth delivered."),
                  ("Workings", "How the DCF sheet finds the growth today's market value needs, step by step."),
                  ("Sources", "Where each figure comes from: the kind of source, its reference and the day it was read.")]
        for k, v in sheets:
            sh.set(row, 2, k, S_LABEL_B.but(valign="top"))
            sh.set(row, 3, v, S_TEXT.but(valign="top"))
            fit(sh, row, v, 90)
            row += 1
        row += 1
        sh.set(row, 2, "How to read it", S_SECTION)
        sh.style(row, 3, S_SECTION)
        row += 1
        how = [("Blank on grey", "Not in the stored filings, or does not apply: the row's note says which. Never a zero."),
               ("n.m.", "Not meaningful: a ratio over a nil or negative figure, or a growth rate from a loss or a tiny base."),
               ("Red", "A negative number."),
               ("Italic labels", "Worked out by a formula over the cells it names; change a figure and it follows."),
               ("Blue on yellow", "An input you can change (Valuation, DCF): each says the stated figure it starts at." if self.assumes
                else "Yours to fill or change (DCF): each says what it is, with the company's own record beside it."),
               ("Percentages", "Held as Excel percentages (12.5% is 0.125), so formulas use them as they are.")]
        for k, v in how:
            sh.set(row, 2, k, S_LABEL_B if k != "Blue on yellow" else X.Style(bold=True, color=INPUT_BLUE, fill=INPUT_FILL))
            sh.set(row, 3, v, S_TEXT)
            row += 1
        from .sections import closing
        gaps = []
        seen = set()
        for g in m.data_gaps:
            if g.section in closing.OWN_TABLES:          # the industry's measures: each with why on its own sheet
                continue
            t = closing._plain(public_text(g.what))       # the deck's method page's words for a gap (no figure, none of the banned words)
            if not t:
                continue
            t = closing._cut(t, 160)
            why = closing.GAP_WORDS.get(g.why, "")
            line = t[:1].upper() + t[1:] + ("" if not why or why.lower() in t.lower() else f": {why}") + "."
            if line not in seen:
                seen.add(line)
                gaps.append(line)
        if gaps:
            row += 1
            sh.set(row, 2, "Not in the stored filings yet", S_SECTION)
            sh.style(row, 3, S_SECTION)
            row += 1
            for t in gaps[:GAPS_MOST]:
                sh.set(row, 3, t, S_NOTE)
                fit(sh, row, t, 90)
                row += 1
            if len(gaps) > GAPS_MOST:
                sh.set(row, 3, f"And {len(gaps) - GAPS_MOST} more of the same kind: the deck's method page lists them.", S_NOTE)
                row += 1
        row += 1
        sh.set(row, 2, "Please note", S_LABEL_B.but(valign="top"))
        sh.set(row, 3, DISCLAIMER + " The valuation sheet's arithmetic is on stated inputs you can change: not a forecast.", S_TEXT)
        fit(sh, row, DISCLAIMER + " The valuation sheet's arithmetic is on stated inputs you can change: not a forecast.", 90)

    def build(self) -> X.Book:
        cover = self.cover_sheet
        cover()                                  # first in the workbook
        self.pl_sheet()
        self.bs_sheet()
        self.cf_sheet()
        self.quarters_sheet()
        self.ratios_sheet()
        self.measures_sheet()
        self.valuation_sheet()
        self.dcf_sheet()
        self.sources_sheet()
        self.blank_inputs()
        return self.book

    def blank_inputs(self) -> None:
        """An input whose stated starting figure is not stored for the company (no free cash flow filed, no P/E on a loss) says so beside
        it, never a starting figure it does not have: the arithmetic waits for the reader's own."""
        if not self.input_rows:
            return
        ev = X.Evaluator(self.book)
        for name, row in self.input_rows:
            if ev.cell(name, row, 2) in (None, ""):
                self.book.get(name).cells[(row, 4)].value = self.blank_words.get((name, row), "Not stored for the company, so it starts blank: type a figure here to "
                                                                     "see the arithmetic; until then the outputs are blank.")


def sh_cells_text(book: X.Book, at: tuple[str, int], col: int) -> str:
    """The text in a cell of another sheet ("Mar 2021", the start of a growth window), "" when none."""
    sh = book.get(at[0])
    c = sh.cells.get((at[1], col)) if sh is not None else None
    return str(c.value) if c is not None and isinstance(c.value, str) else ""


def fit(sh: X.Sheet, row: int, text: str, width: float) -> None:
    """The row's height for `text` wrapped in a column `width` characters wide (about 1.1 characters of text a width unit), never lower
    than another cell of the row already asked for."""
    lines = max(1, -(-len(text) // max(10, int(width * 1.1))))
    if lines > 1:
        sh.heights[row] = max(sh.heights.get(row, 0), min(409, 15 * lines + 2))


# ---------- formula pieces ----------
def _row_of(cell: str) -> int:
    return int(re.sub(r"[^0-9]", "", cell))


def _sum_if_all(refs: list[str | None]) -> str | None:
    if any(r is None for r in refs):
        return None
    bare = [r.lstrip("-") for r in refs]
    return f'IF(AND({",".join(f"ISNUMBER({b})" for b in bare)}),{"+".join(refs).replace("+-", "-")},"")'


def _div_f(a: str | None, b: str | None) -> str | None:
    """a over b: blank where either is not stated, n.m. where b is nil or negative (model/ratios._div)."""
    if a is None or b is None:
        return None
    return f'IF(OR(NOT(ISNUMBER({a})),NOT(ISNUMBER({b}))),"",IF({b}<=0,"n.m.",{a}/{b}))'


def _fcf_e(fcf: str | None, cfo: str | None, capex: str | None) -> str | None:
    if fcf and cfo and capex:
        return f'IF(ISNUMBER({fcf}),{fcf},IF(AND(ISNUMBER({cfo}),ISNUMBER({capex})),{cfo}-{capex},""))'
    if fcf:
        return fcf
    if cfo and capex:
        return f'IF(AND(ISNUMBER({cfo}),ISNUMBER({capex})),{cfo}-{capex},"")'
    return None


def _yoy_f(now: str | None, before: str | None) -> str | None:
    """The change on a period before: blank where either is not stated, n.m. from a loss or nil base (model/ratios.yoy)."""
    if now is None or before is None:
        return None
    return f'IF(OR(NOT(ISNUMBER({now})),NOT(ISNUMBER({before}))),"",IF({before}<=0,"n.m.",{now}/{before}-1))'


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
