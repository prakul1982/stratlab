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

Years are aligned by the month they end in: two companies' years ending within six months of each other share a column (a December year
beside a March one, both named in the column's label). Facts only: no score, no rank, no verdict, no buy or sell words."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ...theme_engine.contracts import Block, DocSpec
from ...theme_engine.docs import fmt
from ...theme_engine.docs import spec as S
from ..contracts import CompanyModel
from ..docs.sections import lens as L
from ..docs.sections.base import DISCLAIMER, INSURERS, LENDERS, Ctx
from . import refs as R

KIND = "compare"
WEB_KIND = "compare_web"
MOST, LEAST = 4, 2
YEARS_MOST = 6                  # years a chart or a table of years shows, latest last
QUARTER_SPAN_DAYS = 183         # two companies' years that end within this many days share a column
KPIS_MOST = 6                   # industry measures charted (the rest are in the table)
WORDS_N = {2: "Two", 3: "Three", 4: "Four"}
AI_USE = ("How AI was used: none of this comparison is written by AI. Every figure is each company's own stored figure from its filings "
          "and closing prices, worked out once in its company model and printed here as it is printed on its own deck.")


# ---------- the context ----------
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

    def m(self, s: str) -> CompanyModel:
        return self.cs.members[s]

    def ok(self, s: str, inner: str) -> bool:
        return R.usable(self.cs, R.ref(s, inner))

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

    def omit(self, sid: str, why: str) -> None:
        self.omitted.append({"kind": sid, "id": sid, "why": why})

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


def columns(points: list[tuple[date, str, str]], most: int) -> list[dict]:
    """Columns from each company's periods [(end, symbol, its label)]: periods ending within QUARTER_SPAN_DAYS of a column's first share it
    (one a company). A column is labelled by the month and year its periods end in, both named when they differ ("Dec 2025 / Mar 2026"),
    so one period stated in two wordings ("Sep 2026", "Quarter to Sep 2026") is one column. The latest `most`."""
    cols: list[dict] = []
    for e, s, lab in sorted(points):
        c = cols[-1] if cols else None
        if c is not None and (e - c["end"]).days <= QUARTER_SPAN_DAYS and s not in c["of"]:
            c["of"][s] = lab
            c["ends"].append(e)
            continue
        cols.append({"end": e, "ends": [e], "of": {s: lab}})
    for c in cols:
        labs: list[str] = []
        for e in sorted(c["ends"]):
            lab = fmt.month(e.isoformat())
            if lab not in labs:
                labs.append(lab)
        c["label"] = " / ".join(labs)
    return cols[-most:]


def year_cols(cmp: Cmp, prefix: str, syms: list[str] | None = None, most: int = YEARS_MOST) -> list[dict]:
    pts = []
    for s in syms or cmp.syms:
        for y in cmp.m(s).statements.years:
            e = _end(y.label, y.end)
            if e is not None and cmp.ok(s, f"{prefix}@{y.label}"):
                pts.append((e, s, y.label))
    return columns(pts, most)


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
    cols = cols if cols is not None else year_cols(cmp, prefix, syms)
    series = []
    for s in syms:
        pts = [{"label": c["label"], "value": cmp.raw(s, f"{prefix}@{c['of'][s]}"), "cell": cmp.cell(s, f"{prefix}@{c['of'][s]}")}
               for c in cols if s in c["of"]]
        if pts:
            series.append({"name": cmp.name(s), "key": s, "points": pts})
    if len(cols) < 2 or sum(1 for x in series if len(x["points"]) >= 2) < 1 or len(series) < min(2, len(syms)):
        return None
    note = gaps_note(cmp, cols, [x["key"] for x in series])
    return S.visual("time_line", bid, title, {"series": series, "labels": [c["label"] for c in cols]}, how, excluded_note=note,
                    span=span, min_h=2.6)


