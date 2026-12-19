"""ui197 round 2 (the owner, of the restored design: "the space is not properly used and filled"): how much of a page's content area its
blocks actually draw on, measured on the drawn marks rather than on the boxes the paginator gave the blocks (a card stretched over half a
page with one line in it, or a lane drawn in the top third of its box, fills its box but not the page).

- `fill`: the share of the content area (below the title band, above the footer) the page's blocks draw on: each block's drawn height
  (from its first mark to its last, cards' and bands' backgrounds left out) times its width;
- `band`: the tallest horizontal band of the content area with nothing drawn in it, as a share of the content height.

`review(pages)` gives both for each body page; `THIN` and `BAND` are the review's thresholds (a page under 70% drawn, or with an empty
band over a quarter of the content height, is listed)."""
from __future__ import annotations

from dataclasses import dataclass

from . import tokens as tk
from .grid import CONTENT
from .scene import Circle, Group, Line, Poly, Rect, Scene, Text

THIN = 0.70
BAND = 0.25
BACKGROUND = frozenset({"tile", "band", "card", "chip", "step", "highlight_bg"})    # a background shape is not content by itself


def _marks(sc: Scene, ox: float = 0.0, oy: float = 0.0):
    for it, dx, dy, _s in sc.walk(ox, oy):
        if isinstance(it, Group):
            continue
        if isinstance(it, Rect) and it.role in BACKGROUND:
            continue
        if isinstance(it, Text):
            if not any(ln.strip() for ln in it.lines):
                continue
            b = it.ink()
        elif isinstance(it, (Rect, Line, Poly, Circle)):
            b = it.box()
        else:
            continue
        yield b.x + dx, b.y + dy, b.w, b.h


@dataclass
class PageFill:
    fill: float
    band: float

    def thin(self) -> bool:
        return self.fill < THIN or self.band > BAND


def page_fill(page: Scene) -> PageFill:
    """The drawn fill and the tallest empty band of a laid-out page (paginate.compose's scene)."""
    top, bottom = CONTENT.y, CONTENT.bottom
    area = 0.0
    spans: list[tuple[float, float]] = []
    for it in page.items:
        if not isinstance(it, Group):
            continue
        marks = [m for m in _marks(it.scene, it.x, it.y) if m[1] + m[3] > top - 1e-6 and m[1] < bottom + 1e-6]
        if not marks:
            continue
        y0, y1 = max(top, min(m[1] for m in marks)), min(bottom, max(m[1] + m[3] for m in marks))
        area += it.scene.w * max(0.0, y1 - y0)
        spans.append((y0, y1))
    spans.sort()
    gap, cur = 0.0, top
    for a, b in spans:
        gap = max(gap, a - cur)
        cur = max(cur, b)
    gap = max(gap, bottom - cur)
    return PageFill(round(min(1.0, area / (CONTENT.w * CONTENT.h)), 3), round(gap / CONTENT.h, 3))


def review(pages: list[Scene]) -> list[tuple[int, str, PageFill]]:
    """(page number, section, fill) of each body page (the appendix and the known-issues pages are reviewed too; the cover is not)."""
    out = []
    n = 0
    for sc in pages:
        if sc.meta.get("page_kind") == "cover":
            continue
        n += 1
        out.append((n, str(sc.meta.get("section") or ""), page_fill(sc)))
    return out
