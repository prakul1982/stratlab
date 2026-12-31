"""F: a lender's and an insurer's own pages (company plan section 4, page 9's variants, phase 2). They take the place of pages 7-9 (profit
into cash, working capital, the balance sheet), which no lender or insurer is read on (K7):

- lenders (banks, NBFCs): `lenders_quality` (asset quality: gross and net NPA, credit cost, provision coverage, slippage), `lenders_funding`
  (funding and growth: CASA, deposit and loan growth, margins and the cost of funds) and `lenders_capital` (capital and returns: CET1,
  capital adequacy, liquidity, ROA, with the return on equity and on assets by year);
- insurers: `insurers_solvency` (solvency, the combined, claims and expense ratios) and `insurers_persistency` (persistency at the
  thirteenth and sixty-first months, the value of new business and its growth).

Which pages, in which order: the family's lens "company" block (`pages`) when it names them, else the family's defaults here. Each page draws
the family's own measures the model holds over time (builder A's sector lens with history: "kpi:<id>@<period>"), a small chart a measure
with the family median as a dashed line where enough companies disclose it, and a table of the latest periods. A page with no measure of
its own stored is not drawn: it is named on the method page with why. Nothing here computes a number."""
from __future__ import annotations

import re

from ....data_rules import NOT_FOUND_IN
from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import drawn as DR
from . import lens as L
from .base import Ctx, INSURERS, LENDERS, cell, raw, section, text, usable

PAGES = {
    "lenders_quality": ("Asset quality", "asset quality", ("gnpa", "nnpa", "credit_cost", "pcr", "slippage", "stage2", "collection_eff")),
    "lenders_funding": ("Funding and growth", "funding and growth", ("casa", "deposit_growth", "advances_growth", "aum_growth", "disb_growth",
                                                                     "nim", "nii_assets", "cost_of_deposits", "cost_of_funds", "yield_loans",
                                                                     "spread", "cd_ratio", "nii_growth")),
    "lenders_capital": ("Capital and returns", "capital and returns", ("cet1", "crar", "lcr", "roa", "cost_income", "opex_aum")),
    "insurers_solvency": ("Solvency and claims", "solvency and claims", ("solvency", "combined_ratio", "claims_ratio", "expense_ratio")),
    "insurers_persistency": ("Persistency and new business", "persistency and new business",
                             ("persistency_13", "persistency_61", "vnb_margin", "ape_growth", "premium_growth", "protection_share", "roev",
                              "embedded_value")),
}
# R211: a US insurer is read on its underwriting and its book value; solvency margins and persistency are what Indian insurers file
US_PAGES = {"insurers_solvency": ("Underwriting", "underwriting"), "insurers_persistency": ("Growth and capital", "growth and capital")}
DEFAULT = {"banks": ("lenders_quality", "lenders_funding", "lenders_capital"), "nbfc": ("lenders_quality", "lenders_funding", "lenders_capital"),
           **{f: ("insurers_solvency", "insurers_persistency") for f in INSURERS}}
PANELS_MOST = 6
TABLE_PERIODS = 6


def page_words(ctx: Ctx, pid: str) -> tuple[str, str]:
    """(the page's title, the same inside a sentence), as the company's market says it."""
    return (US_PAGES.get(pid) if ctx.model.header.region == "US" else None) or PAGES[pid][:2]


def pages_for(ctx: Ctx) -> tuple[str, ...]:
    """The variant pages of the company's family: the lens "company" block's `pages` that are known here, else the defaults; none for a
    family that is neither a lender nor an insurer."""
    if ctx.family not in LENDERS | INSURERS:
        return ()
    named = [p for p in (ctx.model.lens.pages or []) if p in PAGES]
    if not named:
        try:
            from ....theme_engine.lens import library
            named = [p for p in library.company_block(ctx.family, ctx.model.header.region).get("pages") or [] if p in PAGES]
        except Exception:
            named = []
    return tuple(named) or DEFAULT.get(ctx.family, ())


def _ids(ctx: Ctx, pid: str) -> tuple[str, ...]:
    """The page's measures: the model's own map of the company's lender or insurer pages (CompanyLens.groups, builder A's: one "insurers"
    list for both insurer pages, split here by this page's own measures), else this page's defaults."""
    groups = ctx.model.lens.groups or {}
    if pid in groups:
        return tuple(groups[pid])
    if pid.startswith("insurers_") and "insurers" in groups:
        solvency = set(PAGES["insurers_solvency"][2])
        return tuple(i for i in groups["insurers"] if (i in solvency) == (pid == "insurers_solvency"))
    return PAGES[pid][2]


def _measures(ctx: Ctx, ids: tuple[str, ...]) -> list[dict]:
    """The page's measures the model holds with a value, in the page's order: the lens page's measure dicts (labels, median)."""
    by_id = {m["id"]: m for m in L.measures(ctx)}
    return [by_id[i] for i in ids if i in by_id and by_id[i]["shown"] and (by_id[i]["kpi"] is None or by_id[i]["kpi"].source_kind != "page")]