def bars(cmp: Cmp, bid: str, title: str, inner_of, how: str, syms: list[str] | None = None, span: int = 12) -> Block | None:
    """A bar a company of one figure (`inner_of(sym)`: its id, or None where it has none)."""
    items = []
    for s in syms or cmp.syms:
        inner = inner_of(s)
        if inner and cmp.ok(s, inner):
            items.append({"name": cmp.name(s), "key": s, "value": cmp.raw(s, inner), "cell": cmp.cell(s, inner)})
    if len(items) < 2:
        return None
    # largest first, the largest in the accent (as every bar chart of the decks): the same order on the page and in the file
    items.sort(key=lambda i: -i["value"])
    return S.visual("share_bars", bid, title, {"items": items, "keep_order": True, "top_n": len(items)}, how, span=span, min_h=1.4)


def table(cmp: Cmp, bid: str, title: str, cols_def: list[tuple[str, str, object]], how: str = "", priority: int = 2,
          appendix: bool = False, syms: list[str] | None = None) -> Block | None:
    """A row a company, a column a figure: cols_def [(column id, label, inner_of(sym) -> id | None | ("text", words))]. A company with no
    figure under the id prints "–" (not stored), one the measure does not apply to "n.a.": never a zero."""
    rows = []
    for s in syms or cmp.syms:
        cells = {"co": cmp.name(s)}
        for cid, _lab, fn in cols_def:
            got = fn(s)
            if isinstance(got, tuple):
                cells[cid] = {"text": got[1]}
            elif got is None:
                cells[cid] = {"text": "n.a."}
            else:
                cells[cid] = cmp.shown(s, got)
        rows.append(S.row(s, cells))
    if not any(c.get("ref") for r in rows for c in r["cells"].values() if isinstance(c, dict)):
        return None
    cols = [S.col("co", "Company")] + [S.col(cid, lab, True) for cid, lab, _fn in cols_def]
    return S.table(bid, title, cols, rows, how, priority=priority, appendix=appendix)


def latest_year(cmp: Cmp, s: str, prefix: str) -> str:
    ys = [y.label for y in cmp.m(s).statements.years if cmp.ok(s, f"{prefix}@{y.label}")]
    return ys[-1] if ys else ""


def at_year(prefix: str, cmp: Cmp):
    """inner_of: the company's latest year of a period-led id."""
    def fn(s):
        y = latest_year(cmp, s, prefix)
        return f"{prefix}@{y}" if y else f"{prefix}@{cmp.m(s).statements.years[-1].label}" if cmp.m(s).statements.years else None
    return fn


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


def figures_line(cmp: Cmp, lead: str, inner_of, syms: list[str] | None = None, tail=None) -> list[dict]:
    """"<lead>: A ₹X, B ₹Y and C ₹Z": each company's figure beside its name (those it has)."""
    got = [(s, inner_of(s)) for s in syms or cmp.syms]
    got = [(s, i) for s, i in got if i and cmp.ok(s, i)]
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


# ---------- the pages ----------
def glance_card(cmp: Cmp):
    """The scorecard: a row a company, a column a measure, each company's own latest figure."""
    top = cmp.top_word()
    defs = [("sales", f"{top}, latest year", at_year("st:sales", cmp)),
            ("g5", f"{top} growth a year, five years", own("sales_cagr_5y")),
            ("p5", "Profit growth a year, five years", own("profit_cagr_5y")),
            ("nm", "Net margin", own("net_margin")),
            ("roe", "Return on equity", own("roe")),
            ("roce", "Return on capital employed", own("roce", lambda s: not cmp.fin(s))),
            ("pe", "P/E", own("pe")),
            ("pb", "P/B", own("pb"))]
    used = [(cid, lab, fn) for cid, lab, fn in defs if any((i := fn(s)) and cmp.ok(s, i) for s in cmp.syms)]
    if not used:
        return None
    rows = []
    for s in cmp.syms:
        cells = {}
        for cid, _lab, fn in used:
            i = fn(s)
            cells[cid] = cmp.shown(s, i) if i else {"text": "n.a."}
        rows.append({"key": s, "name": cmp.name(s), "cells": cells})
    cols = [{"id": cid, "label": lab, "better": "higher"} for cid, lab, _fn in used]
    return S.visual("scorecard", "glance", "At a glance", {"rows": rows, "cols": cols, "scale": "level"},
                    "A row a company, a column a measure: the darker the cell, the higher the figure among the companies shown. It says "
                    "where each figure stands, not which company is better. Each company's latest year; P/E and P/B at its latest close; "
                    "n.a. where a measure is not one of its business, – where it is not stored.", min_h=1.2 + 0.42 * len(rows))


