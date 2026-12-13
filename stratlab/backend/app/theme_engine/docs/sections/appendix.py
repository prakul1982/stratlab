"""F: the appendix: every company the theme names, counted or listed, with its figures in their state (the full companies appendix stays:
owner decision 10), part by part (design round 1: a band names each part and, for those listed, why they are not counted; the table is
laid out two to a page, split evenly), the marks every figure may carry, and how the counts are made."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import NOTE_STATES, Ctx, by_revenue, is_lender_layer

KEYS = ("revenue", "ebitda", "pe", "cap")
LENDER_KEYS = ("revenue", "roa", "pb", "cap")
FULL_KEYS = ("revenue", "ebitda", "net", "roce", "roe", "pe", "cap")          # up to FEW_ROWS companies counted: every figure, one table a page
FULL_LENDER_KEYS = ("revenue", "roa", "roe", "gnpa", "nii_assets", "pb", "pe", "cap")
FEW_ROWS = 100
ROLE = {"core": "Counted", "conglomerate_segment": "Counted by segment", "adjacent": "Listed: adjacent", "supplier": "Listed: supplier",
        "customer": "Listed: customer", "unconfirmed": "Listed: under review", "excluded": "Left out"}
WHY = {"adjacent": "adjacent to the theme", "supplier": "suppliers", "customer": "customers", "unconfirmed": "under review",
       "conglomerate_segment": "their theme segment is not counted", "core": "under review (low confidence)", "excluded": "left out"}


def _band(key: str, text: str) -> dict:
    return S.row(key, {"name": S.text_cell(text)}, band=True)


def notes_block(ctx: Ctx, marked: list[tuple[str, str]] | None = None):
    """The marks a figure may carry, who is counted, and what each measure of the lens means (the how-to-read page's legend, design round
    1: kept, as one table here, two to a page)."""
    from .lens import kpi_rows
    from .overview import LEGEND
    rows = [_band("band:marks", "Marks used in this document")]
    rows += [S.row(f"mark:{i}", {"mark": S.text_cell(b), "means": S.text_cell(t)}) for i, (b, t) in enumerate(LEGEND)]
    kpis = kpi_rows(ctx)
    if kpis:
        rows.append(_band("band:measures", "What each measure of the lens means"))
        rows += [S.row(f"kpi:{k['id']}", {"mark": S.text_cell(k["name"]), "means": S.text_cell(k["definition"])}) for k in kpis]
    if marked:                 # each marked figure of the companies' table, with what its mark says (f4 round 2's notes)
        rows.append(_band("band:marked", "Figures that carry a mark, and what it says"))
        rows += [S.row(f"marked:{sym}:{k}", {"mark": {"text": f"{S.name_cell(ctx.model, sym)['text']}, {S.fmt.label(k).lower()}", "name": sym},
                                             "means": S.ref_cell(ctx.model, f"co:{sym}:{k}:note")}) for sym, k in marked]
    return S.table("notes", "Marks and measures", [S.col("mark", "Mark or measure"), S.col("means", "What it means")], rows,
                   "Every total, median and count is worked out once, from the companies counted, and printed the same way on the page, "
                   "in the deck and in the guide.", priority=3, appendix=True)


MANY_ROWS = 200        # from this many companies counted, three figures a company (revenue, margin, market value)
NAMES_ACROSS = 4       # the companies listed, not counted: names only, four across


def appendix(ctx: Ctx) -> DocSection | None:
    """Every company counted with its figures, part by part, two tables to a page; every company listed with a part but not
    counted by name, part by part and by why (design round 1: their figures are in no total, and with them the appendix ran to more pages
    than the deck); the marks and measures, with each marked figure's note."""
    m = ctx.model
    lender = sum(1 for x in m.layers if x.members and is_lender_layer(ctx, x.def_.id)) * 2 > sum(1 for x in m.layers if x.members)
    keys = LENDER_KEYS if lender else KEYS
    n_counted = sum(len(x.members) for x in m.layers)
    up = 2
    if n_counted <= FEW_ROWS:           # a short list: every figure, a table across the page
        keys, up = (FULL_LENDER_KEYS if lender else FULL_KEYS), 1
    elif n_counted >= MANY_ROWS:        # a long list: three figures a company (revenue, margin, market value), names on one line
        keys = tuple(k for k in keys if k not in ("pe", "pb"))
    rows, listed_rows = [], []
    for x in m.layers:
        lid = x.def_.id
        if x.members:
            rows.append(_band(f"band:{lid}", x.def_.name))
            for s in by_revenue(ctx, list(x.members)):
                rows.append(_company_row(ctx, s, keys))
        listed: dict[str, list[str]] = {}
        for s in by_revenue(ctx, list(x.adjacent)):
            d = m.companies[s].decision
            why = WHY.get(d.role, d.role) if d.role != "core" else WHY["core"]
            if d.role == "conglomerate_segment" and s not in x.members:
                why = "their theme segment is not attributed"
            listed.setdefault(why, []).append(s)
        for why, syms in listed.items():
            listed_rows.append(S.row(f"band:{lid}:{why}", {"c0": S.text_cell(f"{x.def_.name}: {why}")}, band=True))
            for i in range(0, len(syms), NAMES_ACROSS):
                listed_rows.append(S.row(f"{lid}:{why}:{i}", {f"c{j}": S.name_cell(m, sy) for j, sy in enumerate(syms[i:i + NAMES_ACROSS])}))
    if not rows and not listed_rows:
        ctx.omit("appendix", "no company named")
        return None
    from ...contracts import DocSection as _DS
    from .base import marked_cells
    blocks = []
    marked: list = []
    if rows:
        cols = [S.col("name", "Company")] + [S.col(k, S.fmt.label(k), True) for k in keys]
        companies = S.table("companies", "Every company counted, with its figures", cols, rows, NOTE_STATES, appendix=True).model_copy(
            update={"meta": {"appendix": True, "two_up": up > 1, "up": up}})
        marked = marked_cells(m, _DS(id="appendix", kind="appendix", blocks=[companies]))
        blocks.append(companies)
    blocks.insert(0, notes_block(ctx, marked))
    if listed_rows:
        blocks.append(S.table("listed", "Every company listed with a part but not counted", [S.col(f"c{j}", "Company" if not j else "")
                                                                                             for j in range(NAMES_ACROSS)], listed_rows,
                              "Named with a part, never in its totals, medians or charts; why is in each band.", appendix=True))
    return S.section("appendix", "appendix", "Appendix", H.for_section("appendix", m), blocks)


def _company_row(ctx: Ctx, s: str, keys) -> dict:
    m = ctx.model
    cells = {"name": S.name_cell(m, s)}
    for k in keys:
        cells[k] = S.ref_cell(m, f"co:{s}:{k}")
    return S.row(s, cells)
