"""Share preview pictures drawn by the server (auto105, owner 2 Dec: "shareable results with a good preview image"): the 1200x630 card
WhatsApp, X and LinkedIn show for a shared theme or deep dive (/r/<token>.png) and for a shared backtest verdict whose browser sent no
card of its own (/v/<token>.png).

The card is drawn from the link's stored snapshot only (share.py, public.py), so it says nothing the link's page doesn't: the title,
a dated line, up to four figures and the site's address. Facts only, no advice wording (the snapshot's words already went through
share.public_words or the engine's verdict).

Cost: Pillow, no network, about 30 ms a card. Kept in memory (LRU, KEPT cards of about 40 KB each: under 3 MB) under the token and the
snapshot's own date, so a link previewed by every chat it is pasted into is drawn once; nothing is written to the database."""
from __future__ import annotations

import io
import threading
from collections import OrderedDict
from pathlib import Path
from .titles import BRAND

W, H, PAD = 1200, 630, 64
KEPT = 64                                  # cards kept in memory
FONTS = Path(__file__).with_name("fonts")
PAPER, CARD, RULE, INK, MUTED = "#F5F1E8", "#FFFDF7", "#DCD3C0", "#1D1B17", "#6B665B"
UP, DOWN, BLUE = "#1B7F3B", "#B3261E", "#1F4FB5"

_kept: OrderedDict[tuple, bytes] = OrderedDict()
_lock = threading.Lock()
_fonts: dict[tuple[str, int], object] = {}


def _font(name: str, size: int):
    from PIL import ImageFont
    key = (name, size)
    if key not in _fonts:
        try:
            _fonts[key] = ImageFont.truetype(str(FONTS / name), size)
        except OSError:                    # a font file missing: Pillow's own, so a card still draws
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