def cover(cmp: Cmp, warning: str):
    """The first page, at a glance: each company's market value (the tiles the cover prints too), the scorecard and who they are."""
    tiles = [{"label": cmp.short(s), "value": cmp.cell(s, f"co:{s}:cap"), "sub": [{"text": "market value"}], "series": []}
             for s in cmp.syms if cmp.ok(s, f"co:{s}:cap")]
    blocks = []
    if tiles:
        blocks.append(S.visual("kpi_tiles", "cover_tiles", "Market value", {"tiles": tiles},
                               "Each company's market value at its latest stored close.", min_h=1.2))
    if warning:
        # a warning, not a refusal: said on the first page; the scorecard then takes a page of its own (both did not fit on one with
        # four companies)
        blocks.append(S.words("industries", [{"text": warning}], priority=2))
    else:
        blocks.append(glance_card(cmp))
    head = figures_line(cmp, "Market value", lambda s: f"co:{s}:cap") or \
        name_spans(cmp, cmp.syms) + [{"text": " side by side, from their filed figures"}]
    return section("cover", "cover", "At a glance", head, blocks)


def size(cmp: Cmp):
    top = cmp.top_word()
    a = lines(cmp, "sales_years", f"{top} by year", "st:sales",
              "A line a company, a point a year, oldest on the left, on one scale; each company's filed figure.", span=6)
    b = lines(cmp, "profit_years", "Net profit by year", "st:profit",
              "A line a company, a point a year, on one scale; each company's filed net profit.", span=6)
    t = table(cmp, "growth", "Growth a year", [
        ("s3", f"{top}, three years", own("sales_cagr_3y")), ("s5", f"{top}, five years", own("sales_cagr_5y")),
        ("s10", f"{top}, ten years", own("sales_cagr_10y")), ("p3", "Profit, three years", own("profit_cagr_3y")),
        ("p5", "Profit, five years", own("profit_cagr_5y")), ("p10", "Profit, ten years", own("profit_cagr_10y"))],
        "Compound growth a year over the years named, each company to its latest year; n.m. where the first year's figure is too small (or "
        "a loss) for a rate to mean anything.")
    if a is None and b is None and t is None:
        cmp.omit("size", "fewer than two years of sales are stored for these companies")
        return None
    if a is None:
        a = bars(cmp, "sales_latest", f"{top}, latest year", at_year("st:sales", cmp), "A bar a company, the largest first: its latest filed year.")
    head = figures_line(cmp, f"{top} in the latest year", at_year("st:sales", cmp),
                        tail=lambda s: [{"text": f" ({latest_year(cmp, s, 'st:sales')})"}] if latest_year(cmp, s, "st:sales") else [])
    return section("size", "size", "Size and growth", head, [a, b, t])


