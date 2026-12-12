"""The 12-column grid with a 0.2 in gutter on a 6 pt baseline (tokens.json `grid`), inside the page's content area."""
from __future__ import annotations

from dataclasses import dataclass

from . import tokens as tk


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def area(self) -> float:
        return max(0.0, self.w) * max(0.0, self.h)

    def inset(self, dx: float, dy: float | None = None) -> "Box":
        dy = dx if dy is None else dy
        return Box(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)

    def top(self, h: float) -> "Box":
        return Box(self.x, self.y, self.w, h)

    def below(self, h: float, gap: float = 0.0) -> "Box":
        return Box(self.x, self.y + h + gap, self.w, self.h - h - gap)

    def contains(self, o: "Box", tol: float = 0.005) -> bool:
        return o.x >= self.x - tol and o.y >= self.y - tol and o.right <= self.right + tol and o.bottom <= self.bottom + tol

    def overlaps(self, o: "Box", tol: float = 0.005) -> bool:
        return self.x < o.right - tol and o.x < self.right - tol and self.y < o.bottom - tol and o.y < self.bottom - tol

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.w, self.h)


CONTENT = Box(tk.CONTENT_X, tk.CONTENT_Y, tk.CONTENT_W, tk.CONTENT_H)
COL_W = (tk.CONTENT_W - (tk.COLUMNS - 1) * tk.GUTTER) / tk.COLUMNS


def span_w(n: int, total_w: float = tk.CONTENT_W) -> float:
    """Width of `n` columns (with the gutters between them) on a grid `total_w` wide."""
    col = (total_w - (tk.COLUMNS - 1) * tk.GUTTER) / tk.COLUMNS
    return n * col + (n - 1) * tk.GUTTER


def columns(first: int, n: int, area: Box = CONTENT) -> Box:
    """The box of `n` columns starting at column `first` (0-based) across the full height of `area`."""
    if first < 0 or n < 1 or first + n > tk.COLUMNS:
        raise ValueError(f"columns {first}+{n} outside the {tk.COLUMNS}-column grid")
    col = (area.w - (tk.COLUMNS - 1) * tk.GUTTER) / tk.COLUMNS
    return Box(area.x + first * (col + tk.GUTTER), area.y, span_w(n, area.w), area.h)


def on_grid(x: float, area: Box = CONTENT, tol: float = 0.01) -> bool:
    """Whether x is a column's left edge or a column's right edge on the grid of `area`."""
    col = (area.w - (tk.COLUMNS - 1) * tk.GUTTER) / tk.COLUMNS
    edges = [area.x + i * (col + tk.GUTTER) for i in range(tk.COLUMNS)] + [area.x + i * (col + tk.GUTTER) + col for i in range(tk.COLUMNS)]
    return any(abs(x - e) <= tol for e in edges)
