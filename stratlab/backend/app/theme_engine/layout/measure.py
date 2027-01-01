"""Text measured with the real fonts (ported from v1 deck.py `_fonts`, `_face`, `_measure`, `_width`, `wrap`, `_lh`, `fit`; v1 is left as it
is until release 3).

IBM Plex Sans, regular for text and SemiBold for labels, falling back per line to DejaVu Sans when a line has a character Plex lacks,
exactly as the PDF renderer draws them; PowerPoint sets the same lines in Calibri, which is narrower than Plex. ui197 (the owner: "the
previous ones had good design"): a "head" line (a page's title, a cover's name, a tile's figure) is set in the v1 decks' serif, Fraunces
SemiBold (DejaVu Serif where Fraunces lacks a character, the rupee sign), and measured at the wider of Fraunces and DejaVu Serif, so it
fits where PowerPoint sets it in Georgia too.

Rules the engine keeps here (plan section 4): nothing is set below the 11 pt floor (`fit` never goes under it), and nothing is cut with
an ellipsis: a text either fits its box whole or the caller is told it does not (`fit_lines` returns ok=False) and must move or
shorten it by the paginator's order."""
from __future__ import annotations

import os
import re
import threading
from contextlib import contextmanager
from functools import lru_cache

from . import tokens as tk

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "fonts")
_FACES = {
    "TE-Sans": "IBMPlexSans-Regular.ttf", "TE-SansBold": "IBMPlexSans-SemiBold.ttf",
    "TE-Fb": "DejaVuSans.ttf", "TE-FbBold": "DejaVuSans-Bold.ttf",
    "TE-Serif": "Fraunces-SemiBold.ttf", "TE-SerifFb": "DejaVuSerif.ttf",
}
_cover: dict[str, set] = {}
_lock = threading.Lock()


def fonts() -> None:
    """Register the faces with reportlab once (the PDF renderer draws in the same registered faces)."""
    if _cover:
        return
    with _lock:
        if _cover:
            return
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        got = {}
        for name, f in _FACES.items():
            pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
            got[name] = set(pdfmetrics.getFont(name).face.charToGlyph)
        _cover.update(got)


def face(text: str, bold: bool = False, head: bool = False) -> str:
    """The registered face a line is drawn in: Plex Sans (SemiBold for a bold line), or DejaVu Sans when the line has a character Plex
    lacks; a head line in Fraunces SemiBold, or DejaVu Serif when Fraunces lacks one of its characters."""
    fonts()
    if head:
        return "TE-Serif" if all(ord(ch) in _cover["TE-Serif"] for ch in str(text)) else "TE-SerifFb"
    name = "TE-SansBold" if bold else "TE-Sans"
    if all(ord(ch) in _cover[name] for ch in str(text)):
        return name
    return "TE-FbBold" if bold else "TE-Fb"


@lru_cache(maxsize=50_000)
def _measure(text: str, size: float, bold: bool, head: bool) -> float:
    from reportlab.pdfbase import pdfmetrics
    fonts()
    if head:                 # the wider of the two serifs: what fits here fits in Fraunces, DejaVu Serif and PowerPoint's Georgia
        return max(pdfmetrics.stringWidth(text, f, size) for f in ("TE-Serif", "TE-SerifFb")) / 72.0
    return pdfmetrics.stringWidth(text, face(text, bold, head), size) / 72.0


_making = [0]


@contextmanager
def measuring():
    """One document's making: the widths measured for it are let go when the last document being made is done (v1 mem100)."""
    with _lock:
        _making[0] += 1
    try:
        yield
    finally:
        with _lock:
            _making[0] -= 1
            if _making[0] == 0:
                _measure.cache_clear()


def width(text, size: float, bold: bool = False, head: bool = False) -> float:
    """Width in inches of one line of text."""
    return _measure(str(text), float(size), bool(bold), bool(head))


def drawn_width(text, size: float, bold: bool = False, head: bool = False) -> float:
    """Width in inches of the line as the PDF draws it (the face itself, not the wider measure used for headings)."""
    from reportlab.pdfbase import pdfmetrics
    fonts()
    return pdfmetrics.stringWidth(str(text), face(str(text), bold, head), float(size)) / 72.0


def lh(size: float) -> float:
    """Line height in inches (1.25 x the size)."""
    return size * tk.LINE_HEIGHT / 72.0