def _wrap(draw, text: str, font, width: int, lines: int) -> list[str]:
    """`text` broken on words to fit `width`, at most `lines` lines, the last cut with an ellipsis."""
    words, out, cur = str(text or "").split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
            continue
        if cur:
            out.append(cur)
        cur = w
        if len(out) == lines:
            break
    if cur and len(out) < lines:
        out.append(cur)
    if len(out) == lines and " ".join(out) != " ".join(words):
        last = out[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        out[-1] = last.rstrip(" ,.;:") + "…"
    return out


def draw(eyebrow: str, title: str, line: str, figures: list[tuple[str, str, str]], foot: str) -> bytes:
    """The card as PNG bytes. `figures`: up to four (label, value, tone) tiles, tone "up", "down" or "" (▲ green / ▼ red, never grey)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((24, 24, W - 24, H - 24), radius=28, fill=CARD, outline=RULE, width=2)
    x, y = PAD, PAD
    d.text((x, y), (eyebrow or "")[:90].upper(), font=_font("IBMPlexSans-SemiBold.ttf", 24), fill=MUTED)
    y += 46
    tf = _font("Fraunces-SemiBold.ttf", 58 if len(title or "") <= 48 else 48)
    for ln in _wrap(d, title, tf, W - 2 * PAD, 2):
        d.text((x, y), ln, font=tf, fill=INK)
        y += tf.size + 12
    if line:
        lf = _font("IBMPlexSans-Regular.ttf", 28)
        for ln in _wrap(d, line, lf, W - 2 * PAD, 2):
            d.text((x, y + 4), ln, font=lf, fill=MUTED)
            y += 38
    figs = [f for f in figures if f and f[1]][:4]
    if figs:
        gap = 20
        tw = (W - 2 * PAD - gap * (len(figs) - 1)) // len(figs)
        top, th = H - PAD - 60 - 128, 128
        for i, (label, value, tone) in enumerate(figs):
            left = x + i * (tw + gap)
            d.rounded_rectangle((left, top, left + tw, top + th), radius=18, fill=PAPER, outline=RULE, width=2)
            vf = _font("IBMPlexSans-SemiBold.ttf", 40 if len(value) <= 9 else 32)
            colour = UP if tone == "up" else DOWN if tone == "down" else INK
            shown = (("▲ " if tone == "up" else "▼ " if tone == "down" else "") + value)
            shown = _wrap(d, shown, vf, tw - 36, 1)[0] if shown else ""
            d.text((left + 18, top + 18), shown, font=vf if tone == "" else _font("DejaVuSans-Bold.ttf", vf.size - 4), fill=colour)
            lab = _wrap(d, label, _font("IBMPlexSans-Regular.ttf", 22), tw - 36, 2)
            for j, ln in enumerate(lab):
                d.text((left + 18, top + 72 + j * 26), ln, font=_font("IBMPlexSans-Regular.ttf", 22), fill=MUTED)
    ff = _font("IBMPlexSans-SemiBold.ttf", 24)
    d.text((x, H - PAD - 30), "stratlab.studio", font=ff, fill=BLUE)
    note = _wrap(d, foot or "", _font("IBMPlexSans-Regular.ttf", 22), W - 2 * PAD - 260, 1)
    if note:
        nf = _font("IBMPlexSans-Regular.ttf", 22)
        d.text((W - PAD - d.textlength(note[0], font=nf), H - PAD - 28), note[0], font=nf, fill=MUTED)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def cached(key: tuple, make) -> bytes:
    """The card under `key`, drawn by `make()` the first time; the least recently used goes past KEPT."""
    with _lock:
        hit = _kept.get(key)
        if hit is not None:
            _kept.move_to_end(key)
            return hit
    png = make()
    with _lock:
        _kept[key] = png
        _kept.move_to_end(key)
        while len(_kept) > KEPT:
            _kept.popitem(last=False)
    return png


def forget() -> None:
    with _lock:
        _kept.clear()


# ---------- what each kind of link puts on its card ----------
def _pct(v) -> tuple[str, str]:
    if not isinstance(v, (int, float)):
        return "", ""
    return f"{'+' if v >= 0 else '−'}{abs(v):.1f}%", "up" if v >= 0 else "down"


def research_card(token: str, snap: dict) -> bytes:
    """A shared theme or deep dive (share.py snapshot)."""
    from .share import day_text
    made = day_text(snap.get("made"))
    if snap.get("kind") == "theme":
        eyebrow = f"Theme · {'India' if snap.get('region') == 'IN' else 'US'} · {BRAND}"
        layers = snap.get("layers") or []
        figs = [(x["name"], f"{x['n']} compan{'y' if x['n'] == 1 else 'ies'}", "") for x in layers[:4]]
        line = snap.get("subtitle") or ""
    else:
        eyebrow = f"Company deep dive · {snap.get('symbol') or ''} · {BRAND}"
        figs = [(k, v, "") for k, v in (snap.get("facts") or [])[:4]]
        line = snap.get("subtitle") or ""
    foot = f"Facts, not advice · snapshot {made}" if made else "Facts, not advice"
    return cached(("r", token, snap.get("made")), lambda: draw(eyebrow, snap.get("title") or "", line, figs, foot))


def verdict_card(token: str, snap: dict) -> bytes:
    """A shared backtest verdict (public.py snapshot) that has no card of its own from the browser."""
    v = snap.get("verdict") or {}
    s = snap.get("stats") or {}
    inst = (snap.get("instrument") or {}).get("symbol") or ""
    g = snap.get("group") or None
    where = f"{g.get('name')} ({len(g.get('members') or [])})" if g else inst
    rng = snap.get("range") or {}
    span = f"{str(rng.get('from') or '')[:4]}–{str(rng.get('to') or '')[:4]}" if rng.get("from") else ""
    eyebrow = " · ".join(x for x in ("Backtest verdict", snap.get("name") or "", where) if x)
    ret, ret_tone = _pct(s.get("ret"))
    hold, hold_tone = _pct(s.get("buy_hold_ret"))
    total = v.get("total")
    figs = [("return after costs", ret, ret_tone), ("buy and hold, same dates", hold, hold_tone),
            ("honesty checks passed", f"{v.get('passed')} of {total}" if isinstance(total, int) and total else "", ""),
            ("trades", str(s.get("n")) if isinstance(s.get("n"), int) else "", "")]
    line = " · ".join(x for x in (span and f"Real prices {span}, after costs", "four checks for luck") if x)
    foot = "Past results, not advice"
    return cached(("v", token, snap.get("created_at")), lambda: draw(eyebrow, v.get("headline") or "Backtest verdict", line, figs, foot))
