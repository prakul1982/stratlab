"""F (feat207cmp): the comparison deck's DocSpec (kind "compare") and its web page's (kind "compare_web"): two to four companies of one
region side by side, built from each company's own served CompanyModel (the company engine's model, its ids, its lens measures), drawn by
the theme engine's layout and renderers as the company deck is. Nothing here reads a store or computes a figure: every printed number is a
cell whose id (compare/refs.py) names one company's stored figure, so it reproduces (C1) and prints the same string on the deck and the page
(C2); a chart is one measure (C7).

Pages (each a head-to-head chart or table, the same periods in the same column, units named, a missing figure said plainly):
the cover; at a glance (a scorecard); size and growth; margins; returns; the industry's own measures (those two or more of the companies
report: a bank's NPA, CASA, NIM and capital, a cement maker's per tonne, ...); balance sheet strength; cash flow; valuation now and against
each company's own history; ownership and its changes; flags in the filings; what the price assumes (for its audience only, as on the
company deck); method and sources. A lender's or an insurer's figures that are not measures of its business (EBITDA margin, ROCE, debt to
equity, cash flow) are left out for it and say so; a page none of the companies has figures for is left out and named on the method page.

Years are aligned by the month they end in: the companies' years ending nearest each other share a column (a December year
beside a March one, both named in the column's label, and said on the first page). A figure of "the latest year" is every company's in
the same year (the latest year all of them filed), never one company's newer year beside another's older one. Facts only: no score, no rank, no verdict, no buy or sell words."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from ...data_rules import OTHER_INCOME
from ...intel.metric_registry import MULTIPLE_MEANS
from ...theme_engine.contracts import Block, DocSpec
from ...theme_engine.docs import fmt
from ...theme_engine.docs import spec as S
from ..contracts import RATIO_IDS, STATEMENT_LINES, CompanyModel
from ..docs.sections import lens as L
from ..docs.sections.base import DISCLAIMER, INSURERS, LENDERS, Ctx
from ..docs.sections.closing import later_bases, later_words
from . import refs as R

KIND = "compare"
WEB_KIND = "compare_web"
MOST, LEAST = 4, 2
YEARS_MOST = 6                  # years a chart or a table of years shows, latest last
QUARTER_SPAN_DAYS = 100         # two companies' quarters that end within a quarter of each other share a column (both named)
YEAR_SPAN_DAYS = 184            # and their years when they end within half a year of each other
KPIS_MOST = 6                   # industry measures charted (the rest are in the table)
WORDS_N = {2: "Two", 3: "Three", 4: "Four"}
AI_USE = ("How AI was used: none of this comparison is written by AI. Every figure is each company's own stored figure from its filings "
          "and closing prices, worked out once in its company model and printed here as it is printed on its own deck.")


# ---------- the context ----------
from ...theme_engine.gates.money import ACCOUNTS  # noqa: E402


@dataclass
class Cmp:
    cs: R.CompareSet
    audience: str = ""
    omitted: list = field(default_factory=list)

    def __post_init__(self):
        self.ctx = {s: Ctx(m, audience=self.audience) for s, m in self.cs.members.items()}

    @property
    def syms(self) -> list[str]:
        return list(self.cs.order)

    @property
    def region(self) -> str:
        return self.m(self.syms[0]).header.region if self.syms else ""

    def m(self, s: str) -> CompanyModel:
        return self.cs.members[s]

    def apart(self, inner: str) -> bool:
        """ov252: an amount from the accounts when the companies file in different currencies: each is printed in its own, never set on one scale."""
        return inner.startswith(ACCOUNTS) and len({R.CR.amount_unit(m) for m in self.cs.members.values()}) > 1 and R.CR.line_kind(
            re.split(r"[:@]", inner)[1]) == "amt"

    def ok(self, s: str, inner: str) -> bool:
        return not self.apart(inner) and R.usable(self.cs, R.ref(s, inner))

    def cell(self, s: str, inner: str) -> dict:
        return S.ref_cell(self.cs, R.ref(s, inner), R)

    def shown(self, s: str, inner: str) -> dict:
        """The figure as the model prints it in any state (n.m., –), or "–" when the model holds nothing under the id."""
        return S.safe_cell(self.cs, R.ref(s, inner), R)

    def raw(self, s: str, inner: str):
        v = R.value(self.cs, R.ref(s, inner))
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def short(self, s: str) -> str:
        from ...theme_engine.narrative.text import short_name
        return short_name(self.m(s).header.name or s)

    def name(self, s: str) -> dict:
        return {"text": self.short(s), "name": s}

    def family(self, s: str) -> str:
        m = self.m(s)
        return m.header.family or m.lens.family or ""

    def lender(self, s: str) -> bool:
        return self.family(s) in LENDERS

    def fin(self, s: str) -> bool:
        """A lender or an insurer: its EBITDA, ROCE, debt to equity and cash flow are not measures of its business (K7)."""
        return self.family(s) in LENDERS or self.family(s) in INSURERS

    def ci(self, s: str) -> int:
        """The company's colour: its place in the reader's order, the same on every page (bars, lines, tiles, dots)."""
        return self.syms.index(s)

    def omit(self, sid: str, why: str) -> None:
        self.omitted.append({"kind": sid, "id": sid, "why": why, "title": SECTION_WORDS.get(sid, sid.replace("_", " ").capitalize())})

    def top_word(self) -> str:
        """"Revenue" when any of the companies is a lender or an insurer (as their own decks name it), else "Sales"."""
        return "Revenue" if any(self.fin(s) for s in self.syms) else "Sales"


def names_said(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def name_spans(cmp: Cmp, syms: list[str]) -> list[dict]:
    out: list[dict] = []
    for i, s in enumerate(syms):
        if i:
            out.append({"text": " and " if i == len(syms) - 1 else ", "})
        out.append(cmp.name(s))
    return out


def safe_words(t: str, fallback: str) -> str:
    """Our words with a company's or a measure's name in them: a name with a digit in it ("3M India") would read as a figure with no id
    (C1), so such words fall back to ones without the name."""
    return fallback if S.numbers_in(t) else t


def said_periods(cmp: Cmp, of: dict[str, str]) -> str:
    """Each company's own period in words: once when it is one for all of them, else by name."""
    same = set(of.values())
    return next(iter(same)) if len(same) == 1 and len(of) == len(cmp.syms) else "; ".join(f"{cmp.short(s)}, {p}" for s, p in of.items())


def fits_caption(t: str) -> bool:
    """A sentence that stands under a page-wide picture in the lines it has there."""
    from ...theme_engine.layout import measure as ms
    from ...theme_engine.layout import tokens as tk
    from ...theme_engine.viz.base import HOW, how_lines
    return len(ms.wrap(t, HOW, tk.CONTENT_W)) <= how_lines(tk.CONTENT_W)


# ---------- aligned periods ----------
def _end(label: str, iso: str | None) -> date | None:
    if iso:
        try:
            return date.fromisoformat(str(iso)[:10])
        except ValueError:
            pass
    import re
    mo = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* ((?:19|20)\d{2})\b", str(label or ""))
    if not mo:
        return None
    from calendar import monthrange
    mi = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].index(mo.group(1)) + 1
    y = int(mo.group(2))
    return date(y, mi, monthrange(y, mi)[1])


YEAR = 365.25


def year_cut(points: list[tuple[date, str, str]]) -> float | None:
    """Where a year of the comparison starts, as a day count within a year: the middle of the longest stretch of the calendar in which none of the companies' latest
    years ends, so each column holds the years that end nearest each other. Between two stretches as long, the one after the newest year. None with one year-end."""
    last: dict[str, int] = {}
    for e, s, _lab in points:
        last[s] = max(last.get(s, 0), e.toordinal())
    at = sorted({o % YEAR for o in last.values()})
    if len(at) < 2:
        return None
    new = max(last.values()) % YEAR
    gaps = [((b - a) % YEAR, a) for a, b in zip(at, at[1:] + at[:1])]
    top = max(g for g, _a in gaps)
    g, a = max((x for x in gaps if x[0] > top - 10), key=lambda x: (x[1] == new, x[0]))
    return (a + g / 2) % YEAR


