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
TIGHT_GAP = tk.S3          # rows on a page that has to hold one more block (compress): 12 pt apart instead of 16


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
    ok: Callable[[float, float], bool] | None = None   # visuals: whether it draws whole at (w, h) (a layout may change with height)

    def need(self, w: float, table: TableSpec | None = None) -> float:
        if self.kind == "table":
            return measure_table(table or self.table, w).height
        if self.kind == "text":
            return ms.text_height(self.paras, tk.BODY, w)
        return max(self.min_h, self.fit(w)) if self.fit else self.min_h

    def ideal(self, w: float) -> float:
        if self.kind in ("table", "text"):
            return self.need(w)
        h = max(self.need(w), self.ideal_h or self.min_h)
        return h if self.ok is None or self.ok(w, h) else self.need(w)

    def most(self, w: float) -> float:
        if self.kind in ("table", "text"):
            return self.need(w)
        return max(self.ideal(w), self.max_h or self.ideal(w) * 1.4)

    def draws(self, w: float, h: float) -> bool:
        return self.ok is None or self.ok(w, h)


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
                if not all(b.draws(w, h) for b, w in zip(row, ws) if b.kind not in ("table", "text")):
                    h = max(needs)            # every visual of the row draws whole at what it needs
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
                # the rest, when it ends on a page of its own, takes enough rows to fill that page to the fill rule (never leaving this
                # page under it, never under 5 rows a part)
                target = tk.MIN_FILL * CONTENT.h + 0.01
                while (k - 1 >= tk.MIN_PART_ROWS and lay.height_of(k, len(t.rows)) < target
                       and lay.height_of(k - 1, len(t.rows)) <= CONTENT.h
                       and (page.used() + ws[0] * lay.height_of(0, k - 1)) / CONTENT.area >= tk.MIN_FILL):
                    k -= 1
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
        tight = (ROW_GAP - TIGHT_GAP) * (len(page.rows) - 1)
        if sum(spare) < deficit - 1e-6:
            if sum(spare) + tight < deficit - 1e-6:
                return False
            # every visual at what it needs and the gaps between rows at 12 pt instead of 16 pt: restack the rows
            heights = {}
            for ids, sp in zip(page.rows, spare):
                for p in page.placements:
                    if p.block in ids:
                        heights[p.block] = p.box.h - sp
            y = CONTENT.y
            for ids in page.rows:
                pls = [p for p in page.placements if p.block in ids]
                for p in pls:
                    p.box = Box(p.box.x, y, p.box.w, heights[p.block])
                y += max(heights[p.block] for p in pls) + TIGHT_GAP
            self.moves.append({"action": "compress", "page": self.pages.index(page), "by": round(deficit, 3), "gaps": "tight"})
            return True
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
        self.moves.append({"action": "compress", "page": self.pages.index(page), "by": round(deficit, 3)})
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
            while add > 0.05 and not all(b.draws(p.box.w, cur + add) for b, p in zip(blks, pl)):
                add /= 2                      # a height at which every visual of the row still draws whole
            if add <= 0.05:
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
        self.float_back()
        self.fold()

    def float_back(self):
        """A page under the fill rule takes the secondary rows (priority 3 and up: a dates line, a note) that follow it in its section
        on later pages, when they fit in its room (e.g. the cover keeps its dates line when its value chain needs a page of its own)."""
        for i, a in enumerate(self.pages):
            if a.fill() >= tk.MIN_FILL or a.kind == "appendix":
                continue
            for j in range(i + 1, len(self.pages)):
                b = self.pages[j]
                if b.section != a.section or b.kind == "appendix":
                    break
                for ids in list(b.rows):
                    blks = [self.blocks[x] for x in ids]
                    if not all(bk.priority >= 3 for bk in blks):
                        continue
                    pls = [pl for pl in b.placements if pl.block in ids]
                    h = max(pl.box.h for pl in pls)
                    room = CONTENT.bottom - a.bottom() - (ROW_GAP if a.placements else 0.0)
                    if h > room + 1e-6:
                        continue
                    y0 = a.bottom() + (ROW_GAP if a.placements else 0.0)
                    top = min(pl.box.y for pl in pls)
                    for pl in pls:
                        a.placements.append(Placement(pl.block, Box(pl.box.x, y0 + pl.box.y - top, pl.box.w, pl.box.h), pl.part, pl.shortened))
                        b.placements.remove(pl)
                    a.rows.append(ids)
                    b.rows.remove(ids)
                    for pl in b.placements:               # the rows below it on the page it left move up
                        if pl.box.y > top + 1e-6:
                            pl.box = Box(pl.box.x, pl.box.y - h - ROW_GAP, pl.box.w, pl.box.h)
                    self.moves.append({"action": "float_back", "blocks": ids, "from": j, "to": i})
                    if a.fill() >= tk.MIN_FILL:
                        break
                if a.fill() >= tk.MIN_FILL:
                    break
        self.pages = [p for p in self.pages if p.placements or p.kind == "section"]

    def fold(self):
        """A continuation page still under the fill rule (a small block pushed past its section's page, e.g. a dates line after the cover)
        never stands alone: its blocks go back on the page before when that page can give back the height (compress), else under the
        next page's blocks when they fit there. What fits neither stays and is reported (L4)."""
        i = 1
        while i < len(self.pages):
            p = self.pages[i]
            if p.kind != "continuation" or p.fill() >= tk.MIN_FILL or not p.placements:
                i += 1
                continue
            h_p = p.bottom() - min(pl.box.y for pl in p.placements)
            for j, where in ((i - 1, "back"), (i + 1, "forward")):
                if not 0 <= j < len(self.pages) or (self.pages[j].kind == "appendix" and p.kind != "appendix"):
                    continue
                q = self.pages[j]
                room = CONTENT.bottom - q.bottom() - (ROW_GAP if q.placements else 0.0)
                if h_p > room + 1e-6 and not (where == "back" and self.compress(q, h_p - room)):
                    continue
                y0 = q.bottom() + (ROW_GAP if q.placements else 0.0)
                dy = y0 - min(pl.box.y for pl in p.placements)
                for pl in p.placements:
                    q.placements.append(Placement(pl.block, Box(pl.box.x, pl.box.y + dy, pl.box.w, pl.box.h), pl.part, pl.shortened))
                q.rows.extend(p.rows)
                q.sections.extend(s for s in p.sections if s not in q.sections)
                self.moves.append({"action": "fold", "page": i, "into": j, "blocks": [pl.block for pl in p.placements]})
                del self.pages[i]
                break
            else:
                if not self.steal(i):
                    i += 1

    def steal(self, i: int) -> bool:
        """A thin continuation page after a page that ends with a part of a split table: the last rows of that part move to the top of
        the thin page (header repeated, 5 rows or more each side) until both pages meet the fill rule."""
        p, q = self.pages[i], self.pages[i - 1]
        if q.section != p.section or not q.placements or not q.rows or len(q.rows[-1]) != 1:
            return False
        bid = q.rows[-1][0]
        b = self.blocks[bid]
        pl = next(x for x in q.placements if x.block == bid)
        if b.kind != "table" or not b.splittable or pl.part is None:
            return False
        if any(x.block == bid for x in p.placements):
            return self.even_out(q, p, pl)
        t = b.table.shortened() if pl.shortened else b.table
        a, e = pl.part
        top = min(x.box.y for x in p.placements)
        h_p = p.bottom() - top
        for k in range(tk.MIN_PART_ROWS, e - a - tk.MIN_PART_ROWS + 1):
            hq = measure_table(t.part(a, e - k), pl.box.w).height
            hp = measure_table(t.part(e - k, e), pl.box.w).height
            if hp + ROW_GAP + h_p > CONTENT.h + 1e-6:
                break
            q_fill = (q.used() - pl.box.w * (pl.box.h - hq)) / CONTENT.area
            p_fill = (p.used() + pl.box.w * hp) / CONTENT.area
            if q_fill >= tk.MIN_FILL and p_fill >= tk.MIN_FILL:
                pl.part, pl.box = (a, e - k), Box(pl.box.x, pl.box.y, pl.box.w, hq)
                dy = CONTENT.y + hp + ROW_GAP - top
                for x in p.placements:
                    x.box = Box(x.box.x, x.box.y + dy, x.box.w, x.box.h)
                p.placements.insert(0, Placement(bid, Box(pl.box.x, CONTENT.y, pl.box.w, hp), (e - k, e), pl.shortened))
                p.rows.insert(0, [bid])
                self.moves.append({"action": "steal", "block": bid, "rows": [e - k, e], "page": i})
                return True
        return False

    def even_out(self, q: PagePlan, p: PagePlan, pl: Placement) -> bool:
        """Two consecutive parts of one table, the second on a thin page: rows move from the end of the first part to the start of the
        second until both pages meet the fill rule (5 rows or more a part)."""
        nx = next(x for x in p.placements if x.block == pl.block)
        if nx.part is None or nx.part[0] != pl.part[1] or p.rows[0] != [pl.block]:
            return False
        t = self.blocks[pl.block].table
        t = t.shortened() if pl.shortened else t
        (a, e), (_e, f) = pl.part, nx.part
        for k in range(1, e - a - tk.MIN_PART_ROWS + 1):
            hq = measure_table(t.part(a, e - k), pl.box.w).height
            hp = measure_table(t.part(e - k, f), nx.box.w).height
            grow = hp - nx.box.h
            if p.bottom() + grow > CONTENT.bottom + 1e-6:
                break
            q_fill = (q.used() - pl.box.w * (pl.box.h - hq)) / CONTENT.area
            p_fill = (p.used() + nx.box.w * grow) / CONTENT.area
            if q_fill < tk.MIN_FILL:
                break
            if p_fill >= tk.MIN_FILL:
                pl.part, pl.box = (a, e - k), Box(pl.box.x, pl.box.y, pl.box.w, hq)
                for x in p.placements:
                    if x is not nx and x.box.y > nx.box.y + 1e-6:
                        x.box = Box(x.box.x, x.box.y + grow, x.box.w, x.box.h)
                nx.part, nx.box = (e - k, f), Box(nx.box.x, nx.box.y, nx.box.w, hp)
                self.moves.append({"action": "even_out", "block": pl.block, "rows": [e - k, f]})
                return True
        return False

    @staticmethod
    def even_parts(t: TableSpec, w: float) -> list[tuple[int, int, float]]:
        """A table taller than a page as parts a page each, as even in height as they can be: the fewest pages, each part filled to
        about the same height (rows wrap to different heights), none over a page, none under 5 rows; (start, end, height) each."""
        lay = measure_table(t, w)
        n_rows = len(t.rows)
        body = sum(lay.row_h)
        n0 = max(1, -(-int(lay.height * 1000) // int(CONTENT.h * 1000)))
        best = None
        for n in range(n0, n0 + 4):
            target = body / n
            parts, start = [], 0
            while start < n_rows:
                k, acc = start, 0.0
                while k < n_rows and (k - start < tk.MIN_PART_ROWS or acc + lay.row_h[k] / 2 <= target) \
                        and measure_table(t.part(start, k + 1), w).height <= CONTENT.h + 1e-6:
                    acc += lay.row_h[k]
                    k += 1
                k = max(k, start + 1)
                if 0 < n_rows - k < tk.MIN_PART_ROWS:
                    k = n_rows if measure_table(t.part(start, n_rows), w).height <= CONTENT.h + 1e-6 else max(start + 1, n_rows - tk.MIN_PART_ROWS)
                parts.append((start, k, measure_table(t.part(start, k), w).height))
                start = k
            fits = all(hh <= CONTENT.h + 1e-6 for _a, _b, hh in parts)
            worst = min(hh for _a, _b, hh in parts) / CONTENT.h
            if fits and (best is None or (worst >= tk.MIN_FILL) > (best[0] >= tk.MIN_FILL) or len(parts) < len(best[1]) and worst >= tk.MIN_FILL):
                best = (worst, parts)
            if fits and worst >= tk.MIN_FILL:
                break
        return best[1] if best else [(0, n_rows, lay.height)]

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
                for start, k, hh in self.even_parts(t, CONTENT.w):
                    page = self.new_page(sec, "appendix")
                    self.place_row(page, [b], [hh], parts=[(start, k)])
                    self.moves.append({"action": "split", "block": b.id, "page": len(self.pages) - 1, "rows": [start, k]})
                    if hh > CONTENT.h + 1e-6:
                        self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id, "why": "a part taller than a page"})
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
