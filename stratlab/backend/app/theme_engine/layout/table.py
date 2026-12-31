"""Tables measured with the real fonts and drawn as scenes (PDF and PPTX; the web builds HTML from the same display rows).

Numeric cells never wrap: a numeric column is exactly as wide as its widest measured cell (a range like "12.1-15.3%" included) plus
padding. The text columns share the rest: the name column first gets the width its longest name needs for two lines (L3: a name takes
at most 2 lines; a longer one is first said by the short-label dictionary, the paginator's step 3, and is otherwise reported, never cut),
the other text columns share what is left by how much they hold and wrap in full, the row as tall as its tallest cell.

A cell may carry a precision tag (`tags`, parallel to `rows`): "whole" for a figure the formatter prints whole on purpose (an EBITDA
margin filed in whole points beside 1-dp medians); the gate's one-precision rule (L7) compares it only with other whole cells."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import measure as ms
from . import tokens as tk
from .scene import Scene

PAD_X = 0.07
PAD_Y = 0.05
SLACK = 0.01               # a numeric column's room past its widest cell (a cell exactly as wide as its box must not wrap on rounding)


@dataclass
class TableSpec:
    head: list[str]
    rows: list[list[str]]
    numeric: list[bool]
    name_col: int = 0
    short: dict[str, str] = field(default_factory=dict)     # the short-label dictionary: full name -> short form
    size: float = tk.SMALL
    tags: list[list[str]] | None = None                     # per cell precision tags ("" or "whole"), parallel to rows
    bands: list[bool] | None = None                         # design round 1: a band row (a group's name across the table), parallel to rows
    pad_y: float = 0.05                                     # a row's padding above and below (the appendix's dense tables: less)
    # feat207cmp (additive): the name column as wide as its longest name (a third of the table at most) and the figure columns sharing the
    # rest evenly, so a table of few columns is not a wide name column beside headers wrapped to many lines
    even: bool = False
    head_lines: int = 0                                     # ov r1: its heading at least this many lines high (a table beside its other half)

    def band(self, r: int) -> bool:
        return bool(self.bands and r < len(self.bands) and self.bands[r])

    def tag(self, r: int, c: int) -> str:
        return self.tags[r][c] if self.tags and r < len(self.tags) and c < len(self.tags[r]) else ""

    def shortened(self) -> TableSpec:
        """The table with every name the dictionary knows said in its short form."""
        rows = [[self.short.get(c, c) if i == self.name_col else c for i, c in enumerate(r)] for r in self.rows]
        return TableSpec(self.head, rows, self.numeric, self.name_col, {}, self.size, self.tags, self.bands, self.pad_y, self.even)

    def part(self, start: int, end: int) -> TableSpec:
        return TableSpec(self.head, self.rows[start:end], self.numeric, self.name_col, self.short, self.size,
                         self.tags[start:end] if self.tags else None, self.bands[start:end] if self.bands else None, self.pad_y,
                         self.even)


@dataclass
class TableLayout:
    widths: list[float]
    head_h: float
    row_h: list[float]
    problems: list[str]
    # vet: a table too wide for its names split by its columns: each group's columns (the name column in every one) and its own layout,
    # drawn one under another; head_h and row_h are the groups' together (plus the gaps), so height and height_of stay exact
    groups: list[tuple[list[int], "TableLayout"]] = field(default_factory=list)

    @property
    def height(self) -> float:
        return self.head_h + sum(self.row_h)

    def height_of(self, start: int, end: int) -> float:
        return self.head_h + sum(self.row_h[start:end])


def _two_lines(text: str, size: float) -> float:
    """The narrowest width at which `text` takes at most two lines, its words whole."""
    words = str(text).split()
    lo = max((ms.width(wd, size) for wd in words), default=0.0) + 0.005
    hi = ms.width(text, size) + 0.005
    if ms.fit_lines(text, size, lo, 2)[1]:
        return lo
    for _ in range(18):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if ms.fit_lines(text, size, mid, 2)[1] else (mid, hi)
    return hi


def text_widths(t: TableSpec, cols: list[int], rest: float) -> list[float]:
    """The text columns' widths in `rest`: each as wide as its longest cell when all fit; else the name column what its names need for two
    lines (at most 45% of the room), the others by how much they hold, none under 0.8 in."""
    s = t.size
    natural = {c: max([ms.width(r[c], s) for r in t.rows] + [max((ms.width(wd, s, True) for wd in str(t.head[c]).split()), default=0.0)])
               + 2 * PAD_X + SLACK for c in cols}
    total = sum(natural.values())
    if len(cols) == 1:              # the one text column (a part's name beside its figures) takes all the room there is
        return [rest]
    if total <= rest:
        return [natural[c] + (rest - total) * natural[c] / total for c in cols]
    out = dict.fromkeys(cols, 0.0)
    free = rest
    if t.name_col in cols:
        need = max([_two_lines(r[t.name_col], s) for r in t.rows] + [0.5]) + 2 * PAD_X + SLACK
        floor = 0.8 * (len(cols) - 1)
        # cfix192: the name column may pass 45% of the room when the other text columns still get their whole one-line width (live
        # ULTRACEMCO's capex plans: a plan named in 150 characters took 3 lines beside a "When" column half empty). Only a name that
        # needs more than 45% for two lines is affected; no other column wraps more than it did.
        most = max(rest * 0.45, rest - sum(natural[c] for c in cols if c != t.name_col))
        out[t.name_col] = max(min(need, most, rest - floor), min(natural[t.name_col], rest / len(cols)))
        free = rest - out[t.name_col]
    others = [c for c in cols if c != t.name_col]
    if others:
        tot = sum(natural[c] for c in others)
        for c in others:
            out[c] = free * natural[c] / tot
        # R217: none narrower than its longest word or amount either (Indus Towers' "−₹3,436 cr" was drawn on two lines, its unit under it)
        least = {c: max(0.8, max([ms.width(wd, s) for r in t.rows for wd in ms.words(r[c])]
                                 + [ms.width(wd, s, True) for wd in str(t.head[c]).split()], default=0.0) + 2 * PAD_X + SLACK) for c in others}
        if sum(least.values()) > free:
            least = dict.fromkeys(others, 0.8)
        low: list[int] = []
        while (more := [c for c in others if c not in low and out[c] < least[c] - 1e-9]) and free >= sum(least.values()) - 1e-9:
            low += more
            high = [c for c in others if c not in low]
            left = free - sum(least[c] for c in low)
            th = sum(natural[c] for c in high) or 1.0
            out.update({c: least[c] for c in low})
            out.update({c: left * natural[c] / th for c in high})
    elif t.name_col in cols:
        out[t.name_col] = rest
    return [out[c] for c in cols]


def _measure_one(t: TableSpec, w: float) -> TableLayout:
    s = t.size
    n = len(t.head)
    widths = [0.0] * n
    problems: list[str] = []
    body = TableSpec(t.head, [r for i, r in enumerate(t.rows) if not t.band(i)] or [[""] * n], t.numeric, t.name_col, t.short, t.size)
    for c in range(n):
        if t.numeric[c]:
            cells = [r[c] for r in body.rows]
            head_word = max((ms.width(wd, s, True) for wd in str(t.head[c]).split()), default=0.0)
            widths[c] = max([ms.width(x, s) for x in cells] + [head_word]) + 2 * PAD_X + SLACK
    fixed = sum(widths[c] for c in range(n) if t.numeric[c])
    others = [c for c in range(n) if not t.numeric[c]]
    rest = w - fixed
    if others:
        for c, wd in zip(others, text_widths(body, others, rest)):
            widths[c] = wd
    nums = [c for c in range(n) if t.numeric[c]]
    if t.even and others == [t.name_col] and nums:
        # feat207cmp: the name column as wide as its longest name (within a third of the table), the figures sharing the rest evenly
        name_w = min(max([ms.width(r[t.name_col], s) for r in body.rows] + [ms.width(str(t.head[t.name_col]), s, True)]) + 2 * PAD_X + SLACK,
                     w / 3)
        share = (w - name_w) / len(nums)
        if all(widths[c] <= share for c in nums):
            for c in nums:
                widths[c] = share
            widths[t.name_col] = name_w
    elif others == [t.name_col] and len(nums) > 1:
        # R210 (the owner's look at BHARTIARTL's deck: figures squeezed at the right edge under headers of five lines): what the names don't need
        # is shared by the figures; no name takes more lines than it did
        spare = widths[t.name_col] - (max([ms.width(r[t.name_col], s) for r in body.rows]
                                          + [ms.width(str(t.head[t.name_col]), s, True)]) + 2 * PAD_X + SLACK)
        if spare > 0:
            most = max(widths[c] for c in nums)
            level = sum(most - widths[c] for c in nums)            # first to one width, then all alike
            add = min(spare, level) / level if level > 0 else 0.0
            for c in nums:
                widths[c] += (most - widths[c]) * add + max(spare - level, 0.0) / len(nums)
            widths[t.name_col] -= spare
    elif others == [t.name_col] and len(nums) == 1:
        # ov r1 (a US company's appendix, one year of figures: "Dec / 2025" on two lines over a table the width of the page): one figure column's heading
        # stands on one line where the names leave the room
        c = nums[0]
        spare = widths[t.name_col] - (max([ms.width(r[t.name_col], s) for r in body.rows] + [ms.width(str(t.head[t.name_col]), s, True)]) + 2 * PAD_X + SLACK)
        more = ms.width(str(t.head[c]), s, True) + 2 * PAD_X + SLACK - widths[c]
        if 0 < more <= spare:
            widths[c] += more
            widths[t.name_col] -= more
    elif not others and nums and rest > 0:         # every column a figure: the room is theirs alike
        for c in nums:
            widths[c] += rest / len(nums)
    if rest < 0.8 * max(1, len(others)):
        problems.append(f"numeric columns need {fixed:.2f} in of {w:.2f}")
    head_h = max([t.head_lines] + [len(ms.wrap(h, s, widths[c] - 2 * PAD_X, True)) for c, h in enumerate(t.head)]) * ms.lh(s) + 2 * PAD_Y
    row_h = []
    py = t.pad_y
    for i, r in enumerate(t.rows):
        if t.band(i):
            row_h.append(len(ms.wrap(r[t.name_col], s, w - 2 * PAD_X, True)) * ms.lh(s) + 2 * py)
            continue
        lines = 1
        for c in others:
            k = len(ms.wrap(r[c], s, widths[c] - 2 * PAD_X))
            if c == t.name_col and (k > 2 or ms.breaks_words(r[c], s, widths[c] - 2 * PAD_X)):
                problems.append(f"name '{r[c]}' takes {k} lines")
            lines = max(lines, k)
        row_h.append(lines * ms.lh(s) + 2 * py)
    return TableLayout(widths, head_h, row_h, problems)


GROUP_GAP = 0.2            # vet: between the column groups of a table split by its columns


def _trouble(lay: TableLayout) -> bool:
    """Whether a layout has a name past two lines or a broken word, or numeric columns wider than the table (L1)."""
    return any(p.startswith(("name '", "numeric columns need")) for p in lay.problems)


def sub_table(t: TableSpec, cols: list[int]) -> TableSpec:
    """The table with only `cols` (in order), its name column kept."""
    return TableSpec([t.head[c] for c in cols], [[r[c] for c in cols] for r in t.rows], [t.numeric[c] for c in cols],
                     cols.index(t.name_col) if t.name_col in cols else 0, t.short, t.size,
                     [[tg[c] if c < len(tg) else "" for c in cols] for tg in t.tags] if t.tags else None, t.bands, t.pad_y, t.even)


def column_groups(t: TableSpec, k: int) -> list[list[int]]:
    """The table's columns as `k` groups: its numeric columns split in order as evenly as they go, each group led by the name column (the
    other text columns in the first group only)."""
    nums = [c for c in range(len(t.head)) if t.numeric[c]]
    texts = [c for c in range(len(t.head)) if not t.numeric[c] and c != t.name_col]
    out, i = [], 0
    for g in range(k):
        n = len(nums) // k + (1 if g < len(nums) % k else 0)
        out.append(sorted([t.name_col] + (texts if g == 0 else []) + nums[i:i + n]))
        i += n
    return out


def measure_table(t: TableSpec, w: float) -> TableLayout:
    """The table measured at width `w`. vet (live IT services: the parts' table beside its chart left its name column 0.7 in, and
    "IT infrastructure, cloud and systems integration" took 7 lines): when the measure columns leave the names no room for two lines,
    the table is split by its columns into the fewest groups that do (each group the name column and some of the measures, one under
    another), never a name past two lines; a table no split can help is measured whole and its problems reported."""
    lay = _measure_one(t, w)
    nums = sum(1 for x in t.numeric if x)
    if not _trouble(lay) or t.name_col >= len(t.head) or t.numeric[t.name_col] or nums < 2:
        return lay
    for k in range(2, nums + 1):
        subs = [(cols, _measure_one(sub_table(t, cols), w)) for cols in column_groups(t, k)]
        if not any(_trouble(x) for _c, x in subs):
            n = len(t.rows)
            return TableLayout(widths=list(subs[0][1].widths), head_h=sum(x.head_h for _c, x in subs) + GROUP_GAP * (k - 1),
                               row_h=[sum(x.row_h[i] for _c, x in subs) for i in range(n)],
                               problems=[p for _c, x in subs for p in x.problems], groups=subs)
    return lay


def table_scene(t: TableSpec, w: float, tid: str = "table") -> Scene:
    lay = measure_table(t, w)
    if lay.groups:              # vet: split by its columns: each group drawn as a table of its own, one under another
        sc = Scene(w, lay.height, kind="table", id=tid)
        y = 0.0
        for cols, sub in lay.groups:
            child = table_scene(sub_table(t, cols), w, tid)
            for it in child.items:        # a cell's column group names its column in the whole table (L7 compares a column's cells)
                g = str(getattr(it, "group", "") or "")
                if g.startswith(f"{tid}:col"):
                    c, _, tag = g[len(tid) + 4:].partition(":")
                    if c.isdigit() and int(c) < len(cols):
                        it.group = f"{tid}:col{cols[int(c)]}" + (f":{tag}" if tag else "")
            sc.overflow.extend(child.overflow)
            child.overflow = []
            sc.place(0, y, child)
            y += sub.height + GROUP_GAP
        return sc
    s = t.size
    sc = Scene(w, lay.height, kind="table", id=tid)
    sc.overflow.extend(f"{tid}: {p}" for p in lay.problems)
    sc.rect(0, 0, w, lay.height, None, role="table")          # design round 1: no box; a navy rule under the header, hairlines between rows
    y, x = 0.0, 0.0
    for c, (h, cw) in enumerate(zip(t.head, lay.widths)):
        sc.text(x + PAD_X, y + PAD_Y, cw - 2 * PAD_X, h, s, h=lay.head_h - 2 * PAD_Y, color=tk.C["muted"], bold=True,
                align="right" if t.numeric[c] else "left", role="head")
        x += cw
    y += lay.head_h
    sc.line(0, y, w, y, tk.C["ink"], 1, role="rule")
    for ri, (r, rh) in enumerate(zip(t.rows, lay.row_h)):
        x = 0.0
        if t.band(ri):              # a group's name across the table, on a light band
            sc.rect(0, y, w, rh, tk.C["chip"], role="band")
            sc.text(PAD_X, y + t.pad_y, w - 2 * PAD_X, r[t.name_col], s, h=rh - 2 * t.pad_y, bold=True, color=tk.C["ink"], role="label")
            y += rh
            continue
        for c, (v, cw) in enumerate(zip(r, lay.widths)):
            num = t.numeric[c]
            # numbers on one line, names on at most two (L3); other text wraps in full, the row measured for it
            most = 1 if num else 2 if c == t.name_col else None
            tag = t.tag(ri, c)
            sc.text(x + PAD_X, y + t.pad_y, cw - 2 * PAD_X, v, s, h=rh - 2 * t.pad_y, max_lines=most, align="right" if num else "left",
                    role="number" if num else ("name" if c == t.name_col else "label"),
                    group=f"{tid}:col{c}" + (f":{tag}" if tag else ""), color=tk.C["ink"])
            x += cw
        y += rh
        sc.line(0, y, w, y, tk.C["line"], 0.6, role="rule")
    return sc