MIN_MEASURES = 3            # with no measure over time, a page needs this many of its measures (else they stay on the industry page)
CAPITAL_YEARS = 3           # years of net worth a capital or solvency page can lead with when its measures have no history


def _years(ctx: Ctx, prefix: str) -> list[str]:
    return [y for y in ctx.years[-10:] if usable(ctx, f"{prefix}@{y}")]


def _deep(ctx: Ctx, pid: str, ms: list[dict]) -> bool:
    """Whether the page has depth of its own: a measure over two periods or more, three measures or more, or (capital, solvency) one
    measure with the net worth over the years behind it. Else its measures stay on the industry page (never a page of a tile or two)."""
    if any(len(m["labels"]) >= L.LINE_MIN for m in ms) or len(ms) >= MIN_MEASURES:
        return True
    return pid in ("lenders_capital", "insurers_solvency") and bool(ms) and len(_years(ctx, "st:net_worth")) >= CAPITAL_YEARS


def plan(ctx: Ctx) -> dict[str, list[dict]]:
    """{page id: its measures} for the pages this company's deck draws (a page without depth of its own is left out)."""
    out = {}
    for pid in pages_for(ctx):
        ms = _measures(ctx, _ids(ctx, pid))
        if ms and _deep(ctx, pid, ms):
            out[pid] = ms
    return out


def prepare(ctx: Ctx) -> None:
    """Tell the industry page which measures these pages draw (their lines and tables are there, not again on the industry page) and which
    they lead with (the industry page's title states another)."""
    for _pid, ms in plan(ctx).items():
        ctx.on_variants |= {m["id"] for m in ms}
        ctx.variant_heads.add(ms[0]["id"])


def _page(ctx: Ctx, pid: str):
    title, words = page_words(ctx, pid)
    ms = plan(ctx).get(pid)
    if not ms:
        held = _measures(ctx, _ids(ctx, pid))
        ctx.omit(pid, f"no {words} measure of the company is stored yet" if not held else
                 f"its {words} measures are on the industry's own page: no history of them is stored yet")
        return None
    lined = [m for m in ms if len(m["labels"]) >= L.LINE_MIN][:PANELS_MOST]
    blocks = []
    if len(lined) >= 2:
        groups = [L.line_group(ctx, m) for m in lined]
        blocks.append(S.visual("small_multiples", f"{pid}_lines", f"{title}, period by period",
                               {"groups": groups, "shared": False, "cols": 2 if len(groups) <= 4 else 3},
                               "A small chart a measure, each on its own scale, a point a period as the company disclosed it"
                               + ("; the dashed line is the family median." if any(g.get("median") or g.get("median_line") for g in groups)
                                  else "."), min_h=3.4))
    elif len(lined) == 1:
        # hist201: one measure over its periods is the same panel as two or more (its name, its latest point labelled, the family median
        # in each period dashed), one panel across the page; a time line labelled its latest with the chart's own title read
        # "CASA ratio, period by period 32.0%" (the HDFCBANK fixture of a real presentation's stated quarters)
        g = L.line_group(ctx, lined[0])
        blocks.append(S.visual("small_multiples", f"{pid}_lines", f"{L._label(lined[0])}, period by period",
                               {"groups": [g], "shared": False, "cols": 1},
                               "A point a period, as the company disclosed it, its latest labelled"
                               + ("; the dashed line is the family median." if g.get("median") or g.get("median_line") else "."), min_h=2.8))
    elif pid in ("lenders_capital", "insurers_solvency") and len(_years(ctx, "st:net_worth")) >= CAPITAL_YEARS:
        ys = _years(ctx, "st:net_worth")
        items = [{"name": y, "value": raw(ctx, f"st:net_worth@{y}"), "cell": cell(ctx, f"st:net_worth@{y}")} for y in ys]
        blocks.append(S.visual("share_bars", f"{pid}_net_worth", "Net worth by year, the capital behind the business",
                               {"items": items, "keep_order": True, "top_n": len(items)},
                               "A bar a year, oldest at the top: the shareholders' funds as filed.", min_h=2.4))
        blocks = DR.lead(DR.net_worth(ctx, ys), blocks)
    if lined:                                     # rel247: each measure as its figure and its latest periods' columns; every period's line is on the page behind
        cards = [{**L.card(ctx, m, L._tile(ctx, m)), "share": False} for m in lined]
        blocks = DR.lead(DR.seats(ctx, f"{pid}_seats", cards, 2.4, "Each card is a measure's latest figure, with its latest periods as columns."), blocks, whole=False,
                         behind=[{"text": f"{title}, period by period"}])
    rest = [m for m in ms if m not in lined] if len(lined) >= 1 else ms
    # R211: one or two measures left over the lines are in the table by period: a tile across the whole page for one of them was a page of its own
    tiles = [L._tile(ctx, m) for m in rest][:4] if len(rest) > 2 or not lined else []
    if tiles:
        old = S.visual("kpi_tiles", f"{pid}_tiles", f"{title}: the latest period", {"tiles": tiles},
                               "Each tile is one measure's latest value as the company disclosed it, with its period and the family "
                               "median where enough companies disclose it.", priority=1 if not blocks else 2, min_h=1.7)
        blocks += DR.lead(DR.seats(ctx, f"{pid}_seats", [L.card(ctx, m, t) for m, t in zip(rest, tiles)], 2.0), [old]) if not blocks else [old]
    blocks.append(_table(ctx, pid, title, ms) if lined else _latest(ctx, pid, title, ms))
    if pid == "lenders_capital":
        from .base import year_table
        yrs = [y for y in ctx.years[-TABLE_PERIODS:] if usable(ctx, f"st:net_worth@{y}") or usable(ctx, f"rs:roe@{y}")]
        if yrs:
            blocks.append(year_table(ctx, "lender_returns", "Capital and returns by year", yrs,
                                     [("Net worth", "st:net_worth"), ("Net profit", "st:profit"), ("Net profit to shareholders", "st:profit_owners"), ("Return on equity", "rs:roe"),
                                      ("Return on assets", "rs:roa")], "From the filed statements; the returns worked out once.", priority=3))
    return section(pid, pid, title, _headline(ctx, ms, {m["id"] for m in lined}), blocks)


