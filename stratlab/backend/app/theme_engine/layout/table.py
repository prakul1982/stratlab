"""Tables measured with the real fonts and drawn as scenes (PDF and PPTX; the web builds HTML from the same display rows).

Numeric cells never wrap: a numeric column is exactly as wide as its widest measured cell (a range like "12.1-15.3%" included) plus
padding. The name column takes the rest and a name takes at most 2 lines (L3); a longer name is first said by the short-label dictionary
(the paginator's step 3), and is otherwise reported, never cut."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import measure as ms
from . import tokens as tk
from .scene import Scene

PAD_X = 0.1
PAD_Y = 0.06
SLACK = 0.01               # a numeric column's room past its widest cell (a cell exactly as wide as its box must not wrap on rounding)


@dataclass
class TableSpec:
    head: list[str]
    rows: list[list[str]]
    numeric: list[bool]
    name_col: int = 0
    short: dict[str, str] = field(default_factory=dict)     # the short-label dictionary: full name -> short form
    size: float = tk.SMALL

    def shortened(self) -> "TableSpec":
        """The table with every name the dictionary knows said in its short form."""
        rows = [[self.short.get(c, c) if i == self.name_col else c for i, c in enumerate(r)] for r in self.rows]
        return TableSpec(self.head, rows, self.numeric, self.name_col, {}, self.size)

    def part(self, start: int, end: int) -> "TableSpec":
        return TableSpec(self.head, self.rows[start:end], self.numeric, self.name_col, self.short, self.size)


@dataclass
class TableLayout:
    widths: list[float]
    head_h: float
    row_h: list[float]
    problems: list[str]

    @property
    def height(self) -> float:
        return self.head_h + sum(self.row_h)

    def height_of(self, start: int, end: int) -> float:
        return self.head_h + sum(self.row_h[start:end])


def measure_table(t: TableSpec, w: float) -> TableLayout:
    s = t.size
    n = len(t.head)
    widths = [0.0] * n
    problems: list[str] = []
    for c in range(n):
        if t.numeric[c]:
            cells = [r[c] for r in t.rows]
            head_word = max((ms.width(wd, s, True) for wd in str(t.head[c]).split()), default=0.0)
            widths[c] = max([ms.width(x, s) for x in cells] + [head_word]) + 2 * PAD_X + SLACK
    fixed = sum(widths[c] for c in range(n) if t.numeric[c])
    others = [c for c in range(n) if not t.numeric[c]]
    rest = w - fixed
    if others:
        for c in others:
            widths[c] = rest / len(others)
    if rest < 0.8 * max(1, len(others)):
        problems.append(f"numeric columns need {fixed:.2f} in of {w:.2f}")
    head_h = max(len(ms.wrap(h, s, widths[c] - 2 * PAD_X, True)) for c, h in enumerate(t.head)) * ms.lh(s) + 2 * PAD_Y
    row_h = []
    for r in t.rows:
        lines = 1
        for c in others:
            k = len(ms.wrap(r[c], s, widths[c] - 2 * PAD_X))
            if c == t.name_col and (k > 2 or ms.breaks_words(r[c], s, widths[c] - 2 * PAD_X)):
                problems.append(f"name '{r[c]}' takes {k} lines")
            lines = max(lines, k)
        row_h.append(lines * ms.lh(s) + 2 * PAD_Y)
    return TableLayout(widths, head_h, row_h, problems)


def table_scene(t: TableSpec, w: float, tid: str = "table") -> Scene:
    lay = measure_table(t, w)
    s = t.size
    sc = Scene(w, lay.height, kind="table", id=tid)
    sc.overflow.extend(f"{tid}: {p}" for p in lay.problems)
    sc.rect(0, 0, w, lay.height, tk.C["card"], stroke=tk.C["line"], role="table")
    y, x = 0.0, 0.0
    for c, (h, cw) in enumerate(zip(t.head, lay.widths)):
        sc.text(x + PAD_X, y + PAD_Y, cw - 2 * PAD_X, h, s, h=lay.head_h - 2 * PAD_Y, color=tk.C["muted"], bold=True,
                align="right" if t.numeric[c] else "left", role="head")
        x += cw
    y += lay.head_h
    sc.line(0, y, w, y, tk.C["line2"], 1, role="rule")
    for r, rh in zip(t.rows, lay.row_h):
        x = 0.0
        for c, (v, cw) in enumerate(zip(r, lay.widths)):
            num = t.numeric[c]
            sc.text(x + PAD_X, y + PAD_Y, cw - 2 * PAD_X, v, s, h=rh - 2 * PAD_Y, max_lines=1 if num else 2, align="right" if num else "left",
                    role="number" if num else ("name" if c == t.name_col else "label"), group=f"{tid}:col{c}", color=tk.C["ink"])
            x += cw
        y += rh
        sc.line(0, y, w, y, tk.C["line"], 0.6, role="rule")
    return sc
