"""F: the appendix: every company the theme names, counted or listed, with its figures in their state (the full companies appendix stays:
owner decision 10), part by part (design round 1: a band names each part and, for those listed, why they are not counted; the table is
laid out two to a page, split evenly), the marks every figure may carry, and how the counts are made."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import derived as D
from .. import spec as S
from ..refs import abroad_counted
from ..refs import usable as ref_usable
from ...figures import consolidation
from ...universe import part_fit as PF
from ...universe.roles import FLOOR_SAYS

FLOOR_WHY = "adjacent, under the size and quality floor"
from .base import NOTE_STATES, Ctx, by_cap, by_revenue, is_lender_layer

KEYS = ("revenue", "ebitda", "pe", "cap")
LENDER_KEYS = ("revenue", "roa", "pb", "cap")
FULL_KEYS = ("revenue", "ebitda", "net", "roce", "roe", "pe", "cap")          # up to FEW_ROWS companies counted: every figure, one table a page
FULL_LENDER_KEYS = ("revenue", "roa", "roe", "gnpa", "nii_assets", "pb", "pe", "cap")
FEW_ROWS = 100
WHY = {"adjacent": "adjacent to the theme", "supplier": "suppliers", "customer": "customers", "unconfirmed": "under review",
       "conglomerate_segment": "their theme segment is not counted", "core": "under review (low confidence)", "excluded": "left out"}


def _band(key: str, text: str, col: str = "name") -> dict:
    """A band row naming what follows, in the table's first column `col` (round 4: the notes table's bands were keyed "name", a column it
    does not have, and printed as empty grey rows)."""
    return S.row(key, {col: S.text_cell(text)}, band=True)


def notes_block(ctx: Ctx, marked: list[tuple[str, str]] | None = None, listed: list[tuple[str, list[str]]] | None = None):
    """The marks a figure may carry, who is counted, and what each measure of the lens means (the how-to-read page's legend, design round
    1: kept, as one table here, two to a page)."""
    from .lens import any_company, extended_figure, has_figure, kpi_rows
    from .overview import LEGEND
    from ...narrative.blurbs import plain
    rows = [_band("band:marks", "Marks used in this document", "mark")]
    rows += [S.row(f"mark:{i}", {"mark": S.text_cell(b), "means": S.text_cell(t)}) for i, (b, t) in enumerate(LEGEND)]
    kpis = kpi_rows(ctx)
    if kpis:
        rows.append(_band("band:measures", "What each measure of the industry means", "mark"))
        # lens174: an extended measure (not on the lens page) with its median, or that none is stored, after its definition
        rows += [S.row(f"kpi:{k['id']}", {"mark": S.text_cell(k["name"]),
                                          "means": S.text_cell(k["definition"]) if k.get("core", True) else
                                          [{"text": k["definition"].rstrip(".") + "."}] + extended_figure(ctx, k)}) for k in kpis if has_figure(ctx.model, k)]
        # ov266: a measure no company has is named, not explained one by one (a page and a half of "Not stored for any company counted")
        if none := [k for k in kpis if not has_figure(ctx.model, k)]:
            rows.append(S.row("kpi:none", {"mark": S.text_cell("Not stored"), "means": S.text_cell(f"For {any_company(ctx.model, none)}: {', '.join(k['name'] for k in none)}.")}))
    if marked:                 # each marked figure of the companies' table, with what its mark says (f4 round 2's notes)
        rows.append(_band("band:marked", "Figures to read with care, and why", "mark"))
        rows += [S.row(f"marked:{sym}:{k}", {"mark": {"text": f"{S.name_cell(ctx.model, sym)['text']}, {plain(S.fmt.label(k))}", "name": sym},
                                             "means": S.ref_cell(ctx.model, f"co:{sym}:{k}:note")}) for sym, k in marked]
    if (once := counted_once(ctx.model)):          # ov r1: whoever adds up the table finds the totals, and why two rows are in them once
        rows.append(_band("band:once", "Companies whose figures are in another's here, and in the totals once", "mark"))
        rows += once
    if (seg := counted_by_segment(ctx.model)):
        rows.append(_band("band:counted", "Groups counted by one of their businesses, not whole", "mark"))
        rows += seg
    if (far := by_cap(ctx, abroad_counted(ctx.model))):        # counted, their Form 20-F or 40-F figures turned into dollars
        rows.append(_band("band:abroad", "Foreign filers: companies counted that file with the SEC as foreign companies", "mark"))
        rows += names_rows(ctx.model, "abroad", "Figures in dollars, from the annual report they file with the SEC", far, cols=("mark", "means"))
    if listed:                 # the companies listed with a part, not counted: by name, a line for each part and why (design round 1)
        rows.append(_band("band:listed", "Companies listed with a part but not counted: in no total, median or chart", "mark"))
        for i, (label, syms) in enumerate(listed):
            names: list[dict] = []
            for k, sy in enumerate(syms):
                names += ([{"text": ", "}] if k else []) + [S.name_cell(ctx.model, sy)]
            rows.append(S.row(f"listed:{i}", {"mark": S.text_cell(label), "means": names}))
    return S.table("notes", "Terms, measures and the companies listed", [S.col("mark", "Term or measure"), S.col("means", "What it means")], rows,
                   "Every total, median and count is worked out once, from the companies counted, and printed the same way on the page, "
                   "in the deck and in the guide.", priority=3, appendix=True)


def counted_once(m) -> list[dict]:
    """A row for each company whose revenue is inside another's here, or of whose market value another holds a stake: the table prints both whole, the
    totals hold the shared part once (US Restaurants: the partnership's $9.4 bn beside Restaurant Brands' own, a part's total $9.4 bn under its rows)."""
    says = {"revenue": "revenue", "cap": "market value"}
    out = []
    for k, what in says.items():
        a = m.aggregates.get(f"theme:{k}:sum")
        for n in sorted((a.extra.get("netted") if a is not None else None) or [], key=lambda n: (n["parent"], n["symbol"])):
            why = " holds a stake in it: the stake is in the totals once, not in both market values" if k == "cap" else \
                " files the same business's revenue: in the totals once" if "same business" in n["how"] else " counts it in its own revenue: in the totals once"
            out.append(S.row(f"once:{k}:{n['symbol']}:{n['parent']}", {"mark": {"text": f"{S.name_cell(m, n['symbol'])['text']}, {what}", "name": n["symbol"]},
                                                                      "means": [S.name_cell(m, n["parent"]), S.text_cell(why)]}))
    return out


def counted_by_segment(m) -> list[dict]:
    """A row for each group the totals take by its business of the theme's: the table prints the whole company, so its rows came to more than the total under
    them and nothing said why (a theme of 97 companies: ₹19.13 lakh cr printed, its rows came to ₹21.17 lakh cr). app/adds_up reads these rows too."""
    from ...model.build import by_segment
    out = []
    for s, (name, rev, cap) in by_segment(m).items():
        means = [{"text": f"Counted by its {name} business: "}]
        if rev is not None:
            means += [S.ref_cell(m, f"co:{s}:counted:revenue"), {"text": " of its revenue"}]
        if cap is not None:
            means += [{"text": " and "}] * (rev is not None) + [S.ref_cell(m, f"co:{s}:counted:cap"), {"text": " of its market value, the same share of it,"}]
        means.append({"text": " is in the totals. Its margins and returns are the whole group's, so they are in no median." if cap is None or rev is None else
                      " are in the totals. Its margins and returns are the whole group's, so they are in no median."})
        out.append(S.row(f"counted:{s}", {"mark": S.name_cell(m, s), "means": means}))
    return out


def listed_why(m, x, s: str) -> str:
    """Why a company listed with the part `x` is not counted (the appendix's bands; wb211: the workbook's list too)."""
    d = m.companies[s].decision
    if d.role == "conglomerate_segment" and s not in x.members:
        return "groups that don't file this business's figures apart"
    if d.role == "adjacent" and any(str(r).startswith(FLOOR_SAYS) for r in d.reasons):
        return FLOOR_WHY          # vet round 2: one compact line, after the others
    if d.role == "adjacent" and any(str(r).startswith(consolidation.SAME_SAYS) for r in d.reasons):
        return "the same accounts as another company here, counted once"
    if d.role == "adjacent" and (said := next((words[0] for start, words in PF.LISTED.items() if any(str(r).startswith(start) for r in d.reasons)), "")):
        return said
    if d.role == "adjacent":      # rel225: the reason in a reader's words
        from .overview import ABROAD, PART, left_out_kind
        said = {ABROAD: "based abroad, with no annual report at the SEC", PART: "only one of their segments is the theme's business"}.get(left_out_kind(d))
        if said:
            return said
    return WHY.get(d.role, d.role)


LISTED_INLINE = 40     # design r2: up to this many companies listed, a line a part and why; more, a list of names three columns wide
MANY_ROWS = 200        # from this many companies counted, three figures a company (revenue, margin, market value)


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
    # ov252: US banks and insurers file no return on assets here: their net margin stands in its place, never a column of dashes
    if "roa" in keys and not any(D.fig(m, s, "roa") is not None for x in m.layers for s in x.members):
        keys = tuple("net" if k == "roa" else k for k in keys)
    # ov r1 (US REITs: six pages with "EBITDA margin" over 195 dashes and one figure): the margin most of them file heads the column
    every = [s for x in m.layers for s in x.members]
    files = lambda k: sum(1 for s in every if D.fig(m, s, k) is not None)          # noqa: E731
    if "ebitda" in keys and files("ebitda") * 10 < files("net"):
        keys = tuple(dict.fromkeys("net" if k == "ebitda" else k for k in keys))
    rows, listed_rows, bare, valued = [], [], [], []
    for x in m.layers:
        lid = x.def_.id
        # a counted company with no figure under any of the table's headings is named in one line a part, never a row of dashes (the owner, December
        # 2026: four pages of the Gold miners deck were explorers with a dash in every cell)
        # ov r1 (the live theme page's deck: "Cerebras Systems - - - - - - $31.9 bn"): one with its market value alone is named with it, no row of dashes
        said = [s for s in by_revenue(ctx, list(x.members)) if figured(ctx, s, [k for k in keys if k != "cap"])]
        priced = [s for s in x.members if s not in set(said) and ref_usable(m, f"co:{s}:cap")]
        none = [s for s in x.members if s not in set(said) | set(priced)]
        if said:
            rows.append(_band(f"band:{lid}", x.def_.name))
            rows += [_company_row(ctx, s, keys) for s in said]
        if priced:
            valued.append((x.def_.name, by_cap(ctx, priced)))
        if none:
            bare.append((x.def_.name, by_cap(ctx, none)))
        listed: dict[str, list[str]] = {}
        for s in by_revenue(ctx, list(x.adjacent)):
            listed.setdefault(listed_why(m, x, s), []).append(s)
        for why, syms in sorted(listed.items(), key=lambda t: "size and quality floor" in t[0]):
            listed_rows.append((f"{x.def_.name}: {why}", syms))
    if not rows and not listed_rows and not bare and not valued:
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
    if valued:
        named = [row for i, (part, syms) in enumerate(valued) for row in names_rows(m, f"valued:{i}", part, syms, link=True, value="cap")]
        blocks.append(S.table("companies_valued", "Companies counted that have a market value and no filed figure stored yet",
                              [S.col("group", "Counted, with a market value alone"), S.col("names", "Companies, and their market value")], named, appendix=True))
    if bare:
        named = [row for i, (part, syms) in enumerate(bare) for row in names_rows(m, f"bare:{i}", part, syms, link=True)]
        blocks.append(S.table("companies_bare", "Companies counted that have no figure stored yet", [S.col("group", "Counted, with no figure yet"), S.col("names", "Companies")],
                              named, appendix=True))
    # vet round 2: the adjacent companies under the size and quality floor are named in one compact table, a line a part with the names
    # along it, never a row each in the dense list
    floor_rows = [(lab, syms) for lab, syms in listed_rows if lab.endswith(FLOOR_WHY)]
    listed_rows = [(lab, syms) for lab, syms in listed_rows if not lab.endswith(FLOOR_WHY)]
    if listed_rows:            # design r2: the companies listed, not counted, their names grouped by part and why
        title = "Companies listed with a part but not counted: in no total, median or chart"
        if sum(len(syms) for _l, syms in listed_rows) <= LISTED_INLINE:      # a few: a line a part and why, the names along it
            grp = []
            for i, (label, syms) in enumerate(listed_rows):
                grp += names_rows(m, f"listed:{i}", label, syms)
            blocks.append(S.table("listed", title, [S.col("group", "Part, and why"), S.col("names", "Companies")], grp, appendix=True))
        else:                                                                  # many: a dense list of names, three columns to a page
            names = [_band("band:listed", "Listed with a part, not counted: in no total, median or chart")]
            for i, (label, syms) in enumerate(listed_rows):
                names.append(_band(f"band:listed:{i}", label))
                names += [S.row(f"listed:{i}:{sy}", {"name": S.name_cell(m, sy)}) for sy in syms]
            blocks.append(S.table("listed", title, [S.col("name", "Company")], names, appendix=True).model_copy(
                update={"meta": {"appendix": True, "two_up": True, "up": 3}}))
    if floor_rows:
        grp = []
        for i, (label, syms) in enumerate(floor_rows):
            grp += names_rows(m, f"floor:{i}", label[:-len(FLOOR_WHY)].rstrip(": "), syms)
        blocks.append(S.table("listed_floor", "Smaller companies listed with a part, under the size and quality floor: in no total",
                              # round 38: the heading says why (an appendix table's title is not drawn), as the pages that send the reader here say it does
                              [S.col("group", "Part, and under the size and quality floor"), S.col("names", "Companies")], grp, appendix=True))
    blocks.insert(0, notes_block(ctx, marked))
    return S.section("appendix", "appendix", "Appendix", H.for_section("appendix", m), blocks)


# cdeck2b (company plan 6.1, additive): each company counted links to its own page, where its company deck is one click away (the cell's
# "url"; its printed words are unchanged)
COMPANY_PAGE = "/research/{region}/{symbol}"


def company_url(m, s: str) -> str:
    region = str(getattr(m, "region", "") or "IN").upper()
    return COMPANY_PAGE.format(region="US" if region == "US" else "IN", symbol=s)


NAMES_A_ROW = 50        # about seven lines of a names column


def names_rows(m, key: str, label: str, syms: list[str], link: bool = False, cols: tuple[str, str] = ("group", "names"), value: str = "") -> list[dict]:
    """A part's companies along a row, the names after the first fifty on rows of their own: a table is split between rows, so one row of hundreds of
    names (Biotech, 303 companies with no revenue) ran off its page and over the page's foot. `value`: a figure of each, after its name."""
    out = []
    for n, at in enumerate(range(0, len(syms), NAMES_A_ROW)):
        names: list[dict] = []
        for k, sy in enumerate(syms[at:at + NAMES_A_ROW]):
            c = S.name_cell(m, sy)
            names += ([{"text": ", "}] if k else []) + [{**c, "url": company_url(m, sy)} if link else c] + \
                ([{"text": " "}, S.ref_cell(m, f"co:{sy}:{value}")] if value else [])
        out.append(S.row(f"{key}:{n}" if n else key, {cols[0]: S.text_cell(f"{label} (continued)" if n else label), cols[1]: names}))
    return out


def figured(ctx: Ctx, s: str, keys) -> bool:
    """Whether a company has a figure to print under any of the headings."""
    return any(ref_usable(ctx.model, f"co:{s}:{k}") for k in keys)


def _company_row(ctx: Ctx, s: str, keys) -> dict:
    m = ctx.model
    cells = {"name": {**S.name_cell(m, s), "url": company_url(m, s)}}
    for k in keys:
        cells[k] = S.ref_cell(m, f"co:{s}:{k}")
    return S.row(s, cells)