def _latest(ctx: Ctx, pid: str, title: str, ms: list[dict]):
    """The page's measures with their latest value, its period, what each is and the family median (no history stored)."""
    rows = []
    for m in ms:
        last = m["labels"][-1]
        rows.append(S.row(m["id"], {"m": L._name_cell(m), "latest": cell(ctx, f"kpi:{m['id']}@{last}"), "period": text(L.period_words(last)),
                                    "what": text(m["definition"] if m["definition"] and not any(ch.isdigit() for ch in m["definition"]) else "–"),
                                    "med": cell(ctx, m["median_ref"]) if m["median"] else text("–")}))
    return S.table(f"{pid}_table", f"{title}: every measure stored", [S.col("m", "Measure"), S.col("latest", "Latest"),
                   S.col("period", "Period"), S.col("what", "What it is"), S.col("med", "Family median")], rows,
                   "As disclosed in the company's results, presentations or regulatory filings.", L.history_note(ms, f"its {title[:1].lower()}{title[1:]} measures").strip(), priority=2)          # ov r1 (HDFC Bank: "of these measures" twice in the appendix, away from both tables)


_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
_MY = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* ((?:19|20)\d{2})\b")


# invest236 (HDFC Bank's page: deposit growth "Sep 2026 on Sep 2025" in the Sep 2025 column): a change is named by its period and, after "on"
# (or "against"), the period it is measured from; the figure belongs to the first
_FROM = re.compile(r"\s+(?:on|vs\.?|versus|against|compared with)\s+(?:the )?(?:year to |quarter to )?(?=(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}\b)", re.I)


def own_period(label: str) -> tuple[str, str]:
    """A label's own period and what it is measured from ("Sep 2026 on Sep 2025": ("Sep 2026", "Sep 2025")); ("...", "") for a figure
    that is no change. The one place a change's label is read: the column it sits in and the words beside its name both come from here."""
    parts = _FROM.split(str(label or ""), maxsplit=1)
    return (parts[0], parts[1]) if len(parts) == 2 and _MY.search(parts[0]) else (str(label or ""), "")


def _since(own: str, was: str) -> str:
    """How far back a change is measured from, in words ("on a year before"); "" for a figure that is no change."""
    a, b = _MY.findall(own), _MY.findall(was)
    if not a or not b:
        return ""
    gap = (int(a[-1][1]) - int(b[-1][1])) * 12 + _MONTHS[a[-1][0]] - _MONTHS[b[-1][0]]
    return {12: "on a year before", 3: "on the quarter before", 6: "on six months before"}.get(gap, f"on {b[-1][0]} {b[-1][1]}")


def period_end(ctx: Ctx, label: str) -> tuple[str, tuple[int, int]]:
    """web205 (owner, the live HDFCBANK page: columns "Dec 2025, Jun 2026, Mar 2026, Sep 2026", the chart's Sep 2025 missing): a period's
    end as its month and year ("Quarter to Sep 2026", "6 months to Sep 2026, annualised" and "Sep 2026" all end in Sep 2026), read from
    the label's own last month and year (a change's own period, never the one it is measured from: own_period), else from the stored
    period's end date; (its words, (year, month)) for sorting by time."""
    got = _MY.findall(own_period(label)[0])
    if got:
        mon, yr = got[-1]
        return f"{mon} {yr}", (int(yr), _MONTHS[mon])
    end = _end(ctx, label)
    if len(end) >= 7 and end[:4].isdigit() and end[5:7].isdigit():
        y, m = int(end[:4]), int(end[5:7])
        return f"{[k for k, v in _MONTHS.items() if v == m][0]} {y}", (y, m)
    return str(label or ""), (0, 0)


