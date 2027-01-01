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

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from . import measure as ms
from . import tokens as tk
from .grid import CONTENT, Box, columns
from .scene import Scene
from .table import PAD_Y, TableSpec, measure_table, table_scene
from .templates import SPAN_COLS, page_template

ROW_GAP = tk.S4
BREATHE_MIN = 0.3          # ui197 round 2: the room a page must have left before its tables and tiles grow into it (breathe)
TABLE_STYLES = ((tk.BODY, 0.16), (tk.BODY, 0.12), (tk.BODY, 0.09), (tk.BODY, 0.06), (tk.SMALL, 0.10), (tk.SMALL, 0.08))   # larger first
APPENDIX_STYLES = ((tk.SMALL, 0.09), (tk.SMALL, 0.07))     # an appendix table keeps its size, its rows a little apart
TILES_GROW = 0.6           # the most a row of tiles with lines grows by (their figures and lines larger)
TILES_GROW_PLAIN = 0.25    # and a row of tiles with figures only (a larger figure, no empty card)
DENSE_PAD = 0.02           # ui197 round 2: an appendix table's row padding when that keeps it on one page
AIR = 0.1                  # deck241: the room a page with a large picture keeps over the foot's rule
PICTURES = frozenset({"value_map", "profit_pool", "year_bubbles", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial",      # viz/bold.py
                      "parts_map", "coins_over", "ground", "tracks", "cash_flow", "towers", "day_squares", "seats", "hundred_shares", "dated_line"})      # viz/bold_account
