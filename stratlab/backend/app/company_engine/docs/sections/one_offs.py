"""rel225 (the investor's finding 8: ABB's Mar 2026 quarter had ₹1,541 crore of other income, said under the P/E on its overview and nowhere in its full
analysis, whose headline read "valued at 53.1x earnings"; ITC's year to Mar 2025 had ₹17,803 crore, beside bars of ₹35,052 crore of profit and a return
on equity of 48.5% with no note): the overview's rule for a lifted quarter (intel/company.base_effects) carried to every page of the deck that prints the
quarter or the year, one sentence a page. A lender's or an insurer's other income is its business: neither has the note."""
from __future__ import annotations

import re
from statistics import median

from .... import half_years
from ....theme_engine.contracts import DocSection
from .. import per100
from .base import Ctx

TIMES = 2.0                    # other income this many times the median of the other periods shown...
PART = 0.15                    # ...and this much above it, as a share of the period's profit, lifts the period (base_effects' own two marks)
MORE = 1.5                     # ov r1: ...and its share of the period's profit this many times the usual one: income that grew with the business lifts no year
LEAST = 3                      # other periods a median needs
QUARTER_PAGES = ("cover", "peers", "valuation", "assumes", "quarters")
YEAR_PAGES = ("business", "financials", "margins", "cash")
OUTSIDE_PAGES = ("findings", "financials", "margins", "peers")


def _lifted(rows: list[tuple[str, float | None, float | None]]) -> list[str]:
    """The labels of the periods ([(label, other income, profit)]) their other income lifted (pure)."""
    out = []
    for i, (lab, o, p) in enumerate(rows):
        others = [x[1] for j, x in enumerate(rows) if j != i and x[1] is not None]
        if o is None or not p or p <= 0 or len(others) < LEAST:
            continue
        m = median(others)
        usual = [x[1] / x[2] for j, x in enumerate(rows) if j != i and x[1] is not None and x[2] and x[2] > 0]
        if len(usual) >= LEAST and o / p < MORE * median(usual):
            continue          # Maruti Suzuki, Mar 2025: 5,199 of 14,500, as 4,248 of 13,488 and 4,569 of 14,680 beside it
        if m > 0 and o >= TIMES * m and o - m >= PART * p:
            out.append(lab)
    return out


def quarters(ctx: Ctx) -> list[str]:
    """The lifted ones among the last four quarters: what a P/E on the last twelve months has in it."""
    if ctx.lender or ctx.insurer:
        return []
    qs = [q for q in ctx.model.quarterly.quarters if q.state == "ok"]
    year = {q.label for q in qs[-(12 // ctx.model.quarterly.months):]}
    return [x for x in _lifted([(q.label, q.other_income, q.profit) for q in qs]) if x in year]


def years(ctx: Ctx) -> list[str]:
    if ctx.lender or ctx.insurer:
        return []
    st = ctx.model.statements
    at = lambda k, i: (lambda xs: xs[i].value if i < len(xs) and xs[i].usable() else None)(st.lines.get(k) or [])          # noqa: E731
    return [x for x in _lifted([(y.label, at("other_income", i), at("profit", i)) for i, y in enumerate(st.years)]) if x in ctx.years[-10:]]


def note(ctx: Ctx, kind: str) -> str | None:
    """The page's sentence, or None. Periods only, no figure in our own words (C1): the amounts are in the appendix's tables."""
    if kind in OUTSIDE_PAGES and (out := per100.outside(ctx.model, ctx.Y)):
        # ov r1: a year whose whole profit came from outside the business is said on every page that prints its margin or its return, over a peers' median too
        what = {"other_income": "Other income and one-offs were at least the whole profit before tax",
                "other_most": "Other income and one-offs were half or more of the profit before tax", "ebitda": "Net profit was above the operating profit (EBITDA)",
                "after_tax": f"Net profit was well above the profit before tax, with {per100.credit(ctx.model, ctx.Y)} added after it",
                "sales": "Net profit was above the year's whole sales"}[out]
        return f"{what} in {ctx.Y}: that year's net profit, net margin and return on equity are not from the business alone."
    if kind in QUARTER_PAGES:
        labs = quarters(ctx)[-2:]
        what = "that profit is in the last twelve months' earnings behind the P/E" if kind != "quarters" else "part of that profit is from outside its business"
        n = ctx.model.quarterly.months
        return f"Other income in {half_years.the(n, *labs)} was far above its other {half_years.word(n)}s': {what}." if labs else None
    if kind in YEAR_PAGES:
        labs = [x for x in years(ctx)[-2:] if kind != "business" or x == ctx.Y]          # ov r1 (Hindustan Unilever's coins: "it keeps ₹23.36"): the account's page is of one year
        those = "those years'" if len(labs) > 1 else "that year's"
        what = f"{those} profit, margins and returns hold income from outside its business" if kind != "cash" else f"{those} profit holds income its operations did not bring in"
        return f"Other income in the year{'s' if len(labs) > 1 else ''} to {_and(labs)} was far above its other years': {what}." if labs else None
    return None


def _and(labs: list[str]) -> str:
    return " and ".join(labs)


_ABOUT = re.compile(r'"ref":\s*"(?:rs:(?:net_margin|roe)@|st:profit@|co:[^:"]+:(?:net_margin|roe)")')          # a year's net profit, net margin or return on equity


def with_note(ctx: Ctx, sec: DocSection) -> DocSection:
    """The section with its sentence as the note line under its first picture or table, which the web page and the slide both print; under the cover's
    tiles it joins their own caption (the web page's only: the slide's cover has no line to spare, and the pages on the P/E say it there). Unchanged
    where nothing lifted what it prints."""
    t = note(ctx, sec.kind)
    if t and t.endswith("behind the P/E.") and "P/E" not in sec.model_dump_json():
        return sec          # ov r1 (Hindustan Unilever's P/B page): a page with no P/E on it has nothing that profit lifted
    if t and sec.kind == "peers" and "not from the business alone" in t and not re.search(r"co:[^:\"]+:(?:net_margin|roe|pe)\b", sec.model_dump_json()):
        return sec          # ov r1 (GMR Power & Urban Infra: a page of price to book alone)
    at = next((i for i, b in enumerate(sec.blocks) if b.kind != "text"), None)
    if not t or at is None:
        return sec
    blocks = list(sec.blocks)
    b = blocks[at]
    field = "how_to_read" if b.kind == "kpi_tiles" else "excluded_note"
    blocks[at] = b.model_copy(update={field: f"{getattr(b, field) or ''} {t}".strip()})
    # ov r1 (round 33; Tata Motors Passenger Vehicles: a net margin of 24.6% and a return on equity of 75.7% from the sale of a business, with no word of
    # it on the web page's sales and margins): where that first picture is the deck's alone, the web page's own first block says it there; and a block that
    # opens a page of its own in the deck, and prints the year's figures, says it again on that page
    page = next((i for i, x in enumerate(blocks) if x.kind != "text" and not x.meta.get("deck_only")), None) if b.meta.get("deck_only") else None
    for i in range(at + 1, len(blocks)):
        x = blocks[i]
        marks = {**({"web_note": t} if i == page else {}),
                 **({"again": t} if x.meta.get("own_page") and "P/E" not in t and _ABOUT.search(x.model_dump_json()) else {})}
        if marks:
            blocks[i] = x.model_copy(update={"meta": {**x.meta, **marks}})
    return sec.model_copy(update={"blocks": blocks})
