"""wb211: a theme as an Excel workbook (GET /research/theme-dive/workbook), built from the same ThemeModel its deck and page are served from
(files.workbook_for reads the served dive's model), so a figure in the workbook is the figure on the deck's page. (Before it, the workbook
was a dump of the page's older tables: 63 large component makers beside the deck's 70 in the owner's Automotive file of 24 Dec.)

Sheets, each left out when the model holds nothing for it:
- Cover: the theme, its market and dates, what the file is, the headline figures (links to the Summary's cells) and a link to each sheet.
- Summary by part: a row a part and one for the whole theme, every total, median and count a live formula over the Companies sheet, in named
  ranges (`MEDIAN(IF((Part=$A6)*(Counted="Yes")*ISNUMBER(EBITDA_margin),EBITDA_margin))`), by the model's own rules (model/build,
  model/aggregates): a median over the companies whose figure is a plain one, rounded to two places, "few" under three (docs/refs), a part
  under its floor of companies with no total of its own. A test works every formula out and checks it against docs/refs, id by id.
- Companies: every company counted, part by part, with every figure held. A figure left out of the medians is words in its cell, as the deck
  prints it ("n.m.", "n.a."), so no formula counts it; a figure kept but unusual is a number, said on the sheet of figures to read with care. "Counted" is the reader's to
  change ("No" takes a company out of every sum and median); the row above the headings follows the sheet's filter.
- Valuation, Balance sheets: the range, the count and the median of each measure, part by part, live too.
- Five years: the same companies' revenue and margin for each year (the model's series), with charts; Company years: each company's own.
- Industry measures: the measures of each family the parts are read by (lens/library), their medians and each company's value.
- Figures with care: each flagged figure with its value and why; Listed, not counted: the companies named with a part and why not.
- Sources and method.

Nothing here reads a store or a source or asks the AI: the model only."""
from __future__ import annotations

import re
from datetime import date

from ... import xlsx_book as X
from ...branding import public_text
from ...deckkit.figures import INDIAN_FORMAT
from ...xlsx_styles import (INK, INPUT_BLUE, INPUT_FILL, MUTED, NAVY, S_HEAD, S_HEAD_L, S_LABEL, S_LABEL_B, S_NOTE, S_SECTION, S_STATE, S_SUB, S_TEXT,
                            S_TITLE, fit)
from ...intel.metric_registry import MULTIPLE_MEANS
from ..contracts import ThemeModel
from ..figures import marks
from ..lens import library as LIB
from ..model import aggregates as A
from ..model import build as B
from ..narrative import layer_text as LT
from ..narrative.text import number_word, short_name
from ..universe import part_fit as PF
from . import fmt
from . import refs as R
from .sections import appendix as APP
from .sections import depth, lens
from .sections.base import Ctx, by_revenue, counted_layers, is_lender_layer, theme_margin_key

VERSION = 2                        # bump when what the file prints changes without the model moving (its key in theme_routes)
YES, SEGMENT, NO = "Yes", "Segment only", "No"
MIN_N = R.MEDIAN_MIN_N
CHART_PARTS = 5                    # the largest parts drawn as lines, beside the whole theme (more lines cannot be told apart)
# the chart colours, in fixed order (checked for colour-blind readers); the whole theme's line is dark and thicker
SERIES = ("257DE0", "F47230", "00B894", "F2A600", "EE7FAC")
THEME_LINE, BAR = "1B1F24", "257DE0"
BAR_SOFT = "9DC8F7"

# the figures of a company: (the model's key, the column's heading, the range's name, kind)
MEASURES = (("ebitda", "EBITDA margin", "EBITDA_margin", "pct"), ("net", "Net margin", "Net_margin", "pct"),
            ("roa", "Return on assets (ROA)", "Return_on_assets", "pct"), ("nii_assets", "Net interest income / assets", "NII_to_assets", "pct"),
            ("gnpa", "Gross NPA", "Gross_NPA", "pct"), ("nnpa", "Net NPA", "Net_NPA", "pct"),
            ("roce", "ROCE", "Return_on_capital", "pct"), ("roe", "ROE", "Return_on_equity", "pct"),
            ("pe", "P/E", "PE_ratio", "x"), ("pb", "P/B", "PB_ratio", "x"), ("ev_ebitda", "EV/EBITDA", "EV_to_EBITDA", "x"),
            ("debt_equity", "Debt / equity", "Debt_to_equity", "x"), ("debt_ebitda", "Debt / EBITDA", "Debt_to_EBITDA", "x"),
            ("interest_cover", "Interest cover", "Interest_cover", "x"),
            ("cfo_to_profit", "Cash from operations / profit", "Cash_to_profit", "x"), ("div_yield", "Dividend yield", "Dividend_yield", "pct"),
            ("sales_1y", "Revenue growth, 1 year", "Revenue_growth_1y", "chg"),
            ("sales_3y", "Revenue growth, 3 years, a year", "Revenue_growth_3y", "chg"),
            ("sales_5y", "Revenue growth, 5 years, a year", "Revenue_growth_5y", "chg"),
            ("profit_1y", "Profit growth, 1 year", "Profit_growth_1y", "chg"),
            ("profit_3y", "Profit growth, 3 years, a year", "Profit_growth_3y", "chg"),
            ("profit_5y", "Profit growth, 5 years, a year", "Profit_growth_5y", "chg"),
            ("nii_growth", "Net interest income growth", "NII_growth", "chg"), ("deposit_growth", "Deposit growth", "Deposit_growth", "chg"))
NAME_OF = {k: n for k, _h, n, _kind in MEASURES}
KIND_OF = {k: kind for k, _h, _n, kind in MEASURES}
HEAD_OF = {k: h for k, h, _n, _kind in MEASURES}
SUMMARY = ("ebitda", "roa", "nii_assets", "gnpa", "nnpa", "net", "roce", "roe", "pe", "pb", "ev_ebitda", "debt_equity")
DEBT = ("debt_equity", "debt_ebitda", "interest_cover", "cfo_to_profit")          # a lender's debt is its business: not read this way
MONEY_UNIT = {"IN": "₹ crore", "US": "$ million"}
HEAD_ROW, FIRST = 5, 6             # the Companies sheet's heading row (the row above it follows the filter) and its first company

# why a company is listed and not counted, said of one company (the deck's bands say it of many)
ONE_WHY = {"suppliers": "a supplier to the theme", "customers": "a customer of the theme", "their theme segment is not counted": "its theme segment is not counted",
           "groups that don't file this business's figures apart": "a conglomerate with no filed figure for its segment of the theme",
           **dict(PF.LISTED.values())}

# what a company's place in the theme rests on, the strongest first (l55, the owner: named, never one undifferentiated "confirmed")
EVIDENCE = (("description_quote", "Checked in its own words"), ("filing", "Checked in its own words"), ("segment", "Reported segment"),
            ("owner", "Placed by StratLab"), ("index_list", "The theme's own list only"),
            ("industry_code", "Official industry only"))

PCT = "0.0%;[Red]-0.0%"
CHG = "+0.0%;[Red]-0.0%;0.0%"
TIMES = '0.0"x";[Red]-0.0"x"'
# a chart's own amounts: a cell of words is drawn as nothing, so its nil prints nothing
BAR_MONEY = {"IN": "[>=100000]##\\,##\\,##0;[>0]##,##0;", "US": "#,##0;-#,##0;"}
DASH_STYLE = X.Style(color=MUTED, align="right")
S_TOTAL = X.Style(bold=True, color=INK, border="top")
S_PICK = X.Style(color=INPUT_BLUE, fill=INPUT_FILL, align="center")
S_LINK = X.Style(bold=True, color="1757AC")
S_GROUP = S_HEAD.but(fill="D9E2EE")


def text(v) -> str:
    return public_text(str(v if v is not None else ""))


def money_fmt(region: str, v=None) -> str:
    """Rupees with Indian grouping (the decks' own format), dollars in thousands; a small amount with a decimal, as the deck prints it."""
    if isinstance(v, (int, float)) and 0 < abs(v) < 10:
        return "#,##0.0;[Red]-#,##0.0"
    if isinstance(v, (int, float)) and v < 0:
        return "#,##0;[Red]-#,##0"
    return INDIAN_FORMAT if region == "IN" else "#,##0;[Red]-#,##0"


def day(iso) -> str:
    t = fmt.day(iso)
    return "" if t == fmt.DASH else t


def serial(iso) -> int | None:
    """An ISO day as Excel's date number, so it sorts and filters as a date."""
    try:
        return (date.fromisoformat(str(iso)[:10]) - date(1899, 12, 30)).days
    except (TypeError, ValueError):
        return None