def margins(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    # D3: the page leads with bars of the latest year (the pages before and after lead with lines)
    blocks = [bars(cmp, "net_margin_now", "Net margin, latest year", own("net_margin"), "A bar a company: net profit as a share of "
                   + cmp.top_word().lower() + " in its latest year.")]
    if len(ops) >= 2:
        blocks.append(lines(cmp, "ebitda_margin", "EBITDA margin by year", "rs:ebitda_margin",
                            "A line a company, a point a year: operating profit before depreciation as a share of sales.", syms=ops, span=6))
    blocks.append(lines(cmp, "net_margin", "Net margin by year", "rs:net_margin",
                        "A line a company, a point a year: net profit as a share of " + cmp.top_word().lower() + ".", span=6 if len(ops) >= 2 else 12))
    blocks.append(table(cmp, "margins_now", "Margins in the latest year", [
        ("ebitda", "EBITDA margin", own("ebitda_margin", lambda s: not cmp.fin(s))), ("net", "Net margin", own("net_margin")),
        ("oi", "Other income, share of profit before tax", own("other_income_share_of_pbt", lambda s: not cmp.lender(s)))],
        "Each company's latest year. n.a.: EBITDA margin is not a measure of a lender's or an insurer's business."))
    head = figures_line(cmp, "Net margin in the latest year", own("net_margin"))
    sec = section("margins", "margins", "Margins", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("margins", "no margin is stored for two years or more")
    return sec


def _lead_first(blocks: list) -> list:
    """The page's blocks with a picture first (picture-first, L6): a table moves after the first visual."""
    bs = [b for b in blocks if b is not None]
    vis = [b for b in bs if b.visual]
    return ([vis[0]] + [b for b in bs if b is not vis[0]]) if vis else bs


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
    blocks.append(table(cmp, "returns_now", "Returns in the latest year", [
        ("roe", "Return on equity", own("roe")), ("roce", "Return on capital employed", own("roce", lambda s: not cmp.fin(s))),
        ("roa", "Return on assets", own("roa"))],
        "Each company's latest year. n.a.: return on capital employed is not a measure of a lender's or an insurer's business (its "
        "borrowing is its business); return on assets is the one read for them."))
    head = figures_line(cmp, "Return on equity in the latest year", own("roe"))
    sec = section("returns", "returns", "Returns", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("returns", "no return is stored for these companies")
    return sec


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
                          {"text": "Not its measure"} if mm is None else {"text": L.STATUS.get(mm["gap"] or "not_disclosed", L.NOT_DISCLOSED)})
        rows.append({"key": s, "name": cmp.name(s), "cells": cells})
    first = {kid: per[next(s for s in cmp.syms if kid in per[s] and per[s][kid]["shown"])][kid] for kid in shared}
    cols = [{"id": kid, "label": L._label(first[kid]), "better": "higher"} for kid in shared]
    periods = []
    for s in cmp.syms:
        labs = [per[s][k]["labels"][-1] for k in shared if latest(s, k)]
        if labs:
            periods.append(f"{cmp.short(s)}, {L.mid(L.period_words(labs[-1]))}")
    how = safe_words("A row a company, a column a measure, each company's latest reported period (" + "; ".join(periods) + "): the darker "
                     "the cell, the higher the figure among the companies shown, which says where it stands, not which is better. A measure "
                     "a company does not report says why.",
                     "A row a company, a column a measure, each company's latest reported period: the darker the cell, the higher the "
                     "figure among the companies shown. A measure a company does not report says why.")
    blocks = [S.visual("scorecard", "industry_card", "The industry's measures, latest period", {"rows": rows, "cols": cols, "scale": "level"}, how,
                       min_h=1.2 + 0.42 * len(rows))]
    for kid in shared[:KPIS_MOST]:
        hold = [s for s in cmp.syms if latest(s, kid)]
        pts = [(e, s, lab) for s in hold for lab in per[s][kid]["labels"] if (e := _kpi_end(cmp.m(s), kid, lab)) is not None]
        cols_ = columns(pts, KPI_POINTS)
        title = safe_words(L._label(first[kid]), "An industry measure")
        if len(cols_) < 2 or not any(sum(1 for c in cols_ if s in c["of"]) >= 2 for s in hold):
            continue                       # one period each: its latest figure is in the card above
        series, ones = [], []
        for s in hold:
            p = [{"label": c["label"], "value": cmp.raw(s, f"kpi:{kid}@{c['of'][s]}"), "cell": cmp.cell(s, f"kpi:{kid}@{c['of'][s]}")}
                 for c in cols_ if s in c["of"]]
            if len(p) >= 2:
                series.append({"name": cmp.name(s), "key": s, "points": p})
            elif p:
                ones.append(s)
        if len(series) < 2:
            continue                       # a line beside no other is no comparison: the card above has each latest figure
        note = gaps_note(cmp, cols_, [x["key"] for x in series])
        if ones:
            note = (note + " " if note else "") + safe_words(
                "One period stored, so no line: " + names_said([cmp.short(x) for x in ones]) + " (its latest figure is in the card above).",
                "A company with one period stored has no line; its latest figure is in the card above.")
        blocks.append(S.visual("time_line", f"kpi_{kid}", title, {"series": series, "labels": [c["label"] for c in cols_]},
                               "A line a company, a point a period, labelled by the month the period ends in, as each company reports it.",
                               excluded_note=note, span=6, min_h=2.4))
    fam = next(iter(fams)) if len(fams) == 1 else ""
    title = f"The {L.family_word(fam)} industry's own measures" if fam else "Industry measures they share"
    k0 = shared[0]
    head = figures_line(cmp, safe_words(L._label(first[k0]), "The first measure"), lambda s: latest(s, k0))
    return section("industry", "industry", safe_words(title, "Industry measures they share"), head, blocks)


def balance(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    # D3: the page leads with bars of the latest year (the pages before and after lead with other pictures)
    blocks = [bars(cmp, "net_worth_now", "Net worth, latest year", at_year("st:net_worth", cmp), "A bar a company: shareholders' funds "
                   "in its latest filed year.")]
    if len(ops) >= 2:
        blocks.append(lines(cmp, "debt_equity", "Debt to equity by year", "rs:debt_equity",
                            "A line a company, a point a year: borrowings over net worth.", syms=ops, span=6))
    blocks.append(lines(cmp, "net_worth", "Net worth by year", "st:net_worth", "A line a company, a point a year: shareholders' funds as "
                        "filed, on one scale.", span=6))
    blocks.append(table(cmp, "balance_now", "The balance sheet in the latest year", [
        ("nw", "Net worth", at_year("st:net_worth", cmp)), ("debt", "Borrowings", at_year("st:borrowings", cmp)),
        ("de", "Debt to equity", own("debt_equity", lambda s: not cmp.fin(s))),
        ("deb", "Debt to EBITDA", own("debt_ebitda", lambda s: not cmp.fin(s))),
        ("ic", "Interest cover", own("interest_cover", lambda s: not cmp.fin(s)))],
        "Each company's latest year. n.a.: a lender's or an insurer's borrowing and deposits are its business, so debt to equity, debt "
        "to EBITDA and interest cover are not read for it (its capital is on the industry page)."))
    head = figures_line(cmp, "Debt to equity in the latest year", own("debt_equity", lambda s: not cmp.fin(s)), ops) or \
        figures_line(cmp, "Net worth in the latest year", at_year("st:net_worth", cmp))
    sec = section("balance", "balance", "Balance sheet strength", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("balance", "no balance sheet is stored for these companies")
    return sec


def cash(cmp: Cmp):
    ops = [s for s in cmp.syms if not cmp.fin(s)]
    if len(ops) < 2:
        cmp.omit("cash", "cash flow is compared for companies that are not lenders or insurers (a lender's cash from operations swings with "
                         "its deposits and loans), and fewer than two of these are")
        return None
    blocks = [lines(cmp, "cfo_to_profit", "Cash from operations to net profit by year", "rs:cfo_to_profit",
                    "A line a company, a point a year: the year's cash from operations against its net profit.", syms=ops, span=6),
              lines(cmp, "fcf_years", "Free cash flow by year", "st:fcf", "A line a company, a point a year: cash from operations less "
                    "capex, on one scale.", syms=ops, span=6),
              table(cmp, "cash_now", "Cash in the latest year", [
                  ("cfo", "Cash from operations", at_year("st:cfo", cmp)), ("capex", "Capex", at_year("st:capex", cmp)),
                  ("fcf", "Free cash flow", at_year("st:fcf", cmp)), ("c5", "Cash from operations to profit, five years",
                                                                       own("cfo_to_profit_5y"))],
                  "Each company's latest year; capex is the cash spent on fixed assets as filed, or worked out from the balance sheet where "
                  "none is filed.", syms=ops)]
    head = figures_line(cmp, "Free cash flow in the latest year", at_year("st:fcf", cmp), ops)
    sec = section("cash", "cash", "Cash flow", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("cash", "no cash flow is stored for two or more of these companies")
    return sec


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
    if mt:
        groups = []
        for s in cmp.syms:
            if not all(cmp.ok(s, f"val:{mt}:{p}") for p in ("current", "median", "p10", "p90")):
                continue
            v, lo, hi = cmp.raw(s, f"val:{mt}:current"), cmp.raw(s, f"val:{mt}:p10"), cmp.raw(s, f"val:{mt}:p90")
            groups.append({"name": cmp.name(s), "key": s, "value": cmp.cell(s, f"val:{mt}:current"), "median": cmp.cell(s, f"val:{mt}:median"),
                           "p10": cmp.cell(s, f"val:{mt}:p10"), "p90": cmp.cell(s, f"val:{mt}:p90"), "out": bool(v > hi or v < lo)})
        if groups:
            w = METRIC_WORDS[mt]
            blocks.append(S.visual("flag_strip", "own_history", f"{w} now against each company's own history",
                                   {"groups": groups, "labels": {"value": "Latest month end", "median": "Its own median",
                                                                 "p10": "Its own tenth percentile", "p90": "Its own ninetieth percentile"}},
                                   f"A row a company, each on its own scale: the bar is the middle eight in ten of its own month-end {w} over "
                                   "the years stored, the tick its own median, the dot its latest month end (filled when outside the bar).",
                                   min_h=1.4 + 0.45 * len(groups)))
    blocks.append(bars(cmp, "pe_now", "P/E at the latest close", own("pe"), "A bar a company: price over its latest year's earnings a share."))
    blocks.append(table(cmp, "multiples_now", "Multiples at the latest close", [
        ("cap", "Market value", own("cap")), ("pe", "P/E", own("pe")), ("pb", "P/B", own("pb")),
        ("ev", "EV/EBITDA", own("ev_ebitda", lambda s: not cmp.fin(s))), ("dy", "Dividend yield", own("div_yield"))],
        "Each company at its latest stored close. n.a.: EV/EBITDA is not a measure of a lender's or an insurer's business."))
    if mt:
        w = METRIC_WORDS[mt]
        blocks.append(table(cmp, "own_band", f"{w} against its own history", [
            ("now", "Latest month end", lambda s: f"val:{mt}:current"), ("med", "Own median", lambda s: f"val:{mt}:median"),
            ("p10", "Own tenth percentile", lambda s: f"val:{mt}:p10"), ("p90", "Own ninetieth percentile", lambda s: f"val:{mt}:p90"),
            ("n", "Months", lambda s: f"band:{mt}#months")],
            f"Each company's month-end {w} over the months named, from its stored closes and filings.", priority=3))
    head = figures_line(cmp, "P/E at the latest close", own("pe")) or figures_line(cmp, "P/B at the latest close", own("pb"))
    sec = section("valuation", "valuation", "Valuation now and against its own history", head, _lead_first(blocks))
    if sec is None:
        cmp.omit("valuation", "no multiple is stored for these companies")
    return sec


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
        cmp.omit("ownership", "the shareholding pattern is stored for fewer than two of these companies")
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
    head = figures_line(cmp, "Promoters' holding, latest quarter", lambda s: f"hold:{span[s][1]}@promoter" if span[s][1] else None)
    return section("ownership", "ownership", "Ownership and its changes", head, blocks)


def flags(cmp: Cmp):
    from ..docs.sections import flags as F
    wide = F.allowed(cmp.audience)
    tiles = []
    for s in cmp.syms:
        if cmp.ok(s, "events:red"):
            tiles.append({"label": cmp.short(s), "value": cmp.cell(s, "events:red"),
                          "sub": [{"text": "red-flag filings; "}, cmp.cell(s, "events:amber"), {"text": " to watch"}], "series": []})
    if not tiles:
        cmp.omit("flags", "the companies' filings are not read for flags yet")
        return None
    defs = [("red", "Red-flag filings", lambda s: "events:red"), ("amber", "Filings to watch", lambda s: "events:amber"),
            ("years", "Years read", lambda s: "events:years")]
    if wide:
        defs += [("out", "Checks that stand out", lambda s: "flags:out"), ("pos", "Positives that stand out", lambda s: "flags:positives")]
    blocks = [S.visual("kpi_tiles", "flag_tiles", "Filings flagged by the rules", {"tiles": tiles},
                       "Each company's exchange filings over the years read, sorted by the app's rules: red (such as an auditor resigning, a "
                       "default or a fraud) and to watch (such as a key officer leaving or a large fund raise).", min_h=1.5),
              table(cmp, "flag_counts", "Flags in the filings", defs,
                    "Counts of filings by the app's rules over the years read; a count says what was filed, not what it means for the "
                    "company." + (" The checks that stand out are the company deck's checks of the filings, each against its industry." if wide else ""))]
    head = figures_line(cmp, "Red-flag filings over the years read", lambda s: "events:red")
    return section("flags", "flags", "Flags in the filings", head, blocks)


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
                  ("rate", "Discount rate", lambda s: f"assume:rate@{pick[s]}"), ("mult", "Exit multiple", lambda s: f"assume:multiple@{pick[s]}"),
                  ("g", "Growth needed a year", lambda s: f"assume:growth@{pick[s]}"), ("h5", "Delivered, five years", lambda s: "assume:history@5y")],
                  "Each company at the middle discount rate of its own grid and an exit multiple from its own history; the rest of its grid is on "
                  "its own deck. Profit growth for most companies, book value growth for a lender or an insurer.", syms=syms)]
    head = figures_line(cmp, "Growth a year today's price needs", lambda s: f"assume:growth@{pick[s]}" if s in pick else None, syms)
    return section("assumes", "assumes", "What the price assumes", head, _lead_first(blocks))


SECTION_WORDS = {"size": "Size and growth", "margins": "Margins", "returns": "Returns",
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
    rows = []
    for s in cmp.syms:
        m = cmp.m(s)
        fam = cmp.family(s)
        rows.append(S.row(s, {"co": cmp.name(s), "industry": {"text": L.family_word(fam).capitalize() if fam else "Not placed in an industry"},
                              "basis": {"text": m.header.basis.capitalize()}, "unit": {"text": R.CR.amount_unit(m)},
                              "years": cmp.shown(s, "header:figures_as_of"), "prices": cmp.shown(s, "header:prices_as_of"),
                              "filing": cmp.shown(s, "header:latest_filing_at")}))
    blocks.append(S.table("sources", "Sources, company by company", [S.col("co", "Company"), S.col("industry", "Industry"),
                                                                     S.col("basis", "Statements"), S.col("unit", "Amounts in"),
                                                                     S.col("years", "Figures to", True), S.col("prices", "Prices to", True),
                                                                     S.col("filing", "Latest filing", True)], rows,
                          "Each company's statements as filed with the exchange, its quarterly shareholding pattern and its exchange "
                          "closes, as stored on the dates named.", priority=2))
    defs = [("reading", "Reading the figures", "Growth is compound a year between the years named. Years and quarters are labelled by the month "
             "they end in; two companies' years ending within six months of each other share a column, both named. Marks: n.m. not "
             "meaningful (a tiny base), n.a. not a measure of the company's business, – not stored (never a zero)."),
            ("units", "Units", "Amounts in each company's own unit (named above); percentages and multiples as filed or worked out once.")]
    if warning:
        defs.append(("industries", "Industries", warning))
    if cmp.omitted:
        said = "; ".join(f"{SECTION_WORDS.get(o['id'], o['id'])}: {o['why']}" for o in cmp.omitted)
        defs.append(("left_out", "Not compared here", safe_words(said + ".", "Some pages are left out where the companies' figures are not "
                                                                 "stored for two or more of them.")))
    defs += [("ai", "AI", AI_USE), ("disclaimer", "Please note", DISCLAIMER)]
    blocks.append(S.table("definitions", "Definitions", [S.col("what", "Term"), S.col("text", "What it means here")],
                          [S.row(k, {"what": {"text": w}, "text": {"text": t}}) for k, w, t in defs], priority=2))
    return S.section("method", "method", "Method and sources", [{"text": "How the figures were set side by side, and where each comes from"}],
                     blocks)


# ---------- the document ----------
def industry_of(cmp: Cmp, s: str) -> tuple[str, str]:
    """(a key two companies of one industry share, the industry in words): the company's lens family, else the first step of its industry
    path as filed ("Banks"); ("", "") when neither is known (an unknown industry is no difference)."""
    fam = cmp.family(s)
    if fam:
        return fam, L.family_word(fam)
    path = [p for p in cmp.m(s).header.industry_path if p]
    if not path:
        return "", ""
    w = path[0] if path[0][1:2].isupper() else path[0][:1].lower() + path[0][1:]       # "FMCG" stays as filed, "Banks" -> "banks"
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
    return h


def build(cs: R.CompareSet, audience: str = "") -> DocSpec:
    """The comparison deck's DocSpec for a reader of `audience` ("" | "basic" | "pro" | "owner" | "admin": what the price assumes, and the
    checks that stand out, only for the company deck's own audiences). Pure in the models: the same set gives the same DocSpec."""
    if not LEAST <= len(cs.order) <= MOST:
        raise ValueError(f"a comparison is of {LEAST} to {MOST} companies")
    cmp = Cmp(cs, audience=audience)
    warning = industry_warning(cmp)
    secs = [cover(cmp, warning)]
    if warning and (card := glance_card(cmp)) is not None:
        secs.append(S.section("glance", "glance", "At a glance", figures_line(cmp, "Return on equity in the latest year", own("roe"))
                              or [{"text": "At a glance"}], [card]))
    for fn in PAGES:
        got = fn(cmp)
        if got is not None:
            secs.append(got)
    secs.append(method(cmp, warning))
    secs = [s for s in secs if s is not None]
    h = header_of(cmp)
    if warning:
        h["warning"] = warning
    return DocSpec(kind=KIND, theme_id=f"{h['region']}:{h['symbol']}", sections=secs, header=h, counts={}, omitted=list(cmp.omitted))


def both(cs: R.CompareSet, audience: str = "") -> dict[str, DocSpec]:
    """{"compare": the deck, "compare_web": the page}: the page is the deck's own sections from one run of the builders, so every id it
    prints is the string the deck prints (parity)."""
    d = build(cs, audience)
    return {KIND: d, WEB_KIND: DocSpec(kind=WEB_KIND, theme_id=d.theme_id, sections=list(d.sections), header=dict(d.header),
                                       counts=dict(d.counts), omitted=list(d.omitted))}


def check(spec: DocSpec, cs: R.CompareSet) -> list:
    """The checks a comparison answers to on its own (P0 each): C1 (every printed number names its id and reproduces it), C5 (a chart's
    members are its table's) and C7 (one chart, one measure), with L6 (P1, picture first)."""
    return S.c1(spec, cs, R) + S.c4(spec, cs, R) + S.c5(spec) + S.c7(spec) + S.lead_visuals(spec)
