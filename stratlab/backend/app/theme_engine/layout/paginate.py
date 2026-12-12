"""The paginator (plan section 4): sections of blocks onto 13.333 x 7.5 in pages, measured with the real fonts.

Each block declares its priority (1 lead, 2 primary, 3 secondary), its span (full 12 / wide 8 / narrow 4 / half 6 columns), and its
minimum, ideal and maximum height. Blocks are laid in rows down the content area (a wide beside a narrow is an 8/4 row; two halves a 6/6
row). When a row does not fit what is left of the page, the paginator tries, in this order:
  1. split a table, keeping 5 or more rows in each part and repeating the header;
  2. move a secondary block to a continuation page;
  3. shorten names with the short-label dictionary only;
  4. move the block to the appendix.
A primary block that fits an empty page goes to a continuation page. Text is never set under 11 pt and never cut.

Fill rule: a page under 45% full first lets its visuals grow to their maximum height, then is merged with the next page of its section
(or the next section's, when both sections allow it) when the two fit on one page. Appendix tables of 1-3 rows are combined on one page.
Every move is recorded in the report, and whatever still breaks a rule is left for the gates (checks.py)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from . import measure as ms
from . import tokens as tk
from .grid import CONTENT, Box, columns
from .scene import Scene
from .table import TableSpec, measure_table, table_scene
from .templates import SPAN_COLS, page_template

ROW_GAP = tk.S4


@dataclass
class LayoutBlock:
    id: str
    kind: str = "visual"                   # visual | table | tiles | text
    priority: int = 2                      # 1 lead, 2 primary, 3 secondary
    span: str = "full"                     # full | wide | narrow | half
    min_h: float = 1.5
    ideal_h: float | None = None
    max_h: float | None = None
    build: Callable[..., Scene] | None = None    # visuals and tiles: build(w=, h=) -> Scene
    table: TableSpec | None = None
    paras: list[str] = field(default_factory=list)
    appendix_ok: bool = True
    splittable: bool = True                # tables only: may be split across pages
    appendix: bool = False                 # belongs in the appendix (the full companies table, notes)
    title: str = ""
    fit: Callable[[float], float] | None = None   # visuals: the least height the visual draws whole in at width w (measured)

    def need(self, w: float, table: TableSpec | None = None) -> float:
        if self.kind == "table":
            return measure_table(table or self.table, w).height
        if self.kind == "text":
            return ms.text_height(self.paras, tk.BODY, w)
        return max(self.min_h, self.fit(w)) if self.fit else self.min_h

    def ideal(self, w: float) -> float:
        if self.kind in ("table", "text"):
            return self.need(w)
        return max(self.need(w), self.ideal_h or self.min_h)

    def most(self, w: float) -> float:
        if self.kind in ("table", "text"):
            return self.need(w)
        return max(self.ideal(w), self.max_h or self.ideal(w) * 1.4)


@dataclass
class SectionSpec:
    id: str
    title: str
    headline: str = ""
    blocks: list[LayoutBlock] = field(default_factory=list)
    required: bool = True
    mergeable: bool = False                # may share a page with a neighbouring mergeable section


@dataclass
class Placement:
    block: str
    box: Box
    part: tuple[int, int] | None = None   # a table's rows on this page
    shortened: bool = False


@dataclass
class PagePlan:
    section: str
    title: str
    headline: str
    kind: str = "section"                  # section | continuation | appendix
    placements: list[Placement] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)    # block ids per row
    sections: list[str] = field(default_factory=list)

    def used(self) -> float:
        return sum(p.box.area for p in self.placements)

    def fill(self) -> float:
        return self.used() / CONTENT.area

    def bottom(self) -> float:
        return max((p.box.bottom for p in self.placements), default=CONTENT.y)


@dataclass
class Pagination:
    pages: list[PagePlan]
    moves: list[dict]
    blocks: dict[str, LayoutBlock]
    problems: list[dict]                   # {"code": "L1"|"L4", "page": i, "block": id, "why": ...}
    tables: dict[str, TableSpec] = field(default_factory=dict)


def _rows(blocks: list[LayoutBlock]) -> list[list[LayoutBlock]]:
    out, i = [], 0
    while i < len(blocks):
        a = blocks[i]
        b = blocks[i + 1] if i + 1 < len(blocks) else None
        if b and sorted([a.span, b.span]) in (["narrow", "wide"], ["half", "half"]):
            out.append([a, b])
            i += 2
        else:
            out.append([a])
            i += 1
    return out


def _widths(row: list[LayoutBlock]) -> list[tuple[int, int]]:
    if len(row) == 1:
        return [(0, 12)]
    a = SPAN_COLS[row[0].span]
    return [(0, a), (a, 12 - a)]


class _Paginator:
    def __init__(self, sections: list[SectionSpec]):
        self.sections = sections
        self.pages: list[PagePlan] = []
        self.moves: list[dict] = []
        self.problems: list[dict] = []
        self.blocks: dict[str, LayoutBlock] = {}
        self.appendix: list[tuple[LayoutBlock, TableSpec | None]] = []
        self.tables: dict[str, TableSpec] = {}       # the table as moved to the appendix (shortened or a remaining part)

    def new_page(self, sec: SectionSpec, kind: str) -> PagePlan:
        p = PagePlan(sec.id, sec.title if kind != "continuation" else f"{sec.title} (continued)", sec.headline if kind == "section" else "",
                     kind, sections=[sec.id])
        self.pages.append(p)
        return p

    def place_row(self, page: PagePlan, row, hs, tables=None, parts=None, short=None):
        y = page.bottom() + (ROW_GAP if page.placements else 0.0)
        for k, (blk, (c0, n), h) in enumerate(zip(row, _widths(row), hs)):
            c = columns(c0, n)
            page.placements.append(Placement(blk.id, Box(c.x, y, c.w, h), (parts or [None] * len(row))[k], bool(short and short[k])))
        page.rows.append([b.id for b in row])

    def room(self, page: PagePlan) -> float:
        return CONTENT.bottom - page.bottom() - (ROW_GAP if page.placements else 0.0)

    def run(self) -> Pagination:
        for sec in self.sections:
            for b in sec.blocks:
                self.blocks[b.id] = b
            self.section(sec)
        self.fill_rule()
        self.appendix_pages()
        return Pagination(self.pages, self.moves, self.blocks, self.problems)

    def section(self, sec: SectionSpec):
        page = self.new_page(sec, "section")
        for b in sec.blocks:
            if b.appendix:
                self.appendix.append((b, b.table))
        queue: list[tuple[list[LayoutBlock], dict]] = [(r, {}) for r in _rows([b for b in sec.blocks if not b.appendix])]
        deferred: list[tuple[list[LayoutBlock], dict]] = []
        while queue or deferred:
            if not queue:
                queue, deferred = deferred, []
                page = self.new_page(sec, "continuation")
            row, st = queue.pop(0)
            ws = [columns(c0, n).w for c0, n in _widths(row)]
            tables = [st.get("table") or b.table for b in row]
            needs = [b.need(w, t) for b, w, t in zip(row, ws, tables)]
            room = self.room(page)
            if max(needs) <= room + 1e-6:
                hs = [min(max(b.ideal(w) if b.kind not in ("table", "text") else nd, nd), room) for b, w, nd in zip(row, ws, needs)]
                h = max(hs)
                self.place_row(page, row, [h] * len(row), parts=[st.get("part")] * len(row), short=[st.get("short")] * len(row))
                continue
            blk = row[0]
            # 0. the visuals already on the page were placed at their ideal height: give back what they do not need
            if self.compress(page, max(needs) - room):
                queue.insert(0, (row, st))
                continue
            # 1. split a table: >= 5 rows a part, header repeated
            if len(row) == 1 and blk.kind == "table" and blk.splittable:
                t = tables[0]
                lay = measure_table(t, ws[0])
                k = 0
                while k < len(t.rows) and lay.height_of(0, k + 1) <= room + 1e-6:
                    k += 1
                k = min(k, len(t.rows) - tk.MIN_PART_ROWS)
                if k >= tk.MIN_PART_ROWS:
                    base = (st.get("part") or (0, len(t.rows)))[0]
                    self.place_row(page, row, [lay.height_of(0, k)], parts=[(base, base + k)], short=[st.get("short")])
                    self.moves.append({"action": "split", "block": blk.id, "page": len(self.pages) - 1, "rows": [base, base + k]})
                    queue.insert(0, (row, {"table": t.part(k, len(t.rows)), "part": (base + k, base + len(t.rows)),
                                           "short": st.get("short")}))
                    page = self.new_page(sec, "continuation")
                    continue
            # 2. a secondary block to a continuation page
            if all(b.priority >= 3 for b in row):
                deferred.append((row, st))
                self.moves.append({"action": "continue", "block": blk.id, "why": "secondary block past the page"})
                continue
            # 3. shorten names with the short-label dictionary only
            if len(row) == 1 and blk.kind == "table" and tables[0].short and not st.get("short"):
                t2 = tables[0].shortened()
                if measure_table(t2, ws[0]).height < measure_table(tables[0], ws[0]).height - 1e-6:
                    self.moves.append({"action": "shorten", "block": blk.id})
                    queue.insert(0, (row, {**st, "table": t2, "short": True}))
                    continue
            empty_h = CONTENT.h
            # a table taller than a page that could not split in what is left of this one splits from the top of the next
            long_table = len(row) == 1 and blk.kind == "table" and blk.splittable and len(tables[0].rows) >= 2 * tk.MIN_PART_ROWS
            if page.placements and (max(needs) <= empty_h + 1e-6 or long_table):
                self.moves.append({"action": "next_page", "block": blk.id})
                queue.insert(0, (row, st))
                page = self.new_page(sec, "continuation")
                continue
            # 4. the appendix
            if all(b.appendix_ok and b.priority >= 2 for b in row):
                for b, t in zip(row, tables):
                    self.appendix.append((b, t))
                    self.moves.append({"action": "appendix", "block": b.id, "why": f"needs {max(needs):.2f} in, the page has {room:.2f}"})
                continue
            # nothing left: placed in the room there is and reported (L1)
            self.place_row(page, row, [room] * len(row), parts=[st.get("part")] * len(row))
            for b in row:
                self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id,
                                      "why": f"needs {max(needs):.2f} in, the page has {room:.2f}"})
        self.pages = [p for p in self.pages if p.placements or p.kind == "section"]

    def compress(self, page: PagePlan, deficit: float) -> bool:
        """Shrink the page's visual rows toward the height they need (never below it) by `deficit` in all, the rows below moving up;
        False (nothing changed) when their spare height is less than the deficit."""
        if deficit <= 0 or not page.placements:
            return False
        spare = []
        for ids in page.rows:
            pl = [p for p in page.placements if p.block in ids]
            blks = [self.blocks[i] for i in ids]
            if any(b.kind in ("table", "text") for b in blks) or not pl:
                spare.append(0.0)
                continue
            need = max(b.need(p.box.w) for b, p in zip(blks, pl))
            spare.append(max(0.0, pl[0].box.h - need))
        if sum(spare) < deficit - 1e-6:
            return False
        left = deficit + 1e-4
        for ids, sp in zip(page.rows, spare):
            take = min(sp, left)
            if take <= 0:
                continue
            pl = [p for p in page.placements if p.block in ids]
            y0 = pl[0].box.y
            for p in page.placements:
                if p.block in ids:
                    p.box = Box(p.box.x, p.box.y, p.box.w, p.box.h - take)
                elif p.box.y > y0 + 1e-6:
                    p.box = Box(p.box.x, p.box.y - take, p.box.w, p.box.h)
            left -= take
        self.moves.append({"action": "compress", "page": len(self.pages) - 1, "by": round(deficit, 3)})
        return True

    def grow(self, page: PagePlan):
        """Let a page's visuals grow toward their maximum height (rows below shift down), while the page has room."""
        rows = page.rows
        spare = CONTENT.bottom - page.bottom()
        for ids in rows:
            if spare <= 0.01:
                break
            pl = [p for p in page.placements if p.block in ids]
            blks = [self.blocks[i] for i in ids]
            if any(b.kind in ("table", "text") for b in blks):
                continue
            cur = pl[0].box.h
            most = min(b.most(p.box.w) for b, p in zip(blks, pl))
            add = min(spare, max(0.0, most - cur))
            if add <= 0:
                continue
            y0 = pl[0].box.y
            for p in page.placements:
                if p.block in ids:
                    p.box = Box(p.box.x, p.box.y, p.box.w, p.box.h + add)
                elif p.box.y > y0 + 1e-6:
                    p.box = Box(p.box.x, p.box.y + add, p.box.w, p.box.h)
            spare -= add

    def fill_rule(self):
        for p in self.pages:
            if p.fill() < tk.MIN_FILL:
                self.grow(p)
        i = 0
        while i < len(self.pages) - 1:
            a, b = self.pages[i], self.pages[i + 1]
            same = b.kind == "continuation" and b.section == a.section
            both = self.section_of(a.section).mergeable and self.section_of(b.section).mergeable and b.kind == "section"
            if (a.fill() < tk.MIN_FILL or b.fill() < tk.MIN_FILL) and (same or both):
                h_a = a.bottom() - CONTENT.y
                h_b = b.bottom() - min(pl.box.y for pl in b.placements) if b.placements else 0
                if h_a + ROW_GAP + h_b <= CONTENT.h + 1e-6:
                    dy = a.bottom() + ROW_GAP - CONTENT.y
                    for pl in b.placements:
                        a.placements.append(Placement(pl.block, Box(pl.box.x, pl.box.y + dy, pl.box.w, pl.box.h), pl.part, pl.shortened))
                    a.rows.extend(b.rows)
                    a.sections.extend(s for s in b.sections if s not in a.sections)
                    if both and b.headline:
                        a.headline = f"{a.headline} {b.headline}".strip()
                    self.moves.append({"action": "merge", "pages": [i, i + 1]})
                    del self.pages[i + 1]
                    continue
            i += 1

    def section_of(self, sid: str) -> SectionSpec:
        return next(s for s in self.sections if s.id == sid)

    def appendix_pages(self):
        """Blocks moved to the appendix, each table on its own page; tables of 1-3 rows combined on one page while they fit."""
        if not self.appendix:
            return
        sec = SectionSpec("appendix", "Appendix", "")
        self.sections.append(sec)
        page, page_small = None, False
        for b, t in self.appendix:
            need = b.need(CONTENT.w, t)
            small = b.kind == "table" and t is not None and len(t.rows) <= tk.APPENDIX_COMBINE_ROWS
            if t is not None:
                self.tables[b.id] = t
            if need > CONTENT.h + 1e-6 and b.kind == "table" and t is not None and b.splittable:
                # a table taller than a page: a part a page, each part as many rows as fit (header repeated), never under 5
                lay = measure_table(t, CONTENT.w)
                most, k = 0, 0                    # the most rows a page holds (from the top), then the parts evened out over the pages
                while k < len(t.rows) and lay.height_of(0, k + 1) <= CONTENT.h + 1e-6:
                    k += 1
                most = max(k, tk.MIN_PART_ROWS)
                n_pages = -(-len(t.rows) // most)
                per = -(-len(t.rows) // n_pages)
                start = 0
                while start < len(t.rows):
                    k = min(len(t.rows), start + per)
                    while k > start + 1 and lay.height_of(start, k) > CONTENT.h + 1e-6:
                        k -= 1
                    page = self.new_page(sec, "appendix")
                    self.place_row(page, [b], [lay.height_of(start, k)], parts=[(start, k)])
                    self.moves.append({"action": "split", "block": b.id, "page": len(self.pages) - 1, "rows": [start, k]})
                    if lay.height_of(start, k) > CONTENT.h + 1e-6:
                        self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id, "why": "a part taller than a page"})
                    start = k
                page, page_small = None, False
                continue
            if page is None or not (small and page_small) or need > self.room(page) + 1e-6:
                page = self.new_page(sec, "appendix")
                page_small = small
            self.place_row(page, [b], [min(need, CONTENT.h)])
            if need > CONTENT.h + 1e-6:
                self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id, "why": "taller than a page"})