def columns(points: list[tuple[date, str, str]], most: int, years: bool = False, cut: float | None = None) -> list[dict]:
    """Columns from each company's periods [(end, symbol, its label)]: periods ending within QUARTER_SPAN_DAYS of a column's first share it
    (one a company); `years`: within YEAR_SPAN_DAYS, from the latest back (ov r1: Applied Materials' October year beside KLA's and Lam Research's June years
    was "Not filed for Jun 2026" on every page, under a note that its years were set beside theirs), or with a `cut` (year_cut) by the years it starts (ov r32: Adobe's
    Nov 2025, Salesforce's Jan 2026 and Intuit's Jul 2026 paired the last two, and set all three side by side in 2024 alone). A column is labelled by the month and year its periods end in, both named when they differ ("Dec 2025 / Mar 2026"),
    so one period stated in two wordings ("Sep 2026", "Quarter to Sep 2026") is one column. The latest `most`."""
    cols: list[dict] = []
    turn = (lambda e: int((e.toordinal() - cut) // YEAR)) if cut is not None else None
    if turn and len({(turn(e), s) for e, s, _lab in points}) < len(points):          # a company that moved its year-end has two years in one: by nearness
        turn = None
    for e, s, lab in sorted(points, reverse=years):
        c = cols[-1] if cols else None
        if turn:
            if c is None or c["turn"] != turn(e):
                cols.append(c := {"end": e, "ends": [], "of": {}, "turn": turn(e)})
            c["of"][s] = lab
            c["ends"].append(e)
            continue
        if c is not None and abs((e - c["end"]).days) <= (YEAR_SPAN_DAYS if years else QUARTER_SPAN_DAYS) and s not in c["of"]:
            c["of"][s] = lab
            c["ends"].append(e)
            continue
        cols.append({"end": e, "ends": [e], "of": {s: lab}})
    cols = cols[::-1] if years else cols
    for c in cols:
        labs: list[str] = []
        for e in sorted(c["ends"]):
            lab = fmt.month(e.isoformat())
            if lab not in labs:
                labs.append(lab)
        c["label"] = " / ".join(labs)
        c["axis"] = c["label"] if len(labs) < 3 else f"{labs[0]} to {labs[-1]}"          # under a chart (ov r32: Adobe's, Salesforce's and Intuit's years, "Jul 2021 / Nov 2021 / Jan 2022")
    return cols[-most:]


def year_cols(cmp: Cmp, prefix: str, syms: list[str] | None = None, most: int = YEARS_MOST) -> list[dict]:
    every = [(e, s, y.label) for s in cmp.syms for y in cmp.m(s).statements.years if (e := _end(y.label, y.end)) is not None]
    pts = [(e, s, lab) for e, s, lab in every if s in (syms or cmp.syms) and R.usable(cmp.cs, R.ref(s, f"{prefix}@{lab}"))]
    return columns(pts, most, years=True, cut=year_cut(every))          # (one start for every figure, so a page's years are the next one's)


def gaps_note(cmp: Cmp, cols: list[dict], syms: list[str], what: str = "no figure") -> str:
    """A plain line naming each company's periods in the chart's columns it has no figure for ("" when none)."""
    if len(cols) < 2:
        return ""
    first = {s: next((i for i, c in enumerate(cols) if s in c["of"]), None) for s in syms}
    parts = []
    for s in syms:
        if first[s] is None:
            continue
        miss = [c["label"] for c in cols[first[s]:] if s not in c["of"]]
        late = [c["label"] for c in cols[:first[s]]]
        bits = []
        if late:
            bits.append("from " + cols[first[s]]["label"] + " only")
        if miss:
            bits.append("not for " + names_said(miss))
        if bits:
            parts.append(f"{cmp.short(s)}: " + "; ".join(bits))
    if not parts:
        return ""
    t = f"Figures stored ({what} where a line has no point): " + "; ".join(parts) + "."
    return safe_words(t, "Where a company has no figure for a period, its line has no point there.")


# ---------- the blocks ----------
def lines(cmp: Cmp, bid: str, title: str, prefix: str, how: str, syms: list[str] | None = None, cols: list[dict] | None = None,
          span: int = 12) -> Block | None:
    """A line a company over the aligned periods (a period-led id prefix "st:sales"): one measure, every company on one scale."""
    syms = syms or cmp.syms
    if cmp.apart(prefix):
        return None
    cols = cols if cols is not None else year_cols(cmp, prefix, syms)
    series = []
    for s in syms:
        pts = [{"label": c["axis"], "value": cmp.raw(s, f"{prefix}@{c['of'][s]}"), "cell": cmp.cell(s, f"{prefix}@{c['of'][s]}")}
               for c in cols if s in c["of"]]
        if pts:
            series.append({"name": cmp.name(s), "key": s, "ci": cmp.ci(s), "points": pts})
    if len(cols) < 2 or sum(1 for x in series if len(x["points"]) >= 2) < 1 or len(series) < min(2, len(syms)):
        return None
    note = gaps_note(cmp, cols, [x["key"] for x in series])
    return S.visual("time_line", bid, title, {"series": series, "labels": [c["axis"] for c in cols], **axis_unit(cmp, series)}, how + axis_note(cols),
                    excluded_note=note, span=span, min_h=2.6)


def axis_note(cols: list[dict]) -> str:
    """The words a chart needs whose axis names the first and the last month its companies' periods end in."""
    return " Under each point: the first and the last month the companies' periods end in." if any(c["axis"] != c["label"] for c in cols) else ""


def axis_unit(cmp: Cmp, series: list[dict]) -> dict:
    """The value axis's unit, from the figures' kind, so two charts side by side tick alike ("₹40,000 cr" on both, never "200,000" on one)."""
    kind = next((p["cell"].get("kind") for x in series for p in x["points"] if isinstance(p.get("cell"), dict) and p["cell"].get("kind")), "")
    u = {"amt": R.CR.amount_unit(cmp.m(cmp.syms[0])), "pct": "%", "chg": "%", "x": "x"}.get(kind, "")
    return {"unit": u} if u else {}


def bars(cmp: Cmp, bid: str, title: str, inner_of, how: str, syms: list[str] | None = None, span: int = 12) -> Block | None:
    """A bar a company of one figure (`inner_of(sym)`: its id, or None where it has none)."""
    items, missing = [], []
    for s in syms or cmp.syms:
        got = inner_of(s)
        inner = ids(got)
        if inner and cmp.ok(s, inner):
            items.append({"name": cmp.name(s), "key": s, "ci": cmp.ci(s), "value": cmp.raw(s, inner), "cell": cmp.cell(s, inner)})
        else:
            missing.append((s, why_missing(cmp, s, got, inner)))
    if len(items) < 2:
        return None
    # largest first, each bar its company's colour (no bar set apart): the same order on the page and in the file
    items.sort(key=lambda i: -i["value"])
    note = safe_words("Not drawn: " + "; ".join(f"{cmp.short(x)} ({w})" for x, w in missing) + ".", "Some companies have no such figure stored.") \
        if missing else ""
    return S.visual("share_bars", bid, title, {"items": items, "keep_order": False, "top_n": len(items)}, how, excluded_note=note,
                    span=span, min_h=1.4)


def why_missing(cmp: Cmp, s: str, got, inner: str | None) -> str:
    """Why a company has no bar, in words: not a measure of its business, not filed for the year, or not stored (with its state)."""
    if got is None:
        return "not a measure of its business"
    if isinstance(got, tuple):
        return got[1][:1].lower() + got[1][1:]
    if inner and cmp.apart(inner):
        return f"filed in {cmp.m(s).header.currency}"
    st = R.state(cmp.cs, R.ref(s, inner)) if inner else ""
    return {"not_meaningful": "not meaningful: its base is too small", "n.a.": "not applicable"}.get(st, "no figure stored for it")


def table(cmp: Cmp, bid: str, title: str, cols_def: list[tuple[str, str, object]], how: str = "", priority: int = 2,
          appendix: bool = False, syms: list[str] | None = None) -> Block | None:
    """A row a company, a column a figure: cols_def [(column id, label, inner_of(sym) -> id | None | ("text", words))]. A company with no
    figure under the id prints "–" (not stored), one the measure does not apply to "n.a.": never a zero."""
    rows = []
    for s in syms or cmp.syms:
        cells = {"co": cmp.name(s)}
        for cid, _lab, fn in cols_def:
            cells[cid] = cell_of(cmp, s, fn(s))
        rows.append(S.row(s, cells))
    # ov r1 (KLA, Applied Materials and Lam Research: "Not stored" down the whole of Capex and Free cash flow): a column with a figure for no company is left out
    kept = [c for c in cols_def if any(not isinstance(r["cells"][c[0]], dict) or r["cells"][c[0]].get("text") not in ("Not stored", "n.a.", "–") for r in rows)]
    if not kept:          # (Phillips 66, Valero and Marathon Petroleum: three pages of a table with the companies' names and nothing beside them)
        return None          # (CSX, Norfolk Southern and Union Pacific: "–" down every growth rate, and three names under their bars)
    if len(kept) < len(cols_def):
        cols_def = kept
        for r in rows:
            r["cells"] = {k: v for k, v in r["cells"].items() if k == "co" or k in {c[0] for c in kept}}
    cols = [S.col("co", "Company")] + [S.col(cid, lab, True) for cid, lab, _fn in cols_def]
    t = S.table(bid, title, cols, rows, how, priority=priority, appendix=appendix)
    # the name column as wide as the longest name, the figures sharing the rest evenly (theme layout/table: TableSpec.even)
    return t.model_copy(update={"meta": {**t.meta, "even": True}})


def common_col(cmp: Cmp, prefix: str, syms: list[str] | None = None) -> dict | None:
    """The one year every company is compared in for a period-led id: the latest column (years ending within six months of each other)
    that every company holding the line at all has a figure in; without one, the latest column most of them share. None when no company
    holds the line."""
    key = (prefix, tuple(syms or cmp.syms))
    memo = cmp.__dict__.setdefault("_common", {})
    if key not in memo:
        cols = year_cols(cmp, prefix, syms, most=60)
        having = {x for c in cols for x in c["of"]}
        full = [c for c in cols if having <= set(c["of"])]
        memo[key] = full[-1] if full else (max(reversed(cols), key=lambda c: len(c["of"])) if cols else None)
    return memo[key]


def holders(cmp: Cmp, prefix: str) -> set[str]:
    return {x for c in year_cols(cmp, prefix, None, most=60) for x in c["of"]}


def at_year(prefix: str, cmp: Cmp, applies=None):
    """inner_of: the company's figure in the one year every company is compared in (common_col), so no figure is set beside another of
    another year; a company with none there says why: "Not stored for <its year>" (its year is filed, the line not held), "Not
    filed for <year>" (no year of its own there yet), "Not stored" (it has none of it), n.a. (`applies` says it is not a measure of its business). A ratio with no year-by-year series stored for any company is its
    own latest figure ("co:<SYM>:<ratio>")."""
    def fn(s):
        if applies is not None and not applies(s):
            return None
        c = common_col(cmp, prefix)
        if c is None:
            if prefix.startswith("rs:"):
                return f"co:{s}:{prefix[3:]}"
            return ("text", "Not stored")
        if s in c["of"]:
            return f"{prefix}@{c['of'][s]}"
        if s not in holders(cmp, prefix):
            return ("text", "Not stored")
        # ov r1 (round 33, Broadcom beside NVIDIA and AMD: "Not filed for Dec 2025 / Jan 2026", its own year of Oct 2025 filed and its balance sheet not held)
        mine = own_year(cmp, s, c)
        return ("text", f"Not stored for {mine}" if mine else f"Not filed for {c['label']}")
    return fn


def own_year(cmp: Cmp, s: str, c: dict) -> str:
    """The company's own year that belongs in a column of years, by its statements ("Oct 2025"); "" when it has none there."""
    ends = [e for y in cmp.m(s).statements.years if (e := _end(y.label, y.end)) is not None]
    if c.get("turn") is not None:
        cut = year_cut([(e, x, y.label) for x in cmp.syms for y in cmp.m(x).statements.years if (e := _end(y.label, y.end)) is not None])
        ends = [e for e in ends if cut is not None and int((e.toordinal() - cut) // YEAR) == c["turn"]]
    else:
        ends = [e for e in ends if abs((e - c["end"]).days) <= YEAR_SPAN_DAYS]
    return fmt.month(min(ends, key=lambda e: abs((e - c["end"]).days)).isoformat()) if ends else ""


def year_of(cmp: Cmp, prefix: str) -> str:
    """The year label a period-led id is compared in ("Mar 2026", "Dec 2025 / Mar 2026"), "" when none."""
    c = common_col(cmp, prefix)
    return c["label"] if c else ""


def ids(x) -> str | None:
    """An inner_of's answer as an id (None for n.a. or a reason in words)."""
    return x if isinstance(x, str) else None


def own(key: str, applies=None):
    """inner_of: the company's own figure ("co:<SYM>:<key>"); None (n.a.) where `applies(sym)` says it is not a measure of its business."""
    def fn(s):
        return f"co:{s}:{key}" if applies is None or applies(s) else None
    return fn


def section(sid: str, kind: str, title: str, headline: list[dict], blocks: list) -> object | None:
    bs = [b for b in blocks if b is not None]
    if not bs:
        return None
    return S.section(sid, kind, title, headline or [{"text": title}], bs)


def compared(cmp: Cmp, sec):
    """ov r1 (Tech Mahindra beside two companies with one year each: four pages of a table with one row of figures and two of "Not stored", "Return on
    equity: Tech Mahindra 17.5%"): a page whose figures only one of the companies has compares nothing. It is named among what isn't compared. The market
    value, on the first pages already, doesn't count."""
    if sec is None:
        return None
    has = lambda c: isinstance(c, dict) and c.get("ref") and isinstance(c.get("value"), (int, float))          # noqa: E731
    hold = {r["key"] for b in sec.blocks if b.kind == "table" for r in b.rows or [] for k, c in r["cells"].items() if k != "cap" and has(c)}
    if len(hold) >= 2 or not hold and any(b.visual for b in sec.blocks):
        return sec
    if not hold:          # (the same three: "Valuation now and against its own history" over their market values alone)
        cmp.omit(sec.id, "no multiple is stored for these companies" if sec.id == "valuation" else "none of these companies has these figures stored")
        return None
    cmp.omit(sec.id, safe_words(f"only {cmp.short(next(iter(hold)))} has these figures stored", "only one of these companies has these figures stored"))
    return None


def figures_line(cmp: Cmp, lead: str, inner_of, syms: list[str] | None = None, tail=None) -> list[dict]:
    """"<lead>: A ₹X, B ₹Y and C ₹Z": each company's figure beside its name (those it has)."""
    got = [(s, inner_of(s)) for s in syms or cmp.syms]
    got = [(s, i) for s, i in got if ids(i) and cmp.ok(s, i)]
    if not got:
        return []
    out: list[dict] = [{"text": lead + ": "}]
    for k, (s, inner) in enumerate(got):
        if k:
            out.append({"text": " and " if k == len(got) - 1 else "; "})
        out += [cmp.name(s), {"text": " "}, cmp.cell(s, inner)]
        if tail:
            out += tail(s)
    return out


# ---------- titles that state a finding (by rule, from the stored figures; no AI) ----------
# a measure's sentences: (the most, the least, two companies, all the same). {A} and {B} are companies (several when tied), {v} and {w}
# their figures as printed. Descriptive only: which is larger, never which is better.
FINDINGS = {
    "cap": ("{A} {is} the largest by market value, {v}", "{B} the smallest, {w}", "{A} {is} larger by market value, {v}, than {B}, {w}",
            "{A} have the same market value, {v}"),
    "sales": ("{A} had the largest {top}{yr}, {v}", "{B} the smallest, {w}", "{A} had the larger {top}{yr}, {v}, against {w} for {B}",
              "{A} had the same {top}{yr}, {v}"),
    "sales_cagr_5y": ("{A}'s {top} grew fastest over five years, {v} a year", "{B}'s slowest, {w}",
                      "{A}'s {top} grew faster over five years, {v} a year, against {w} for {B}", "{A}'s {top} grew at the same rate over five years, {v}"),
    "profit_cagr_5y": ("{A}'s profit grew fastest over five years, {v} a year", "{B}'s slowest, {w}",
                       "{A}'s profit grew faster over five years, {v} a year, against {w} for {B}", "{A}'s profit grew at the same rate over five years, {v}"),
    "net_margin": ("{A} kept the largest share of its {top} as profit{yr}, a net margin of {v}", "{B} the smallest, {w}",
                   "{A} kept a larger share of its {top} as profit{yr}, a net margin of {v}, against {w} for {B}", "{A} had the same net margin{yr}, {v}"),
    "ebitda_margin": ("{A} had the highest EBITDA margin{yr}, {v}", "{B} the lowest, {w}", "{A}'s EBITDA margin was higher{yr}, {v}, than {B}'s, {w}",
                      "{A} had the same EBITDA margin{yr}, {v}"),
    "roe": ("{A} earned the most on {its} equity{yr}, {v}", "{B} the least, {w}", "{A} earned more on {its} equity{yr}, {v}, than {B}, {w}",
            "{A} earned the same on their equity{yr}, {v}"),
    "roa": ("{A} earned the most on {its} assets{yr}, {v}", "{B} the least, {w}", "{A} earned more on {its} assets{yr}, {v}, than {B}, {w}",
            "{A} earned the same on their assets{yr}, {v}"),
    "net_worth": ("{A} {has} the largest net worth{yr}, {v}", "{B} the smallest, {w}", "{A} {has} the larger net worth{yr}, {v}, against {w} for {B}",
                  "{A} have the same net worth{yr}, {v}"),
    "debt_equity": ("{A} borrowed the most against {its} equity{yr}, {v} debt to equity", "{B} the least, {w}",
                    "{A} borrowed more against {its} equity{yr}, {v} debt to equity, than {B}, {w}", "{A} had the same debt to equity{yr}, {v}"),
    "fcf": ("{A} generated the most free cash{yr}, {v}", "{B} the least, {w}", "{A} generated more free cash{yr}, {v}, than {B}, {w}",
            "{A} generated the same free cash{yr}, {v}"),
    "cfo": ("{A} generated the most cash from {its} operations{yr}, {v}", "{B} the least, {w}", "{A} generated more cash from its operations{yr}, {v}, than {B}, {w}",
            "{A} generated the same cash from their operations{yr}, {v}"),
    "pe": ("{A} {is} priced at the highest multiple of {its} earnings, {v}", "{B} at the lowest, {w}",
           "{A} {is} priced at a higher multiple of {its} earnings, {v}, than {B}, {w}", "{A} are priced at the same multiple of their earnings, {v}"),
    "pe_month": ("{A}'s P/E at the latest month end is the highest, {v}", "{B}'s the lowest, {w}", "{A}'s P/E at the latest month end, {v}, is higher than {B}'s, {w}",
                 "{A} have the same P/E at the latest month end, {v}"),
    "pb": ("{A} {is} priced at the highest multiple of {its} book, {v}", "{B} at the lowest, {w}",
           "{A} {is} priced at a higher multiple of {its} book, {v}, than {B}, {w}", "{A} are priced at the same multiple of their book, {v}"),
    "red": ("{A} filed the most red-flag filings over the years read, {v}", "{B} the fewest, {w}",
            "{A} filed more red-flag filings over the years read, {v}, than {B}, {w}", "{A} filed the same number of red-flag filings over the years read, {v}"),
    "growth_needed": ("Today's price needs the most growth from {A}, {v} a year", "the least from {B}, {w}",
                      "Today's price needs more growth from {A}, {v} a year, than from {B}, {w}", "Today's price needs the same growth from {A}, {v} a year"),
    "kpi": ("{m}: highest at {A}, {v}", "lowest at {B}, {w}", "{m}: higher at {A}, {v}, than at {B}, {w}", "{m}: the same at {A}, {v}"),
}


# R211: the growth titles where a company's figure is a fall: (some grew and some fell, the least; two companies; every one fell: the least
# fall, the most; two companies; all the same). {v} and {w} print a fall as its size after "fell"
FALLS = {
    key: ("{B}'s fell {w}", "{A}'s " + noun + " grew {v} a year over five years; {B}'s fell {w}",
          "{A}'s " + noun + " fell least over five years, {v} a year", "{B}'s most, {w}",
          "{A}'s " + noun + " fell less over five years, {v} a year, against {w} for {B}",
          "{A}'s " + noun + " fell at the same rate over five years, {v}")
    for key, noun in (("sales_cagr_5y", "{top}"), ("profit_cagr_5y", "profit"))}


# rel247: the titles of a measure where a company made a loss, so none says it "earned more" or "kept a larger share": (the least where some made a
# profit; two companies, one of them; every one a loss: the smallest loss; the largest; two companies; all the same). A net margin's and a cash
# amount's {w} is the loss's size after the word that says it is one; a return keeps its minus
LOSSES = {
    "net_margin": ("{B} made a net loss of {w} of {its} {top}", "{A} kept {v} of its {top} as profit{yr}; {B} made a net loss of {w}",
                   "{A} lost the least of {its} {top}{yr}, a net loss of {v}", "{B} the most, {w}",
                   "{A} lost a smaller share of its {top}{yr}, {v}, than {B}, {w}", "{A} lost the same share of their {top}{yr}, {v}"),
    "ebitda_margin": ("{B}'s was below nil, {w}", "{A}'s EBITDA margin was {v}{yr}; {B}'s was below nil, {w}",
                      "Every EBITDA margin was below nil{yr}: {A}'s was nearest it, {v}", "{B}'s furthest, {w}",
                      "Both EBITDA margins were below nil{yr}: {A}'s {v}, {B}'s {w}", "{A} had the same EBITDA margin{yr}, {v}, below nil"),
    "roe": ("{B} lost money on {its} equity, {w}", "{A} earned {v} on its equity{yr}; {B} lost money on its own, {w}",
            "Every company lost money on its equity{yr}: {A} the least, {v}", "{B} the most, {w}",
            "Both lost money on their equity{yr}: {A} {v}, {B} {w}", "{A} lost money on their equity at the same rate{yr}, {v}"),
    "roa": ("{B} lost money on {its} assets, {w}", "{A} earned {v} on its assets{yr}; {B} lost money on its own, {w}",
            "Every company lost money on its assets{yr}: {A} the least, {v}", "{B} the most, {w}",
            "Both lost money on their assets{yr}: {A} {v}, {B} {w}", "{A} lost money on their assets at the same rate{yr}, {v}"),
    "fcf": ("{B} spent {w} more than {its} operations brought in", "{A} generated {v} of free cash{yr}; {B} spent {w} more than its operations brought in",
            "Every company spent more than its operations brought in{yr}: {A} the least, {v}", "{B} the most, {w}",
            "Both spent more than their operations brought in{yr}: {A} {v} more, {B} {w}", "{A} each spent {v} more than their operations brought in{yr}"),
    "cfo": ("{B}'s operations used {w}", "{A}'s operations brought in {v}{yr}; {B}'s used {w}", "Every company's operations used cash{yr}: {A}'s the least, {v}",
            "{B}'s the most, {w}", "Both companies' operations used cash{yr}: {A}'s {v}, {B}'s {w}", "{A}'s operations used the same cash{yr}, {v}"),
}
SIZED = ("net_margin", "fcf", "cfo")          # the losses said as a size (refs.SIZE)


def _fill(t: str, parts: dict, words: dict) -> list[dict]:
    """A sentence's spans: its words with each {X} put in (a list of spans for a company or a figure, words for the rest)."""
    import re
    out: list[dict] = []
    for bit in re.split(r"(\{[a-zA-Z_]+\})", t):
        if not bit:
            continue
        key = bit[1:-1] if bit.startswith("{") and bit.endswith("}") else None
        if key in parts:
            out += parts[key]
        elif key in words:
            if words[key]:
                out.append({"text": words[key]})
        else:
            out.append({"text": bit})
    # a name ending in s takes an apostrophe alone ("Voltas' P/E")
    for i in range(1, len(out)):
        if set(out[i]) == {"text"} and out[i]["text"].startswith("'s") and str(out[i - 1].get("text", "")).endswith("s") and "name" in out[i - 1]:
            out[i] = {"text": "'" + out[i]["text"][2:]}
    # joined words as one span each (N3 reads a line's words whole)
    merged: list[dict] = []
    for sp in out:
        if merged and set(sp) == {"text"} and set(merged[-1]) == {"text"}:
            merged[-1] = {"text": merged[-1]["text"] + sp["text"]}
        else:
            merged.append(sp)
    return merged


def finding(cmp: Cmp, key: str, inner_of, syms: list[str] | None = None, yr: str = "", measure: str = "", tkey: str = "") -> list[dict] | None:
    """The page's title from the companies' figures of one measure (`inner_of`): the largest and the smallest (ties named together: two
    figures that print the same are the same), or all the same. None when any company on the page has no plain figure of it (a title never
    uses a measure only some companies have) or the measure has titled another page already."""
    syms = list(syms or cmp.syms)
    tkey = tkey or key
    if len(syms) < 2 or tkey in cmp.__dict__.setdefault("_titled", set()):
        return None
    got = []
    for s in syms:
        i = ids(inner_of(s))
        if not i or not cmp.ok(s, i):
            return None
        got.append((s, i, cmp.raw(s, i), cmp.cell(s, i)))
    groups: dict[str, list] = {}
    for g in got:
        groups.setdefault(g[3]["text"], []).append(g)
    order = sorted(groups.values(), key=lambda gs: gs[0][2])
    lo, hi = order[0], order[-1]
    most, least, two, same = FINDINGS[key]
    down = lambda gs: str(gs[0][3]["text"]).startswith("−")            # noqa: E731  (as printed: a figure that rounds to nil is no loss)
    turned = FALLS.get(key) or LOSSES.get(key)
    if turned and down(lo):
        some_least, some_two, f_most, f_least, f_two, f_same = turned

        def size(g):
            return (g[0], g[1], g[2], cmp.cell(g[0], g[1] + R.CR.SIZE)) if key in FALLS or key in SIZED else g
        lo = [size(g) for g in lo]
        if down(hi):
            hi = [size(g) for g in hi]
            most, least, two, same = f_most, f_least, f_two, f_same
        else:
            least, two = some_least, some_two

    def names(gs):
        return name_spans(cmp, [g[0] for g in gs])
    plural = len(hi) > 1
    # ov r1 ("the largest net worth in the year to Mar 2026"): a balance is of a day, the year's end
    at = f" at the end of {yr}" if key in BALANCES else f" in the year to {yr}"
    words = {"top": cmp.top_word().lower(), "yr": at if yr else "", "m": measure,
             "is": "are" if plural else "is", "has": "have" if plural else "has", "its": "their" if plural else "its"}
    if len(order) == 1:
        spans = _fill(same, {"A": names(hi), "v": [hi[0][3]]}, words)
    elif len(syms) == 2:
        spans = _fill(two, {"A": names(hi), "v": [hi[0][3]], "B": names(lo), "w": [lo[0][3]]}, words)
    else:
        spans = _fill(most, {"A": names(hi), "v": [hi[0][3]]}, words) + [{"text": "; "}] + \
            _fill(least, {"B": names(lo), "w": [lo[0][3]]}, {**words, "is": "is", "has": "has", "its": "their" if len(lo) > 1 else "its"})
    if any(S.numbers_in(sp["text"]) for sp in spans if set(sp) == {"text"}):
        return None
    cmp._titled.add(tkey)
    return spans


BALANCES = frozenset({"net_worth", "debt_equity"})


def first_finding(cmp: Cmp, *tries) -> list[dict] | None:
    """The first of `tries` [(key, inner_of, syms, yr)] that makes a title."""
    for t in tries:
        key, fn = t[0], t[1]
        if not key:
            continue
        syms = t[2] if len(t) > 2 else None
        yr = t[3] if len(t) > 3 else ""
        got = finding(cmp, key, fn, syms, yr)
        if got:
            return got
    return None


# ---------- the pages ----------
def when(cmp: Cmp, prefix: str) -> str:
    """", year to Mar 2026" for a title, "" when the line is not stored."""
    y = year_of(cmp, prefix)
    return (f", end of {y}" if prefix.split(":")[-1] in BALANCES | {"borrowings", "debt"} else f", year to {y}") if y else ""


def cell_of(cmp: Cmp, s: str, got) -> dict:
    """An inner_of's answer as a cell: the figure, its reason in words, or n.a."""
    return cmp.shown(s, got) if isinstance(got, str) else {"text": got[1]} if isinstance(got, tuple) else {"text": "n.a."}


def _glance_note(shown: set[str]) -> str:
    """What the scorecard's columns are, only those it has (ov r1: "ROCE return on capital employed" under three banks, which have no such column)."""
    said = ["Every company in the same year"]
    said += ["growth is compound a year over the five years to each one's latest year"] if "g5" in shown else []
    ret = [w for k, w in (("roe", "ROE is return on equity"), ("roce", "ROCE return on capital employed")) if k in shown]
    said += [", ".join(ret) if len(ret) > 1 or not ret else ret[0].replace("ROCE return", "ROCE is return")] if ret else []
    mult = [w for k, w in (("pe", "P/E"), ("pb", "P/B")) if k in shown]
    said += [" and ".join(mult) + " at each one's latest close"] if mult else []
    return "; ".join(said) + ". n.a.: not a measure of that company's business; – or Not stored: the company has no such figure stored."


def glance_card(cmp: Cmp, alone: bool = False):
    """The scorecard: a row a company, a column a measure, every company in the same year (common_col)."""
    top = cmp.top_word()
    defs = [("sales", top, at_year("st:sales", cmp)),
            ("g5", f"{top} growth, five years", own("sales_cagr_5y")),
            ("nm", "Net margin", at_year("rs:net_margin", cmp)),
            ("roe", "ROE", at_year("rs:roe", cmp)),
            ("roce", "ROCE", at_year("rs:roce", cmp, lambda s: not cmp.fin(s))),
            ("pe", "P/E", own("pe")),
            ("pb", "P/B", own("pb"))]
    # seven measures at most: their figures then sit in a grid whose rows fill the page (profit's growth is on the size page)
    used = [(cid, lab, fn) for cid, lab, fn in defs if any((i := ids(fn(s))) and cmp.ok(s, i) for s in cmp.syms)]
    if not used:
        return None
    rows = [{"key": s, "name": cmp.name(s), "cells": {cid: cell_of(cmp, s, fn(s)) for cid, _lab, fn in used}} for s in cmp.syms]
    cols = [{"id": cid, "label": lab, "better": "higher"} for cid, lab, _fn in used]
    return S.visual("scorecard", "glance", f"At a glance{when(cmp, 'st:sales')}", {"rows": rows, "cols": cols, "scale": "level"},
                    "A row a company, a column a measure: the darker the cell, the higher the figure among the companies shown. It says "
                    "where each figure stands, not which company is better.",
                    excluded_note=_glance_note({cid for cid, _lab, _fn in used}),
                    # on a page of its own (the first page says what isn't compared) its rows take the room, never a strip on an empty page
                    min_h=(1.6 + 0.8 * len(rows)) if alone else 1.2 + 0.42 * len(rows))


def cover(cmp: Cmp, warning: str):
    """The first page, at a glance: each company's market value (the tiles the cover prints too), the scorecard and who they are."""
    tiles = [{"label": cmp.short(s), "ci": cmp.ci(s), "value": cmp.cell(s, f"co:{s}:cap"), "sub": [{"text": "market value"}], "series": []}
             for s in cmp.syms if cmp.ok(s, f"co:{s}:cap")]
    blocks = []
    if tiles:
        blocks.append(S.visual("kpi_tiles", "cover_tiles", "Market value", {"tiles": tiles},
                               "Each company's market value at its latest stored close.", min_h=1.2))
    if warning:
        # a warning, not a refusal: said on the first page with what can't be compared and why; the scorecard then takes a page of its own
        t = not_compared_table(cmp, how=warning.split(". ")[0] + ". What can't be set side by side is named here, with why.")
        blocks.append(t if t is not None else S.words("industries", [{"text": warning}], priority=2))
    else:
        blocks.append(glance_card(cmp))
        blocks.append(not_compared_table(cmp))
    head = first_finding(cmp, ("cap", own("cap"))) or figures_line(cmp, "Market value", lambda s: f"co:{s}:cap") or \
        name_spans(cmp, cmp.syms) + [{"text": " side by side, from their filed figures"}]
    return section("cover", "cover", "At a glance", head, blocks)


FACE_MOST, FACE_LEAST = 8, 3


def face_measures(cmp: Cmp) -> list[dict]:
    """deck241: the measures the companies face each other on: the first FACE_MOST that two or more of them have, each company in the same
    year (at_year), at each one's latest close for a market figure."""
    top = cmp.top_word()
    defs = [("cap", "Market value", own("cap")), ("sales", f"{top} in a year", at_year("st:sales", cmp)), ("profit", "Net profit", at_year("st:profit", cmp)),
            ("sales_cagr_5y", f"{top} growth, five years", own("sales_cagr_5y")),
            ("net_margin", f"Profit kept from {top.lower()}", at_year("rs:net_margin", cmp)), ("roe", "Return on equity", at_year("rs:roe", cmp)),
            ("pb", "Price to book value", own("pb")), ("div_yield", "Dividend yield", own("div_yield")),
            # in place of one of those two of them do not have
            ("pe", "Price to earnings", own("pe")), ("roce", "Return on capital", at_year("rs:roce", cmp, lambda s: not cmp.fin(s))),
            ("roa", "Return on assets", at_year("rs:roa", cmp))]
    out = []
    for key, name, fn in defs:
        got = {s: ids(fn(s)) for s in cmp.syms}
        if sum(1 for s, i in got.items() if i and cmp.ok(s, i)) < 2:
            continue
        cells = {s: cmp.cell(s, i) if i and cmp.ok(s, i) else {"text": FACE_NONE.get(cell_of(cmp, s, fn(s))["text"], "–")} for s, i in got.items()}
        out.append({"key": key, "name": name, "cells": cells})
    return out[:FACE_MOST]


FACE_NONE = {"n.a.": "n.a.", "n.m.": "n.m."}


def face_leads(cmp: Cmp, measures: list[dict]) -> dict[str, int]:
    """On how many of the measures each company alone has the largest figure (two that print the same are the same)."""
    out = dict.fromkeys(cmp.syms, 0)
    for m in measures:
        got = {s: c for s, c in m["cells"].items() if isinstance(c.get("value"), (int, float))}
        top = max(got.values(), key=lambda c: c["value"])["text"]
        lead = [s for s, c in got.items() if c["text"] == top]
        if len(lead) == 1:
            out[lead[0]] += 1
    return out


def face(cmp: Cmp):
    """deck241 (the owner, 25 Dec: the approved deck pictures): the companies' measures face to face, for the deck alone; every figure on it
    is printed with its bar, and the scorecard and the pages behind it have them again with the rest."""
    from ...theme_engine.narrative.text import number_word
    measures = face_measures(cmp)
    if len(measures) < FACE_LEAST:
        return None
    n, two = len(measures), len(cmp.syms) == 2
    leads = face_leads(cmp, measures)
    most = max(leads.values())
    best = [s for s in cmp.syms if leads[s] == most]
    word = "larger" if two else "largest"
    # ov r1 (Union Pacific: "has the largest figure on four of these four")
    on = f"all {number_word(n)} of these" if most == n else f"{number_word(most)} of these {number_word(n)}"
    if not most or len(best) == len(cmp.syms) > 2:
        head = name_spans(cmp, cmp.syms) + [{"text": f", the same {number_word(n)} measures side by side"}]
    elif len(best) == 1:
        head = name_spans(cmp, best) + [{"text": f" has the {word} figure on {on}"}]
    else:
        head = name_spans(cmp, best) + [{"text": f" each have the {word} figure on {on}"}]
    yr = year_of(cmp, "st:sales")
    sub = ("Each pair of bars is on its own scale, and the longer bar is the larger figure." if two else
           "Each row is on its own scale: the longest bar is the largest figure.") + " Larger is not always better." + (
               f" {cmp.top_word()}, profit and returns: year to {yr}." if yr else "")
    # round 42 (Analog Devices beside Texas Instruments: sales of the year to Oct 2025 over a growth rate that runs to Oct 2026)
    if any(x["key"] == "sales_cagr_5y" for x in measures) and cagr_ends(cmp):
        sub += " Growth: to each one's latest year."
    b = S.visual("face_bars", "face", "", {"measures": measures, "order": list(cmp.syms), "names": {s: cmp.name(s) for s in cmp.syms}, "sub": sub,
                                           "deck_only": True},
                 "A row a measure, a bar a company, each row on its own scale: the full colour marks the larger figure of the row.", min_h=2.6)
    return S.section("face", "face", "Face to face", head, [b])


def cagr_ends(cmp: Cmp) -> str:
    """" (HDFC Bank's to Mar 2026; X's to Dec 2025)" when the companies' growth rates run to years ending in different months, else ""."""
    ends = {}
    for s in cmp.syms:
        fv = cmp.m(s).ratios.values.get("sales_cagr_5y")
        lab = fv.period.label if fv is not None and fv.period is not None else ""
        if lab:
            ends[s] = lab
    if len(set(ends.values())) <= 1:
        return ""
    return safe_words(" (" + "; ".join(f"{cmp.short(s)}'s to {lab}" for s, lab in ends.items()) + ")", " (to years ending in different months)")


def size(cmp: Cmp):
    top = cmp.top_word()
    a = lines(cmp, "sales_years", f"{top} by year", "st:sales",
              "A line a company, a point a year, oldest on the left, on one scale; each company's filed figure.", span=6)
    b = lines(cmp, "profit_years", "Net profit by year", "st:profit",
              "A line a company, a point a year, on one scale; each company's filed net profit.", span=6)
    # ov252: accounts in different currencies have no chart of their amounts: each company's own stand in the table
    own_money = [("sales", f"{top}{when(cmp, 'st:sales')}", at_year("st:sales", cmp)), ("profit", "Net profit", at_year("st:profit", cmp))] if cmp.apart("st:sales") else []
    t = table(cmp, "growth", "Growth a year", [*own_money,
        ("s3", f"{top}, three years", own("sales_cagr_3y")), ("s5", f"{top}, five years", own("sales_cagr_5y")),
        ("s10", f"{top}, ten years", own("sales_cagr_10y")), ("p3", "Profit, three years", own("profit_cagr_3y")),
        ("p5", "Profit, five years", own("profit_cagr_5y")), ("p10", "Profit, ten years", own("profit_cagr_10y"))],
        "Compound growth a year over the years named, each company to its latest year" + cagr_ends(cmp) + "; n.m. where the first year's "
        "figure is too small (or "
        "a loss) for a rate to mean anything.")
    if a is None and b is None and t is None:
        cmp.omit("size", "fewer than two years of sales are stored for these companies")
        return None
    if a is None:
        a = bars(cmp, "sales_latest", f"{top}{when(cmp, 'st:sales')}", at_year("st:sales", cmp), "A bar a company, the largest first, every company in the same year.")
    head = first_finding(cmp, ("sales_cagr_5y", own("sales_cagr_5y")), ("profit_cagr_5y", own("profit_cagr_5y")),
                         ("sales", at_year("st:sales", cmp), None, year_of(cmp, "st:sales"))) or \
        figures_line(cmp, f"{top}{when(cmp, 'st:sales')}", at_year("st:sales", cmp))
    return section("size", "size", "Size and growth", head, [a, b, t])


OUTSIDE_SAID = {"other_income": "all of the profit before tax came from other income and one-offs", "other_most": "half or more of the profit before tax came from other "
                "income and one-offs", "after_tax": "net profit was well above the profit before tax", "ebitda": "net profit was above the operating profit (EBITDA)",
                "sales": "net profit was above the whole sales"}


def _lifted(cmp: Cmp, prefix: str = "rs:net_margin", what: str = "net margin") -> tuple[str, bool]:
    """The companies whose net margin (or return on equity) of the year compared is not from the business alone, and why, in a sentence ("" for none); and whether the highest
    figure is one of theirs."""
    from ...theme_engine.narrative.text import join_and
    from ..docs import per100
    col = common_col(cmp, prefix)
    got: dict[str, list[str]] = {}
    for s in cmp.syms:
        y = (col or {}).get("of", {}).get(s)
        if y and (out := per100.outside(cmp.m(s), y)):
            got.setdefault(out, []).append(s)
    if not got:
        return "", False
    v = {s: cmp.raw(s, f"{prefix}@{y}") for s, y in col["of"].items()}
    v = {s: x for s, x in v.items() if x is not None}
    leads = bool(v) and any(v.get(s) == max(v.values()) for ss in got.values() for s in ss)
    whose = [f"{join_and([cmp.name(s)['text'] for s in ss])} ({OUTSIDE_SAID[k]})" for k, ss in got.items()]
    return safe_words(f"Not from the business alone, the {what} of {join_and(whose)}.", f"Not every {what} here is from the business alone: other income, one-offs or a "
                      "gain after tax lift some of them."), leads


def _say(blocks: list, bid: str, words: str) -> None:
    """The words under the last picture of `bid` ("net_margin" by year, before the bars of the latest one)."""
    at = next((i for i in reversed(range(len(blocks))) if blocks[i] is not None and blocks[i].visual and blocks[i].id.startswith(bid)), None)
    if words and at is not None:
        blocks[at] = blocks[at].model_copy(update={"excluded_note": " ".join(x for x in (blocks[at].excluded_note, words) if x)})


def margins(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    # D3: the page leads with bars of the latest year (the pages before and after lead with lines)
    blocks = [bars(cmp, "net_margin_now", f"Net margin{when(cmp, 'rs:net_margin')}", at_year("rs:net_margin", cmp), "A bar a company, every company in the same year: net "
                   "profit as a share of " + cmp.top_word().lower() + ".")]
    if len(ops) >= 2:
        blocks.append(lines(cmp, "ebitda_margin", "EBITDA margin by year", "rs:ebitda_margin",
                            "A line a company, a point a year: operating profit before depreciation as a share of sales.", syms=ops, span=6))
    blocks.append(lines(cmp, "net_margin", "Net margin by year", "rs:net_margin",
                        "A line a company, a point a year: net profit as a share of " + cmp.top_word().lower() + ".", span=6 if len(ops) >= 2 else 12))
    blocks.append(table(cmp, "margins_now", f"Margins{when(cmp, 'rs:net_margin')}", [
        ("ebitda", "EBITDA margin", at_year("rs:ebitda_margin", cmp, lambda s: not cmp.fin(s))), ("net", "Net margin", at_year("rs:net_margin", cmp)),
        ("oi", OTHER_INCOME + ", share of profit before tax", at_year("rs:other_income_share_of_pbt", cmp, lambda s: not cmp.lender(s)))],
        "Every company in the same year. n.a.: EBITDA margin is not a measure of a lender's or an insurer's business (its interest is its "
        "cost of sales), and other income is part of a lender's business."))
    # ov r1 ("JSW Steel kept the largest share of its sales as profit": 63% of its profit before tax was other income and one-offs): the highest margin, when it is not from
    # the business alone, is no finding of the page; the companies are named under it with why (docs/per100.outside, as on their own decks)
    lifted, leads = _lifted(cmp)
    if leads and len(ops) == len(cmp.syms) and (its := bars(cmp, "ebitda_margin_now", f"EBITDA margin{when(cmp, 'rs:ebitda_margin')}", at_year("rs:ebitda_margin", cmp),
                                                             "A bar a company, every company in the same year: operating profit before depreciation as a share of sales.")):
        blocks[0] = its          # (the bars are of the title's margin)
    head = first_finding(cmp, ("net_margin", at_year("rs:net_margin", cmp), None, year_of(cmp, "rs:net_margin")) if not leads else ("", None),
                         ("ebitda_margin", at_year("rs:ebitda_margin", cmp), ops, year_of(cmp, "rs:ebitda_margin")) if len(ops) == len(cmp.syms) else ("", None)) \
        or figures_line(cmp, f"Net margin{when(cmp, 'rs:net_margin')}", at_year("rs:net_margin", cmp))
    _say(blocks, "net_margin", lifted)
    sec = section("margins", "margins", "Margins", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("margins", "no margin is stored for two years or more")
    return sec


def _lead_first(blocks: list) -> list:
    """The page's blocks with a picture first (picture-first, L6): a table moves after the first visual."""
    bs = [b for b in blocks if b is not None]
    vis = [b for b in bs if b.visual]
    return ([vis[0]] + [b for b in bs if b is not vis[0]]) if vis else bs


def _or_bars(blocks: list, *of) -> list:
    """ov r1 (three US companies with one year of returns stored: a page of three short rows over white space): a page with no line to draw leads with bars
    of the one year every company has."""
    if any(b is not None for b in blocks):
        return blocks
    drawn = [b for b in (bars(*x) for x in of) if b is not None]
    return [b.model_copy(update={"span": 6 if len(drawn) > 1 else 12}) for b in drawn]


def returns(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    fins = [s for s in cmp.syms if cmp.fin(s)]
    blocks = [lines(cmp, "roe_years", "Return on equity by year", "rs:roe", "A line a company, a point a year: net profit over average "
                    "shareholders' equity.", span=6)]
    if len(ops) >= 2:
        blocks.append(lines(cmp, "roce_years", "Return on capital employed by year", "rs:roce",
                            "A line a company, a point a year: operating profit over the capital it uses (equity and borrowings).",
                            syms=ops, span=6))
    elif len(fins) >= 2:
        blocks.append(lines(cmp, "roa_years", "Return on assets by year", "rs:roa", "A line a company, a point a year: net profit over "
                            "total assets.", syms=fins, span=6))
    blocks = _or_bars(blocks, (cmp, "roe_now", f"Return on equity{when(cmp, 'rs:roe')}", at_year("rs:roe", cmp), "A bar a company, every company in the same "
                               "year: net profit over shareholders' equity."),
                      *([(cmp, "roce_now", f"Return on capital employed{when(cmp, 'rs:roce')}", at_year("rs:roce", cmp), "A bar a company, every company in "
                          "the same year: operating profit over the capital it uses (equity and borrowings).", ops)] if len(ops) >= 2 else []))
    blocks.append(table(cmp, "returns_now", f"Returns{when(cmp, 'rs:roe')}", [
        ("roe", "Return on equity", at_year("rs:roe", cmp)), ("roce", "Return on capital employed", at_year("rs:roce", cmp, lambda s: not cmp.fin(s))),
        ("roa", "Return on assets", at_year("rs:roa", cmp))],
        "Every company in the same year. n.a.: return on capital employed is not a measure of a lender's or an insurer's business (its "
        "borrowing is its business); return on assets is the one read for them."))
    lifted, leads = _lifted(cmp, "rs:roe", "return on equity")
    _say(blocks, "roe", lifted)
    head = (first_finding(cmp, ("roe", at_year("rs:roe", cmp), None, year_of(cmp, "rs:roe")), ("roa", at_year("rs:roa", cmp), None, year_of(cmp, "rs:roa"))) if not leads else None) \
        or figures_line(cmp, f"Return on equity{when(cmp, 'rs:roe')}", at_year("rs:roe", cmp))
    sec = section("returns", "returns", "Returns", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("returns", "no return is stored for these companies")
    return compared(cmp, sec)


def _kpi_end(m: CompanyModel, kid: str, lab: str) -> date | None:
    k = next((x for x in m.lens.kpis if x.id == kid), None)
    fv = next((x for x in list(k.values) + list(k.history) if x.period.label == lab), None) if k else None
    return _end(lab, fv.period.end if fv else None)


KPI_POINTS = 5                  # periods an industry measure's line shows (two charts to a row: their labels fit)


def industry(cmp: Cmp):
    per = {s: {mm["id"]: mm for mm in L.measures(cmp.ctx[s])} for s in cmp.syms}
    order: list[str] = []
    for s in cmp.syms:
        for kid in per[s]:
            if kid not in order:
                order.append(kid)
    shared = [k for k in order if sum(1 for s in cmp.syms if k in per[s] and per[s][k]["shown"]) >= 2]
    fams = {cmp.family(s) for s in cmp.syms}
    if not shared:
        if any(per[s] for s in cmp.syms):
            cmp.omit("industry", "no measure of an industry's own is reported by two or more of these companies")
        else:
            cmp.omit("industry", "none of these companies has measures of an industry's own")
        return None

    def latest(s, kid):
        mm = per[s].get(kid)
        return f"kpi:{kid}@{mm['labels'][-1]}" if mm and mm["shown"] and mm["labels"] else None
    # the lead: every shared measure's latest figure, a row a company, a column a measure (each column one measure: C7)
    rows = []
    for s in cmp.syms:
        cells = {}
        for kid in shared:
            mm = per[s].get(kid)
            cells[kid] = (cmp.cell(s, latest(s, kid)) if latest(s, kid) else
                          {"text": "Not its industry's measure"} if mm is None else {"text": L.STATUS.get(mm["gap"] or "not_disclosed", L.NOT_DISCLOSED)})
        rows.append({"key": s, "name": cmp.name(s), "cells": cells})
    first = {kid: per[next(s for s in cmp.syms if kid in per[s] and per[s][kid]["shown"])][kid] for kid in shared}
    cols = [{"id": kid, "label": L._label(first[kid]), "better": "higher"} for kid in shared]
    ends = {}
    for s in cmp.syms:
        labs = [per[s][k]["labels"][-1] for k in shared if latest(s, k)]
        if labs:
            ends[s] = L.mid(L.period_words(labs[-1]))
    periods = said_periods(cmp, ends)
    how = safe_words("A row a company, a column a measure, each company's latest reported period (" + periods + "): the darker "
                     "the cell, the higher the figure among the companies shown, which says where it stands, not which is better. Not found: "
                     "the documents read so far do not have it.",
                     plain := "A row a company, a column a measure, each company's latest reported period: the darker the cell, the higher the "
                     "figure among the companies shown. Not found: the documents read so far do not have it.")
    # ov r1 (HDFC, Nippon Life India and UTI Asset Management: the page left out for a sentence a line too long): long names' periods go under the picture
    under = ""
    if not fits_caption(how):
        how, under = plain, safe_words(f"The latest periods: {periods}.", "")
    if len(shared) == 1:
        # one measure: bars, a company without it named under them with why (a one-column heatmap is two blocks of colour)
        kid = shared[0]

        def of(x):
            mm = per[x].get(kid)
            return latest(x, kid) or (("text", "Not its industry's measure") if mm is None else
                                      ("text", L.STATUS.get(mm["gap"] or "not_disclosed", L.NOT_DISCLOSED)))
        blocks = [bars(cmp, "industry_card", safe_words(L._label(first[kid]), "An industry measure") + ", latest period", of,
                       safe_words("A bar a company, its latest reported period (" + periods + ").",
                                  "A bar a company, its latest reported period."))]
    else:
        blocks = [S.visual("scorecard", "industry_card", "The industry's measures, latest period", {"rows": rows, "cols": cols, "scale": "level"},
                           how, min_h=1.2 + 0.42 * len(rows), **({"excluded_note": under} if under else {}))]
    for kid in shared[:KPIS_MOST]:
        hold = [s for s in cmp.syms if latest(s, kid)]
        pts = [(e, s, lab) for s in hold for lab in per[s][kid]["labels"] if (e := _kpi_end(cmp.m(s), kid, lab)) is not None]
        cols_ = columns(pts, KPI_POINTS)
        title = safe_words(L._label(first[kid]), "An industry measure")
        if len(cols_) < 2 or not any(sum(1 for c in cols_ if s in c["of"]) >= 2 for s in hold):
            continue                       # one period each: its latest figure is in the card above
        series, ones = [], []
        for s in hold:
            p = [{"label": c["axis"], "value": cmp.raw(s, f"kpi:{kid}@{c['of'][s]}"), "cell": cmp.cell(s, f"kpi:{kid}@{c['of'][s]}")}
                 for c in cols_ if s in c["of"]]
            if len(p) >= 2:
                series.append({"name": cmp.name(s), "key": s, "ci": cmp.ci(s), "points": p})
            elif p:
                ones.append(s)
        if len(series) < 2:
            continue                       # a line beside no other is no comparison: the card above has each latest figure
        note = gaps_note(cmp, cols_, [x["key"] for x in series])
        if ones:
            note = (note + " " if note else "") + safe_words(
                "One period stored, so no line: " + names_said([cmp.short(x) for x in ones]) + " (its latest figure is in the table of the industry's measures).",
                "A company with one period stored has no line; its latest figure is in the table of the industry's measures.")
        blocks.append(S.visual("time_line", f"kpi_{kid}", title, {"series": series, "labels": [c["axis"] for c in cols_], **axis_unit(cmp, series)},
                               "A line a company, a point a period, labelled by the month the period ends in, as each company reports it." + axis_note(cols_),
                               excluded_note=note, span=6, min_h=2.4))
    fam = next(iter(fams)) if len(fams) == 1 else ""
    title = f"The industry's own measures: {L.family_word(fam, cmp.region)}" if fam else "Industry measures they share"
    k0 = shared[0]
    head = None
    for k in shared:
        hold = [x for x in cmp.syms if latest(x, k)]
        if len(hold) >= 2:
            head = finding(cmp, "kpi", lambda x, k=k: latest(x, k), hold, measure=safe_words(L._label(first[k]), "An industry measure"),
                           tkey=f"kpi:{k}")
            if head:
                break
    head = head or figures_line(cmp, safe_words(L._label(first[k0]), "The first measure"), lambda s: latest(s, k0))
    return section("industry", "industry", safe_words(title, "Industry measures they share"), head, blocks)


def balance(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    # D3: the page leads with bars of the latest year (the pages before and after lead with other pictures)
    blocks = [bars(cmp, "net_worth_now", f"Net worth{when(cmp, 'st:net_worth')}", at_year("st:net_worth", cmp), "A bar a company, every company in the same year: "
                   "shareholders' funds as filed.")]
    if len(ops) >= 2:
        blocks.append(lines(cmp, "debt_equity", "Debt to equity by year", "rs:debt_equity",
                            "A line a company, a point a year: borrowings over net worth.", syms=ops, span=6))
    blocks.append(lines(cmp, "net_worth", "Net worth by year", "st:net_worth", "A line a company, a point a year: shareholders' funds as "
                        "filed, on one scale.", span=6))
    blocks.append(table(cmp, "balance_now", f"The balance sheet{when(cmp, 'st:net_worth')}", [
        ("nw", "Net worth", at_year("st:net_worth", cmp)), ("debt", "Borrowings", at_year("st:borrowings", cmp)),
        ("de", "Debt to equity", at_year("rs:debt_equity", cmp, lambda s: not cmp.fin(s))),
        ("deb", "Debt to EBITDA", at_year("rs:debt_ebitda", cmp, lambda s: not cmp.fin(s))),
        ("ic", "Interest cover", at_year("rs:interest_cover", cmp, lambda s: not cmp.fin(s)))],
        "Every company in the same year. n.a.: a lender's or an insurer's borrowing and deposits are its business, so debt to equity, debt "
        "to EBITDA and interest cover are not read for it (its capital is on the industry page)."))
    # a title never uses a measure only some of the companies have: debt to equity only when none is a lender or an insurer
    head = first_finding(cmp, ("debt_equity", at_year("rs:debt_equity", cmp), None, year_of(cmp, "rs:debt_equity")) if len(ops) == len(cmp.syms)
                         else ("", None), ("net_worth", at_year("st:net_worth", cmp), None, year_of(cmp, "st:net_worth"))) or \
        figures_line(cmp, f"Net worth{when(cmp, 'st:net_worth')}", at_year("st:net_worth", cmp))
    sec = section("balance", "balance", "Balance sheet strength", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("balance", "no balance sheet is stored for these companies")
    return compared(cmp, sec)


def cash(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    if len(ops) < 2:
        cmp.omit("cash", "cash flow is compared for companies that are not lenders or insurers (a lender's cash from operations swings with "
                         "its deposits and loans), and fewer than two of these are")
        return None
    blocks = [lines(cmp, "cfo_to_profit", "Cash from operations to net profit by year", "rs:cfo_to_profit",
                    "A line a company, a point a year: the year's cash from operations against its net profit.", syms=ops, span=6),
              lines(cmp, "fcf_years", "Free cash flow by year", "st:fcf", "A line a company, a point a year: cash from operations less "
                    "capex, on one scale.", syms=ops, span=6)]
    blocks = _or_bars(blocks, (cmp, "cfo_now", f"Cash from operations{when(cmp, 'st:cfo')}", at_year("st:cfo", cmp), "A bar a company, every company in the "
                               "same year: the cash its business brought in.", ops)) + [
              table(cmp, "cash_now", f"Cash{when(cmp, 'st:cfo')}", [
                  ("cfo", "Cash from operations", at_year("st:cfo", cmp)), ("capex", "Capex", at_year("st:capex", cmp)),
                  ("fcf", "Free cash flow", at_year("st:fcf", cmp)), ("c5", "Cash from operations to profit, five years",
                                                                       own("cfo_to_profit_5y"))],
                  "Every company in the same year; capex is the cash spent on fixed assets as filed, or worked out from the balance sheet where "
                  "none is filed.", syms=ops)]
    head = first_finding(cmp, ("fcf", at_year("st:fcf", cmp), ops, year_of(cmp, "st:fcf")),
                         # ov r1 (two US banks' peers with no free cash flow stored: the page's title was its topic, "Cash flow"): what the operations brought in
                         ("cfo", at_year("st:cfo", cmp), ops, year_of(cmp, "st:cfo"))) or \
        figures_line(cmp, f"Free cash flow{when(cmp, 'st:fcf')}", at_year("st:fcf", cmp), ops) or \
        figures_line(cmp, f"Cash from operations{when(cmp, 'st:cfo')}", at_year("st:cfo", cmp), ops)
    sec = section("cash", "cash", "Cash flow", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("cash", "no cash flow is stored for two or more of these companies")
    return compared(cmp, sec)


def _metric(cmp: Cmp) -> str:
    """The multiple the companies' own histories are compared on: the one most of them have a band of (P/E before P/B on a tie)."""
    counts = {}
    for mt in ("pe", "pb", "ev_ebitda"):
        counts[mt] = sum(1 for s in cmp.syms if cmp.ok(s, f"val:{mt}:median") and cmp.ok(s, f"val:{mt}:current"))
    best = max(counts.values()) if counts else 0
    return next((mt for mt in ("pe", "pb", "ev_ebitda") if counts[mt] == best), "pe") if best else ""


METRIC_WORDS = {"pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA"}


def valuation(cmp: Cmp):
    mt = _metric(cmp)
    blocks = []
    of_pe = first_finding(cmp, ("pe", own("pe")), ("pe_month", lambda s: "val:pe:current"))          # (asked once: a finding is a title's once in a deck)
    of_book = None if of_pe else first_finding(cmp, ("pb", own("pb")))
    if mt:
        groups = []
        for s in cmp.syms:
            if not all(cmp.ok(s, f"val:{mt}:{p}") for p in ("current", "median", "p10", "p90")):
                continue
            v, lo, hi = cmp.raw(s, f"val:{mt}:current"), cmp.raw(s, f"val:{mt}:p10"), cmp.raw(s, f"val:{mt}:p90")
            groups.append({"name": cmp.name(s), "key": s, "ci": cmp.ci(s), "value": cmp.cell(s, f"val:{mt}:current"), "median": cmp.cell(s, f"val:{mt}:median"),
                           "p10": cmp.cell(s, f"val:{mt}:p10"), "p90": cmp.cell(s, f"val:{mt}:p90"), "out": bool(v > hi or v < lo)})
        if groups:
            w = METRIC_WORDS[mt]
            blocks.append(S.visual("flag_strip", "own_history", f"{w} now against each company's own history",
                                   {"groups": groups, "labels": {"value": "Latest month end", "median": "Its own median",
                                                                 "p10": "Its own tenth percentile", "p90": "Its own ninetieth percentile"}},
                                   f"A row a company, each on its own scale: the bar is the middle eight in ten of its own month-end {w} over "
                                   "the years stored, the tick its own median, the dot its latest month end (filled when outside the bar).",
                                   min_h=1.4 + 0.45 * len(groups)))
    def pe_now(x):
        # a P/E the company's stored page does not give at its latest close says so, and where its month-end P/E is drawn instead
        if cmp.ok(x, f"co:{x}:pe"):
            return f"co:{x}:pe"
        return ("text", "No P/E stored at its latest close; its latest month-end P/E is in the chart above"
                if mt == "pe" and cmp.ok(x, "val:pe:current") else "No P/E stored at its latest close")
    if not blocks:          # (with each company's own history drawn, its P/E at the latest close is in the table: one page, no repeat)
        # ov r1 (Tata Power with no P/E: "priced at the highest multiple of its book" over bars of P/E): the chart is of the title's multiple
        k = "pb" if of_book else "pe"
        blocks.append(bars(cmp, f"{k}_now", f"{METRIC_WORDS[k]} at the latest close", pe_now if k == "pe" else own("pb"),
                           "A bar a company: " + MULTIPLE_MEANS[k][:1].lower() + MULTIPLE_MEANS[k][1:] + "."))
    no_pe = [x for x in cmp.syms if isinstance(pe_now(x), tuple)]
    blocks.append(table(cmp, "multiples_now", "Multiples at the latest close", [
        ("cap", "Market value", own("cap")), ("pe", "P/E", own("pe")), ("pb", "P/B", own("pb")),
        ("ev", "EV/EBITDA", own("ev_ebitda", lambda s: not cmp.fin(s))), ("dy", "Dividend yield", own("div_yield"))],
        "Each company at its latest stored close. n.a.: EV/EBITDA is not a measure of a lender's or an insurer's business. The dividend yield is of regular "
        "dividends; a special one is left out."
        + "".join(safe_words(f" {cmp.short(x)}: {pe_now(x)[1][:1].lower() + pe_now(x)[1][1:]}.", " A company with no P/E at its latest close shows –.") for x in no_pe)))
    if mt:
        w = METRIC_WORDS[mt]
        blocks.append(table(cmp, "own_band", f"{w} against its own history", [
            ("now", "Latest month end", lambda s: f"val:{mt}:current"), ("med", "Own median", lambda s: f"val:{mt}:median"),
            ("p10", "Own tenth percentile", lambda s: f"val:{mt}:p10"), ("p90", "Own ninetieth percentile", lambda s: f"val:{mt}:p90"),
            ("n", "Months", lambda s: f"band:{mt}#months")],
            f"Each company's month-end {w} over the months named, from its stored closes and filings.", priority=3))
    head = of_pe or of_book or figures_line(cmp, "P/E at the latest close", own("pe")) or figures_line(cmp, "P/B at the latest close", own("pb"))
    sec = section("valuation", "valuation", "Valuation now and against its own history", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("valuation", "no multiple is stored for these companies")
    return compared(cmp, sec)


HOLDERS = (("promoter", "Promoters"), ("fii", "Foreign institutions"), ("dii", "Domestic institutions"), ("public", "Public"))


def _quarters(cmp: Cmp, s: str) -> list[str]:
    return [R.CR.holding_label(q.period_end) for q in cmp.m(s).ownership.quarters]


def _year_before(labels: list[str], last: str) -> str:
    e = _end(last, None)
    for lab in labels:
        x = _end(lab, None)
        if e and x and 330 <= (e - x).days <= 400:
            return lab
    return ""


def fii_finding(cmp: Cmp, span: dict) -> list[dict] | None:
    """"Foreign institutions hold the most of A, 39.4% (−9.0 pts on a year); the least of B, 33.2% (−4.2 pts)": their share of each company
    at its latest quarter and its change on a year where the quarter a year before is stored. None unless every company has the share."""
    if any(not span[s][1] or not cmp.ok(s, f"hold:{span[s][1]}@fii") for s in cmp.syms):
        return None
    got = sorted(((cmp.raw(s, f"hold:{span[s][1]}@fii"), s) for s in cmp.syms))

    def part(s):
        out = [cmp.name(s), {"text": ", "}, cmp.cell(s, f"hold:{span[s][1]}@fii")]
        if span[s][0] and cmp.ok(s, f"dhold:fii@{span[s][0]}>{span[s][1]}"):
            out += [{"text": " ("}, cmp.cell(s, f"dhold:fii@{span[s][0]}>{span[s][1]}"), {"text": " on a year)"}]
        return out
    lo, hi = got[0][1], got[-1][1]
    if cmp.cell(lo, f"hold:{span[lo][1]}@fii")["text"] == cmp.cell(hi, f"hold:{span[hi][1]}@fii")["text"]:
        return [{"text": "Foreign institutions hold the same share of "}] + name_spans(cmp, cmp.syms) + [{"text": ", "},
                                                                                                         cmp.cell(hi, f"hold:{span[hi][1]}@fii")]
    if len(cmp.syms) == 2:
        return [{"text": "Foreign institutions hold more of "}] + part(hi) + [{"text": ", than of "}] + part(lo)
    # ov r1 ("the least of Acme Bank, 16.1%", another at 16.1% beside it): companies whose share prints the same are named together, with no change of one
    def end(s):
        c = cmp.cell(s, f"hold:{span[s][1]}@fii")
        same = [x for _, x in got if cmp.cell(x, f"hold:{span[x][1]}@fii")["text"] == c["text"]]
        return part(s) if len(same) < 2 else [*name_spans(cmp, [x for x in cmp.syms if x in same]), {"text": ", "}, c]
    return [{"text": "Foreign institutions hold the most of "}] + end(hi) + [{"text": "; the least of "}] + end(lo)


def _holders_where(cmp: Cmp) -> str:
    """ov r1 (Enbridge, Kinder Morgan and Williams: "each company's own deck names its largest holders" beside decks that say their owners' filings aren't
    read yet): only a deck that names them is pointed to."""
    held = [s for s in cmp.syms if any(cmp.ok(s, f"named:{i}:pct") for i, _h in enumerate(cmp.m(s).ownership.named))]
    if len(held) == len(cmp.syms):
        return "; each company's own deck names its largest holders"
    said = "; the largest holders are named in the deck of " + names_said([cmp.short(s) for s in held])
    return safe_words(said, "") if held else ""


def ownership(cmp: Cmp):
    bars_ = []
    for s in cmp.syms:
        qs = [q for q in _quarters(cmp, s) if any(cmp.ok(s, f"hold:{q}@{c}") for c, _w in HOLDERS)]
        if not qs:
            continue
        q = qs[-1]
        parts = [{"label": w, "value": cmp.raw(s, f"hold:{q}@{c}"), "cell": cmp.cell(s, f"hold:{q}@{c}")} for c, w in HOLDERS
                 if cmp.ok(s, f"hold:{q}@{c}")]
        bars_.append({"name": cmp.name(s), "key": s, "parts": parts})
    if len(bars_) < 2:
        cmp.omit("ownership", "a US company files no quarterly split of its owners" + _holders_where(cmp) if cmp.m(cmp.syms[0]).header.region == "US"
                 else "the shareholding pattern is stored for fewer than two of these companies")
        return None
    blocks = [S.visual("ownership_bars", "holders_now", "Who owns the shares, latest quarter", {"bars": bars_},
                       "A bar a company, split by who holds its shares at its latest quarter's shareholding pattern.", min_h=1.2 + 0.4 * len(bars_))]
    defs = []
    span = {}
    for s in cmp.syms:
        qs = _quarters(cmp, s)
        last = next((q for q in reversed(qs) if cmp.ok(s, f"hold:{q}@promoter") or cmp.ok(s, f"hold:{q}@fii")), "")
        span[s] = (_year_before(qs, last), last) if last else ("", "")
    for c, w in HOLDERS[:3]:
        defs.append((c, f"{w}, latest", lambda s, c=c: f"hold:{span[s][1]}@{c}" if span[s][1] else ("text", "–")))
        defs.append((f"d_{c}", f"{w}, change on a year", lambda s, c=c: f"dhold:{c}@{span[s][0]}>{span[s][1]}" if span[s][0] else ("text", "–")))
    defs.append(("pledge", "Promoter shares pledged", lambda s: f"hold:{span[s][1]}@pledge_pct" if span[s][1] else ("text", "–")))
    defs.append(("q", "Latest quarter", lambda s: ("text", span[s][1] or "–")))
    blocks.append(table(cmp, "holders_change", "Holdings and their change on a year", defs,
                        "Each company's latest quarter against the same quarter a year before, in percentage points of its shares; – where "
                        "the quarter a year before is not stored."))
    head = fii_finding(cmp, span) or \
        figures_line(cmp, "Promoters' holding, latest quarter", lambda s: f"hold:{span[s][1]}@promoter" if span[s][1] else None)
    return section("ownership", "ownership", "Ownership and its changes", head, blocks)


def flags(cmp: Cmp):
    from ..docs.sections import flags as F
    wide = F.allowed(cmp.audience)
    # a company whose filings were read over no time has no counts to show (its zeros would say nothing): "Not read yet"
    read = [s for s in cmp.syms if cmp.ok(s, "events:red") and (cmp.raw(s, "events:years") or 0) > 0]
    if not read:
        cmp.omit("flags", "the companies' filings are not read for flags yet")
        return None
    defs = [("red", "Red-flag filings", "events:red"), ("amber", "Filings to watch", "events:amber")]
    if wide:
        defs += [("out", "Checks that stand out", "flags:out"), ("pos", "Positives that stand out", "flags:positives")]
    rows = [{"key": s, "name": cmp.name(s), "cells": {cid: (cmp.shown(s, i) if s in read else {"text": "Not read yet"}) for cid, _l, i in defs}}
            for s in cmp.syms]
    cols = [{"id": cid, "label": lab, "better": "higher"} for cid, lab, _i in defs]
    blocks = [S.visual("scorecard", "flag_card", "Flags in the filings", {"rows": rows, "cols": cols, "scale": "level"},
                       "A row a company, its exchange filings over the years read: the darker the cell, the higher the count among the "
                       "companies shown.",
                       excluded_note="Red: filings such as an auditor resigning, a default or a fraud; to watch: such as a key officer leaving "
                       "or a large fund raise, by the app's rules. A count says what was filed, not what it means for the company."
                       + (" The checks that stand out are the company deck's checks of the filings, each against its industry." if wide else ""),
                       min_h=1.2 + 0.42 * len(rows))]
    # the years read are a span, not a finding: said in the note under the counts (a count of years, "2"), never shaded
    yrs = [{"text": "Years of filings read: "}]
    for k, x in enumerate(read):
        if k:
            yrs.append({"text": "; "})
        yrs += [cmp.name(x), {"text": " "}, cmp.cell(x, "events:years")]
    blocks.append(S.words("flag_years", yrs + [{"text": "."}], priority=2))
    if len(read) == len(cmp.syms) and all((cmp.raw(x, "events:red") or 0) == 0 for x in read):
        head = [{"text": ("Neither company" if len(read) == 2 else "None of the companies") + " filed a red-flag filing over the years read"}]
    else:
        head = (first_finding(cmp, ("red", lambda x: "events:red", read)) if len(read) == len(cmp.syms) else None) or \
            figures_line(cmp, "Red-flag filings over the years read", lambda x: "events:red", read)
    return section("flags", "flags", "Flags in the filings", head, blocks)


def grows_words(cmp: Cmp, s: str) -> str:
    """What a company's price arithmetic grows, from its own history's measure: "Book value", "Book value a share", "Earnings a share",
    else "Profit"."""
    a = cmp.m(s).valuation.assumes
    k = str(getattr(a.company_history.get("5y"), "key", "") or "")
    if k.startswith("book_ps"):
        return "Book value a share"
    if k.startswith("book") or a.grows == "book":
        return "Book value"
    if k.startswith("eps"):
        return "Earnings a share"
    return "Profit"


def assumes(cmp: Cmp):
    from ..docs.sections import assumes as A
    if not A.allowed(cmp.audience):
        return None
    pick = {}
    for s in cmp.syms:
        grid = [(i, r) for i, r in enumerate(cmp.m(s).valuation.assumes.grid) if cmp.ok(s, f"assume:rate@{i}") and cmp.ok(s, f"assume:multiple@{i}")]
        if not grid:
            continue
        rates = sorted({r.discount_rate for _i, r in grid})
        mid = rates[len(rates) // 2]
        row = [(i, r) for i, r in grid if r.discount_rate == mid]
        own_ = [x for x in row if x[1].exit_basis == "own_median"] or row
        pick[s] = sorted(own_, key=lambda x: x[1].exit_multiple)[len(own_) // 2][0]
    if len(pick) < 2:
        cmp.omit("assumes", "the arithmetic on today's price is stored for fewer than two of these companies")
        return None
    syms = [s for s in cmp.syms if s in pick]
    blocks = [bars(cmp, "assumes_bars", "Growth a year for ten years today's price needs", lambda s: f"assume:growth@{pick[s]}",
                   "A bar a company: the growth a year for ten years that makes its price add up at the discount rate and exit multiple "
                   "beside it in the table. Arithmetic on today's price, not a forecast.", syms=syms),
              table(cmp, "assumes_table", "What each price assumes", [
                  ("grows", "What grows", lambda s: ("text", grows_words(cmp, s))),
                  ("rate", "Discount rate", lambda s: f"assume:rate@{pick[s]}"),
                  ("basis", "Exit multiple of", lambda s: ("text", METRIC_WORDS.get(cmp.m(s).valuation.assumes.grid[pick[s]].metric
                                                                                    or cmp.m(s).valuation.assumes.metric, "–"))),
                  ("mult", "Exit multiple", lambda s: f"assume:multiple@{pick[s]}"),
                  ("g", "Growth needed a year", lambda s: f"assume:growth@{pick[s]}"),
                  ("h5", "Delivered a year, five years", lambda s: "assume:history@5y")],
                  "Each company at the middle discount rate of its own grid and an exit multiple from its own history (P/E where profit "
                  "grows, P/B where book value grows); the rest of its grid is on its own deck. What it delivered is the same measure's "
                  "growth over five years, so a lender's is its book value's, not its profit's.", syms=syms)]
    head = first_finding(cmp, ("growth_needed", lambda s: f"assume:growth@{pick[s]}" if s in pick else None, syms)) or \
        figures_line(cmp, "Growth a year today's price needs", lambda s: f"assume:growth@{pick[s]}" if s in pick else None, syms)
    return section("assumes", "assumes", "What the price assumes", head, _lead_first(blocks))


SECTION_WORDS = {"face": "Face to face", "size": "Size and growth", "margins": "Margins", "returns": "Returns",
                 "industry": "The industry's own measures", "balance": "Balance sheet strength", "cash": "Cash flow",
                 "valuation": "Valuation now and against its own history", "ownership": "Ownership and its changes",
                 "flags": "Flags in the filings", "assumes": "What the price assumes"}


def method(cmp: Cmp, warning: str):
    parts = [{"name": {"text": "Each company's model"}, "what": {"text": "The company engine's model of each company, as its own deck is built: "
                                                                          "its filings and closes, every figure read once with its source."}, "products": []},
             {"name": {"text": "Side by side"}, "what": {"text": "The same figure of each company in one chart or table, the years "
                                                                  "aligned by the month they end in."}, "products": []},
             {"name": {"text": "Checks"}, "what": {"text": "Every printed number names the company's figure it is; nothing is invented."},
              "products": []}]
    blocks = [S.visual("nodes", "how_made", "How this comparison is made", {"parts": parts},
                       "From each company's stored filings to this comparison: nothing is read live and no figure is written by AI.", min_h=1.6)]
    defs = [("reading", "Reading the figures", "Growth is compound a year between the years named. Years and quarters are labelled by the month "
             "they end in; the companies' years that end nearest each other share a column, each month named. Marks: n.m. not "
             "meaningful (a base that is tiny or a loss, a profit above the sales, or a loss of more than twice the sales), n.a. not a measure of the company's business, – not stored (never a zero)."
             + later_words(*(any(x) for x in zip(*(later_bases(cmp.m(s)) for s in cmp.syms))), "the full years'")),
            ("units", "Units", "Amounts in each company's own unit (in the table of the companies); percentages and multiples as filed or worked out once.")]
    # (the companies' industries are said on the first page, with what can't be compared and why: the definitions stay short, so they
    # share this page with how it is made and the sources)
    if cmp.omitted:
        said = "; ".join(f"{SECTION_WORDS.get(o['id'], o['id'])}: {o['why']}" for o in cmp.omitted)
        defs.append(("left_out", "Not compared here", safe_words(said + ".", "Some pages are left out where the companies' figures are not "
                                                                 "stored for two or more of them.")))
    defs += [("ai", "AI", AI_USE), ("disclaimer", "Please note", DISCLAIMER)]
    blocks.append(S.table("definitions", "Definitions", [S.col("what", "Term"), S.col("text", "What it means here")],
                          [S.row(k, {"what": {"text": w}, "text": {"text": t}}) for k, w, t in defs], priority=2))
    rows = []
    for s in cmp.syms:
        m = cmp.m(s)
        fam = cmp.family(s)
        rows.append(S.row(s, {"co": cmp.name(s), "industry": {"text": (lambda w: w[:1].upper() + w[1:])(L.family_word(fam, cmp.region)) if fam else "Not placed in an industry"},
                              "basis": {"text": m.header.basis.capitalize()}, "unit": {"text": R.CR.amount_unit(m)},
                              "years": cmp.shown(s, "header:figures_as_of"), "prices": cmp.shown(s, "header:prices_as_of"),
                              "filing": cmp.shown(s, "header:latest_filing_at")}))
    blocks.append(S.table("sources", "Sources, company by company", [S.col("co", "Company"), S.col("industry", "Industry"),
                                                                     S.col("basis", "Statements"), S.col("unit", "Amounts in"),
                                                                     S.col("years", "Figures to", True), S.col("prices", "Prices to", True),
                                                                     S.col("filing", "Latest filing", True)], rows,
                          ("Each company's statements as filed with the SEC and its exchange closes, as stored on the dates named." if cmp.region == "US" else
                           "Each company's statements as filed with the exchange, its quarterly shareholding pattern and its exchange "
                           "closes, as stored on the dates named."), priority=2))
    return S.section("method", "method", "Method and sources", [{"text": "How the figures were set side by side, and where each comes from"}],
                     blocks)


# ---------- the document ----------
GENERIC = frozenset(RATIO_IDS) | frozenset(STATEMENT_LINES) | {"revenue_growth", "sales_growth", "profit_growth", "pat_growth", "debt_ebitda",
                                                               "pat_margin", "ebit_margin"}
FIN_ONLY_OUT = "EBITDA margin, return on capital employed, debt to equity, debt to EBITDA, interest cover, EV/EBITDA and cash flow"


def not_compared(cmp: Cmp) -> list[tuple[str, list, list[dict], str]]:
    """What the comparison leaves out, for whom and why, in words (never a blank): [(key, what (cells), who (name cells), why)]. The
    measures that are not of a lender's or an insurer's business when the set mixes them with others; each industry's own measures the
    others do not report (by industry); statements of another basis; years that end in other months."""
    out = []
    fins = [s for s in cmp.syms if cmp.fin(s)]
    if fins and len(fins) < len(cmp.syms):
        out.append(("fin", [{"text": FIN_ONLY_OUT}], [cmp.name(s) for s in fins],
                    "Not measures of a lender's or an insurer's business (borrowing is its business); its return on assets and its "
                    "industry's own measures are compared instead."))
    per = {s: {mm["id"]: mm for mm in L.measures(cmp.ctx[s])} for s in cmp.syms}
    groups: dict[tuple, list[str]] = {}
    for s in cmp.syms:
        for kid, mm in per[s].items():
            if not mm["shown"] or kid in GENERIC:
                continue                    # a margin, a return or a growth rate is on its own page for every company
            lack = tuple(x for x in cmp.syms if kid not in per[x])
            if lack:
                groups.setdefault((s, lack), []).append(L._label(mm))
    seen = set()
    for (s, lack), names in groups.items():
        key = (tuple(sorted(names)), lack)
        if key in seen:
            continue
        seen.add(key)
        fam = cmp.family(s)
        what = f"The measures of {L.family_word(fam, cmp.region)}: " if fam else "Measures of one industry: "          # ov r1: "The banks industry's measures"
        listed = what + ", ".join(names[:4]) + (" and others" if len(names) > 4 else "")
        out.append((f"kpi_{len(out)}", [{"text": safe_words(listed, what.rstrip(": "))}],
                    [cmp.name(x) for x in lack], f"Not measures of {'its' if len(lack) == 1 else 'their'} industry: compared only between the companies that report them."))
    bases = {s: cmp.m(s).header.basis for s in cmp.syms}
    if len(set(bases.values())) > 1:
        odd = [s for s in cmp.syms if bases[s] == "standalone"]
        out.append(("basis", [{"text": "Consolidated figures"}], [cmp.name(s) for s in odd],
                    "Filed as standalone statements only (the company alone); the others' are consolidated (with their subsidiaries). Each is "
                    "printed as filed, and the table of the companies says which statements each one's are."))
    if len({R.CR.amount_unit(cmp.m(s)) for s in cmp.syms}) > 1:                       # ov252: a filer in yuan beside one in dollars
        said = "; ".join(f"{cmp.short(s)}: {cmp.m(s).header.currency}" for s in cmp.syms)
        out.append(("currency", [{"text": "Amounts from the accounts"}], [cmp.name(s) for s in cmp.syms],
                    safe_words(f"The accounts are filed in different currencies ({said}). Each amount is printed in its own; none is set against another.",
                               "The accounts are filed in different currencies. Each amount is printed in its own; none is set against another.")))
    months = {}
    for s in cmp.syms:
        ys = cmp.m(s).statements.years
        e = _end(ys[-1].label, ys[-1].end) if ys else None
        if e:
            months[s] = e.month
    if len(set(months.values())) > 1:
        common = max(set(months.values()), key=lambda m: list(months.values()).count(m))
        odd = [s for s in cmp.syms if months.get(s) not in (None, common)]
        out.append(("years", [{"text": "The same year-end"}], [cmp.name(s) for s in odd],
                    "Its year ends in another month: each of its years is set beside the others' year that ends nearest it, and "
                    "the column names each month." if len(odd) == 1 else
                    "Their years end in other months: each year is set beside the others' year that ends nearest it, and the column names each month."))
    return out


def not_compared_table(cmp: Cmp, appendix: bool = False, how: str = ""):
    rows = not_compared(cmp)
    if not rows:
        return None

    def who(cells):
        out = []
        for i, c in enumerate(cells):
            if i:
                out.append({"text": " and " if i == len(cells) - 1 else ", "})
            out.append(c)
        return out
    return S.table("not_compared", "What isn't compared, and why", [S.col("what", "What"), S.col("who", "Not for"), S.col("why", "Why")],
                   [S.row(k, {"what": what, "who": who(names), "why": {"text": why}}) for k, what, names, why in rows],
                   how or "Nothing is left blank: what can't be set side by side is named here, with why.", priority=1, appendix=appendix)


def industry_of(cmp: Cmp, s: str) -> tuple[str, str]:
    """(a key two companies of one industry share, the industry in words): the company's lens family, else the first step of its industry
    path as filed ("Banks"); ("", "") when neither is known (an unknown industry is no difference)."""
    fam = cmp.family(s)
    if fam:
        return fam, L.family_word(fam, cmp.region)
    path = [p for p in cmp.m(s).header.industry_path if p]
    if not path:
        return "", ""
    words = path[0].split()
    # "FMCG" and "Fast Moving Consumer Goods" stay as filed; "Banks" -> "banks"
    keep = path[0][1:2].isupper() or any(x[:1].isupper() for x in words[1:])
    w = path[0] if keep else path[0][:1].lower() + path[0][1:]
    return f"path:{path[0].lower()}", w


def industry_warning(cmp: Cmp) -> str:
    """A plain line when two or more of the companies are known to be of different industries (a warning, never a refusal); "" when they
    are of one, or their industries are not known."""
    got = {s: industry_of(cmp, s) for s in cmp.syms}
    if len({k for k, _w in got.values() if k}) <= 1:
        return ""
    said = "; ".join(f"{cmp.short(s)}: {w or 'not placed in an industry'}" for s, (_k, w) in got.items())
    t = (f"These companies are in different industries ({said}). Their filed figures are set side by side as they are; a measure of an "
         "industry's own is compared only where two or more of them report it, and measures that are not of a business (a lender's "
         "EBITDA, say) are left out for it.")
    return safe_words(t, "These companies are in different industries. Their filed figures are set side by side as they are; a measure of "
                         "an industry's own is compared only where two or more of them report it.")


PAGES = (size, margins, returns, industry, balance, cash, valuation, ownership, flags, assumes)


def header_of(cmp: Cmp) -> dict:
    def latest(inner: str) -> dict | None:
        got = [(str(R.value(cmp.cs, R.ref(s, inner)) or ""), s) for s in cmp.syms if cmp.ok(s, inner)]
        if not got:
            return None
        v, s = max(got)
        return cmp.cell(s, inner)
    h = {"name": names_said([cmp.short(s) for s in cmp.syms]), "symbol": "+".join(cmp.syms),
         "region": cmp.m(cmp.syms[0]).header.region, "symbols": list(cmp.syms),
         "names": {s: cmp.m(s).header.name or s for s in cmp.syms}, "families": {s: cmp.family(s) for s in cmp.syms},
         "unit": R.CR.amount_unit(cmp.m(cmp.syms[0]))}
    for k in ("prices_as_of", "figures_as_of", "latest_filing_at", "built_at"):
        c = latest(f"header:{k}")
        if c is not None:
            h[k] = c
    # ov r1 (round 33, NVIDIA beside AMD and Broadcom: "Prices at the close of 24 Dec 2026" over a price of the 23rd): closes of more than one day run "to" the last
    if len({R.value(cmp.cs, R.ref(s, "header:prices_as_of")) for s in cmp.syms if cmp.ok(s, "header:prices_as_of")}) > 1:
        h["prices_to"] = True
    return h


def build(cs: R.CompareSet, audience: str = "") -> DocSpec:
    """The comparison deck's DocSpec for a reader of `audience` ("" | "basic" | "pro" | "owner" | "admin": what the price assumes, and the
    checks that stand out, only for the company deck's own audiences). Pure in the models: the same set gives the same DocSpec."""
    if not LEAST <= len(cs.order) <= MOST:
        raise ValueError(f"a comparison is of {LEAST} to {MOST} companies")
    cmp = Cmp(cs, audience=audience)
    warning = industry_warning(cmp)
    secs = [face(cmp), cover(cmp, warning)]
    if warning and (card := glance_card(cmp, alone=True)) is not None:
        secs.append(S.section("glance", "glance", "At a glance", first_finding(cmp, ("sales", at_year("st:sales", cmp), None,
                                                                                                    year_of(cmp, "st:sales")))
                              or [{"text": "Each company's figures side by side, in the same year"}], [card]))
    for fn in PAGES:
        got = fn(cmp)
        if got is not None:
            secs.append(got)
    secs.append(method(cmp, warning))
    secs = [s for s in secs if s is not None]
    if any(" / " in year_of(cmp, k) for k in ("st:sales", "rs:net_margin", "st:net_worth")):
        # ov r1 (Abbott, Medtronic, Boston Scientific: "Every company in the same year" under "year to Dec 2025 / Apr 2026"): years a few months apart are said so
        for b in (b for s in secs for b in s.blocks):
            for f in ("how_to_read", "excluded_note"):
                t = getattr(b, f, "") or ""
                if re.search(r"every company in the same year", t, re.I):
                    setattr(b, f, re.sub(r"([Ee])very company in the same year", r"\1very company in its year that ends nearest the others'", t))
    h = header_of(cmp)
    if warning:
        h["warning"] = warning
    return DocSpec(kind=KIND, theme_id=f"{h['region']}:{h['symbol']}", sections=secs, header=h, counts={}, omitted=list(cmp.omitted))


def both(cs: R.CompareSet, audience: str = "") -> dict[str, DocSpec]:
    """{"compare": the deck, "compare_web": the page}: the page is the deck's own sections from one run of the builders, so every id it
    prints is the string the deck prints (parity); deck241: less the picture drawn for the deck alone (S.web_sections)."""
    d = build(cs, audience)
    return {KIND: d, WEB_KIND: DocSpec(kind=WEB_KIND, theme_id=d.theme_id, sections=S.web_sections(d.sections), header=dict(d.header),
                                       counts=dict(d.counts), omitted=list(d.omitted))}


def check(spec: DocSpec, cs: R.CompareSet) -> list:
    """The checks a comparison answers to on its own (P0 each): C1 (every printed number names its id and reproduces it), C5 (a chart's
    members are its table's) and C7 (one chart, one measure), with L6 (P1, picture first)."""
    return S.c1(spec, cs, R) + S.c4(spec, cs, R) + S.c5(spec) + S.c7(spec) + S.lead_visuals(spec)