_UNIT_WORD = re.compile(r"^(?:cr|lakh|bn|tn|m|pts|x)[.,;:)]*$")


def words(text) -> list[str]:
    """The words of `text` as wrap breaks it: an amount and its unit stay one ("₹20,433 cr", "₹1.04 lakh cr"; round 4: "₹20,433" ended
    one line and "cr" began the next)."""
    out: list[str] = []
    for word in str(text).split():
        if out and _UNIT_WORD.match(word) and (re.search(r"\d[%x]?$", out[-1]) or out[-1].endswith(" lakh") or out[-1] == "lakh"):
            out[-1] = f"{out[-1]} {word}"
        else:
            out.append(word)
    return out


def wrap(text, size: float, w: float, bold: bool = False, head: bool = False) -> list[str]:
    """Lines of at most `w` inches; a word wider than the line (a long link, a long name) is broken, never left sticking out."""
    lines, cur = [], ""
    for word in words(text):
        while width(word, size, bold, head) > w and len(word) > 1:
            k = len(word) - 1
            while k > 1 and width(word[:k], size, bold, head) > w:
                k -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:k])
            word = word[k:]
        nxt = f"{cur} {word}".strip()
        if cur and width(nxt, size, bold, head) > w:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines or [""]


def no_lone_word(text, size: float, w: float, bold: bool = False, head: bool = False) -> float:
    """ov266 (titles with "sales" or "2025" alone on their second line): the widest measure up to `w` that leaves at least two words on the last of the lines `text`
    takes, as many lines as at `w`; `w` where there is none, or the last line has two already."""
    lines = wrap(text, size, w, bold, head)
    if len(lines) < 2 or " " in lines[-1]:
        return w
    last = words(text)[-2:]
    at = w
    while (at := at - 0.05) > max(width(" ".join(last), size, bold, head), w / 3):
        got = wrap(text, size, at, bold, head)
        if len(got) > len(lines):
            break
        if " " in got[-1]:
            return at
    return w


def breaks_words(text, size: float, w: float, bold: bool = False, head: bool = False) -> bool:
    """Whether some word of `text` is wider than `w` (wrap would have to break it: never acceptable for a name or a number)."""
    return any(width(word, size, bold, head) > w for word in words(text))


_ADDRESS = re.compile(r"/|www\.|\.(?:com|in|org|gov|net)\b|@")


def cut_words(text, size: float, w: float, bold: bool = False, head: bool = False) -> list[str]:
    """R217: the words of `text` wrap breaks in two at `w` ("electricity" in a card one word wide), but for a link's address, which has no
    whole words to keep."""
    return [x for x in words(text) if width(x, size, bold, head) > w and not _ADDRESS.search(x)]


def text_height(paras: list[str], size: float, w: float, bold: bool = False, head: bool = False, gap: float = 0.35) -> float:
    """Height in inches of the paragraphs wrapped to `w` (paragraph gap `gap` x the size)."""
    paras = [p for p in paras if str(p).strip()]
    if not paras:
        return 0.0
    n = sum(len(wrap(p, size, w, bold, head)) for p in paras)
    return n * lh(size) + (len(paras) - 1) * gap * size / 72.0


def fit(paras: list[str], w: float, h: float, size: float, floor: float = tk.FLOOR, bold: bool = False, gap: float = 0.35,
        head: bool = False) -> float | None:
    """The largest size, from `size` down to `floor` (never under the 11 pt floor) in half points, at which the paragraphs fit the box
    whole; None when they do not fit even at the floor (the caller moves or shortens them: nothing is ever cut)."""
    floor = max(float(floor), float(tk.FLOOR))
    s = max(float(size), floor)
    while s >= floor - 1e-9:
        if text_height(paras, s, w, bold, head, gap) <= h + 1e-6:
            return s
        s -= 0.5
    return None


def fit_lines(text, size: float, w: float, max_lines: int, bold: bool = False, head: bool = False) -> tuple[list[str], bool]:
    """The text wrapped to `w` and whether it fits in `max_lines` without breaking a word (L3: names in at most 2 lines)."""
    lines = wrap(text, size, w, bold, head)
    return lines, len(lines) <= max_lines and not breaks_words(text, size, w, bold, head)