def paginate(sections: list[SectionSpec]) -> Pagination:
    p = _Paginator(list(sections))
    out = p.run()
    out.tables = p.tables
    return out


# ---------- pages as scenes ----------

def _frame(page: PagePlan, n: int, of: int, footer: str) -> Scene:
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id=f"page{n}", bg=tk.C["paper"])
    sc.text(tk.MARGIN, tk.MARGIN, tk.CONTENT_W, page.title, tk.TITLE, max_lines=1, h=ms.lh(tk.TITLE), head=True, role="title")
    if page.headline:
        sc.text(tk.MARGIN, tk.MARGIN + ms.lh(tk.TITLE) + 0.04, tk.CONTENT_W, page.headline, tk.BODY, max_lines=2, color=tk.C["ink2"],
                h=min(tk.TITLE_BAND - ms.lh(tk.TITLE) - 0.04, 2 * ms.lh(tk.BODY)), role="headline")
    fy = tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER
    sc.line(tk.MARGIN, fy, tk.PAGE_W - tk.MARGIN, fy, tk.C["line"], 0.6, role="rule")
    sc.text(tk.MARGIN, fy + 0.06, tk.CONTENT_W - 1.0, footer, tk.SMALL, max_lines=1, color=tk.C["muted"], role="footer")
    sc.text(tk.PAGE_W - tk.MARGIN - 1.0, fy + 0.06, 1.0, f"{n} / {of}", tk.SMALL, max_lines=1, color=tk.C["muted"], align="right",
            role="footer")
    return sc