class _Builder:
    def __init__(self, model: ThemeModel, made: date, known: dict | None = None) -> None:
        self.m, self.made, self.known = model, made, known or {}
        self.ctx = Ctx(model=model, kind="analysis")
        self.region = "US" if model.header.region == "US" else "IN"
        self.unit = R._amount_unit(model) or MONEY_UNIT[self.region]
        self.inh = self.unit.replace(" ", "\u00a0")          # in a heading: never broken over two lines
        self.book = X.Book()
        self.layers = [x for x in model.layers if x.members]
        self.names: dict[str, str] = {}                      # a part's id -> its name here: unique, with none of a formula's wildcards
        for x in self.layers:
            base = n = " ".join(text(x.def_.name).replace("*", "×").replace("?", "").replace("~", "-").lstrip("<>=").split()) or "Part"
            k = 2
            while n.lower() in {v.lower() for v in self.names.values()}:
                n, k = f"{base} ({k})", k + 1
            self.names[x.def_.id] = n
        self.own = {x.def_.id for x in counted_layers(self.ctx)}        # parts with medians of their own
        self.syms = [(x, s) for x in self.layers for s in by_revenue(self.ctx, list(x.members))]
        self.amounts = B.counted_amounts(model)
        self.has: list[str] = []                             # the measures with a figure for some company: the Companies sheet's columns
        self.at: dict[tuple[str, str], str] = {}             # (part id | "theme", measure) -> its Summary cell
        self.checks: dict[str, tuple[str, int, int]] = {}    # a model id -> the cell that prints it (sheet, row, column), for the tests
        self.contents: list[tuple[X.Sheet, str]] = []

    # ---------- helpers ----------
    def sheet(self, name: str, tab: str, title: str, sub: str, about: str) -> X.Sheet:
        sh = self.book.sheet(name, tab)
        sh.grid = False
        sh.set(1, 1, text(title), S_TITLE)
        sh.heights[1] = 24
        sh.set(2, 1, text(sub), S_SUB)
        self.contents.append((sh, about))
        return sh

    def company(self, s: str) -> str:
        """A company's name as it is filed; one filed in capitals ("NVIDIA CORP") in ordinary case, as the deck prints it."""
        name = self.m.companies[s].company.name or s
        words = [w for w in name.split() if len(w) > 4]
        from ...deckkit.text import clean_name
        from ...stock_pages import as_written
        # ov r1 ("Dreamfolks Services" on the workbook's sheets, "DreamFolks Services" in the deck): the one table of names companies write their own way
        return text(short_name(name) if words and all(w.isupper() for w in words) else clean_name(as_written(name) or name))

    def evidence(self, s: str) -> str:
        ev = self.m.companies[s].decision.evidence          # (a quote that is not the first names the theme, not the part it stands in)
        kinds = {e.kind for i, e in enumerate(ev) if not i or e.kind != "description_quote"}
        return next((w for k, w in EVIDENCE if k in kinds), "")

    def note(self, sh: X.Sheet, row: int, words: str, to: int, style: X.Style = S_NOTE) -> int:
        """Words across the columns up to `to`, the row tall enough for them to wrap into."""
        w = text(words)
        sh.set(row, 1, w, style)
        if to > 1:
            sh.merges.append(f"A{row}:{X.ref(row, to)}")
        fit(sh, row, w, sum(sh.widths.get(c, 9) for c in range(1, to + 1)))
        return row + 1

    def fmt_of(self, kind: str, v=None) -> str:
        return {"pct": PCT, "chg": CHG, "x": TIMES}.get(kind) or money_fmt(self.region, v)

    def put(self, sh: X.Sheet, row: int, col: int, fv, kind: str, ref: str) -> bool:
        """A company's figure: a number when it is one the medians count, else the words the deck prints for it. True for a number."""
        if fv is not None and fv.usable():
            v = float(fv.value)
            f = self.fmt_of(kind, v)
            sh.set(row, col, v / 100 if kind in ("pct", "chg") else v, X.Style(fmt=f))
            return True
        t = R.display(self.m, ref) if fv is not None else fmt.DASH
        sh.set(row, col, t, DASH_STYLE if t == fmt.DASH else S_STATE)
        return False

    def f(self, name: str, part: str | None) -> str:
        """Which rows a figure of `name` is counted from: the part's (a cell naming it), or every one."""
        return (f"(Part={part})*" if part else "") + f'(Counted="{YES}")*ISNUMBER({name})'

    def med(self, key: str, part: str | None, what: str = "MEDIAN", floor: int = MIN_N, count: str = "", scope: str = "") -> str:
        """A part's median (or lowest, highest) of a measure by the model's rules: "–" with no figure, "few" under three, or under what `enough` asks."""
        name, rows = NAME_OF[key], self.f(NAME_OF[key], part)
        got = f"ROUND({what}(IF({rows},{name})),6)"          # (ov r1: once, where it is shown: rounded here to two decimals, 24.5475 read 24.6x beside the deck's 24.5x)
        inner = f'IF(SUM({rows})=0,"{fmt.DASH}",IF(SUM({rows})<{self.enough(f"{scope}:{key}:median")},"{fmt.TOO_FEW}",{got}))'
        return f'IF({count}<{floor},"{fmt.TOO_FEW}",{inner})' if count and floor > MIN_N else inner

    def live(self, sh: X.Sheet, row: int, col: int, formula: str, code: str, style: X.Style, check: str = "", array: bool = True) -> str:
        at = sh.set(row, col, None, style.but(fmt=code, align="right"), formula=formula, array=array)
        if check:
            self.checked(check, sh.name, row, col)
        return at

    def checked(self, ref: str, sheet: str, row: int, col: int) -> None:
        """Note that a cell prints the model id `ref`, where the model holds it (a part under its floor has no figure of its own there)."""
        base = ref.partition("#")[0]
        if "#m" in ref and not R.usable(self.m, base):
            return                                           # the lowest and highest of fewer than three: few, as their median
        try:
            R.resolve(self.m, ref)
        except R.UnknownRef:
            return
        self.checks.setdefault(ref, (sheet, row, col))

    # ---------- the companies ----------
    def companies(self) -> None:
        m = self.m
        sh = self.sheet("Companies", "2F5597", f"{m.header.name}: every company counted",
                        f"{len(self.syms)} companies, part by part, the largest by revenue first. Amounts in {self.unit}; years as each company files them. "
                        "The formulas on the other sheets read this one.",
                        "Every company counted, its part and every figure held, with filters. The other sheets' formulas read this one.")
        self.co = sh
        figs = {s: (m.companies[s].figures) for _x, s in self.syms}
        value = lambda s, k: R.company_figure(m, s, k)                                    # noqa: E731
        lenders = all(is_lender_layer(self.ctx, x.def_.id) for x in self.layers if x.def_.id in self.own)
        self.has = [k for k, *_ in MEASURES if not (lenders and k in DEBT) and any((fv := value(s, k)) is not None and fv.usable() for _x, s in self.syms)]
        # the amount a total takes for a company, where it is not the company's own (a segment of a conglomerate; a subsidiary in its parent's)
        ownv = lambda s, k: (float(fv.value) if (fv := value(s, k)) is not None and fv.usable() else None)          # noqa: E731
        counted = {(s, i): self.amounts[f"layer:{x.def_.id}"][i].get(s) for x, s in self.syms for i in (0, 1)}
        self.split = [any(counted[(s, i)] != ownv(s, k) for _x, s in self.syms) for i, k in ((0, "revenue"), (1, "cap"))]
        cols = [("Company", "", 40), ("Symbol", "", 14), ("Part", "Part", 40), ("Counted", "Counted", 13), ("Year of the figures", "", 11),
                (f"Revenue ({self.inh})", "Revenue", 13), (f"Market value ({self.inh})", "Market_value", 14)]
        if self.split[0]:
            cols.append(("Revenue in the totals", "Revenue_counted", 13))
        if self.split[1]:
            cols.append(("Market value in the totals", "Market_value_counted", 14))
        lead = len(cols)
        cols += [(HEAD_OF[k], NAME_OF[k], 11.5) for k in self.has]
        tail = len(cols)
        cols += [(f"Last close ({'$' if self.region == 'US' else '₹'})", "", 12), ("Date of the close", "", 13),
                 ("Its place in the theme rests on", "", 38), ("Shown by the filter (1 is yes)", "Shown", 11)]
        n = len(self.syms)
        last = FIRST + n - 1
        for i, (h, name, w) in enumerate(cols):
            c = i + 1
            sh.set(HEAD_ROW, c, h, S_HEAD_L if c <= 3 else S_HEAD)
            sh.width(c, w)
            if name:
                self.book.names[name] = f"{X.quoted(sh.name)}!${X.col_name(c)}${FIRST}:${X.col_name(c)}${last}"
        sh.heights[HEAD_ROW] = 48
        for i, (x, s) in enumerate(self.syms):
            row, mc = FIRST + i, m.companies[s]
            f = figs[s]
            seg = mc.decision.role == "conglomerate_segment"
            sh.set(row, 1, self.company(s), S_LABEL)
            sh.set(row, 2, s, S_LABEL)
            sh.set(row, 3, self.names[x.def_.id], S_LABEL)
            sh.set(row, 4, SEGMENT if seg else YES, S_PICK)
            rev = value(s, "revenue")
            sh.set(row, 5, (rev.period.label if rev is not None else "") or None, X.Style(color=INK, align="center"))
            self.put(sh, row, 6, rev, "amt", f"co:{s}:revenue")
            self.put(sh, row, 7, value(s, "cap"), "amt", f"co:{s}:cap")
            c = 8
            for j in (0, 1):
                if self.split[j]:
                    v = counted[(s, j)]
                    sh.set(row, c, v if v is not None else fmt.DASH, X.Style(fmt=self.fmt_of("amt", v)) if v is not None else DASH_STYLE)
                    c += 1
            for j, k in enumerate(self.has):
                self.put(sh, row, lead + 1 + j, value(s, k), KIND_OF[k], f"co:{s}:{k}")
            px = f.close if f is not None else None
            if px is not None and px.price is not None:
                sh.set(row, tail + 1, px.price, X.Style(fmt="#,##0.00"))
                sh.set(row, tail + 2, serial(px.date), X.Style(fmt="d mmm yyyy", align="right"))
            else:
                sh.set(row, tail + 1, fmt.DASH, DASH_STYLE)
            sh.set(row, tail + 3, self.evidence(s) or fmt.DASH, S_LABEL.but(indent=1, align="left"))
            sh.set(row, tail + 4, None, X.Style(color=MUTED, align="center", fmt="0"), formula=f"SUBTOTAL(103,A{row})")
        # the row above the headings: the companies the filter shows, together
        bold = X.Style(bold=True, color=INK, fill="F4F6F9")
        for c in range(1, len(cols) + 1):
            sh.set(HEAD_ROW - 1, c, None, bold)
        sh.set(HEAD_ROW - 1, 1, "Rows the filter shows: totals, then medians", bold)
        sh.set(HEAD_ROW - 1, 4, None, bold.but(fmt="0", align="center"), formula="SUM(Shown)")
        for c in range(6, lead + 1):
            col = X.col_name(c)
            sh.set(HEAD_ROW - 1, c, None, bold.but(fmt=self.fmt_of("amt"), align="right"), formula=f"SUBTOTAL(109,{col}{FIRST}:{col}{last})")
        for j, k in enumerate(self.has):
            name = NAME_OF[k]
            rows = f"(Shown=1)*{self.f(name, None)}"
            self.live(sh, HEAD_ROW - 1, lead + 1 + j, f'IF(SUM({rows})=0,"{fmt.DASH}",ROUND(MEDIAN(IF({rows},{name})),6))',
                      self.fmt_of(KIND_OF[k]), bold)
        sh.set(3, 1, "Blue on yellow is yours to change: set Counted to No and the company leaves every total and median. Words in a figure's cell "
                     "(n.m., n.a., a mark) are left out of the medians.", S_SUB)
        sh.filter = f"A{HEAD_ROW}:{X.ref(last, len(cols))}"
        sh.freeze = (HEAD_ROW, 1)
        sh.repeat = (HEAD_ROW, HEAD_ROW)
        sh.pick.append((f"D{FIRST}:D{last}", [YES, SEGMENT, NO]))

    # ---------- the parts ----------
    def rows_of(self, layers) -> list[tuple]:
        """[(part id | "theme", the name its row prints)]: the parts, then the whole theme."""
        return [(x.def_.id, self.names[x.def_.id]) for x in layers] + [("theme", "The whole theme")]

    def scope(self, lid: str) -> str:
        return "theme" if lid == "theme" else f"layer:{lid}"

    def enough(self, ref: str) -> int:
        """The companies a median needs in the file: MIN_N, or (Release 236) half the group where those found are a small part of it by size
        (refs.thin): the sheet says "few" with the pages, and shows the median once enough companies have a figure. (ov r1, US Telecom: the
        industry's own measures followed it and the parts' medians did not, so the file gave a ROE of 22.2% where the deck says few.)"""
        a = self.m.aggregates.get(ref)
        return max(MIN_N, (int(a.of) + 1) // 2) if a is not None and a.n >= MIN_N and R.thin(self.m, a) else MIN_N

    def floor(self, lid: str) -> int:
        return 0 if lid == "theme" else next(x.def_.min_members for x in self.layers if x.def_.id == lid)

    def total(self, which: int, part: str | None, lid: str) -> str:
        """A part's revenue (0) or market value (1): the companies not set to No, whatever their number (rel236: a sum needs no floor)."""
        # ov r1 (Indian airlines: a part's market value of ₹1,370 cr, the largest airline having none stored): what the deck leaves unsaid, the file does too
        a = self.m.aggregates.get(f"{self.scope(lid)}:{('revenue', 'cap')[which]}:sum")
        if a is not None and a.value is None and any(self.amounts[self.scope(lid)][which].values()):
            return f'"{fmt.DASH}"'
        name = (("Revenue_counted", "Market_value_counted") if self.split[which] else ("Revenue", "Market_value"))[which]
        got = f'SUMIFS({name},{f"Part,{part}," if part else ""}Counted,"<>{NO}")'
        if lid == "theme" and self.twice[which]:
            got = f"{got}-{self.twice_at[which]}"
        return f'IF({got}=0,"{fmt.DASH}",{got})'

    def shown(self, keys) -> list[str]:
        """The measures of `keys` with a median for the theme or one of its parts."""
        scopes = ["theme"] + [f"layer:{i}" for i in self.own]
        return [k for k in keys if k in self.has and any(R.usable(self.m, f"{s}:{k}:median") for s in scopes)]

    def summary(self) -> None:
        m = self.m
        lenders = {x.def_.id for x in self.layers if is_lender_layer(self.ctx, x.def_.id)}
        makers = any(i not in lenders for i in self.own)
        keys = self.shown([k for k in SUMMARY if k != "debt_equity" or makers])
        sh = self.sheet("Summary by part", NAVY, f"{m.header.name}: the parts side by side",
                        f"Every figure here is a formula over the Companies sheet; amounts in {self.unit}, medians of the companies that have the figure.",
                        "Each part's companies, revenue, market value and medians, and the whole theme's: live formulas over the Companies sheet.")
        self.sm = sh
        sh.one_page = True
        heads = ["Part", "Companies counted", f"Revenue ({self.inh})", "Share of revenue", f"Market value ({self.inh})", "Share of market value"]
        heads += [f"{HEAD_OF[k]}, median" for k in keys]
        for i, w in enumerate([46, 12, 14, 12, 15, 12] + [11.5] * len(keys)):
            sh.width(i + 1, w)
        for i, h in enumerate(heads):
            sh.set(4, i + 1, h, S_HEAD if i else S_HEAD_L)
        sh.heights[4] = 64
        sh.freeze = (4, 1)
        rows = self.rows_of(self.layers)
        # a stake held across two parts is counted in both parts' market values and once in the theme's: the difference is a line of its own
        self.twice = [round(sum(sum(self.amounts[f"layer:{x.def_.id}"][i].values()) for x in self.layers) - sum(self.amounts["theme"][i].values()), 4)
                      for i in (0, 1)]
        self.twice = [t if abs(t) > 0.01 else 0.0 for t in self.twice]
        end = 5 + len(rows) - 1                              # the whole theme's row
        self.twice_at = {}
        if any(self.twice):
            end += 1
            sh.set(end - 1, 1, "Held twice across parts, taken out", S_LABEL)
            for i, c in ((0, 3), (1, 5)):
                if self.twice[i]:
                    self.twice_at[i] = X.ref(end - 1, c, True)
                    sh.set(end - 1, c, self.twice[i], X.Style(fmt=self.fmt_of("amt", self.twice[i])))
        for j, (lid, name) in enumerate(rows):
            row = end if lid == "theme" else 5 + j
            whole = lid == "theme"
            st = S_TOTAL if whole else S_LABEL
            part, sc = (None if whole else f"$A{row}"), self.scope(lid)
            sh.set(row, 1, name, st)
            cnt = f'COUNTIFS({f"Part,{part}," if part else ""}Counted,"<>{NO}")'
            self.live(sh, row, 2, cnt, "#,##0", st, f"{sc}:members:count", array=False)
            for i, c, key in ((0, 3, "revenue"), (1, 5, "cap")):
                self.live(sh, row, c, self.total(i, part, lid), self.fmt_of("amt"), st, f"{sc}:{key}:sum", array=False)
                a, b = X.ref(row, c), f"{X.col_name(c)}${end}"
                self.live(sh, row, c + 1, f'IF(AND(ISNUMBER({a}),ISNUMBER({b})),{a}/{b},"{fmt.DASH}")', PCT, st, array=False)
            for i, k in enumerate(keys):
                c = 7 + i
                if k in DEBT and lid in lenders:
                    sh.set(row, c, "n.a.", S_STATE)          # a lender's debt is its business
                else:
                    self.live(sh, row, c, self.med(k, part, floor=self.floor(lid), count=f"$B{row}", scope=sc), self.fmt_of(KIND_OF[k]), st, f"{sc}:{k}:median")
                self.at[(lid, k)] = X.ref(row, c)
            for k, c in (("count", 2), ("revenue", 3), ("cap", 5)):
                self.at[(lid, k)] = X.ref(row, c)
        if len(self.layers) > 1:
            sh.bars += [(f"D5:D{4 + len(self.layers)}", BAR_SOFT), (f"F5:F{4 + len(self.layers)}", BAR_SOFT)]
        row, wide = end + 2, min(6 + len(keys), 12)
        cap = m.aggregates.get("theme:cap:sum")
        if cap is not None and not cap.complete:
            miss = [self.company(s) for s in cap.extra.get("missing_top") or [] if s in m.companies]
            row = self.note(sh, row, "The market value total is incomplete: no market value is stored for "
                            + (", ".join(miss[:4]) if miss else "a large company") + ", so shares of it run high.", wide)
        if any(x.def_.id not in self.own for x in self.layers):
            row = self.note(sh, row, LT.no_median(m, "its totals (few)")[:-1] + ": its companies are in the whole theme's.", wide)
        row = self.note(sh, row, "few: fewer than three companies have the figure, or a few that are a small part of their group, so no median is given. "
                        + ("n.a.: the measure does not apply (a lender's debt is its business). " if lenders and "debt_equity" in keys else "")
                        + "–: not stored, or a market value that would leave out the part's largest companies. How each is built is on Sources and method.", wide)
        # how many companies each median is over, below
        row += 1
        sh.set(row, 1, "How many companies each median is over", S_SECTION)
        for c in range(2, 7 + len(keys)):
            sh.style(row, c, S_SECTION)
        for lid, name in rows:
            row += 1
            whole = lid == "theme"
            st = S_TOTAL if whole else S_LABEL
            sh.set(row, 1, name, st)
            if whole:
                for c in range(2, 7):
                    sh.set(row, c, None, st)
            for i, k in enumerate(keys):
                if k in DEBT and lid in lenders:
                    sh.set(row, 7 + i, "n.a.", S_STATE)
                else:
                    self.live(sh, row, 7 + i, f"SUM({self.f(NAME_OF[k], None if whole else f'$A{row}')})", "#,##0", st, f"{self.scope(lid)}:{k}:median#n")
        if len(self.layers) > 1:
            last = 4 + len(self.layers)
            mk = theme_margin_key(self.ctx)
            h = 90 + 34 * len(self.layers)
            here = X.quoted(sh.name)
            sh.charts.append(X.Chart("bar", f"Revenue of each part ({self.unit})", [("Revenue", f"{here}!$A$5:$A${last}", f"{here}!$C$5:$C${last}", BAR, None)],
                                     (row + 3, 1), (620, h), BAR_MONEY[self.region]))
            if mk in keys:
                c = X.col_name(7 + keys.index(mk))
                sh.charts.append(X.Chart("bar", f"{HEAD_OF[mk]}, the median of each part",
                                         [(HEAD_OF[mk], f"{here}!$A$5:$A${last}", f"{here}!${c}$5:${c}${last}", BAR, None)], (row + 3, 5), (620, h), "0.0%;-0.0%;"))
        self.end = end

    def grouped(self, name: str, tab: str, title: str, sub: str, about: str, layers, groups) -> X.Sheet:
        """A table of the parts under two rows of headings. `groups`: [(heading, [(sub-heading, width, make)])]; make(row, part cell or None,
        part id) -> (formula, format, the model id it prints, whether an array formula)."""
        sh = self.sheet(name, tab, title, sub, about)
        sh.width(1, 46)
        sh.set(5, 1, "Part", S_HEAD_L)
        sh.set(4, 1, None, S_GROUP)
        sh.heights[5] = 34
        c = 2
        plan = []
        for head, cols in groups:
            for i, (h, w, make) in enumerate(cols):
                sh.set(4, c + i, head if not i else None, S_GROUP)
                sh.set(5, c + i, h, S_HEAD)
                sh.width(c + i, w)
                plan.append((c + i, make))
            if len(cols) > 1:
                sh.merges.append(f"{X.ref(4, c)}:{X.ref(4, c + len(cols) - 1)}")
            c += len(cols)
        sh.freeze = (5, 1)
        rows = self.rows_of(layers)
        for j, (lid, nm) in enumerate(rows):
            row, whole = 6 + j, lid == "theme"
            st = S_TOTAL if whole else S_LABEL
            sh.set(row, 1, nm, st)
            for col, make in plan:
                formula, code, check, array = make(row, None if whole else f"$A{row}", lid)
                self.live(sh, row, col, formula, code, st, check, array)
        self.last_row = 6 + len(rows)
        self.last_col = c - 1
        return sh

    def spread(self, k: str, short: bool = False) -> list[tuple]:
        """The columns of one measure: how many companies have it, its median, and (unless `short`) its lowest and highest."""
        code = self.fmt_of(KIND_OF[k])
        cnt = lambda row, part, lid: (f"SUM({self.f(NAME_OF[k], part)})", "#,##0", f"{self.scope(lid)}:{k}:median#n", True)       # noqa: E731

        def get(what, suffix):
            return lambda row, part, lid: (self.med(k, part, what, self.floor(lid), self.count_of(part), self.scope(lid)), code, f"{self.scope(lid)}:{k}:median{suffix}", True)
        out = [("Companies", 11, cnt), ("Median", 10, get("MEDIAN", ""))]
        return out + ([] if short else [("Lowest", 10, get("MIN", "#min")), ("Highest", 10, get("MAX", "#max"))])

    def count_of(self, part: str | None) -> str:
        return f'COUNTIFS({f"Part,{part}," if part else ""}Counted,"<>{NO}")'

    def valuation(self) -> None:
        keys = self.shown(("pe", "pb", "ev_ebitda", "div_yield"))
        layers = [x for x in self.layers if x.def_.id in self.own]
        if not keys or not layers:
            return
        cap = "Market_value_counted" if self.split[1] else "Market_value"

        def top3(row, part, lid):
            rows = (f"(Part={part})*" if part else "") + f'(Counted<>"{NO}")*ISNUMBER({cap})'
            big = "+".join(f"LARGE(IF({rows},{cap}),{i})" for i in (1, 2, 3))
            if (total := self.m.aggregates.get(f"{self.scope(lid)}:cap:sum")) is not None and not total.complete:
                return (f'"{fmt.DASH}"', PCT, f"{self.scope(lid)}:cap:top3", True)      # ov252: no share of a total that lacks a large company, as the deck
            ok = part is not None or not self.twice[1]          # a stake across two parts: the theme's own total is not these rows' sum
            return (f'IF(SUM({rows})<3,"{fmt.DASH}",ROUND(({big})/SUM(IF({rows},{cap})),3))', PCT, f"{self.scope(lid)}:cap:top3" if ok else "", True)
        groups = [("Market value", [(f"Total ({self.inh})", 14, lambda row, part, lid: (self._link(lid, "cap"), self.fmt_of("amt"), "", False)),
                                    ("Three largest, share of it", 12, top3)])]
        for k in keys:
            cols = self.spread(k, short=k == "div_yield")
            if k == "pe":
                cols.append(("Losses, no P/E", 10, lambda row, part, lid: (
                    f'COUNTIFS({f"Part,{part}," if part else ""}Counted,"{YES}",PE_ratio,"n.a.")', "#,##0", f"{self.scope(lid)}:pe_losses:count", False)))
            groups.append((HEAD_OF[k], cols))
        sh = self.grouped("Valuation", "7030A0", f"{self.m.header.name}: size and valuation, part by part",
                          f"At the closes of {day(self.m.header.prices_as_of) or 'the latest day stored'}. Live formulas over the Companies sheet.",
                          "Market value" + "".join(f", {HEAD_OF[k][0] + HEAD_OF[k][1:].lower() if k == 'div_yield' else HEAD_OF[k]}" for k in keys)
                          + ": the median, the lowest and the highest of each part.", layers, groups)
        self.note(sh, self.last_row + 1, (LT.no_median(self.m, "its size on Summary by part") + " " if len(layers) < len(self.layers) else "")
                  + "A loss has no P/E. A median sits between the lowest and the highest company, so one extreme price does not move it.",
                  min(self.last_col, 9))

    def _link(self, lid: str, k: str) -> str:
        return f"{X.quoted(self.sm.name)}!{self.at[(lid, k)]}"

    def balance(self) -> None:
        lenders = {x.def_.id for x in self.layers if is_lender_layer(self.ctx, x.def_.id)}
        layers = [x for x in self.layers if x.def_.id in self.own and x.def_.id not in lenders]
        keys = self.shown(DEBT)
        if not layers or not keys:
            return
        groups = []
        for k in keys:
            cols = self.spread(k, short=k in ("debt_ebitda", "cfo_to_profit", "interest_cover"))
            test = {"debt_equity": ("Debt above equity", ">1", "debt_equity_above_1"), "interest_cover": ("Under 2x", "<2", "interest_cover_under_2")}.get(k)
            if test:
                h, crit, mid = test
                cols.append((h, 10, lambda row, part, lid, n=NAME_OF[k], cr=crit, i=mid: (
                    f'COUNTIFS({f"Part,{part}," if part else ""}Counted,"{YES}",{n},"{cr}")', "#,##0", f"{self.scope(lid)}:{i}:count", False)))
            groups.append((HEAD_OF[k], cols))
        sh = self.grouped("Balance sheets", "548235", f"{self.m.header.name}: balance sheets, part by part",
                          "At each company's latest year end. Live formulas over the Companies sheet.",
                          "Debt against equity and EBITDA, interest cover and cash behind the profit, part by part.", layers, groups)
        says = {"debt_equity": "Debt / equity: borrowings over net worth.", "debt_ebitda": "Debt / EBITDA: years of EBITDA the borrowings equal.",
                "interest_cover": "Interest cover: profit before interest and tax over interest.",
                "cfo_to_profit": "Cash from operations / profit: how much of the net profit came in as cash."}
        self.note(sh, self.last_row + 1, " ".join(says[k] for k in keys)
                  + (" Parts made of lenders are left out: a lender's debt is its business." if lenders & self.own else ""), min(self.last_col, 11))

    # ---------- the years ----------
    def series(self, metric: str) -> list[tuple[str, str, object]]:
        """[(part id | "theme", its name, the model's same-companies series)] of `metric`, those with two years or more."""
        out = []
        for lid, name in self.rows_of(self.layers):
            s = self.m.series.get(f"{self.scope(lid)}:{metric}:series")
            if s is not None and sum(1 for p in s.points if p.value is not None) >= 2:
                out.append((lid, name, s))
        return out

    def years(self) -> None:
        mk = "net" if depth._lender(self.ctx) else "ebitda"             # the margin the deck's own page draws (a lender files no EBITDA)
        got = {k: self.series(k) for k in ("sales", mk)}
        if not got["sales"]:
            return
        labels: dict[int, dict[str, int]] = {}
        for xs in got.values():
            for _l, _n, s in xs:
                for p in s.points:
                    y = A.fiscal_year(p.label)
                    if y is not None:
                        labels.setdefault(y, {})[p.label] = labels.setdefault(y, {}).get(p.label, 0) + 1
        ys = sorted(labels)[-5:]
        head = A.year_heads({y: labels[y] for y in ys})
        cc = {y: 2 + i for i, y in enumerate(ys)}
        n = len(ys)
        sh = self.sheet("Five years", "BF8F00", f"{self.m.header.name}: {number_word(n)} years, part by part",
                        "The same companies in every year: those that report each year shown, so a new listing never looks like growth. A year is named by "
                        "the month most of a part's companies close it in.",
                        "Revenue and margin of each part over the years, the same companies every year, with charts.")
        sh.width(1, 46)
        for y in ys:
            sh.width(cc[y], 12.5)
        for c, w in ((2 + n, 12), (3 + n, 13), (4 + n, 13), (5 + n, 13)):
            sh.width(c, w)
        q, tables, row = X.quoted(sh.name), {}, 25

        def block(title: str, extra: list[str]) -> None:
            sh.set(row, 1, title, S_HEAD_L)
            for y in ys:
                sh.set(row, cc[y], head[y], S_HEAD)
            for i, h in enumerate(extra):
                sh.set(row, 2 + n + i, h, S_HEAD)
            sh.heights[row] = 34
        for metric, title in (("sales", f"Revenue ({self.inh})"), ("ebitda", "EBITDA margin, together"), ("net", "Net margin, together")):
            xs = got.get(metric)
            if not xs:
                continue
            block(title, ["Companies", "Growth a year"] if metric == "sales" else ["Companies", "Change, points"])
            top, at = row, {}
            for lid, name, s in xs:
                row += 1
                st = S_TOTAL if lid == "theme" else S_LABEL
                sh.set(row, 1, name, st)
                pts = {A.fiscal_year(p.label): p for p in s.points if p.value is not None}
                for y in ys:
                    p = pts.get(y)
                    v = p.value if p is not None else None
                    if v is None:
                        sh.set(row, cc[y], None, st)
                        continue
                    sh.set(row, cc[y], v if metric == "sales" else v / 100, st.but(fmt=self.fmt_of("amt", v) if metric == "sales" else PCT, align="right"))
                    self.checked(f"{s.id}@{p.label}", sh.name, row, cc[y])
                sh.set(row, 2 + n, s.n, st.but(fmt="#,##0", align="right"))
                mine = [y for y in ys if y in pts]
                a, b = X.ref(row, cc[mine[0]]), X.ref(row, cc[mine[-1]])
                self.live(sh, row, 3 + n, f"({b}/{a})^(1/{mine[-1] - mine[0]})-1" if metric == "sales" else f"({b}-{a})*100",
                          CHG if metric == "sales" else "+0.0;[Red]-0.0;0.0", st, array=False)
                at[lid] = row
            tables[metric] = (top, at)
            row += 2
        # revenue on one scale: the first year is 100
        top, at = tables["sales"]
        block("Revenue, the first year shown is 100", [])
        head_i, idx = row, {}
        for lid, name, _s in got["sales"]:
            row += 1
            st = S_TOTAL if lid == "theme" else S_LABEL
            sh.set(row, 1, name, st)
            first = next(c for c in (cc[y] for y in ys) if sh.cells[(at[lid], c)].value is not None)
            for y in ys:
                if sh.cells[(at[lid], cc[y])].value is not None:
                    self.live(sh, row, cc[y], f"{X.ref(at[lid], cc[y])}/${X.col_name(first)}{at[lid]}*100", "0", st, array=False)
                else:
                    sh.set(row, cc[y], None, st)
            idx[lid] = row
        row += 2
        self.growth_block(sh, row, n)
        # the charts, above the tables
        rng = lambda r, a=2: f"{q}!${X.col_name(a)}${r}:${X.col_name(1 + n)}${r}"           # noqa: E731
        if "theme" in at:
            sh.charts.append(X.Chart("column", f"Revenue of the theme's companies, counted whole ({self.unit})", [("Revenue", rng(top), rng(at["theme"]), BAR, None)], (5, 1), (415, 370),
                                     BAR_MONEY[self.region]))
        big = sorted((lid for lid in idx if lid != "theme"), key=lambda i: -(R.value(self.m, f"layer:{i}:revenue:sum") or 0))[:CHART_PARTS]
        name_of = dict(self.rows_of(self.layers))
        color = {lid: SERIES[i] for i, lid in enumerate(big)}

        def lines(rows_at: dict, head_row: int) -> list[tuple]:
            out = [(name_of[lid], rng(head_row), rng(rows_at[lid]), color[lid], 2.0) for lid in big if lid in rows_at]
            return out + ([("The whole theme", rng(head_row), rng(rows_at["theme"]), THEME_LINE, 3.0)] if "theme" in rows_at else [])
        sh.charts.append(X.Chart("line", "Revenue, the first year shown is 100", lines(idx, head_i), (5, 3), (520, 370), "0", True))
        if mk in tables:
            sh.charts.append(X.Chart("line", f"{'EBITDA' if mk == 'ebitda' else 'Net'} margin, together", lines(tables[mk][1], tables[mk][0]), (5, 9), (520, 370), "0%", True))
        sh.set(3, 1, f"The lines are the {number_word(len(big))} largest parts with yearly figures and the whole theme; every such part is in the tables below." if len(got["sales"]) - 1 > len(big)
               else "Every part with yearly figures is in the tables below.", S_SUB)

    def growth_block(self, sh: X.Sheet, row: int, n: int) -> None:
        """The companies together, each on its own latest year against the one before it and the one three before (the deck's scorecard)."""
        m = self.m
        cols = [(k, h) for k, h in (("revenue_1y", "Revenue, 1 year"), ("revenue_3y", "Revenue, 3 years, a year"), ("profit_1y", "Profit, 1 year"),
                                    ("profit_3y", "Profit, 3 years, a year"))
                if any(R.usable(m, f"{self.scope(lid)}:{k}:growth") for lid, _n in self.rows_of(self.layers))]
        if not cols:
            return
        sh.set(row, 1, "Growth of the companies together, to each one's latest year", S_HEAD_L)
        for i, (_k, h) in enumerate(cols):
            sh.set(row, 2 + i, h, S_HEAD)
        sh.heights[row] = 48
        for lid, name in self.rows_of([x for x in self.layers if x.def_.id in self.own]):
            row += 1
            st = S_TOTAL if lid == "theme" else S_LABEL
            sh.set(row, 1, name, st)
            for i, (k, _h) in enumerate(cols):
                ref = f"{self.scope(lid)}:{k}:growth"
                if R.usable(m, ref):
                    sh.set(row, 2 + i, R.value(m, ref) / 100, st.but(fmt=CHG, align="right"))
                    self.checked(ref, sh.name, row, 2 + i)
                else:
                    a = m.aggregates.get(ref)          # ov r37: "few" with the deck where some of the part's companies have both years, "–" where none has
                    sh.set(row, 2 + i, fmt.TOO_FEW if a is not None and a.n else fmt.DASH, st.but(color=MUTED, align="right"))
        self.note(sh, row + 1, "Given where the companies with both years hold at least 70% of the revenue of the part's companies. These companies are not always the ones in the "
                               "tables above, which need every year shown.", 3 + n)

    def company_years(self) -> None:
        """Each counted company's own filed years: revenue, then its margin (a lender's net margin)."""
        m = self.m
        lender = {x.def_.id for x in self.layers if is_lender_layer(self.ctx, x.def_.id)}
        got: dict[str, dict[str, dict[int, tuple[str, float]]]] = {}
        labels: dict[int, dict[str, int]] = {}
        for x, s in self.syms:
            f = m.companies[s].figures
            for k in ("sales", "ebitda", "net"):
                if k == "ebitda" and x.def_.id in lender:
                    continue
                for h in (f.history.get(k) or [] if f is not None else []):
                    y = A.fiscal_year(h.period.label) if h.period is not None else None
                    if h.value is None or y is None or depth.PART_YEAR.search(h.period.label):
                        continue
                    got.setdefault(s, {}).setdefault(k, {})[y] = (h.period.label, float(h.value))
                    if k == "sales":
                        labels.setdefault(y, {})[h.period.label] = labels.setdefault(y, {}).get(h.period.label, 0) + 1
        ys = sorted(labels)[-5:]
        if len(ys) < 2:
            return
        head = A.year_heads({y: labels[y] for y in ys})
        kinds = [(k, t) for k, t in (("sales", f"Revenue ({self.inh})"), ("ebitda", "EBITDA margin"), ("net", "Net margin"))
                 if any(y in ys for s in got.values() for y in s.get(k) or {})]
        sh = self.sheet("Company years", "BF8F00", f"{m.header.name}: each company's own years",
                        f"As each company filed them; amounts in {self.unit}. A company with another year end is in the year that holds most of its months.",
                        "Each company's revenue and margins, year by year.")
        for c, (h, w) in enumerate((("Company", 40), ("Symbol", 14), ("Part", 40)), 1):
            sh.set(5, c, h, S_HEAD_L)
            sh.set(4, c, None, S_GROUP)
            sh.width(c, w)
        at = {}
        c = 4
        for k, t in kinds:
            sh.merges.append(f"{X.ref(4, c)}:{X.ref(4, c + len(ys) - 1)}")
            for y in ys:
                sh.set(4, c, t if y == ys[0] else None, S_GROUP)
                sh.set(5, c, head[y], S_HEAD)
                sh.width(c, 11.5)
                at[(k, y)] = c
                c += 1
        row = 5
        for x, s in self.syms:
            if s not in got:
                continue
            row += 1
            sh.set(row, 1, self.company(s), S_LABEL)
            sh.set(row, 2, s, S_LABEL)
            sh.set(row, 3, self.names[x.def_.id], S_LABEL)
            for (k, y), col in at.items():
                p = (got[s].get(k) or {}).get(y)
                if p is None:
                    sh.set(row, col, fmt.DASH, DASH_STYLE)
                    continue
                if R.no_margin(k, p[1]):
                    sh.set(row, col, fmt.STATE_TEXT["not_meaningful"], S_STATE)
                    continue
                sh.set(row, col, p[1] if k == "sales" else p[1] / 100, X.Style(fmt=self.fmt_of("amt", p[1]) if k == "sales" else PCT))
        sh.freeze = (5, 1)
        sh.repeat = (4, 5)
        sh.filter = f"A5:{X.ref(row, c - 1)}"

    # ---------- the industry's own measures ----------
    def industry(self) -> None:
        m = self.m
        fams = m.lens.layer_families or {}
        blocks = []
        for fam, rows in sorted((m.lens.kpi_status or {}).items(), key=lambda t: t[0] != m.lens.family):
            sp = LIB.get(fam)
            keep = [k for k in rows if k["status"] == "populated" and k["id"] not in depth.GENERIC_KPIS and k["id"] not in KIND_OF]
            if sp is None or not keep:
                continue
            kpis = {k.id: LIB.local_kpi(k, m.header.region) for k in sp.kpis}
            syms = [(x, s) for x, s in self.syms if (fams.get(x.def_.id) or {}).get("family") == fam and m.companies[s].decision.role == "core"]
            vals = {(s, k["id"]): LIB.in_range(kpis[k["id"]], LIB.figure_of(m.companies[s].figures, kpis[k["id"]])) for _x, s in syms for k in keep}
            rows_ = [(x, s) for x, s in syms if any((fv := vals[(s, k["id"])]) is not None and fv.value is not None for k in keep)]
            blocks.append((fam, keep, rows_, vals))
        if not blocks:
            return
        sh = self.sheet("Industry measures", "C55A11", f"{m.header.name}: the industry's own measures",
                        "What this industry is judged by beyond margins and multiples, from the companies with a figure for it. A median here is over the companies listed below it.",
                        "The measures this industry is judged by, their medians and what each company discloses.")
        for c, w in ((1, 46), (2, 14), (3, 40)):
            sh.width(c, w)
        wide = max(3 + max(len(k) for _f, k, _r, _v in blocks), 9)
        for c in range(4, wide + 1):
            sh.width(c, 13)
        row = 4
        for fam, keep, rows_, vals in blocks:
            sh.set(row, 1, lens.family_name(fam), S_SECTION.but(size=12))
            for c in range(2, wide + 1):
                sh.set(row, c, None, S_SECTION)
            row += 1
            for c, h in enumerate(("Measure", "Median", "What it is"), 1):
                sh.set(row, c, h, S_HEAD if c == 2 else S_HEAD_L.but(indent=int(c == 3)))
            for c, h in ((wide - 2, "With a figure"), (wide - 1, "Of"), (wide, "Period")):
                sh.set(row, c, h, S_HEAD)
            for c in range(4, wide - 2):
                sh.set(row, c, None, S_HEAD)
            sh.merges.append(f"C{row}:{X.ref(row, wide - 3)}")
            first = row + len(keep) + 3
            last = first + len(rows_) - 1
            for i, k in enumerate(keep):
                row += 1
                col = X.col_name(4 + i)
                rng = f"{col}{first}:{col}{last}"
                kind = fmt.kind_of(k["id"], "", k["unit"])
                dp = 4 if kind in ("pct", "chg") else 2
                sh.set(row, 1, text(lens._measure(k)), S_LABEL)
                self.live(sh, row, 2, f'IF(COUNT({rng})<{self.enough(k["ref"])},"{fmt.TOO_FEW}",ROUND(MEDIAN({rng}),{dp}))', self.kpi_fmt(kind), S_LABEL_B, k["ref"], array=False)
                what = text(LIB.means(k))
                sh.set(row, 3, what, S_NOTE.but(valign="center", align="left", indent=1))
                sh.merges.append(f"C{row}:{X.ref(row, wide - 3)}")
                fit(sh, row, what, 40 + 13 * (wide - 6))
                self.live(sh, row, wide - 2, f"COUNT({rng})", "#,##0", S_LABEL, k["ref"] + "#n", array=False)
                sh.set(row, wide - 1, k["of"], X.Style(fmt="#,##0"))
                sh.set(row, wide, LIB.period_text(k), X.Style(color=INK, align="center"))
            row = first - 1
            for c, h in enumerate(["Company", "Symbol", "Part"] + [text(lens._measure(k)) for k in keep], 1):
                sh.set(row, c, h, S_HEAD_L if c <= 3 else S_HEAD)
            sh.heights[row] = 62
            for x, s in rows_:
                row += 1
                sh.set(row, 1, self.company(s), S_LABEL)
                sh.set(row, 2, s, S_LABEL)
                sh.set(row, 3, self.names[x.def_.id], S_LABEL)
                for i, k in enumerate(keep):
                    fv = vals[(s, k["id"])]
                    kind = fmt.kind_of(k["id"], "", k["unit"])
                    if fv is not None and fv.usable():
                        v = float(fv.value)
                        sh.set(row, 4 + i, v / 100 if kind in ("pct", "chg") else v,
                               X.Style(fmt=self.kpi_fmt(kind, v)))
                    else:
                        t = fmt.show(fv.value, kind, fv.state, k["unit"], False) if fv is not None else fmt.DASH
                        sh.set(row, 4 + i, t, DASH_STYLE if t == fmt.DASH else S_STATE)
            row += 3
        sh.freeze = (3, 1)

    def kpi_fmt(self, kind: str, v=None) -> str:
        return {"pct": PCT, "chg": CHG, "x": TIMES, "amt": money_fmt(self.region, v), "count": money_fmt(self.region, 0), "whole": money_fmt(self.region, 0)}.get(
            kind, "#,##0.0;[Red]-#,##0.0")

    # ---------- the marks, and the companies listed ----------
    def marked(self) -> None:
        m = self.m
        rows = []
        for x, s in self.syms:
            for k in ("revenue", "cap", *self.has):
                fv = R.company_figure(m, s, k)
                if fv is not None and marks.mark_of(fv):
                    rows.append((x, s, k, fv))
        # ov r1 (round 32: SBI Card's net interest income of 25.5% of assets, counted in its part's median and left out of the industry's, with nothing
        # said): a figure an industry's median leaves out as outside the range it reads is listed too, whatever its part does with it
        have = {(s, k) for _, s, k, _ in rows}
        wide = [(x, s, a.metric) for a in m.aggregates.values() if a.scope.startswith("family:") and a.method == "median" and a.value is not None
                and a.metric in self.has for e in a.excluded if "F7: outside" in e.why for x, s in self.syms if s == e.symbol and (s, a.metric) not in have]
        if not rows and not wide:
            return
        sh = self.sheet("Figures with care", "C00000", f"{m.header.name}: figures to read with care",
                        "Each figure our checks flagged, as the Companies sheet prints it, the value held and why.",
                        "Each figure our checks flagged: its value, why, and whether the medians count it.")
        for c, (h, w) in enumerate((("Company", 40), ("Symbol", 14), ("Part", 40), ("Figure", 28), ("As printed", 12), ("Value held", 13),
                                    ("In the medians", 11), ("Why", 80)), 1):
            sh.set(4, c, h, S_HEAD if c in (5, 6, 7) else S_HEAD_L)
            sh.width(c, w)
        sh.heights[4] = 32
        row = 4
        for x, s, k, fv in rows:
            row += 1
            kind = KIND_OF.get(k, "amt")
            sh.set(row, 1, self.company(s), S_LABEL)
            sh.set(row, 2, s, S_LABEL)
            sh.set(row, 3, self.names[x.def_.id], S_LABEL)
            sh.set(row, 4, HEAD_OF.get(k) or fmt.label(k), S_LABEL)
            sh.set(row, 5, R.display(m, f"co:{s}:{k}"), X.Style(color=INK, align="right"))
            if fv.value is not None and R.resolve(m, f"co:{s}:{k}").state != "not_meaningful":        # n.m. prints no number here either
                v = float(fv.value)
                sh.set(row, 6, v / 100 if kind in ("pct", "chg") else v, X.Style(fmt=self.fmt_of(kind, v)))
            else:
                sh.set(row, 6, fmt.DASH, DASH_STYLE)
            sh.set(row, 7, YES if fv.usable() else NO, X.Style(color=INK, align="center"))
            note = text(marks.note_of(fv))
            sh.set(row, 8, note[:1].upper() + note[1:], S_TEXT.but(valign="center"))
            fit(sh, row, note, 80)
        for x, s, k in wide:
            fv = R.company_figure(m, s, k)
            if fv is None or not fv.usable():
                continue
            row += 1
            kind = KIND_OF.get(k, "amt")
            v = float(fv.value)
            why = "Left out of the industry's median, as outside the range that measure reads; its part's figures count it."
            for c, t in ((1, self.company(s)), (2, s), (3, self.names[x.def_.id]), (4, HEAD_OF.get(k) or fmt.label(k))):
                sh.set(row, c, t, S_LABEL)
            sh.set(row, 5, R.display(m, f"co:{s}:{k}"), X.Style(color=INK, align="right"))
            sh.set(row, 6, v / 100 if kind in ("pct", "chg") else v, X.Style(fmt=self.fmt_of(kind, v)))
            sh.set(row, 7, "Its part's", X.Style(color=INK, align="center"))
            sh.set(row, 8, why, S_TEXT.but(valign="center"))
            fit(sh, row, why, 80)
        sh.freeze = (4, 1)
        sh.repeat = (4, 4)
        sh.filter = f"A4:H{row}"

    def listed(self) -> None:
        m = self.m
        rows = []
        for x in m.layers:
            for s in by_revenue(self.ctx, list(x.adjacent)):
                why = APP.listed_why(m, x, s)
                rows.append((x, s, ONE_WHY.get(why, why)))
        if not rows:
            return
        sh = self.sheet("Listed, not counted", "7F7F7F", f"{m.header.name}: companies listed with a part but not counted",
                        "Named beside the theme and in no total, median or chart of it.", "The companies named with a part but left out of every figure, and why.")
        for c, (h, w) in enumerate((("Company", 38), ("Symbol", 14), ("Part", 48), ("Why it is not counted", 60)), 1):
            sh.set(4, c, h, S_HEAD_L)
            sh.width(c, w)
        for i, (x, s, why) in enumerate(rows):
            for c, v in enumerate((self.company(s), s, self.names.get(x.def_.id) or text(x.def_.name), why[:1].upper() + why[1:]), 1):
                sh.set(5 + i, c, v, S_LABEL)
        sh.freeze = (4, 1)
        sh.repeat = (4, 4)
        sh.filter = f"A4:D{4 + len(rows)}"

    # ---------- sources ----------
    def method(self) -> None:
        m, h = self.m, self.m.header
        sh = self.sheet("Sources and method", "7F7F7F", f"{h.name}: sources and method", "Where the figures come from, how a median is built and what each mark means.",
                        "Dates, where the figures come from, how a median is built and what each mark means.")
        sh.width(1, 30)
        sh.width(2, 110)
        row = 4

        def block(title: str, items: list[tuple[str, str]]) -> None:
            nonlocal row
            items = [(a, b) for a, b in items if b]
            if not items:
                return
            sh.set(row, 1, title, S_SECTION)
            sh.set(row, 2, None, S_SECTION)
            for a, b in items:
                row += 1
                t = text(b)
                sh.set(row, 1, a, S_LABEL_B.but(valign="top", wrap=True))
                sh.set(row, 2, t, S_TEXT.but(valign="top"))
                fit(sh, row, t, 110)
            row += 2
        years: dict[str, int] = {}
        for _x, s in self.syms:
            rev = R.company_figure(m, s, "revenue")
            if rev is not None and rev.period.label:
                years[rev.period.label] = years.get(rev.period.label, 0) + 1
        top = sorted(years, key=lambda y: (-years[y], y))
        rest = sum(years[y] for y in top[4:])
        block("Dates and units", [
            ("Prices", f"Closes of {day(h.prices_as_of)}; each company's own close and its date are on the Companies sheet." if day(h.prices_as_of) else ""),
            ("Figures", "Each company's latest filed year: " + ", ".join(f"{y} ({years[y]} compan{'y' if years[y] == 1 else 'ies'})" for y in top[:4])
             + (f", other year ends ({rest})" if rest else "") + "." if years else ""),
            ("Figures worked out", day(h.built_at)), ("File made", day(self.made.isoformat())),
            ("Amounts", f"{self.unit[:1].upper() + self.unit[1:]}" + (", grouped the Indian way (1,23,456)." if self.region == "IN" else ".")
             + " Percentages are Excel percentages (12.5% is held as 0.125).")])
        mix: dict[str, int] = {}
        for _x, s in self.syms:
            w = self.evidence(s)
            if w:
                mix[w] = mix.get(w, 0) + 1
        block("How the figures are built", [
            ("Who is counted", "Companies whose own filings and description place them in the theme with high or medium confidence. A conglomerate is counted by its "
                               "segment of the theme only: in the totals, never in a median (Counted says Segment only)."),
            ("What that rests on", "; ".join(f"{w}: {fmt.count(n)}" for w, n in sorted(mix.items(), key=lambda t: -t[1])) + ". Checked in its own words: "
             "the company's own description names the business of the part it is in." if mix else ""),
            ("A median", "The middle company of those counted in the part that have the figure, rounded to two places. Left out: a figure in words (n.m., n.a.) and one "
                         "our checks flagged (sheet Figures with care). Fewer than three companies with the figure, or a few that are a small part of their group: few, no median."),
            ("Revenue and market value", "Added up over the companies counted, each counted whole, whatever else it sells; a conglomerate by its segment. Where a parent and its listed subsidiary are both counted, the subsidiary's revenue and "
                                         "the parent's stake in it are counted once."),
            ("The years", "Each line is the same companies in every year shown. A margin together is their profit over their revenue, not an average of their margins."),
            ("Changing the file", "The parts' totals, medians and counts are formulas over Companies: type over a figure, or set Counted to No, and they follow. "
                                  "The years, the industry's measures, the marks and the companies listed do not read Counted.")])
        block("What each measure is", [(a, b) for k, a, b in GLOSSARY if k in self.has])
        block("Terms", self.terms())
        items = [str(i.get("what") or "") for i in self.known.get("items") or [] if isinstance(i, dict)]
        if items:
            block("Under review", [(f"Point {i + 1}", t) for i, t in enumerate(items)])
        block("Sources", [
            ("Company figures", ("The companies' annual and quarterly results as filed with the exchanges" if self.region == "IN" else
                                 "The companies' annual and quarterly reports as filed with the SEC") + ", kept on each company's StratLab page."),
            ("Prices", "The exchanges' daily closes."),
            ("Please note", "Facts from reported figures. Not investment advice, and no view on any share.")])

    def terms(self) -> list[tuple[str, str]]:
        """ov266: the marks this workbook prints, a cell's own value or what its formula can come to, and the flags its figures carry; never one that is on no sheet."""
        cells = [c for sh in self.book.sheets for c in sh.cells.values()]
        flags = {marks.mark_of(fv) for _x, s in self.syms for k in ("revenue", "cap", *self.has) if (fv := R.company_figure(self.m, s, k)) is not None}
        return [(t, S_(w)) for t, w in marks.STATES if any(c.value == t or (c.formula and f'"{t}"' in c.formula) for c in cells)] + [
            (g, S_(w)) for k, (g, w) in marks.MARKS.items() if k in flags]

    # ---------- the cover ----------
    def cover(self, sh: X.Sheet) -> None:
        m, h = self.m, self.m.header
        sh.one_page = True
        for c, w in ((1, 3), (2, 34), (3, 20), (4, 78)):
            sh.width(c, w)
        sh.set(2, 2, text(h.name), S_TITLE.but(size=20))
        sh.heights[2] = 32
        sh.set(3, 2, f"{'India' if self.region == 'IN' else 'United States'}. Theme workbook by StratLab, "
                     f"{day(self.made.isoformat())}.", S_SUB)
        lines = ("The listed companies in this theme with the figures they have filed, sorted into the parts of the industry they belong to.",
                 "The totals and medians are live formulas over the Companies sheet: change a figure or leave a company out, and they move.")
        for i, t in enumerate(lines):
            sh.set(5 + i, 2, t, S_TEXT.but(wrap=False))
        row = 8

        def head(title: str) -> None:
            nonlocal row
            for c, t in ((2, title), (3, None), (4, None)):
                sh.set(row, c, t, S_SECTION)
            row += 1
        head("In figures")
        n = lambda ref: fmt.count(R.value(m, ref))                 # noqa: E731
        mk = theme_margin_key(self.ctx)
        parts = len(self.layers)
        tiles = [("Companies counted", "count", "#,##0", f"in {parts} part{'s' if parts != 1 else ''}"
                  + (f"; {n('model:listed')} more listed, not counted" if R.value(m, "model:listed") else "")),
                 (f"Revenue, latest year ({self.unit})", "revenue", self.fmt_of("amt"), f"of {n('theme:revenue:sum#n')} companies"),
                 (f"Market value ({self.inh})", "cap", self.fmt_of("amt"), f"of {n('theme:cap:sum#n')} companies")]
        for k in (mk, *[k for k in ("roce", "roe", "pe", "pb") if k != mk]):
            if ("theme", k) in self.at and R.usable(m, f"theme:{k}:median"):
                tiles.append((f"{HEAD_OF[k]}, median", k, self.fmt_of(KIND_OF[k]), f"of {n(f'theme:{k}:median#n')} companies"))
        for label, k, code, note in [t for t in tiles if ("theme", t[1]) in self.at][:7]:
            sh.set(row, 2, label, S_LABEL)
            sh.set(row, 3, None, X.Style(bold=True, size=12, color=NAVY, fmt=code, align="right"), formula=self._link("theme", k))
            sh.set(row, 4, note, X.Style(color=MUTED, align="left", indent=1))
            sh.heights[row] = 19
            row += 1
        row += 1
        head("The sheets")
        for s, about in self.contents:
            at = sh.set(row, 2, s.name, S_LINK)
            sh.links.append((at, f"{X.quoted(s.name)}!A1", f"Go to {s.name}"))
            sh.set(row, 3, about, S_TEXT)
            sh.merges.append(f"C{row}:D{row}")
            fit(sh, row, about, 98)
            row += 1
        row += 1
        head("As of")
        for a, b in (("Prices", f"Closes of {day(h.prices_as_of)}" if day(h.prices_as_of) else ""),
                     ("Figures", f"The latest filed year of each company, up to {day(h.figures_as_of)}" if day(h.figures_as_of) else "")):
            if b:
                sh.set(row, 2, a, S_LABEL)
                sh.set(row, 3, b, S_TEXT.but(wrap=False))
                row += 1
        k = len(self.known.get("items") or [])
        if k:
            sh.set(row, 2, "Under review", S_LABEL)
            sh.set(row, 3, f"{int(self.known.get('count') or k)} point{'s' if int(self.known.get('count') or k) != 1 else ''}, listed on Sources and method", S_TEXT.but(wrap=False))
            row += 1
        row += 1
        sh.set(row, 2, "Reported figures, not investment advice.", S_SUB)

    def build(self) -> X.Book:
        cover = self.book.sheet("Cover", NAVY)
        cover.grid = False
        if self.syms:
            self.companies()
            self.summary()
            self.valuation()
            self.balance()
            self.years()
            self.company_years()
            self.industry()
            self.marked()
        self.listed()
        self.method()
        order = ["Cover", "Summary by part", "Companies"]          # the Companies sheet is built first (the others read it) and shown third
        self.book.sheets.sort(key=lambda s: order.index(s.name) if s.name in order else len(order))
        self.contents.sort(key=lambda t: self.book.sheets.index(t[0]))
        self.cover(cover)
        self.settle()
        return self.book

    def settle(self) -> None:
        """A median that lands on an exact half ("1.045%" to two places) goes up in Excel and, for about one in a thousand, down in the
        model (the float a hair under the half), which the deck prints: such a cell's formula rounds a hair lower, so the file and the deck
        print one figure."""
        ev = X.Evaluator(self.book)
        for ref, (name, row, col) in self.checks.items():
            cell = self.book.get(name).cells[(row, col)]
            want = R.resolve(self.m, ref)
            if cell.formula is None or not isinstance(want.value, (int, float)):
                continue
            m = re.search(r",([234])\)+$", cell.formula)
            v = ev.cell(name, row, col)
            if m is None or not isinstance(v, (int, float)):
                continue
            step = 10.0 ** -int(m.group(1))
            if abs(v - want.value / (100 if want.kind in ("pct", "chg") else 1) - step) < step / 10:
                cell.formula = f"{cell.formula[:m.start()]}-1E-9{cell.formula[m.start():]}"


def S_(words: str) -> str:
    """Words as a sentence."""
    t = str(words or "").strip()
    return t[:1].upper() + t[1:] + ("" if t.endswith(".") else ".")


GLOSSARY = (("ebitda", "EBITDA margin", "Profit before interest, tax and depreciation over revenue. A bank, a lender or an insurer files none."),
            ("net", "Net margin", "Net profit over revenue."),
            ("roa", "Return on assets (ROA)", "Net profit over total assets."),
            ("nii_assets", "Net interest income / assets", "Interest earned less interest paid, over total assets."),
            ("gnpa", "Gross and net NPA", "Loans gone bad as a share of loans, before and after the money already set aside for them."),
            ("roce", "ROCE", "Return on capital employed: profit before interest and tax over equity and borrowings."),
            ("roe", "ROE", "Return on equity: net profit over net worth."),
            ("pe", "P/E", MULTIPLE_MEANS["pe"] + "."),
            ("pb", "P/B", MULTIPLE_MEANS["pb"] + "."),
            ("ev_ebitda", "EV/EBITDA", MULTIPLE_MEANS["ev_ebitda"] + "."),
            ("debt_equity", "Debt / equity", "Borrowings over net worth."),
            ("interest_cover", "Interest cover", "Profit before interest and tax over interest paid."),
            ("cfo_to_profit", "Cash from operations / profit", "Cash the business brought in over its net profit."))


def build(model: ThemeModel, made: date, known: dict | None = None) -> X.Book:
    """The theme's workbook (see the module's note). `known`: the served version's known-issues notice (known_issues.notice), if any."""
    return _Builder(model, made, known).build()


def to_bytes(model: ThemeModel, made: date, known: dict | None = None) -> bytes:
    return build(model, made, known).to_bytes()