SHORT = 0.5                # ui197 round 2: a page whose blocks need under half the content height is short (merge_short)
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
    two_up: bool = False                   # an appendix table laid out two parts to a page, side by side (design round 1)
    up: int = 2                            # how many parts side by side (two, or three narrower ones)
    own_page: bool = False                 # deck241: a table that opens the page behind its section's picture when it does not fit under it
    headline: str = ""                     # a block that may open a page of its own carries that page's action title (design round 1)
    kicker: str = ""                       # deck241: the small line over the title of the page it opens, where the section's own name is too narrow
    vkind: str = ""                        # a visual's kind (share_bars, scatter, ...), for the design gate (gates/design D3)
    spark: bool = False                    # ui197 round 2: tiles that draw a line under their figures (they may grow more: breathe)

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
    banded: bool = False                  # tel182: a part that opens inside a group repeats the group's band on top (`bands`)
    style: tuple[float, float] | None = None   # ui197 round 2: a table set larger on a page with room (its size and row padding)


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
    def __init__(self, sections: list[SectionSpec], floor: int = 0):
        self.sections = sections
        self.floor = floor              # ui197 round 2: the least number of body pages the document keeps (merge_short)
        self.pages: list[PagePlan] = []
        self.moves: list[dict] = []
        self.problems: list[dict] = []
        self.blocks: dict[str, LayoutBlock] = {}
        self.appendix: list[tuple[LayoutBlock, TableSpec | None]] = []
        self.tables: dict[str, TableSpec] = {}       # the table as moved to the appendix (shortened or a remaining part)

    def new_page(self, sec: SectionSpec, kind: str) -> PagePlan:
        # design round 1: a page is never titled "continued"; a page the section could not fit on one (a continuation) is a gate finding
        p = PagePlan(sec.id, sec.title, sec.headline if kind == "section" else "", kind, sections=[sec.id])
        self.pages.append(p)
        return p

    def place_row(self, page: PagePlan, row, hs, tables=None, parts=None, short=None):
        if page.kind == "continuation" and not page.placements and row[0].headline and not (parts and parts[0]):
            page.kind, page.headline = "section", row[0].headline       # a page of its own with its own finding, not a continuation
            page.title = row[0].kicker or page.title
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
        self.merge_short()
        self.words_alone()
        for p in self.pages:            # round 4: a body page's pictures take the room left under them (a scatter, a waterfall or a
            if p.kind != "appendix":    # scorecard sat in the top half of an otherwise empty page), up to each one's own maximum
                self.grow(p, pictures_only=True)
                self.breathe(p)
        self.leads()
        self.appendix_pages()
        self.rebalance()
        self.even_appendix()
        self.bands()
        for p in self.pages:            # ui197 round 2: an appendix page's tables take the room left (more air in each row, size kept)
            if p.kind == "appendix":
                self.breathe(p, appendix=True)
            else:
                self.lift(p)
        return Pagination(self.pages, self.moves, self.blocks, self.problems)

    # ---------- tel183: no two pages in a row lead with the same kind of picture; no thin appendix page ----------
    def _lead(self, page: PagePlan | None) -> str | None:
        """The kind of picture a section's page leads with (its first placement's, as gates/design D3 reads it), None for a table, words
        or a page that is not a section's."""
        if page is None or page.kind != "section" or not page.placements:
            return None
        return lead_kind(self.blocks.get(page.placements[0].block))

    def leads(self):
        """tel183 (live Telecom: three part pages in a row led with a bar chart): a section's page that would lead with the kind of picture
        the page before it leads with leads instead with another row of its own section that draws a picture of another kind (and not the
        next page's kind), when it has one; the rows keep their heights and the gaps between them, only their order changes. A page with
        no such row is left as it is (the design gate reports it)."""
        prev = None
        for i, p in enumerate(self.pages):
            lead = self._lead(p)
            if lead is not None and lead == prev:
                nxt = self._lead(self.pages[i + 1]) if i + 1 < len(self.pages) else None
                if self._lead_with_other(i, p, {prev, nxt}):
                    lead = self._lead(p)
            prev = lead if p.kind == "section" else None

    def _lead_with_other(self, i: int, p: PagePlan, avoid: set) -> bool:
        own = {b.id for b in self.section_of(p.section).blocks}
        geo = []
        for ids in p.rows:
            pls = [pl for pl in p.placements if pl.block in ids]
            if not pls:
                return False
            top = min(pl.box.y for pl in pls)
            geo.append((ids, pls, top, max(pl.box.bottom for pl in pls) - top))
        pick = None
        for k, (ids, pls, _t, _h) in enumerate(geo[1:], 1):
            blks = [self.blocks[x] for x in ids]
            kind = lead_kind(blks[0])
            if (kind is not None and kind not in avoid and all(x in own for x in ids) and all(b.kind in ("visual", "tiles") for b in blks)
                    and all(b.priority <= 2 for b in blks) and not any(pl.part for pl in pls)):
                pick = k
                break
        if pick is None:
            return False
        gaps = [geo[j + 1][2] - (geo[j][2] + geo[j][3]) for j in range(len(geo) - 1)]
        order = [pick] + [j for j in range(len(geo)) if j != pick]
        y = geo[0][2]
        for n, j in enumerate(order):
            ids, pls, top, h = geo[j]
            for pl in pls:
                pl.box = Box(pl.box.x, pl.box.y + y - top, pl.box.w, pl.box.h)
            y += h + (gaps[n] if n < len(gaps) else 0.0)
        p.rows = [geo[j][0] for j in order]
        p.placements = [pl for j in order for pl in geo[j][1]] + [pl for pl in p.placements if not any(pl.block in g[0] for g in geo)]
        self.moves.append({"action": "lead", "page": i, "block": geo[pick][0][0], "why": "the page before leads with the same kind of picture"})
        return True

    def rebalance(self):
        """tel183 (live Telecom: the appendix's blocks packed first fit left its second page 57% full): an appendix page of whole blocks
        under the fill rule takes a whole block from another such page that stays at or over the rule, the move that leaves the emptier of
        the two fullest, until it meets the rule or no block can move. Split tables' pages are left as they are."""
        pages = [q for q in self.pages if q.kind == "appendix" and q.section == "appendix" and q.placements
                 and all(pl.part is None for pl in q.placements) and all(len(r) == 1 for r in q.rows)]
        for thin in pages:
            while thin.fill() < tk.TARGET_FILL:
                best = None
                for q in pages:
                    if q is thin:
                        continue
                    for ids in q.rows:
                        pls = [pl for pl in q.placements if pl.block in ids]
                        top = min(pl.box.y for pl in pls)
                        h = max(pl.box.bottom for pl in pls) - top
                        area = sum(pl.box.area for pl in pls)
                        left, got = (q.used() - area) / CONTENT.area, (thin.used() + area) / CONTENT.area
                        if h > self.room(thin) + 1e-6 or left < tk.TARGET_FILL:
                            continue
                        if best is None or min(left, got) > best[0] + 1e-9:
                            best = (min(left, got), q, ids, pls, top, h)
                if best is None:
                    break
                _s, q, ids, pls, top, h = best
                below = [pl for pl in q.placements if pl not in pls and pl.box.y > top + 1e-6]
                shift = (min(pl.box.y for pl in below) - top) if below else 0.0
                for pl in below:
                    pl.box = Box(pl.box.x, pl.box.y - shift, pl.box.w, pl.box.h)
                y0 = thin.bottom() + ROW_GAP
                for pl in pls:
                    q.placements.remove(pl)
                    thin.placements.append(Placement(pl.block, Box(pl.box.x, y0 + pl.box.y - top, pl.box.w, pl.box.h), pl.part, pl.shortened))
                q.rows.remove(ids)
                thin.rows.append(ids)
                self.moves.append({"action": "rebalance", "blocks": ids, "from": self.pages.index(q), "to": self.pages.index(thin),
                                   "why": "an appendix page under the fill rule"})
        if any(q.fill() < tk.TARGET_FILL for q in pages):
            self.repack(pages)
        self.fill_parts()

    def even_appendix(self):
        """ov r1 (Gensol Engineering: the last part of the statements 59.9% of a page, the page before it 93%, and no whole block left to move): an appendix
        page still under the fill rule that opens on a later part of the table on the page before takes rows from it, as a section's pages do."""
        for q, p in zip(self.pages, self.pages[1:]):
            if q.kind == p.kind == "appendix" and p.placements and p.rows and p.fill() < tk.TARGET_FILL:
                first = next((x for x in p.placements if p.rows[0] == [x.block] and x.part is not None), None)
                before = next((x for x in q.placements if first is not None and x.block == first.block and x.part is not None and x.box.w == first.box.w), None)
                if before is not None and not self.blocks[before.block].two_up:
                    self.even_out(q, p, before)

    def fill_parts(self):
        """cfix192 (live APOLLOHOSP, BAJFINANCE, HDFCLIFE, HDFCBANK: a table taller than a page split into even parts a page each, every
        part 55-60% full, when no appendix page had room for five of its rows first): an appendix page still under the fill rule, a table's
        part on it or not, takes a whole block from another appendix page that stays at or over the rule (the move that leaves the emptier
        of the two fullest, as `rebalance`), placed under what it holds, until it meets the rule or no block can move. Parts never move;
        a two-up table's pages neither give nor take."""
        def two_up(q: PagePlan) -> bool:
            return any(self.blocks.get(pl.block) is not None and self.blocks[pl.block].two_up for pl in q.placements)
        pages = [q for q in self.pages if q.kind == "appendix" and q.section == "appendix" and q.placements and not two_up(q)]
        for thin in pages:
            while thin.fill() < tk.TARGET_FILL:
                best = None
                for q in pages:
                    if q is thin:
                        continue
                    for ids in q.rows:
                        pls = [pl for pl in q.placements if pl.block in ids]
                        if not pls or any(pl.part is not None for pl in pls):
                            continue
                        if any(i.endswith(":note") or any(f"{i}:note" in r for r in q.rows) for i in ids):
                            continue                # a table's note stays with it
                        top = min(pl.box.y for pl in pls)
                        h = max(pl.box.bottom for pl in pls) - top
                        area = sum(pl.box.area for pl in pls)
                        left, got = (q.used() - area) / CONTENT.area, (thin.used() + area) / CONTENT.area
                        if h > self.room(thin) + 1e-6 or left < tk.TARGET_FILL:
                            continue
                        if best is None or min(left, got) > best[0] + 1e-9:
                            best = (min(left, got), q, ids, pls, top, h)
                if best is None:
                    break
                _s, q, ids, pls, top, h = best
                below = [pl for pl in q.placements if pl not in pls and pl.box.y > top + 1e-6]
                shift = (min(pl.box.y for pl in below) - top) if below else 0.0
                for pl in below:
                    pl.box = Box(pl.box.x, pl.box.y - shift, pl.box.w, pl.box.h)
                y0 = thin.bottom() + ROW_GAP
                for pl in pls:
                    q.placements.remove(pl)
                    thin.placements.append(Placement(pl.block, Box(pl.box.x, y0 + pl.box.y - top, pl.box.w, pl.box.h), pl.part, pl.shortened))
                q.rows.remove(ids)
                thin.rows.append(ids)
                self.moves.append({"action": "rebalance", "blocks": ids, "from": self.pages.index(q), "to": self.pages.index(thin),
                                   "why": "an appendix page under the fill rule (a table's part on it)"})

    REPACK_ROWS = 12          # harness184: the whole blocks a repack of the appendix's pages weighs at most (its search is exhaustive)

    def repack(self, pages: list[PagePlan]):
        """harness184 (the golden Telecom deck read as production reads its descriptions: its appendix's second page 59% full, a block
        too big to move alone: 82% and 59% where 75% and 66% can be): the whole blocks of the appendix's pages of whole blocks laid out
        again on as many pages, each block's rows kept in their order, the layout whose emptiest page is fullest, when it is fuller than
        now; each page's blocks one under another from the top, as before. More than REPACK_ROWS blocks are left as they are."""
        rows = []
        for q in pages:
            for ids in q.rows:
                pls = [pl for pl in q.placements if pl.block in ids]
                top = min(pl.box.y for pl in pls)
                rows.append((ids, pls, top, max(pl.box.bottom for pl in pls) - top, sum(pl.box.area for pl in pls)))
        k = len(pages)
        if k < 2 or len(rows) > self.REPACK_ROWS:
            return
        now = min(q.fill() for q in pages)
        best: list = [now + 1e-9, None]
        load, area, who = [0.0] * k, [0.0] * k, [0] * len(rows)

        def go(i: int, opened: int):
            if i == len(rows):
                if opened == k and min(area) / CONTENT.area > best[0]:
                    best[0], best[1] = min(area) / CONTENT.area, list(who)
                return
            _ids, _pls, _top, h, a = rows[i]
            for j in range(min(opened + 1, k)):              # page j only once the pages before it hold a block (no mirror layouts)
                gap = ROW_GAP if load[j] else 0.0
                if load[j] + gap + h > CONTENT.h + 1e-6:
                    continue
                load[j] += gap + h
                area[j] += a
                who[i] = j
                go(i + 1, max(opened, j + 1))
                load[j] -= gap + h
                area[j] -= a
        go(0, 0)
        if best[1] is None:
            return
        for q in pages:
            q.placements = [pl for pl in q.placements if not any(pl in r[1] for r in rows)]
            q.rows = []
        for (ids, pls, top, h, _a), j in zip(rows, best[1]):
            q = pages[j]
            y = q.bottom() + ROW_GAP if q.placements else CONTENT.y
            for pl in pls:
                q.placements.append(Placement(pl.block, Box(pl.box.x, y + pl.box.y - top, pl.box.w, pl.box.h), pl.part, pl.shortened))
            q.rows.append(ids)
        self.moves.append({"action": "repack", "pages": sorted({self.pages.index(q) for q in pages}), "fill": round(best[0], 3),
                           "why": "an appendix page under the fill rule no single block's move could fill"})

    # ---------- tel182: a group's band row stays with its group ----------
    def _table_of(self, page: PagePlan, pl: Placement) -> TableSpec:
        """The table a placement draws its part from, as compose draws it."""
        b = self.blocks[pl.block]
        if page.kind == "appendix" and b.id in self.tables:
            return self.tables[b.id]
        return b.table.shortened() if pl.shortened else b.table

    @staticmethod
    def _resize(page: PagePlan, pl: Placement, h: float, apply: bool) -> bool:
        """Whether a placement can take height `h` on its page, the blocks under it (in its columns) moved down by the change; with
        `apply`, it does."""
        grow = h - pl.box.h
        under = [x for x in page.placements if x is not pl and x.box.y > pl.box.y + 1e-6
                 and x.box.x < pl.box.x + pl.box.w - 1e-6 and pl.box.x < x.box.x + x.box.w - 1e-6]
        if pl.box.y + h > CONTENT.bottom + 1e-6 or any(x.box.y + x.box.h + grow > CONTENT.bottom + 1e-6 for x in under):
            return False
        if apply:
            for x in under:
                x.box = Box(x.box.x, x.box.y + grow, x.box.w, x.box.h)
            pl.box = Box(pl.box.x, pl.box.y, pl.box.w, h)
        return True

    def bands(self):
        """tel182: a banded table split across pages keeps each group's band row with its group (the band is a group's name across the
        table: the Telecom deck's company list ended a page on the band "Tower infrastructure", its companies on the next page under no
        name). Every cut is chosen so (a band row opens the next part: the split, even_parts, steal, even_out, as two_up_parts); this
        pass, for every split table but a two-up one (with_band draws its parts already), is the last word:
        1. a part never ends on a band row: the band moves to the top of the next part, when the next part's page has room for it;
        2. a part that opens inside a group repeats the group's band on top (with_band), when its page has room for it.
        Each move is recorded; where a page has no room, the part stays as it was."""
        parts: dict[str, list[tuple[PagePlan, Placement]]] = {}
        for page in self.pages:
            for pl in page.placements:
                b = self.blocks.get(pl.block)
                if b is not None and b.kind == "table" and not b.two_up and pl.part is not None:
                    parts.setdefault(pl.block, []).append((page, pl))
        for bid, got in parts.items():
            got.sort(key=lambda x: x[1].part[0])
            for (pq, q), (pp, nx) in zip(got, got[1:]):
                t = self._table_of(pq, q)
                (a, e), (e2, f) = q.part, nx.part
                if e != e2 or not t.bands or not t.band(e - 1) or e - 1 <= a:
                    continue
                hp = measure_table(self._table_of(pp, nx).part(e - 1, f), nx.box.w).height
                if self._resize(pp, nx, hp, apply=True):
                    q.part, nx.part = (a, e - 1), (e - 1, f)
                    q.box = Box(q.box.x, q.box.y, q.box.w, measure_table(t.part(a, e - 1), q.box.w).height)
                    self.moves.append({"action": "band", "block": bid, "rows": [e - 1, f], "page": self.pages.index(pp),
                                       "why": "a band row never ends a part"})
            for page, pl in got:
                t = self._table_of(page, pl)
                a, f = pl.part
                if not a or not t.bands or t.band(a) or not any(t.band(i) for i in range(a)):
                    continue
                h = measure_table(with_band(t, a, f), pl.box.w).height
                if self._resize(page, pl, h, apply=True):
                    pl.banded = True
                    self.moves.append({"action": "band", "block": bid, "rows": [a, f], "page": self.pages.index(page),
                                       "why": "the group's band repeated over a part that opens inside it"})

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
            if len(row) > 1 and max(needs) > CONTENT.h + 1e-6:
                # ui197 (IN Capital markets: the margins bars beside the economics table needed 6.20 in of a 5.28 in page): blocks set
                # side by side that need more than a page so are stacked, each across the page
                queue[0:0] = [([b], dict(st)) for b in row]
                self.moves.append({"action": "stack", "blocks": [b.id for b in row], "why": "side by side they need more than a page"})
                continue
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
            # shorten names with the short-label dictionary first (step 3 below, taken early: a shortened table may fit here)
            if len(row) == 1 and blk.kind == "table" and tables[0].short and not st.get("short"):
                t2 = tables[0].shortened()
                if measure_table(t2, ws[0]).height < measure_table(tables[0], ws[0]).height - 1e-6:
                    self.moves.append({"action": "shorten", "block": blk.id})
                    queue.insert(0, (row, {**st, "table": t2, "short": True}))
                    continue
            # design round 1 (no "continued" pages): a table, or a secondary block (priority 3), that does not fit what is left of a page
            # holding the section's picture goes to the appendix whole, never on to a page of its own; a line of priority 4 or more (a dates
            # line) still folds onto a page near it
            if page.placements and all((b.kind == "table" or b.priority == 3) and b.appendix_ok and not b.own_page for b in row) and not st.get("part"):
                for b, t in zip(row, tables):
                    self.appendix.append((b, t))
                    self.moves.append({"action": "appendix", "block": b.id, "why": f"needs {max(needs):.2f} in, the page has {room:.2f}"})
                    # a table's note goes with it
                    if queue and len(queue[0][0]) == 1 and queue[0][0][0].id == f"{b.id}:note":
                        nb = queue.pop(0)[0][0]
                        self.appendix.append((nb, None))
                        self.moves.append({"action": "appendix", "block": nb.id, "why": f"the note of {b.id}"})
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
                target = tk.TARGET_FILL * CONTENT.h + 0.01
                while (k - 1 >= tk.MIN_PART_ROWS and lay.height_of(k, len(t.rows)) < target
                       and lay.height_of(k - 1, len(t.rows)) <= CONTENT.h
                       and (page.used() + ws[0] * lay.height_of(0, k - 1)) / CONTENT.area >= tk.TARGET_FILL):
                    k -= 1
                if 0 < k < len(t.rows) and t.band(k - 1):
                    k -= 1                  # tel182: a band row opens the next part, never ends this one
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
                    if queue and len(queue[0][0]) == 1 and queue[0][0][0].id == f"{b.id}:note":          # a table's note goes with it, here too
                        self.appendix.append((queue.pop(0)[0][0], None))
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
            if all(b.kind in ("table", "text") for b in blks) or not pl or any(p.part for p in pl):
                spare.append(0.0)
                continue
            # a visual beside a table (a part's page, design round 1): the row gives back down to the taller of what each needs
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

    def grow(self, page: PagePlan, pictures_only: bool = False):
        """Let a page's visuals grow toward their maximum height (rows below shift down), while the page has room (`pictures_only`: not
        a row of tiles, whose figures only spread apart)."""
        rows = page.rows
        spare = CONTENT.bottom - page.bottom()
        for ids in rows:
            if spare <= 0.01:
                break
            pl = [p for p in page.placements if p.block in ids]
            blks = [self.blocks[i] for i in ids]
            if all(b.kind in ("table", "text") for b in blks) or any(p.part for p in pl) or (pictures_only and any(b.kind == "tiles" for b in blks)):
                continue      # tiles grow only on a page under the fill rule (their figures then set larger: viz/tiles)
            # a visual beside a table grows with the row (design round 1); the table keeps its rows at the top of its box
            blks_v = [(b, p) for b, p in zip(blks, pl) if b.kind not in ("table", "text")]
            cur = pl[0].box.h
            most = min(b.most(p.box.w) for b, p in blks_v)
            add = min(spare, max(0.0, most - cur))
            while add > 0.05 and not all(b.draws(p.box.w, cur + add) for b, p in blks_v):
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
            if p.fill() < tk.TARGET_FILL:
                self.grow(p)
        i = 0
        while i < len(self.pages) - 1:
            a, b = self.pages[i], self.pages[i + 1]
            same = b.kind == "continuation" and b.section == a.section
            both = self.section_of(a.section).mergeable and self.section_of(b.section).mergeable and b.kind == "section"
            if (a.fill() < tk.TARGET_FILL or b.fill() < tk.TARGET_FILL) and (same or both):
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

    # ---------- ui197 round 2: two short pages share one ----------
    def _row_needs(self, page: PagePlan) -> list[float]:
        """Each row's height at what its blocks need (a table's part at its rows' height, a visual at its least height)."""
        out = []
        for ids in page.rows:
            hs = []
            for pl in page.placements:
                if pl.block not in ids:
                    continue
                b = self.blocks[pl.block]
                if b.kind == "table":
                    t = self._table_of(page, pl)
                    hs.append(pl.box.h if pl.part else measure_table(t, pl.box.w).height)
                elif pl.part:
                    hs.append(pl.box.h)
                else:
                    hs.append(min(pl.box.h, b.need(pl.box.w)))
            out.append(max(hs) if hs else 0.0)
        return out

    def _need_h(self, page: PagePlan) -> float:
        rn = self._row_needs(page)
        return sum(rn) + ROW_GAP * max(0, len(rn) - 1)

    def _restack(self, page: PagePlan, y: float, heights: list[float]) -> float:
        """The page's rows one under another from `y`, each at the height given (its blocks keep their columns); the bottom."""
        for ids, h in zip(page.rows, heights):
            pls = [pl for pl in page.placements if pl.block in ids]
            top = min((pl.box.y for pl in pls), default=y)
            for pl in pls:
                pl.box = Box(pl.box.x, y + (pl.box.y - top), pl.box.w, min(pl.box.h, h) if pl.part else h)
            y += h + ROW_GAP
        return y - ROW_GAP

    def merge_short(self):
        """ui197 round 2 (the owner: "the space is not properly used and filled"): a page whose blocks need under half the content
        height shares a page with its neighbour (the one after it) when both fit on one at what they need: the first page's rows at their
        needed heights, the second's under them; the merged page keeps the first page's title and finding, and every section it holds.
        Never the first page (the cover's), never an appendix page, and never below the document's least number of body pages
        (`self.floor`)."""
        if self.floor <= 0:
            return
        i = 1
        while i < len(self.pages) - 1:
            a, b = self.pages[i], self.pages[i + 1]
            body = sum(1 for p in self.pages if p.kind != "appendix")
            if a.kind == "appendix" or b.kind == "appendix" or body - 1 < self.floor:
                i += 1
                continue
            ha, hb = self._need_h(a), self._need_h(b)
            after = self.pages[i + 2] if i + 2 < len(self.pages) else None
            before = self.pages[i - 1]
            lead_a = lead_kind(self.blocks.get(a.placements[0].block)) if a.placements else None
            lead_b = lead_kind(self.blocks.get(b.placements[0].block)) if b.placements else None
            if (min(ha, hb) > SHORT * CONTENT.h or ha + ROW_GAP + hb > CONTENT.h + 1e-6
                    or any(getattr(self.blocks.get(pl.block), "vkind", "") in ("seasonality", "year_dial") for pl in a.placements + b.placements)
                    or (len({*a.sections, *b.sections}) > 1 and any(s.startswith("profile:") for s in a.sections + b.sections))):
                # the seasons stand on a page of their own (D20), and so does a company of a theme's deck, whose blocks ("Its figures", "Five years") only its
                # page's title names (ov r1: IndiGo's figures, with no name to them, stood under "Revenue at GMR Airports")
                i += 1
                continue
            # never two pages in a row led alike (D3): the second page's rows go first when only that order keeps it
            first, second = a, b
            if lead_a is not None and lead_a == self._lead(after):
                if lead_b is None or lead_b == self._lead(before) or lead_b == self._lead(after) or b.kind != "section":
                    i += 1
                    continue
                first, second = b, a
            bottom = self._restack(first, CONTENT.y, self._row_needs(first))
            self._restack(second, bottom + ROW_GAP, self._row_needs(second))
            if first is b:
                a.rows = b.rows + a.rows
                a.placements = b.placements + a.placements
                a.title, a.headline, a.section = b.title, b.headline or a.headline, b.section
                a.sections = b.sections + [s for s in a.sections if s not in b.sections]
                a.kind = "section"
                self.moves.append({"action": "merge_short", "pages": [i, i + 1], "why": "two short pages share one", "order": "swapped"})
                del self.pages[i + 1]
                self.grow(a)
                continue
            a.placements.extend(b.placements)
            a.rows.extend(b.rows)
            a.sections.extend(s for s in b.sections if s not in a.sections)
            if not a.headline and b.headline:
                a.headline = b.headline
            self.moves.append({"action": "merge_short", "pages": [i, i + 1], "why": "two short pages share one"})
            del self.pages[i + 1]
            self.grow(a)

    def words_alone(self):
        """ov r1 (Vodafone Idea's page 10: "Peers and valuation" over two lines of notes and nothing else): a page a section ran onto that holds a few
        lines of words and no picture or table is no page: its lines go to the appendix, each beside its page's name (appendix_one_of_each)."""
        for p in [p for p in self.pages if p.kind == "continuation" and p.placements]:
            blks = [self.blocks[pl.block] for pl in p.placements]
            if (any(b.kind != "text" or b.headline or not b.appendix_ok for b in blks) or any(pl.part for pl in p.placements) or self._need_h(p) > SHORT * CONTENT.h):
                continue
            self.appendix += [(b, None) for b in blks]
            self.pages.remove(p)
            self.moves.append({"action": "appendix", "blocks": [b.id for b in blks], "why": "lines of words alone are no page"})

    def lower(self, page: PagePlan, by: float) -> bool:
        """deck241: a page's large picture made `by` shorter, where it still draws whole (a dial fills its page: a line of notes from the page
        before stands under it, as it did under the seasons' columns)."""
        pl = next((p for p in page.placements if self.blocks[p.block].vkind in PICTURES), None)
        if pl is None or not self.blocks[pl.block].draws(pl.box.w, pl.box.h - by):
            return False
        return self._resize(page, pl, pl.box.h - by, apply=True)

    def lift(self, page: PagePlan):
        """deck241: a large picture a little shorter where its page is full to the foot's rule, so nothing stands on it."""
        less = AIR - (CONTENT.bottom - page.bottom())
        if less <= 0.01 or self.lower(page, less) or not any(self.blocks[p.block].vkind in PICTURES for p in page.placements):
            return
        up = min(ROW_GAP - TIGHT_GAP, less / max(1, len(page.rows) - 1))          # it is as short as it draws: the rows stand a little closer
        for i, ids in enumerate(page.rows[1:], 1):
            for pl in page.placements:
                if pl.block in ids:
                    pl.box = Box(pl.box.x, pl.box.y - i * up, pl.box.w, pl.box.h)

    def breathe(self, page: PagePlan, appendix: bool = False):
        """ui197 round 2 ("the space is not properly used and filled"): a body page with room left under its blocks sets its tables
        larger (12 pt, more air in each row) and lets its tiles grow (their figures larger), the rows below moving down, while the room
        lasts; text is never set under its own size and nothing goes past the page."""
        spare = CONTENT.bottom - page.bottom()
        if spare < BREATHE_MIN:
            return
        paired: set[str] = set()
        for pl in sorted(page.placements, key=lambda x: x.box.y):
            b = self.blocks[pl.block]
            if b.kind != "table" or b.two_up or (pl.part and not appendix) or pl.banded or pl.block in paired:
                continue
            t = self._table_of(page, pl)
            twins = [x for x in page.placements if abs(x.box.y - pl.box.y) < 1e-6 and self.blocks[x.block].kind == "table"
                     and self.blocks[x.block].table.head == b.table.head]
            if len(twins) > 1:
                paired |= {x.block for x in twins}
                spare -= self._grow_twins(page, twins, spare, APPENDIX_STYLES if appendix else TABLE_STYLES)
                continue
            if pl.part:
                t = t.part(*pl.part)
            for size, pad in (APPENDIX_STYLES if appendix else TABLE_STYLES):
                if size < t.size or pad < t.pad_y:
                    continue
                h2 = measure_table(replace(t, size=size, pad_y=pad), pl.box.w).height
                if h2 > pl.box.h + 1e-6 and h2 - pl.box.h <= spare + 1e-6 and self._resize(page, pl, h2, apply=False):
                    spare -= h2 - pl.box.h
                    self._resize(page, pl, h2, apply=True)
                    pl.style = (size, pad)
                    break
        for ids in page.rows:
            blks = [self.blocks[i] for i in ids]
            if appendix or spare < BREATHE_MIN or not all(bk.kind == "tiles" for bk in blks):
                continue
            pls = [pl for pl in page.placements if pl.block in ids]
            if any(pl.part for pl in pls):
                continue
            add = min(spare, TILES_GROW if any(bk.spark for bk in blks) else TILES_GROW_PLAIN)
            if all(self._resize(page, pl, pl.box.h + add, apply=False) for pl in pls):
                for pl in pls:
                    self._resize(page, pl, pl.box.h + add, apply=True)
                spare -= add

    def _grow_twins(self, page: PagePlan, twins: list[Placement], spare: float, styles) -> float:
        """rel247: one long table laid as two side by side (the same columns) grows as one: the same size and air in both, or neither (one
        half stood at 12 pt beside the other at 11). The height it took."""
        if any(x.part or x.banded for x in twins):
            return 0.0
        ts = [self._table_of(page, x) for x in twins]
        was, y = max(x.box.h for x in twins), twins[0].box.y
        for size, pad in styles:
            if any(size < t.size or pad < t.pad_y for t in ts):
                continue
            hs = [measure_table(replace(t, size=size, pad_y=pad), x.box.w).height for t, x in zip(ts, twins)]
            grow = max(hs) - was
            if 1e-6 < grow <= spare + 1e-6:
                for x in page.placements:
                    if x.box.y > y + 1e-6:
                        x.box = Box(x.box.x, x.box.y + grow, x.box.w, x.box.h)
                for x, h in zip(twins, hs):
                    x.box, x.style = Box(x.box.x, x.box.y, x.box.w, h), (size, pad)
                return grow
        return 0.0

    def float_back(self):
        """A page under the fill rule takes the secondary rows (priority 3 and up: a dates line, a note) that follow it in its section
        on later pages, when they fit in its room (e.g. the cover keeps its dates line when its value chain needs a page of its own)."""
        for i, a in enumerate(self.pages):
            if a.fill() >= tk.TARGET_FILL or a.kind == "appendix":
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
                    if a.fill() >= tk.TARGET_FILL:
                        break
                if a.fill() >= tk.TARGET_FILL:
                    break
        self.pages = [p for p in self.pages if p.placements or p.kind == "section"]

    def fold(self):
        """A continuation page still under the fill rule (a small block pushed past its section's page, e.g. a dates line after the cover)
        never stands alone: its blocks go back on the page before when that page can give back the height (compress), else under the
        next page's blocks when they fit there. What fits neither stays and is reported (L4)."""
        i = 1
        while i < len(self.pages):
            p = self.pages[i]
            if p.kind != "continuation" or p.fill() >= tk.TARGET_FILL or not p.placements:
                i += 1
                continue
            h_p = p.bottom() - min(pl.box.y for pl in p.placements)
            for j, where in ((i - 1, "back"), (i + 1, "forward")):
                if not 0 <= j < len(self.pages) or (self.pages[j].kind == "appendix" and p.kind != "appendix"):
                    continue
                q = self.pages[j]
                blks = [self.blocks[pl.block] for pl in p.placements]
                if where == "forward" and self.appendix and q.section.split("_")[0] != p.section.split("_")[0] and all(b.kind == "text" and not b.headline and b.appendix_ok and b.priority < 4 for b in blks) and not any(pl.part for pl in p.placements):
                    # ov r1 (Maruti Suzuki: "Not found in the documents read so far: Electric share of units, ..." under its sales and profit): a line about one page
                    # is no line of the next: it goes to the appendix beside its own page's name (a page of the same part, "numbers" and "numbers_seasons", still takes it; and a document of no appendix, the guide, gets none for a line)
                    self.appendix += [(b, None) for b in blks]
                    self.moves.append({"action": "appendix", "blocks": [b.id for b in blks], "why": "a page's own lines never stand under another's title"})
                    del self.pages[i]
                    break
                room = CONTENT.bottom - q.bottom() - (ROW_GAP if q.placements else 0.0)
                if h_p > room + 1e-6 and not (self.compress(q, h_p - room) if where == "back" else self.lower(q, h_p - room)):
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
            if t.band(e - k - 1):
                continue                    # tel182: a band row never ends a part
            q_fill = (q.used() - pl.box.w * (pl.box.h - hq)) / CONTENT.area
            p_fill = (p.used() + pl.box.w * hp) / CONTENT.area
            if q_fill >= tk.TARGET_FILL and p_fill >= tk.TARGET_FILL:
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
            if t.band(e - k - 1):
                continue                    # tel182: a band row never ends a part
            q_fill = (q.used() - pl.box.w * (pl.box.h - hq)) / CONTENT.area
            p_fill = (p.used() + nx.box.w * grow) / CONTENT.area
            if q_fill < tk.TARGET_FILL:
                break
            if p_fill >= tk.TARGET_FILL:
                up = pl.box.h - hq
                pl.part, pl.box = (a, e - k), Box(pl.box.x, pl.box.y, pl.box.w, hq)
                for x in q.placements:          # (what stands under the first part moves up with its end)
                    if x is not pl and x.box.y > pl.box.y + 1e-6:
                        x.box = Box(x.box.x, x.box.y - up, x.box.w, x.box.h)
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

        def tall(a: int, e: int) -> float:
            return measure_table(t.part(a, e), w).height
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
                if k < n_rows and k - 1 > start and t.band(k - 1):
                    k -= 1                  # tel182: a band row opens the next part, never ends this one
                # (ov r1, Biotech's notes: four tall rows that fill a page are no thin part; a fifth row taken for them left a group's name alone at a page's end)
                if 0 < n_rows - k < tk.MIN_PART_ROWS and tall(k, n_rows) < tk.TARGET_FILL * CONTENT.h:
                    if tall(start, n_rows) <= CONTENT.h + 1e-6:
                        k = n_rows
                    else:            # the rows left over, five or more of them, else (a few tall rows) as even as they come; never cut after a group's name
                        cuts = [c for c in range(start + 1, k + 1) if not t.band(c - 1) and tall(c, n_rows) <= CONTENT.h + 1e-6]
                        five = [c for c in cuts if c - start >= tk.MIN_PART_ROWS and n_rows - c >= tk.MIN_PART_ROWS]
                        k = max(five) if five else min(cuts, key=lambda c: abs(tall(start, c) - tall(c, n_rows)), default=k)
                parts.append((start, k, measure_table(t.part(start, k), w).height))
                start = k
            fits = all(hh <= CONTENT.h + 1e-6 for _a, _b, hh in parts)
            worst = min(hh for _a, _b, hh in parts) / CONTENT.h
            if fits and (best is None or (worst >= tk.TARGET_FILL) > (best[0] >= tk.TARGET_FILL) or len(parts) < len(best[1]) and worst >= tk.TARGET_FILL):
                best = (worst, parts)
            if fits and worst >= tk.TARGET_FILL:
                break
        return best[1] if best else [(0, n_rows, lay.height)]

    def section_of(self, sid: str) -> SectionSpec:
        return next(s for s in self.sections if s.id == sid)

    def appendix_one_of_each(self):
        """What the pages had no room for, each kind of it once (the owner, December 2026: three slides of tiny tables of two rows each, every one with the
        same four headings, and lines of words with no page to say what they are about): the "Figures to read with care" tables are one table, a figure said once and none the
        companies' notes already say; the lines of words are one table, each beside the name of the page it is about."""
        marks = [(b, t) for b, t in self.appendix if b.kind == "table" and t is not None and b.id.startswith("marks:")]
        words = [b for b, _t in self.appendix if b.kind == "text" and not b.id.endswith(":note")]
        out = [x for x in self.appendix if not any(x[0] is b for b, _t in marks) and not any(x[0] is b for b in words)]
        if marks:
            said = {r[0] for b, t in out if b.id == "notes" and t is not None for r in t.rows}
            first, t0 = max(marks, key=lambda bt: len(bt[1].head))        # (a column with nothing in it was left out of a table: each cell goes under its own heading)
            rows, tags, seen = [], [], set()
            for _b, t in marks:
                at = [t.head.index(h) if h in t.head else None for h in t0.head]
                for i, r in enumerate(t.rows):
                    row = [r[k] if k is not None else "" for k in at]
                    if tuple(row) in seen or f"{row[0]}, {row[1]}" in said:
                        continue
                    seen.add(tuple(row))
                    rows.append(row)
                    tags.append([t.tag(i, k) if k is not None else "" for k in at])
            if rows:
                one = replace(t0, rows=rows, tags=tags, bands=None, short={k: v for _b, t in marks for k, v in t.short.items()})
                self.blocks[first.id] = replace(first, table=one)
                out.append((self.blocks[first.id], one))
            if len(marks) > 1 or not rows:
                self.moves.append({"action": "merge", "blocks": [b.id for b, _t in marks], "why": "one table of the figures to read with care"})
        if words:
            page_of = {b.id: s.title for s in self.sections for b in s.blocks}
            rows = [[page_of.get(b.id, ""), re.sub(r"^What the figures show: (\w)", lambda m: m.group(1).upper(), " ".join(p for p in b.paras if p))] for b in words]
            one = TableSpec(["Page", "More about it"], rows, [False, False])
            # (a name of its own: under its first line's, Real estate's page of "More about the pages before" was read as a page of the measures' own)
            blk = LayoutBlock(f"{words[0].id}_lines", kind="table", priority=3, table=one, title="More about the pages before")
            self.blocks[blk.id] = blk
            out.append((blk, one))
            self.moves.append({"action": "merge", "blocks": [b.id for b in words], "why": "the lines the pages had no room for, each beside its page's name"})
        self.appendix = out

    def appendix_pages(self):
        """Blocks moved to the appendix: tables and notes one after another on a page while they fit (design round 1: a page each left
        most appendix pages half empty); a table taller than a page in parts a page each, as even as they can be, header repeated; a
        two-up table (the companies) in even parts two to a page, side by side."""
        self.appendix_one_of_each()
        if not self.appendix:
            return
        sec = SectionSpec("appendix", "Appendix", "")
        self.sections.append(sec)
        page = None
        # the two-up tables first; the others tallest first onto the first page with room, under a two-up table's halves too (first fit
        # decreasing: fewer, fuller pages)
        def tall(bt):
            b, t = bt
            return b.kind == "table" and t is not None and b.splittable and not b.two_up and b.need(CONTENT.w, t) > CONTENT.h + 1e-6
        # the two-up tables, then the blocks that fit a page (tallest first, first fit), then the tables taller than a page, which start
        # in the room the others left (design round 1: a short block left over at the end sat on a page of its own)
        order = sorted(self.appendix, key=lambda bt: (0 if bt[0].two_up else 2 if tall(bt) else 1, -bt[0].need(CONTENT.w, bt[1])))
        late = []           # design round 2: a multi-column list that takes less than a page goes under another appendix page's tables
        for b, t in order:
            if (b.kind == "table" and t is not None and not b.two_up and b.need(CONTENT.w, t) > CONTENT.h + 1e-6
                    and measure_table(replace(t, pad_y=DENSE_PAD), CONTENT.w).height <= CONTENT.h + 1e-6):
                # ui197 round 2: a table that runs onto a second page by a few rows is set closer (its size kept) and takes one page,
                # never a page and a thin part
                t = replace(t, pad_y=DENSE_PAD)
                self.moves.append({"action": "dense", "block": b.id, "why": "one page set closer, not a page and a part"})
            if t is not None:
                self.tables[b.id] = t
            if b.two_up and b.kind == "table" and t is not None and len(t.rows) >= 2 * tk.MIN_PART_ROWS:
                up = max(2, min(3, b.up))
                span = 12 // up
                parts = self.two_up_parts(t, columns(0, span).w, up)
                pages = -(-len(parts) // up)
                if pages == 1 and b.up >= 3 and max(hh for _a, _e, hh in parts) < CONTENT.h * tk.TARGET_FILL:
                    late.append((b, parts, up, span))
                    continue
                for k in range(0, len(parts), up):
                    page = self.new_page(SectionSpec("appendix", "Appendix", f"{b.title} ({k // up + 1} of {pages})" if pages > 1 else b.title),
                                         "appendix")
                    page.headline = f"{b.title} ({k // up + 1} of {pages})" if pages > 1 else b.title
                    for j, (start, end, hh) in enumerate(parts[k:k + up]):
                        c = columns(span * j, span)
                        page.placements.append(Placement(b.id, Box(c.x, CONTENT.y, c.w, min(hh, CONTENT.h)), (start, end)))
                        self.moves.append({"action": "split", "block": b.id, "page": len(self.pages) - 1, "rows": [start, end]})
                    page.rows.append([b.id])
                page = None
                continue
            need = b.need(CONTENT.w, t)
            if need > CONTENT.h + 1e-6 and b.kind == "table" and t is not None and b.splittable:
                # a table taller than a page: its first rows in the room left on the appendix page with the most room (5 rows or more),
                # then a part a page, each part as many rows as fit (header repeated), never under 5, as even as they can be
                lay = measure_table(t, CONTENT.w)
                hosts = sorted((q for q in self.pages if q.kind == "appendix" and q.section == "appendix" and q.placements
                                and not any(pl.part and self.blocks.get(pl.block) is not None and self.blocks[pl.block].two_up
                                            for pl in q.placements)), key=lambda q: -self.room(q))
                off = 0
                if hosts:
                    q = hosts[0]
                    room = self.room(q)
                    k = 0
                    while k < len(t.rows) and lay.height_of(0, k + 1) <= room + 1e-6:
                        k += 1
                    k = min(k, len(t.rows) - tk.MIN_PART_ROWS)
                    # flow fewer rows when that leaves the rest as fuller pages (the last page never thin)
                    def worst(k_):
                        parts_ = self.even_parts(t.part(k_, len(t.rows)), CONTENT.w)
                        return min(h for _a, _e, h in parts_) / CONTENT.h, len(parts_)
                    best_k, best = k, worst(k) if k >= tk.MIN_PART_ROWS else (0.0, 99)
                    kk = k - 1
                    while best[0] < tk.TARGET_FILL and kk >= tk.MIN_PART_ROWS:
                        w_ = worst(kk)
                        if w_[0] > best[0] and w_[1] <= best[1]:
                            best_k, best = kk, w_
                        kk -= 1
                    k = best_k
                    # design round 2: the part is drawn as a table of its own (its columns from its own rows), so it is measured so too
                    while k >= tk.MIN_PART_ROWS and measure_table(t.part(0, k), CONTENT.w).height > room + 1e-6:
                        k -= 1
                    if 0 < k < len(t.rows) and t.band(k - 1):
                        k -= 1              # tel182: a band row opens the next part, never ends this one
                    if k >= tk.MIN_PART_ROWS:
                        self.place_row(q, [b], [measure_table(t.part(0, k), CONTENT.w).height], parts=[(0, k)])
                        self.moves.append({"action": "split", "block": b.id, "page": self.pages.index(q), "rows": [0, k]})
                        off = k
                rest = t.part(off, len(t.rows)) if off else t
                for start, k, hh in [(a + off, e + off, h) for a, e, h in self.even_parts(rest, CONTENT.w)]:
                    page = self.new_page(sec, "appendix")
                    self.place_row(page, [b], [hh], parts=[(start, k)])
                    self.moves.append({"action": "split", "block": b.id, "page": len(self.pages) - 1, "rows": [start, k]})
                    if hh > CONTENT.h + 1e-6:
                        self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id, "why": "a part taller than a page"})
                page = None
                continue
            fits = [q for q in self.pages if q.kind == "appendix" and q.section == "appendix" and need <= self.room(q) + 1e-6]
            page = fits[0] if fits else self.new_page(sec, "appendix")     # the first appendix page with room (first fit)
            self.place_row(page, [b], [min(need, CONTENT.h)])
            if need > CONTENT.h + 1e-6:
                self.problems.append({"code": "L1", "page": len(self.pages) - 1, "block": b.id, "why": "taller than a page"})
        for b, parts, up, span in late:
            hh = max(h for _a, _e, h in parts)
            hosts = [q for q in self.pages if q.kind == "appendix" and q.section == "appendix" and q.placements and hh <= self.room(q) + 1e-6
                     and not any(pl.part and self.blocks.get(pl.block) is not None and self.blocks[pl.block].two_up for pl in q.placements)]
            q = min(hosts, key=self.room) if hosts else None          # the fullest page it still fits under
            if q is None:
                q = self.new_page(SectionSpec("appendix", "Appendix", b.title), "appendix")
                q.headline = b.title
            y = q.bottom() + (ROW_GAP if q.placements else 0.0)
            for j, (start, end, h) in enumerate(parts):
                c = columns(span * j, span)
                q.placements.append(Placement(b.id, Box(c.x, y, c.w, min(h, CONTENT.h)), (start, end)))
                self.moves.append({"action": "split", "block": b.id, "page": self.pages.index(q), "rows": [start, end]})
            q.rows.append([b.id])

    @staticmethod
    def two_up_parts(t: TableSpec, w: float, up: int = 2) -> list[tuple[int, int, float]]:
        """A table in an even number of parts (two to a page), each under a page's height, the rows shared out so the parts are as tall
        as each other; a band row opens a part, never closes one; no part under 5 rows."""
        lay = measure_table(t, w)
        n_rows = len(t.rows)
        body = sum(lay.row_h)
        band_h = max([h for i, h in enumerate(lay.row_h) if t.band(i)] or [0.0])
        room = CONTENT.h - lay.head_h - band_h          # a part that opens inside a group repeats the group's band
        n = max(1, -(-int(body * 1000) // int(room * 1000)))
        n += (-n) % up if n > 1 else 0
        while True:
            target = body / n
            parts, start, acc_all = [], 0, 0.0
            for p in range(n):
                goal = target * (p + 1)
                k, acc = start, acc_all
                while k < n_rows and (p == n - 1 or acc + lay.row_h[k] / 2 <= goal or k - start < tk.MIN_PART_ROWS):
                    acc += lay.row_h[k]
                    k += 1
                if p < n - 1 and k < n_rows and t.band(k - 1) and k - 1 > start:
                    k -= 1                      # a band starts the next part, never ends this one
                    acc -= lay.row_h[k]
                parts.append((start, k, lay.height_of(start, k) + (band_h if start and not t.band(start) else 0.0)))
                start, acc_all = k, acc
                if start >= n_rows:
                    break
            if all(h <= CONTENT.h + 1e-6 for _a, _b, h in parts) or n > 400:
                return [p for p in parts if p[1] > p[0]]
            n += up


BAR_KINDS = frozenset({"share_bars", "layer_bars"})      # one family to the eye: "no two plain bar charts in a row" (gates/design D3)


def lead_kind(b: LayoutBlock | None) -> str | None:
    """What kind of picture a layout block draws, as the design gate's D3 reads a page's lead (its visual's name; the bar charts as one
    kind); None for a table or words."""
    if b is None or b.kind not in ("visual", "tiles"):
        return None
    k = getattr(b, "vkind", "") or b.kind
    return "bar chart" if k in BAR_KINDS else k.replace("_", " ")


def paginate(sections: list[SectionSpec], floor: int = 0) -> Pagination:
    """`floor`: the document's least number of body pages; with it, two short pages share one while the body keeps at least that many
    (ui197 round 2). Without it (0), no page is merged that way, as before."""
    p = _Paginator(list(sections), floor)
    out = p.run()
    out.tables = p.tables
    return out


# ---------- pages as scenes ----------

KICKER_Y = 0.32           # the deck's subject and the section's name, small capitals, over the page's action title
TITLE_Y = KICKER_Y + 0.26
SOURCE = "Source: the companies' filed figures and exchange closes; StratLab analysis. Not investment advice."
MARK_H = 0.44              # ui197: the StratLab mark at the top right of every page, as the v1 decks drew it
MARK_ROOM = 0.4            # the width the kicker and the title leave it (the mark is 0.18 in wide)
NOT_ADVICE = "Not investment advice."


def title_size(text: str, w: float = tk.CONTENT_W - MARK_ROOM, lines: int = 2) -> float:
    """The action title's size: the title size, stepped down a point at a time to TITLE_MIN, the first at which it takes `lines` lines
    with its words whole in the serif (a longer title is set at TITLE_MIN and reported by the scene: never cut)."""
    s = float(tk.TITLE)
    while s > tk.TITLE_MIN and not ms.fit_lines(text, s, w, lines, head=True)[1]:
        s -= 1.0
    return s


def kicker_of(subject: str, section: str, w: float = tk.CONTENT_W - MARK_ROOM) -> str:
    """The line over a page's title: "HDFC BANK LTD · WHO OWNS IT" (the v1 decks' eyebrow), the section's name alone when both do not fit
    one line."""
    parts = [x for x in (str(subject or "").strip(), str(section or "").strip()) if x]
    if len(parts) == 2 and parts[0].lower() == parts[1].lower():          # the cover section is named by the subject itself
        parts = parts[:1]
    for cand in (" · ".join(parts).upper(), str(section or "").strip().upper()):
        if cand and ms.width(cand, tk.KICKER, True) <= w:
            return cand
    return ""


def footer_parts(footer: str, n: int, of: int) -> tuple[str, str]:
    """The foot of a page as the v1 decks set it: "StratLab · <the source line>" on the left, "Not investment advice · n / N" on the
    right (the source line's own "Not investment advice." moved there)."""
    left, right = str(footer or "").strip(), f"{n} / {of}"
    if left.endswith(NOT_ADVICE):
        left = left[: -len(NOT_ADVICE)].rstrip(" .;,") + ("." if left[: -len(NOT_ADVICE)].rstrip().endswith(".") else "")
        right = f"Not investment advice · {n} / {of}"
    if left and not left.startswith("StratLab") and not left.startswith("Made with"):
        left = f"StratLab · {left}"
    return left.rstrip(), right


# guide201 (owner, 19 Dec: "Drawn icons ... make the deck more engaging and good looking"): a small drawn icon (viz/icons) before the kicker
# of a section's pages, one a section, by its id's first word (the analysis deck's, the guide's and the company deck's sections); a section
# not named here keeps its kicker alone
KICKER_ICONS = {
    "layer": "factory", "profile": "building", "money_flow": "rupee", "value_chain": "truck", "economics": "percent", "bridge": "coins",
    "balance": "scale", "growth_margin": "chart", "trend_margin": "chart", "trend_revenue": "chart", "size_valuation": "pie", "price": "tag",
    "quarter": "calendar", "scorecard": "bars", "sector_lens": "meter", "claims": "bulb",
    "peers": "pie", "face": "scale",
    "business": "factory", "events": "calendar", "financials": "bars", "findings": "bulb", "lenders_capital": "shield",
    "lenders_funding": "bank", "lenders_quality": "shield", "lens": "meter", "management": "people", "margins": "percent", "ownership": "pie",
    "quarters": "calendar", "risks": "question", "segments": "box", "stakes": "coins", "valuation": "tag",
    "makes": "box", "making": "gear", "types": "box", "costs": "coins", "why": "bulb", "earns": "rupee", "glossary": "book",
    "questions": "question", "lanes": "factory", "numbers": "meter", "numbers_means": "meter", "numbers_words": "meter",
    "industry_figures": "bars", "drivers": "chart", "rules": "gavel"}
KICKER_ICON_D = 0.25


def kicker_icon(section: str) -> str:
    return KICKER_ICONS.get(str(section or "").split(":", 1)[0], "")


def _frame(page: PagePlan, n: int, of: int, footer: str, subject: str = "") -> Scene:
    """A page's frame. ui197 (the owner, of the round-1 white pages: "the previous ones had good design"): the v1 decks' frame again,
    on the new layout: warm paper; the deck's subject and the section's name in small capitals over the page's action title (its finding
    in one sentence, with its figure: the section's headline), set in the serif on up to two lines; the StratLab mark at the top right;
    a rule and the source line at the foot, "Not investment advice" and the page number on the right."""
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id=f"page{n}", bg=tk.C["paper"])
    icon = kicker_icon(page.section) if page.kind != "appendix" else ""
    ind = KICKER_ICON_D + tk.S2 if icon else 0.0
    kicker = kicker_of(subject, page.title if page.headline else "", tk.CONTENT_W - MARK_ROOM - ind)
    title = page.headline or page.title
    tw = tk.CONTENT_W - MARK_ROOM
    if kicker:
        if icon:
            from ..viz import icons as I
            I.draw(sc, icon, tk.MARGIN + KICKER_ICON_D / 2, KICKER_Y + ms.lh(tk.KICKER) / 2, KICKER_ICON_D, role="kicker_icon")
        sc.text(tk.MARGIN + ind, KICKER_Y, tw - ind, kicker, tk.KICKER, max_lines=1, h=ms.lh(tk.KICKER), bold=True, color=tk.C["muted"],
                role="kicker")
    size = title_size(title, tw)
    sc.text(tk.MARGIN, TITLE_Y, ms.no_lone_word(title, size, tw, head=True), title, size, max_lines=2, h=min(2 * ms.lh(size), tk.CONTENT_Y - TITLE_Y - tk.S2), head=True,
            color=tk.C["ink"], role="title")
    from . import brand
    brand.mark(sc, tk.PAGE_W - tk.MARGIN - brand.mark_width(MARK_H), KICKER_Y, MARK_H)
    fy = tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER
    left, right = footer_parts(footer, n, of)
    rw = ms.width(right, tk.SMALL) + 0.05
    sc.line(tk.MARGIN, fy, tk.PAGE_W - tk.MARGIN, fy, tk.C["line2"], 0.75, role="rule")
    if left and ms.width(left, tk.SMALL) > tk.CONTENT_W - rw - tk.S4:
        left = footer
    sc.text(tk.MARGIN, fy + 0.06, tk.CONTENT_W - rw - tk.S4, left, tk.SMALL, max_lines=1, color=tk.C["muted"], role="footer")
    sc.text(tk.PAGE_W - tk.MARGIN - rw, fy + 0.06, rw, right, tk.SMALL, max_lines=1, color=tk.C["muted"], align="right", role="footer")
    return sc


def with_band(t: TableSpec, start: int, end: int) -> TableSpec:
    """Rows start..end of a banded table, the band of the group they open inside repeated on top (its name, never "continued")."""
    part = t.part(start, end)
    if not t.bands or t.band(start):
        return part
    b = next((i for i in range(start - 1, -1, -1) if t.band(i)), None)
    if b is None:
        return part
    return TableSpec(t.head, [t.rows[b]] + part.rows, t.numeric, t.name_col, t.short, t.size,
                     ([t.tags[b]] + part.tags) if t.tags and part.tags else None, [True] + list(part.bands or [False] * len(part.rows)),
                     t.pad_y, t.even)


def compose(pg: Pagination, footer: str = SOURCE, extra: int = 0, subject: str = "", start: int = 1) -> list[Scene]:
    """The pages as scenes: title band, headline, footer and each placed block (visuals built at their box's size, tables drawn from
    their rows on this page, header repeated). polish171: `extra` pages the served file adds after these (the known-issues list), so each
    page's number says the file's whole count; ui197: `start` is the first page's number,
    `subject` the deck's subject named over each page's title."""
    out = []
    for n, page in enumerate(pg.pages, start):
        sc = _frame(page, n, len(pg.pages) + extra + start - 1, footer, subject)
        kinds = []
        # ov r1 (Capital goods (India): "EBITDA margin" on two lines in one half of the list and on one in the other, so no row of the two stood
        # on one line): the parts of a table side by side have one height of heading
        tall: dict[tuple, int] = {}
        for pl in page.placements:
            if (b := pg.blocks[pl.block]).kind == "table" and b.two_up and pl.part:
                t = with_band(pg.tables.get(b.id) or b.table, *pl.part)
                at = (pl.block, round(pl.box.y, 3))
                tall[at] = max(tall.get(at, 0), round((measure_table(t, pl.box.w).head_h - 2 * PAD_Y) / ms.lh(t.size)))
        for pl in page.placements:
            b = pg.blocks[pl.block]
            kinds.append(b.kind)
            if b.kind == "table":
                t = b.table.shortened() if pl.shortened else b.table
                if page.kind == "appendix" and b.id in pg.tables:
                    t = pg.tables[b.id]
                if pl.part:
                    t = with_band(t, *pl.part) if (b.two_up or pl.banded) else t.part(*pl.part)
                if pl.style:
                    t = replace(t, size=pl.style[0], pad_y=pl.style[1])
                if (pl.block, round(pl.box.y, 3)) in tall:
                    t = replace(t, head_lines=tall[(pl.block, round(pl.box.y, 3))])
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
                        "lead_visual": bool(first and first.kind in ("visual", "tiles")), "own_page": bool(first and first.own_page),
                        "fill": round(page.fill(), 3),
                        "template": page_template(spans, [[pg.blocks[i].kind for i in r] for r in page.rows], page.kind == "appendix")
                        if spans else "full"})
        out.append(sc)
    return out