def compose(pg: Pagination, footer: str = "Reported figures. Not investment advice.") -> list[Scene]:
    """The pages as scenes: title band, headline, footer and each placed block (visuals built at their box's size, tables drawn from
    their rows on this page, header repeated)."""
    out = []
    for n, page in enumerate(pg.pages, 1):
        sc = _frame(page, n, len(pg.pages), footer)
        kinds = []
        for pl in page.placements:
            b = pg.blocks[pl.block]
            kinds.append(b.kind)
            if b.kind == "table":
                t = b.table.shortened() if pl.shortened else b.table
                if page.kind == "appendix" and b.id in pg.tables:
                    t = pg.tables[b.id]
                if pl.part:
                    t = t.part(*pl.part)
                child = table_scene(t, pl.box.w, b.id)
            elif b.kind == "text":
                child = Scene(pl.box.w, pl.box.h, kind="text", id=b.id)
                child.text(0, 0, pl.box.w, "", tk.BODY, paras=b.paras, h=pl.box.h, color=tk.C["ink2"], role="prose")
            else:
                child = b.build(w=pl.box.w, h=pl.box.h)
                child.id = child.id or b.id
            child.meta.setdefault("slot", pl.box.as_tuple())
            sc.place(pl.box.x, pl.box.y, child)
        first = pg.blocks[page.placements[0].block] if page.placements else None
        spans = [[pg.blocks[i].span for i in r] for r in page.rows]
        sc.meta.update({"page_kind": page.kind, "section": page.section, "sections": page.sections, "headline": page.headline,
                        "lead_visual": bool(first and first.kind in ("visual", "tiles")), "fill": round(page.fill(), 3),
                        "template": page_template(spans, [[pg.blocks[i].kind for i in r] for r in page.rows], page.kind == "appendix")
                        if spans else "full"})
        out.append(sc)
    return out
