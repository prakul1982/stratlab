"""The LinkedIn post's image (social104, owner 2 Dec: a post with "no image"): a 1200 × 627 PNG card in StratLab's look (the app's cream
paper, a serif headline in Fraunces, IBM Plex Sans for the rest, the mark top left) showing the post's one key fact as a bar chart: the
largest companies by market value, the biggest moves, the profit count, the size bands, as social_insights builds it (`card`). Every number
on it comes from the same snapshot as the post's words (social_insights.trace checks both).

Drawn with Pillow (already installed with reportlab, which the decks use); the mark is the deck's own polygons (deck._mark_polys). One card
is about 40 KB and is drawn when a post is sent or previewed, never kept beyond the preview's few minutes."""
from __future__ import annotations

import io
import os
import threading

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 627
M = 64
PAPER, CARD, INK, INK2, MUTED, LINE = "#F5F1E8", "#FFFDF8", "#1D1B17", "#2E2B25", "#5C574D", "#E2DAC8"
BLUE, UP, DOWN = "#1F4FB5", "#0F7452", "#B23B3B"
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
_fonts: dict = {}
_lock = threading.Lock()


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    key = (name, size)
    with _lock:
        if key not in _fonts:
            if len(_fonts) > 40:
                _fonts.clear()
            _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
        return _fonts[key]


def head(size: int):
    return font("Fraunces-SemiBold.ttf", size)


def body(size: int, bold: bool = False):
    return font("IBMPlexSans-SemiBold.ttf" if bold else "IBMPlexSans-Regular.ttf", size)


def _w(d: ImageDraw.ImageDraw, text: str, f) -> float:
    return d.textlength(text, font=f)


def wrap(d: ImageDraw.ImageDraw, text: str, f, width: float, lines: int) -> list[str]:
    """`text` in at most `lines` lines of `width` pixels, broken at spaces; the last line is cut with "…" only when a word can't fit."""
    words, out, cur = str(text or "").split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if _w(d, t, f) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        while out[-1] and _w(d, out[-1] + "…", f) > width:
            out[-1] = out[-1][:-1]
        out[-1] = out[-1].rstrip() + "…"
    return out


def fit(d: ImageDraw.ImageDraw, text: str, f, width: float) -> str:
    if _w(d, text, f) <= width:
        return text
    while text and _w(d, text + "…", f) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def mark(img: Image.Image, x: int, y: int, h: int) -> None:
    """The StratLab mark, `h` pixels tall, its top left at (x, y)."""
    from .deckkit.mark import MARK_BOX, _mark_polys
    bx, by, bw, bh = MARK_BOX
    s = h / bh
    layer = Image.new("RGBA", (int(bw * s) + 2, h + 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for fill, pts in _mark_polys():
        col = "#D8CFBA" if fill.upper() == "FFFFFF" else f"#{fill}"
        d.polygon([((px - bx) * s, (py - by) * s) for px, py in pts], fill=col)
    img.paste(layer, (x, y), layer)


def render(card: dict, region: str, label: str) -> bytes:
    """The card as PNG bytes."""
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    # top: the mark and the name, the market and theme on the right
    mark(img, M, 36, 52)
    d.text((M + 34, 42), "StratLab", font=head(30), fill=INK)
    tag = f"{'India' if region == 'IN' else 'US'} · {label}"
    tf = body(20)
    tag = fit(d, tag, tf, 560)
    d.text((W - M - _w(d, tag, tf), 50), tag, font=tf, fill=MUTED)
    # headline and the line under it
    y = 110
    hf = head(44)
    for ln in wrap(d, card.get("title") or "", hf, W - 2 * M, 2):
        d.text((M, y), ln, font=hf, fill=INK)
        y += 54
    sf = body(21)
    for ln in wrap(d, card.get("sub") or "", sf, W - 2 * M, 1):
        d.text((M, y + 4), ln, font=sf, fill=MUTED)
    y += 46
    # the chart on a card
    top, bottom = y + 6, H - 70
    d.rounded_rectangle((M - 16, top, W - M + 16, bottom), radius=14, fill=CARD, outline=LINE, width=2)
    bars = list(card.get("bars") or [])[:6]
    if bars:
        _bars(d, bars, card, M + 8, top + 22, W - 2 * M - 16, bottom - top - 44)
    # foot: the note, the site and not advice
    ff = body(18)
    note = card.get("note") or ""
    foot = f"{note + '  ·  ' if note else ''}stratlab.studio  ·  Facts, not investment advice."
    d.text((M, H - 48), fit(d, foot, ff, W - 2 * M), font=ff, fill=MUTED)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _bars(d: ImageDraw.ImageDraw, bars: list[dict], card: dict, x: int, y: int, w: int, h: int) -> None:
    n = len(bars)
    row = min(62, h // max(n, 1))
    bh = max(18, int(row * 0.58))
    lf, vf = body(22), body(22, bold=True)
    label_w = min(380, max(_w(d, b["label"], lf) for b in bars) + 16)
    text_w = max(_w(d, b["text"], vf) for b in bars) + 16
    signed = bool(card.get("signed"))
    top = max(abs(float(b["value"] or 0)) for b in bars) or 1.0
    area = w - label_w - text_w
    y0 = y + (h - row * n) // 2
    zero = x + label_w + (area / 2 if signed else 0)
    span = area / 2 if signed else area
    for i, b in enumerate(bars):
        cy = y0 + i * row
        v = float(b["value"] or 0)
        d.text((x, cy + (row - 28) / 2), fit(d, b["label"], lf, label_w - 16), font=lf, fill=MUTED if b.get("muted") else INK2)
        length = max(3.0, span * abs(v) / top) if v else 0.0
        tone = b.get("tone")
        col = (UP if v >= 0 else DOWN) if signed else UP if tone == "up" else DOWN if tone == "down" else ("#9AA6C4" if b.get("muted") else BLUE)
        by = cy + (row - bh) / 2
        if v >= 0 or not signed:
            d.rounded_rectangle((zero, by, zero + length, by + bh), radius=4, fill=col)
            tx = zero + length + 10
        else:
            d.rounded_rectangle((zero - length, by, zero, by + bh), radius=4, fill=col)
            tx = zero + 10
        d.text((tx, cy + (row - 28) / 2), b["text"], font=vf, fill=col if signed or tone else INK)
    if signed:
        d.line((zero, y0 - 6, zero, y0 + row * n + 6), fill=LINE, width=2)