def basis_words(label: str) -> str:
    """The span a figure is read over, in words, when it is not a balance at the period's end ("quarter", "half year, annualised", "on a
    year before"); "" for a figure at the end of a month."""
    own, was = own_period(L.period_words(label))
    t = _MY.sub("", own).replace(" to ", " ").strip(" ,;")
    t = " ".join(t.split()).replace(" ,", ",")
    return ", ".join(x for x in (t[:1].lower() + t[1:], _since(own, was)) if x)


def _table(ctx: Ctx, pid: str, title: str, ms: list[dict]):
    """The page's measures a row each, a column a period end in time's order (web205: the oldest on the left; one column per end, never a
    second column for the same end read over a quarter or a half year); a figure read over a span says so in its row's name ("Net interest
    margin, quarter"); the family median last."""
    ends: dict[tuple[int, int], str] = {}
    for m in ms:
        for lab in m["labels"]:
            words, key = period_end(ctx, lab)
            ends.setdefault(key, words)
    keys = sorted(ends)[-TABLE_PERIODS:]
    rows = []
    for m in ms:
        name = dict(L._name_cell(m))
        cells: dict = {"m": name}
        spans: list[str] = []
        for i, key in enumerate(keys):
            labs = [lab for lab in m["labels"] if period_end(ctx, lab)[1] == key]
            # a balance at the end beats a figure over a span ending there; then the label as the model lists it last
            labs.sort(key=lambda lab: (bool(basis_words(lab)), -m["labels"].index(lab)))
            if labs:
                cells[f"p{i}"] = cell(ctx, f"kpi:{m['id']}@{labs[0]}")
                b = basis_words(labs[0])
                if b and b not in spans:
                    spans.append(b)
            else:
                cells[f"p{i}"] = {"text": "–"}
        if spans:
            name["text"] = f"{name['text']}, {'; '.join(spans)}"
        cells["med"] = cell(ctx, m["median_ref"]) if m["median"] else {"text": "–"}
        rows.append(S.row(m["id"], cells))
    cols = [S.col("m", "Measure")] + [S.col(f"p{i}", ends[k], True) for i, k in enumerate(keys)] + [S.col("med", "Family median", True)]
    return S.table(f"{pid}_table", f"{title} by period", cols, rows, "As disclosed in the company's results, presentations or regulatory "
                   "filings, a column a period end, oldest first; a measure read over a quarter or a half year says so beside its name; – "
                   "where a period's figure was " + NOT_FOUND_IN + ".", priority=2)


def _end(ctx: Ctx, label: str) -> str:
    for k in ctx.model.lens.kpis:
        for v in k.values:
            if v.period.label == label:
                return str(v.period.end or "")
    return ""


def _headline(ctx: Ctx, ms: list[dict], drawn: set | None = None) -> list[dict] | None:
    """The page's title: its lead measure from its first period drawn (hist201, W7: only a measure the page draws as a line), else against
    the family median, else its latest value."""
    m = ctx.model
    for x in ms:
        name = x["name"]
        if any(ch.isdigit() for ch in name):
            continue
        ws, was = [], L._was(name)
        if len(x["labels"]) >= L.LINE_MIN and x["id"] in (drawn or set()) and L.moved(ctx, x):
            ws.append(L.titled(x, was, first=x["labels"][0]))
        if x["median"]:
            ws.append(L.titled(x, was, median=True))
        ws.append(L.titled(x, was))
        got = H.first(m, *ws)
        if got:
            return got
    return None


def lenders_quality(ctx: Ctx):
    return _page(ctx, "lenders_quality")


def lenders_funding(ctx: Ctx):
    return _page(ctx, "lenders_funding")


def lenders_capital(ctx: Ctx):
    return _page(ctx, "lenders_capital")


def insurers_solvency(ctx: Ctx):
    return _page(ctx, "insurers_solvency")


def insurers_persistency(ctx: Ctx):
    return _page(ctx, "insurers_persistency")


def variants(ctx: Ctx) -> list:
    """The family's variant pages in their order, each built (None: left out and named on the method page)."""
    fns = {"lenders_quality": lenders_quality, "lenders_funding": lenders_funding, "lenders_capital": lenders_capital,
           "insurers_solvency": insurers_solvency, "insurers_persistency": insurers_persistency}
    return [fns[p](ctx) for p in pages_for(ctx)]
