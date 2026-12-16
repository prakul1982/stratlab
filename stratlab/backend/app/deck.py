"""A company deck from the deep dive, and a theme's deck from the theme deep dive, as PowerPoint or PDF: every figure from the
view passed in, each slide saying where it came from. Built from what the page already has; no extra AI.

Each slide is described once (a title, a takeaway line and positioned blocks: text, stat tiles, cards, flowing notes, tables,
charts) and drawn twice: by python-pptx for PowerPoint and by reportlab for PDF, so the two files show the same slides. The
look is the app's own (DECK, 5 Nov: "this is shite can you make it better; all the decks we are giving are not so good
looking"): the paper and ink colours of frontend/src/styles.css, its serif headings (Fraunces) over a sans body (IBM Plex
Sans), and the green and red candles of the StratLab mark (frontend/src/lib/brand.ts). Text is measured with the PDF fonts
(wider than PowerPoint's Calibri and Georgia), so what fits in the PDF fits in PowerPoint too; every text box is cut to its
box with an ellipsis, never left to overflow."""
import functools
import io
import math
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

from .checklist import counts_line
from .deepdive import money, scale_for
from . import company_deck          # cdeck186: the company page's other sections, in the company deck

# ---------- the look: the app's tokens (frontend/src/styles.css :root, the light theme; the dark theme for cover and section slides) ----------
PAPER, PAPER2, CARD, INK, INK2, MUTED = "F5F1E8", "EFE9DC", "FFFDF8", "1D1B17", "2E2B25", "5C574D"
LINE, LINE2, CHIP = "E2DAC8", "D8CFBA", "ECE6D8"
BLUE, ORANGE, UP, DOWN = "1F4FB5", "B4500F", "0F7452", "B23B3B"
BLUE_SOFT, UP_SOFT, DOWN_SOFT = "E4EAF7", "DDF1E8", "F6E0DE"
# deck163: the infographics' parts in a fixed order (a layer keeps its colour on every page): blue, teal, orange, purple, ochre, green, berry,
# slate; a ninth part and beyond in the line colour
CAT = ["1F4FB5", "1E8A80", "B4500F", "6E4FA8", "A67C12", "3B7A2F", "A33D5E", "5E6B7F"]
DARK, DARK2, DARK_LINE, ON_DARK, DARK_MUTED = "141311", "1F1D1A", "34312A", "EFE9DC", "B3AC9C"
WHITE = "FFFFFF"
# the mark (lib/brand.ts MARK and MARK_COLORS; unit/export.test.mjs keeps the two in step): the gradients' middle stops as flat fills
MARK_BOX = (254, 174, 156, 382)
MARK_PATHS = {
    "ribbon": "M266,308C268,322 300,338 330,352C370,372 400,392 404,418C408,432 394,448 390,460C390,440 360,416 320,396C285,378 262,362 257,343C254,330 258,316 266,308Z",
    "green": "M345,252C310,268 266,290 266,308C268,322 300,338 330,352C370,372 400,392 404,418V234Q404,230 400,230H361Q357,230 357,234V348L345,342Z",
    "red": "M257,343C262,362 285,378 320,396C362,416 391,436 390,460C390,480 350,510 316,530V405L306,399V453Q306,457 302,457H261Q257,457 257,453Z",
}
MARK_WICKS = {"greenWick": (381, 177, 10, 56), "redWick": (277, 455, 11, 98)}
MARK_FILL = {"ribbon": "FFFFFF", "greenWick": "12C48A", "green": "0C8A5C", "redWick": "FF444B", "red": "E6333C"}
GREEN_WICK = MARK_FILL["greenWick"]

W_IN, H_IN = 13.333, 7.5
M = 0.6                                   # side margin, inches
TOP, BOT = 1.8, 6.85                      # where a content slide's blocks start and end (the header above, the footer below)
CW = W_IN - 2 * M
DISCLAIMER = "Reported figures and the company's own words. Not investment advice."
STATE = {"pass": ("Meets threshold", UP), "watch": ("Between thresholds", MUTED), "fail": ("Outside threshold", DOWN), "na": ("No data", MUTED),
         "met": ("Met", UP), "missed": ("Missed", DOWN), "pending": ("Not due yet", MUTED), "unchecked": ("Can't check", MUTED)}
BODY_MIN = 11                             # no body text below 11 pt in the PDF (DECK: "slides mostly dense small tables", 7 pt text)

FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
_fonts_ready = False
_cover: dict = {}


def _fonts():
    """The PDF fonts, registered once. Body, Body-Bold and Head are DejaVu (every script, the rupee sign), as the other PDFs (the brief, the
    tax and ITR exports) use them; the decks draw in the app's Fraunces and IBM Plex Sans (Deck*), falling back to DejaVu for text those
    don't cover. Headings are measured with DejaVu Serif, wider than both Fraunces and PowerPoint's Georgia."""
    global _fonts_ready
    if _fonts_ready:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for name, f in (("Body", "DejaVuSans.ttf"), ("Body-Bold", "DejaVuSans-Bold.ttf"), ("Head", "DejaVuSerif.ttf"),
                    ("Deck", "IBMPlexSans-Regular.ttf"), ("Deck-Bold", "IBMPlexSans-SemiBold.ttf"), ("DeckHead", "Fraunces-SemiBold.ttf")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
        _cover[name] = set(pdfmetrics.getFont(name).face.charToGlyph)
    _fonts_ready = True


def _face(text: str, bold: bool = False, head: bool = False) -> str:
    """The font a line is drawn in: the app's, or DejaVu when the line has a character the app's font lacks."""
    _fonts()
    name = "DeckHead" if head else "Deck-Bold" if bold else "Deck"
    if all(ord(ch) in _cover[name] for ch in str(text)):
        return name
    return "Head" if head else "Body-Bold" if bold else "Body"


# mem100: the widths are kept for one deck's making only (R35: a deck is laid out several times over on the same words), then let go. Kept
# for the process's life they were never asked for again (another theme's words) and held the last 200,000 measures: every prefix a line
# was wrapped through and every cut a "…" was fitted by, at each size a box was tried at (22.7 MB left behind by one small deck, ~60 MB
# at the bound), between deploys
@functools.lru_cache(maxsize=200_000)
def _measure(text: str, size: float, bold: bool, head: bool) -> float:
    from reportlab.pdfbase import pdfmetrics
    _fonts()
    return pdfmetrics.stringWidth(text, "Head" if head else _face(text, bold), size) / 72


_making = [0]
_making_lock = __import__("threading").Lock()


@__import__("contextlib").contextmanager
def _one_deck():
    """mem100: a deck's making; when the last one being made is done, the widths measured for it are let go (results unchanged: a width
    is the font's, worked out again when next asked)."""
    with _making_lock:
        _making[0] += 1
    try:
        yield
    finally:
        with _making_lock:
            _making[0] -= 1
            if _making[0] == 0:
                _measure.cache_clear()


def _width(text: str, size: float, bold: bool = False, head: bool = False) -> float:
    """Width in inches of one line of text (headings in the widest serif, so a fitted heading fits in either file). Kept once measured
    (R35): a deck is laid out several times over (its pages, its tables' pages, the layout check), on the same words."""
    return _measure(str(text), size, bool(bold), bool(head))


def wrap(text: str, size: float, width: float, bold: bool = False, head: bool = False) -> list[str]:
    """Lines of at most `width`; a word wider than the line (a long link, a long name) is broken, never left sticking out."""
    lines, cur = [], ""
    for w in str(text).split():
        while _width(w, size, bold, head) > width and len(w) > 1:
            k = len(w) - 1
            while k > 1 and _width(w[:k], size, bold, head) > width:
                k -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:k])
            w = w[k:]
        nxt = f"{cur} {w}".strip()
        if cur and _width(nxt, size, bold, head) > width:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines or [""]


def _lh(size: float) -> float:
    return size * 1.25 / 72


def fit(paras: list[str], width: float, height: float, size: float, floor: float, bold=False, gap=0.35, head=False) -> float:
    """The largest size, from `size` down to `floor`, at which the paragraphs fit the box (line height 1.25)."""
    s = size
    while s > floor:
        lines = sum(len(wrap(p, s, width, bold, head)) for p in paras)
        if lines * _lh(s) + (len(paras) - 1) * gap * s / 72 <= height:
            return s
        s -= 0.5
    return floor


def fit_paras(paras: list[str], size: float, width: float, height: float, bold=False, head=False, gap=0.35, lines: int | None = None) -> list[str]:
    """The paragraphs cut to what the box holds at this size: whole lines, the last one ending in an ellipsis when cut. Both files draw
    this, so neither overflows its box."""
    out, used, count, room = [], 0.0, 0, height + 0.02

    def ending(text: str, n: int) -> str:            # the text cut to `n` lines with an ellipsis that still fits in them
        # R34 (GPT review of R31.9: summary-page qualifications ending "…one kind of…"): the whole sentences that fit, when one does
        kept = ""
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", str(text).strip()):
            nxt = f"{kept} {part}".strip()
            if len(wrap(nxt, size, width, bold, head)) > n:
                break
            kept = nxt
        if kept and kept[-1:] in ".!?":
            return kept
        got = wrap(text, size, width, bold, head)[:n]
        last = got[-1]
        while last and _width(last + "…", size, bold, head) > width:
            last = last[:last.rfind(" ")] if " " in last else last[:-1]
        # R40: never on a joining word ("Online retailers / and…"), while a word is left on its line
        cut = " ".join(got[:-1] + [last])
        return (_no_joiner(cut) or cut).rstrip(",;:. ") + "…"

    for k, p in enumerate(paras):
        got = wrap(p, size, width, bold, head)
        keep = 0
        for _ in got:
            need = _lh(size) + (gap * size / 72 if k and not keep else 0)
            if used + need > room or (lines is not None and count >= lines):
                break
            keep, used, count = keep + 1, used + need, count + 1
        if keep < len(got):
            if keep:
                out.append(ending(p, keep))
            elif out:
                out[-1] = ending(out[-1], len(wrap(out[-1], size, width, bold, head)))
            break
        out.append(p)
    return out


_SENT_END = re.compile(r"(?<![A-Z]\.)(?<!\b[A-Z])(?<!\bInc)(?<!\bINC)(?<!\bCorp)(?<!\bLtd)(?<!\bCo)(?<!\bPvt)(?<!\bNo)(?<!\bSt)(?<!\bDr)"
                       r"(?<!\bvs)(?<!\bU\.S)[.!?](?= )")


def sentences(text: str, limit: int) -> str:
    """Whole sentences up to `limit` characters: never stops mid-sentence."""
    text = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", text or "")).strip()
    cut = text[:limit]
    if len(text) <= limit and text[-1:] in ".!?":
        return text
    # r63e (the live R62 Railroads deck: C.H. Robinson's line printed as "C.H. Robinson Worldwide, Inc.", its sentence ended at "Inc."): a
    # full stop after a legal form or an initial ends no sentence
    end = max((m.start() for m in _SENT_END.finditer(cut)), default=-1)
    if len(text) <= limit:                   # short: drop only a trailing half-sentence ("…East and Africa. It is")
        return text[:end + 1] if end > 0 else text
    if end > 0:                              # R35: the whole sentences that fit, however few (never a second one cut to "…monoclonal…")
        return cut[:end + 1]
    more = re.search(r"[.!?](?=\s|$)", text[limit:int(limit * 1.5)])
    if more:                                 # one sentence a little over the limit is said whole
        return text[:limit + more.end()]
    return _no_joiner(cut[:cut.rfind(" ")] if " " in cut else cut) + "…"


_CLAUSE_END = re.compile(r"[,;:](?=\s)|\s[–—-](?=\s)|\s(?=\()|(?<=\))(?=\s)")
_CLAUSE_LEAD = re.compile(r"\s(?:and|or|which|that|who|where|while|including|such as|as well as|along with|with|through|across|for)\s", re.I)


def whole_clause(text: str, limit: int) -> str:
    """A description for a table cell (m2, live R32 decks: "…(technical grade and formulations)…", "…aero-engines, avionics…"): the whole
    sentences that fit `limit` characters, as sentences() keeps them; where the first sentence alone is longer, its whole clauses that
    fit, the trailing clause dropped at the last comma, semicolon, colon, dash, bracket or joining word ("and", "including", "which"),
    with no ellipsis and no bracket left open."""
    got = sentences(text, limit)
    if not got.endswith("…"):
        return got
    text = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", text or "")).strip()
    cut = text[:limit + 1]

    def closed(t: str) -> str:
        t = _no_joiner(t)
        while t.count("(") > t.count(")"):               # a bracket the cut left open goes with the clause it opened
            t = _no_joiner(t[:t.rfind("(")])
        # deck101 (the live R99 Alcoholic beverages deck: "… one of the leading alcoholic beverages manufacturers in India engaged", the
        # sentence cut after a word that needs what follows it, and no ellipsis): such a word goes with the clause it opened
        while _DANGLING.search(t) and len(_DANGLING.sub("", t)) >= 24:
            t = _no_joiner(_DANGLING.sub("", t))
        return t.rstrip(" ,;:-–—(")
    least = max(24, int(limit * 0.4))
    for at in sorted({m.start() for rx in (_CLAUSE_END, _CLAUSE_LEAD) for m in rx.finditer(cut)}, reverse=True):
        kept = closed(text[:at])                         # the latest place a clause ends, or a new one is joined on
        if re.match(r"\s*(?:and|or)\s", text[at:], re.I) and re.search(r"\s(?:and|or|&)\s+[A-Za-z-]+$", kept):
            kept = closed(re.sub(r"\s(?:and|or|&)\s+[A-Za-z-]+$", "", kept))      # "…properties and Management [and Hospitality…]": the pair goes together
        if len(kept) >= least:
            return kept
    return closed(got[:-1])


_DANGLING = re.compile(r"\s+(?:engaged|involved|focused|located|based|headquartered|used|known|specialis(?:ed|ing)|specializ(?:ed|ing)|primarily|"
                       r"mainly|principally|predominantly|largely|operating|is|are|was|were|being|has|have|which|that|who)$", re.I)
_JOINER = re.compile(r"[\s,;:(–-]+(?:and|or|of|the|a|an|for|in|to|with|by|on|at|from|its|their|&)$", re.I)


def _no_joiner(text: str) -> str:
    """A cut text never ends on a joining word ("Pharma and…", "listed as…" stays; "of the…" doesn't): the words before it."""
    text = text.rstrip(" ,;:-–(")
    while _JOINER.search(text):
        text = _JOINER.sub("", text).rstrip(" ,;:-–(")
    return text


def clip(text: str, size: float, width: float, lines: int, bold=False, head=False) -> str:
    """At most `lines` lines of text at this size and width, ending in an ellipsis when cut."""
    got = wrap(text, size, width, bold, head)
    if len(got) <= lines:
        return str(text)
    # R34 (GPT review of R31.5: descriptions ending mid-thought): the whole sentences that fit, when at least one does; an ellipsis only then
    parts, kept = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", str(text).strip()), ""
    for p in parts:
        nxt = f"{kept} {p}".strip()
        if len(wrap(nxt, size, width, bold, head)) > lines:
            break
        kept = nxt
    if kept and kept[-1:] in ".!?":
        return kept
    return (fit_paras([str(text)], size, width, lines * _lh(size), bold, head) or [""])[0]


def said_whole(text: str, size: float, width: float, most: int) -> str:
    """deck171 (the owner, 11 Dec: a layer's "What it does" line cut mid-sentence with "…"): the whole sentences of `text` that fit `most`
    lines, and the first sentence whole however many lines it takes: never part of a sentence, never an ellipsis."""
    got = clip(text, size, width, most)
    if not got.endswith("…"):
        return got
    return re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", str(text).strip())[0]


def _cr(v) -> str:
    if v is None:
        return "–"
    digits = f"{abs(v):.0f}"          # Indian grouping: 12,34,567
    if len(digits) > 3:
        last3, rest = digits[-3:], digits[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        digits = ",".join(parts + [last3])
    return (MINUS if v < 0 and digits.strip("0,") else "") + digits      # a tiny loss rounds to 0, never "-0"; the real minus (LIVE7A-014)


# a spreadsheet number format for Indian grouping: 1,23,45,678 from a crore, 1,23,456 from a lakh (DD-053)
INDIAN_FORMAT = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0"


def _plain(x, k: int, dp: int) -> str:
    """A figure divided by `k` to `dp` decimals with Western grouping; one that rounds to zero never prints as "-0"."""
    if x is None:
        return "–"
    text = f"{x / k:,.{dp}f}"
    return text.lstrip("-") if float(text.replace(",", "")) == 0 else text.replace("-", MINUS)


def cap_inr(cr: float) -> str:
    """A market value in crore as the company page writes it ("₹16.1 lakh cr", "₹4,512 cr"): DD-053's cover tile said
    "₹16.10 lakh cr" and wrapped, beside "₹16.1" on the page."""
    from .intel.grounding import crore_text
    return crore_text(cr)


MINUS = "−"                                 # one minus sign in every figure (the real one), never a hyphen beside it


def _pc(v, signed=False) -> str:
    """12.3%, −4.0% (signed: +12.3%); a figure that rounds to zero has no sign."""
    if v is None:
        return "–"
    # r69e (LIVE13A-010, the live Semiconductors deck p.8: "Semiconductor equipment 18.3%" in the headline over its own table row "18.2%"):
    # one rounding for every figure, a half up as the sentences' (theme_data.f1), never Python's half-to-even of the float
    text = f1(abs(v))
    neg = v < 0 and float(text) != 0
    sign = MINUS if neg else '+' if signed and float(text) != 0 else ''
    if float(text) >= 1000:          # deck101 (the live R99 decks: "+4520.4%", "−7026.0%"): thousands set apart, as every other figure's are
        whole, _, dec = text.partition(".")
        text = f"{int(whole):,}" + (f".{dec}" if dec else "")
    return f"{sign}{text}%"


_SCALE_WORDS = (("lakh cr", "lakh crore"), ("tn", "trillion"), ("bn", "billion"), ("cr", "crore"), ("m", "million"))


def units_shown(cells, unit: str) -> str:
    """r69e (LIVE13A-010: "in $ million" over cells printed "$17.3 bn"): the units a table's amounts are printed in, read off the cells
    themselves ("$ billion", "$ million and $ billion"); the filing's unit when no cell shows one."""
    sym = "₹" if "₹" in str(unit) else (str(unit).split()[0] if str(unit).split() else "")
    got = []
    for x in cells:
        m = re.search(r"\d\s*(lakh cr|tn|bn|cr|m)$", str(x or "").replace("\u00a0", " ").strip())
        if m:
            word = dict(_SCALE_WORDS)[m.group(1)]
            if word not in got:
                got.append(word)
    if not got:
        return unit
    order = ["million", "crore", "billion", "lakh crore", "trillion"]
    return " and ".join(f"{sym} {w}" for w in sorted(got, key=order.index))


def _pcw(v, whole: bool) -> str:
    """An EBITDA margin as precise as it is filed: whole points print as 13%, never 13.0% (the owner, 7 Nov: false precision); a median of
    two whole points keeps its half (16.5%)."""
    if v is None or not whole:
        return _pc(v)
    return _pc(v).replace(".0%", "%")


def _chg(v) -> str:
    """A change as the theme page writes it: +12.3%, −4.0% (the real minus); one that rounds to zero is 0.0%."""
    return _pc(v, signed=True)


def _times(v, dp: int = 1) -> str:
    """2.4x, −0.35x; a multiple that rounds to zero has no sign ("0.00x", never "−0.00x" or "-0.00x")."""
    if v is None:
        return "–"
    text = f"{abs(v):.{dp}f}"
    return f"{MINUS if v < 0 and float(text) != 0 else ''}{text}x"


def _pts(v) -> str:
    """A change in points, the sign from the rounded figure: a change that rounds to zero is "0.0 pts", never "+0.0" or "−0.0"."""
    if v is None:
        return "–"
    text = f"{abs(v):.1f}"
    return f"{'' if float(text) == 0 else '+' if v > 0 else MINUS}{text} pts"


def _med(s, f=lambda v: _pc(v)) -> str:
    # deck162 (the owner, 10 Dec: the NBFC deck's "EBITDA margin 7.6% (1)", "ROCE 9.1% (1)" and "EV/EBITDA 56.5x, 1 company" said as the theme's
    # medians): a median of fewer than MIN_BASE companies is never said, in every table and chart that prints one
    if not s or (isinstance(s.get("n"), int) and s["n"] < MIN_BASE):
        return "–"
    return f(s["median"])


def _span(s, f=lambda v: _pc(v)) -> str:            # LIVE7A-014: the real minus ("-14.1% to 23.6%" beside "−11% to 25%")
    if not s:
        return "–"
    if s["min"] == s["max"]:
        return f(s["min"])
    lo, hi = f(s["min"]), f(s["max"])
    # d1 (the live R41 decks: "Range −3.6% to 36%"): both ends of a range at one precision; a whole end beside a decimal one gets its ".0"
    dec = lambda t: re.search(r"\d\.\d", t)      # noqa: E731
    if bool(dec(lo)) != bool(dec(hi)):
        lo, hi = (re.sub(r"(\d)(%|x)$", r"\1.0\2", t) if not dec(t) else t for t in (lo, hi))
    return f"{lo} to {hi}"


def _day(iso) -> str:
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return str(iso or "–")


def _month(iso) -> str:
    """A quarter or month as people write it ("Sep 2026"), from "2026-09-30" or "2026-09"; anything else as it is."""
    m = re.match(r"^(\d{4})-(\d{2})", str(iso or ""))
    if not m or not 1 <= int(m.group(2)) <= 12:
        return str(iso or "–")
    return f"{date(2000, int(m.group(2)), 1).strftime('%b')} {m.group(1)}"


def quarter_end(iso) -> str:
    """deck181 (RC7, the live decks: Persistent's stake "in the quarter to Oct 2026", KPI Green's "quarter to Dec 2026" dated 2 Dec 2026):
    the quarter a shareholding pattern is of: its own day when that is a quarter's end (31 Mar, 30 Jun, 30 Sep, 31 Dec), else the last
    quarter's end before it (a pattern filed on 26 Oct is of the quarter to Sep). Anything that is no day, as it is."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return str(iso or "")
    ends = [date(d.year, 3, 31), date(d.year, 6, 30), date(d.year, 9, 30), date(d.year, 12, 31)]
    if d in ends:
        return d.isoformat()
    return max([e for e in ends if e < d] or [date(d.year - 1, 12, 31)]).isoformat()


def _numeric(s) -> bool:
    """A figure cell, or one of the states that stand in a figure's place (R27, metric_registry: "–", "n/a", "n.c."), so its column aligns right."""
    return isinstance(s, str) and bool(re.match(r"^[+\-–−₹$]?\s?[\d.,]+", s.strip())) or s in ("–", "n/a", "n.c.")


def _short_link(url: str) -> str:
    try:
        u = urlparse(url)
        name = u.path.rstrip("/").split("/")[-1]
        return f"{(u.hostname or '').replace('www.', '')}/…/{name[:22]}" if name else (u.hostname or url)
    except ValueError:
        return url[:50]


def _n(k: int, one: str, many: str | None = None) -> str:
    return f"{k:,} {one if k == 1 else (many or one + 's')}"


# ---------- the slides, described once ----------
class Slide:
    """`kind`: "cover" (dark, the deck's first), "section" (dark, a part's opening: its number, its one line and what it holds) or
    "content". `subtitle` is the slide's takeaway: the one thing it shows, under the title."""

    def __init__(self, title: str, subtitle: str | None = None, dark: bool = False, eyebrow: str | None = None, kind: str | None = None):
        self.title, self.subtitle, self.dark, self.blocks = title, subtitle, dark, []
        self.kind = kind or ("cover" if dark else "content")
        self.eyebrow = eyebrow
        self.part, self.contents = "", []       # a section slide's number and [(title, page)]

    def add(self, kind: str, box: tuple, **kw):
        self.blocks.append({"kind": kind, "box": box, **kw})
        return self


IST = timezone(timedelta(hours=5, minutes=30))


def market_tz(region: str | None):
    """r60b (LIVE9A-005): the timezone a deck dates itself in: its market's (New York for a US theme, India's otherwise)."""
    if region == "US":
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/New_York")
    return IST


def price_dates_note(v: dict) -> str:
    """r60b (LIVE9A-005, the live R59 Semiconductors deck: cover "Prices as of 16 Nov 2026", p.3 "P/E ... prices at the 13 Nov 2026 close"):
    the cover's price date with the close the deck's multiples are on, when that is another day: "P/E at the 13 Nov 2026 close";
    "" when they are the same day."""
    val = (v.get("sections") or {}).get("valuation") or {}
    day, asof = str(val.get("price_at") or "")[:10], str(v.get("as_of") or "")[:10]
    return f"P/E at the {_day(day)} close" if day and asof and day != asof else ""


def plan(v: dict, now: datetime | None = None) -> tuple[list[Slide], str]:
    """The deck's slides for one deep-dive view, and the footer line (dated in IST, as the page is: after 5:30 AM IST the UTC
    date is a day behind, R20-016)."""
    name, sym = v["name"], v["symbol"]
    n = v["numbers"]
    years = [y for y in n["years"] if y.get("sales") is not None]
    us = v.get("region") == "US" or (n.get("unit") or "").startswith("$")
    unit = n.get("unit") or ("$ million" if us else "₹ crore")      # a foreign filer's own currency: "CAD million"
    bank = bool(n.get("bank"))
    today = (now or datetime.now(timezone.utc)).astimezone(IST).strftime("%d %b %Y")
    footer = f"{name} ({sym}) · Deep dive · {today}"
    month = date(2000, int(n.get("fye") or 3), 1).strftime("%B")
    amt = lambda x: "–" if x is None else money(x, unit)  # noqa: E731
    eb = lambda part: f"{name} · {part}"  # noqa: E731

    def fig_for(values):                     # each chart and table picks its unit, exact to within 1% (see scale_for)
        k, label, dp = scale_for(values, us, unit)
        if k == 1 and not us:
            return k, label, _cr
        return k, label, (lambda x: _plain(x, k, dp))

    snap = v.get("snapshot") or {}
    vv = v.get("valuation") or {}
    group = ((v.get("checklist") or {}).get("industry") or {}).get("group")
    if vv.get("short"):
        val = (vv["short"], "–" if vv.get("value") is None else f"{vv['value']:.1f}×")
    elif group in ("lender", "insurer", "holding"):
        val = ("P/B", "–" if snap.get("pb") is None else f"{snap['pb']:.1f}")
    else:
        val = ("P/E", "–" if snap.get("pe") is None else f"{snap['pe']:.1f}")
    ret = ("ROE", _pc(snap.get("roe"))) if bank else ("ROCE", _pc(snap.get("roce")))
    lev = (("Dividend yield", _pc(snap.get("div_yield"))) if bank
           else ("Debt / equity", "–" if snap.get("debt_equity") is None else f"{snap['debt_equity']:.2f}"))
    cap = snap.get("market_cap_cr")              # the market value is in dollars whatever the filings' currency
    tiles = [("Market cap", ("Unavailable" if snap.get("cap_note") else "–") if cap is None else money(cap, "$ million") if us else cap_inr(cap)), val, ret, lev,
             ("Sales growth, 3y", _pc(n["growth"].get("sales_cagr_3y"), True)),
             ("Profit growth, 3y", _pc(n["growth"].get("profit_cagr_3y"), True))]
    slides: list[Slide] = []

    # 1. title
    s = Slide(name, f"{'US' if us else 'NSE'}: {sym} · Company deep dive", dark=True)
    # the cover's description is the company page's first paragraph (`cover`, DD-053), else the deep dive's profile
    s.add("text", (M, 2.75, 9.4, 2.15), paras=[sentences(v.get("cover") or v.get("about") or "", 430)], size=16, floor=12, color=ON_DARK)
    s.add("stats", (M, 5.15, CW, 1.25), items=tiles, dark=True)
    s.add("text", (M, 6.62, CW, 0.3), paras=[f"Prepared {today} with StratLab. {DISCLAIMER}"], size=10, floor=10, color=DARK_MUTED)
    slides.append(s)

    # 2. at a glance
    cl = v.get("checklist") or {}
    card = v.get("card") or {}
    s = Slide("At a glance", "The numbers that frame everything after this slide", eyebrow=eb("At a glance"))
    s.add("stats", (M, 1.75, CW, 1.25), items=tiles)
    left = []
    if cl.get("counts"):
        c = cl["counts"]
        left.append(("Investor checklist", f"{c.get('pass', 0)} of {sum(c.values())} meet the threshold",      # the big figure short, the full count below
                     [counts_line(c)] + [f"Outside: {x['label']}" for x in cl.get("checks", []) if x["state"] == "fail"][:3]))
    if card.get("rows"):
        checked = card["met"] + card["missed"]
        left.append(("Management report card", f"{card['met']} of {checked} targets met" if checked else "Nothing to settle yet",
                     [f"{card.get('unchecked', 0)} targets can't be checked from the numbers"] if card.get("unchecked") else []))
    why = vv.get("why") or "Most businesses are compared on price to earnings."
    left.append((f"How it's valued: {val[0]}", val[1], [sentences(why, 230)]))
    s.add("cards", (M, 3.3, CW, 3.45), items=[{"title": t, "value": x, "lines": ls} for t, x, ls in left], cols=len(left), fill=True, size=16)
    slides.append(s)

    # 3. sales and profit
    if years:
        # sales and profit side by side, each on its own scale: on one axis a profit a tenth of sales was a row of slivers
        # (DD-053); Indian figures grouped the Indian way, as the tables are
        sales_name = "Revenue" if bank else "Sales"
        ks, word_s, _ = fig_for([y["sales"] for y in years])
        kp, word_p, _ = fig_for([y["profit"] for y in years if y["profit"] is not None])
        g = n["growth"]
        msg = (f"{sales_name} grew {_pc(g.get('sales_cagr_3y'), True)} a year over three years, net profit {_pc(g.get('profit_cagr_3y'), True)}"
               if g.get("sales_cagr_3y") is not None and g.get("profit_cagr_3y") is not None else "Each on its own scale")
        s = Slide(f"{sales_name} and net profit", f"{msg}; financial years ending {month}", eyebrow=eb("Numbers"))
        cats = company_deck.year_cats([y["year"] for y in years], 4.3)      # cdeck186: whole on one line, never "FY2 017" or "Sep 201 7"
        s.add("columns", (M, 1.75, 4.3, 5.05), cats=cats, inr=not us,
              series=[(f"{sales_name} ({word_s})", [y["sales"] / ks for y in years], BLUE)])
        s.add("columns", (M + 4.5, 1.75, 4.3, 5.05), cats=cats, inr=not us,
              series=[(f"Net profit ({word_p})", [None if y["profit"] is None else y["profit"] / kp for y in years], ORANGE)])
        s.add("stack", (9.75, 1.85, W_IN - M - 9.75, 4.9), items=[      # cdeck186: a lender's says revenue, as its chart does
            (f"{sales_name} growth a year, 3 years", _pc(g.get("sales_cagr_3y"), True)), (f"{sales_name} growth a year, 5 years", _pc(g.get("sales_cagr_5y"), True)),
            ("Profit growth a year, 3 years", _pc(g.get("profit_cagr_3y"), True)), ("Profit growth a year, 5 years", _pc(g.get("profit_cagr_5y"), True))])
        slides.append(s)

    # 4. the last eight quarters
    q = n.get("quarters") or []
    if q:
        _, word, figq = fig_for([x for r in q[-8:] for x in (r["sales"], r["profit"])])
        down = sum(1 for r in q[-8:] if (r.get("sales_yoy") or 0) < 0)
        s = Slide(company_deck.quarters_title(len(q[-8:])), f"Sales and profit in {word}; growth on the same quarter a year before"
                  + (f"; sales were below a year before in {_n(down, 'quarter')}" if down else ""), eyebrow=eb("Numbers"))
        rows = [[r["quarter"], figq(r["sales"]), _pc(r["sales_yoy"], True), _pc(r["opm"]), figq(r["profit"])] for r in q[-8:]]
        tint = {(i, 2): DOWN for i, r in enumerate(q[-8:]) if (r.get("sales_yoy") or 0) < 0}
        head, widths = ["Quarter", "Revenue" if bank else "Sales", "vs a year ago", "Financing margin" if bank else "EBITDA margin", "Net profit"], [2, 2, 1.6, 1.8, 2]
        head, rows, widths = company_deck.without_empty(head, rows, widths)     # cdeck186: no column of dashes (a lender's margin, not filed)
        s.add("table", (M, 1.75, CW, 5.0), head=head,     # before depreciation (DD-052)
              rows=rows, widths=widths, colors=tint)
        slides.append(s)

    # 5. capex and cash (not for lenders: capex and free cash flow don't describe a bank)
    if years and not bank:
        recent = list(reversed(years))[:8]
        _, word, figc = fig_for([x for y in recent for x in (y["sales"], y["capex"], y["cfo"], y["fcf"], y["debt"])])
        s = Slide("Capex and cash", ("Capex as reported in the cash flow statement" if n.get("capex_reported") else
                                     "Capex estimated from the balance sheet: the rise in fixed assets and work in progress, plus depreciation")
                  + f". {word}.", eyebrow=eb("Numbers"))
        rows = [[y["year"], figc(y["sales"]), figc(y["capex"]), _pc(y["capex_pct_sales"]), figc(y["cfo"]), figc(y["fcf"]), figc(y["debt"])]
                for y in recent]
        tint = {(i, 5): DOWN for i, y in enumerate(recent) if (y.get("fcf") or 0) < 0}
        s.add("table", (M, 1.75, CW, 5.0), head=["Year", "Sales", "Capex", "Capex / sales", "Cash from operations",
                                                 "Free cash flow", "Debt"], rows=rows, widths=[1.4, 1.6, 1.6, 1.4, 2, 1.8, 1.6], colors=tint)
        slides.append(s)

    reads = v.get("reads") or {}
    b, p = reads.get("business"), reads.get("plans")
    # 6. business model
    if b:
        s = Slide("Business model", "From the company's investor presentation and annual report", eyebrow=eb("The business"))
        segs = [x for x in b.get("segments") or [] if x.get("share_pct") is not None]
        tw = 6.6 if segs else CW
        s.add("text", (M, 1.75, tw, 2.1), paras=[sentences(b.get("summary") or "", 600)], size=16, floor=12)
        if segs:
            s.add("hbars", (7.6, 1.7, W_IN - M - 7.6, 2.2), cats=[x["name"] for x in segs[:6]], vals=[x["share_pct"] for x in segs[:6]],
                  title="Share of revenue, %", fmt="pct0")
        cols = [("Customers", [b["customers"]] if b.get("customers") else []), ("What drives revenue", b.get("drivers", [])[:4]),
                ("Risks it names", b.get("risks", [])[:4])]
        s.add("cards", (M, 4.1, CW, 2.7), items=[{"title": t, "lines": ls} for t, ls in cols if ls], cols=3, bullets=True, fill=True, size=15)
        slides.append(s)

    # 7. the industry's own operating measures
    ms = (b or {}).get("measures") or []
    if ms:
        s = Slide(f"{b.get('industry') or 'Operating'} measures", "As the company states them, with the period and the change", eyebrow=eb("The business"))
        s.add("cards", (M, 1.75, CW, 5.0), cols=3, items=[
            {"title": m["name"], "value": m["value"],
             "lines": [" · ".join(x for x in (m.get("period"), m.get("change")) if x)]
             + ([f"{m['source']['title'][:40]}, {m['source']['at'][:10]}"] if m.get("source") else [])} for m in ms[:6]])
        slides.append(s)

    # 8. capex and growth plans
    if p and (p.get("capex") or p.get("outlook")):
        s = Slide("Capex and growth plans", "In management's own words, from the presentations and calls", eyebrow=eb("The business"))
        items = [{"title": c["what"], "value": " · ".join(x for x in (c.get("amount"), c.get("size")) if x) or None,
                  "pill": (c["status"], UP if c["status"] in ("done", "under way") else MUTED),
                  "lines": [x for x in (c.get("timeline") and f"When: {c['timeline']}",
                                        c.get("source") and f"{c['source']['title'][:40]}, {c['source']['at'][:10]}") if x]}
                 for c in (p.get("capex") or [])[:6]]
        # cdeck186: a quote stored cut mid-word ("…and you d") is said to its last whole sentence
        items += [{"title": "Outlook", "lines": [f"“{company_deck.whole_quote(o.get('quote') or o['statement'])}”"]} for o in (p.get("outlook") or [])[:6 - len(items)]]
        s.add("cards", (M, 1.75, CW, 5.0), items=items, cols=3 if len(items) > 4 else 2, fill=len(items) <= 3, size=16)
        slides.append(s)

    # 9. management report card
    if card.get("rows"):
        checked = card["met"] + card["missed"]
        s = Slide("Management report card", (f"{card['met']} of {checked} targets that the numbers can settle were met" if checked
                                             else "What management said on past calls, and whether the numbers can settle it"), eyebrow=eb("Management"))
        s.add("stats", (M, 1.75, CW, 1.05), items=[("Met", str(card["met"])), ("Missed", str(card["missed"])),
                                                  ("Not due yet", str(card.get("pending", 0))), ("Can't check", str(card.get("unchecked", 0)))])
        rows, tint = [], {}
        for i, r in enumerate(card["rows"][:8]):
            fmt = amt if r["metric"] == "capex" else (lambda x: f"{x:g}%")
            tgt = "–" if r["low"] is None else fmt(r["low"]) + (f"–{fmt(r['high'])}" if r.get("high") is not None else "")
            label, color = STATE[r["result"]]
            rows.append([r["what"], r.get("period") or "–", tgt, "–" if r["actual"] is None else fmt(r["actual"]), label, r["said_at"][:10]])
            tint[(i, 4)] = color
        s.add("table", (M, 3.0, CW, 3.8), head=["What they said", "For", "Target", "Actual", "Result", "Said on"],
              rows=rows, widths=[5, 1, 1.5, 1.4, 1.4, 1.5], colors=tint)
        slides.append(s)

    # 10. investor checklist: every row, over as many slides as it takes (table_pages never drops one)
    if cl.get("checks"):
        c = cl["counts"]
        ind = (cl.get("industry") or {}).get("label")
        checks = cl["checks"]
        head, widths = ["Area", "Check", "Value", "Result"], [1.5, 4.0, 3.2, 1.9]      # cdeck186: the result on one line
        rows = [[x["group"], x["label"], company_deck.check_value(x), STATE[x["state"]][0]] for x in checks]
        pages = table_pages(head, rows, widths, CW, 5.05, most=16)
        base = 0
        for pg, chunk in enumerate(pages):
            s = Slide("Investor checklist" + (f" ({pg + 1} of {len(pages)})" if len(pages) > 1 else ""),
                      counts_line(c) + (f" · rules for: {ind}" if ind and ind != "General" else ""), eyebrow=eb("Investor checklist"))
            tint = {(i, 3): STATE[checks[base + i]["state"]][1] for i in range(len(chunk))}
            s.add("table", (M, 1.75, CW, 5.05), head=head, rows=chunk, widths=widths, colors=tint, numeric=[False, False, False, False])
            base += len(chunk)
            slides.append(s)

    # 11. say what's missing, so a deck without document reads isn't mistaken for a complete one
    if not b or not card.get("rows"):
        missing = []
        if not b:
            missing.append("The business model, the industry's own measures and the capex plans: press Read the documents.")
        if not card.get("rows"):
            missing.append("The management report card: press Check past calls.")
        s = Slide("Not in this deck yet", "These come from the company's own presentations and calls, not read yet for this company", eyebrow=eb("Still to read"))
        still = {"title": "Still to read", "lines": missing}
        ch = min(2.4, max(1.0, card_height(still, CW, True)))          # cdeck186: the note right under its card, not half a page below
        s.add("cards", (M, 1.85, CW, ch), items=[still], cols=1, bullets=True)
        s.add("text", (M, 1.85 + ch + 0.3, CW, 0.6), paras=["Press those buttons on the company's deep dive page, then download the deck again."],
              size=15, floor=12, color=MUTED)
        slides.append(s)

    company_deck.weave(slides, v, eb)       # cdeck186: what the company page shows besides the deep dive (price, holders, peers, events…)

    # 12. sources
    docs = v.get("documents") or []
    s = Slide("Sources", "Numbers: the company's reported annual and quarterly results. "
              + ("Filings: the company's reports to the SEC (10-K, 10-Q and 8-K)." if us else "Filings, presentations and call transcripts: the exchange (NSE)."),
              eyebrow=eb("Sources"))
    if docs:
        s.add("table", (M, 1.75, CW, 4.45), head=["Filed", "Document", "Link"],
              rows=[[x["at"][:10], x["title"], {"text": company_deck.link_text(x["url"]), "url": x["url"]}] for x in docs[:9]],     # cdeck186: no "…"
              widths=[1.3, 6.2, 4.6], numeric=[False, False, False])
    s.add("text", (M, 6.35, CW, 0.45), paras=[DISCLAIMER + " The AI reads can miss or misread things: check the source "
                                              "document before relying on a point."], size=12, floor=11, color=MUTED)
    slides.append(s)
    placeholder_cells(slides)              # deck89: the theme deck's rule for a median of too few companies, here too
    return slides, footer


# ---------- layout shared by both files ----------
def card_height(it: dict, cw: float, bullets: bool = False, size: float = 13) -> float:
    """How tall a card must be to show its title, value and lines at their full size."""
    iw = cw - 0.5
    tw = iw - (1.3 if it.get("pill") else 0)
    hh = 0.22 + 0.3 * len(wrap(clip(it["title"], 13, tw, 2, True), 13, tw, True)) + 0.12
    if it.get("value"):
        hh += len(wrap(it["value"], 22, iw, head=True)) * _lh(22) + 0.12
    lines = [("• " if bullets else "") + str(x) for x in it.get("lines") or [] if x]
    if lines:
        hh += sum(len(wrap(t, size, iw)) for t in lines) * _lh(size) + (len(lines) - 1) * 0.35 * size / 72
    if it.get("note"):
        hh += 0.12 + len(wrap(it["note"], BODY_MIN, iw)) * _lh(BODY_MIN)
    return hh + 0.28


def card_boxes(b: dict) -> list[tuple]:
    """(x, y, w, h) of each card: rows only as tall as their fullest card needs, within the block's box."""
    x, y, w, h = b["box"]
    items, gap = b["items"], 0.25
    if not items:
        return []
    cols = max(1, min(b.get("cols", 3), len(items)))
    rows = (len(items) + cols - 1) // cols
    cw, room = (w - gap * (cols - 1)) / cols, (h - gap * (rows - 1)) / rows
    out, yy = [], y
    for r in range(rows):
        row = items[r * cols:(r + 1) * cols]
        rh = min(room, max(max(card_height(it, cw, b.get("bullets")) for it in row), 1.0))
        if b.get("fill"):
            rh = room
        for i in range(len(row)):
            out.append((x + i * (cw + gap), yy, cw, rh))
        yy += rh + gap
    return out


def whole_lines(items: list[dict], box: tuple, cols: int, bullets: bool = False) -> list[dict]:
    """Cards whose lines all show in full at the smallest body size (R21: a findings card cut mid-sentence with an ellipsis): while a card
    doesn't fit its share of the box, its last line gives way, a whole sentence at a time."""
    items = [dict(it, lines=list(it.get("lines") or [])) for it in items]
    if not items:
        return items
    x, y, w, h = box
    cols = max(1, min(cols, len(items)))
    rows = (len(items) + cols - 1) // cols
    cw, room = (w - 0.25 * (cols - 1)) / cols, (h - 0.25 * (rows - 1)) / rows
    for it in items:
        while len(it["lines"]) > 1 and card_height(it, cw, bullets, BODY_MIN) > room:
            it["lines"].pop()
        # n1 (the outside review of the live R33 decks: three findings cards of one sentence still ended "…"): a card's one line that still
        # doesn't fit loses whole parts from its end (a sentence, a "; " clause, a part after ", " or " and "), never part of a word
        while it["lines"] and card_height(it, cw, bullets, BODY_MIN) > room:
            got = _shorter(it["lines"][-1])
            if not got:
                break
            it["lines"][-1] = got
    return items


def fit_chars(text: str, size: float, width: float) -> str:
    """One line no wider than `width`: characters dropped from the end, with an ellipsis."""
    if _width(text, size) <= width:
        return text
    full = text
    while text and _width(text + "…", size) > width:
        text = text[:-1]
    # R34 (GPT review of R31.5: "Semiconductor equipm…", "Defence syst…"): cut at the last whole word when one fits, never mid-word
    if text and len(text) < len(full) and full[len(text)].isalnum() and " " in text.strip():
        text = text[:text.rstrip().rfind(" ")]
        # never end on a joining word ("Pharma and…"): drop it while a word is left before it
        while re.search(r"\s(?:and|or|of|the|for|in|to|with|&)\s*$", text, re.I) and " " in text.strip():
            text = re.sub(r"\s+\S+\s*$", "", text)
    return text.rstrip(" ,;:-–(") + "…"


# R35 (the owner's review of the R31.11 decks: "Component…", "Tyre…", "Mahindra & Mahindra…" down every table and chart): a name that
# doesn't fit is said shorter, whole, before any of it is cut. Generic: no list of names, only the words every such name can lose.
# R38: and the legal endings of companies listed outside India and the US ("NXP Semiconductors N.V.", "Siemens AG", "Banco Santander, S.A."),
# in capitals only, so no English word is taken for one
_LEGAL_TAIL = re.compile(r"[\s,]+(?:ltd|limited|inc|incorporated|corp|corporation|co|company|plc|llc|"
                         r"(?-i:N\.?V|S\.?A|S\.?E|A\.?G|S\.?p\.?A|GmbH|B\.?V|AB|ASA|Oyj|KGaA|Tbk|Bhd|L\.?P))\.?$", re.I)
_KIND_TAIL = re.compile(r"\s+(?:makers?|manufacturers?|companies|providers?|producers?|suppliers?|operators?|businesses|firms|players)$", re.I)
_CORP_TAIL = re.compile(r"\s+(?:international|industries|enterprises|holdings|group|india)$", re.I)
_PAREN = re.compile(r"\s*\((?!\D*\d)[^()]*\)")
_LABEL_LIKE = re.compile(r"[^\W\d_][\w&'’.,()/+·:\- ]*$")


def label_forms(text: str, deep: bool = True) -> list[str]:
    """A label and its shorter ways of saying the same thing, longest first: "and" as "&", a company's legal ending left off ("Ltd",
    "Company Limited"), the kind of business left off a layer's name ("makers", "companies", "providers"), and (`deep`) a bracketed
    aside with no figure in it, then a name's last general word ("International", "Industries"). A figure, a sentence or a link has no shorter form."""
    text = str(text).strip()
    out = [text]
    if not _LABEL_LIKE.match(text) or len(text.split()) > 9 or re.search(r"[.!?] |\d[%x]|https?:", text):
        return out

    def add(t):
        t = t.strip(" ,;:-–&")
        if t and t != out[-1] and re.search(r"[^\W\d_]{2}", t):
            out.append(t)
    add(re.sub(r"\s+and\s+", " & ", out[-1]))
    t = out[-1]
    while _LEGAL_TAIL.search(t) and len(t.split()) > 1:
        t = _LEGAL_TAIL.sub("", t)
    add(t)
    if len(out[-1].split()) > 1:
        add(_KIND_TAIL.sub("", out[-1]))
    if deep:
        add(_PAREN.sub("", out[-1]))
        # deck177: a name's part before a spaced dash ("Property Share Investment Trust - PropShare Platina"), its whole first part
        head_ = re.split(r"\s[-–—]\s", out[-1])[0]
        if len(head_.split()) >= 3:
            add(head_)
        add(re.sub(r"^The\s+", "", out[-1]))
        t = _CORP_TAIL.sub("", out[-1])
        if len(t.split()) > 1 and t == _no_joiner(t):          # "Northfield Motherson International": the name without the last general word
            add(t)
    return out


def _distinct(given: list, short: list) -> list:
    """The shortened labels, with any two different names that came out the same given back in full (two layers are never one name)."""
    names = {}
    for g, t in zip(given, short):
        names.setdefault(t, set()).add(g)
    return [g if len(names[t]) > 1 else t for g, t in zip(given, short)]


def _holds(text: str, size: float, width: float, lines: int, bold: bool = False) -> bool:
    """Whether the text shows whole in this many lines of this width: every word on a line, none broken."""
    return all(_width(w, size, bold) <= width for w in text.split()) and len(wrap(text, size, width, bold)) <= lines


def short_label(text: str, size: float, width: float, lines: int = 1, bold: bool = False, tight: bool = False) -> str:
    """A label that fits `lines` lines of `width`, whole: as given when it fits, else its first shorter form that does (label_forms).
    `tight` (a one-line table row): a shorter form on one line before the name on two. Only a label no form of which fits is cut, at a
    whole word, with an ellipsis (the publication gate lists it)."""
    text = str(text)
    if _width(text, size, bold) <= width:
        return text
    if tight:
        for n in range(1, lines + 1):
            for t in label_forms(text, deep=n == lines):
                if _holds(t, size, width, n, bold):
                    return t
    else:
        for t in label_forms(text):
            if _holds(t, size, width, lines, bold):
                return t
    t = label_forms(text)[-1]
    rows, cur = [], ""
    for w in t.split():
        nxt = f"{cur} {w}".strip()
        if _width(nxt, size, bold) <= width:
            cur = nxt
        elif cur and len(rows) < lines - 1 and _width(w, size, bold) <= width:
            rows, cur = rows + [cur], w
        else:
            break
    else:
        return t
    rows = rows + [cur] if cur else rows
    while rows and _width(rows[-1] + "…", size, bold) > width:        # room for the ellipsis: whole words give way, never part of one
        rows[-1] = rows[-1][:rows[-1].rfind(" ")] if " " in rows[-1] else ""
        rows = [r for r in rows if r]
    kept = _no_joiner(" ".join(rows))
    if not kept:                               # one word wider than the line: nothing whole to keep
        kept = t.split()[0]
        while len(kept) > 1 and _width(kept + "…", size, bold) > width:
            kept = kept[:-1]
    return kept + "…"


def whole_headline(text) -> str:
    """deck177 (the live Alcoholic beverages deck: "... higher duties and licence fees planned from April... · 08 Dec 2026"): a source's
    headline that its outlet cut with an ellipsis, printed without it (and without a joining word left at its end): no ellipsis on any page."""
    # deck180 (the live Chemicals deck p.23 and its guide p.14: "... chemical sector faces feedstock, energy and export cost pre… · 09 Dec
    # 2026 · ET Chemicals"): the outlet's cut is found however it is written (the one character "…", three dots or more, spaced dots, an HTML
    # entity, an invisible character after it), and a lower-case word it cut mid-word ("pre") is dropped with it: the headline ends on its
    # last whole word ("from April..." keeps its name)
    import html
    t = "".join(ch for ch in html.unescape(str(text or "")) if not unicodedata.category(ch).startswith("C") or ch in "\t\n").strip()
    cut = HEADLINE_CUT.search(t)
    if cut:
        t = t[:cut.start()]
        if t and not t[-1].isspace() and " " in t.strip() and re.search(r"(?<![\w'’-])[a-z]+$", t):
            t = re.sub(r"\s*[a-z]+$", "", t)
    t = re.sub(r"\s*(?:\.\s?){2,}\.|\s*[…⋯]\s*", " ", t).strip()
    t = re.sub(r"\s{2,}", " ", t)
    return _no_joiner(t) or t


# deck181 (the live Chemicals deck after deck180: the outlet's headline stored as "... export cost pre.." with two dots, which no rule
# took for a cut and the text repair then printed as "pre…"): two dots or more at its end are a cut too
HEADLINE_CUT = re.compile(r"\s*(?:(?:\.\s?)+\.|[…⋯])+[\s.]*$")


def tile_note(note: str, size: float, width: float, room: float) -> str:
    """deck177: a tile's note in `room` inches of lines `width` wide, whole: as given where it fits, else a count's noun left off ("44
    companies with figures" -> "44 with figures"), else its last clauses left off (_shorter), else its shortest form, which its tile prints
    whole on the lines it takes."""
    def holds(t):
        return len(wrap(t, size, width)) * _lh(size) <= room + 1e-6
    forms = [str(note)]
    plain = re.sub(r"(?<![\w,])(\d[\d,]*) (?:compan(?:y|ies)|banks?|insurers?|lenders?) ", r"\1 ", forms[0])
    if plain != forms[0]:
        forms.append(plain)
    t = forms[-1]
    while True:
        t = _shorter(t)
        if not t:
            break
        forms.append(t)
    return next((f for f in forms if holds(f)), forms[-1])


def whole_label(text: str, size: float, width: float, lines: int = 1, bold: bool = False) -> str:
    """deck177 (the live Defence guide's "Precision aerospace components…", the Real estate deck's "Property Share Investment Trust…"): a
    label never cut: short_label's form where one fits its lines, else its shortest whole form (label_forms), on as many lines as it takes.
    Whoever draws it gives it the lines it wraps to."""
    got = short_label(text, size, width, lines, bold)
    if not got.endswith("…") or str(text).endswith("…"):
        return got
    return label_forms(str(text))[-1]


def _fit_columns(b: dict, widths: list[float], size: float = BODY_MIN) -> list[float]:
    """A one-line table's column widths, with the room a column doesn't use given to the columns whose cells don't fit on one line (R35:
    "Component…" beside a half-empty figure column): first to short cells (a figure, a date), then to names. The total is unchanged."""
    pad = 0.22
    strong = set(b.get("strong") or ())
    hard, full = [], []
    for c, (hd, w) in enumerate(zip(b["head"], widths)):
        one = _width(str(hd), size, True) + pad
        need = one if one <= w + 1e-6 else max((_width(x, size, True) for x in str(hd).split()), default=0) + pad
        short = long_ = need
        for i, r in enumerate(b["rows"]):
            if isinstance(r, dict) or c >= len(r):
                continue
            t = _cell_text(r[c])
            cw = _width(t, size, i in strong) + pad
            long_ = max(long_, cw)
            if len(t) <= 16:
                short = max(short, cw)
        hard.append(short)
        full.append(long_)
    out = list(widths)
    for need in (hard, full):
        want = [max(0.0, n - w) for n, w in zip(need, out)]
        spare = [max(0.0, w - f) for w, f in zip(out, full)]
        tw, ts = sum(want), sum(spare)
        if tw <= 1e-6 or ts <= 1e-6:
            continue
        k = min(1.0, ts / tw)
        out = [w + a * k - sp * (tw * k / ts) for w, a, sp in zip(out, want, spare)]
    return out


ROW_MAX = 0.7                     # a table stretches its rows up to this to fill its box, so a short table doesn't sit in a half-empty slide


def _whole_words(b: dict, widths: list[float], numeric: list[bool]) -> list[float]:
    """Column widths widened so no header word is broken inside (the owner, 7 Nov: "Compani / es", "EV/EBITD / A") and a figure stays on one
    line ("₹3.04 lakh / cr"), taking the room from the columns with the most to spare; as given when the table is too narrow for that."""
    pad = 0.24
    need = []
    for c, (hd, w) in enumerate(zip(b["head"], widths)):
        n = max((_width(x, 13, True) for x in str(hd).split()), default=0) + pad
        cells = [r[c] for r in b["rows"] if not isinstance(r, dict)]
        # a figure, a short cell ("Mar 2026") and a link's text (fit_chars would cut it to "01 Oct 20…") stay on one line
        n = max([n] + [_width(_cell_text(x), 13) + pad + (0.06 if isinstance(x, dict) else 0) for x in cells
                       if isinstance(x, dict) or (numeric[c] and len(_cell_text(x)) <= 16) or len(_cell_text(x)) <= 9])
        # R38 (the live R36 Semiconductors deck: "Texas Instrument / s Inc"): no word of a cell is broken inside either, a link's or a
        # code's long run of characters aside
        n = max([n] + [_width(x, 13) + pad for v in cells if not isinstance(v, dict) for x in _cell_text(v).split() if len(x) <= 20])
        need.append(n)
    out = list(widths)
    for _ in range(len(out)):
        short = [c for c in range(len(out)) if out[c] < need[c] - 1e-6]
        if not short:
            break
        c = short[0]
        give = sorted(range(len(out)), key=lambda k: -(out[k] - need[k]))
        want = need[c] - out[c]
        for k in give:
            spare = out[k] - max(need[k], 0.6)
            if k == c or spare <= 0:
                continue
            take = min(spare, want)
            out[k] -= take
            out[c] += take
            want -= take
            if want <= 1e-6:
                break
        if want > 1e-6:
            need[c] = out[c]                  # as wide as the table allows; the other columns still get theirs
    return out


def tail_wraps(head: list, body: list, tail: list, widths: list, w: float) -> bool:
    """deck181 (RC10): whether a figure of a table's median or range rows (`tail`) takes two lines at width `w`, as the table is laid out."""
    if not tail:
        return False
    lay = table_layout({"head": head, "rows": body + tail, "widths": widths, "tight": True}, w, 99)
    return any(len(wrap(_cell_text(x), lay["size"], cw - 0.2, True)) > 1 for r in tail for x, cw in list(zip(r, lay["widths"]))[1:] if _cell_text(x))


def _cell_text(v) -> str:
    return v["text"] if isinstance(v, dict) and "text" in v else ("" if v is None else str(v))


_COUNTED = re.compile(r"\S \(\d[\d,]*(?:(?: of |/)\d[\d,]*)?\)$")       # deck181: "(12/13)" too


def counted_cell(text: str) -> bool:
    """Whether a cell is a figure with its count in brackets ("74 days (59 of 90)", "19.5% (4)"): a median row's cell, never cut (R35, GPT
    reviews of R31.5-R31.9: Retail's sector table read "74 days (59…")."""
    return bool(_COUNTED.search(str(text or "")))


def _room_for_counts(b: dict, widths: list[float]) -> list[float]:
    """A compact table's column widths with room where the other columns can give it: for each figure-with-its-count on one line, and for
    the whole text of the columns the table names in `full` (the appendix's layer names). A column with a counted cell is given up to a
    quarter of each other column's width, and never so much that a cell of theirs that fits now would be cut; a `full` column is given
    only room the others don't use (at most 60% of it, so the figures keep their air). What still doesn't fit wraps onto a second line (a
    counted cell) or is cut with an ellipsis (a name: short_names says it in full)."""
    cols = range(len(widths))
    plain = [r for r in b["rows"] if not isinstance(r, dict)]
    own = [max([_width(str(b["head"][c]), BODY_MIN, True)] + [_width(_cell_text(r[c]), BODY_MIN) for r in plain]) + 0.22 for c in cols]
    counted = [max([0.0] + [_width(_cell_text(r[c]), BODY_MIN, True) + 0.22 for r in plain if counted_cell(_cell_text(r[c]))]) for c in cols]
    full = set(b.get("full") or ())
    out = list(widths)
    for need, givers in (({c: counted[c] for c in cols if counted[c]}, "quarter"), ({c: own[c] for c in full if c < len(widths)}, "slack")):
        short = {c: need[c] - out[c] for c in need if need[c] > out[c] + 1e-6}
        if not short:
            continue
        spare = {}
        for c in cols:
            if counted[c] or c in full:
                continue
            slack = out[c] - own[c]
            spare[c] = max(0.0, slack) * 0.6 if givers == "slack" else (out[c] * 0.25 if slack < 0 else min(out[c] * 0.25, slack))
        have, want = sum(spare.values()), sum(short.values())
        if have <= 1e-6:
            continue
        for c, x in short.items():
            out[c] += x * min(1.0, have / want)
        for c, x in spare.items():
            out[c] -= x * min(1.0, want / have)
    return out


def _two_line_width(text: str, size: float, bold: bool = False) -> float:
    """The narrowest column in which a text shows whole on two lines, no word broken (one line when it is one word)."""
    words = str(text).split()
    best = _width(" ".join(words), size, bold)
    for k in range(1, len(words)):
        best = min(best, max(_width(" ".join(words[:k]), size, bold), _width(" ".join(words[k:]), size, bold)))
    return best


def _n_line_width(text: str, size: float, n: int, bold: bool = False) -> float:
    """deck171: the narrowest column in which a text shows whole in `n` lines, no word broken (its words split where the widest line is least)."""
    words = str(text).split()
    if n <= 1 or len(words) <= 1:
        return _width(" ".join(words), size, bold)
    if n == 2:
        return _two_line_width(text, size, bold)

    @functools.lru_cache(maxsize=None)
    def best(i: int, k: int) -> float:
        if k == 1 or len(words) - i <= 1:
            return _width(" ".join(words[i:]), size, bold)
        return min(max(_width(" ".join(words[i:j]), size, bold), best(j, k - 1)) for j in range(i + 1, len(words)))
    return best(0, n)


def _keep_whole(b: dict, widths: list[float], size: float = BODY_MIN) -> list[float]:
    """A compact table's column widths with no column under what its cells need to show whole (m2, live R32 Semiconductors: a sector
    table's last page read "indie…" under "Compa/ny" and a median "+35…", its name and period columns given away to the counted cells):
    a header's widest word; a figure, a date or another short cell on one line; a figure with its count on two lines ("127 days" over
    "(79 of 95)"); a name in its shortest whole form (label_forms) on two lines. A column under its floor takes the room from the columns
    over theirs. As given when the table is too narrow for every floor."""
    pad = 0.22
    strong = set(b.get("strong") or ())

    def floors_at(n_l):          # n_l: the lines a name may take (0: its widest word only)
        out = []
        for c, hd in enumerate(b["head"]):
            need = max((_width(x, size, True) for x in str(hd).split()), default=0.0)
            for i, r in enumerate(b["rows"]):
                if isinstance(r, dict) or c >= len(r):
                    continue
                t = _cell_text(r[c])
                if not t:
                    continue
                if counted_cell(t):
                    need = max(need, _two_line_width(t, size, True))
                elif len(t) <= 16:
                    need = max(need, _width(t, size, i in strong))
                elif not isinstance(r[c], dict):
                    need = max(need, min(_n_line_width(f, size, n_l, i in strong) if n_l else
                                         max(_width(x, size, i in strong) for x in f.split()) for f in label_forms(t)))
            out.append(need + pad)
        return out
    # deck171 (the owner, 11 Dec: "Mar 2026" over two lines and "Satin Creditcare…" in a narrow layer table): a name may take a third and a
    # fourth line before a short cell (a figure, a date) loses its one line; every floor is met at the fewest lines a name needs
    floors = next((f for f in (floors_at(n) for n in (2, 3, 4, 0)) if sum(f) <= sum(widths) + 1e-6), None)
    if floors is None:
        return widths
    short = {c: floors[c] - x for c, x in enumerate(widths) if floors[c] > x + 1e-6}
    if not short:
        return widths
    spare = {c: x - floors[c] for c, x in enumerate(widths) if x > floors[c] + 1e-6}
    want, have = sum(short.values()), sum(spare.values())
    out = list(widths)
    for c, x in short.items():
        out[c] += x
    for c, x in spare.items():
        out[c] -= x * want / have
    return out


def table_layout(b: dict, w: float, h: float) -> dict:
    """Column widths, the font size (13 down to 11 pt, never smaller) and each row's height so the table fits its box; rows that still
    don't fit are left out (callers page their rows with table_pages, so none is). A row {"group": text} is a full-width heading row."""
    total = sum(b["widths"])
    widths = [w * x / total for x in b["widths"]]
    plain = [r for r in b["rows"] if not isinstance(r, dict)]
    numeric = b.get("numeric") or [all(_numeric(r[c]) or r[c] == "" for r in plain if not isinstance(r[c], dict)) for c in range(len(b["head"]))]
    strong = set(b.get("strong") or ())
    colors = b.get("colors") or {}

    widths = _whole_words(b, widths, numeric)
    compact = bool(b.get("compact"))
    if compact:
        # a reference table (R20: the appendix ran 8 rows a page): every cell on one line at the smallest body size and rows only as tall
        # as their line. R35: no cell is cut to "Component…": a column takes the room its neighbours don't use, a name that still doesn't
        # fit is said shorter (short_label), and one that can't be takes a second line. A figure with its count in brackets (a median
        # row's cell) is never cut either: its column is widened where the others have room, and it wraps where they don't
        widths = _keep_whole(b, _room_for_counts(b, _fit_columns(b, widths)))       # m2: and no column under what its cells need whole
        st = set(b.get("strong") or ())
        given = b["rows"]

        def one(v, cw, i):
            t = _cell_text(v)
            if counted_cell(t):
                return v if isinstance(v, dict) else t
            if isinstance(v, dict):
                return {**v, "text": fit_chars(t, BODY_MIN, cw - 0.2)}
            # deck171 (the owner, 11 Dec: "Satin Creditcare…", "Spandana Sphoorty…", a median "7.2%…"): a cell said shorter where a shorter
            # form fits two lines, else on a third or a fourth line, else whole on as many lines as it takes: never cut with an ellipsis
            for n_l in (2, 3, 4):
                got = short_label(t, BODY_MIN, cw - 0.2, n_l, i in st, tight=True)
                if not got.endswith("…") or t.endswith("…"):
                    return got
            return t
        rows = [r if isinstance(r, dict) else [one(v, cw, i) for v, cw in zip(r, widths)] for i, r in enumerate(given)]
        plain_ = [i for i, r in enumerate(given) if not isinstance(r, dict)]
        for c in range(len(b["head"])):               # two different names never read the same once shortened
            col = [i for i in plain_ if c < len(given[i]) and not isinstance(given[i][c], dict) and not counted_cell(_cell_text(given[i][c]))]
            for i, t in zip(col, _distinct([_cell_text(given[i][c]) for i in col], [rows[i][c] for i in col])):
                rows[i][c] = t
        b = {**b, "rows": rows}
    pad, floor_h = (0.022, 0.22) if compact else (0.07, 0.27) if b.get("dense") else (0.12, 0.32)     # deck163b: "dense", words wrapped, rows close

    def heights_at(size):
        line = size * 1.3 / 72
        hs = [max(len(wrap(hd, size, cw - 0.2, True)) for hd, cw in zip(b["head"], widths)) * line + pad + 0.02]
        for i, r in enumerate(b["rows"]):
            if isinstance(r, dict):
                hs.append(len(wrap(r["group"], size, w - 0.2, True)) * line + pad + 0.04)
            else:
                # a compact table's counted cell is measured bold (a median row is drawn bold, and its page was chosen without `strong`).
                # R40 (live Consumer retail deck: "Online retailers / and…"): a coloured cell (the highest and lowest layer) is drawn bold
                # too, so it is measured bold: measured plain, its row had a line too few and the name was cut
                hs.append(max(len(wrap(_cell_text(v), size, cw - 0.2, i in strong or (i, c) in colors or (compact and counted_cell(_cell_text(v)))))
                              for c, (v, cw) in enumerate(zip(r, widths))) * line + pad)
        return [max(floor_h, x) for x in hs]

    def lines_at(size):
        return [round((x - pad) / (size * 1.3 / 72)) for x in heights_at(size)[1:]]

    base = lines_at(BODY_MIN)
    for size in ((BODY_MIN,) if compact or b.get("small") else (13, 12, 11)):          # deck89: "small": a reference table at 11 pt, its words wrapped
        if size > BODY_MIN and any(a > b_ for a, b_ in zip(lines_at(size), base)):
            continue                                   # a bigger size that wraps a cell 11 pt keeps on one line reads worse, not better
        heights = heights_at(size)
        if sum(heights) <= h:
            spare = h - sum(heights)
            if spare > 0 and len(heights) > 1 and not b.get("tight"):     # fill the box: short rows grow, up to ROW_MAX
                add = spare / len(heights)
                heights = [x + min(add, max(0.0, ROW_MAX - x)) for x in heights]
            return {"widths": widths, "size": size, "heights": heights, "rows": b["rows"], "numeric": numeric}
    keep, used = [], heights[0]
    for r, hh in zip(b["rows"], heights[1:]):
        if used + hh > h:
            break
        keep.append(r)
        used += hh
    return {"widths": widths, "size": BODY_MIN, "heights": heights[:len(keep) + 1], "rows": keep, "numeric": numeric}


def table_height(head: list, rows: list, widths: list, w: float) -> float:
    """How tall a table of these rows is at its natural size (no rows stretched)."""
    return sum(table_layout({"head": head, "rows": rows, "widths": widths, "tight": True}, w, 99)["heights"])


SPLIT_ROOM = 0.5                # r58: a piece of a row taller than a page fills at most this share of a page


def split_tall(head: list, rows: list, widths: list, w: float, h: float, strong=(), compact: bool = False) -> list:
    """r58 (R58, the owner's review of the live R57.2 decks: about ten near-empty continuation pages, Biotech p.7, Payments p.7, Retail pp.7-8,
    each a table's heading and no row): a row taller than a whole page was given a page of its own that drew none of it, its words lost. Such a
    row is cut into pieces that each fit, at word boundaries, its longest cell carried on in rows labelled "(continued)", so every word is
    drawn and a piece shares its page with the rows after it."""
    def fits(r, room=h) -> bool:
        return len(table_layout({"head": head, "rows": [r], "widths": widths, "numeric": [False] * len(head), "strong": strong,
                                 "compact": compact}, w, room)["rows"]) >= 1
    out = []
    for r in rows:
        if isinstance(r, dict) or fits(r):
            out.append(r)
            continue
        j = max(range(len(r)), key=lambda k: len(str(r[k] or "")))
        words, first_piece = str(r[j] or "").split(), True
        while words:
            lo, hi = 1, len(words)
            while lo < hi:                          # the most words that fit in one piece
                mid = (lo + hi + 1) // 2
                piece = list(r) if first_piece else [f"{r[0]} (continued)" if j else ""] + [""] * (len(r) - 1)
                piece[j] = " ".join(words[:mid])
                if fits(piece, h * SPLIT_ROOM):         # half a page a piece: the rows before and after it share their pages
                    lo = mid
                else:
                    hi = mid - 1
            piece = list(r) if first_piece else [f"{r[0]} (continued)" if j else ""] + [""] * (len(r) - 1)
            piece[j] = " ".join(words[:lo])
            out.append(piece)
            words, first_piece = words[lo:], False
    return out


FLOW_FILL = 0.5                 # r68e: a table's page filled less than this share takes the part of its next row that fits
FLOW_WORDS = 12                 # ...a part of at least this many words, with as many left for the row that carries it on


def fill_piece(head: list, above: list, r: list, widths: list, w: float, h: float, strong=(), compact: bool = False) -> tuple | None:
    """r68e: (the part of row `r` that fits under the rows `above` in a w x h table, the rest as a row "<label> (continued)"), cut in its
    longest cell at a word; None when less than FLOW_WORDS words fit or would be left."""
    j = max(range(len(r)), key=lambda k: len(str(r[k] or "")))
    words = str(r[j] or "").split()
    if len(words) < 2 * FLOW_WORDS:
        return None

    def fits(piece) -> bool:
        return len(table_layout({"head": head, "rows": above + [piece], "widths": widths, "numeric": [False] * len(head), "strong": strong,
                                 "compact": compact}, w, h)["rows"]) >= len(above) + 1
    lo, hi = 0, len(words) - FLOW_WORDS
    while lo < hi:
        mid = (lo + hi + 1) // 2
        piece = list(r)
        piece[j] = " ".join(words[:mid])
        if fits(piece):
            lo = mid
        else:
            hi = mid - 1
    if lo < FLOW_WORDS:
        return None
    head_piece, rest = list(r), [f"{r[0]} (continued)" if j else ""] + [""] * (len(r) - 1)
    head_piece[j], rest[j] = " ".join(words[:lo]), " ".join(words[lo:])
    return head_piece, rest


def table_pages(head: list, rows: list, widths: list, w: float, h: float, most: int = 14, first: tuple | None = None, strong=(), compact: bool = False,
                settle: bool = True) -> list[list]:
    """`rows` cut into pages a table of `head` shows in full in a w x h box (the first page in `first`, (w, h), when it is smaller): as
    many rows a page as fit (at most `most`), so no row is ever left off a slide. A page that starts inside a group repeats the group's
    heading, "(continued)"; a page never ends on a heading."""
    rows = split_tall(head, rows, widths, w, min(h, first[1]) if first else h, strong, compact)
    pages, i, group = [], 0, None
    while i < len(rows):
        pw, ph = first if (first and not pages) else (w, h)
        lead = [{"group": f"{group} (continued)"}] if group and not isinstance(rows[i], dict) else []
        n = min(most, len(rows) - i)
        while n > 1 and len(table_layout({"head": head, "rows": lead + rows[i:i + n], "widths": widths, "numeric": [False] * len(head), "strong": strong,
                                          "compact": compact}, pw, ph)["rows"]) < n + len(lead):
            n -= 1
        while n > 1 and isinstance(rows[i + n - 1], dict):
            n -= 1
        # r68e (R68, the owner's review of the live R66 REITs deck: its coverage table's p.6 two short rows and the rest of the page empty, the
        # next row, nearly a page tall, sent whole to p.7): a page less than FLOW_FILL full whose next row doesn't fit in what is left takes
        # the part of that row that does, cut at a word, the rest carried on in a row labelled "(continued)"
        if i + n < len(rows) and n < most and not isinstance(rows[i + n], dict) and \
                table_height(head, lead + rows[i:i + n], widths, pw) < FLOW_FILL * ph:
            got = fill_piece(head, lead + rows[i:i + n], rows[i + n], widths, pw, ph, strong, compact)
            if got:
                rows = rows[:i + n] + list(got) + rows[i + n + 1:]
                n += 1
        chunk = rows[i:i + n]
        for r in chunk:
            if isinstance(r, dict):
                group = r["group"]
        pages.append(lead + chunk)
        i += n
    even = -(-len(rows) // len(pages)) if pages else most
    # evening out only when it asks for fewer rows a page than this pass did: tall rows can make the evened pages end short again, and
    # asking for the same number again never ended (R15: a theme's PDF ran 5 minutes into a RecursionError and never downloaded)
    if settle and len(pages) > 1 and most > 2 and even < most and len(pages[-1]) < max(3, len(pages[-2]) // 2):
        # deck181 (RC11, the live FMCG deck's "Every company's figures (9 of 9)", one row): where the even share runs to a page more (a
        # page holds fewer rows than it), a share between it and this pass's, the fewest that keep the pages as many
        # rel160 (CI: a deck took minutes, every share tried up to `most`, 99 for a reference table, the large shares the costly ones): the
        # even share and the two above it only
        for e in range(even, min(most, even + 3)):
            again = table_pages(head, rows, widths, w, h, e, first, strong, compact, settle=False)
            if len(again) == len(pages):
                return again
    return pages


FLOW_TEXT, FLOW_SUB, FLOW_PAD, FLOW_SEP = 12, BODY_MIN, 0.24, 0.28
CONTENTS_MAX = 20                 # a section slide lists up to this many slides of its part (at 11 pt when it is that many)


def chip_rows(tags: list, w: float) -> list[list[tuple]]:
    """deck181 (the owner's live Air conditioners deck p.16, 11 Dec: "General background (AI, no dated source)" run past its card's right
    edge beside "Tailwind" in a column of three): an item's tag chips laid in rows that each fit its width `w`, a chip that doesn't fit after
    another starting the next row. [[(label, fg, bg, x offset, chip width)]] (a chip wider than `w` alone keeps its width: chip_overflow)."""
    rows, row, x = [], [], 0.0
    for label, fg, bg in tags or []:
        cw = _width(label, BODY_MIN, True) + 0.24
        if row and x + cw > w + 1e-6:
            rows.append(row)
            row, x = [], 0.0
        row.append((label, fg, bg, x, cw))
        x += cw + 0.1
    if row:
        rows.append(row)
    return rows


def chip_overflow(tags: list, w: float) -> list[str]:
    """deck181: the labels of the chips that run past an item's width `w` however they are laid (one wider than the width alone)."""
    return [lab for row in chip_rows(tags, w) for lab, _, _, x, cw in row if x + cw > w + 1e-6]


def _flow_item_h(it: dict, w: float, size: float = FLOW_TEXT) -> float:
    hh = 0.32 * len(chip_rows(it["tags"], w)) if it.get("tags") else 0
    hh += len(wrap(it["text"], size, w)) * _lh(size)
    if it.get("sub"):
        hh += 0.07 + len(wrap(it["sub"], FLOW_SUB, w)) * _lh(FLOW_SUB)
    return hh


def flow_layout(b: dict) -> list[tuple]:
    """Items flowing down columns, then across: [(item, x, y, w, h)] for those that fit the box (each column a card)."""
    x, y, w, h = b["box"]
    cols, gap = b.get("cols", 2), 0.3
    cw = (w - gap * (cols - 1)) / cols
    iw = cw - 2 * FLOW_PAD
    out, c, yy = [], 0, y + FLOW_PAD
    if b.get("spread"):            # deck89: item i in column i (mod cols), so tailwinds and risks stand side by side; stops at the first that doesn't fit
        ys = [y + FLOW_PAD] * cols
        for i, it in enumerate(b["items"]):
            c = i % cols
            ih = _flow_item_h(it, iw, b.get("size", FLOW_TEXT))
            if ys[c] + ih > y + h - FLOW_PAD and ys[c] > y + FLOW_PAD:
                break
            out.append((it, x + c * (cw + gap) + FLOW_PAD, ys[c], iw, ih))
            ys[c] += ih + FLOW_SEP
        return out
    for it in b["items"]:
        ih = _flow_item_h(it, iw, b.get("size", FLOW_TEXT))
        if yy + ih > y + h - FLOW_PAD and yy > y + FLOW_PAD:
            c, yy = c + 1, y + FLOW_PAD
        if c >= cols:
            break
        out.append((it, x + c * (cw + gap) + FLOW_PAD, yy, iw, ih))
        yy += ih + FLOW_SEP
    return out


def flow_pages(items: list, box: tuple, cols: int = 2, size: float = FLOW_TEXT) -> list[list]:
    pages, i = [], 0
    while i < len(items):
        k = max(1, len(flow_layout({"box": box, "cols": cols, "items": items[i:], "size": size})))
        pages.append(items[i:i + k])
        i += k
    return pages


def _mark_polys() -> list[tuple[str, list[tuple[float, float]]]]:
    """The mark's shapes as polygons in its own units: curves flattened to short lines, which either file can fill."""
    out = []

    def path(d):
        toks = re.findall(r"[MCVHQLZ]|-?\d+(?:\.\d+)?", d)
        pts, i, cur, cmd = [], 0, (0.0, 0.0), None
        while i < len(toks):
            if toks[i].isalpha():
                cmd = toks[i]
                i += 1
                if cmd == "Z":
                    continue
            num = lambda k: float(toks[i + k])  # noqa: E731
            if cmd in ("M", "L"):
                cur = (num(0), num(1))
                pts.append(cur)
                i += 2
            elif cmd == "H":
                cur = (num(0), cur[1])
                pts.append(cur)
                i += 1
            elif cmd == "V":
                cur = (cur[0], num(0))
                pts.append(cur)
                i += 1
            elif cmd == "C":
                p0, p1, p2, p3 = cur, (num(0), num(1)), (num(2), num(3)), (num(4), num(5))
                for k in range(1, 13):
                    t = k / 12
                    pts.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * bq + 3 * (1 - t) * t * t * cq + t ** 3 * dq
                                     for a, bq, cq, dq in zip(p0, p1, p2, p3)))
                cur = p3
                i += 6
            elif cmd == "Q":
                p0, p1, p2 = cur, (num(0), num(1)), (num(2), num(3))
                for k in range(1, 5):
                    t = k / 4
                    pts.append(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * bq + t * t * cq for a, bq, cq in zip(p0, p1, p2)))
                cur = p2
                i += 4
            else:
                i += 1
        return pts

    for key in ("ribbon", "greenWick", "green", "redWick", "red"):
        if key in MARK_WICKS:
            x, y, w, h = MARK_WICKS[key]
            out.append((MARK_FILL[key], [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))
        else:
            out.append((MARK_FILL[key], path(MARK_PATHS[key])))
    return out


# ---------- drawing: the blocks, once, over a few primitives each file implements ----------
def title_size(sl) -> float:
    """A slide's title size. R35: a title too long for its line at the usual size is set smaller (a cover's on two lines), never cut
    ("Utilities (Indian power, gas and water-linked…")."""
    if sl.kind == "cover":
        size = fit([sl.title], CW - 1.0, 0.75, 42, 28, head=True)
        return size if len(wrap(sl.title, size, CW - 1.0, head=True)) <= 1 else fit([sl.title], CW - 1.0, 0.8, 27, 18, head=True)
    if sl.kind == "section":
        return fit([sl.title], 5.7, 1.32, 38, 22, head=True)
    size = fit([sl.title], CW - 0.6, 0.55, 28, 22, head=True)
    return size if len(wrap(sl.title, size, CW - 0.6, head=True)) <= 1 else fit([sl.title], CW - 0.6, 0.6, 21, 16, head=True)     # smaller, then two lines


def headline_size(text: str) -> float:
    """A headline's size under its title: 14 pt on two lines, smaller when that is what shows it whole (three lines at 11 pt)."""
    return fit([text], CW, 0.58, 14, BODY_MIN)


def chart_title(title: str, w: float) -> tuple[float, int]:
    """(size, lines) for a chart's title: one line at 12 pt, else at 11, else two lines."""
    for size in (12, BODY_MIN):
        if _width(title, size, True) <= w:
            return size, 1
    return BODY_MIN, 2


def how_h(text: str, w: float) -> float:
    """deck163b: the height a picture's plain how-to-read line takes under its title, every line of it at 11 pt (none cut)."""
    return len(wrap(str(text or ""), BODY_MIN, w)) * _lh(BODY_MIN) + 0.04 if text else 0.0


def chart_top(b: dict) -> float:
    """deck163b: the height a chart block's title and how-to-read line take above its picture (as _title_box draws them)."""
    w = b["box"][2]
    t = (0.36 + (chart_title(b["title"], w)[1] - 1) * _lh(chart_title(b["title"], w)[0])) if b.get("title") else 0.0
    return t + (how_h(b["how"], w) if b.get("how") else 0.0)


def nice_ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    """deck163b: round axis ticks from lo to hi (about n of them) for a chart drawn from the shared primitives."""
    import math
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = math.floor(lo / step + 1e-9) * step
    out, t = [], start
    while len(out) < 12:
        out.append(round(t, 10))
        if t >= hi - 1e-9:
            break
        t += step
    return out


def tick_fmt(kind: str, ts: list):
    """deck163b: every tick of an axis with one precision ("1.8x", "2.0x", never "2x" beside "2.2x")."""
    whole = all(abs(t - round(t)) < 1e-9 for t in ts)
    if kind in ("x1", "x"):
        return (lambda t: f"{t:.0f}x") if whole else (lambda t: f"{t:.1f}x")
    if kind in ("pct1", "pct", "chg1", "chg"):
        sign = kind.startswith("chg")
        return lambda t: (("+" if sign and t > 0 else "") + (f"{t:.0f}%" if whole else f"{t:.1f}%")).replace("-", MINUS)
    return _fmt(kind)[0]


def short_name(text: str, size: float, width: float) -> str | None:
    """deck163b: a company's name in its shortest whole form that fits one line of `width` (label_forms), else None: a picture's label is
    left off rather than cut."""
    for t in label_forms(clean_name(text)):
        if _width(t, size) <= width:
            return t
    return None


def split_cols(items: list, w: float) -> tuple[int, bool]:
    """deck163: a split bar's legend, every name whole (the gate cuts none): the most columns where each name fits beside its amount and
    share, else beside its share alone, else fewer columns. (columns, whether the amounts are said)."""
    items = [(str(l), v, a) for l, v, a in items if v and v > 0]
    rows = len(items)

    def fit_(c_, amounts):
        cw_ = w / c_
        return all(_width(l_, BODY_MIN) + _width((f"{a_} · " if amounts and a_ else "") + "00.0%", BODY_MIN) + 0.55 <= cw_ for l_, _v, a_ in items)
    for c_ in ((3, 2, 1) if rows > 4 else (2, 1) if rows > 2 else (1,)):
        if fit_(c_, True):
            return c_, True
        if fit_(c_, False):
            return c_, False
    return 1, True


def split_h(items: list, w: float, title: str | None = None, how: str | None = None) -> float:
    """deck163b: the height a split bar needs to draw its bar and every legend row whole, with its title and how-to-read line."""
    n = len([x for x in items if x[1] and x[1] > 0])
    per = -(-n // split_cols(items, w)[0]) if n else 0
    top = (0.36 + (chart_title(title, w)[1] - 1) * _lh(chart_title(title, w)[0])) if title else 0.0
    return top + how_h(how, w) + 0.34 + 0.16 + per * 0.25 + 0.06


def hbar_labels(cats: list, w: float, h: float) -> tuple[float, list[list[str]], float]:
    """A bar chart's label column, each bar's name in lines, and their size: the column as wide as the longest name up to 45% of the
    chart, a name on as many lines as a bar's share of the height holds (two, three for tall bars), said shorter before any of it is cut
    and set at 10 pt when that is what shows it whole (R35: "Life Insurance Corporation Of…")."""
    slot = max(h - 0.1, 0.2) / max(1, len(cats))
    size = BODY_MIN                 # deck89 (owner: text never under 11 pt): a name said shorter, on one more line or in a wider column, never smaller
    # deck177 (the live Real estate deck's "Property Share Investment Trust…" beside 14 bars): a wider column (65% of the chart) before any
    # name is cut, and none ever is: a name no form of which fits its bar's lines prints its shortest whole form (whole_label) on a second line
    for extra, share in ((0, 0.45), (1, 0.45), (0, 0.55), (1, 0.55), (0, 0.65), (1, 0.65)):
        lines = (3 if slot >= 3 * _lh(size) else 2 if slot >= 0.3 else 1) + extra
        if extra and lines * _lh(size) > slot + 0.02:          # one more line only where the bar's share of the height holds it
            continue
        lw = min(w * share, max([_width(str(c), size) for c in cats] or [0.5]) + 0.15)
        short = _distinct([str(c) for c in cats], [short_label(str(c), size, lw - 0.12, lines) for c in cats])
        got = [wrap(t, size, lw - 0.12) for t in short]
        if not any(ls[-1].endswith("…") and not str(c).endswith("…") for ls, c in zip(got, cats)):
            return lw, got, size
    lines = max(2, lines)
    short = _distinct([str(c) for c in cats], [whole_label(str(c), size, lw - 0.12, lines) for c in cats])
    return lw, [wrap(t, size, lw - 0.12) for t in short], size


def drawn_lines(b: dict) -> dict:
    """A line chart with only the series that have a line to draw: two points or more (R35: a layer's margins by year with no net margin
    on file stopped the PDF being made at all: "Polyline must have 2 or more points")."""
    return {**b, "series": [x for x in b["series"] if sum(1 for y in x[1] if y is not None) >= 2]}


_MONTH_YEAR = re.compile(r"^([A-Z][a-z]{2}) (\d{2})(\d{2})$")
AXIS_GAP = 0.08                 # y57: inches between two category labels on a line chart's axis


def axis_labels(cats: list, plot_w: float, size: float = 10) -> list[str]:
    """y57 (R57, the audit of the live R56 Cement deck, CEM-11: "Mar 2022Mar 2023Mar 2024..." run into each other under a small chart): a line
    chart's category labels that fit their slots on a plot `plot_w` inches wide: whole where they fit, else short ("Mar 2022" -> "Mar 22"),
    else every k-th one (the first and the last always) so no two shown labels touch."""
    cats = [str(c) for c in cats]
    n = len(cats)
    if not n:
        return []
    slot = plot_w / n
    forms = [cats, [_MONTH_YEAR.sub(r"\1 \3", c) for c in cats]]
    widths = [max(_width(c, size) for c in labels) for labels in forms]
    for every in range(1, n + 1):                 # every label shown, whole or short, before any is left off
        for labels, widest in zip(forms, widths):
            if widest + AXIS_GAP <= slot * every:
                shown = [c if i % every == 0 else "" for i, c in enumerate(labels)]
                if (n - 1) % every and (n - 1) % every * slot < widest + AXIS_GAP:
                    shown[(n - 1) // every * every] = ""          # the last label kept, the one too close before it left off
                shown[-1] = labels[-1]
                return shown
    return [forms[1][0]] + [""] * (n - 2) + [forms[1][-1]] if n > 1 else forms[1]


def column_labels(cats: list, w: float, size: float) -> tuple[list[list[str]], float]:
    """A column chart's names under their columns, each in lines no wider than its column's share of the plot: two lines at most, at a
    smaller size (10 pt) when that shows more of them whole."""
    slot = max(0.3, w / max(1, len(cats)) - 0.08)
    fs = max(size, BODY_MIN)        # deck89: never under 11 pt; a third line before any name is cut
    for n_l in (2, 3):
        short = _distinct([str(c) for c in cats], [short_label(str(c), fs, slot, n_l) for c in cats])
        got = [wrap(t, fs, slot) for t in short]
        if not any(ls[-1].endswith("…") and not str(c).endswith("…") for ls, c in zip(got, cats)):
            break
    return got, fs


FOOT_W = 8.4                     # the footer's line, inches (the page number's line beside it on the right)


class Footer(str):
    """deck171: a footer's text (its longest form) carrying its shorter forms (`forms`, longest first) for footer_fit."""
    forms: tuple = ()


def footer_forms(address: str, sector: str, today: str, label: str = "Theme deep dive") -> Footer:
    """deck171: a theme deck's footer, its longest form first: the theme's name whole, then without its bracket ("Non-bank lenders"), then its
    first three words, then no name (the address names the theme); each form keeps the address, "Theme deep dive" and the date whole."""
    names = [sector, re.sub(r"\s*\([^)]*\)", "", sector).strip(), " ".join(re.sub(r"\s*\([^)]*\)", "", sector).split()[:3])]
    forms = [f"{address} · {n} · {label} · {today}" for n in dict.fromkeys(x for x in names if x)]
    out = Footer(forms[0] if forms else f"{address} · {label} · {today}")
    out.forms = tuple(forms + [f"{address} · {label} · {today}", f"{address} · {today}"])
    return out


def footer_fit(head: str, footer) -> str:
    """deck171: the footer's line as it prints: `head` and the longest of the footer's forms (footer_forms; a plain text is one form) that its
    line holds whole at 9.5 pt; the shortest form when none does."""
    forms = list(getattr(footer, "forms", None) or ([footer] if isinstance(footer, str) else footer)) or [""]
    return next((f"{head} · {f}" for f in forms if _width(f"{head} · {f}", 9.5) <= FOOT_W), f"{head} · {forms[-1]}")


def column_key(cats: list, w: float, size: float = 11) -> tuple[list[list[str]], float, str]:
    """deck171 (the owner, 11 Dec: "Infrast…", "Diversi…", "Microfi…" under a narrow column chart): a column chart's names under their columns
    (column_labels) when each shows whole in its lines, else a number under each column and a key that names them in full ("1 = Housing
    finance; 2 = ..."): never a name cut with an ellipsis. (labels, size, key or "")."""
    labels, fs = column_labels(cats, w, size)
    if not any(ls and ls[-1].endswith("…") and not str(c).endswith("…") for ls, c in zip(labels, cats)):
        return labels, fs, ""
    return [[str(i + 1)] for i in range(len(cats))], fs, "Key: " + "; ".join(f"{i + 1} = {c}" for i, c in enumerate(cats)) + "."


def _nice_step(span: float, parts: int = 6) -> float:
    """A round step (1, 2, 2.5 or 5 times a power of ten) that cuts `span` into at most `parts` parts."""
    if span <= 0:
        return 1.0
    k = 10 ** math.floor(math.log10(span / parts))
    return next(m * k for m in (1, 2, 2.5, 5, 10, 20) if span / (m * k) <= parts)


def column_fmt(b: dict):
    """A column chart's value formatter (its labels and its axis), as both files print it."""
    small = max((abs(v) for _, vs, _ in b["series"] for v in vs if v is not None), default=0) < 100
    whole = _cr if b.get("inr") else (lambda v: f"{v:,.0f}")          # Indian grouping for Indian figures (DD-053)
    return _fmt(b["fmt"])[0] if b.get("fmt") else (lambda v: f"{v:,.1f}") if small else whole


COL_NUDGE = 8 / 72                # a value's label sits this far above (below, for a negative value) its column's end


def column_plot(b: dict, w: float, h: float) -> dict:
    """deck171 (the owner, 11 Dec: "11.6%13.7%", "6.2%8.9%" run into each other, "14.2%" over a column): where a column chart's parts go in a
    w x h box (under its title), the same for both files and the layout check: the names under the columns (column_key) and the key's height,
    the value axis (from zero, or from a round step below the lowest value, to a round step above the highest with room for its label), and
    which values are printed at their columns: each in turn, unless its label would touch one already placed (that figure is in the
    page's table; the column still shows it). {"labels", "size", "key", "key_h", "plot" (x, y, w, h inches within the box), "scale" (min,
    max, step), "show" [[bool]], "boxes" [(x0, y0, x1, y1)] of the printed labels}."""
    series = [list(vs) for _, vs, _ in b["series"]]
    pw = w - 0.75
    labels, fs, key = column_key(b["cats"], pw, 11)
    key_h = note_h(key, w) + 0.04 if key else 0.0
    ch_h = h - key_h
    deep = max((len(ls) for ls in labels), default=1) - 1
    py0 = (28 + deep * fs * 1.2) / 72                   # from the box's foot: the names, then the plot
    ph = max(0.2, ch_h - (70 + deep * fs * 1.2) / 72)
    vals = [v for vs in series for v in vs if v is not None]
    hi, lo = max(vals + [0.0]), min(vals + [0.0])
    lab_h = (fs * 1.3) / 72 + COL_NUDGE
    # room above the highest column (and below the lowest) for its label, at most a third of the axis; as many round steps as the plot's
    # height keeps a line apart (its tick labels never run into each other)
    frac = min(0.35, lab_h / ph)
    span0 = (hi - lo) or abs(hi) or 1.0
    top_t, bot_t = (hi + frac * span0 if hi > 0 else 0.0), (lo - frac * span0 if lo < 0 else 0.0)
    parts = max(1, min(6, int(ph / 0.26)))

    def axis(st):
        return (math.floor(bot_t / st + 1e-9) * st if bot_t < 0 else 0.0), (math.ceil(top_t / st - 1e-9) * st if top_t > 0 else 0.0)
    k0 = 10 ** math.floor(math.log10(((top_t - bot_t) or 1.0) / parts))
    steps = [m * k0 * t for t in (1, 10) for m in (1, 2, 2.5, 5)]
    # the round step whose axis runs least past the figures, of no more parts than the plot's height keeps apart (more parts on a tie)
    step = min((st for st in steps if (axis(st)[1] - axis(st)[0]) / st <= parts + 1e-9),
               key=lambda st: (round(axis(st)[1] - axis(st)[0], 9), st), default=_nice_step((top_t - bot_t) or 1.0, parts))
    vmin, vmax = axis(step)
    span = (vmax - vmin) or 1.0
    n_c, n_s = max(len(vs) for vs in series) if series else 0, len(series)
    cat_w = pw / max(1, n_c)
    gw = 8 + n_s * 10 + (n_s - 1) * 1                   # reportlab's group: its spacing (8), the bars (10 each) and the gaps (1)
    f = cat_w / gw
    fmt = column_fmt(b)
    show = [[False] * len(vs) for vs in series]
    boxes, every = [], []
    base = (0 - vmin) / span * ph
    for i in range(n_c):
        for s_, vs in enumerate(series):
            v = vs[i] if i < len(vs) else None
            if v is None:
                continue
            cx = i * cat_w + (4 + s_ * 11 + 5) * f        # the bar's centre: half the group's spacing, the bars and gaps before it, half its width
            top = (v - vmin) / span * ph
            tw = _width(fmt(v), BODY_MIN)
            mid = top + (COL_NUDGE if v >= 0 else -COL_NUDGE)
            box = (cx - tw / 2 - 0.035, mid - fs * 0.62 / 72, cx + tw / 2 + 0.035, mid + fs * 0.62 / 72)
            every.append(box)
            if any(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in boxes):
                continue
            show[s_][i] = True
            boxes.append(box)
    return {"labels": labels, "size": fs, "key": key, "key_h": key_h, "plot": (0.61, py0, pw, ph), "scale": (vmin, vmax, step),
            "show": show, "boxes": boxes, "every": every, "base": base}


COL_PLOT_MIN = 1.0               # deck171: inches of plot a column chart keeps (its names or their key, its legend and axis apart)


SIDE_PLOT_MIN = 1.5              # deck177: inches of plot the layers' medians chart keeps under a "Layers side by side" table


def plot_height(b: dict) -> float:
    """deck177: the plot a column chart block keeps in its own box, under its title, explanation, legend and names (column_plot)."""
    x, y, w, h = Probe()._title_box(b)
    return column_plot(b, w, h)["plot"][3]


def chart_readable(b: dict, box: tuple) -> bool:
    """deck171: whether a chart block moved into this box keeps a readable plot: a column chart COL_PLOT_MIN of plot under its title, legend
    and names (or their key), or at least the plot it has in its own box when that is less; any other chart, as before."""
    if b.get("kind") != "columns":
        return True

    def ph(bx):
        x, y, w, h = Probe()._title_box({**b, "box": bx})
        return column_plot(b, w, h)["plot"][3]
    return ph(box) >= min(COL_PLOT_MIN, ph(b["box"])) - 1e-6


def boxes_overlap(boxes: list) -> list[tuple]:
    """deck171: the pairs of label boxes (x0, y0, x1, y1) that touch: the layout check's overlap test."""
    return [(a, b_) for k, a in enumerate(boxes) for b_ in boxes[k + 1:] if a[0] < b_[2] and b_[0] < a[2] and a[1] < b_[3] and b_[1] < a[3]]


class Canvas:
    """The slide frame and every block but charts, drawn with rect, text, line and poly (each file implements those)."""

    # primitives: rect(x, y, w, h, fill, line=None, radius=0.08), text(...), line(x1, y1, x2, y2, color, width), poly(points, fill)

    def _saw(self, *texts):
        """deck177: every text a file prints, kept as it prints (`drawn`), for the gate's last look for an ellipsis (printed_ellipsis)."""
        self.__dict__.setdefault("drawn", []).extend(str(t) for t in texts if t)

    def clip(self, text, size, width, lines, bold=False, head=False):
        """Text cut to its lines (the module's clip); a method so the layout check hears of every cut (Probe)."""
        return clip(text, size, width, lines, bold, head)

    def label(self, text, size, width, lines=1, bold=False):
        """A label in its lines: said shorter where that fits (short_label), else whole on more lines (deck177: whole_label, never cut)."""
        return whole_label(text, size, width, lines, bold)

    def _title_box(self, b):
        """A chart's title above it, and the box left for the chart. R35: a title too long for one line is set smaller, then on two
        lines ("Revenue against the same quarter a year before, the 14 largest…")."""
        x, y, w, h = b["box"]
        if b.get("title"):
            size, lines = chart_title(b["title"], w)
            self.text(x, y, w, 0.3 + (lines - 1) * _lh(size), [self.clip(b["title"], size, w, lines, bold=True)], size, color=INK2, bold=True)
            drop = 0.36 + (lines - 1) * _lh(size)
            x, y, w, h = x, y + drop, w, h - drop
        if b.get("how"):
            # deck163b (the owner, 11 Dec: "can we give more explanation points like what does the slide mean"): what the picture measures and
            # how to read it, in plain words, one slim muted line (or two) under its title, every word drawn (how_h gives it the room)
            hh = how_h(b["how"], w)
            self.text(x, y - 0.06, w, hh, [b["how"]], BODY_MIN, color=MUTED)
            x, y, w, h = x, y - 0.06 + hh + 0.06, w, h - hh
        return x, y, w, h

    def b_table(self, b, lay=None):
        x, y, w, h = b["box"]
        lay = lay or table_layout(b, w, h)
        rows = [b["head"]] + lay["rows"]
        strong = set(b.get("strong") or ())
        colors = b.get("colors") or {}
        self.rect(x - 0.05, y - 0.05, w + 0.1, sum(lay["heights"]) + 0.1, CARD, line=LINE, radius=0.06)
        yy, k, size = y, -1, lay["size"]
        for r, (vals, hh) in enumerate(zip(rows, lay["heights"])):
            group = isinstance(vals, dict)
            if r > 0:
                k += 1
            if group:
                self.rect(x, yy, w, hh, PAPER2, radius=0)
                n = len(wrap(vals["group"], size, w - 0.2, True))
                self.text(x + 0.1, yy + (hh - n * _lh(size)) / 2, w - 0.2, hh, [vals["group"]], size, color=INK, bold=True)
            else:
                cx = x
                for c, (v, cw) in enumerate(zip(vals, lay["widths"])):
                    link = v if isinstance(v, dict) and v.get("url") else None
                    text = fit_chars(_cell_text(v), size, cw - 0.25) if link else _cell_text(v)
                    color = MUTED if r == 0 else colors.get((k, c), (b.get("tints") or {}).get((k, c), BLUE if link else INK))
                    bold = r == 0 or k in strong or (r > 0 and (k, c) in colors)
                    n = len(wrap(text, size, cw - 0.2, bold))
                    top = yy + (hh - n * _lh(size)) / 2
                    self.text(cx + 0.1, top, cw - 0.2, hh, [text], size, color=color, bold=bold,
                              align="right" if lay["numeric"][c] and c > 0 else "left", url=link["url"] if link else None)
                    cx += cw
            if r > 0 and k in strong:
                self.line(x, yy, x + w, yy, LINE2, 1)
            if r < len(rows) - 1:
                self.line(x, yy + hh, x + w, yy + hh, LINE2 if r == 0 else LINE, 1 if r == 0 else 0.6)
            yy += hh

    def mark(self, x, y, h):
        bx, by, bw, bh = MARK_BOX
        k = h / bh
        for fill, pts in _mark_polys():
            self.poly([(x + (px - bx) * k, y + (py - by) * k) for px, py in pts], fill)

    def frame(self, sl: Slide, n: int, total: int, footer: str):
        dark = sl.kind in ("cover", "section")
        self.page(DARK if dark else PAPER)
        if sl.kind == "cover":
            size = title_size(sl)
            self.text(M, 1.72, CW - 1.0, 0.8, [self.clip(sl.title, size, CW - 1.0, 2 if size < 28 else 1, head=True)], size, color=ON_DARK, head=True, name="Title")
            self.text(M, 1.36, CW, 0.3, [(sl.subtitle or "").upper()], 12, color=GREEN_WICK, bold=True)
            self.mark(M, 0.5, 0.62)
            self.text(M + 0.38, 0.62, 3, 0.4, ["StratLab"], 19, color=ON_DARK, head=True)
            if getattr(self, "mark_line", None):       # price102: the cover has no footer, so the mark and the link go at its foot
                self.text(M, 7.08, CW, 0.24, [self.clip(self.mark_line, 9.5, CW, 1)], 9.5, color=DARK_MUTED)
            return
        if sl.kind == "section":
            size = title_size(sl)
            self.text(M, 2.6, 5.7, 1.3, [self.clip(sl.title, size, 5.7, int(1.33 / _lh(size)), head=True)], size, color=ON_DARK, head=True, name="Title")
            self.text(M, 1.25, 3, 1.2, [sl.part], 66, color=GREEN_WICK, head=True)
            if sl.subtitle:
                size = fit([sl.subtitle], 5.5, 2.4, 17, 13)
                self.text(M, 4.05, 5.5, 2.4, [sl.subtitle], size, color=DARK_MUTED)
            self._contents(sl)
            self._footer(footer, n, total, dark=True)
            return
        size = title_size(sl)
        self.text(M, 0.5, CW - 0.6, 0.6, [self.clip(sl.title, size, CW - 0.6, max(1, int(0.62 / _lh(size))), head=True)], size, color=INK, head=True, name="Title")
        if sl.subtitle:
            two = len(wrap(sl.title, size, CW - 0.6, head=True)) > 1          # under a title on two lines, the headline starts a little lower
            size = headline_size(sl.subtitle)
            self.text(M, 1.16 if two else 1.08, CW, 0.56, [self.clip(sl.subtitle, size, CW, int(0.58 / _lh(size)))], size, color=INK2)
        if sl.eyebrow:
            self.text(M, 0.3, CW - 0.6, 0.22, [self.clip(sl.eyebrow.upper(), 10, CW - 0.6, 1, bold=True)], 10, color=MUTED, bold=True)
        self.mark(W_IN - M - 0.17, 0.32, 0.44)
        self._footer(footer, n, total, dark=False)

    def _footer(self, footer, n, total, dark):
        self.line(M, 7.0, W_IN - M, 7.0, DARK_LINE if dark else LINE2, 0.75)
        col = DARK_MUTED if dark else MUTED
        # price102: a Free plan's deck says "Made with StratLab · stratlab.studio" first on every page, before the theme's public link
        head = MADE_WITH if getattr(self, "mark_line", None) else "StratLab"
        self.text(M, 7.08, FOOT_W, 0.24, [self.clip(footer_fit(head, footer), 9.5, FOOT_W, 1)], 9.5, color=col)
        self.text(W_IN - M - 4, 7.08, 4, 0.24, [f"Not investment advice · {n} / {total}"], 9.5, color=col, align="right")

    def _contents(self, sl):
        x, w = 7.0, W_IN - M - 7.0
        self.text(x, 1.3, w, 0.26, ["IN THIS PART"], 11, color=DARK_MUTED, bold=True)
        rows = sl.contents[:CONTENTS_MAX]
        step = min(0.46, 5.2 / max(1, len(rows)))
        fs = 14 if step >= 0.36 else 12 if step >= 0.27 else BODY_MIN
        for i, (title, page) in enumerate(rows):
            yy = 1.72 + i * step
            self.line(x, yy, x + w, yy, DARK_LINE, 0.75)
            # R35 ("…grade and formulations) and…"): a long slide title is set smaller, then on two lines where its row holds them
            ts = next((z for z in (fs, 12, BODY_MIN) if z <= fs and _width(title, z) <= w - 0.7), BODY_MIN)
            lab = self.label(title, ts, w - 0.7, 2 if step >= 2 * _lh(ts) + 0.03 else 1)
            n = len(wrap(lab, ts, w - 0.7))
            self.text(x, yy + (step - n * ts * 1.25 / 72) / 2, w - 0.7, n * ts * 1.3 / 72, [lab], ts, color=ON_DARK)
            self.text(x + w - 0.6, yy + (step - fs * 1.25 / 72) / 2, 0.6, fs * 1.3 / 72, [str(page)], fs, color=DARK_MUTED, align="right")
        if rows:
            self.line(x, 1.72 + len(rows) * step, x + w, 1.72 + len(rows) * step, DARK_LINE, 0.75)

    def draw(self, sl: Slide, n: int, total: int, footer: str):
        self.frame(sl, n, total, footer)
        for b in sl.blocks:
            getattr(self, "b_" + b["kind"])(b)

    # ----- blocks -----
    def b_text(self, b):
        x, y, w, h = b["box"]
        size = fit(b["paras"], w, h, b.get("size", 14), b.get("floor", BODY_MIN), bold=b.get("bold", False), head=b.get("head", False))
        self.text(x, y, w, h, b["paras"], size, color=b.get("color", INK), bold=b.get("bold", False), head=b.get("head", False),
                  align=b.get("align", "left"))

    def b_stats(self, b):
        x, y, w, h = b["box"]
        items, gap, dark = b["items"], 0.18, b.get("dark")
        cw = (w - gap * (len(items) - 1)) / len(items)
        for i, it in enumerate(items):
            label, value, note = it[0], str(it[1]), (it[2] if len(it) > 2 else None)
            cx = x + i * (cw + gap)
            self.rect(cx, y, cw, h, DARK2 if dark else CARD, line=DARK_LINE if dark else LINE)
            iw = cw - 0.36
            lab = self.label(label, BODY_MIN, iw, 2)
            lh = len(wrap(lab, BODY_MIN, iw)) * _lh(BODY_MIN)
            self.text(cx + 0.18, y + 0.13, iw, lh, [lab], BODY_MIN, color=DARK_MUTED if dark else MUTED)
            ns = 13 if b.get("big") else BODY_MIN            # deck89: a big number's one plain sentence, readable
            vy = y + 0.13 + lh + 0.06
            # R35 (every live cover: "Their market value" with its note and no figure): the figure always has its line; a long note gives way
            # deck177 (the live Defence cover: "44 companies with figures and a market value; 2 more have…"): a note gives way by a shorter
            # whole form (tile_note), never cut
            if note:
                note = tile_note(note, ns, iw, min(0.6 if not b.get("big") else 0.95, max(0.0, y + h - vy - 0.14 - _lh(15))))
            nh = len(wrap(note, ns, iw)) * _lh(ns) if note else 0
            vh = y + h - vy - nh - (0.14 if note else 0.08)
            top = 34 if b.get("big") else 26            # deck89: the findings' big numbers
            vs = fit([value], iw, min(vh, top * 1.3 / 72), top, 15, head=True)       # one line where a size from 26 down to 15 allows
            if len(wrap(value, vs, iw, head=True)) > 1:
                vs = fit([value], iw, vh, top, 13, head=True)
            self.text(cx + 0.18, vy, iw, vh, [value], vs, color=it[3] if len(it) > 3 else (ON_DARK if dark else INK), head=True)
            if note:
                self.text(cx + 0.18, y + h - 0.12 - nh, iw, nh, [note], ns, color=DARK_MUTED if dark else (INK2 if b.get("big") else MUTED))

    def b_stack(self, b):
        x, y, w, h = b["box"]
        step = h / len(b["items"])
        for i, (label, value) in enumerate(b["items"]):
            yy = y + i * step
            self.line(x, yy, x + w, yy, LINE2, 0.75)
            lab = self.label(label, 12, w, 1)
            self.text(x, yy + 0.1, w, max(0.3, len(wrap(lab, 12, w)) * _lh(12)), [lab], 12, color=MUTED)
            self.text(x, yy + 0.42, w, 0.6, [value], 28, color=DOWN if value[:1] in "-−" else INK, head=True)

    def b_cards(self, b):
        for it, (cx, cy, cw, ch) in zip(b["items"], card_boxes(b)):
            self.rect(cx, cy, cw, ch, CARD, line=LINE)
            iw, yy = cw - 0.5, cy + 0.22
            tw = iw - (1.3 if it.get("pill") else 0)
            title = self.label(it["title"], 13, tw, 2, bold=True)
            self.text(cx + 0.25, yy, tw, max(0.6, len(wrap(title, 13, tw, True)) * _lh(13)), [title], 13, color=INK, bold=True)
            if it.get("pill"):
                label, color = it["pill"]
                self.rect(cx + cw - 1.45, yy - 0.02, 1.2, 0.3, color, radius=0.15)
                self.text(cx + cw - 1.45, yy + 0.02, 1.2, 0.26, [self.clip(label, BODY_MIN, 1.1, 1, bold=True)], BODY_MIN, color=WHITE, bold=True, align="center")
            yy += 0.3 * len(wrap(title, 13, tw, True)) + 0.12
            if it.get("value"):
                vs = fit([it["value"]], iw, 0.75, 22, 14, head=True)
                vp = fit_paras([it["value"]], vs, iw, 0.75, head=True)
                self.text(cx + 0.25, yy, iw, 0.75, [it["value"]], vs, color=it.get("value_color", INK), head=True)
                yy += len(wrap(vp[0] if vp else "", vs, iw, head=True)) * _lh(vs) + 0.12
            note_h = (0.12 + min(3, len(wrap(it["note"], BODY_MIN, iw))) * _lh(BODY_MIN)) if it.get("note") else 0
            lines = [str(x) for x in it.get("lines") or [] if x]
            if lines:
                room = cy + ch - 0.18 - yy - note_h
                paras = [("• " if b.get("bullets") else "") + x for x in lines]
                ls = fit(paras, iw, room, b.get("size", 13), BODY_MIN)
                self.text(cx + 0.25, yy, iw, room, paras, ls, color=INK2)
            if it.get("note"):
                self.text(cx + 0.25, cy + ch - 0.16 - note_h + 0.12, iw, note_h - 0.12, [it["note"]], BODY_MIN, color=MUTED)

    def b_flow(self, b):
        placed = flow_layout(b)
        if not placed:
            return
        x, y, w, h = b["box"]
        cols, gap = b.get("cols", 2), 0.3
        cw = (w - gap * (cols - 1)) / cols
        used = sorted({round((px - FLOW_PAD - x) / (cw + gap)) for _, px, _, _, _ in placed})
        bottom = y + h if b.get("fill") else max(py + ph for _, _, py, _, ph in placed) + FLOW_PAD
        ts = b.get("size", FLOW_TEXT)
        for c in used:
            self.rect(x + c * (cw + gap), y, cw, bottom - y, CARD, line=LINE)
        last = {}
        for it, px, py, pw, ph in placed:
            c = round((px - FLOW_PAD - x) / (cw + gap))
            if c in last:
                self.line(px, py - FLOW_SEP / 2, px + pw, py - FLOW_SEP / 2, LINE, 0.75)
            last[c] = True
            yy = py
            if it.get("tags"):
                for row in chip_rows(it["tags"], pw):          # deck181: chips that don't fit beside each other take the next row
                    for label, fg, bg, ox, tw in row:
                        self.rect(px + ox, yy, tw, 0.25, bg, radius=0.12)
                        self.text(px + ox, yy + 0.015, tw, 0.24, [label], BODY_MIN, color=fg, bold=True, align="center")
                    yy += 0.32
            th = len(wrap(it["text"], ts, pw)) * _lh(ts)
            self.text(px, yy, pw, th, [it["text"]], ts, color=INK)
            yy += th
            if it.get("sub"):
                sh = len(wrap(it["sub"], FLOW_SUB, pw)) * _lh(FLOW_SUB)
                self.text(px, yy + 0.07, pw, sh, [it["sub"]], FLOW_SUB, color=BLUE if it.get("url") else MUTED, url=it.get("url"))

    # ---------- infographics (deck163, the owner, 10 Dec: "proper graphical representation of everything ... infographics"): drawn with the
    # shared primitives, so the PDF and the PowerPoint carry the same picture ----------
    def b_split(self, b):
        """A 100% bar split by share (each layer's revenue, the largest companies' market value), the share printed in each part wide
        enough to hold it, and a legend under it: swatch, name, amount, share. items: [(label, value, amount text)]."""
        x, y, w, h = self._title_box(b)
        items = [(str(l), float(v), a) for l, v, a in b["items"] if v and v > 0]
        tot = sum(v for _, v, _ in items)
        if not tot:
            return
        bh = min(0.5, h * 0.28)
        cx = x
        for i, (label, v, _a) in enumerate(items):
            sw = w * v / tot
            col = CAT[i % len(CAT)] if i < len(CAT) else LINE2
            self.rect(cx, y, max(0.01, sw - 0.03), bh, col, radius=0.03)
            share = f"{v / tot * 100:.0f}%"
            if sw > _width(share, 12, True) + 0.16:
                self.text(cx, y + bh / 2 - 0.11, sw - 0.03, 0.24, [share], 12, color=WHITE, bold=True, align="center")
            cx += sw
        rows = len(items)
        cols, amounts = split_cols(items, w)
        per = -(-rows // cols)
        ly, lh = y + bh + 0.16, min(0.3, max(0.22, (h - bh - 0.2) / max(1, per)))
        colw = w / cols
        for i, (label, v, a) in enumerate(items):
            c, r = divmod(i, per)
            lx, yy = x + c * colw, ly + r * lh
            self.rect(lx, yy + 0.05, 0.16, 0.16, CAT[i % len(CAT)] if i < len(CAT) else LINE2, radius=0.03)
            right = f"{a + ' · ' if a and amounts else ''}{v / tot * 100:.1f}%"
            rw = _width(right, 11) + 0.1
            lab = self.label(label, BODY_MIN, colw - 0.34 - rw, 1)
            self.text(lx + 0.24, yy, colw - 0.3 - rw, max(0.26, len(wrap(lab, BODY_MIN, colw - 0.34 - rw)) * _lh(BODY_MIN)), [lab], BODY_MIN, color=INK2)
            self.text(lx + colw - 0.12 - rw, yy, rw, 0.26, [right], 11, color=MUTED, align="right")

    def b_waffle(self, b):
        """A grid of dots, one a company, coloured by group ("70 up, 12 down, 1 flat"): a count seen at a glance. items: [(label, count, color)]."""
        x, y, w, h = self._title_box(b)
        items = [(l, int(n), c) for l, n, c in b["items"] if n]
        total = sum(n for _, n, _ in items)
        if not total:
            return
        leg = 0.32
        per_row = max(10, min(25, int((w * (h - leg)) ** 0.5 * 2.2)))
        rows_n = -(-total // per_row)
        cell = min(w / per_row, (h - leg - 0.05) / max(1, rows_n))
        d = cell * 0.78
        k = 0
        for label, n, col in items:
            for _ in range(n):
                r, c = divmod(k, per_row)
                self.rect(x + c * cell, y + r * cell, d, d, col, radius=d / 2)
                k += 1
        ly, lx = y + rows_n * cell + 0.1, x
        for label, n, col in items:
            t = f"{label}: {n:,}"
            self.rect(lx, ly + 0.05, 0.16, 0.16, col, radius=0.08)
            tw = _width(t, 11) + 0.1
            self.text(lx + 0.22, ly, tw, 0.26, [t], 11, color=INK2)
            lx += 0.22 + tw + 0.3

    def b_steps(self, b):
        """Steps left to right as arrows ("Borrow" > "Lend" > "Earn the spread" > "Lose some loans"), each with a line under it: how the
        work flows. items: [{"title", "text"}]."""
        x, y, w, h = self._title_box(b)
        items = b["items"]
        n = len(items)
        if not n:
            return
        gap, ah = 0.06, 0.62
        sw = (w - gap * (n - 1)) / n
        tip = 0.22
        for i, it in enumerate(items):
            sx = x + i * (sw + gap)
            col = CAT[i % len(CAT)]
            pts = [(sx, y), (sx + sw - tip, y), (sx + sw, y + ah / 2), (sx + sw - tip, y + ah), (sx, y + ah)]
            if i:
                pts.append((sx + tip, y + ah / 2))
            self.poly(pts, col)
            lab = self.label(it["title"], 12, sw - tip - 0.24, 1, bold=True)
            n_ = len(wrap(lab, 12, sw - tip - 0.24, True))
            self.text(sx + (tip if i else 0.12), y + ah / 2 - 0.13 * n_, sw - tip - 0.2, max(0.28, n_ * _lh(12)), [lab], 12,
                      color=WHITE, bold=True)
            if it.get("text"):
                ts = fit([it["text"]], sw - 0.1, h - ah - 0.15, 12, BODY_MIN)
                self.text(sx + 0.05, y + ah + 0.12, sw - 0.1, h - ah - 0.15, [it["text"]], ts, color=INK2)

    def b_strip(self, b):
        """deck163b: one figure's spread on a single line, one dot a company, the median company marked, the two companies at the ends named
        where their names fit whole: how far apart the companies are, at a glance, in little height. items: [(label, value)]; fmt (_fmt kind)."""
        x0, y0, w, h = self._title_box(b)
        pts = sorted([(str(l), float(v)) for l, v in b["items"] if v is not None], key=lambda p: p[1])
        if len(pts) < 2:
            return
        vs = [v for _, v in pts]
        pad = (vs[-1] - vs[0] or abs(vs[-1]) or 1) * 0.06
        ts = nice_ticks(vs[0] - pad, vs[-1] + pad, 5)
        f = tick_fmt(b.get("fmt", "num1t"), ts)
        X = lambda v: x0 + 0.1 + (v - ts[0]) / ((ts[-1] - ts[0]) or 1) * (w - 0.2)      # noqa: E731
        ay = y0 + 0.42
        self.line(x0 + 0.1, ay, x0 + w - 0.1, ay, LINE2, 1.0)
        last = -9.0
        for t in ts:
            s_ = f(t)
            tw = _width(s_, BODY_MIN) + 0.1
            self.line(X(t), ay - 0.04, X(t), ay + 0.04, LINE2, 0.75)
            if X(t) - tw / 2 >= last + 0.08 and X(t) + tw / 2 <= x0 + w + 0.05 and X(t) - tw / 2 >= x0 - 0.05:
                self.text(X(t) - tw / 2, ay + 0.07, tw, 0.22, [s_], BODY_MIN, color=MUTED, align="center")
                last = X(t) + tw / 2
        d = 0.15
        for _, v in pts:
            self.rect(X(v) - d / 2, ay - 0.1 - d / 2, d, d, BLUE, radius=d / 2)
        if len(pts) >= MIN_BASE:
            from statistics import median as _m
            mv = _m(vs)
            self.rect(X(mv) - 0.015, ay - 0.3, 0.03, 0.38, DOWN, radius=0)
        for (label, v), side in ((pts[0], "left"), (pts[-1], "right")):
            name = short_name(label, BODY_MIN, w * 0.42)
            if not name:
                continue
            tw = _width(name, BODY_MIN) + 0.06
            lx = max(x0, min(X(v) - tw / 2, x0 + w - tw))
            self.text(lx, y0, tw, 0.22, [name], BODY_MIN, color=INK2, align="center")

    def b_scatter(self, b):
        """deck163b: a dot chart, one dot a company, across by one figure and up by another (P/B against ROE), the median company's two
        figures as thin lines, each dot named beside it where the name fits whole and clear of the others (else the dot stands unnamed; every
        company is on the page's table). items: [(label, x, y)]; xname, yname; xfmt, yfmt (_fmt kinds)."""
        x0, y0, w, h = self._title_box(b)
        pts = [(str(l), float(a), float(c)) for l, a, c in b["items"] if a is not None and c is not None]
        if len(pts) < 2:
            return
        xs, ys = [p[1] for p in pts], [p[2] for p in pts]

        def ticks(vs):                  # a little room past the outer dots, so none sits on the frame
            lo, hi = min(vs), max(vs)
            pad = (hi - lo or abs(hi) or 1) * 0.06
            return nice_ticks(0.0 if 0 <= lo < 0.25 * hi else lo - pad, hi + pad)
        xt, yt = ticks(xs), ticks(ys)

        fx, fy = tick_fmt(b.get("xfmt", "num1t"), xt), tick_fmt(b.get("yfmt", "num1t"), yt)
        ylab = [fy(t) for t in yt]
        lw = max(_width(t, BODY_MIN) for t in ylab) + 0.12
        self.text(x0, y0, w, 0.24, [f"Up: {b.get('yname', '')}"], BODY_MIN, color=MUTED)
        px, py, pw, ph = x0 + lw, y0 + 0.34, w - lw - 0.15, h - 0.34 - 0.62
        if ph < 0.6 or pw < 1.5:
            return
        X = lambda v: px + (v - xt[0]) / ((xt[-1] - xt[0]) or 1) * pw      # noqa: E731
        Y = lambda v: py + ph - (v - yt[0]) / ((yt[-1] - yt[0]) or 1) * ph      # noqa: E731
        self.rect(px, py, pw, ph, CARD, line=LINE, radius=0)
        for t, s_ in zip(yt, ylab):
            self.line(px, Y(t), px + pw, Y(t), LINE, 0.5)
            self.text(x0, Y(t) - 0.1, lw - 0.08, 0.22, [s_], BODY_MIN, color=MUTED, align="right")
        last = -9.0
        for t in xt:
            s_ = fx(t)
            tw = _width(s_, BODY_MIN) + 0.1
            self.line(X(t), py, X(t), py + ph, LINE, 0.5)
            if X(t) - tw / 2 >= last + 0.05 and X(t) + tw / 2 <= x0 + w + 0.05:          # no tick label over another
                self.text(X(t) - tw / 2, py + ph + 0.05, tw, 0.22, [s_], BODY_MIN, color=MUTED, align="center")
                last = X(t) + tw / 2
        self.text(px, py + ph + 0.32, pw, 0.24, [f"Across: {b.get('xname', '')}"], BODY_MIN, color=MUTED, align="center")
        if len(pts) >= MIN_BASE and b.get("median", True):          # the median company's figures, a median of 3 or more only
            from statistics import median as _m
            mx, my = _m(xs), _m(ys)
            self.line(X(mx), py, X(mx), py + ph, MUTED, 1.0)
            self.line(px, Y(my), px + pw, Y(my), MUTED, 1.0)
        d = 0.14
        taken = [(X(a) - d / 2, Y(c) - d / 2, d, d) for _, a, c in pts]
        for i, (label, a, c) in enumerate(pts):
            cx, cy = X(a), Y(c)
            self.rect(cx - d / 2, cy - d / 2, d, d, (b.get("colors") or [BLUE] * len(pts))[i], radius=d / 2)
        def clear(r):
            rx, ry, rw, rh = r
            return rx >= px and rx + rw <= px + pw and ry >= py and ry + rh <= py + ph and \
                not any(rx < ox + ow and ox < rx + rw and ry < oy + oh and oy < ry + rh for ox, oy, ow, oh in taken)
        for label, a, c in pts:
            cx, cy = X(a), Y(c)
            name = short_name(label, BODY_MIN, min(1.8, pw * 0.45))
            if not name:
                continue
            tw = _width(name, BODY_MIN) + 0.06
            for r in ((cx + d / 2 + 0.04, cy - 0.11, tw, 0.22), (cx - d / 2 - 0.04 - tw, cy - 0.11, tw, 0.22),
                      (cx - tw / 2, cy - d / 2 - 0.24, tw, 0.22), (cx - tw / 2, cy + d / 2 + 0.02, tw, 0.22)):
                if clear(r):
                    self.text(r[0], r[1], r[2], r[3], [name], BODY_MIN, color=INK2)
                    taken.append(r)
                    break


def _fmt(kind: str):
    """(python formatter, spreadsheet number format) for a chart's values."""
    return {"pct": (lambda v: _pc(v), '0.0"%"'), "pct0": (lambda v: f"{v:g}%".replace("-", MINUS), '0"%"'), "pctw": (lambda v: _pcw(v, True), 'General"%"'),
            "chg": (lambda v: f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):.1f}%", '+0.0"%";-0.0"%";0.0"%"'),
            "x": (lambda v: f"{v:.1f}x", '0.0"x"'), "num1": (lambda v: f"{v:,.1f}", "#,##0.0"),
            # the theme deck's one formatter (R18): a whole value prints whole (15%, 43x), any other with one decimal; its values come rounded
            # to one decimal, so the spreadsheet's General prints them the same way
            "pct1": (lambda v: whole_figures(_pc(v)), 'General"%"'), "chg1": (lambda v: whole_figures(_chg(v)), '+General"%";-General"%";General"%"'),
            "x1": (lambda v: whole_figures(f"{v:.1f}x"), 'General"x"'), "num1t": (lambda v: whole_figures(f"{v:,.1f}"), "General"),
            # LIVE7A-014: a chart one of whose values has a decimal prints every value with one
            "pctk1": (lambda v: _pc(v), '0.0"%"'), "chgk1": (lambda v: _chg(v), '+0.0"%";-0.0"%";0.0"%"'),
            "xk1": (lambda v: f"{v:.1f}x", '0.0"x"'), "numk1": (lambda v: f"{v:,.1f}", "#,##0.0"),
            # deck89: amounts of money on a bar, as the tables print them (₹ crore in Indian grouping, lakh crore from 1,00,000; $ million)
            "inr": (lambda v: cap_inr(v), '[>=10000000]"₹"##\\,##\\,##\\,##0" cr";[>=100000]"₹"##\\,##\\,##0" cr";"₹"##,##0" cr"'),
            "usd": (lambda v: money(v, "$ million"), '"$"#,##0" m"'), "pts": (lambda v: _pts(v), '+0.0" pts";-0.0" pts";0.0" pts"')}.get(kind, (lambda v: f"{v:,.0f}", "#,##0"))


# ---------- guide168: a money-flow diagram and an icon grid, drawn from the shared primitives (both files and the layout check draw them) ----
MAP_NAME = 12                   # an actor's name in its box
MAP_HUB = 14                    # the centre's name


def _map_box(b: dict) -> tuple:
    x, y, w, h = b["box"]
    top = chart_top(b)
    return x, y + top, w, h - top


def moneymap_layout(b: dict) -> dict:
    """Where a money-flow diagram's parts go (b_moneymap): the industry's own companies (items[0]) as a tall box in the middle, those who
    pay them on the left and those they pay on the right (an actor paid and paying goes where its flows mostly go), one arrow a flow from
    payer to payee with what it is for written beside it, and any flow between two outer actors (or past two of one actor's) written as a
    line under the picture. items: [{"title", "text"}]; flows: [{"a", "b", "text"}] (indices into items, money from a to b)."""
    x, y, w, h = _map_box(b)
    items, flows = b.get("items") or [], [f for f in b.get("flows") or [] if f.get("a") != f.get("b")]
    n = len(items)
    hub_fl: dict = {}
    also = []
    for f in flows:
        a, c = f["a"], f["b"]
        if 0 in (a, c) and len(hub_fl.setdefault(c if a == 0 else a, [])) < 2:
            hub_fl[c if a == 0 else a].append(f)
        else:
            also.append(f)
    side = {}
    for i in range(1, n):
        fl = hub_fl.get(i, [])
        pays = sum(1 for f in fl if f["a"] == i)
        side[i] = "L" if pays * 2 > len(fl) else "R" if pays * 2 < len(fl) else None
    for i in range(1, n):                     # undecided (paid and paying, or only flows with other actors): the side with fewer
        if side[i] is None:
            side[i] = "L" if sum(1 for s in side.values() if s == "L") <= sum(1 for s in side.values() if s == "R") else "R"
    for _ in range(n):                        # no side more than one actor fuller than the other while an actor paid and paying can move
        ls, rs = [i for i in side if side[i] == "L"], [i for i in side if side[i] == "R"]
        big, small = (ls, "R") if len(ls) > len(rs) + 2 else (rs, "L") if len(rs) > len(ls) + 2 else (None, None)
        if not big:
            break
        mover = next((i for i in reversed(big) if len({f["a"] == i for f in hub_fl.get(i, [])}) != 1), big[-1])
        side[mover] = small
    low = lambda t: t if t[1:2].isupper() else t[:1].lower() + t[1:]      # noqa: E731  ("Room nights" as "room nights", "GST" kept)
    also_lines = [f"Also, from {items[f['a']]['title']} to {items[f['b']]['title']}: {low(f['text'])}." for f in also]
    also_h = (sum(len(wrap(t, BODY_MIN, w)) for t in also_lines) * _lh(BODY_MIN) + 0.12) if also_lines else 0.0
    H = h - also_h
    nw = min(2.2, w * 0.21)
    hw = min(2.4, w * 0.22)
    g = (w - 2 * nw - hw) / 2
    hx = x + nw + g
    out = {"hub": (hx, y, hw, H), "nodes": {}, "roles": {}, "arrows": [], "also": also_lines, "also_box": (x, y + H + 0.12, w, also_h - 0.12)}
    for s_, nx in (("L", x), ("R", hx + hw + g)):
        mine = [i for i in range(1, n) if side[i] == s_]
        if not mine:
            continue
        slot = H / len(mine)
        for k, i in enumerate(mine):
            name = items[i]["title"]
            nl = len(wrap(name, MAP_NAME, nw - 0.2, True))
            bh = max(0.5, nl * _lh(MAP_NAME) + 0.22)
            role = str(items[i].get("text") or "")
            room = slot - bh - 0.2
            while role and len(wrap(role, BODY_MIN, nw)) * _lh(BODY_MIN) > room:
                role = _shorter(role) or ""
            rh = len(wrap(role, BODY_MIN, nw)) * _lh(BODY_MIN) if role else 0.0
            top = y + k * slot + (slot - bh - (rh + 0.08 if role else 0)) / 2
            out["nodes"][i] = (nx, top, nw, bh, s_)
            if role:
                out["roles"][i] = (role, (nx, top + bh + 0.08, nw, rh))
            fl = hub_fl.get(i, [])
            cy = top + bh / 2
            offs = [0.0] if len(fl) == 1 else [-0.12, 0.12]
            lw = g - 0.2
            for j, f in enumerate(fl):
                ay = cy + offs[j]
                x1, x2 = (nx + nw + 0.05, hx - 0.05) if s_ == "L" else (hx + hw + 0.05, nx - 0.05)
                start, end = (x1, x2) if (f["a"] == i) == (s_ == "L") else (x2, x1)
                lines = len(wrap(f["text"], BODY_MIN, lw))
                lh = lines * _lh(BODY_MIN)
                ly = ay - 0.05 - lh if j == 0 else ay + 0.06
                out["arrows"].append({"from": (start, ay), "to": (end, ay), "label": f["text"], "box": (min(x1, x2) + 0.1, ly, lw, lh)})
    return out


def moneymap_fits(b: dict) -> bool:
    """Whether every actor's name and every flow's words show whole in the diagram (the guide shortens or leaves out what doesn't)."""
    lay = moneymap_layout(b)
    x, y, w, h = _map_box(b)
    if not lay["nodes"] and len(b.get("items") or []) > 1:
        return False
    hx, hy, hw, hh = lay["hub"]
    if len(wrap(b["items"][0]["title"], MAP_HUB, hw - 0.24, True)) > 3:
        return False
    for i, (nx, ny, nw, nh, _s) in lay["nodes"].items():
        if len(wrap(b["items"][i]["title"], MAP_NAME, nw - 0.2, True)) > 2 or ny < y - 0.01 or ny + nh > y + lay["hub"][3] + 0.01:
            return False
    for a in lay["arrows"]:
        lx, ly, lw, lh = a["box"]
        if lw < 0.9 or len(wrap(a["label"], BODY_MIN, lw)) > 2 or any(_width(t, BODY_MIN) > lw for t in a["label"].split()):
            return False
    return lay["also_box"][1] + lay["also_box"][3] <= y + h + 0.02


def icons_layout(b: dict, size: float | None = None) -> tuple[list[tuple], bool]:
    """An icon grid's cells (b_icons): (x, y, w, h) of each item, rows as tall as their fullest item, and whether every item shows whole in
    the box at `size`. items: [{"badge", "title", "text", "sub"}]; cols."""
    x, y, w, h = _map_box(b)
    items = b.get("items") or []
    if not items:
        return [], True
    size = size or b.get("size", 12)
    cols = max(1, min(b.get("cols", 2), len(items)))
    rows = -(-len(items) // cols)
    gx = 0.35
    cw = (w - gx * (cols - 1)) / cols
    tw = cw - ICON_D - 0.18
    heights = []
    for it in items:
        hh = len(wrap(it.get("title") or "", size, tw, True)) * _lh(size) if it.get("title") else 0
        hh += (0.04 + len(wrap(it["text"], size, tw)) * _lh(size)) if it.get("text") else 0
        hh += (0.06 + len(wrap(it["sub"], BODY_MIN, tw)) * _lh(BODY_MIN)) if it.get("sub") else 0
        heights.append(max(ICON_D, hh))
    rh = [max(heights[r * cols:(r + 1) * cols]) for r in range(rows)]
    gap = 0.22 if rows < 2 else min(0.6, max(0.22, (h - sum(rh)) / (rows - 1)))
    cells, yy = [], y
    for r in range(rows):
        for c in range(cols):
            if r * cols + c < len(items):
                cells.append((x + c * (cw + gx), yy, cw, rh[r]))
        yy += rh[r] + gap
    return cells, sum(rh) + 0.22 * (rows - 1) <= h + 0.01


ICON_D = 0.44                   # an icon grid's badge


def _arrow(self, x1, y1, x2, y2, color, width=1.5):
    """A straight arrow from (x1, y1) to (x2, y2), its head a filled triangle (the shared primitives only)."""
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    hl, hw_ = 0.13, 0.075
    bx, by = x2 - hl * math.cos(ang), y2 - hl * math.sin(ang)
    self.line(x1, y1, bx, by, color, width)
    px, py = -math.sin(ang) * hw_, math.cos(ang) * hw_
    self.poly([(x2, y2), (bx + px, by + py), (bx - px, by - py)], color)


def _b_moneymap(self, b):
    """guide168: how the money flows between an industry's actors (moneymap_layout): boxes, arrows from payer to payee, what each payment
    is for beside its arrow."""
    if b.get("title") or b.get("how"):
        self._title_box(b)
    lay = moneymap_layout(b)
    items = b["items"]
    hx, hy, hw, hh = lay["hub"]
    for a in lay["arrows"]:
        _arrow(self, *a["from"], *a["to"], INK2)
        lx, ly, lw, lh = a["box"]
        self.text(lx, ly, lw, lh, [a["label"]], BODY_MIN, color=INK2, align="center")
    self.rect(hx, hy, hw, hh, BLUE, radius=0.1)
    name, role = items[0]["title"], str(items[0].get("text") or "")
    nh = len(wrap(name, MAP_HUB, hw - 0.24, True)) * _lh(MAP_HUB)
    while role and len(wrap(role, BODY_MIN, hw - 0.3)) * _lh(BODY_MIN) > max(0.0, hh / 2 - nh / 2 - 0.25):
        role = _shorter(role) or ""
    rh = len(wrap(role, BODY_MIN, hw - 0.3)) * _lh(BODY_MIN) if role else 0
    ty = hy + hh / 2 - (nh + (rh + 0.1 if role else 0)) / 2
    self.text(hx + 0.12, ty, hw - 0.24, nh, [name], MAP_HUB, color=WHITE, bold=True, align="center")
    if role:
        self.text(hx + 0.15, ty + nh + 0.1, hw - 0.3, rh, [role], BODY_MIN, color=BLUE_SOFT, align="center")
    for k, (i, (nx, ny, nw, nh_, _s)) in enumerate(sorted(lay["nodes"].items())):
        col = CAT[(k + 1) % len(CAT)]
        self.rect(nx, ny, nw, nh_, col, radius=0.08)
        th = len(wrap(items[i]["title"], MAP_NAME, nw - 0.2, True)) * _lh(MAP_NAME)
        self.text(nx + 0.1, ny + (nh_ - th) / 2, nw - 0.2, th, [items[i]["title"]], MAP_NAME, color=WHITE, bold=True, align="center")
    for i, (role, (rx, ry, rw, rh_)) in lay["roles"].items():
        self.text(rx, ry, rw, rh_, [role], BODY_MIN, color=MUTED, align="center")
    if lay["also"]:
        ax, ay, aw, ah = lay["also_box"]
        self.text(ax, ay, aw, ah, lay["also"], BODY_MIN, color=INK2, gap=0)


def _b_icons(self, b):
    """guide168: items in a grid, each with a round badge (a number or a short mark), its name in bold and its plain line (icons_layout)."""
    if b.get("title") or b.get("how"):
        self._title_box(b)
    size = b.get("size", 12)
    cells, _ok = icons_layout(b, size)
    for i, (it, (cx, cy, cw, ch)) in enumerate(zip(b["items"], cells)):
        col = it.get("color") or CAT[i % len(CAT)]
        self.rect(cx, cy, ICON_D, ICON_D, col, radius=ICON_D / 2)
        badge = str(it.get("badge") or i + 1)
        bs = 13 if len(badge) <= 2 else BODY_MIN
        self.text(cx, cy + ICON_D / 2 - _lh(bs) / 2 - 0.01, ICON_D, _lh(bs) + 0.02, [badge], bs, color=WHITE, bold=True, align="center")
        tx, tw = cx + ICON_D + 0.18, cw - ICON_D - 0.18
        yy = cy
        if it.get("title"):
            th = len(wrap(it["title"], size, tw, True)) * _lh(size)
            self.text(tx, yy, tw, th, [it["title"]], size, color=INK, bold=True)
            yy += th + 0.04
        if it.get("text"):
            th = len(wrap(it["text"], size, tw)) * _lh(size)
            self.text(tx, yy, tw, th, [it["text"]], size, color=INK2)
            yy += th + 0.06
        if it.get("sub"):
            sh = len(wrap(it["sub"], BODY_MIN, tw)) * _lh(BODY_MIN)
            self.text(tx, yy, tw, sh, [it["sub"]], BODY_MIN, color=MUTED)


Canvas.b_moneymap = _b_moneymap
Canvas.b_icons = _b_icons


LANE_TIP = 0.15                 # a lane's step arrow's point


def lanes_layout(b: dict, size: float | None = None) -> tuple[list[dict], bool]:
    """Where each lane of a step-flow table goes (b_lanes): a lane a row, its name in a coloured box on the left and its steps as arrows to
    its right, each with its name and its plain line inside; rows as tall as their fullest step. ([{"y", "h", "label": (x, w), "steps":
    [(x, w, text x, text w)]}], whether all of it shows whole in the box). items: [{"title", "sub", "color", "steps": [{"title", "text"}]}]."""
    x, y, w, h = _map_box(b)
    size = size or b.get("size", 12)
    lw = min(2.0, w * 0.17)
    out, yy, total = [], y, 0.0
    for ln in b.get("items") or []:
        steps = ln.get("steps") or []
        n = max(1, len(steps))
        sx0 = x + lw + 0.12
        cw = (x + w - sx0 - 0.06 * (n - 1)) / n
        need = len(wrap(ln["title"], 12, lw - 0.24, True)) * _lh(12) + 0.26
        if ln.get("sub"):
            need += len(wrap(ln["sub"], BODY_MIN, lw - 0.24)) * _lh(BODY_MIN) + 0.06
        cells = []
        for k, st in enumerate(steps):
            sx = sx0 + k * (cw + 0.06)
            tx = sx + (LANE_TIP if k else 0) + 0.1
            tw = cw - LANE_TIP - (LANE_TIP if k else 0) - 0.16
            hh = 0.2 + len(wrap(st["title"], size, tw, True)) * _lh(size)
            if st.get("text"):
                hh += 0.04 + len(wrap(st["text"], size, tw)) * _lh(size)
            need = max(need, hh)
            cells.append((sx, cw, tx, tw))
        lh_ = max(0.72, need)
        out.append({"y": yy, "h": lh_, "label": (x, lw), "steps": cells})
        yy += lh_ + 0.12
        total += lh_ + 0.12
    return out, (total - 0.12 if out else 0) <= h + 0.01


def _b_lanes(self, b):
    """guide168: how each part of an industry earns, a lane a part (lanes_layout)."""
    if b.get("title") or b.get("how"):
        self._title_box(b)
    size = b.get("size", 12)
    lay, _ok = lanes_layout(b, size)
    for i, (ln, g) in enumerate(zip(b["items"], lay)):
        lx, lw = g["label"]
        col = ln.get("color") or CAT[i % len(CAT)]
        self.rect(lx, g["y"], lw, g["h"], col, radius=0.08)
        th = len(wrap(ln["title"], 12, lw - 0.24, True)) * _lh(12)
        sh = len(wrap(ln["sub"], BODY_MIN, lw - 0.24)) * _lh(BODY_MIN) if ln.get("sub") else 0
        ty = g["y"] + (g["h"] - th - (sh + 0.06 if sh else 0)) / 2
        self.text(lx + 0.12, ty, lw - 0.24, th, [ln["title"]], 12, color=WHITE, bold=True)
        if sh:
            self.text(lx + 0.12, ty + th + 0.06, lw - 0.24, sh, [ln["sub"]], BODY_MIN, color=WHITE)
        for k, (st, (sx, cw, tx, tw)) in enumerate(zip(ln.get("steps") or [], g["steps"])):
            y0, y1 = g["y"], g["y"] + g["h"]
            pts = [(sx, y0), (sx + cw - LANE_TIP, y0), (sx + cw, (y0 + y1) / 2), (sx + cw - LANE_TIP, y1), (sx, y1)]
            if k:
                pts.append((sx + LANE_TIP, (y0 + y1) / 2))
            self.poly(pts, CHIP)
            yy = y0 + 0.1
            t1 = len(wrap(st["title"], size, tw, True)) * _lh(size)
            self.text(tx, yy, tw, t1, [st["title"]], size, color=col, bold=True)
            if st.get("text"):
                t2 = len(wrap(st["text"], size, tw)) * _lh(size)
                self.text(tx, yy + t1 + 0.04, tw, t2, [st["text"]], size, color=INK2)


Canvas.b_lanes = _b_lanes


# ---------- PowerPoint ----------
class PptxRenderer(Canvas):
    def __init__(self):
        from pptx import Presentation
        from pptx.util import Inches
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W_IN), Inches(H_IN)
        self.s = None

    @staticmethod
    def rgb(h):
        from pptx.dml.color import RGBColor
        return RGBColor.from_string(h)

    def page(self, bg):
        self.s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.s.background.fill.solid()
        self.s.background.fill.fore_color.rgb = self.rgb(bg)

    def text(self, x, y, w, h, paras, size, color=INK, bold=False, head=False, align="left", url=None, name=None, gap=0.35):
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Inches, Pt
        tb = self.s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(max(h, 0.1)))
        if name:
            tb.name = name
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, para in enumerate(fit_paras(paras, size, w, h, bold, head, gap) or [""]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = {"right": PP_ALIGN.RIGHT, "center": PP_ALIGN.CENTER}.get(align, PP_ALIGN.LEFT)
            p.space_after = Pt(size * gap)
            r = p.add_run()
            r.text = str(para)
            self._saw(para)
            f = r.font
            f.size, f.bold = Pt(size), bold
            f.name = "Georgia" if head else "Calibri"
            f.color.rgb = self.rgb(color)
            if url:
                r.hyperlink.address = url
        return tb

    def rect(self, x, y, w, h, fill, line=None, radius=0.08):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Inches, Pt
        shp = self.s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        if radius:
            shp.adjustments[0] = min(0.5, radius / max(min(w, h), 0.01))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        if line:
            shp.line.color.rgb = self.rgb(line)
            shp.line.width = Pt(0.75)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        return shp

    def line(self, x1, y1, x2, y2, color, width=0.75):
        from pptx.enum.shapes import MSO_CONNECTOR
        from pptx.util import Inches, Pt
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb = self.rgb(color)
        c.line.width = Pt(width)

    def poly(self, pts, fill):
        from pptx.util import Emu
        e = [(int(px * 914400), int(py * 914400)) for px, py in pts]
        ff = self.s.shapes.build_freeform(e[0][0], e[0][1], scale=1.0)
        ff.add_line_segments(e[1:], close=True)
        shp = ff.convert_to_shape(Emu(0), Emu(0))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        shp.line.fill.background()
        shp.shadow.inherit = False

    @staticmethod
    def _cell_lines(cell, top=None, bottom=None):
        """A table cell's borders: only the rules given (top, bottom), as the app's tables draw them."""
        from lxml import etree
        from pptx.oxml.ns import qn
        pr = cell._tc.get_or_add_tcPr()
        for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
            for old in pr.findall(qn(tag)):
                pr.remove(old)
        for k, (tag, color) in enumerate((("a:lnL", None), ("a:lnR", None), ("a:lnT", top), ("a:lnB", bottom))):
            ln = etree.Element(qn(tag), w=str(9525 if color else 0))
            if color:
                etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr"), val=color)
            else:
                etree.SubElement(ln, qn("a:noFill"))
            pr.insert(k, ln)

    def b_table(self, b):
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.oxml.ns import qn
        from pptx.util import Emu, Inches, Pt
        x, y, w, h = b["box"]
        lay = table_layout(b, w, h)
        rows = [b["head"]] + lay["rows"]
        self.rect(x - 0.05, y - 0.05, w + 0.1, sum(lay["heights"]) + 0.1, CARD, line=LINE, radius=0.06)
        shape = self.s.shapes.add_table(len(rows), len(b["head"]), Inches(x), Inches(y), Inches(w), Inches(sum(lay["heights"])))
        t = shape.table
        t._tbl.tblPr.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # no style, no grid
        for i, cw in enumerate(lay["widths"]):
            t.columns[i].width = Emu(int(Inches(cw)))
        for r, hh in enumerate(lay["heights"]):
            t.rows[r].height = Emu(int(Inches(hh)))
        strong = set(b.get("strong") or ())
        colors = b.get("colors") or {}
        k = -1                                      # the index of a plain row among the given rows, as `colors` and `strong` count them
        for r, vals in enumerate(rows):
            group = isinstance(vals, dict)
            if r > 0:
                k += 1
            if group:
                t.cell(r, 0).merge(t.cell(r, len(b["head"]) - 1))
                vals = [vals["group"]] + [""] * (len(b["head"]) - 1)
            for c, v in enumerate(vals):
                cell = t.cell(r, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = self.rgb(PAPER2 if group else CARD)
                self._cell_lines(cell, top=LINE2 if (r > 0 and k in strong) else None, bottom=LINE2 if r == 0 else LINE)
                cell.margin_left = cell.margin_right = Inches(0.1)
                cell.margin_top = cell.margin_bottom = Inches(0.03)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                if group and c > 0:
                    continue
                p = cell.text_frame.paragraphs[0]
                link = v if isinstance(v, dict) and v.get("url") else None
                run = p.add_run()
                text = _cell_text(v)
                run.text = fit_chars(text, lay["size"], lay["widths"][c] - 0.25) if link else text
                f = run.font
                f.size, f.name = Pt(lay["size"]), "Calibri"
                f.bold = r == 0 or group or k in strong or (r > 0 and (k, c) in colors)
                f.color.rgb = self.rgb(MUTED if r == 0 else colors.get((k, c), (b.get("tints") or {}).get((k, c), BLUE if link else INK)))
                if link:
                    run.hyperlink.address = link["url"]
                if lay["numeric"][c] and c > 0 and not group:
                    p.alignment = PP_ALIGN.RIGHT

    def _chart_base(self, ch, legend: bool):
        from pptx.enum.chart import XL_LEGEND_POSITION
        from pptx.util import Pt
        ch.font.name, ch.font.size = "Calibri", Pt(11)
        ch.font.color.rgb = self.rgb(MUTED)
        ch.has_legend = legend
        if legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.TOP, False
            ch.legend.font.size = Pt(11)

    @staticmethod
    def _no_label(point):
        """deck171: one value's label on a chart not printed (its dLbl deleted)."""
        from pptx.oxml.ns import qn
        dl = point.data_label._get_or_add_dLbl()
        for child in list(dl):
            if child.tag != qn("c:idx"):
                dl.remove(child)
        dl.append(dl.makeelement(qn("c:delete"), {"val": "1"}))

    def b_columns(self, b):
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
        from pptx.util import Inches, Pt
        x, y, w, h = self._title_box(b)
        cp = column_plot(b, w, h)             # deck171: as the PDF lays it out
        if cp["key"]:
            self.text(x, y + h - cp["key_h"] + 0.04, w, cp["key_h"] - 0.04, [cp["key"]], BODY_MIN, color=MUTED)
            h -= cp["key_h"]
        cd = CategoryChartData()
        cd.categories = [" ".join(ls) for ls in cp["labels"]]
        self._saw(*cd.categories, *(name for name, _, _ in b["series"]))
        for name, vals, _ in b["series"]:
            cd.add_series(name, vals)
        ch = self.s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        self._chart_base(ch, True)
        plot = ch.plots[0]
        plot.gap_width, plot.overlap = 55, -10
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size, dl.font.color.rgb = Pt(11), self.rgb(INK2)
        small = max((abs(v) for _, vs, _ in b["series"] for v in vs if v is not None), default=0) < 100
        # Indian figures grouped as the tables are (12,34,567), never 1,234,567 (DD-053)
        fmt = _fmt(b["fmt"])[1] if b.get("fmt") else ("#,##0.0;-#,##0.0" if small else INDIAN_FORMAT if b.get("inr") else "#,##0")
        dl.number_format, dl.number_format_is_linked = fmt, False
        dl.position = XL_LABEL_POSITION.OUTSIDE_END
        for series, (_, _, color), on in zip(ch.series, b["series"], cp["show"]):
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = self.rgb(color)
            series.invert_if_negative = False
            for j, shown in enumerate(on):            # deck171: a label that would touch another is not printed (as in the PDF)
                if not shown:
                    self._no_label(series.points[j])
        va = ch.value_axis
        va.minimum_scale, va.maximum_scale = cp["scale"][0], cp["scale"][1]
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = self.rgb(LINE)
        va.format.line.fill.background()
        va.tick_labels.font.size, va.tick_labels.font.color.rgb = Pt(11), self.rgb(MUTED)
        if b.get("inr") and not small and not b.get("fmt"):
            va.tick_labels.number_format, va.tick_labels.number_format_is_linked = INDIAN_FORMAT, False
        ca = ch.category_axis
        ca.tick_labels.font.size, ca.tick_labels.font.color.rgb = Pt(11), self.rgb(INK2)
        ca.format.line.color.rgb = self.rgb(LINE2)

    def b_hbars(self, b):
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
        from pptx.util import Inches, Pt
        x, y, w, h = self._title_box(b)
        cd = CategoryChartData()
        _, labels, fs = hbar_labels(b["cats"], w, h)
        cd.categories = [" ".join(ls) for ls in labels]
        self._saw(*cd.categories)
        cd.add_series(b.get("title") or "", b["vals"])
        ch = self.s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        self._chart_base(ch, False)
        plot = ch.plots[0]
        plot.gap_width = 45
        plot.has_data_labels = True
        plot.data_labels.number_format, plot.data_labels.number_format_is_linked = _fmt(b.get("fmt", "pct"))[1], False
        plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        plot.data_labels.font.size = Pt(11)
        plot.data_labels.font.color.rgb = self.rgb(INK2)
        ser = ch.series[0]
        ser.invert_if_negative = False
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = self.rgb(BLUE)
        for j, color in enumerate(b.get("colors") or []):
            pt = ser.points[j]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = self.rgb(color)
        ch.value_axis.visible = False
        ch.value_axis.has_major_gridlines = False
        ch.category_axis.reverse_order = True
        ch.category_axis.format.line.color.rgb = self.rgb(LINE2)
        ch.category_axis.tick_labels.font.color.rgb = self.rgb(INK)
        ch.category_axis.tick_labels.font.size = Pt(fs)

    def b_lines(self, b):
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_MARKER_STYLE
        from pptx.enum.dml import MSO_LINE_DASH_STYLE
        from pptx.util import Inches, Pt
        b = drawn_lines(b)
        if not b["series"]:
            return
        x, y, w, h = self._title_box(b)
        cd = CategoryChartData()
        short = axis_labels(b["cats"], w - 0.9, 11)              # y57: the slide's chart says the same labels as the PDF's, never run together
        cd.categories = [c or " " * (i + 1) for i, c in enumerate(short)]
        self._saw(*short, *(x[0] for x in b["series"]))
        for name, vals, *_ in b["series"]:
            cd.add_series(name, vals)
        ch = self.s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS if b.get("labels") else XL_CHART_TYPE.LINE, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        self._chart_base(ch, True)
        for series, (_, _, color, *dash) in zip(ch.series, b["series"]):
            series.smooth = False
            series.format.line.color.rgb = self.rgb(color)
            series.format.line.width = Pt(2.25)
            if dash and dash[0]:
                series.format.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            series.marker.style = XL_MARKER_STYLE.CIRCLE if b.get("labels") else XL_MARKER_STYLE.NONE
            if b.get("labels"):
                series.marker.format.fill.solid()
                series.marker.format.fill.fore_color.rgb = self.rgb(color)
                series.marker.format.line.color.rgb = self.rgb(color)
        if b.get("labels"):
            plot = ch.plots[0]
            plot.has_data_labels = True
            plot.data_labels.number_format, plot.data_labels.number_format_is_linked = _fmt(b.get("fmt", "pct"))[1], False
            plot.data_labels.position = XL_LABEL_POSITION.ABOVE
            plot.data_labels.font.size = Pt(11)
        va = ch.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = self.rgb(LINE)
        va.format.line.fill.background()
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = _fmt(b.get("fmt", "pct"))[1], False
        va.tick_labels.font.size = Pt(11)
        ch.category_axis.tick_labels.font.size = Pt(11)
        ch.category_axis.format.line.color.rgb = self.rgb(LINE2)

    def bytes(self) -> bytes:
        buf = io.BytesIO()
        self.prs.save(buf)
        return buf.getvalue()


# ---------- PDF ----------
class PdfRenderer(Canvas):
    def __init__(self, title: str):
        from reportlab.pdfgen import canvas
        _fonts()
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=(W_IN * 72, H_IN * 72))
        self.c.setTitle(title)
        self.c.setAuthor("StratLab")
        self.started = False

    @staticmethod
    def col(h):
        from reportlab.lib.colors import HexColor
        return HexColor("#" + h)

    def _y(self, y):                 # inches from the top to points from the bottom
        return (H_IN - y) * 72

    def page(self, bg):
        if self.started:
            self.c.showPage()
        self.started = True
        self.rect(0, 0, W_IN, H_IN, bg, radius=0)

    def rect(self, x, y, w, h, fill, line=None, radius=0.08):
        self.c.setFillColor(self.col(fill))
        self.c.setStrokeColor(self.col(line or fill))
        self.c.setLineWidth(0.75)
        if radius:
            self.c.roundRect(x * 72, self._y(y + h), w * 72, h * 72, radius * 72, stroke=1 if line else 0, fill=1)
        else:
            self.c.rect(x * 72, self._y(y + h), w * 72, h * 72, stroke=1 if line else 0, fill=1)

    def line(self, x1, y1, x2, y2, color, width=0.75):
        self.c.setStrokeColor(self.col(color))
        self.c.setLineWidth(width)
        self.c.line(x1 * 72, self._y(y1), x2 * 72, self._y(y2))

    def poly(self, pts, fill):
        p = self.c.beginPath()
        p.moveTo(pts[0][0] * 72, self._y(pts[0][1]))
        for px, py in pts[1:]:
            p.lineTo(px * 72, self._y(py))
        p.close()
        self.c.setFillColor(self.col(fill))
        self.c.drawPath(p, stroke=0, fill=1)

    def text(self, x, y, w, h, paras, size, color=INK, bold=False, head=False, align="left", url=None, name=None, gap=0.35):
        self.c.setFillColor(self.col(color))
        yy = y
        for para in fit_paras(paras, size, w, h, bold, head, gap):
            for ln in wrap(para, size, w, bold, head):
                yy += _lh(size)
                face = _face(ln, bold, head)
                lw = _width(ln, size, bold) if not head else self.c.stringWidth(ln, face, size) / 72
                self.c.setFont(face, size)
                self._saw(ln)
                tx = x * 72 if align == "left" else (x + w - lw) * 72 if align == "right" else (x + (w - lw) / 2) * 72
                self.c.drawString(tx, self._y(yy - size * 0.28 / 72), ln)
                if url:
                    self.c.linkURL(url, (tx, self._y(yy), tx + lw * 72, self._y(yy - _lh(size))), relative=0)
            yy += gap * size / 72

    def _axes(self, chart, cats, size=11):
        chart.categoryAxis.categoryNames = cats
        chart.categoryAxis.labels.fontName, chart.categoryAxis.labels.fontSize = "Deck", size
        chart.categoryAxis.labels.fillColor = self.col(INK2)
        chart.categoryAxis.strokeColor = self.col(LINE2)
        chart.valueAxis.labels.fontName, chart.valueAxis.labels.fontSize = "Deck", 11
        chart.valueAxis.labels.fillColor = self.col(MUTED)
        chart.valueAxis.strokeColor = self.col(CARD)
        chart.valueAxis.gridStrokeColor = self.col(LINE)
        chart.valueAxis.visibleGrid = True

    def _legend(self, d, series, x, top, size=11):
        from reportlab.graphics.shapes import Rect, String
        tx = x
        for name, _, color, *_ in series:
            self._saw(name)
            d.add(Rect(tx, top - 9, 10, 10, fillColor=self.col(color), strokeColor=None))
            d.add(String(tx + 15, top - 8, name, fontName=_face(name), fontSize=size, fillColor=self.col(INK2)))
            tx += 15 + _width(name, size) * 72 + 22

    def b_columns(self, b):
        from reportlab.graphics import renderPDF
        from reportlab.graphics.charts.barcharts import VerticalBarChart
        from reportlab.graphics.shapes import Drawing
        x, y, w, h = self._title_box(b)
        cp = column_plot(b, w, h)             # deck171: the names (or numbers and their key), the axis and which values print, laid out once
        if cp["key"]:
            self.text(x, y + h - cp["key_h"] + 0.04, w, cp["key_h"] - 0.04, [cp["key"]], BODY_MIN, color=MUTED)
            h -= cp["key_h"]
        d = Drawing(w * 72, h * 72)
        ch = VerticalBarChart()
        ch.x, ch.y, ch.width, ch.height = 44, 28, w * 72 - 54, h * 72 - 70
        ch.data = [list(vs) for _, vs, _ in b["series"]]
        labels, fs = cp["labels"], cp["size"]
        deep = max(len(ls) for ls in labels) - 1                # a name on two lines: the plot gives up a line's height to it
        ch.y, ch.height = ch.y + deep * fs * 1.2, ch.height - deep * fs * 1.2
        self._axes(ch, ["\n".join(ls) for ls in labels], fs)
        self._saw(*(ln for ls in labels for ln in ls))
        ch.categoryAxis.labels.textAnchor = "middle"
        f = column_fmt(b)
        ch.valueAxis.labelTextFormat = f
        ch.valueAxis.valueMin, ch.valueAxis.valueMax, ch.valueAxis.valueStep = cp["scale"]
        if cp["scale"][0] < 0:              # deck171: the names under the plot, never over a column that runs below zero
            ch.categoryAxis.joinAxisMode = "bottom"
        ch.groupSpacing, ch.barSpacing = 8, 1
        for i, (_, _, color) in enumerate(b["series"]):
            ch.bars[i].fillColor = self.col(color)
            ch.bars[i].strokeColor = None
        ch.barLabelFormat = [[f if on else None for on in row] for row in cp["show"]]        # a label that would touch another is not printed
        ch.barLabels.fontName = "Deck"
        ch.barLabels.fontSize = BODY_MIN          # deck89: never under 11 pt
        ch.barLabels.fillColor = self.col(INK2)
        ch.barLabels.nudge = 8
        d.add(ch)
        self._legend(d, b["series"], ch.x, h * 72 - 6)
        renderPDF.draw(d, self.c, x * 72, self._y(y + h))

    def b_hbars(self, b):
        from reportlab.graphics import renderPDF
        from reportlab.graphics.charts.barcharts import HorizontalBarChart
        from reportlab.graphics.shapes import Drawing
        x, y, w, h = self._title_box(b)
        d = Drawing(w * 72, h * 72)
        ch = HorizontalBarChart()
        lw, labels, fs = hbar_labels(b["cats"], w, h)
        cats = ["\n".join(ls) for ls in labels]
        self._saw(*(ln for ls in labels for ln in ls))
        f = _fmt(b.get("fmt", "pct"))[0]
        vals = [v for v in b["vals"] if v is not None]
        rw = max((_width(f(v), BODY_MIN) for v in vals), default=0.4) + 0.12
        ch.x, ch.y, ch.width, ch.height = lw * 72, 4, (w - lw) * 72 - 4, h * 72 - 8
        data = list(reversed(b["vals"]))
        ch.data = [data]
        self._axes(ch, list(reversed(cats)), fs)
        ch.categoryAxis.labels.fillColor = self.col(INK)
        ch.categoryAxis.labelAxisMode = "low"          # R35: the names stay in their column; a bar below zero ran under its own name
        ch.valueAxis.visible = False
        ch.valueAxis.visibleGrid = False
        lo, hi = min([0.0] + vals), max([0.0] + vals)
        room = (hi - lo or 1) * rw * 72 / max(ch.width - 2 * rw * 72, 20)     # the value labels sit beyond each bar's end, inside the chart
        ch.valueAxis.valueMin = lo - (room if lo < 0 else 0)
        ch.valueAxis.valueMax = hi + room
        ch.bars[0].fillColor, ch.bars[0].strokeColor = self.col(BLUE), None
        for j, color in enumerate(reversed(b.get("colors") or [])):
            ch.bars[(0, j)].fillColor = self.col(color)
        ch.barSpacing, ch.groupSpacing = 0, max(3, ch.height / max(1, len(cats)) * 0.3)
        ch.barLabelFormat = f
        ch.barLabels.fontName, ch.barLabels.fontSize, ch.barLabels.fillColor = "Deck", BODY_MIN, self.col(INK2)
        ch.barLabels.boxTarget = "normal"
        # beyond each bar's end: the chart turns the anchor round for a bar below zero itself (R35: set by hand as well, it was turned twice
        # and the figure printed on the bar)
        ch.barLabels.boxAnchor, ch.barLabels.dx = "w", 4
        d.add(ch)
        renderPDF.draw(d, self.c, x * 72, self._y(y + h))

    def b_lines(self, b):
        from reportlab.graphics import renderPDF
        from reportlab.graphics.charts.linecharts import HorizontalLineChart
        from reportlab.graphics.shapes import Drawing
        b = drawn_lines(b)
        if not b["series"]:
            return
        x, y, w, h = self._title_box(b)
        d = Drawing(w * 72, h * 72)
        ch = HorizontalLineChart()
        f = _fmt(b.get("fmt", "pct"))[0]
        ch.x, ch.y, ch.width, ch.height = 46, 28, w * 72 - 62, h * 72 - 70
        ch.data = [list(vs) for _, vs, *_ in b["series"]]
        cats = list(b["cats"])
        self._axes(ch, axis_labels(cats, ch.width / 72, 11), 11)          # y57: labels that never run into each other
        self._saw(*axis_labels(cats, ch.width / 72, 11))
        ch.valueAxis.labelTextFormat = f
        vals = [v for _, vs, *_ in b["series"] for v in vs if v is not None]
        if vals:
            lo, hi = min(vals), max(vals)
            pad = (hi - lo) * 0.15 or abs(hi) * 0.1 or 1
            ch.valueAxis.valueMin, ch.valueAxis.valueMax = lo - pad, hi + pad
            if str(b.get("fmt") or "").startswith("x") and lo > 0:
                # deck181 (RC10, the live Telecom deck p.19: a weekly median P/E of 33x to 38x on an axis from 33x, its weekly noise made
                # large): a multiple's line is read from zero
                ch.valueAxis.valueMin = 0
        ch.joinedLines = 1
        for i, (_, _, color, *dash) in enumerate(b["series"]):
            ch.lines[i].strokeColor = self.col(color)
            ch.lines[i].strokeWidth = 2.25
            if dash and dash[0]:
                ch.lines[i].strokeDashArray = (4, 3)
        if b.get("labels"):
            from reportlab.graphics.widgets.markers import makeMarker
            for i, (_, _, color, *_) in enumerate(b["series"]):
                ch.lines[i].symbol = makeMarker("FilledCircle", size=5, fillColor=self.col(color), strokeColor=self.col(color))
            ch.lineLabelFormat = f
            ch.lineLabels.fontName, ch.lineLabels.fontSize, ch.lineLabels.fillColor = "Deck", BODY_MIN, self.col(INK2)
            ch.lineLabelNudge = 9
            # deck181 (RC10, the live Telecom deck p.19: "33.1x" and "33.3x" struck through by the line): a point below its neighbours has
            # its figure under it, where the line doesn't run
            for i, (_, vs, *_) in enumerate(b["series"]):
                for j, v_ in enumerate(vs):
                    if v_ is not None and label_below(vs, j):
                        ch.lineLabels[(i, j)].dy = -(2 * 9 + BODY_MIN)
        d.add(ch)
        self._legend(d, b["series"], ch.x, h * 72 - 6)
        renderPDF.draw(d, self.c, x * 72, self._y(y + h))

    def bytes(self) -> bytes:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


# ---------- the layout check (R35) ----------
ELLIPSIS = re.compile(r"…|⋯|\.\.\.|(?<=[a-z])\.\.(?![.\w])")      # deck171: what no drawn text may hold (Probe.text, fit_slide); deck181: "pre.."


def label_below(vs: list, j: int) -> bool:
    """deck181: whether a line's point j sits below the line on both sides (lower than each neighbour it has), so its label goes under it."""
    nb = [vs[k] for k in (j - 1, j + 1) if 0 <= k < len(vs) and vs[k] is not None]
    return bool(nb) and vs[j] is not None and all(vs[j] < x for x in nb)


class Probe(Canvas):
    """A renderer that draws nothing: it lays a slide out exactly as the files do and notes every text that would be cut with an ellipsis
    ("cut"), shown without its last sentences or lines ("trimmed"), given to it already cut ("source"), a word broken across two lines
    ("broken") and table rows left off the slide ("rows"). [{"kind", "text" (as planned), "shown" (as drawn)}]."""

    def __init__(self):
        self.found, self._heard = [], set()

    def note(self, kind, text, shown=""):
        self.found.append({"kind": kind, "text": str(text), "shown": str(shown)})
        self._heard.add(str(shown))

    def page(self, bg):
        pass

    def rect(self, *a, **k):
        pass

    def line(self, *a, **k):
        pass

    def poly(self, *a, **k):
        pass

    def clip(self, text, size, width, lines, bold=False, head=False):
        got = clip(text, size, width, lines, bold, head)
        if got != str(text):
            self.note("cut" if got.endswith("…") else "trimmed", text, got)
        return got

    def label(self, text, size, width, lines=1, bold=False):
        got = whole_label(text, size, width, lines, bold)
        if got.endswith("…") and not str(text).endswith("…"):
            self.note("cut", text, got)
        return got

    def text(self, x, y, w, h, paras, size, color=INK, bold=False, head=False, align="left", url=None, name=None, gap=0.35):
        paras = [str(p) for p in paras]
        shown = fit_paras(paras, size, w, h, bold, head, gap)
        for i, para in enumerate(paras):
            got = shown[i] if i < len(shown) else ""
            if got != para:
                self.note("cut" if got.endswith("…") else "trimmed", para, got)
            elif para in self._heard:
                continue
            elif para.endswith("…"):
                self.note("cut" if url else "source", para, para)
            elif ELLIPSIS.search(para):
                # deck171 (the owner, 11 Dec: "…" on a page that the rule says never shows one): an ellipsis anywhere in a drawn text, a
                # label's, a cell's or a footer's too, is listed, however it got there
                self.note("ellipsis", para, para)
            elif not url and any(_width(x_, size, bold, head) > w + 0.01 for x_ in para.split()):
                self.note("broken", para, para)

    def draw(self, sl, n, total, footer):
        super().draw(sl, n, total, footer)
        if sl.kind != "content":
            return
        # deck177 (the live Real estate deck's "Valuation": its measures table ran past its card and the page's foot, its last row under the
        # notes' card): a table whose rows, as laid out, run past the page's content area or into a block under it is listed
        for b in sl.blocks:
            if b["kind"] != "table":
                continue
            x, y, w, h = b["box"]
            bottom = y + sum(table_layout(b, w, h)["heights"])
            under = [o for o in sl.blocks if o is not b and o["box"][1] > y + 0.01 and o["box"][0] < x + w - 0.01 and x < o["box"][0] + o["box"][2] - 0.01
                     and _block_shows(o)]
            if bottom > BOT + 0.03 or any(bottom > o["box"][1] + 0.03 for o in under):
                self.note("overflow", f"a table's rows run past its box ({bottom:.2f} in)", "")

    def b_table(self, b, lay=None):
        x, y, w, h = b["box"]
        lay = table_layout(b, w, h)
        if len(lay["rows"]) < len(b["rows"]):
            self.note("rows", f"{len(b['rows']) - len(lay['rows'])} of {len(b['rows'])} rows of the table", "")
        for r0, r1 in zip(b["rows"], lay["rows"]):               # a one-line table's cells, cut by the layout
            for v0, v1 in zip(r0, r1) if not isinstance(r0, dict) else ():
                if _cell_text(v1).endswith("…") and not _cell_text(v0).endswith("…"):
                    self.note("cut", _cell_text(v0), _cell_text(v1))
        super().b_table(b, lay)

    def _labels(self, cats, labels):
        for c, ls in zip(cats, labels):
            if ls and ls[-1].endswith("…") and not str(c).endswith("…"):
                self.note("cut", c, " ".join(ls))

    def b_columns(self, b):
        x, y, w, h = self._title_box(b)
        cp = column_plot(b, w, h)
        if cp["key"]:
            self.text(x, y + h - cp["key_h"] + 0.04, w, cp["key_h"] - 0.04, [cp["key"]], BODY_MIN, color=MUTED)
        self._labels(b["cats"], cp["labels"])
        for a, b_ in boxes_overlap(cp["boxes"]):          # deck171: no two printed values touch
            self.note("overlap", f"{b.get('title') or 'a column chart'}: two value labels touch", "")

    def b_hbars(self, b):
        x, y, w, h = self._title_box(b)
        self._labels(b["cats"], hbar_labels(b["cats"], w, h)[1])

    def b_lines(self, b):
        if drawn_lines(b)["series"]:
            self._title_box(b)


def probe(sl: Slide) -> list[dict]:
    """What the layout check finds on one slide (Probe)."""
    _fonts()
    p = Probe()
    p.draw(sl, 1, 1, getattr(sl, "footer", None) or "")
    return p.found


# price102 (owner, 28 Nov, GTM P2): every page of a Free plan's theme deck carries this, with the theme's public page after it
MADE_WITH = "Made with StratLab · stratlab.studio"


def _render(slides: list[Slide], footer: str, title: str, pdf: bool, mark_line: str | None = None, seen: list | None = None) -> bytes:
    """Slides as PowerPoint or as a PDF: the one renderer each deck goes through (a company's, a theme's). `mark_line` (a Free plan's
    deck): MADE_WITH and the theme's public link, on the cover's foot and first in every other page's footer."""
    r = PdfRenderer(title) if pdf else PptxRenderer()
    r.mark_line = mark_line
    for i, sl in enumerate(slides, 1):
        r.draw(sl, i, len(slides), footer)
    if not pdf:
        r.prs.core_properties.title = title
        r.prs.core_properties.author = "StratLab"
    if seen is not None:          # deck177: every text the file prints, as it prints (Canvas._saw)
        seen.extend(getattr(r, "drawn", None) or [])
    return r.bytes()


def printed_ellipsis(gate: dict, seen: list) -> dict:
    """deck177 (the owner, 11 Dec: three "…" printed on live pages the layout check had listed while the file was stored all the same): the
    gate's last look, at every text the file itself printed (titles, cells, labels, tiles, a chart's names and legend, the footer): any
    ellipsis fails its layout item, each listed ("printed"), whatever drew it. The gate as it was when none is printed."""
    hits = list(dict.fromkeys(t for t in seen if ELLIPSIS.search(t)))
    if not hits or not gate or not gate.get("items"):
        return {**(gate or {}), "printed": hits} if hits else gate
    items = [{**x, "ok": False, "dropped": (x.get("dropped") or 0) + len(hits)} if x.get("id") == "layout" else x for x in gate["items"]]
    return {**gate, "items": items, "passed": sum(1 for x in items if x.get("ok")), "printed": hits[:GATE_KEEP],
            "failed": list(gate.get("failed") or []) + [{"rule": "layout", "slide": "", "text": t[:200], "why": "an ellipsis in the printed file"} for t in hits][:GATE_KEEP]}


def build(v: dict) -> bytes:
    """The deck as PowerPoint."""
    with _one_deck():
        slides, footer = plan(v)
        return _render(slides, footer, f"{v['name']} ({v['symbol']}): company deep dive", pdf=False)


def build_pdf(v: dict) -> bytes:
    """The same deck as a PDF."""
    with _one_deck():
        slides, footer = plan(v)
        return _render(slides, footer, f"{v['name']} ({v['symbol']}): company deep dive", pdf=True)


# ---------- a theme's deck (EXPORT, 4 Nov: "you forgot to put an export PDF or slides option in themes") ----------
THEME_DISCLAIMER = "Reported figures, the companies' own words and dated headlines. Not investment advice."
MEMBER_HEAD = ["Company", "Industry", "Market value", "What it does, in its own words", "In the theme by"]
MEMBER_WIDTHS = [2.6, 1.9, 1.3, 4.3, 2.0]
MEMBER_SLIDES = 12                        # at most this many slides of companies (in the appendix); the page's CSV has every one (the deck says so)
ONE_OFF = "†"                             # marks a net margin not reconciled (R44: above the EBITDA margin, or unusual, with nothing stored to give it): an anomaly flagged, never a cause named (R27)
ONE_OFF_NOTE = "net margin above the EBITDA margin, or unusual, that the company's own filed figures don't give"      # R44
GAIN = "‡"                                # y57 (R57): a net margin above the EBITDA margin that the filed lines cover: a gain outside the business
GAIN_NOTE = ("net margin far above the EBITDA margin that the company's own filed lines cover (a gain outside the business: other income, an "
             "exceptional gain, a tax credit or a share of associates); verified, and left out of the net margin's median and range")
ANOMALY_WHY = "the filing would show why"   # R27: what a figure that doesn't add up says instead of a guessed cause
AI_NOTE = "Written by AI from general knowledge, with no figures."
NOT_SHOWN = "No listed company is shown for this layer: none of the companies the map named has a description that shows it does this work."


def _sections(title: str, slides: list[Slide]) -> None:
    """Each section slide lists the slides of its part with their page numbers (a table that runs over slides is listed once)."""
    for i, s in enumerate(slides):
        if s.kind != "section":
            continue
        seen = []
        for j in range(i + 1, len(slides)):
            if slides[j].kind == "section":
                break
            base = re.sub(r" \(\d+ of \d+\)$", "", slides[j].title)
            if base.endswith(": operating figures"):          # follows its layer's slide, so the list never runs past the slide (R16: "stops at Layer 8")
                continue
            if base not in [t for t, _ in seen]:
                seen.append((base, j + 1))
            for t in getattr(slides[j], "also", None) or []:          # e78: a block under another page's title, listed at its page
                if t not in [x for x, _ in seen]:
                    seen.append((t, j + 1))
        s.contents = seen


def short_names(head: list, rows: list, widths: list, col: int | None, what: str = "Layer", w: float = CW) -> str:
    """The key to a compact table's cut labels (R35): "Layer names in full: Large-scale… = Large-scale outsourcing and managed services;
    Digital… = Digital engineering and consulting or Digital marketing." for the names of column `col` that these rows show cut, in the
    order they appear; "" when none is cut. Two names cut to the same label are both said."""
    if col is None or not rows:
        return ""
    lay = table_layout({"head": head, "rows": rows, "widths": widths, "compact": True, "tight": True, "full": [col]}, w, 99)
    cut: dict = {}
    for full, shown in zip((r for r in rows if not isinstance(r, dict)), (r for r in lay["rows"] if not isinstance(r, dict))):
        a, b = _cell_text(full[col]), _cell_text(shown[col])
        if a != b and a not in cut.setdefault(b, []):
            cut[b].append(a)
    return (f"{what} names in full: " + "; ".join(f"{k} = {' or '.join(v)}" for k, v in cut.items()) + ".") if cut else ""


def note_h(text: str, w: float = CW) -> float:
    """The height a muted note under a table needs at 11 pt, so it is never cut (the owner, 7 Nov: the closing disclaimer was clipped)."""
    return len(wrap(text, BODY_MIN, w)) * _lh(BODY_MIN) + 0.04


# r60 (LIVE9A-004): description-verified, no line. place182 (RC6: the live IT services deck printed this sentence as KS Smart Technologies'
# "What it does"): a cell with no sentence on the company's work shows a dash, never words of ours
READ_NO_LINE = "–"
NO_WORDS = "No description in its own words yet"          # LIVE6-007: the page's words for a company with none (theme_base.NO_WORDS)


def layer_cell(text: str, layer: str, limit: int) -> str:
    """r63e (the R62 replay of Airlines against the live R60 deck: Adani Enterprises in "Airport operators" as "Adani Enterprises Ltd has
    business interests in various economic areas such as mining", its words naming airports past the cell's 110 characters): a company's
    words for a table cell (whole_clause) that say no word of its layer's name where its whole words do keep the item of its list that says
    it, after its whole clauses ("...; among its work: airports"; deck171: never after an ellipsis, which no page shows)."""
    got = whole_clause(text, limit)
    if not got or not layer:
        return got
    from .intel.theme_base import says_name
    if says_name(layer, [got]) is not False:
        return got
    flat = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", text or "")).strip()
    items = [x.strip(" .") for x in re.split(r"[,;:()]|\s(?:and|or|including|such as)\s", flat[len(got):], flags=re.I)]
    # place182 (RC6: HFCL's "...; among its work: manufacture"): an item of one word of an act any trade does says nothing of its work
    item = next((x for x in items if x and len(x) <= limit // 2 and says_name(layer, [x]) and not _ACT_ONLY.match(x)), "")
    if not item:
        return got
    head = whole_clause(text, max(24, limit - len(item) - len(AMONG) - 2))
    # place182 (RC6: Bombay Dyeing "is currently engaged in the business of Real; among its work: Textiles"): the head before an item is a
    # whole clause, never one cut inside a phrase ("Real" of "Real Estate Development")
    rest = flat[len(head):] if flat.startswith(head) else ""
    if head and rest and not re.match(r"\s*(?:[,;:.)(–—-]|(?:and|or|which|that|including|such as|as well as|with|for|in|to)\b)", rest, re.I):
        return got
    return f"{head}; {AMONG} {item}" if says_name(layer, [head]) is False else head


_ACT_ONLY = re.compile(r"^(?:manufactur\w*|making|design\w*|services?|production|products?|trading|distribution|supply|sales?|solutions?|"
                       r"systems?|development|engineering|marketing|export\w*|import\w*)$", re.I)


AMONG = "among its work:"          # deck171: what joins a company's cut line to the item of its words that says its layer (layer_cell)


def _what(text: str, name: str = "") -> str:
    """What a company does, as the page shows it, cleaned as a new read would be (theme_base.one_line): a "**Company Overview **" heading,
    "Incorporatedin1994" or a month's sales line never reaches a slide; nor a line that isn't its own words about its work (LIVE6-007:
    theme_base.own_words: "Fortinet, Inc. | What it does: Fortinet, Inc.", a filing's title)."""
    from .intel.theme_base import one_line, own_words, shown_line
    return shown_line(own_words(one_line(text), name), name) if text else ""       # place182 (RC6): under its own name, no founding clause


def shown_label(cos: list, k: int) -> str:
    """What the first k companies of a layer table are (R34): "the largest k of n by market value" only when they are the k largest; when
    companies in the layer's figures are listed first (live IT: three larger ones left out of figures sat below), it says so."""
    caps = [c.get("cap") or 0 for c in cos]
    if sorted(caps[:k], reverse=True) == sorted(caps, reverse=True)[:k]:
        return f"The largest {k} of {len(cos)} by market value"
    return f"The first {k} of {len(cos)}: companies in the layer's figures first, each group by market value"


ROLL_TITLE = "Who is in each layer's calculations"
# e89: the theme's companies under its size and quality floor (theme_data.dust_of), a page of the appendix's roll of who is in the calculations
DUST_TITLE = ROLL_TITLE + ": too small or too stale to compare"
DEMERGED_TITLE = ROLL_TITLE + ": its business demerged since its year"          # e89: theme_data's "moved_on"
NOT_LISTED_TITLE = ROLL_TITLE + ": no longer listed"          # fix98: theme_data's "delisted" (theme_listed: off its market's current list)
ROLL_LINES = 2                    # a layer page names every company in and left out when that takes no more lines than this
ROLL_NAMES = 6                    # else this many names of each group; the rest are counted there and named in the appendix
ROLL_FULL = 40                    # a layer page names every company when the line stays short (roll_line); the appendix names every one (roll_rows)
from .intel.theme_data import CALC_KINDS as ROLL_WHY, f1, halves_rows, in_calc, in_median as _in_median, mostly_whole, possessive      # noqa: E402 (why a listed company is left out, in this order: one list, theme_data.calc_record)
# ex49 (R48): the mark on a left-out company's own row is its reason's kind (theme_data.out_reason), each with its note under the table
MARKS_POINTER = "What the marks on its rows mean"          # deck96: the key to the marks, on the method page
REASON_WHERE = "each company's reason is on the theme's page in StratLab"      # deck96: never said to be on a page that doesn't show it
ROLL_TAG = {"different revenue model": "different model", "another business": "another business", "insufficient evidence": "insufficient evidence",
            "not confirmed in the theme": "not confirmed", "no figure stored": "no figures", "too small or too stale to compare": "too small or stale",
            "revenue basis not confirmed": "basis not confirmed"}
KIND_OF = {"other business": "different revenue model", "way of earning not shown": "insufficient evidence", "not confirmed": "not confirmed in the theme",
           "no revenue figure": "no figure stored", "too small or too stale": "too small or too stale to compare",
           "revenue basis not confirmed": "revenue basis not confirmed"}       # a record's kept key (theme_data.CALC_WHY) -> its kind, for a record with none


def why_kind(rec: dict) -> str:
    """ex49: a left-out record's reason kind (theme_data.CALC_KINDS)."""
    return rec.get("kind") or KIND_OF.get(rec.get("why"), "")


def why_label(rec: dict) -> str:
    """ex49: a left-out record's reason as a roll groups companies by it: its kind with what exactly ("different revenue model: platforms
    and marketplaces against the layer's retail", "insufficient evidence (no description of its own)")."""
    return rec.get("label") or why_kind(rec)


def label_kind(label: str) -> str:
    """ex49: the kind a roll's reason label is of ("insufficient evidence (no description of its own)" -> "insufficient evidence")."""
    return next((k for k in ROLL_WHY if label.startswith(k)), label)


def label_rank(label: str) -> int:
    return next((i for i, k in enumerate(ROLL_WHY) if label.startswith(k)), len(ROLL_WHY))


FIGURE_WORDS = {"ebitda": "EBITDA margin", "net": "net margin", "roe": "ROE", "roce": "ROCE"}


def part_note(c: dict, keys: tuple) -> str:
    """ex49 (R48): which part of a company in its layer's calculations is left out, and why: a figure not stored, or one whose state keeps it
    out of the median (not reconciled, invalid, or on another period basis: n.c.); "" when none is."""
    from .intel.theme_data import DEVELOPER_KEYS, STATE_WORDS, VERIFIED
    held, ver, nc = c.get("held") or {}, c.get("verify") or {}, set(c.get("nc") or ())
    if c.get("distress"):            # y57 (R57, TEL-5): every margin and return apart, with why
        return f"partial: margins and returns apart ({c['distress']})"
    gone, odd = [], []
    for k in keys:
        st = (held.get(k) or {}).get("state") or ((ver.get(k) or {}).get("state") if (ver.get(k) or {}).get("state") != VERIFIED else None)
        if k == "net" and c.get("one_off") and not st:
            st = "unverified_extreme"
        if k in DEVELOPER_KEYS and c.get("developer") and not st:     # d53: spending ahead of its revenue, its margins apart
            odd.append(f"{FIGURE_WORDS.get(k, k)} apart (costs over twice revenue)")
        elif st:
            odd.append(f"{FIGURE_WORDS.get(k, k)} {STATE_WORDS.get(st, 'held')}")
        elif k in nc:
            odd.append(f"{FIGURE_WORDS.get(k, k)} on another period basis")
        elif c.get(k) is None:
            gone.append(FIGURE_WORDS.get(k, k))
    parts = ([" and ".join(gone) + " not stored"] if gone else []) + odd
    return "partial: " + ", ".join(parts) if parts else ""
_LEGAL = re.compile(r"[,.]?\s+(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp|n\.?v|s\.?a|ag)\.?$", re.I)


def layer_roll(layer: dict, cos: list, keys: tuple = ("ebitda", "net")) -> tuple[list, list]:
    """Who of a layer's listed companies is in its calculations and why each of the others is not (R35, GPT reviews of R31.5-R31.9: live IT
    said "13 companies (4 in the layer's calculations)" and named neither): ([(name, note)] in, [(name, why)] left out), in the page's order.
    In: confirmed, how it earns shown and of the layer's kind, with a revenue figure; its note says a whole company (in the revenue total,
    out of the medians where the layer has a company of its own) or figures in part (one of `keys` missing or left out of its median).
    Left out: one of ROLL_WHY. Lane m1: who is in and why each other is not is the row's kept record ("calc"), the same one the layer's
    "n" and every table's count are taken from."""
    from .intel.theme_data import calc_of
    wide = set(layer.get("company_wide") or []) | {c["symbol"] for c in cos if c.get("company_wide")}
    apart = layer.get("stats_over") != "all"
    ins, outs = [], []
    for c in cos:
        nm = _LEGAL.sub("", clean_name(c.get("name") or c.get("symbol") or "")).strip(" ,.") or str(c.get("symbol") or "")
        rec = calc_of(c)                  # lane m1: the company's kept record (theme_data.calc_record), never worked out again here
        if not rec["in"]:
            outs.append((nm, why_label(rec)))         # ex49: the reason's kind with what exactly
        elif c["symbol"] in wide and apart:
            ins.append((nm, "partial: whole company's figures, revenue only"))
        else:
            ins.append((nm, part_note(c, keys) if c.get("one_off") or c.get("nc") or c.get("developer") or c.get("distress") or any(c.get(k) is None for k in keys) else ""))
    return ins, outs


def roll_words(ins: list, outs: list, limit: int = ROLL_NAMES, short: bool = False) -> tuple[str, str, bool]:
    """(who is in, who is left out with why, whether a name was left off): "A, B, C (figures in part)", "other business: D, E; not
    confirmed: F", each group at most `limit` names and then "and 5 more". Lane m1 (the outside review of the live R32 IT deck: nine names
    with their one reason after the last of them read as three with none): the reason comes before the names it is of."""
    cut = False

    def some(names: list) -> str:
        nonlocal cut
        cut = cut or len(names) > limit
        return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")
    plain = [n for n, note in ins if not note]
    noted = [f"{n} ({note})" for n, note in ins if note]
    in_ = "; ".join(x for x in (some(plain), some(noted)) if x)
    # ex49: each precise reason, in its kind's order; `short`: each kind alone (a layer page's line with no room for them, the appendix's
    # roll saying each in full)
    outs = [(n, label_kind(w)) for n, w in outs] if short else outs
    labels = sorted(dict.fromkeys(w for _, w in outs), key=label_rank)
    out_ = "; ".join(f"{why}: {some([n for n, w in outs if w == why])}" for why in labels)
    return in_, out_, cut or (short and any(label_kind(w) != w for _, w in outs))


ROLL_HEAD, ROLL_WIDTHS = ["Layer", "In its calculations", "Left out, and why"], [2.6, 4.7, 5.0]
ROLL_MORE = " (continued)"        # a layer's appendix row that goes on naming its companies after the row before it


def roll_rows(name: str, ins: list, outs: list, h: float, w: float = CW) -> list[list]:
    """A layer's rows in the appendix's roll, every company named (n1, the outside review of the live R33 decks: a layer's single row taller
    than a page was left off it, and Retail's and Real Estate's rolls printed an empty page): one row when it fits a w x h table under the
    head, else the names cut evenly into as few rows as fit, each later one "<layer> (continued)", each left-out reason before its names in
    every row it reaches."""
    ins_ = [x for x in ins if not x[1]] + [x for x in ins if x[1]]
    outs_ = sorted(outs, key=lambda x: (label_rank(x[1]), x[1]))
    total = len(ins) + len(outs)

    def fits(r):
        return len(table_layout({"head": ROLL_HEAD, "rows": [r], "widths": ROLL_WIDTHS, "numeric": [False] * 3}, w, h)["rows"]) == 1
    rows: list[list] = []
    for k in range(1, max(1, len(ins_), len(outs_)) + 1):
        a, b = -(-len(ins_) // k), -(-len(outs_) // k)
        rows = []
        for j in range(k):
            pi, po = ins_[j * a:(j + 1) * a], outs_[j * b:(j + 1) * b]
            if j and not pi and not po:
                continue
            in_, out_, _ = roll_words(pi, po, total + 1)
            if j == 0:
                rows.append([name, f"{len(ins)} of {total}: {in_}" if in_ else f"0 of {total}", f"{len(outs)}: {out_}"])
            else:
                rows.append([name + ROLL_MORE, in_, out_])
        if all(fits(r) for r in rows):
            break
    return rows


def roll_line(ins: list, outs: list) -> tuple[str, bool]:
    """A layer page's note of who is in its calculations and who is left out with why, and whether it leaves a name off: every one named
    when that takes no more than ROLL_LINES lines, else ROLL_NAMES of each group (half as many when that is still too long) and where the
    rest are."""
    total = len(ins) + len(outs)
    # e80 (the R78 Regional banks and Semiconductors decks: "In the layer's calculations (0 of 31): none. Left out (31): adjacent participant,
    # listed in the US but based abroad: HSBC Holdings, ..."): a layer whose companies are all based abroad says so plainly, before its names
    if total and not ins and all("based abroad" in str(x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else "") for x in outs):
        lead = (f"Every company of this layer is based abroad (listed in the US, filing as a foreign issuer): "
                f"{'it is' if total == 1 else f'all {total} are'} shown, and none is in the theme's totals or medians. ")
        every = [str(x[0]) for x in outs]
        for limit in (ROLL_FULL, ROLL_NAMES, ROLL_NAMES // 2):
            cut = len(every) > limit
            names_ = ", ".join(every[:limit]) + (f" and {len(every) - limit} more" if cut else "")
            line = lead + f"{'It is' if total == 1 else 'They are'}: {names_}." + (f" Every one: {THEME_PAGE}." if cut else "")
            if len(wrap(line.replace(f"⟦{ROLL_TITLE}⟧", "p. 00"), BODY_MIN, CW)) <= ROLL_LINES:
                break
        return line, cut
    for short, limit in [(False, n) for n in (ROLL_FULL, ROLL_NAMES, ROLL_NAMES // 2)] + [(True, ROLL_NAMES // 2), (True, max(1, ROLL_NAMES // 3))]:
        in_, out_, cut = roll_words(ins, outs, limit, short)
        line = roll_said(len(ins), total, len(outs), in_, out_, cut)
        if len(wrap(line.replace(f"⟦{ROLL_TITLE}⟧", "p. 00"), BODY_MIN, CW)) <= ROLL_LINES:
            break
    return line, cut


def roll_said(n_in: int, total: int, n_out: int, in_: str, out_: str, cut: bool) -> str:
    return (f"In the layer's calculations ({n_in} of {total}): {in_ or 'none'}. Left out ({n_out}): {out_}."
            + (f" Every one: {THEME_PAGE}." if cut else ""))


# x57 (R57, the audit of the 24 live R56 decks, RC4: "Fiserv Inc (on its words): ... its own words say the layer's name and no other way of
# earning", Fiserv's financial solutions being about half its revenue; J&J, Merck, L&T and Fortinet the same): a company in its layer's figures
# by its words is never said to have no other way of earning from words that name none; what its words name beside the layer's business is
# said as what it also earns from, and "no other way of earning" only where one reportable segment is stored (theme_data.also_said)
ON_WORDS_NOTE = "(on its words): the map placed it here and its own words say the layer's name, so it is in the layer's figures."
SELECTION_SHARE = 0.5         # e85: figures of fewer than this share of the theme's companies say their selection basis and its bias


def selection_said(cov: dict | None) -> str:
    """e85 (the owner's R84 reassessment, P1: Biotech's figures of 85 of its 807 core companies, the basis unsaid): when the companies with
    figures are under SELECTION_SHARE of the theme's, one line of how they were chosen and which way that leans the medians; "" else."""
    cov = cov if isinstance(cov, dict) else {}
    n, total = int(cov.get("n") or 0), int(cov.get("total") or 0)
    if not n or not total or n >= SELECTION_SHARE * total:
        return ""
    share = cov.get("share")
    return (f"The figures are of {n:,} of the theme's {total:,} companies: the largest by market value whose filed figures are read"
            + (f" ({share}% of {cov.get('of_what') or 'the market value'})" if share is not None else "")
            + "; smaller and earlier-stage companies are under-represented, so the medians lean towards larger, more established companies.")


EVIDENCE_RULE_SAID = ("Description-verified, industry-supported and list-supported companies count in a median or total; a company not "
                      "checked yet, or whose own words describe other work, counts in none.")


def on_words(c: dict) -> bool:
    """e85 (LIVE21A-009: Welltower's row "(on its words)" in the R84 REITs deck while the same deck's Membership note said it has "no
    description in its own words yet" and its page said "industry-supported"): a row is marked placed on its words only when its evidence
    state is description-verified (the words a page may quote); placed on words a page doesn't quote, it is in its layer as the map placed
    it (MAP_TAG), one state on the page, the app and the deck."""
    return bool(c.get("by_words")) and c.get("evidence") in (None, "description_verified")


LOW_TAG = "read at low confidence"
MAP_TAG = "as the map placed it"          # r572: in its layer's figures as the map placed it, its own words contradicting nothing
# fix20 (LIVE14B-005, the IT services sample deck p.12: "(read at low confidence): how it earns is read at low confidence as the layer's way"):
# the tag said once, the reason in plain words
LOW_NOTE = (f"({LOW_TAG}): its way of earning could be read only with low confidence, but it is the layer's; its own words or official "
            "industry are of the layer's kind and name no other way of earning, so it is in the layer's figures.")
MAP_NOTE = (f"({MAP_TAG}): the map placed it in this layer and nothing in its own words contradicts that: the sentences on its principal "
            "business name no other way of earning, or, for one of the theme's largest companies, no description of its own is stored; so it is "
            "in the layer's figures.")


def also_notes(cos: list) -> str:
    """x57: each marked company's other ways of earning, as its own words name them (theme_data.also_said), one sentence each; ""."""
    from .intel.theme_data import also_said
    out = []
    for c in cos:
        said = also_said(c)
        if said:
            out.append(f" {clean_name(c.get('name') or c.get('symbol') or '')}: {said[2:]}.")
    return "".join(out)


ABROAD_TAG = "based abroad"       # e79 (LIVE15A-035): the mark on the row of a company listed in the US but based abroad, out of its layer's figures


def kind_notes(cos: list, shown: set) -> list[str]:
    '''ex49 (R48): the notes of a layer table's left-out marks (ROLL_TAG), each kind once, its companies grouped by their exact reason:
    "(different model): eBay, Mercadolibre: the way of earning of “Platforms and marketplaces” (commissions ...), not the layer's, that of
    “Retail” (the margin on goods ...). Left out of this layer's figures and rankings."'''
    from .intel.theme_data import calc_of
    groups: dict = {}
    abroad = []
    for c in cos:
        rec = calc_of(c)
        if rec.get("abroad") and not rec.get("in"):          # e79: a company based abroad, said as that under its own mark
            abroad.append(clean_name(c.get("name") or c.get("symbol") or ""))
            continue
        groups.setdefault(why_kind(rec), {}).setdefault(rec.get("detail") or "", []).append(clean_name(c.get("name") or c.get("symbol") or ""))
    out = []
    if abroad and ABROAD_TAG in shown:
        who = ", ".join(abroad) if len(abroad) <= 4 else f"{', '.join(abroad[:3])} and {len(abroad) - 3} more"
        out.append(f"({ABROAD_TAG}): {who}: {FOREIGN_SAID}, adjacent participants in no total, median or ranking of the theme. "
                   "Left out of this layer's figures and rankings.")
    for kind in ROLL_WHY:
        tag = ROLL_TAG.get(kind)
        if kind not in groups or tag not in shown:
            continue
        said = []
        for detail, names in groups[kind].items():
            who = ", ".join(names) if len(names) <= 4 else f"{', '.join(names[:3])} and {len(names) - 3} more"
            if detail:
                said.append(f"{who}: {detail}")
        out.append(f"({tag}): " + ("; ".join(said) + ". " if said else "") + "Left out of this layer's figures and rankings.")
    return out


def layer_head(layer: dict, cos: list, amt) -> str:
    """A layer page's header (R30, the owner's review: "1 company, revenue ₹32,493 cr together" over 4 listed): the companies listed and, when
    fewer are in the figures, how many; the revenue is of those in the figures."""
    from .intel.theme_data import layer_counts
    got = layer_counts({"companies": cos})              # the layer's one list of rows (lane m1)
    listed, figs = got["listed"], got["n"]
    n = figs
    dbl = layer.get("double") or []
    # gl50: a listed subsidiary whose parent is in the layer too is left out of the revenue added together, and said so
    sub = ("; " + "; ".join(f"{clean_name(d['name'])} left out of it, as {clean_name(d['parent'])} holds {d['pct']:g}% and its figures include it"
                            for d in dbl)) if dbl else ""
    # x57 (RC10 a): a subsidiary counted in another layer is taken out of its parent's figures added here, so no revenue is added twice
    sub += "".join(f"; {clean_name(d['name'])}'s revenue taken out of {clean_name(d['parent'])}'s, as it holds {d['pct']:g}% and {d['name']} "
                   f"is counted in “{d['layer']}”" for d in layer.get("double_elsewhere") or [])
    if listed > figs:
        return f"{_n(listed, 'company', 'companies')} ({figs} in the layer's calculations), revenue of those {amt(layer.get('revenue'))}{sub}"
    return f"{_n(n, 'company', 'companies')}, revenue {amt(layer.get('revenue'))} together{sub}"


def member_total(v: dict) -> int:
    """deck139 (LIVE23A-002, the live Defence deck: "Companies 42" beside "With figures 45"): the theme's member count, never below the
    companies its member list holds or those with figures (a placement count kept from an older read of the map was smaller)."""
    members = v.get("members") or []
    p = v.get("placements") or {}
    known = [x for x in (v.get("with_figures"), v.get("members_with_figures")) if isinstance(x, int)]
    return max([int(p.get("total") or 0), len({m["symbol"] for m in members if isinstance(m, dict) and m.get("symbol")}), min(known) if known else 0])


def coverage(v: dict) -> dict:
    """How many companies are in the theme and how many have their key figures, with those figures' share of the theme's market value, in ONE
    wording used everywhere (R20, the owner: the universe against the figures, prominent and the same on every page): "182 in the exchange's
    industries · 60 with figures (97% of value)". "With figures" counts companies whose key figures exist (revenue or profit)."""
    members = v.get("members") or []
    p = v.get("placements") or {}
    total = member_total(v)
    # R28: "with figures" is of the confirmed companies only (an unconfirmed one is listed, never in the figures); a dive kept from before
    # counted every listed company, so the smaller of its two counts (the confirmed ones with figures) is the one said
    known = [x for x in (v.get("with_figures"), v.get("members_with_figures")) if x is not None]
    n = min(known) if known else (v.get("figures") or {}).get("shown") or 0
    vs = value_share(v)
    share, valued = vs["share"], vs["valued"]
    base_n = max(0, (p.get("base") or 0) - (p.get("named") or 0))
    where = ("in the exchange's industries" if base_n and base_n >= total else "in the theme's list" if p.get("named") and not base_n and not p.get("added")
             else "in the theme")
    universe = f"{total:,} {where}"
    # R27: a share of value always names its denominator: whose market value it is a share of
    of_what = share_of_what(valued, total)
    # y57 (R57, the audit of the live R56 decks, PAY-9: the cover's "With figures 14" beside the appendix's "18 companies with figures", the 4
    # adjacent lenders with figures too): with adjacent participants, the count is said to be of the core members, the others apart
    adj = population(v)["adjacent"] if v.get("adjacent") or any(b.get("adjacent") for b in v.get("layers") or []) else 0
    figs = (f"{n:,} core members with figures" if adj else f"{n:,} with figures") + (f" ({share}% of {of_what})" if share is not None else "") \
        + (f"; {_n(adj, 'adjacent participant')} with figures apart" if adj else "")
    line = f"{universe} · {figs}"
    return {"n": n, "total": total, "share": share, "text": line, "line": line, "universe": universe, "figs": figs, "valued": valued, "of_what": of_what,
            "adjacent": adj}


def pct_of(part: float, whole: float):
    """A share in %, never rounded up to a whole that isn't there (R29, the owner's review of the live R27 Semiconductors deck: 58 companies
    with figures "cover 100% of the value of 105"): 100 only when the part is the whole; from 99 up, and under 1, to one decimal rounded down
    (99.6, 0.4); else whole points. None with no whole."""
    import math
    if not whole or whole <= 0 or part is None:
        return None
    if part >= whole:
        return 100
    x = part / whole * 100
    if x >= 99 or x < 1:
        d = math.floor(x * 10) / 10
        d = d if d > 0 or part <= 0 else 0.1
        return int(d) if float(d).is_integer() else d           # 99, never "99.0" (no false precision)
    return round(x)


def value_share(v: dict) -> dict:
    """The share of the theme's market value that its companies with figures have, worked out from the members alone (R29, P0): numerator the
    market value of the confirmed companies with figures (revenue, profit or a margin), denominator the market value of EVERY company in the
    stated universe that has one, with figures or not, confirmed or not (one universe: the companies the deck lists). Each company once.
    {"share", "valued" (companies with a market value), "with_value" (of them, with figures), "value_with", "value_all"}."""
    members = v.get("members") or []
    unsure = {s_ for s_, st in (v.get("status") or {}).items() if st == "unverified"}
    # e54 (R54): the core members' share: an adjacent participant (another kind of business) is in no theme figure, so not in this one either
    unsure |= {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")}
    caps: dict = {}
    for m in members:
        c = m.get("cap")
        if m.get("symbol") and (m["symbol"] not in caps or not caps[m["symbol"]]):
            caps[m["symbol"]] = c if isinstance(c, (int, float)) and c > 0 else 0
    with_f = {m["symbol"] for m in members if m.get("symbol") and m["symbol"] not in unsure
              and (m.get("revenue") is not None or m.get("net") is not None or m.get("ebitda") is not None)}
    every = sum(caps.values())
    got = sum(caps.get(s_, 0) for s_ in with_f)
    return {"share": pct_of(got, every) if with_f else None, "valued": sum(1 for c in caps.values() if c),
            "with_value": sum(1 for s_ in with_f if caps.get(s_)), "value_with": got, "value_all": every}


# (fix20: the cover's "N% of the market value of the M valued" read as "of the value of the M with one" was)
_SHARE_CLAIM = re.compile(r"(\d+(?:\.\d+)?)% of (?:the (?:market )?value of the ([\d,]+) (?:with one|valued)|the combined market value of the ([\d,]+) of [\d,]+ with one|"
                          r"the market value of all ([\d,]+))")


def share_flag(text: str, v: dict) -> str | None:
    """Why a stated share of market value isn't the one the members give (R29: the gate reproduces it): another share, or another count of
    companies with a market value. None when it reproduces, or when the text states none."""
    vs = value_share(v)
    for m in _SHARE_CLAIM.finditer(text or ""):
        said = float(m.group(1))
        if vs["share"] is None or abs(said - float(vs["share"])) > 1e-9:
            return f"share {m.group(1)}% of market value, the members give {vs['share']}%"
        if m.group(4):              # "of all N": N is the universe, every one of which has a market value
            if vs["valued"] < int(m.group(4).replace(",", "")):
                return f"all {m.group(4)} with a market value, the members give {vs['valued']}"
        elif int((m.group(2) or m.group(3)).replace(",", "")) != vs["valued"]:
            return f"{m.group(2) or m.group(3)} with a market value, the members give {vs['valued']}"
    return None


def share_of_what(valued: int, total: int) -> str:
    """The denominator of a share of market value, said (R27, the owner's review: "100% of value" must say of what): "the market value of all
    112", or "the combined market value of the 58 of 112 with one"."""
    return f"the market value of all {total:,}" if valued >= total else f"the combined market value of the {valued:,} of {total:,} with one"


def reconciled_counts(v: dict, cov: dict) -> dict:
    """The four counts every deck states, the same everywhere (R27, P0): companies considered (the eligible universe), the members in the
    theme, those with figures, and those in each calculation (each median's own count). l55: "confirmed" (description-verified + industry- or
    list-supported) is the gate's own sum, never said as one total: `tally` holds the states the deck says instead (evidence_tally)."""
    mem = v.get("membership") or {}
    sec = v.get("sections") or {}
    meds, val, gm, q = sec.get("medians") or {}, sec.get("valuation") or {}, sec.get("growth") or {}, sec.get("quarter") or {}
    confirmed = mem.get("confirmed") if mem.get("placed") else None
    each = [(label, k) for label, k in (
        ("EBITDA margin", (meds.get("ebitda") or {}).get("n")), ("net margin", (meds.get("net") or {}).get("n")), ("ROCE", (meds.get("roce") or {}).get("n")),
        ("ROE", (meds.get("roe") or {}).get("n") if (v.get("checks") or {}).get("lenders") else None), ("P/E", (val.get("pe") or {}).get("n")),
        ("revenue growth together", ((gm.get("aggregate") or {}).get("revenue_1y") or {}).get("n")),
        ("latest quarter", len(q.get("companies") or []) or None)) if k]
    # tx2 (R46, the outside review of the live Release 45 decks: "considered = rejected + members"): the companies the theme's industries
    # brought in that their own words show to be in another business are considered and screened out, never members (off_industry)
    rejected = screened_out(v)
    checked = mem.get("placed")
    t = evidence_tally(v, cov["total"])
    split = None
    if t and confirmed is not None:
        # e54: the companies the membership check reached beyond the figures' window count among those checked and, unless their own words
        # describe other work, among the members in the theme; each said by what their place rests on
        beyond = (v.get("membership_check") or {}).get("outside") or {}
        confirmed += sum(1 for x in beyond.values() if x in ("description_verified", "industry_code_supported", "list_supported"))
        split = (t["description_verified"], t["industry_code_supported"] + t["list_supported"])
        # l55b (R55, with v55's "not checked yet" for a pick whose check gave no answer): the companies checked are the tally's, the one
        # source every page's states are said from; the membership's "placed" counts those not checked too (status "unverified")
        checked = t["checked"]
    return {"considered": cov["total"] + rejected, "members": cov["total"], "rejected": rejected, "confirmed": confirmed,
            "checked": checked, "with_figures": cov["n"], "counted": v.get("members_with_figures") or 0, "each": each,
            "split": split, "tally": t if split else None, "adjacent": population(v)["adjacent"], "adjacent_members": adjacent_members(v)}


def adjacent_members(v: dict) -> int:
    """r60b (R60, the owner's review of the live R59 Public sector banks deck: 12 core banks and two infrastructure financiers named adjacent,
    and one disclosure still calling all 14 "members"): the theme's adjacent participants, each company once, figures or not: the companies of
    an adjacent layer and those marked adjacent in theirs."""
    adj = {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")}
    got = set()
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            s_ = c.get("symbol")
            if s_ and (b.get("adjacent") or c.get("adjacent") or s_ in adj):
                got.add(s_)
    return len(got)


def members_words(c: dict, members: int | None = None) -> str:
    """r60b: the theme's members as every count line says them: "208 members", or with adjacent participants "12 core members + 2 adjacent
    participants", the same two words wherever the members are counted."""
    members = c.get("members", c.get("considered") or 0) if members is None else members
    adj = min(c.get("adjacent_members") or 0, members)
    return f"{members - adj:,} core members + {_n(adj, 'adjacent participant')}" if adj else f"{members:,} members"


def confirmed_words(c: dict, members: int, short: bool = False) -> str:
    """l55 (R55, the owner's review of the live R54 decks: FMCG "confirmed 160 (of 160 checked)" was 97 confirmed by their own description and
    63 kept on their official industry, MedDev 110 + 50): the members' count said by evidence state, never one "confirmed" total:
    "membership checked 160 of 211: 97 description-verified, 63 industry-supported, 51 not checked". A view made before the states were kept:
    "membership checked 160 of 211: 158 in the theme, 2 whose own words describe other work, 51 not checked"."""
    t = c.get("tally")
    checked = c.get("checked") if c.get("checked") is not None else members
    if t:
        said = evidence_split(t)
    else:                  # (no state kept: the members in the theme, and the rest by what is known of them, each said only when there are any)
        other, rest = max(0, (checked or 0) - (c.get("confirmed") or 0)), max(0, members - (checked or 0))
        if not other and not rest:
            return f"in the theme {c.get('confirmed') or 0:,}"          # every company checked and in the theme: one count, as it is
        said = f"{c.get('confirmed') or 0:,} in the theme" + (f", {other:,} {EVIDENCE_SAID_OTHER}" if other else "") \
            + (f", {rest:,} {UNCHECKED_WORD}" if rest else "")
    return f"membership checked {checked or 0:,} of {members:,}: {said}"          # (one form wherever it is said: `short` kept for its callers)


def figures_words(c: dict, short: bool = False) -> str:
    """e54: "with figures 76 core members": the population the count is of, said where the theme has adjacent participants (their count is
    on the coverage's "Companies, by count" and "Each layer" rows), one form everywhere the four counts are said."""
    return f"with figures {c['with_figures']:,}" + (" core members" if c.get("adjacent") else "")


def screened_out(v: dict) -> int:
    """How many companies were considered and screened out as another business (theme_base.without_off_industry): never members."""
    return len({x["ticker"] for x in (v.get("placements") or {}).get("off_industry") or [] if isinstance(x, dict) and x.get("ticker")})


def counts_words(c: dict, short: bool = False) -> str:
    """The four counts in one line: "Considered 112 · membership checked 60 of 112: 40 description-verified, 20 industry-supported, 52 not
    checked · with figures 58 · in each calculation: EBITDA margin 55, ..."; l55: the membership check's count and the count with figures are
    two counts, each said by its own name (the check reads no figure)."""
    members = c.get("members", c["considered"])
    conf = confirmed_words(c, members, short) if c.get("confirmed") is not None else f"in the theme, with figures {c['counted']:,}"
    each = ", ".join(f"{label} {k:,}" for label, k in c["each"])
    # tx2 (R46): the companies screened out as another business are counted among those considered, said apart from the members
    out = f"{c.get('rejected') or 0:,} screened out as another business, {members_words(c, members)}" if c.get("rejected") else ""
    return f"Considered {c['considered']:,}" + (f" ({out})" if out else "") + f" · {conf} · {figures_words(c, short)}" \
        + (f" · in each calculation: {each}" if each else "")


# e54 (R54): the evidence states (theme_data.EVIDENCE_STATES) as the deck says them, a count each; l55 (R55, the owner's review of the live R54
# decks): by name, "description-verified", "industry-supported", "not checked" (and the theme's own list and other work where there are any),
# never one undifferentiated "confirmed" total
EVIDENCE_WORDS = (("description_verified", "description-verified"), ("industry_code_supported", "industry-supported"),
                  ("list_supported", "list-supported"), ("not_confirmed", "own words describe other work"))
EVIDENCE_SAID_OTHER = "own words describe other work"
UNCHECKED_WORD = "not checked"
EVIDENCE_ALWAYS = ("description_verified", "industry_code_supported")        # said even at 0, with "not checked"
EVIDENCE_KEY = ("Description-verified: own description shows the theme's work; industry-supported: on official industry only; not "
                "checked: membership not checked yet.")
EVIDENCE_KEY_LIST = " List-supported: kept on the theme's own named list only."


def map_how(t: dict | None) -> str:
    """deck89 (an independent review of the method page, 25 Nov): how the companies of a theme with no core official industry got in, with
    how many were checked against their own words and how many kept on their official industry; never "every company was checked"."""
    head = "No official industry is this theme's core, so its companies are the ones the map names"
    if not t:
        return head + "."
    parts = [f"{t.get('description_verified') or 0:,} checked against their own words", f"{t.get('industry_code_supported') or 0:,} kept on their official industry"]
    parts += [f"{t['list_supported']:,} on the theme's own list"] if t.get("list_supported") else []
    parts += [f"{t['not_confirmed']:,} whose own words describe other work"] if t.get("not_confirmed") else []
    parts += [f"{t['membership_unverified']:,} not checked yet"] if t.get("membership_unverified") else []
    return f"{head}: {', '.join(parts[:-1])} and {parts[-1]}."


def evidence_tally(v: dict, total: int) -> dict | None:
    """e54 (R54, the owner's review of the live R53 decks: "100 confirmed from their own descriptions" beside "18 with figures lack own-words
    descriptions, kept on official-industry labels"): the theme's companies by what their place rests on, every count of one population that
    adds up: {state: n} over theme_data.EVIDENCE_STATES for the companies checked (the figures' window, `membership_evidence`, and those the
    membership check reached beyond it, `membership_check.outside`), "checked", "total" and "membership_unverified" (total - checked: never
    checked). None for a view made before the states were kept."""
    ev = v.get("membership_evidence")
    if not isinstance(ev, dict) or not any(ev.get(k) for k, _ in EVIDENCE_WORDS):
        return None            # (a map from before the membership checks, every company as it was: no state to say)
    t = v.get("tally")
    if isinstance(t, dict) and t.get("total") and int(t["total"]) == int(total or t["total"]):
        return t               # r69e (LIVE13A-002): the dive's own tally, the one the app and the public page say
    # h56 (R56): the one tally (theme_data.checked_tally) the membership check's history is kept from as well
    from .intel.theme_data import checked_tally
    return checked_tally(ev, (v.get("membership_check") or {}).get("outside") or {}, total)


def verified_lead(t: dict) -> str:
    """h56 (R56, the owner's review of the live R55 decks: FMCG "checks all 209" with 98 description-verified and 111 on industry labels;
    "a larger checked count is not stronger direct verification"): the description-verified share, said first wherever the members' count
    is: "description-verified 98 of 209 (47%)"."""
    return f"description-verified {t.get('description_verified') or 0:,} of {t.get('total') or 0:,} ({_pct_of(t.get('description_verified'), t.get('total'))})"


def _pct_of(a, b) -> str:
    """A share in whole per cent; never 100% while one is short of the whole (819 of 820 is 99%)."""
    return f"{share_pct(a, b)}%" if b else "–"


def share_pct(a, b) -> int:
    p = round((a or 0) * 100 / b)
    return 99 if p == 100 and (a or 0) < b else p


def evidence_words(t: dict) -> str:
    """e54/l55: "82 description-verified, 18 industry-supported": each state of the checked companies with its count (the theme's own list and
    other work said only when there are any), adding up to the companies checked."""
    return ", ".join(f"{t.get(k) or 0:,} {w}" for k, w in EVIDENCE_WORDS if t.get(k) or k in EVIDENCE_ALWAYS)


def evidence_split(t: dict) -> str:
    """l55: "97 description-verified, 63 industry-supported, 51 not checked": the three states by name (with the theme's own list and other
    work where there are any), adding up to the companies they are of."""
    return f"{evidence_words(t)}, {t.get('membership_unverified') or 0:,} {UNCHECKED_WORD}"


def evidence_of(v: dict):
    """l55: symbol -> its evidence state (theme_data.EVIDENCE_STATES): the figures' window (`evidence`), then those the membership check
    reached beyond it (`membership_check.outside`), "membership_unverified" for any other; None for a view made before the states were kept."""
    inner = v.get("evidence")
    ev = v.get("membership_evidence")
    if not isinstance(inner, dict) or not inner or not isinstance(ev, dict) or not any(ev.get(k) for k, _ in EVIDENCE_WORDS):
        return None            # (as evidence_tally: a map from before the membership checks has no state to say)
    outer = (v.get("membership_check") or {}).get("outside") or {}
    return lambda sym: inner.get(sym) or outer.get(sym) or "membership_unverified"


def evidence_mix(states) -> dict:
    """l55: {state: n} over EVIDENCE_WORDS' states and "membership_unverified", from each company's state (one each)."""
    out = {k: 0 for k, _ in EVIDENCE_WORDS}
    out["membership_unverified"] = 0
    for x in states:
        out[x if x in out else "membership_unverified"] += 1
    return out


def other_work(v: dict, total: int) -> int:
    """l55b: how many companies' own words describe other work: the evidence tally's count where the states are kept (a pick whose check
    gave no answer is not checked, never other work: v55), else the membership's companies not confirmed."""
    t = evidence_tally(v, total)
    return t["not_confirmed"] if t else int((v.get("membership") or {}).get("not_confirmed") or 0)


def figures_split(v: dict, n: int) -> str:
    """l55 (R55): the core members with figures by evidence state, "80 description-verified, 13 industry-supported" (every median and total
    is of these), when they add up to the deck's count `n`; "" for a view without states, or a count they don't make."""
    of = evidence_of(v)
    if not of:
        return ""
    adj = {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")}
    seen = set()
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            s_ = c.get("symbol")
            if not s_ or s_ in seen or s_ in adj or c.get("adjacent") or c.get("status") == "unverified" \
                    or (c.get("revenue") is None and c.get("profit") is None):
                continue
            seen.add(s_)
    mix = evidence_mix(of(s_) for s_ in seen)
    if sum(mix.values()) != n or mix["membership_unverified"] or mix["not_confirmed"]:
        return ""
    return evidence_words(mix)


def membership_words(v: dict, total: int, key: bool = False) -> str:
    """How the theme's companies got in and what each one's place rests on (R17-012, e54, l55): "222 companies (217 in the exchange's
    industry list, 5 added by the AI); membership checked 160 of 222: 82 description-verified, 78 industry-supported, 62 not checked". Every
    count is of one population and they add up: checked + not checked = the companies. `key`: with what each state means (EVIDENCE_KEY)."""
    p = v.get("placements") or {}
    mem = v.get("membership") or {}
    base_n = max(0, (p.get("base") or 0) - (p.get("named") or 0))
    src = [f"{base_n:,} in the exchange's industry list"] if base_n else []
    if p.get("named"):
        src.append(f"{p['named']:,} named in the theme's list")
    if p.get("added"):
        src.append(f"{p['added']:,} added by the AI")
    # r62 (the owner's review of the live R60 Homebuilders deck, P1: "38 companies (29 in the exchange's industry list, 6 added by the AI)",
    # 3 unexplained): the sources add up to the companies; the rest are named by where they came from
    # r64e (the live R63 decks: "180 companies (177 in the exchange's industry list, 6 added by the AI)", US Steel and metals, and eight more
    # whose sources add up past the companies): one company listed under two symbols is counted once (theme_identity.one_listing), its
    # other listing left out of the companies, so the sources say so
    twice = len([x for x in p.get("same_company") or [] if isinstance(x, dict)])
    rest_n = total - base_n - (p.get("named") or 0) - (p.get("added") or 0) + twice
    if src and rest_n > 0:
        kept = [m_ for m_ in v.get("members") or [] if m_.get("source") == "words"]
        if len(kept) == rest_n:
            src.append(f"{rest_n:,} kept on their own words from other industries ("
                       + ", ".join(clean_name(m_.get("name") or m_.get("symbol") or "") for m_ in kept[:4]) + (f" and {rest_n - 4} more" if rest_n > 4 else "") + ")")
        else:
            src.append(f"{rest_n:,} more, their source not kept with this read")
    if src and twice:
        src.append(f"less {twice:,} listed twice under another symbol, counted once")
    head = f"{total:,} companies" + (f" ({', '.join(src)})" if src and (len(src) > 1 or base_n != total) else "")
    if src and len(src) == 1 and base_n == total:
        head = f"{total:,} in the exchange's industry list"
    t = evidence_tally(v, total)
    if t and t["checked"]:
        # e54: never "confirmed by their own description" for a company kept on its official industry alone; l55: each state by name
        how = "the map's own picks, then the largest by market value" + (f", and {t['beyond']:,} more reached by the membership check" if t["beyond"] else "")
        # h56 (R56): the description-verified share first, then the membership check's count by state
        head += f"; {verified_lead(t)}; membership checked {t['checked']:,} of {t['total']:,}" \
            + (f" ({how})" if t["membership_unverified"] or t["beyond"] else "") + f": {evidence_split(t)}"
        if key:
            head += ". " + EVIDENCE_KEY + (EVIDENCE_KEY_LIST if t.get("list_supported") else "")
            head = head.rstrip(".")
    elif mem.get("placed") and mem["placed"] < total:
        # gl50 (R50, the rotating review: "100 of the 100 checked confirmed by their own description, 0 not yet" of 821, 588 and 317
        # companies): the companies not checked are said as such, never folded into "0 not yet"
        head += (f"; membership checked {mem['placed']:,} of {total:,} (the map's own picks, then the largest by market value): "
                 f"{mem.get('confirmed', 0):,} in the theme" + (f", {mem['not_confirmed']:,} {EVIDENCE_SAID_OTHER}" if mem.get("not_confirmed") else "")
                 + f", {total - mem['placed']:,} {UNCHECKED_WORD}")
    elif mem.get("placed"):
        head += (f"; membership checked {mem['placed']:,} of {total:,}: {mem.get('confirmed', 0):,} in the theme"
                 + (f", {mem['not_confirmed']:,} {EVIDENCE_SAID_OTHER}" if mem.get("not_confirmed") else ""))
    return head


def layer_common(layer: dict) -> str:
    """The one line a layer's page shows of what its companies have in common: how they earn (theme_base.by_model, R25: the owner's review,
    "avoid grouping businesses with fundamentally different revenue models"), from their own descriptions; "" when none is known."""
    model = layer.get("model") or {}
    line = str(model.get("line") or "").strip()
    if line and model.get("sparse"):           # R26: under half the layer's companies with a known model: said plainly, no "In common"
        return line
    return f"In common: {line[:1].lower()}{line[1:]}" if line else ""


_OUT_SAID = re.compile(r"(?:(?P<the>[Tt]he other) (?P<r0>\d+)|(?P<r1>\d+) of (?P<n>\d+)) (?:is|are) listed but left out of this layer's figures "
                       r"and rankings, [^.]*\.")


def recount_line(line: str, cos: list, out: set) -> str:
    """deck181 (RC5, the live IT services deck p.13: "6 companies (5 in the layer's calculations)" over "3 of 6 are listed but left out of
    this layer's figures and rankings"): the layer's line, written when the map was read, says how many are left out for how they earn by
    the layer's own rows (`out`: those its figures leave out on how they earn), so the page states one count. The line as it is when the
    count agrees or it says none."""
    m = _OUT_SAID.search(line or "")
    if not m:
        return line
    r_map, n = int(m.group("r0") or m.group("r1")), len(cos)
    rest = [{"ticker": c["symbol"], "model_out": c.get("model_out"), "model_confidence": c.get("model_confidence")} for c in cos if c["symbol"] in out]
    if len(rest) == r_map:
        return line
    from .intel.theme_base import out_line
    said = out_line(rest, "the other" if m.group("the") else f"of {n}") if rest else ""
    if said and m.group("the") and m.group("the")[0] == "T":
        said = said[:1].upper() + said[1:]
    n_map = int(m.group("n")) if m.group("n") else n
    line = line[:m.start()] + said + line[m.end():]
    line = re.sub(rf"\bonly {n_map - r_map} of these {n_map}\b", f"only {n - len(rest)} of these {n}", line)
    line = re.sub(rf"\b(\d+) of the {n_map - r_map} (also earns?)\b", lambda x: f"{x.group(1)} of the {n - len(rest)} {x.group(2)}", line)
    return re.sub(r"\s{2,}", " ", line).strip()


def balanced_claims(tailwinds: list, risks: list) -> tuple[list, list]:
    """deck181 (RC13, the review of 22 live decks: Hospitals and Private banks showed all 3 tailwinds and 2 of 4 risks), the one rule the
    deck and the guide show tailwinds and risks by: those with a dated source first (in the map's order otherwise); every claim when each
    list has CLAIMS_EACH or fewer; else as many risks as tailwinds, the smaller list's count (CLAIMS_EACH of each at most; the other kind's
    alone when one list is empty). (tailwinds shown, risks shown)."""
    dated = lambda c: isinstance(c, dict) and c.get("status") == "current" and bool(c.get("source"))      # noqa: E731
    tw = sorted(tailwinds or [], key=lambda c: not dated(c))
    rk = sorted(risks or [], key=lambda c: not dated(c))
    if len(tw) <= CLAIMS_EACH and len(rk) <= CLAIMS_EACH:
        return tw, rk
    k = min(len(tw), len(rk), CLAIMS_EACH) or CLAIMS_EACH
    return tw[:k], rk[:k]


def claim_turns(tws: list, rks: list) -> list:
    """deck181: tailwinds and risks one of each in turn, so on a page of two columns a tailwind's column stands beside a risk's."""
    k = max(len(tws), len(rks))
    return [x for pair in zip(tws + [None] * k, rks + [None] * k) for x in pair if x is not None]


def claim_pages(items: list, box: tuple, room_last: float = 0.0) -> list[tuple]:
    """deck181 (RC13): the claims' pages, each claim whole: all on one page in the largest type that holds them, a tailwind's column beside a
    risk's (spread; two columns, else three), else the tailwinds then the risks down the columns; keeping `room_last` under them for a short
    list of dated updates where it can. Else as many as a page holds at the smallest type, in pairs, the rest on the next.
    [(items, cols, size, spread)]."""
    plain = [x for x in items if x["tags"][0][0] == "Tailwind"] + [x for x in items if x["tags"][0][0] != "Tailwind"]

    def fit(its, h, spreads=(True, False)):
        bx = (box[0], box[1], box[2], h)
        for spread in spreads:
            seq = its if spread else [x for x in plain if any(x is y for y in its)]
            for cols in (2, 3):
                for z in (17, 16, 15, 14, 13, FLOW_TEXT):
                    if len(flow_layout({"box": bx, "cols": cols, "items": seq, "size": z, "spread": spread})) == len(seq):
                        return seq, cols, z, spread
        return None
    for h in ((box[3] - room_last, box[3]) if room_last else (box[3],)):
        got = fit(items, h)
        if got:
            return [got]
    pages, i = [], 0
    while i < len(items):
        n = max(1, len(flow_layout({"box": box, "cols": 2, "items": items[i:], "size": FLOW_TEXT, "spread": True})))
        if i + n < len(items) and n > 2 and n % 2:
            n -= 1                    # a page ends on a pair, so the next starts with a tailwind in its first column
        chunk = items[i:i + n]
        pages.append(fit(chunk, box[3], (True,)) or (chunk, 2, FLOW_TEXT, True))
        i += n
    return pages


def claim_layers(text: str, layers: list[str], members: list | None = None) -> list[str]:
    """The layers a tailwind or risk names, by the layer's own words (at most two), so each claim says which part of the chain it is about.
    y57 (R57, the audit of the live R56 decks, PAY-16: "Software platforms such as Toast and Block bundle payments" tagged to two layers neither
    company is in): a claim that names member companies is tagged to the layers those companies are in (`members`: their names and layers)."""
    from .intel.theme_data import _name_marks, _stems, does_the_work
    by_co = []
    for mb in members or []:
        if mb.get("layer") in layers and any(re.search(rf"(?<![\w-]){re.escape(m)}(?![\w-])", text or "") for m in _name_marks(clean_name(mb.get("name") or ""))):
            by_co.append(mb["layer"])
    if by_co:
        return list(dict.fromkeys(by_co))[:2]
    out = []
    for name in layers:
        words = _stems(name)
        if words and does_the_work(text, words):
            out.append(name)
    return out[:2]


OWN_MOVE = 1.0                    # points the named institutions' stake must move for a company to be listed among the ownership changes


def changed(x, by: float) -> bool:
    return x is not None and abs(x) >= by


REF = re.compile(r"⟦([^⟧]+)⟧")


def premium_words(p: float) -> str:
    """A P/E set against its peers' in words, one sign only: "23.7% below", "12.0% above", "level with"."""
    text = f"{abs(p):.1f}"
    return "level with" if float(text) == 0 else f"{text}% {'above' if p > 0 else 'below'}"


def no_value_words(size: dict, short: bool = False) -> str:
    """acc123 (LIVE21 N-02): "; 4 more have no market value stored (TSMC, UMC, ...)": what the total leaves out, said beside it. `short`
    (rev140, LIVE24 A: the Defence cover's tile cut its note to "3 more have…"): the count alone, for a cover tile; the size slide names them."""
    n = int((size or {}).get("no_value_n") or 0)
    if not n:
        return ""
    if short:
        return f"; {n} more {'has' if n == 1 else 'have'} none"
    names = [str(x.get("name") or x.get("symbol")) for x in (size.get("no_value") or [])[:4]]
    return f"; {n} more {'has' if n == 1 else 'have'} no market value stored ({', '.join(names)}{f' and {n - len(names)} more' if n > len(names) else ''}), so the total leaves {'it' if n == 1 else 'them'} out"


def mid_case(label: str) -> str:
    """deck143 (LIVE24 A: "Median Dividend yield"): a measure's name inside a phrase, its first word in lower case unless it is an
    abbreviation ("dividend yield", "gross NPA", "CET1 ratio", "FFO / revenue")."""
    t = str(label or "")
    return t[0].lower() + t[1:] if len(t) > 1 and t[0].isupper() and t[1].islower() else t


def theme_together(v: dict) -> tuple | None:
    """The theme's EBITDA margin together (revenue-weighted): (period, margin, companies). From "What changed" (the same companies each year)
    when the theme has it; deck143 (LIVE24 A: the US semiconductors cover led with a 12.5% median of many small names, and no margin together
    was kept because its companies close their years in different months): else each company's latest year, over the companies of the
    median (the core companies in the calculations whose margin counts), so the two are of one population."""
    sec = v.get("sections") or {}
    mg = sec.get("margins") or {}
    tog = next(((y, x) for y, x in reversed(list(zip(mg.get("years") or [], mg.get("ebitda") or []))) if x is not None), None)
    if tog and (mg.get("n") or 0) >= MIN_BASE:
        return tog[0], tog[1], mg["n"]
    wide, seen = set(v.get("company_wide") or []), {}
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            sym = c.get("symbol")
            if (not sym or sym in seen or sym in wide or c.get("dust") or c.get("adjacent") or c.get("bank")
                    or c.get("status") == "unverified" or not in_calc(c)):
                continue
            e = _in_median(c, "ebitda")
            if c.get("revenue") and c["revenue"] > 0 and e is not None:
                seen[sym] = (c["revenue"], e)
    tot = sum(r for r, _ in seen.values())
    if len(seen) < MIN_BASE or tot <= 0:
        return None
    return "latest year", round(sum(r * e for r, e in seen.values()) / tot, 1), len(seen)


def cover_margin(sec: dict, med, ebm, v: dict | None = None) -> tuple:
    """deck127: the cover's margin tile: the median company's, or, when the theme's margin together (revenue-weighted, theme_together) is more
    than TILE_GAP points from it, that margin with the middle company said in its note."""
    tog = theme_together({**(v or {}), "sections": sec})
    if tog and med is not None and abs(tog[1] - med) > TILE_GAP:
        return ("EBITDA margin, together", ebm(tog[1]), f"Revenue-weighted; median {ebm(med)}")
    return ("Median EBITDA margin", ebm(med))


def abroad_words(size: dict, capf) -> str:
    """deck127 (LIVE22 A N-02): "; 4 US-listed companies based abroad (TSMC, ASML) are worth $2.9 tn more and are outside it": the companies that
    file as foreign issuers stay out of every total, but the total says what they would add, so it never reads as the whole theme's size.
    deck171: more than two said "(TSMC, ASML and 3 more)", never with an ellipsis."""
    ab = (size or {}).get("abroad_listed") or {}
    n = int(ab.get("n") or 0)
    if not n or not ab.get("total_cap"):
        return ""
    names = [str(x.get("name") or x.get("symbol")) for x in (ab.get("names") or [])[:2]]
    return (f"; {n} US-listed {'company' if n == 1 else 'companies'} based abroad ({', '.join(names)}{f' and {n - len(names)} more' if n > len(names) else ''}) "
            f"{'is' if n == 1 else 'are'} worth {capf(ab['total_cap'])} more and outside it")


def peer_cover_words(val: dict) -> str:
    """How far comparable peers go (R29): "Comparable peer sets for 0 of the 24 companies with a P/E."."""
    pe_n = (val.get("pe") or {}).get("n") or 0
    pp = (val.get("peers") or {}).get("pe") or {}
    k = pp.get("n") or 0
    if k * 2 >= pe_n > 0 and pp.get("like") is False:          # d1
        return (f"Peer sets of similar size in their sector for {k} of the {pe_n} companies with a P/E, mostly of other industries than the "
                "companies' own: not like for like.")
    if 0 < pe_n < MIN_BASE:         # deck177: "of the 1 companies": too few P/Es for a median say so, one company as one
        return f"{_n(pe_n, 'company has', 'companies have')} a P/E: too few for a median of the theme's own or a peer comparison."
    return f"Comparable peer sets for {k} of the {pe_n} companies with a P/E."


def span_mid(s, f=lambda v: _pc(v)) -> str:
    """y57 (R57): a headline multiple's range, its 10th to 90th percentile where the stat has them (theme_data.stat_mid), else its full range."""
    if s and s.get("p10") is not None and s.get("p90") is not None:
        return _span({"min": s["p10"], "max": s["p90"]}, f)
    return _span(s, f)


_LAYER_WORDS_GENERIC = {"companies", "company", "makers", "maker", "providers", "provider", "operators", "operator", "products", "services",
                        "service", "players", "firms", "suppliers", "other", "their", "with", "from", "and", "related", "solutions", "larger", "smaller"}


def words_naming(layer: str, v: dict) -> list[tuple[str, str]]:
    """y57 (R57): the theme's members whose own words name an empty layer's work: every one of its distinguishing words, by stem, close
    together (within a few words, so a bank lending to small businesses names no "small finance bank"); [(name, the layer it sits in)],
    largest first."""
    want = {w[:5] for w in re.findall(r"[a-z]+", str(layer or "").lower()) if len(w) >= 4 and w not in _LAYER_WORDS_GENERIC}
    if not want:
        return []
    need = len(want)
    out = []
    for mb in sorted(v.get("members") or [], key=lambda m: -(m.get("cap") or 0)):
        what = str(mb.get("what") or "").lower()
        if not what or not mb.get("layer") or mb.get("layer") == layer:
            continue
        toks = [w[:5] for w in re.findall(r"[a-z]+", what)]
        span = need + 2
        if any(want <= set(toks[i:i + span]) for i in range(max(1, len(toks) - span + 1))):
            out.append((clean_name(mb.get("name") or mb.get("symbol") or ""), mb["layer"]))
    return out


def descriptive_line(val: dict) -> str:
    """The descriptive valuation's headline (R29, when comparable peers cover under half): the theme's own medians, each with its count and
    range, and how far peers go; never a premium, a discount or a market comparison."""
    parts = []
    for key, label in (("pe", "P/E"), ("pb", "P/B"), ("ev_ebitda", "EV/EBITDA")):
        st = val.get(key) or {}
        if st.get("median") is not None and (st.get("n") or 0) >= MIN_BASE:
            rng = (f"10th to 90th percentile {span_mid(st, _times)}" if st.get("p10") is not None else f"{_times(st['min'])} to {_times(st['max'])}")
            parts.append(f"{label} {_times(st['median'])} ({_n(st['n'], 'company', 'companies')}, {rng})")
    pe_n = (val.get("pe") or {}).get("n") or 0
    k = (((val.get("peers") or {}).get("pe") or {}).get("n")) or 0
    head = "The theme's own median " + ", ".join(parts) if parts else "The theme's own valuation"
    if k * 2 >= pe_n > 0 and (((val.get("peers") or {}).get("pe") or {}).get("like") is False):
        # d1: peers for most, but of other industries than the companies' own: not like for like, so no relative figure
        priced = f", prices at the {_day(val['price_at'])} close" if parts and val.get("price_at") else ""
        return f"{head}{priced}; the companies of similar size in their sector are mostly of other industries, so no relative figure"
    # m2 (live R32 Telecom: the one deck of 14 whose P/E line named no price date): the theme's own multiples are on prices too
    priced = f", prices at the {_day(val['price_at'])} close" if parts and val.get("price_at") else ""
    # deck143 (LIVE24 A, the PSB deck: "comparable peers for 0 of 1"): what the count is of, said; rev144 (LIVE25 A: "0 of the 1 with a P/E"
    # beside a P/B headline of 12 banks): too few P/Es for a median of their own say nothing of peers
    if pe_n < MIN_BASE:
        return f"{head}{priced}"
    return f"{head}{priced}; comparable peers for {k} of the {pe_n:,} with a P/E, so no relative figure"


SCATTER_MAX = 14              # deck163b: the companies a dot chart names at most (the largest by market value), so its labels stay readable


def valuation_visual(v: dict, sec: dict, val: dict, name_of, dots: bool = True) -> dict | None:
    """deck163b: the valuation page's picture where its table takes the full width, as a block's options with its kind: for a lender theme P/B
    against ROE (one dot a company, the largest SCATTER_MAX by market value, of 4 or more with both); else each layer's median P/E (a median
    of MIN_BASE companies or more, two layers or more); else the P/E of the largest companies with one (3 or more). None when there is none."""
    status = v.get("status") or {}
    leaders = [x for x in sec.get("leaders") or [] if status.get(x.get("symbol")) != "unverified"]
    if dots and is_lender_set(leaders):
        both = sorted((x for x in leaders if x.get("roe") is not None and (x.get("pb") or 0) > 0 and x.get("cap")), key=lambda x: -x["cap"])[:SCATTER_MAX]
        if len(both) >= 4:
            return {"kind": "scatter", "title": f"P/B against ROE, the {_n(len(both), 'largest company', 'largest companies')} with both",
                    "how": HOW["pb_roe"], "items": [(name_of(x["symbol"], x["name"]), x["roe"], x["pb"]) for x in both],
                    "xname": "ROE, latest year", "yname": "P/B, market value over equity", "xfmt": "pct1", "yfmt": "x1"}
    lays = [x for x in val.get("by_layer") or [] if ((x.get("pe") or {}).get("n") or 0) >= MIN_BASE and (x["pe"].get("median") or 0) > 0]
    if 2 <= len(lays) <= 12:
        return {"kind": "hbars", "title": "Median P/E by layer", "how": HOW["pe_layers"],
                "cats": [f"{x['layer']} ({_of_n(x['pe']['n'], x.get('n'))})" for x in lays],          # each median's count, "N of M" (R25)
                "vals": [x["pe"]["median"] for x in lays], "fmt": "x1"}
    top = sorted((x for x in leaders if (x.get("pe") or 0) > 0 and x.get("cap")), key=lambda x: -x["cap"])[:8]
    if len(top) >= 3:
        return {"kind": "hbars", "title": f"P/E of the {_n(len(top), 'largest company', 'largest companies')} with one", "how": HOW["pe_top"],
                "cats": [name_of(x["symbol"], x["name"]) for x in top], "vals": [x["pe"] for x in top], "fmt": "x1"}
    return None


def layer_valuation_rows(val: dict):
    """(head, rows, widths) of each layer's own median P/E, P/B and EV/EBITDA with its count (R29: the descriptive valuation by layer); None
    with fewer than two layers to show."""
    lays = [x for x in val.get("by_layer") or [] if any(x.get(k) for k in ("pe", "pb", "ev_ebitda"))]
    if len(lays) < 2:
        return None
    rows = [[x["layer"]] + [_medn(x.get(k), None, _times) if x.get(k) else "–" for k in ("pe", "pb", "ev_ebitda")] for x in lays]
    return ["Layer: its own medians (companies)", "P/E", "P/B", "EV/EBITDA"], rows, [3.1, 1.3, 1.3, 1.3]


def pe_peer_line(pp: dict) -> str:
    """The one P/E comparison the deck makes (R17-010: the findings said 8.2% above while the table's medians were 3.4% apart): the median P/E
    of the companies that have comparable peers against the median of their peers' medians, both over the same companies, and the gap is
    the ratio of those two medians, the two numbers the valuation table shows. Which peer set it is, and how many have none, said (R27)."""
    # d1: the peers most used, by name (the live Release 41 Banks deck named none)
    named = f" (peers most used: {', '.join(clean_name(x) for x in pp['names'])})" if pp.get("names") else ""
    return (f"Median P/E {_times(pp['theme'])} for the {_n(pp['n'], 'company', 'companies')} with comparable peers {peer_set_words(pp)}, "
            f"{premium_words(pp['premium'])} their peers' median of {_times(pp['peers'])}{named}"
            + (f" (prices at the {_day(pp['as_of'])} close)" if pp.get("as_of") else "") + no_peer_words(pp))       # LIVE6-006: one date format


def dated_peers(v: dict) -> dict:
    """The theme's comparisons with its peers as every slide reads them (R35, GPT reviews of R31.5-R31.9: the live Retail deck's P/E line
    named no price date): the P/E one carries the close its prices are of, the dive's own or, for a dive kept from before, the deck's
    "as of" day. publication_gate set it after the slides were written, so no line had it."""
    val = (v.get("sections") or {}).get("valuation") or {}
    found = val.get("peers") or {}
    if isinstance(found.get("pe"), dict) and not found["pe"].get("as_of") and v.get("as_of"):
        found["pe"]["as_of"] = str(v["as_of"])[:10]
    # m2: the valuation's own price day (descriptive_line: a theme with no comparable peers states its own P/E, on the same close)
    day = (found.get("pe") or {}).get("as_of") if isinstance(found.get("pe"), dict) else None
    if val and not val.get("price_at") and (day or v.get("as_of")):
        val["price_at"] = str(day or v["as_of"])[:10]
    return found


def peer_moved_line(pp: dict) -> str:
    """"Their peers' median P/E was 19.2x at the 2026-11-08 close and is 18.4x at the 2026-11-09 close: prices moved between the two closes."
    (R35: the stored run before this one, said only when the two are more than theme_data.PEER_MOVE % apart; "" otherwise). Neutral: the
    two figures, their days and what differs between the runs, never a cause guessed beyond that."""
    mv = pp.get("moved") or {}
    if not mv.get("from") or not mv.get("to"):
        return ""
    same_day = mv.get("on") and mv.get("on") == mv.get("at")
    k0, k1, n0, n1 = mv.get("peers_from"), mv.get("peers_to"), mv.get("n_from"), mv.get("n_to")
    count = (f"; {n0:,} of the theme's companies compared then, {n1:,} now" if n0 and n1 and n0 != n1 else "") + \
        (f"; {k0:,} peers behind it then, {k1:,} now" if k0 and k1 and k0 != k1 else "")
    if same_day:
        return (f"Their peers' median P/E was {_times(mv['from'])} at an earlier run on the {_day(mv['on'])} close and is {_times(mv['to'])} now: "
                f"the peers or their reported figures changed{count}.")
    return (f"Their peers' median P/E was {_times(mv['from'])} at the {_day(mv['on']) if mv.get('on') else 'earlier'} close and is {_times(mv['to'])} "
            f"at the {_day(mv['at']) if mv.get('at') else 'latest'} close: prices moved between the two closes{count}.")


def no_peer_words(pp: dict) -> str:
    """"; 3 with no comparable peer set (left out)", or "" (R27: a company without enough comparable peers is counted, never compared)."""
    k = pp.get("none") or (pp.get("sets") or {}).get("none") or 0
    return f"; {k} with no comparable peer set (left out)" if k else ""


def peer_set_words(pp: dict) -> str:
    """Which companies the peers are (R27, the owner's outside review: business model and sector first, then size, never the whole market):
    their own sector outside the theme, or the sector with the theme's other companies counted, each of similar market value.
    R40 (the owner's review of the live Release 39 decks: "outside the the theme" read in 13 decks, where "outside the theme for 93, the
    theme's other companies counted for 1" wraps after "the"): said as "this theme", so no wrap of the sentence puts one "the" beside
    another."""
    sets = {k: n for k, n in (pp.get("sets") or {}).items() if k != "none" and n}
    sec_n, th_n = sets.get("sector", 0), sets.get("sector_theme", 0)
    if not sets:
        return "(no comparable peer set)"
    if not th_n:
        return "(own sector, similar market value, outside this theme)"
    if not sec_n:
        return "(own sector, similar market value, this theme's other companies counted)"
    return f"(own sector, similar market value: outside this theme for {sec_n}, with this theme's other companies counted for {th_n})"


PEER_MIN = 10                     # theme_data.PEER_MIN: comparable peers a company needs for its relative comparison


def _refs(slides: list) -> None:
    """Page references: "⟦Valuation⟧" in a finding becomes "p. 31", the first slide whose title starts with it ("" when there's none)."""
    first = {}
    for i, s in enumerate(slides, 1):
        first.setdefault(re.sub(r" \(\d+ of \d+\)$", "", s.title), i)
        for t in getattr(s, "also", None) or []:          # e78: a block put under another page's title (a short list of dated updates)
            first.setdefault(t, i)

    gone = []                     # R48: a reference that finds no page, kept for the publication gate (provenance_flags)
    # deck89 round 2: a page kept with the deck and not printed (held) is on the theme's page; how each figure is built is said, a line each,
    # on the one method page
    kept = {re.sub(r" \(\d+ of \d+\)$", "", x.title) for x in held(slides)}

    def page(m):
        hit = next((p for t, p in first.items() if t.startswith(m.group(1))), None)
        if not hit and m.group(1).startswith(NOTES_TITLE):
            hit = next((p for t, p in first.items() if t.startswith(METHOD_TITLE)), None)
        if not hit and any(t.startswith(m.group(1)) for t in kept):
            return RECORDS
        if not hit:
            gone.append(m.group(1))
        return f"p. {hit}" if hit else ""

    def fix(x):          # (round 2: "appendix, on the theme's page" says it once: the record is on the theme's page)
        return REF.sub(page, x).replace(" ()", "").replace("()", "").replace(f"appendix, {THEME_PAGE}", THEME_PAGE).replace(f"appendix, {RECORDS}", RECORDS).rstrip() if isinstance(x, str) else x
    for s in with_held(slides):            # deck89 round 2: the records kept with the deck point to the printed pages too
        s.subtitle = fix(s.subtitle)
        for b in s.blocks:
            if b.get("paras"):
                b["paras"] = [fix(x) for x in b["paras"]]
            if b.get("rows"):
                # a "Slide" column whose pages aren't in this deck is dropped with its empty cells (R19): no reference is lost there
                k = (b.get("head") or []).index("Slide") if "Slide" in (b.get("head") or []) else None

                def cell(j, x):
                    n = len(gone)
                    out = fix(x)
                    if j == k:
                        del gone[n:]
                    return out
                b["rows"] = [r if isinstance(r, dict) else [cell(j, x) for j, x in enumerate(r)] for r in b["rows"]]
            if b.get("items") and isinstance(b["items"][0], dict):
                b["items"] = [{**it, "lines": [fix(x) for x in it.get("lines") or []], "value": fix(it.get("value")), "title": fix(it.get("title")),
                               "note": fix(it.get("note"))} for it in b["items"]]
        if gone:
            slides[0].unresolved = list(getattr(slides[0], "unresolved", None) or []) + [(s.title, x) for x in gone]
            gone.clear()


UPDATES_TITLE = "Dated company updates"
MERGE_ROWS = 3                  # e78: a list of dated updates this short goes under the page before it when it fits there (deck181: 3, was 2)
_AUDITOR_KIND = re.compile(r"\b(statutory|secretarial|internal|cost|joint)\s+auditors?\b", re.I)
_AUDITOR_NEW = re.compile(r"\bappoint\w*\b.{0,120}\bauditors?\b|\bauditors?\b.{0,80}\b(?:appointed|appointment)\b|\bin place of\b|"
                          r"casual vacancy.{0,80}\b(?:fill|appoint)", re.I | re.S)
_AUDITOR_CLEAR = re.compile(r"\bno (?:other )?(?:material )?(?:concerns?|issues?|reasons?)\b|\b(?:has|have|had) not raised any\b|"
                            r"\bnot raised any (?:concerns?|issues?)\b|\bno concerns? (?:or issues? )?(?:was|were|has been|have been) raised\b", re.I)


def auditor_update(x: dict) -> tuple[str, str]:
    """(the event, its context) of an auditor's resignation as its filing states it (m2): which auditor when the filing's subject or text
    names the kind, and, only where those words say so, that a new auditor was appointed and that no concerns were raised. Fixed patterns
    over the stored filing; nothing is said that the filing doesn't."""
    words = f"{x.get('subject') or ''} {x.get('text') or ''}"
    kind = _AUDITOR_KIND.search(words)
    fact = f"Resignation of the {kind.group(1).lower()} auditor" if kind else "Resignation of an auditor"
    ctx = []
    if _AUDITOR_NEW.search(words):
        ctx.append("a new auditor was appointed")
    if _AUDITOR_CLEAR.search(words):
        ctx.append("the auditor raised no concerns")
    return fact, ("The filing says " + " and that ".join(ctx) + ".") if ctx else ""


def watch_list(v: dict, today: date) -> list[dict]:
    """"Dated company updates" (m2, the outside review of the live R32 decks; "Worth a watch" before: the owner, 7 Nov: a list only,
    rule-based; no view of what to do). Each row is one event as a neutral fact (`fact`), its exact day (`at`), whether it is scheduled or
    already announced or filed (`status`), where it is from (`source`, with the filing's `url` when held), what the source adds that a reader needs (`context`, "" when it
    adds nothing) and the slide it is on (`ref`): results filed but not yet in the figures, an auditor's resignation, a promoter stake
    move of a point or more, results scheduled in the next week, and an operating figure a quarter or more above or below a year before
    (not held). An entry with no day is not a dated update: a net margin above the EBITDA margin stays on the data-confidence page. No
    word says whether an event is good or bad."""
    sec = v.get("sections") or {}
    own, ev, q = sec.get("ownership") or {}, sec.get("events") or {}, sec.get("quarter") or {}
    out = []
    for x in q.get("earlier") or []:
        if x.get("filed_unread"):
            out.append({"name": x["name"], "fact": f"Quarterly results; the figures in this deck are still {x.get('of') or 'an earlier quarter'}",
                        "at": x["filed_unread"], "status": "Announced", "source": "Results filing", "ref": "The latest quarter"})
    for x in own.get("red_flags") or []:
        if "auditor" in str(x.get("label")).lower():
            fact, ctx = auditor_update(x)
            out.append({"name": x["name"], "fact": fact, "context": ctx, "at": x.get("at"), "status": "Announced", "source": "Exchange filing",
                        "url": x.get("url"), "ref": "Events"})
    for x in own.get("holdings") or []:
        if changed(x.get("promoter_change"), 1.0):
            out.append({"name": x["name"], "fact": f"Promoters' stake {_pts(x['promoter_change'])} to {_pc(x.get('promoter'))} in the quarter to {_month(quarter_end(x.get('quarter')))}",
                        "at": x.get("quarter"), "status": "Filed", "source": "Shareholding filing", "ref": "Ownership"})
    soon = (today + timedelta(days=7)).isoformat()
    for x in ev.get("results_due") or []:
        if str(x.get("date")) <= soon:
            # a day still ahead is scheduled; one already past, with no results stored for it, was the scheduled day (never "announced")
            ahead = str(x.get("date"))[:10] >= today.isoformat()
            out.append({"name": x["name"], "fact": results_purpose(x.get("purpose")), "at": x.get("date"),
                        "status": "Scheduled" if ahead else "Was scheduled", "context": "" if ahead else "No results for it are in this deck yet.",
                        "source": "Results calendar", "ref": "Events"})
    biz = v.get("business") or {}
    for g in (biz.get("layers") or []) + (biz.get("subs") or []):
        for r in g.get("rows") or []:
            if r.get("held") or biz_stale(r, today) or any(o["name"] == r["name"] and o["ref"] == "Operating" for o in out):
                continue
            if changed(r.get("change_year"), 25.0) and "%" not in (r.get("unit") or "") and r.get("filed"):
                out.append({"name": r["name"], "fact": f"{r.get('metric') or 'Operating figure'} {_bizchg(r['change_year'], r.get('unit'))} on a year before "
                                                         f"({_period(r.get('period'), r.get('span') or 'month')})", "at": r.get("filed"),
                            "status": "Filed", "source": "Operating update", "url": r.get("url"), "ref": "Operating"})
    seen, uniq = set(), []
    for x in out:
        k = (x["name"], x["fact"])
        if k not in seen and x.get("at"):
            seen.add(k)
            uniq.append(x)
    return uniq[:WATCH_MAX]


def results_purpose(purpose) -> str:
    """What a scheduled results day is for, as the calendar states it: "Financial results", or "Financial results; other business matters"
    (the calendar's own "Financial Results/Other business matters", in sentence case; an acronym keeps its capitals)."""
    parts = [p.strip() for p in re.split(r"\s*/\s*|\s*;\s*", str(purpose or "")) if p.strip()]
    said = "; ".join(" ".join(w.lower() if w.istitle() else w for w in p.split()) for p in parts)
    if not re.search(r"result", said, re.I):
        said = f"financial results; {said}" if said else "financial results"
    return said[:1].upper() + said[1:]


WATCH_MAX = 16
VERIFIED_SHOWN = 3         # R46: verified figures named on the data-confidence page; every one is on the source page


SOURCES_TITLE = "Figure sources"        # R46: the appendix page of every checked figure's source record


def source_words(src: dict | None, page: bool = True) -> str:
    """R46: a figure's source as its record holds it: the document, the period, (with `page`) the stored page it was read from and the day it was
    built; "source not stored" when the record has none (never a document made up)."""
    if not src:
        return "source not stored"
    bits = [src.get("document") or "document not stored", src.get("period") or "period not stored"]
    if src.get("filed"):
        bits[0] += f", filed {_day(src['filed'])}"
    if page and src.get("page"):
        bits.append(f"page {src['page']}" + (f", built {_day(src['built'])}" if src.get("built") else ""))
    return "; ".join(bits)


def bare(v) -> str:
    """R46: an amount in the unit a source record states once ("1,000", "−16,280", "2.5"), with the real minus."""
    x = f"{abs(v):,.1f}" if abs(v) < 10 else f"{abs(v):,.0f}"
    return (MINUS if v < 0 and float(x.replace(",", "")) != 0 else "") + x


def line_words(lines: list[dict] | None, unit) -> str:
    """R46: a figure's statement lines as stored, the unit said once and each line with its value ("₹ crore: revenue 511; net profit 316; tax
    rate not stored"), for a reader to work the figure out again."""
    from .intel.theme_data import gpts
    said = "; ".join(f"{x['line'].replace(' (EBITDA)', '')} " + ("not stored" if x.get("value") is None else gpts(x["value"]) if x.get("pct") else bare(x["value"]))
                     for x in lines or [])
    return f"{unit}: {said}" if said and unit else said


def shown_words(x: dict) -> str:
    """R46: what a checked figure's stored lines show, from its record, in the record's unit: net profit over revenue, and for a net margin above
    the EBITDA margin the gap with each stored line that covers it, or the lines not stored; the checks that flagged it otherwise. No cause
    beyond the lines."""
    from .intel.theme_data import pts
    got = {ln["key"]: ln.get("value") for ln in x.get("lines") or []}
    s_, p_ = got.get("sales"), got.get("profit")
    out = []
    br = x.get("bridge")
    if x.get("key") == "net" and s_ and s_ > 0 and p_ is not None and not br:
        out.append(f"net profit over revenue: {pts(p_ / s_ * 100)}")
    if br:
        lifts = [f"{LIFT_SHORT[i['key']]} {bare(i['value'])}" for i in br.get("items") or []]
        if br.get("gap") is not None and br["gap"] <= 0:
            out.append("at or below the year's operating profit")
        else:
            gap = f"above EBITDA by {bare(br['gap'])}" if br.get("gap") is not None else "above EBITDA"
            if x.get("state") == "verified_extreme":
                out.append(f"{gap}: covered by " + ", ".join(lifts))
            else:
                out.append(gap + (f"; {', '.join(lifts)} cover{'s' if len(lifts) == 1 else ''} part" if lifts else ""))
                from .intel.theme_data import missing_said
                out.append(missing_said(br) or "the stored lines don't cover it")       # ex49: which line is still missing, and why
    elif x.get("key") == "net" and x.get("state") == "verified_extreme":
        said = {(x.get("sign") or {}).get("why"), (x.get("sign_page") or {}).get("why")}
        out += [p for p in str(x.get("why") or "").split("; ")[1:] if p and p not in said]           # e.g. "at or below its 81.7% EBITDA margin"
    elif x.get("state") != "verified_extreme" or not out:
        out.append(", ".join(x.get("checks") or []) or STATE_WORDS.get(x.get("state"), ""))
    out += sign_words(x)
    return "; ".join(o for o in out if o)


def sign_words(x: dict) -> list[str]:
    """R48: what the year's stored lines show of a sign check, short, for the source page: the EBIT and the capital employed a negative ROCE
    is set against (and which explanation they give, or that they don't reconcile), and the year the page's own net margin is of."""
    from .intel.theme_data import pts
    out = []
    sg = x.get("sign")
    if sg:
        ce, eb = sg.get("capital") or {}, sg.get("ebit")
        cap = f"capital employed {bare(ce['value'])} (equity {bare(ce['equity'])}, debt {bare(ce['debt'])})" if ce else ""
        ebit = f"EBIT {bare(eb)} ({sg.get('ebit_how')})" if eb is not None else ""
        roce = pts(sg["roce"]) if sg.get("roce") is not None else "the ROCE"
        out.append({"negative_capital": f"{cap}: ROCE {roce} on negative capital",
                    "operating_loss": f"{ebit}: an operating loss, as ROCE {roce} says",
                    "other_year": f"{ebit} on {cap}" + (f", {pts(eb / ce['value'] * 100)}" if ce and eb is not None and ce.get("value") else "")
                                  + f"; ROCE {roce} not of the year (another year a loss)",
                    "lines_disagree": f"{ebit} on {cap}" + (f", {pts(eb / ce['value'] * 100)}" if ce and eb is not None and ce.get("value") else "")
                                      + f": ROCE {roce} not reconciled",
                    }.get(sg.get("kind"), f"ROCE {roce} beside a net profit: no EBIT or book value stored to reconcile them"))
    sp = x.get("sign_page")
    if sp:
        out.append(f"the page's own net margin is {sp['year']}'s" if sp.get("ok") else "the page's own net margin: no stored year gives it")
    return out


LIFT_SHORT = {"other_income": "other income", "before_tax": "items before tax", "tax_credit": "a tax credit", "after_tax": "items after tax"}


def verified_words(x: dict) -> str:
    """R46: one verified figure as the data-confidence page names it, enough to work it out again: the company, the figure, the year's net profit
    over its revenue (or the reason it is kept), the stored lines that cover a net margin above the EBITDA margin, and the source document."""
    from .intel.theme_data import amount
    parts = [p for p in str(x.get("why") or "").split("; ") if p]
    br, unit = x.get("bridge"), (x.get("source") or {}).get("unit")
    if br and br.get("gap") is not None and br["gap"] > 0 and br.get("items"):
        extra = [f"above EBITDA by {amount(br['gap'], unit)}: " + " and ".join(f"{LIFT_SHORT[i['key']]} {amount(i['value'], unit)}" for i in br["items"])]
    elif br and br.get("gap") is not None and br["gap"] <= 0:
        extra = ["at or below the year's operating profit"]
    else:
        extra = parts[1:]
    doc = (x.get("source") or {}).get("document") or "source not stored"
    return f"{x['name']}, {HELD_WORDS.get(x['key'], x['key'])} {_pc(x['value'])} (" + "; ".join(parts[:1] + extra + [doc]) + ")"


def only_arithmetic(x: dict) -> bool:
    """rv51 (R51, the outside review of the live Release 49 decks: "verified" must mean the calculation, accounting basis and supporting
    statement lines were checked): a kept figure whose check only worked its arithmetic out again (net profit over revenue), or whose
    accounting basis (consolidated or standalone) the stored page doesn't hold."""
    doc = str((x.get("source") or {}).get("document") or "")
    return x.get("state") == "verified_extreme" and (x.get("checked") == "arithmetic" or not doc or "consolidated or standalone is not stored" in doc)


def state_word(x: dict) -> str:
    """A checked figure's state as a deck says it (STATE_WORDS); rv51: "arithmetic reproduced" for one only_arithmetic."""
    return "arithmetic reproduced" if only_arithmetic(x) else STATE_WORDS.get(x.get("state"), "–")


def verified_row(vf: list[dict], short: bool = False) -> list[str]:
    """R46 (the outside review of the live R45 decks): the data-confidence page's "Verified figures": each named with what works it out again and
    its source document, every one with its stored page and lines on the appendix's source page; `short`, names only, for a page whose checks
    don't fit otherwise (no check is ever cut off the page). rv51 (R51): those whose calculation, accounting basis and statement lines were
    checked ("verified") apart from those whose arithmetic alone was worked out again ("arithmetic reproduced"), each with its period and the
    lines used (verified_words)."""
    full, arith = [x for x in vf if not only_arithmetic(x)], [x for x in vf if only_arithmetic(x)]
    shown = (full + arith)[:VERIFIED_SHOWN]
    if short:           # y57 (R57, the audit of the live R56 Software deck: "AppLovin Corp; IonQ, Inc.; IonQ, Inc."): a company once, its figures counted
        by_name = {}
        for x in shown:
            by_name[x["name"]] = by_name.get(x["name"], 0) + 1
        said = "; ".join(nm + (f" ({k} figures)" if k > 1 else "") for nm, k in by_name.items())
    else:
        said = "; ".join(verified_words(x) for x in shown)
    said += f"; and {len(vf) - VERIFIED_SHOWN} more" if len(vf) > VERIFIED_SHOWN else ""
    who = "Its" if len(vf) == 1 else "Each one's"
    if not arith:
        head = f"{_n(len(vf), 'unusual figure')} verified against {'its' if len(vf) == 1 else 'their'} own filed figures"
    elif not full:
        head = f"{_n(len(vf), 'unusual figure')}, arithmetic reproduced (net profit over revenue worked out again, nothing more checked)"
    else:
        head = f"{_n(len(vf), 'unusual figure')} checked: {len(full)} verified against their own filed figures, {len(arith)} arithmetic reproduced only"
    gains = sum(1 for x in vf if x.get("gain"))
    return ["Verified figures", f"{head}: {said}. {who} document, stored page and lines: ⟦{SOURCES_TITLE}⟧.",
            "Kept in every median and ranking." if not gains else       # y57: a verified gain outside the business is out of the net median
            f"Kept in every median and ranking, but {_n(gains, 'net margin')} far above the EBITDA margin (a gain outside the business, marked {GAIN}): "
            "out of the net margin's median and range."]


def gap_reasons(xs: list[dict]) -> str:
    """R46: why the stored lines don't explain each net margin above the EBITDA margin, counted by reason: the page built before profit before
    tax and tax were kept, a line the source gives none for, or lines that don't cover the gap."""
    from .intel.theme_data import LINE_WORDS
    old, gone, short = [], {}, []
    for x in xs:
        br = x.get("bridge") or {}
        if not br:
            continue
        if {"pbt", "tax_pct"} & set(br.get("unkept") or []):
            old.append(x)
        elif br.get("missing"):
            gone.setdefault(" or ".join(LINE_WORDS[k] for k in br["missing"]), []).append(x)
        else:
            short.append(x)
    # ex49 (R48): each company named with the lines it still needs (the stored page built before they were kept: read again once rebuilt)
    each = lambda g: "; ".join(f"{clean_name(x.get('name') or x.get('symbol') or '')}: {', '.join(LINE_WORDS[k] for k in (x.get('bridge') or {}).get('missing') or [])}"
                               for x in g[:6]) + (f"; and {len(g) - 6} more" if len(g) > 6 else "")      # noqa: E731
    bits = ([f"{_n(len(old), 'company', 'companies')} whose stored page holds no profit before tax or tax rate (built before these lines were kept; "
             f"read again once rebuilt), each still missing: {each(old)}"] if old else []) + \
        [f"{_n(len(g), 'company', 'companies')} with no {k} stored for the year ({each(g)})" for k, g in gone.items()] + (
            [f"{_n(len(short), 'company', 'companies')} whose stored lines don't cover the gap"] if short else [])
    return "; ".join(bits)


PARENTS_LABEL = "Parent and listed subsidiary"


def parents_row(v: dict) -> list[str] | None:
    """gl50 (R50, the rotating review of the live Cement deck: Grasim, whose whole-company figures consolidate UltraTech, and UltraTech both
    added into revenue totals): each pair of a parent and its listed subsidiary in the theme (theme_data.parents_of: the subsidiary's stored
    shareholding filing names the parent among its promoters with more than half its shares), and what the deck does: the subsidiary's revenue
    is left out of every total that adds the parent's (a layer's revenue, the theme's revenue and margins together); a figure of the two in
    different layers, and each one's market value and share of it, are each company's own, so the parent's includes its stake. None when the
    stored filings show none (a US theme: none is read)."""
    ps = [p for p in v.get("parents") or [] if isinstance(p, dict)]
    if not ps:
        if v.get("region") == "US":
            # data100: a subsidiary filing its annual report in its parent's combined report is detected (theme_data.filed_in)
            return [PARENTS_LABEL, "No shareholding filing is read for US companies: only a subsidiary filing in its parent's combined "
                                   "report is detected, and none here does.", "Not checked otherwise."]
        return None
    # data100: one found by a combined annual report (a US utility's subsidiary filing in its parent's report) said as that
    each = "; ".join((f"{clean_name(p['name'])} files its annual report in {clean_name(p['parent_name'])}'s combined report"
                      if p.get("by") == "report" else
                      f"{clean_name(p['name'])} is {p['pct']:g}% held by {clean_name(p['parent_name'])} (promoter, {p['quarter']} filing)")
                     + (", whose figures are its consolidated ones" if p.get("basis") == "consolidated" else ", whose figures are the whole company's"
                        if p.get("parent_wide") else "") for p in ps)
    # x57 (RC10): across layers too: the parent's layer's revenue has the subsidiary's taken out, and a parent whose figures are the whole
    # company's is a holding company of a member, in no core figure
    return [PARENTS_LABEL, f"{each}.", "The subsidiary's revenue is left out of every total that adds the parent's, and taken out of the parent's "
                                      "layer's revenue when the two are in different layers; a parent whose figures are the whole company's is "
                                      "shown as a holding company of a member, in no core figure; market values and their shares are each "
                                      "company's own, so the parent's includes its stake."]


def without_words(v: dict, described: bool = False) -> list[str]:
    """d53: the confirmed companies with figures whose own words are not shown (no description in their own words is kept), by name.
    r582 (R58.2, the live R58.1 Logistics deck: "87 description-verified" of 90 beside "4 companies with figures have no description in their
    own words yet", three of the four description-verified): a company whose stored description was read and verified its membership
    ("description_verified", the dive's `evidence`) has words of its own; one whose words hold no line a table shows is listed apart
    (`described`), never as one with no description."""
    ev = v.get("evidence") if isinstance(v.get("evidence"), dict) else {}
    out = []
    for x in v.get("layers") or []:
        for c in x.get("companies") or []:
            if c.get("status") != "unverified" and (c.get("revenue") is not None or c.get("profit") is not None) and not c.get("what") \
                    and (ev.get(c.get("symbol")) == "description_verified") == described:
                out.append(clean_name(c.get("name") or c.get("symbol") or ""))
    return list(dict.fromkeys(out))


def described_said(names_: list, most: int = 5) -> str:
    """r582: the description-verified companies with figures whose stored description holds no sentence on their work a table can show."""
    shown = ", ".join(names_[:most]) + (f" and {len(names_) - most} more" if len(names_) > most else "")
    return (f"{_n(len(names_), 'company', 'companies')} with figures {'is' if len(names_) == 1 else 'are'} description-verified, "
            f"{'its' if len(names_) == 1 else 'their'} stored description read, with no sentence on {'its' if len(names_) == 1 else 'their'} "
            f"own work a table can show: {shown}.")


def wordless_said(names_: list, most: int = 5) -> str:
    shown = ", ".join(names_[:most]) + (f" and {len(names_) - most} more" if len(names_) > most else "")
    return f"{_n(len(names_), 'company', 'companies')} with figures {'has' if len(names_) == 1 else 'have'} no description in {'its' if len(names_) == 1 else 'their'} own words yet: {shown}."      # r69e: one company has


PARTIAL_SHARE = 50          # d53: a theme whose checked companies are under this share of its list has a partial map, said wherever the map is


def partial_map(v: dict, cov: dict) -> str:
    """d53 (R53, the owner's review of the live R52 Biotech deck: 821 companies, 100 checked, 583 unread, while the deck read as a whole map):
    the sentence that says the map is partial when the companies checked are under PARTIAL_SHARE% of the theme's list, else ""."""
    mem = v.get("membership") or {}
    total = int(cov.get("total") or 0)
    # not checked: those whose membership was never checked, or those placed in "Other" because no word of theirs was read (d1 "unread");
    # e54: the checked ones are those of the figures' window and those the membership check reached beyond it (evidence_tally)
    unread = len({mb["symbol"] for mb in v.get("members") or [] if mb.get("symbol") and mb.get("unread")})
    t = evidence_tally(v, total)
    # y57 (R57, the audit of the live R56 Biotech deck: "membership checked for 313 of the theme's 820" on the findings page beside "membership
    # checked 423 of 820" on the next): the deck's one tally where it has one, the count every other page states
    gone = t["membership_unverified"] if t else max(total - int(mem.get("placed") or total), unread)
    n = total - gone
    if not total or n * 100 >= PARTIAL_SHARE * total:
        return ""
    return (f"A partial map: membership checked for {n:,} of the theme's {total:,} companies ({round(n * 100 / total)}%); {gone:,} are not checked "
            "yet, so the layers, medians and rankings are of the checked companies only.")


def population(v: dict) -> dict:
    """e54 (R54, the owner's review: Medical devices' "76 companies with figures" against layers adding up to 100, hospital operators among
    them): the deck's companies with figures by population, each once: {"core" (confirmed, with figures, not adjacent: every theme total and
    median is of these), "adjacent" (adjacent participants with figures, shown in their layers, in no theme figure), "adjacent_layers"}."""
    adj = {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")}
    seen, core, side = set(), 0, 0
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            s_ = c.get("symbol")
            if not s_ or s_ in seen or c.get("status") == "unverified" or (c.get("revenue") is None and c.get("profit") is None):
                continue
            seen.add(s_)
            if s_ in adj or c.get("adjacent"):
                side += 1
            else:
                core += 1
    return {"core": core, "adjacent": side, "adjacent_layers": [b["layer"] for b in v.get("layers") or [] if b.get("adjacent") and b.get("layer")]}


def halves_label(name: str) -> str:
    """deck101: the value chain table's row of a layer split into halves by market value, its halves' companies together."""
    return f"{name} (both halves)"


def adjacent_label(name: str, adjacent) -> str:
    """e54: a layer's name in a table or chart of layers, marked when it is an adjacent layer (shown, in no theme total, median or ranking)."""
    return f"{name} (adjacent)" if adjacent else name


CONSOLIDATED_HEAD = ("Layers whose medians include whole-company (consolidated) figures of companies that also earn another way, no segment "
                     "figures stored for them: ")


def consolidated_of(layer: dict, cos=None) -> list[tuple[dict, list[str]]]:
    """e54 (R54, the owner's review of the live R53 Software and Payments decks: a large platform's and a card lender's whole-company figures
    stood for their layers with nothing said): the companies in a layer's figures whose own record names another way of earning than the
    layer's (their secondary models, of another family), whose figures are therefore their whole company's, consolidated, with the other
    businesses in them: [(company, [models])]. A company already marked as a whole company (company_wide) is said so by that mark."""
    from .intel.theme_check import model_family
    from .intel.theme_data import model_family_of
    fam = model_family_of(layer.get("model"))
    if not fam:
        return []
    out = []
    for c in cos if cos is not None else layer.get("companies") or []:
        if c.get("status") == "unverified" or c.get("model_out") or c.get("company_wide") or not in_calc(c):
            continue
        other = [t for t in c.get("model_tags") or [] if model_family(t) and model_family(t) != fam]
        if other:
            out.append((c, other))
    return out


def consolidated_layers(layers: list) -> list[tuple[str, int]]:
    """e54: (layer, how many of its companies' figures are whole-company figures of another way of earning too) for each layer with any."""
    return [(b["layer"], len(got)) for b in layers if b.get("layer") and not b.get("adjacent") for got in [consolidated_of(b)] if got]


def consolidated_note(pairs: list, marked: bool) -> str:
    """e54: the layer page's note on its consolidated rows: who, what else they earn from, and what that does to the layer's medians."""
    from .intel.theme_check import MODELS
    ways = list(dict.fromkeys(MODELS[t][2] for _, ts in pairs for t in ts if t in MODELS))
    names_ = [clean_name(c.get("name") or c.get("symbol") or "") for c, _ in pairs]
    who = ", ".join(names_[:-1]) + f" and {names_[-1]}" if len(names_) > 1 else names_[0]
    return (("(consolidated): " if marked else "Consolidated figures: ") + f"{who} also earn{'s' if len(names_) == 1 else ''} from "
            + "; ".join(ways) + f". {'Its' if len(names_) == 1 else 'Their'} figures are the whole company's, consolidated (no segment figures are "
            "stored), so the layer's medians include those other businesses.")


def profiles_note(rows: list, by_layer: dict) -> str:
    """e54 (R54, the owner's review of the live R53 Payments deck: card lending, acquiring, processing and software layers side by side): the
    reason printed wherever layers of more than one way of earning are set side by side: their figures are of different kinds of business,
    so they are shown, never ranked against each other (a highest or lowest only among layers of one way of earning). "" with one way."""
    from .intel.theme_check import FAMILIES, MODELS
    from .intel.theme_data import model_family_of
    ways: dict = {}
    for r in rows:
        b = by_layer.get(r["layer"]) or {}
        m = b.get("model") if isinstance(b.get("model"), dict) else {}
        fam = model_family_of(m)
        if not fam or b.get("basis") == "rest" or b.get("scale") or m.get("by_how") or m.get("sparse"):
            continue
        way = MODELS[m["id"]][2] if m.get("id") in MODELS else (FAMILIES.get(fam) or ("", fam))[1]
        ways.setdefault(fam, (way, []))[1].append(r["layer"])
    if len(ways) < 2:
        return ""
    said = "; ".join(w for w, _ in ways.values())          # (each layer's page says its own way: no layer named beside another's here)
    return (f"These layers earn in {len(ways)} different ways: {said}. Their figures are of different kinds of business, so they are set side "
            "by side and never ranked against each other: a ranking is made only among layers of one way of earning.")


from .intel.theme_data import FOREIGN_KIND, FOREIGN_SAID, adjacent_layer_said       # noqa: E402 (fix20: the adjacent kinds no business is of)

ADJACENT_NOTE = ("A layer marked (adjacent): most of its companies' principal business is another kind than the theme's core members'; shown, "
                 "in no total, median or ranking of the theme.")
# fix20: with a layer of companies listed in the US but based abroad among them, said as what those are
ADJACENT_NOTE_ABROAD = ("A layer marked (adjacent): most of its companies' principal business is another kind than the theme's core members', or "
                        f"most of its companies are {FOREIGN_SAID}; shown, in no total, median or ranking of the theme.")


def adjacent_row(v: dict) -> list[str]:
    """d53 (R53, the owner's review: hospital operators in the Medical devices deck, device makers in the Hospitals deck): the adjacent
    participants, those whose principal business is of another kind than the theme's core members', by kind and name."""
    by: dict = {}
    off: dict = {}
    for x in v.get("adjacent") or []:
        # r62 (the owner's review of the live R60 Fertilizers and agrochemicals deck, P0): a supplier kind whose own words name no link to
        # the core's work is said apart, outside the theme's core business
        (off if x.get("unrelated") else by).setdefault(x["kind"], []).append(clean_name(x["name"]))
    # fix20 (the live R75 Restaurants deck: "8 companies whose principal business is another kind are adjacent participants: listed in the
    # US, based abroad 8 (...)"): the companies based abroad said as what they are, apart from those of another kind of business
    abroad = by.pop(FOREIGN_KIND, [])
    each = lambda d: "; ".join(f"{k} {len(ns)} ({', '.join(ns[:4])}{f' and {len(ns) - 4} more' if len(ns) > 4 else ''})" for k, ns in d.items())  # noqa: E731
    said = each(by)
    adj = (f"{_n(sum(len(x) for x in by.values()), 'company', 'companies')} whose principal business is another kind are adjacent participants: "
           f"{said}") if by else ""
    out_ = (f"{_n(sum(len(x) for x in off.values()), 'company', 'companies')} of another kind whose own words name no link to the core's work are "
            f"outside the theme's core business: {each(off)}") if off else ""
    far = (f"{_n(len(abroad), 'company', 'companies')} {FOREIGN_SAID} {'is an adjacent participant' if len(abroad) == 1 else 'are adjacent participants'} "
           f"({', '.join(abroad[:4])}{f' and {len(abroad) - 4} more' if len(abroad) > 4 else ''})") if abroad else ""
    moved = population_said(v.get("population_change"))
    if not by and not off and not abroad:
        return ["Core and adjacent", "No company of the theme is an adjacent participant now; " + moved,
                "Every company with figures is counted as a core member."]
    return ["Core and adjacent", f"The theme's core members are {v.get('core_kind') or 'its own industry'}; " + "; ".join(x for x in (adj, far, out_) if x) + "."
            + (" " + moved[:1].upper() + moved[1:] if moved else ""),
            "Shown, with their layer, as adjacent" + (" or outside the core business" if off else "") + "; in no total, median or ranking of the theme."]


def population_said(pc) -> str:
    """r68e (R68, the owner's review of the live R66 Payments deck: 16 -> 21 core members with figures, 64% -> 100% of the value, the
    adjacent card issuers and lenders folded in, none named): each company that joined or left the core members against the stored read
    before, with its reason (theme_changes.population_change); "" when none moved."""
    if not isinstance(pc, dict):
        return ""
    each = lambda xs: "; ".join(f"{clean_name(x['name'])} ({x['why']})" for x in xs[:6]) + (f"; and {len(xs) - 6} more" if len(xs) > 6 else "")  # noqa: E731
    parts = []
    if pc.get("left"):
        parts.append(f"{_n(len(pc['left']), 'company', 'companies')} left the core members against the previous stored version, now adjacent: "
                     + each(pc["left"]))
    if pc.get("joined"):
        parts.append(f"{_n(len(pc['joined']), 'company', 'companies')} joined the core members against the previous stored version, adjacent "
                     "before: " + each(pc["joined"]))
    # e81 (the owner's review of the R79 Payments deck, P0: "core 16 -> 17" with no company named): every other company that crossed
    if pc.get("core_in") or pc.get("core_out"):
        was_n, now_n = (pc.get("core") or [None, None])[:2]
        head = f"Core members with figures {was_n:,} to {now_n:,} against the previous stored version" if was_n is not None else "Core members with figures"
        bits = ([f"in: {each(pc['core_in'])}"] if pc.get("core_in") else []) + ([f"out: {each(pc['core_out'])}"] if pc.get("core_out") else [])
        parts.append(head + "; " + "; ".join(bits))
    return ". ".join(parts) + "." if parts else ""


def confidence_rows(v: dict, cov: dict, today: date, lender: bool = False, most: int = 5) -> list[list[str]]:
    """The data-confidence page (the owner, 7 Nov): each check the figures went through, what it found and what the deck does about it."""
    ch = v.get("checks") or {}
    sec = v.get("sections") or {}
    val = sec.get("valuation") or {}
    rows = []                      # coverage: the table of counts under the checks (coverage_rows)
    names = lambda xs, k=4: ", ".join(x["name"] for x in xs[:k]) + (f" and {len(xs) - k} more" if len(xs) > k else "")  # noqa: E731
    if (v.get("membership") or {}).get("placed"):
        # l55 (R55): each state by name, with what each means; only the members in the theme count, never one "confirmed" total
        rows.append(["Universe", membership_words(v, cov["total"]) + ".",
                     # e85 (the owner's review of the R84 Payments deck, P0: "only description-verified and industry-supported enter
                     # calculations", yet 6 list-supported companies were among its 16 core members with figures): the rule as the figures
                     # apply it, list-supported members (the theme's own list) counted as they are
                     EVIDENCE_RULE_SAID if evidence_tally(v, cov["total"])
                     else "Only companies in the theme count in a median or total."])
    sel = selection_said(cov)
    if sel:
        rows.append(["Selection", sel, "Every median is read as one of the larger companies of the theme."])
    par = parents_row(v)
    if par:
        rows.append(par)
    wordless = without_words(v)
    unshown = without_words(v, described=True)
    tally = evidence_tally(v, cov["total"])
    if ch.get("unchecked"):
        # v55 (R55, the live R54 Payments deck: "Adyen Nv-Unspon ADR" among the companies whose own words describe other work, none of its
        # words read): a company not checked yet is said so, with what is missing, apart from any whose words were read and describe other work
        rows.append(["Not checked yet", f"{_n(len(ch['unchecked']), 'company', 'companies')} the map names whose membership is not checked yet: "
                     + "; ".join(f"{clean_name(x['name'])} ({x['why']})" if x.get("why") else clean_name(x["name"]) for x in ch["unchecked"][:4])
                     + (f"; and {len(ch['unchecked']) - 4} more" if len(ch["unchecked"]) > 4 else "") + ".",
                     "Listed, not confirmed; left out of every median and total until its own words are read."])
    if ch.get("unverified"):
        rows.append(["Membership", f"{_n(len(ch['unverified']), 'company', 'companies')} with figures whose own words describe other work: {names(ch['unverified'])}."
                     + (f" {wordless_said(wordless, most)}" if wordless else "") + (f" {described_said(unshown, most)}" if unshown else ""),
                     "Listed as own words describing other work; left out of every median and total."])
    elif wordless or unshown or (tally and tally["industry_code_supported"] + tally["list_supported"]):
        # d53 (R53, LIVE8A-004: "Every company with figures has words of its own ... Nothing held back" beside AMD, Intel, KLA and more with "No
        # description in its own words yet"): the real count of companies with figures and no words of their own, never a claim of every one;
        # e54: and the count of every checked company kept on its official industry alone, the same one the universe line says
        kept = (tally["industry_code_supported"] + tally["list_supported"]) if tally else 0
        where = "official industry or the theme's own list" if tally and tally["list_supported"] else "official industry"
        state = "industry- or list-supported" if tally and tally["list_supported"] else "industry-supported"
        head = f"{kept:,} of the {tally['checked']:,} membership-checked are {state} (kept on their {where} only)." if kept else ""
        rows.append(["Membership", " ".join(x for x in (head, wordless_said(wordless, most) if wordless else "", described_said(unshown, most) if unshown else "") if x),
                     "Kept in the figures by their official industry; nothing in their own words was checked."])
    else:
        rows.append(["Membership", "Every company with figures has words of its own, or a checked quote, that show the theme's work.", "Nothing held back."])
    down = v.get("evidence_down") or []
    if down:                       # e85 (owner, R84 decks, P0): every fall from description-verified with its reason
        said_ = {"industry_code_supported": "industry-supported", "list_supported": "list-supported", "membership_unverified": "not checked",
                 "not_confirmed": "own words describe other work"}
        rows.append(["No longer description-verified", f"{_n(len(down), 'company', 'companies')} since the previous version: "
                     + "; ".join(f"{clean_name(x['name'])} (now {said_.get(x.get('to'), x.get('to'))}: {x['why']})" for x in down[:6])
                     + (f"; and {len(down) - 6} more" if len(down) > 6 else "") + ".",
                     "Each said with why: its words read from another source, no line a page may quote, or words that don't say the theme's work."])
    part = partial_map(v, cov)
    if part:
        rows.append(["Partial map", part, "Every claim about the map is of its checked companies; the rest are listed, not placed."])
    if v.get("duplicates"):        # d53: one company under two symbols, kept once
        ds = v["duplicates"]
        # deck99 (the deck96 audit: Brookfield Renewable Partners and Brookfield Renewable Corp, one issuer's two listings with figures of
        # their own): another listing of one issuer family said as that, never as the same latest year, revenue and net profit
        fam = [x for x in ds if x.get("by") == "family"]
        rows.append(["Same company twice", f"{_n(len(ds), 'company', 'companies')} listed under two symbols"
                     + ("" if len(fam) == len(ds) else " with the same latest year, revenue and net profit" if not fam else "") + ": "
                     # y57 (R57, the audit of the live R56 Consumer retail deck: "Leslie's, Inc. is Leslie's, Inc."): one name under two symbols said so
                     + "; ".join((f"{clean_name(x['name'])} ({x.get('symbol')}) is another listing of {clean_name(x['kept_name'])} ({x.get('kept')}), "
                                  "one issuer's name under two symbols, each with figures of its own" if x.get("by") == "family" else
                                  (f"{clean_name(x['name'])} under two symbols ({x.get('symbol')} and {x.get('kept')})"
                                   if clean_name(x["name"]) == clean_name(x["kept_name"]) else f"{clean_name(x['name'])} is {clean_name(x['kept_name'])}")
                                  + (" (the same latest year, revenue and net profit)" if fam else "")
                                  + (f" (its stored description is {clean_name(x['kept_name'])}'s)" if x.get("by") == "description" else "")
                                  # data100: one SEC registrant under two symbols (a company renamed, two classes of its stock)
                                  + (" (one registrant under two symbols on the SEC's list)" if x.get("by") == "registrant" else ""))
                                 for x in ds[:4]) + (f"; and {len(ds) - 4} more" if len(ds) > 4 else "") + ".",
                     "Kept once, under the symbol with a market value" + (" or the company its description names" if any(x.get("by") == "description" for x in ds) else "")
                     + (" (another listing of one issuer: under the listing with the larger latest revenue)" if fam else "")
                     + (" (one registrant: under the symbol the SEC lists first for it)" if any(x.get("by") == "registrant" for x in ds) else "")
                     + ", before any median, total or list."])
    if v.get("adjacent") or v.get("population_change"):          # d53: adjacent participants apart from the theme's core members; r68e: who moved
        rows.append(adjacent_row(v))
    if v.get("developers"):        # d53: companies spending ahead of their revenue, apart from the margin medians
        rows.append(["Spending ahead of revenue", f"{_n(v['developers'], 'company', 'companies')} whose costs are over twice their revenue (EBITDA margin below −100%), "
                     "pre-revenue or early-stage.", "Their margins are shown on their rows, verified, and left out of every margin median and range."])
    if v.get("distress"):          # y57 (R57, TEL-5): companies in distress, each with its reason
        ds_ = v["distress"]
        rows.append(["In distress", f"{_n(len(ds_), 'company', 'companies')} in distress: " + "; ".join(f"{clean_name(x['name'])} ({x['why']})" for x in ds_[:4])
                     + (f"; and {len(ds_) - 4} more" if len(ds_) > 4 else "") + ".",
                     "Margins and returns shown on their rows, marked (in distress), and left out of every median and range."])
    if ch.get("verified"):         # R44: an unusual figure its own filed figures give: kept, and said so with the count
        rows.append(verified_row(ch["verified"]))
    if ch.get("one_off"):
        above = all(x.get("net") is not None and x.get("ebitda") is not None and x["net"] > x["ebitda"] for x in ch["one_off"])
        oo = ", ".join(f"{x['name']} ({_pc(x['net'])} net, {_pc(x['ebitda']).replace('.0%', '%')} EBITDA)" if x.get("ebitda") is not None and x.get("net") is not None
                       and x["net"] > x["ebitda"] else f"{x['name']} ({_pc(x['net'])} net: {x.get('why') or 'not reconciled'})" for x in ch["one_off"][:4]) \
            + (f" and {len(ch['one_off']) - 4} more" if len(ch["one_off"]) > 4 else "")
        with_, without = ch.get("net_with"), ch.get("net_without")
        moved = with_ is not None and without is not None and _pc(with_) != _pc(without)      # said only when leaving them out changes it (R18)
        rows.append(["Net above EBITDA margin" if above else "Net margin not reconciled",
                     # R46: why the stored lines don't explain it, counted by reason, never "no stored figure" where a line is stored
                     (f"Net margin above the EBITDA margin at {_n(len(ch['one_off']), 'company', 'companies')}, that the year's stored lines don't cover: {oo}."
                      if above else f"{_n(len(ch['one_off']), 'net margin')} unusual and not reconciled with the company's own filed figures: {oo}.")
                     + (f" {gap_reasons(ch['one_off'])[:1].upper()}{gap_reasons(ch['one_off'])[1:]}." if gap_reasons(ch["one_off"]) else "")
                     + f" Each one's lines: ⟦{SOURCES_TITLE}⟧.",
                     # m2: the flag has no day, so it is here and not among the dated updates; no cause is named (ANOMALY_WHY, R27)
                     "Marked † and left out of net-margin medians" + (f": the median net margin is {_pc(without)} without them, {_pc(with_)} with them" if moved else "")
                     + f"; {ANOMALY_WHY}."])
    if ch.get("held"):             # R30: a figure that failed a check: named with the check and its state (R44), never a cause
        hd = ch["held"]
        said = "; ".join(f"{x['name']}, {HELD_WORDS.get(x['key'], x['key'])} {_pc(x['value']) if x['key'] != 'pb' else str(x['value']) + 'x'} "
                         f"({STATE_WORDS.get(x.get('state'), 'invalid')}: {', '.join(x['checks'])})" for x in hd[:4]) + (f"; and {len(hd) - 4} more" if len(hd) > 4 else "")
        # R48: each one's source record and statement lines on the appendix's source page, as every other checked figure's
        rows.append(["Figure checks", f"{_n(len(hd), 'figure')} failed a check: {said}. " + ("Its" if len(hd) == 1 else "Each one's") + f" source and lines: ⟦{SOURCES_TITLE}⟧.",
                     f"Shown as –; left out of every median and ranking ({ANOMALY_WHY})."])
    for x in cohort_words(ch.get("cohort")):          # q1: a layer's count in its calculations fell against the run before
        rows.append(["Since the run before", x, "The layer's figures are of the companies in its calculations now; each one that left is named with "
                     "its reason."])
    if ch.get("series"):
        rows.append(["Broken series", f"{_n(len(ch['series']), 'company', 'companies')} whose years don't make one series (a merger, demerger or new listing): {names(ch['series'])}.",
                     "Growth figures not worked out for them; left out of growth totals."])
    q = sec.get("quarter") or {}
    if q.get("quarter"):
        late = [x for x in q.get("earlier") or [] if x.get("filed_unread")]
        fis = f" ({q['fiscal']:,} on their latest fiscal quarter, ending within two months of it)" if q.get("fiscal") else ""          # y57
        if q.get("earlier"):
            rows.append(["One quarter", f"The quarter's median is of {_n(len(q.get('companies') or []), 'company', 'companies')} reporting {q['quarter']}{fis}; "
                         f"{len(q['earlier'])} still on an earlier quarter" + (f", {len(late)} with newer results filed: {names(late)}" if late else "") + ".",
                         "Earlier quarters listed apart, not in the median."])
        else:
            rows.append(["One quarter", f"Every company's latest quarter is {q['quarter']}{fis}.", "One quarter in the median."])
    biz = v.get("business") or {}
    held = biz.get("held") or []
    if held:
        rows.append(["Operating figures", f"{_n(len(held), 'figure')} held for checking: " + "; ".join(f"{x['name']} ({x['why']})" for x in held[:3]) + ".",
                     "The compared figure and its change are not shown; after a move too large to take as filed, neither comparison is."])
    filed = {r["symbol"]: r["name"] for g in (biz.get("layers") or []) + (biz.get("subs") or []) for r in g.get("rows") or []}
    if 0 < len(filed) < MIN_BASE:
        rows.append(["Operating figures filed", f"{_n(len(filed), 'company', 'companies')} filed operating figures between results: {', '.join(filed.values())}.",
                     "Too few to set side by side: no page of their own."])
    old = [r for g in (biz.get("layers") or []) for r in g.get("rows") or [] if biz_stale(r, today)]
    if old:
        rows.append(["Old operating figures", f"{_n(len(old), 'figure')} for a period that ended months ago: " + ", ".join(f"{r['name']} ({_period(r.get('period'), r.get('span') or 'month')})" for r in old[:4]) + ".",
                     "Marked (old) in red."])
    fxs = ch.get("currency") or []
    if fxs:                        # R22: every money figure in one currency, the rates said
        done = [x for x in fxs if x.get("rate")]
        none = [x for x in fxs if not x.get("rate")]
        home = "US dollars" if v.get("region") == "US" else "rupees"
        said = "; ".join(f"{x['name']} reports in {x['currency']}, converted at {fx_words(x['currency'], x['rate'], v.get('region'))}"
                         + (f" (rate of {_day(x['at'])})" if x.get("at") else "") for x in done[:4]) + (f"; and {len(done) - 4} more" if len(done) > 4 else "")
        rows.append(["Currency", (said + "." if done else "") + (f" No rate for {names5(none)}: their revenue and other money figures are left out." if none else ""),
                     f"Every money figure in {home}; the app keeps today's rate, not each period's, so a year's figures use it too. Margins, growth and returns "
                     "don't depend on the currency."])
    if mostly_whole(ch.get("whole_points"), ch.get("with_ebitda")):          # LIVE7A-009: most of them, not only every one
        filed = ("EBITDA margins are filed in whole points." if ch.get("whole_points") == ch.get("with_ebitda") else
                 f"{ch.get('whole_points')} of the {ch.get('with_ebitda')} EBITDA margins are filed in whole points.")
        rows.append(["Precision", filed, "Printed as filed; medians and gaps built on them are printed in whole points; a gap of a point or less "
                     "between medians is not called a difference."])
    n = ch.get("n") or {}
    keys = (("ebitda", "EBITDA margin"), ("net", "net margin"), ("roce", "ROCE")) + ((("roe", "ROE"),) if ch.get("lenders") else ())
    counts = ", ".join(f"{label} {n[k]}" for k, label in keys if n.get(k))
    rows.append(["Bases and counts", ("P/E is on the last four quarters, P/B on the latest book value, margins and returns on the latest full year." if lender else
                                      "P/E is on the last four quarters, EV/EBITDA and margins on the latest full year.")
                 + (f" Medians are of: {counts} companies." if counts else "") + (f" {_n(val['losses'], 'loss-maker')} with no P/E." if val.get("losses") else "")
                 + (f" {val['no_pe_profit']:,} with a profit in the latest year and no P/E stored." if val.get("no_pe_profit") else ""),
                 "Each slide says its period and count."])
    return rows


def cohort_words(drops) -> list[str]:
    """Each layer whose count in its calculations fell against the run before (theme_data.cohort_drops, q1), in one sentence: the two counts,
    the run's day, and every company that left with its reason."""
    out = []
    for x in drops or []:
        if not isinstance(x, dict) or not x.get("layer"):
            continue
        left = x.get("left") or []
        named = "; ".join(f"{clean_name(str(c.get('name') or c.get('symbol')))} ({c.get('why') or 'reason not kept'})" for c in left[:8])
        more = f"; and {len(left) - 8} more" if len(left) > 8 else ""
        on = f" at the run of {_day(x['on'])}" if x.get("on") else " at the run before"
        out.append(f"{x['layer']}: {x['from']} in its calculations{on}, {x['to']} now" + (f"; left: {named}{more}." if left else "."))
    return out


HELD_WORDS = {"net": "net margin", "ebitda": "EBITDA margin", "roe": "return on equity", "pb": "price to book", "roce": "ROCE"}
STATE_WORDS = {"verified_extreme": "verified", "unverified_extreme": "not reconciled", "invalid": "invalid"}      # R44: theme_data's states
COVERAGE_HEAD = ["Coverage", "Covered", "Of what"]
COVERAGE_KINDS = ("Companies, by count", "Market value", "Each figure", "Each layer", "Partly read", "Not in the sources", "In informative layers",
                  "Screened out: another business", "From other industries", "Screening", "Coverage flag", "Moved by what its layer is",
                  "Since the previous version", "Membership checked")
# R31 (the owner's review of the live R30 Insurance and Real estate decks): the model-specific figures the app's sources don't hold, and why,
# by business-model family (theme_check.MODELS); said once, on the coverage table (an insurer's, when the sector table doesn't say it)
NOT_IN_SOURCES = {
    "development": ("Property developers", "pre-sales (bookings), collections and land bank aren't elements of the annual or quarterly results "
                                           "formats the app reads"),
    "property": ("Property and leasing", "occupancy, leased area and rent per square foot aren't elements of the annual or quarterly results "
                                         "formats the app reads"),
    "insurer": ("Insurers", "VNB, APE and embedded value aren't elements of the insurance results formats"),
}
INSURER_FAMILIES = ("underwriting", "life_insurance", "general_insurance", "reinsurance")
# R31: the figures whose reads the coverage table counts as partial: (label, the company row's key)
PARTIAL_FIGURES = (("EBITDA margin", "ebitda"), ("net margin", "net"), ("revenue growth", "sales_1y"), ("latest quarter", "quarter"))


def _partial(row: dict) -> bool:
    """Whether a company's stored years were read only in part (R31): a year with no revenue, a non-lender's year with no margin, a gap
    between years, or a part year as its latest."""
    from .intel.theme_data import _next_year
    ys = [y for y in row.get("years") or [] if isinstance(y, dict)]
    if not ys:
        return False
    if any(y.get("sales") is None or (not row.get("bank") and y.get("opm") is None) for y in ys):
        return True
    if any(not _next_year(str(a.get("year")), str(b.get("year"))) for a, b in zip(ys, ys[1:])):
        return True
    return bool(re.search(r"\s\d+m$", str(row.get("year") or "")))


def partial_line(v: dict) -> str:
    """Each figure read for N of M confirmed companies with figures, and K of the missing whose stored years were read only in part (R31:
    a figure missing because the reading was partial is said so); "" when no figure is missing for that reason."""
    cos = {c.get("symbol"): c for b in v.get("layers") or [] for c in b.get("companies") or []
           if c.get("status") != "unverified" and (c.get("revenue") is not None or c.get("profit") is not None)}
    m = len(cos)
    out = []
    for label, k in PARTIAL_FIGURES:
        have = sum(1 for c in cos.values() if c.get(k) is not None)
        part = sum(1 for c in cos.values() if c.get(k) is None and _partial(c))
        if part:
            out.append(f"{label} read for {have:,} of {m:,}; {part:,} partial")
    return " · ".join(out)


def not_in_sources(v: dict) -> str:
    """The model-specific figures the app's sources don't hold for the deck's business models, and why (R31), once each; an insurer's only when
    no sector table says it already."""
    # e78 (the owner's review of the live R76 Fertilizers deck, P1: "Property developers: pre-sales (bookings), collections and land bank" on its
    # coverage page, of a layer of three realty companies none of which has figures): a way of earning's own terminology only for a layer with
    # membership evidence, a company of it with figures (layer_profiles.with_figures); never of a layer listed with none
    from .intel.layer_profiles import with_figures
    fams = {(b.get("model") or {}).get("family") for b in v.get("layers") or [] if isinstance(b.get("model"), dict)
            and any(with_figures(c) for c in b.get("companies") or [])}
    fams |= {"insurer" for b in v.get("layers") or [] for c in b.get("companies") or [] if c.get("profile") == "insurer" and with_figures(c)}
    fams |= {"insurer" for f_ in fams & set(INSURER_FAMILIES)}
    said = ((v.get("sections") or {}).get("sector") or {}).get("families") or {}
    out = []
    for k, (who, why) in NOT_IN_SOURCES.items():
        if k in fams and not (k == "insurer" and (said.get("insurer") or {}).get("not_filed")):
            out.append(f"{who}: {why}" + (ffo_words(v) if k == "property" else ""))
    return "; ".join(out) + "." if out else ""


def ffo_words(v: dict) -> str:
    """r67e (the owner's review of the live R65 REITs deck, P1: "no FFO/AFFO"): for a US theme, how many of the property owners with figures
    have their funds from operations worked out (NAREIT: net income + real-estate depreciation and amortisation − gains on property sales,
    from their filed lines, the latest fiscal year, as the notes page defines it; P/FFO on it), and for the rest that it is not available and
    why: the filed gains on property sales are not among the lines stored for them. "" with no property owner, or outside the US (FFO is
    worked out from the SEC's company facts only)."""
    if str(v.get("region") or "") != "US":
        return ""
    st = ffo_states(v)
    if not st["available"] and not st["missing"]:
        return ""
    have, m = len(st["available"]), len(st["available"]) + len(st["missing"])
    why = "the filed gains on property sales, which NAREIT FFO deducts, are not among the lines stored for them"
    # r68e (R68, the owner's review of the live R66 REITs deck, P1 "REIT metric completeness": FFO/AFFO available, missing or not
    # applicable for each REIT): each company of the theme said by its state, by name
    named = lambda xs: ", ".join(xs[:FFO_NAMED]) + (f" and {len(xs) - FFO_NAMED} more" if len(xs) > FFO_NAMED else "")      # noqa: E731
    parts = []
    if have:
        parts.append(f"worked out for {have:,} of the {m:,} property owners with figures" + (" (AFFO too for " + f"{st['affo']:,})" if st["affo"] else "")
                     + f": {named(st['available'])}")
    if st["missing"]:
        parts.append(f"missing in the stored data for {len(st['missing']):,}" + ("" if have else f" of the {m:,} property owners with figures")
                     + f" ({why}): {named(st['missing'])}")
    if st["na"]:
        parts.append(f"not applicable to the {len(st['na']):,} mortgage REITs and other lenders with figures, which earn on loans, not on property "
                     f"they own: {named(st['na'])}")
    # e81 (P0 "reported Nareit FFO first"): the companies whose own annual report states their FFO are on it, named, and each layer's
    # medians are of one basis (theme_data.layer_block "ffo_basis"), never a reported and a derived FFO ranked together
    rep = sorted({clean_name(c.get("name") or c.get("symbol") or "") for b in v.get("layers") or [] for c in b.get("companies") or []
                  if c.get("ffo_basis") == "reported" and (c.get("p_ffo") is not None or c.get("ffo_share") is not None)})
    if rep:
        parts.insert(0, f"FFO as the company reports it (Nareit's definition, from its annual report) for {len(rep):,}: {named(rep)}, marked "
                        "(reported), each layer's medians of one basis only")
    # e78 (P1): said as derived FFO, an approximation of Nareit FFO, with what it leaves out (metric_registry.FFO_LEAVES_OUT)
    # e82 (LIVE18A-007): each figure marked with its basis, (reported) or (derived)
    return (f"; FFO and P/FFO by company, each marked (reported) or (derived), derived FFO "
            f"({FFO_LEAVES_OUT.replace('an approximation of Nareit FFO: ', 'an approximation of Nareit FFO, ', 1)}): "
            + "; ".join(parts))


from .intel.metric_registry import FFO_LEAVES_OUT     # noqa: E402 (e78: what derived FFO leaves out of Nareit's, said once)
FFO_NAMED = 12                  # r68e: the companies named for each FFO state (the rest counted)


def ffo_states(v: dict) -> dict:
    """r68e: the theme's companies with figures by their FFO state: "available" (FFO / revenue or P/FFO worked out), "missing" (a property
    owner whose stored lines don't give it), "na" (a lender of the theme, a mortgage REIT: FFO is a property owner's measure), each a list of
    names; "affo": how many have AFFO too."""
    out = {"available": [], "missing": [], "na": [], "affo": 0}
    seen = set()
    for b in v.get("layers") or []:
        fam = (b.get("model") or {}).get("family")
        for c in b.get("companies") or []:
            if c.get("symbol") in seen or c.get("status") == "unverified" or (c.get("revenue") is None and c.get("profit") is None):
                continue
            seen.add(c.get("symbol"))
            name = clean_name(c.get("name") or c.get("symbol") or "")
            has = c.get("ffo_share") is not None or c.get("p_ffo") is not None
            if set(c.get("not_applicable") or ()) & set(FFO_KEYS):
                out["na"].append(name)          # e78: FFO taken off its row as not applicable (metric_registry.withhold_inapplicable)
            elif fam == "property" or has:
                # e84 (LIVE20A-003: Omega Healthcare Investors "FFO not applicable" here while its row, the app's and the public page carried
                # "$899M (reported)" and 15.5x): a row that keeps its FFO (its own way of earning is property's) is said with it, whatever
                # its layer's family
                ok = c.get("ffo_share") is not None or c.get("p_ffo") is not None
                out["available" if ok else "missing"].append(name)
                out["affo"] += 1 if ok and c.get("affo_share") is not None else 0
            elif fam == "lending" and re.search(r"real estate investment trust|\breits?\b|mortgage", f"{b.get('layer') or ''} "
                                                f"{c.get('official_industry') or c.get('map_industry') or ''}", re.I):
                out["na"].append(name)
    return out


def coverage_table(v: dict, cov: dict, today: date | None = None) -> list[list[str]]:
    """R30 (the owner's review: "97% of market value" read as companies): coverage in one compact table on the data-confidence page, each
    kind on its own row: (a) companies by count, (b) market value (a share of value, never of companies), (c) each figure's count, (d) each
    layer's companies with figures against those it lists."""
    total, n = cov.get("total") or 0, v.get("members_with_figures") if v.get("members_with_figures") is not None else cov.get("n") or 0
    pop = population(v)
    # e54 (R54, the owner's review of the live R53 Medical devices deck: "76 with figures" beside "Each layer" rows that add up to 100, the
    # adjacent participants among them): each count says which population it is of
    prog = progress_row(v, cov)
    # l55 (R55): the companies with figures by evidence state, never "confirmed" as one total
    fsplit = figures_split(v, n)
    rows = [screening_row(v, cov)] + [[COVERAGE_KINDS[0], f"{n:,} of {total:,}",
                                    "companies with figures, of every company the deck lists" + (f": {fsplit}" if fsplit else ", members in the theme")
                                    + (f"; the theme's core members only, {_n(pop['adjacent'], 'adjacent participant', 'adjacent participants').replace('1 adjacent participant', 'the 1 adjacent participant') if pop['adjacent'] == 1 else 'the ' + format(pop['adjacent'], ',') + ' adjacent participants'} with figures apart" if pop["adjacent"] else "")]]
    if cov.get("share") is not None:
        rows.append([COVERAGE_KINDS[1], f"{cov['share']}%", f"of {cov['of_what']}, held by the companies with figures (a share of value, not of companies)"])
    if prog:                       # e54: how many of the theme's companies have had their membership checked, and after each version
        rows.append(prog)
    each = next((r[2] for r in coverage_rows(v, cov) if r[0] == "In each median and total"), "")
    if each:
        rows.append([COVERAGE_KINDS[2], "", each])
    lay = []
    for b in v.get("layers") or []:
        cos = [c for c in b.get("companies") or [] if c.get("status") != "unverified"]
        if cos:
            lay.append(f"{b.get('layer')} {sum(1 for c in cos if c.get('revenue') is not None or c.get('profit') is not None)} of {len(cos)}")
    if lay:
        # e54: the layers' companies with figures are core members and adjacent participants together: said, with how they add up
        both = (f"{pop['core']:,} core members + {pop['adjacent']:,} adjacent participants = {pop['core'] + pop['adjacent']:,} with figures"
                + (f" (adjacent layers: {', '.join(pop['adjacent_layers'])})" if pop["adjacent_layers"] else "") + "; ") if pop["adjacent"] else ""
        rows.append([COVERAGE_KINDS[3], "", both + "companies with figures: " + " · ".join(lay)])
    part = partial_line(v)
    if part:                       # R31: a figure missing because its years or quarters were read only in part
        rows.append([COVERAGE_KINDS[4], "", part])
    gone = not_in_sources(v)
    if gone:                       # R31: model-specific figures the sources don't hold, and why
        rows.append([COVERAGE_KINDS[5], "", gone])
    c = v.get("coverage") or {}
    # R44: the map's one count (theme_routes.map_coverage), as the dive says it; a view kept before it, from its members (rest_count)
    rest = (c["other"], c["placed"], c.get("other_name") or "", c.get("unread") or 0) if c.get("other") and c.get("placed") else rest_count(v)
    if rest:                       # R44: how many of the companies placed are in a layer the map names, said once; then "Other" (R40, d1)
        inf = rest[1] - rest[0]
        drift = other_drift(v, rest[2])
        rows.append([COVERAGE_KINDS[6], f"{inf:,} of {rest[1]:,} ({informative_share(inf, rest[1])}%)", rest_words(rest, v) + (f"; {drift}" if drift else "")])
    elif c.get("placed"):          # R44: no "Other" group: every company placed is in a layer the map names
        mix = informative_mix(v, c["placed"])
        rows.append([COVERAGE_KINDS[6], f"{c['placed']:,} of {c['placed']:,} (100%)", "every company in a layer the map names"
                     + (f" (by membership evidence: {mix})" if mix else "")])
    from .intel.theme_changes import control_line
    flagged = control_line(c)
    if flagged:                    # cl48 (R47): under 60% in informative layers, or 8 points or more fewer than the previous live placement
        rows.append([COVERAGE_KINDS[10], f"{c.get('share')}%", flagged])
    off = off_industry_line(v)
    if off:                        # R40: companies of the theme's industries in another business, left out of the theme
        # tx2 (R46, the outside review of the live R45 Consumer retail and Semiconductors decks): said plainly to be screened-out candidates
        rows.append([COVERAGE_KINDS[7], str(screened_out(v)), f"{SCREENED_SAID} {off}"])
    n_other, other = other_industry_line(v)
    if other:                      # c1 (R44): companies the map names from other industries, why each is in the theme, apart from its figures
        rows.append([COVERAGE_KINDS[8], str(n_other), other])
    n_moved, moved = refit_line(v)
    if moved:                      # gl50 (R50): companies moved because their words and industry fit neither what their layer is
        rows.append([COVERAGE_KINDS[11], str(n_moved), moved])
    cohort = cohort_row(v, today)
    if cohort:                     # rv51 (R51): the companies added, removed or moved into "Other" since the previous version, with why
        rows.append(cohort)
    return rows


def tally_history(v: dict, t: dict) -> list[list]:
    """h56 (R56, the owner's review of the live R55 Payments deck: "19 of 20 (95%)" beside "Checked share after each stored version: 100% →
    100%"): the membership check's history as the deck says it: only the points kept with the evidence tally's counts (theme_data.tally_points:
    [day, checked, total, description-verified]; a point kept before them has no canonical count and is left out, never guessed), the last one
    this read's, its counts the tally the deck states (`t`), so the history always ends on the deck's own figure."""
    from .intel.theme_data import tally_point, tally_points
    hist = tally_points((v.get("membership_check") or {}).get("history"))
    if not hist:
        return []
    return hist[:-1] + [tally_point(hist[-1][0], t)]


def history_words(hist: list[list], k: int) -> str:
    """h56: "40% (07 Nov 2026) → 47% (14 Nov 2026)": the share each point gives (k: 1 checked, 3 description-verified), the last six; "" with
    fewer than two points."""
    return " → ".join(f"{_pct_of(p[k], p[2])} ({_day(p[0])})" for p in hist[-6:]) if len(hist) >= 2 else ""


def progress_row(v: dict, cov: dict) -> list[str] | None:
    """e54 (R54, the owner's review of the live R53 decks: Biotech "564 still not checked", Software 488, after several checks): how many of
    the theme's companies have had their membership checked, now and after each earlier stored read of the theme (the membership check
    moves on through those not checked yet, theme_data.membership_step a stored read), and by what their place rests on. None for a view
    made before the states were kept. h56 (R56): its history is the tally's own (tally_history), ending on the count this row states."""
    t = evidence_tally(v, cov.get("total") or 0)
    if not t or not t["total"]:
        return None
    hist = tally_history(v, t)
    over, over_dv = history_words(hist, 1), history_words(hist, 3)
    from .intel.theme_data import membership_step
    # l55 (R55, the owner's review: membership checks must never read as financial coverage growing): the check reads no figure, said
    # beside the count with figures, which it leaves as it is
    n_fig = coverage(v)["n"] if v.get("members") is not None else None
    # h56: the companies the check hasn't reached yet move on by membership_step a stored read; one it reached that is still not checked
    # (a check that gave no answer, no words of its own) is checked again once its own words are read
    reached = len(set(v.get("evidence") or {}) | set((v.get("membership_check") or {}).get("outside") or {}))
    ahead = min(t["membership_unverified"], max(0, t["total"] - reached))
    nxt = (f"the next {min(ahead, membership_step(t['total'])):,} by market value checked each time the theme's figures are stored" if ahead
           else "each checked again once its own words are read")
    # h56 (R56, the owner's review of the live R55 decks: Biotech checked 219 of 820, FMCG all 209 but 98 description-verified and 111 on
    # industry labels: "a larger checked count is not stronger direct verification"): the row leads with the description-verified share
    lead = verified_lead(t)
    text = (f"{lead[:1].upper()}{lead[1:]}" + (f"; description-verified share after each stored version: {over_dv}" if over_dv else "")
            + f". By state: {evidence_words(t)}"
            + (f", {t['membership_unverified']:,} not checked; {nxt}" if t["membership_unverified"] else f", 0 {UNCHECKED_WORD}; every company checked")
            + (f". Checked share after each stored version: {over}" if over else "")
            + (f". The membership check reads no figures: companies with figures {n_fig:,}, a separate count" if n_fig is not None else "") + ".")
    # v55 (R55, the owner: "keep increasing checked membership without implying financial coverage grew"): what the check adds is
    # membership only; the companies with figures are said apart, as their own count (when the line above couldn't say it)
    figs = v.get("figures") or {}
    if n_fig is None and (t["beyond"] or over) and (figs.get("of") or cov.get("n") is not None):
        if figs.get("of") and figs.get("shown"):
            text += (f" Membership checks only: figures are worked out for {figs['shown']:,} of the {figs['of']:,} companies "
                     f"({cov.get('n') or 0:,} with figures), a count of its own that the checks don't change.")
        else:
            text += f" Membership checks only: {cov.get('n') or 0:,} companies with figures, a count of its own that the checks don't change."
    return [COVERAGE_KINDS[13], f"{t['checked']:,} of {t['total']:,} ({_pct_of(t['checked'], t['total'])})", text]


# rv51 (R51): why a theme's figures were stored again (theme_changes.cause_of), as the cohort row says it
CHANGE_CAUSE = {"rules": "a re-check under new placement rules", "map": "a new AI map", "refresh": "a Refresh",
                "figures": "the companies' own figures moving"}
COHORT_SHOWN = 6


MOVE_REASON_CHARS = 160            # r67e (P2-2): a move's reason in the cohort row, cut at a whole word


def move_reason(why: str) -> str:
    """r67e (the owner's review of the live R65 decks, P2: "long classification explanations densely typeset: shorten"): a move's reason as the
    cohort row prints it, at most MOVE_REASON_CHARS characters, ending on a whole word, never a joining word, a quote it opened closed."""
    from .intel.theme_changes import clip_words
    return clip_words(" ".join(str(why or "").split()), MOVE_REASON_CHARS)


def removed_said(x: dict) -> str:
    """c54 (R53 review, the live Metals deck: "“Aluminium” removed (14 companies)" and nothing more): a layer the version before had that is
    gone, with where its companies went and, when the placement said it, why it was not kept."""
    went = x.get("went") if isinstance(x.get("went"), dict) else {}
    where = ", ".join(f"{n} to “{k}”" if k else f"{n} out of the theme" for k, n in list(went.items())[:4])
    why = x.get("why") or ""
    if not why and went.get(""):
        # r581 (the live R58 Cybersecurity deck: "“Identity access and broad enterprise software (larger)” removed (6 companies: 5 out of the
        # theme, ...)" and no reason, a layer vanishing unsaid): a layer emptied by its companies leaving the theme says so, each one's reason
        # being among those removed
        why = f"its companies out of the theme each removed with its own reason, {went['']} of its {_n(x.get('n', 0), 'company', 'companies')}"
    return f"“{x['from'][0]}” removed ({_n(x.get('n', 0), 'company', 'companies')}" + (f": {where}" if where else "") + ")" + (f", {why}" if why else "")


def cohort_row(v: dict, today: date | None = None) -> list[str] | None:
    """rv51 (R51, the outside review of the live Release 49 decks, P2: a cross-version cohort diff in every deck): the companies with figures
    added, removed or moved into “Other” since the theme's previous stored version, from its change log's latest entry (theme_changes, the
    deck's `changes`), each list with its reason: the cause the theme's figures were stored again and, for one removed, the read's own reason.
    None when the deck carries no log (a view made without it); a log with no entry yet says there is no earlier version to compare."""
    ch = v.get("changes")
    if not isinstance(ch, dict):
        return None
    if not ch.get("entries"):
        # gl52 (R52, the rotating review of Release 51: Cement and Hospitals, each with a deck the day before, said "No earlier stored
        # version"): a log keeps an entry only when something changed; its first version's day (`since`) says one was stored
        if ch.get("since"):
            return [COVERAGE_KINDS[12], "0", f"Against the versions stored since {_day(ch['since'])}: no company with figures added, removed or "
                                              "moved into “Other”."]
        return [COVERAGE_KINDS[12], "–", "No earlier stored version of this theme's figures to compare with."]
    e = ch["entries"][0]
    other = (v.get("coverage") or {}).get("other_name") or ""
    names = lambda xs: ", ".join(clean_name(x.get("name") or x.get("symbol") or "") for x in xs[:COHORT_SHOWN]) + (     # noqa: E731
        f" and {len(xs) - COHORT_SHOWN} more" if len(xs) > COHORT_SHOWN else "")
    why = CHANGE_CAUSE.get(e.get("cause"), "the theme's figures stored again")
    added, removed = list(e.get("added") or []), list(e.get("removed") or [])
    into = [x for x in e.get("moved") or [] if other and x.get("to") == other]
    counts = e.get("counts") or {}
    n_add, n_rem = counts.get("added", len(added)), counts.get("removed", len(removed))
    parts = []
    if n_add:
        # d53 (R53, the owner's review of the live R52 Consumer retail deck: "added 6" with no reason, a propane distributor among them): each
        # addition with why it is in the theme, as the log keeps it
        bywhy_a: dict[str, list] = {}
        for x in added:
            bywhy_a.setdefault(x.get("why") or "", []).append(x)
        parts.append(f"added {n_add}: " + "; ".join(f"{names(xs)}" + (f" ({w})" if w else "") for w, xs in bywhy_a.items()))
    # t56 (R55 review: Adyen's ADR "removed ... (no longer in the theme's map)", neither a listing nor a business reason said): a company
    # removed for a listing reason under a heading of its own, apart from the business-membership decisions
    listed = [x for x in removed if str(x.get("why") or "").startswith("listing: ")]
    if listed:
        parts.append(f"removed for a listing reason {len(listed)}: " + "; ".join(
            f"{clean_name(x.get('name') or x.get('symbol') or '')} ({str(x['why'])[len('listing: '):]})" for x in listed[:COHORT_SHOWN]))
    removed = [x for x in removed if x not in listed]
    n_rem = max(0, n_rem - len(listed))
    if n_rem:
        bywhy: dict[str, list] = {}
        for x in removed:
            bywhy.setdefault(x.get("why") or "not stated", []).append(x)
        parts.append(f"removed {n_rem}: " + "; ".join(f"{names(xs)} ({w})" for w, xs in bywhy.items()))
    n_rem += len(listed)
    if into:
        # r67e (the owner's review of the live R65 decks, P0-3: every move between an informative layer and "Other" with an auditable reason):
        # each move into "Other" with the company's own reason, as the log keeps it
        parts.append(f"moved into “{other}” {len(into)}{into_effect(v, into)}: " + ", ".join(f"{clean_name(x.get('name') or x.get('symbol') or '')} (from “{x.get('from')}”"
                                                                        + (f": {move_reason(x['why'])}" if x.get("why") else "") + ")"
                                                                        for x in into[:COHORT_SHOWN]) + (f" and {len(into) - COHORT_SHOWN} more" if len(into) > COHORT_SHOWN else ""))
    # d53 (R53, our deck reviewer: moves between layers and new or lost layers were never logged, Retail's 11 companies out of "Other" and
    # Utilities' 44 re-grouped): every move between two of the map's layers, and every layer renamed, split, merged, added or removed
    between = [x for x in e.get("moved") or [] if not (other and x.get("to") == other)]
    if between:
        parts.append(f"moved between layers {len(between)}: " + ", ".join(f"{clean_name(x.get('name') or x.get('symbol') or '')} (from “{x.get('from')}” to “{x.get('to')}”"
                                                                          + (f": {move_reason(x['why'])}" if x.get("why") else "") + ")"
                                                                          for x in between[:COHORT_SHOWN]) + (f" and {len(between) - COHORT_SHOWN} more" if len(between) > COHORT_SHOWN else ""))
    lay = [x for x in e.get("layers") or [] if isinstance(x, dict) and x.get("kind")]
    if lay:
        # r64e (the live R63 decks: Fertilizers' "“Urea and nitrogen producers” renamed “Urea producers and mixed chemicals makers”" and
        # US Steel and metals' four renames printed with no reason): a rename says why, the placement's own reason when it gave one (a name
        # none of the layer's companies' words say), else whose name it is: the AI's, for the companies the layer holds
        half_ = lambda n: re.sub(r" \((?:larger|smaller)\)$", "", str(n or ""))      # noqa: E731
        ren_why = {(half_(r.get("layer")), half_(r.get("renamed"))): str(r.get("why") or "")
                   for r in ((v.get("placements") or {}).get("contract") or {}).get("layers") or []
                   if isinstance(r, dict) and r.get("renamed") and r.get("why")}

        def renamed_said(x: dict) -> str:
            a, b = x["from"][0], x["to"][0]
            why = ren_why.get((half_(a), half_(b))) or next((w for (_, to), w in ren_why.items() if to == half_(b)), "") \
                or (f"the AI's name for the companies it holds, {x['n']:,} of them in it before" if x.get("n") else
                    "the AI's name for the companies it holds")
            return f"“{a}” renamed “{b}” ({why})"
        said = {"renamed": renamed_said, "split": lambda x: f"“{x['from'][0]}” split into " + ", ".join(f"“{t}”" for t in x["to"]),
                "merged": lambda x: ", ".join(f"“{f}”" for f in x["from"]) + f" merged into “{x['to'][0]}”",
                "removed": removed_said, "added": lambda x: (f"“{x['to'][0]}” back ({_n(x.get('n', 0), 'company', 'companies')}), {x['back']}" if x.get("back") else
                                   f"“{x['to'][0]}” added ({_n(x.get('n', 0), 'company', 'companies')})")}
        parts.append(f"layers changed {len(lay)}: " + "; ".join(said[x["kind"]](x) for x in lay[:COHORT_SHOWN] if x["kind"] in said)
                     + (f"; and {len(lay) - COHORT_SHOWN} more" if len(lay) > COHORT_SHOWN else ""))
    # e81 (the owner's review of the R79 Payments deck, P0): each company that crossed into or out of the core members with figures, named
    pcs = population_said({k: x for k, x in (v.get("population_change") or {}).items() if k in ("core", "core_in", "core_out")}) \
        if isinstance(v.get("population_change"), dict) else ""
    if pcs:
        parts.append(pcs[0].lower() + pcs[1:].rstrip("."))
    day = _day(e.get("d")) if e.get("d") else "its last change"
    # y57 (R57, the audit of the live R56 decks, DEF-7, IT-7: a log "On 14 Nov 2026" in a deck of 15 Nov, read as this version's activity): a
    # log carried from an earlier version is said to be, with no change since
    try:
        carried = bool(today and e.get("d") and date.fromisoformat(str(e["d"])[:10]) < (today.date() if isinstance(today, datetime) else today))
    except ValueError:
        carried = False
    if carried:
        day += ", the latest change (no change since)"
    if not parts:
        return [COVERAGE_KINDS[12], "0", f"Against the version stored before {day}: no company with figures added, removed or moved into “Other”."]
    return [COVERAGE_KINDS[12], str(n_add + n_rem + len(into) + len(between)), f"On {day}, against the version stored before it, after {why}: " + "; ".join(parts) + "."]


def other_drift(v: dict, other: str = "") -> str:
    """e78 (the owner's review of the live R76 IT Services deck, P1: 173 of 252 in informative layers against 201 in R59, "every company moved
    into Other: its recorded reason and its effect on informative coverage"): over every change the deck's log keeps (net, a company's first
    layer to its last), the companies moved into “Other” with the reason recorded for each (the last move's; "no reason recorded" said where
    none is), those moved out of it, and what the two do to the informative layers' count. "" with no log, or no move to or from “Other”."""
    ch = v.get("changes")
    other = other or (v.get("coverage") or {}).get("other_name") or ""
    if not isinstance(ch, dict) or not other:
        return ""
    entries = [e for e in ch.get("entries") or [] if isinstance(e, dict)]
    net: dict = {}
    for e in reversed(entries):                      # (the log keeps the newest first)
        for x in e.get("moved") or []:
            s_ = x.get("symbol") or x.get("name")
            if not s_:
                continue
            if s_ not in net:
                net[s_] = {"name": x.get("name") or s_, "from": x.get("from") or "", "to": x.get("to") or "", "why": x.get("why") or ""}
            else:
                net[s_].update(to=x.get("to") or "", why=x.get("why") or "")
    into = [x for x in net.values() if x["to"] == other and x["from"] != other]
    out = [x for x in net.values() if x["from"] == other and x["to"] != other]
    if not into and not out:
        return ""
    since = min((str(e.get("d") or "") for e in entries if e.get("d")), default="")
    head = f"over the {len(entries):,} stored change{'s' if len(entries) != 1 else ''}" + (f" since {_day(since)}" if since else "")
    parts = []
    if into:
        into.sort(key=lambda x: clean_name(x["name"]).lower())
        parts.append(f"{len(into):,} moved into “{other}”, each with its recorded reason: " + ", ".join(
            f"{clean_name(x['name'])} (from “{x['from']}”: {move_reason(x['why']) if x['why'] else 'no reason recorded'})" for x in into[:COHORT_SHOWN])
            + (f" and {len(into) - COHORT_SHOWN} more (the change log, each with its reason)" if len(into) > COHORT_SHOWN else ""))
    if out:
        parts.append(f"{len(out):,} moved out of it into a layer the map names")
    d = len(out) - len(into)
    effect = (f"{abs(d):,} {'fewer' if d < 0 else 'more'} in informative layers from these moves" if d else "no net change in informative layers from these moves")
    return f"{head}: " + "; ".join(parts) + f" ({effect})"


def into_effect(v: dict, into: list) -> str:
    """r68e (R68, the owner's review of the live R66 Textiles deck: 10 companies moved into "Other", 9 -> 19, with no coverage effect said):
    what the moves into "Other" take from the theme's informative layers: " (N fewer companies in its informative layers, X% of the theme's
    market value)", the share of the members with a market value now; " (N fewer companies in its informative layers)" when none has one."""
    caps = {x.get("symbol"): x.get("cap") for x in v.get("members") or [] if isinstance(x, dict)}
    total = sum(c for c in caps.values() if isinstance(c, (int, float)) and c > 0)
    moved = sum(caps.get(x.get("symbol")) or 0 for x in into if isinstance(caps.get(x.get("symbol")), (int, float)))
    head = f" ({_n(len(into), 'company', 'companies')} fewer in its informative layers"
    if not total or not moved:
        return head + ")"
    share = 100 * moved / total
    return head + f", {share:.1f}% of the theme's market value)" if share >= 0.1 else head + ", under 0.1% of the theme's market value)"


def refit_line(v: dict) -> tuple[int, str]:
    """gl50 (R50, the rotating review: a solar module maker in "Rail rolling stock makers", personal care makers in "Branded packaged foods"):
    each company moved because neither its own words nor its official industry fit what its layer is (theme_base.definition_fit), with the
    layer it was in, where it is now and why: (how many, what is said); (0, "") when none was."""
    groups: dict = {}
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            r = c.get("refit") if isinstance(c.get("refit"), dict) else None
            if r and r.get("why"):
                to = "“Other”" if b.get("basis") == "rest" else f"“{b.get('layer')}”"
                # r67e (P2-2: "long classification explanations densely typeset: shorten"): one short clause a reason, the companies a
                # reason moves the same way said together
                groups.setdefault((str(r.get("from")), to, short_reason(r["why"])), []).append(clean_name(c.get("name") or c.get("symbol") or "").rstrip("."))
    out = [f"{', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]}: from “{frm}” to {to}, as "
           f"{reason_for(why, len(names))}" for (frm, to, why), names in groups.items()]
    return sum(len(x) for x in groups.values()), ("; ".join(out) + ".") if out else ""


# fix20 (LIVE14A-007 / LIVE13A-021 and LIVE14B-005: "Grasim ..., Visaka ..., BIGBLOC ... and Kanoria ...: ... as its own words don't say"; "the
# last re-check moved it out, it stays where it was"): a reason said of several companies in the plural, and a company the last re-check
# moved out of a layer said to stay out of it
_REASON_PLURAL = ((r"\bnor does its official industry\b", "nor do their official industries"), (r"\bits own words\b", "their own words"),
                  (r"\bits official industry\b", "their official industries"), (r"\bdon([’'])t say it sells\b", r"don\1t say they sell"),
                  (r"\bsay it sells\b", "say they sell"), (r"\bmoved it out\b", "moved them out"), (r"\bit stays\b", "they stay"),
                  (r"\bit is\b", "they are"), (r"\bits name\b", "their names"))
_STAYS_OUT = re.compile(r"the last re-check moved it out, it stays where it was")


def reason_for(why: str, n: int) -> str:
    """fix20: a placement's reason said of `n` companies: the plural for two or more; "stays where it was" said as staying out."""
    t = _STAYS_OUT.sub("the last re-check moved it out of that layer, and it stays out", str(why or ""))
    t = t.replace("not moved into it, it stays where it was", "not moved into it, and it stays where it was")
    if n > 1:
        for rx, to in _REASON_PLURAL:
            t = re.sub(rx, to, t)
        t = t.replace("where it was", "where they were")
    return t


REASON_CHARS = 140                 # r67e (P2-2): a classification reason in the coverage table


def short_reason(why: str) -> str:
    """r67e (the owner's review of the live R65 decks, P2: long classification explanations shortened, no growth in pages): a placement's
    reason in one clause: its asides in brackets and what follows its first "; " left off, at most REASON_CHARS characters ending on a whole
    word (theme_changes.clip_words)."""
    from .intel.theme_changes import clip_words
    one = re.sub(r" \((?:[^()“”]|“[^”]*”)*\)", "", " ".join(str(why or "").split())).split("; ")[0].strip(" ,;")
    return clip_words(one, REASON_CHARS)


SCREENED_SAID = ("Candidates screened out, not members of the theme: counted only among the companies considered, in no layer, median or "
                 "total of this deck.")


def screening_row(v: dict, cov: dict) -> list[str]:
    """tx2 (R46, the outside review of the live Release 45 decks: "explicit screening populations in every report"): the theme's screening
    in one row, each population with its count, reconciled (considered = screened out as another business + members): "100 considered = 15
    screened out as another business (candidates, never members) + 85 members · confirmed 85 · with figures 80 · in informative layers 66 ·
    eligible for each metric (in the theme, with the figure): EBITDA margin 75, ...". The counts are the deck's one set (reconciled_counts);
    l55: the members by evidence state, "membership checked 85 of 85: 60 description-verified, 25 industry-supported, 0 not checked"."""
    c = reconciled_counts(v, cov)
    members, rejected = c["members"], c["rejected"]
    head = (f"{c['considered']:,} considered = {rejected:,} screened out as another business (candidates, never members) + {members_words(c, members)}"
            if rejected else f"{c['considered']:,} considered, none screened out as another business: {members_words(c, members)}")
    # y57 (R57, the audit of the live R56 Payments deck: "none screened out as another business" beside a removal on business membership in the
    # change log): a company the latest re-check removed on its business is said here too, with where the reason is
    ch_ = v.get("changes") if isinstance(v.get("changes"), dict) else {}
    gone_ = [x for x in ((ch_.get("entries") or [{}])[0].get("removed") or []) if str(x.get("why") or "").startswith("business membership")]
    if gone_:
        head += f"; {len(gone_):,} removed by the membership re-check since the previous version, with its reason in the change log"
    parts = [head]
    if c.get("confirmed") is not None:
        parts.append(confirmed_words(c, members))
    parts.append(figures_words(c))
    cv = v.get("coverage") or {}
    rest = (cv["other"], cv["placed"]) if cv.get("other") and cv.get("placed") else rest_count(v)
    if rest:
        parts.append(f"in informative layers {rest[1] - rest[0]:,}")
    elif cv.get("placed"):
        parts.append(f"in informative layers {cv['placed']:,}")
    if c["each"]:
        parts.append("eligible for each metric (in the theme, with the figure): " + ", ".join(f"{label} {k:,}" for label, k in c["each"]))
    return [COVERAGE_KINDS[9], f"{c['considered']:,} considered", " · ".join(parts)]


def other_industry_line(v: dict) -> tuple[int, str]:
    """(how many, what is said) of the companies in the theme that the theme's map names from industries other than the theme's own (c1, R44:
    the outside review of the live Release 43 Insurance deck, "say explicitly whether insurance distribution belongs in the theme"): by layer,
    each with why it is in the theme (theme_data.theme_record) and, apart from that, whether it is in its layer's figures (theme_data.
    comparison_said); a layer all of whose companies are of other industries says so. (0, "") when there are none."""
    from .intel.theme_base import plain_industry
    out, n = [], 0
    for b in v.get("layers") or []:
        cos = b.get("companies") or []
        mine = [c for c in cos if isinstance(c.get("theme"), dict) and c["theme"].get("by") == "other_industry"]
        if not mine:
            continue
        n += len(mine)
        groups: dict = {}
        for c in mine:
            said = c.get("comparison") or ""
            why = re.sub(r", from another industry \((?:[^()]|\([^()]*\))*\)", ", from another industry", c["theme"].get("why") or "")
            ind = plain_industry(c.get("map_industry")) if c.get("map_industry") else ""      # each company's industry, by its name
            groups.setdefault((why, said or ""), []).append(clean_name(c.get("name") or c.get("symbol") or "") + (f" ({ind})" if ind else ""))
        head = f"In “{b.get('layer')}”" + (", a layer of the theme's map, all its companies of other industries" if len(mine) == len(cos) else "")
        parts = [f"{', '.join(names)}: membership: {why}" + (f"; comparison: {said}" if said else "") for (why, said), names in groups.items()]
        out.append(f"{head}: " + ". ".join(parts) + ".")
    return n, " ".join(out)


def informative_share(n: int, of: int) -> int:
    """The whole per cent of the companies placed that are in an informative layer (R44), rounded half up as the dive's (theme_data.
    layer_coverage)."""
    return int(n * 100 / of + 0.5) if of else 0


def figures_scope(v: dict) -> str:
    """r67e (the owner's review of the live R65 decks, P1: "Biotech: figures cover 100 of 821; the map's 821 must not read as 821 analysed"):
    where a deck gives layer statistics, the map's members and the companies whose figures are worked out said apart: "Companies: each
    layer's companies with figures; figures are worked out for 100 of the map's 821 members (every one the map names, then the largest of
    the rest)." "" when every member has its figures worked out."""
    figs = v.get("figures") or {}
    if not (figs.get("of") and figs.get("shown") and figs["of"] > figs["shown"]):
        return ""
    return (f"Companies: each layer's companies with figures; figures are worked out for {figs['shown']:,} of the map's {figs['of']:,} members "
            "(every one the map names, then the largest of the rest), and no statistic here is of the others.")


def rest_count(v: dict) -> tuple[int, int, str, int] | None:
    """(companies in the "Other" group, companies placed in the map's layers and "Other", its name, how many of the group were not checked
    yet) (R40, the owner: "50 of 100 companies fit none of the map's layers"; d1, the outside review of the live Release 41 IT and Pharma
    decks: "115 of 252" counted 82 companies never checked as fitting none), each company once; None when the map has no "Other" group.
    Every company is in a layer or in "Other" (theme_base.with_sub_only), so the count is of all of them."""
    placed, rest, name, unread = set(), set(), "", set()
    for mb in v.get("members") or []:
        if not mb.get("symbol"):
            continue
        placed.add(mb["symbol"])
        if mb.get("rest"):
            rest.add(mb["symbol"])
            name = name or mb.get("layer") or ""
            if mb.get("unread"):
                unread.add(mb["symbol"])
    return (len(rest), len(placed), name, len(unread)) if rest and placed else None


def rest_words(rest: tuple, v: dict) -> str:
    """What the "Other" count is (d1): those that fit none of the map's layers apart from those not checked yet, and how many of the group the
    deck has figures for (the layer's page and tables count only those): "in “Other IT service companies”, listed, never compared: 33 of 252
    fit none of the map's layers; 82 not placed yet (no description of their own is kept, so nothing placed them); 18 of the 115 among the
    companies with figures"."""
    n, of, name, unread = rest[0], rest[1], rest[2], (rest[3] if len(rest) > 3 else 0)
    # R44: the count of the companies placed is said once, in the row's "In informative layers" figure; here, what the rest are
    parts = [f"{n - unread:,} fit none of the map's layers"]
    if unread:
        # l55 (R55): "not placed yet", apart from the membership state "not checked" (these are on their official industry, never placed)
        parts.append(f"{unread:,} not placed yet (no description of their own is kept, so nothing placed them)")
    shown = next((b for b in v.get("layers") or [] if b.get("basis") == "rest" or b.get("layer") == name), None)
    k = len([c for c in (shown or {}).get("companies") or [] if c.get("revenue") is not None or c.get("profit") is not None])
    if shown is not None and k < n:
        parts.append(f"its page lists the {k:,} of the {n:,} that have figures")
    mix = informative_mix(v, of - n)
    return (f"in a layer the map names" + (f" (by membership evidence: {mix})" if mix else "")
            + f"; the other {n:,} in “{name}”, listed, never compared: " + "; ".join(parts))


def informative_mix(v: dict, inf: int) -> str:
    """l55 (R55, the owner's review of the live R54 Biotech deck: 242 placed in informative layers while 160 had their membership checked):
    the companies in the map's named layers by evidence state, "131 description-verified, 29 industry-supported, 82 not checked", each
    company once in its first layer as the coverage counts it (theme_data.layer_coverage); "" for a view without states, or one whose count
    they don't make."""
    of = evidence_of(v)
    if not of or not inf:
        return ""
    first: dict = {}
    for mb in v.get("members") or []:
        if mb.get("symbol") and mb["symbol"] not in first:
            first[mb["symbol"]] = bool(mb.get("rest"))
    mix = evidence_mix(of(s_) for s_, rest in first.items() if not rest)
    if sum(mix.values()) != inf:
        return ""
    return evidence_split(mix) + provisional_words(mix.get("membership_unverified") or 0)


# r62 (the owner's review of the live R60 Non-bank lenders deck, P0: "302 members, 91 description-verified, 85 industry, 126 unchecked yet
# 295 in informative layers — mark provisional"): a member placed in a named layer while its membership is not checked against its own
# description is provisional, said so in every count of the layers' members and on its row
PROVISIONAL = "provisional: not yet checked against its own description"


def provisional_words(n: int) -> str:
    """r62: "; 125 of them provisional: not yet checked against their own descriptions" for the members of named layers not checked yet; ""."""
    if not n:
        return ""
    return (f"; {n:,} of them provisional: not yet checked against their own descriptions" if n > 1 else
            "; 1 of them provisional: not yet checked against its own description")


def off_industry_line(v: dict) -> str:
    """"Filed under Retail-Miscellaneous Retail but in another business: Ferrellgas Partners, Suburban Propane Partners." (R40): the companies
    an official industry of the theme files there whose own words describe another business, left out of the theme (theme_base.
    without_off_industry), by the industry they are filed under; "" when there are none."""
    by: dict = {}
    held, scoped = [], []
    for x in (v.get("placements") or {}).get("off_industry") or []:
        if isinstance(x, dict) and x.get("ticker"):
            if x.get("before"):          # d53: out by an earlier version's finding, no words of its own read since
                held.append(clean_name(x.get("name") or x["ticker"]))
                continue
            if x.get("scope"):           # v55: a principal business of a kind of product the theme's definition doesn't include
                how = {"industry": "no description of its own; its official industry is of",
                       "name": "no description of its own; its name names"}.get(x.get("scope_where"), "its principal business is of")
                # r67e (the owner's review of the live R65 Fertilizers deck, P0: "an exclusion reason must quote its own words"): the words of
                # its own sentence that name the kind beside it
                said = f": its own words, “{x['quote']}”" if x.get("quote") and not x.get("scope_where") else ""
                scoped.append(f"{clean_name(x.get('name') or x['ticker']).rstrip('.')} (filed under {x.get('industry') or 'the theme’s industries'}; "
                              f"{how} {x['scope']}{said})")
                continue
            by.setdefault(x.get("industry") or "the theme's industries", []).append(clean_name(x.get("name") or x["ticker"]))
    # c1: a name ending in a full stop ("Amaze Holdings, Inc.") ends the sentence, never with a second one
    out = " ".join(f"Filed under {ind} but in another business: {', '.join(names).rstrip('.')}." for ind, names in by.items())
    if scoped:              # v55 (R55): out of the theme, never parked in "Other"
        out = (out + " " if out else "") + f"Outside the theme's definition: {'; '.join(scoped)}."
    if held:
        out = (out + " " if out else "") + (f"Found to be in another business by an earlier version of the theme, with no words of their own read "
                                            f"since: {', '.join(held).rstrip('.')}.")
    return out


_COV_OF = re.compile(r"(\d[\d,]*) of (\d[\d,]*)")


def coverage_table_flags(rows: list, v: dict, cov: dict) -> list[str]:
    """What breaks the coverage table (R30): a kind missing, a count above what it is of, a share of value that isn't the members' value share or
    is said of companies, a figure's count above the companies with figures. [] when it holds."""
    out, got = [], {r[0]: r for r in rows}
    for k in COVERAGE_KINDS[:1] + ((COVERAGE_KINDS[1],) if cov.get("share") is not None else ()):
        if k not in got:
            out.append(f"no row: {k}")
    for r in rows:
        for a, b in _COV_OF.findall(" ".join(r[1:])):
            if int(a.replace(",", "")) > int(b.replace(",", "")):
                out.append(f"{r[0]}: {a} above {b}")
    mv = got.get(COVERAGE_KINDS[1])
    if mv:
        if mv[1] != f"{value_share(v)['share']}%":
            out.append(f"market value {mv[1]} is not the members' share")
        if "compan" in mv[1]:
            out.append("market value said in companies")
    wf = v.get("members_with_figures") if v.get("members_with_figures") is not None else cov.get("n") or 0
    for lab, k in re.findall(r"([A-Za-z/ ]+?) (\d[\d,]*)(?: ·|$)", (got.get(COVERAGE_KINDS[2]) or ["", "", ""])[2]):
        if int(k.replace(",", "")) > wf:
            out.append(f"{lab.strip()} {k} above with figures {wf}")
    return out


def coverage_rows(v: dict, cov: dict) -> list[list[str]]:
    """How many companies each total and median is of (R17-013: the cover said 60 companies with figures, the size slide's total was of 45 with
    a market value): the list, those with figures, those with a market value, and each aggregate's own count, with the share of market value."""
    sec = v.get("sections") or {}
    size, gm = sec.get("size") or {}, sec.get("growth") or {}
    meds, mg, q, val = sec.get("medians") or {}, sec.get("margins") or {}, sec.get("quarter") or {}, sec.get("valuation") or {}
    rows = [["Companies in the theme's list", f"{cov['total']:,}", ""],
            ["With figures", f"{cov['n']:,}", f"{cov['share']}% of {cov['of_what']}" if cov.get("share") is not None else ""],
            ["In the theme, with figures (every median and total is of these)", f"{v.get('members_with_figures') or 0:,}",
             figures_split(v, v.get("members_with_figures") or 0)],
            ["With a market value (the theme's total market value)", f"{size.get('with_value', 0):,}", ""]]
    lend = bool((v.get("checks") or {}).get("lenders"))
    each = [f"{label} {n:,}" for label, n in (
        ("EBITDA margin", (meds.get("ebitda") or {}).get("n")), ("net margin", (meds.get("net") or {}).get("n")), ("ROCE", (meds.get("roce") or {}).get("n")),
        ("ROE", (meds.get("roe") or {}).get("n") if lend else None),
        ("P/E", (val.get("pe") or {}).get("n")), ("revenue growth together", ((gm.get("aggregate") or {}).get("revenue_1y") or {}).get("n")),
        ("margins over time", mg.get("n")), ("latest quarter", len(q.get("companies") or []) or None)) if n]
    if each:
        rows.append(["In each median and total", "", " · ".join(each)])
    return rows


def dominated(values) -> bool:
    from .intel.metric_registry import dominated as d
    return d(values)


def growth_base_line(rows: list, amt, limit: int = 5) -> str:
    """The companies whose revenue growth is unusual (metric_registry.is_extreme), each with its base as filed: "X +240% (from ₹50 cr to
    ₹170 cr)"; no cause given (R27)."""
    from .intel.metric_registry import GROWTH_EXTREME, SMALL_BASE, is_extreme, year_bases
    based = [(r, year_bases(r)) for r in rows if r.get("sales_1y") is not None]
    froms = sorted(b[0] for _, b in based if b and b[0] is not None)
    mid = froms[len(froms) // 2] if froms else None
    xs = [(r, b) for r, b in based if b and is_extreme(r["sales_1y"], b[0], mid)]
    if not xs:
        return ""
    parts = [f"{r['name']} {_chg(r['sales_1y'])}, from {amt(b[0])} to {amt(b[1])}" for r, b in xs[:limit]]
    return (f"Revenue growth above {GROWTH_EXTREME:.0f}% either way, or from a base under {SMALL_BASE * 100:.0f}% of the median company's, "
            "with its base: " + "; ".join(parts)
            + (f"; {len(xs) - limit} more" if len(xs) > limit else "") + ".")


def _wide_revenue(x: dict) -> tuple[float, int]:
    """deck101: the revenue of a layer's whole-company figures (companies that run other businesses too, no segment stored), and how many.
    place182: none in a layer whose revenue total already leaves them out (theme_data.layer_block's "whole_out")."""
    if "whole_out" in x:
        return 0.0, 0
    cw = set(x.get("company_wide") or [])
    got = [c.get("revenue") or 0 for c in x.get("companies") or [] if c.get("status") != "unverified" and (c.get("symbol") in cw or c.get("company_wide"))]
    return sum(got), len(got)


def revenue_layers(own: list) -> list[tuple]:
    """deck101: (name, revenue, whole-company revenue, whole-company count) of each layer for the findings' "most revenue": a layer split into
    halves by market value once, its two halves' revenue together, under the name the value chain table gives it (halves_label)."""
    out, seen = [], set()
    for x in own:
        sib = next((y for y in own if y["layer"] == x.get("sibling")), None) if x.get("scale") else None
        if sib is not None:
            if x["layer"] in seen:
                continue
            seen |= {x["layer"], sib["layer"]}
            (wa, na), (wb, nb) = _wide_revenue(x), _wide_revenue(sib)
            out.append((halves_label(re.sub(r" \((?:larger|smaller)\)$", "", x["layer"])), (x["revenue"] or 0) + (sib["revenue"] or 0), wa + wb, na + nb))
        else:
            out.append((x["layer"], x["revenue"], *_wide_revenue(x)))
    return out


def most_revenue_line(own: list, money_) -> str | None:
    """deck101 (the live R99 decks: Airlines' "Airport operators and conglomerates brings in the most revenue", ₹1.00 of its ₹1.15 lakh cr
    Adani Enterprises' whole-company figures; Aerospace's engines layer on GE Aerospace's and Honeywell's; P&C insurance's "Diversified groups",
    Berkshire Hathaway alone): the layers ranked on their revenue apart from whole-company figures, so a conglomerate's other businesses never
    make a layer the largest; the layer's revenue as its table prints it, and how many whole-company figures are in it."""
    rows = revenue_layers(own)
    if len(rows) < 2:
        return None
    name, rev, wide, n = max(rows, key=lambda t: (t[1] or 0) - t[2])
    if not rev or rev - wide <= 0:
        return None
    lead = "Ranked without whole-company figures, the most revenue" if any(t[3] for t in rows) else "The most revenue"
    return (f"{lead} of the map's own layers is in {name}: {money_(rev)}"
            + (f" with the whole-company figures of {_n(n, 'company', 'companies')} that {'runs' if n == 1 else 'run'} other businesses too" if n else "") + ".")


# deck119 (LIVE20A-014: the REIT deck led with ROE/P/E and "–" for EBITDA, US bank decks had no NIM/CET1/NPL/deposits): the lead measures of a
# theme by its type, the same in both regions, on the key findings' tiles, its headline lines and the cover's line. A measure the stored data
# does not hold is said "not stored" with what it would need, never left out silently.
#   (key, label, where it is read: company rows ("row") or the sector section's family medians ("sector"), unit, the source it needs when
#   it is not stored)
LEAD_MEASURES = {
    "reit": (("ffo_share", "FFO / revenue", "row", "pct", "FFO from the SEC's filed lines (US); an Indian REIT's NDCF needs the REIT's own quarterly filing"),
             ("affo_share", "Derived AFFO / revenue", "row", "pct", "recurring capital spending from the filed lines"),
             ("p_ffo", "P/FFO", "row", "x", "FFO from the SEC's filed lines (US); an Indian REIT's NDCF needs the REIT's own quarterly filing"),
             ("div_yield", "Dividend yield", "row", "pct", "the dividend from the company's page")),
    "bank": (("nim", "NIM", "sector", "pct", "a net interest margin the filing states (US: the bank's own report; not an element of the SEC's lines stored)"),
             ("deposit_growth", "Deposit growth", "row", "chg", "deposits from the balance sheet (the deposit amount itself is not stored)"),
             ("cet1", "CET1 ratio", "sector", "pct", "the CET1 ratio the filing states (US: the bank's own regulatory filing, not stored)"),
             ("gnpa", "Gross NPA", "row", "pct", "gross non-performing assets as filed (US: nonaccrual and past-due loans, not stored)")),
}
LEAD_NAME = {"reit": re.compile(r"\breits?\b|real estate investment trusts?|property trusts?", re.I), "bank": re.compile(r"\bbanks?\b|banking", re.I)}


def lead_kind(v: dict) -> str:
    """deck119: "reit" or "bank" for a theme of that type (its name says it, or most of its companies with figures are property owners with FFO
    stored / banks), else ""."""
    name = str(v.get("sector") or v.get("name") or "")
    cos = [c for b in v.get("layers") or [] for c in b.get("companies") or [] if c.get("status") != "unverified" and not c.get("adjacent")]
    if LEAD_NAME["reit"].search(name) or (cos and sum(1 for c in cos if c.get("ffo_share") is not None or c.get("p_ffo") is not None) * 2 >= len(cos)):
        return "reit"
    if LEAD_NAME["bank"].search(name) and not re.search(r"bank(?:ruptcy|note)", name, re.I) or (cos and sum(1 for c in cos if c.get("bank") and c.get("profile") != "insurer") * 2 >= len(cos)):
        return "bank"
    return ""


def lead_values(v: dict, kind: str) -> list[dict]:
    """deck119: [{key, label, median, n, of, stored, need}] for the lead measures of `kind`, medians over the theme's companies with figures
    (the sector section's family median for a filed sector figure); `stored` False with `need` (the source it would take) when none holds it."""
    import statistics
    cos = [c for b in v.get("layers") or [] for c in b.get("companies") or [] if c.get("status") != "unverified" and not c.get("adjacent")
           and (c.get("revenue") is not None or c.get("profit") is not None)]
    fam = (((v.get("sections") or {}).get("sector") or {}).get("families") or {}).get("bank") or {}
    out = []
    for key, label, where, unit, need in LEAD_MEASURES.get(kind, ()):
        vals = [c[key] for c in cos if c.get(key) is not None]
        med, n = (statistics.median(vals), len(vals)) if vals else (None, 0)
        if where == "sector" or (med is None and key == "gnpa"):
            for k_ in (key, key + "_f"):
                st = (fam.get("medians") or {}).get(k_) or {}
                if st.get("median") is not None and not vals:
                    med, n = st["median"], st.get("n") or 0
                    break
        out.append({"key": key, "label": label, "unit": unit, "median": med, "n": n, "of": len(cos), "stored": med is not None, "need": need})
    return out


def lead_fmt(unit: str):
    return _times if unit == "x" else _chg if unit == "chg" else _pc


def lead_tiles(v: dict, kind: str) -> list[tuple]:
    """deck119: a tile for each lead measure stored (its median and the base), in the measures' order."""
    out = []
    for m in lead_values(v, kind):
        if m["stored"] and m["n"] >= MIN_BASE:
            out.append((f"Median {mid_case(m['label'])}", lead_fmt(m["unit"])(m["median"]), f"The middle of {m['n']:,} of {m['of']:,} companies with figures."))
    return out


def lead_lines(v: dict, kind: str) -> list[str]:
    """deck119: the lead measures in one sentence, the ones not stored said with the source they need."""
    ms = lead_values(v, kind)
    have = [f"{m['label']} {lead_fmt(m['unit'])(m['median'])} ({m['n']:,} of {m['of']:,})" for m in ms if m["stored"] and m["n"] >= 1]
    miss = [m for m in ms if not m["stored"]]
    name = "REIT" if kind == "reit" else "bank"
    out = [f"Lead measures of a {name} theme, medians: " + "; ".join(have) + "."] if have else []
    if miss:
        out.append("Not stored: " + "; ".join(f"{m['label']} (needs {m['need']})" for m in miss) + ".")
    return out


def findings_tiles(v: dict, cov: dict, ebm, cap, lender: bool = False) -> list[tuple]:
    """deck89: the key findings' big numbers, each with one plain sentence and no page reference: the theme's market value, its median
    margin (a lender's ROE), its revenue growth and its median P/E (else the latest quarter), each the figure a page's table shows. A figure
    of fewer than MIN_BASE companies is no tile."""
    from .intel.theme_data import relative_ok
    sec = v.get("sections") or {}
    size, meds, mk = sec.get("size") or {}, sec.get("medians") or {}, sec.get("market") or {}
    agg, gmed = (sec.get("growth") or {}).get("aggregate") or {}, (sec.get("growth") or {}).get("median") or {}
    val = sec.get("valuation") or {}
    out = []
    if size.get("total_cap") is not None and size.get("with_value"):
        nv = size.get("with_value", 0)
        note = f"{_n(nv, 'company', 'companies')} with figures and a market value"
        if size.get("top3_share") is not None and nv > 3:
            note += f"; the three largest are {_pc(size['top3_share'])} of it"
        out.append(("The theme's market value", cap(size["total_cap"]), note + no_value_words(size, short=True) + "."))     # deck143: never cut
    key, label, f = ("roe", "Median ROE", _pc) if lender else ("ebitda", "Median EBITDA margin", ebm)
    m = meds.get(key) or {}
    # deck127 (LIVE22 A: the semiconductors tile led with "median EBITDA margin 12.3%", the middle company of many small ones, while NVIDIA and its
    # peers earn far more): the theme's margin together (revenue-weighted, the figure "What changed" and the layers' "Together" rows print) leads
    # when it is more than TILE_GAP points from the median, the middle company said in its note
    tog = None if lender else theme_together(v)
    if (tog and m.get("median") is not None and (m.get("n") or 0) >= MIN_BASE and abs(tog[1] - m["median"]) > TILE_GAP):
        out.append(("EBITDA margin, together", f(tog[1]), f"Revenue-weighted over {tog[2]:,} companies, {tog[0]}; the middle company of {m['n']:,}: {f(m['median'])}."))
    elif m.get("median") is not None and (m.get("n") or 0) >= MIN_BASE:
        bm = None if lender else (mk.get("opm") or {}).get("median")
        out.append((label, f(m["median"]), f"The middle company of {m['n']:,}" + (f"; {f(bm)} for all listed companies" if bm is not None else "") + "."))
    r1 = agg.get("revenue_1y") or {}
    if r1.get("value") is not None and (r1.get("n") or 0) >= MIN_BASE:
        g1 = gmed.get("revenue_1y") or {}
        note = f"Revenue of {_n(r1.get('n') or 0, 'company', 'companies')} added together, latest year" + \
            (f"; the median company {_chg(g1['median'])}" if g1.get("median") is not None and (g1.get("n") or 0) >= MIN_BASE else "") + "."
        out.append(("Revenue growth", _chg(r1["value"]), note, UP if r1["value"] > 0 else DOWN if r1["value"] < 0 else INK))
    pe = val.get("pe") or {}
    q = sec.get("quarter") or {}
    if pe.get("median") is not None and (pe.get("n") or 0) >= MIN_BASE:
        mpe = (val.get("market_pe") or {}).get("median")
        rel = relative_ok(val) and mpe is not None
        out.append(("Median P/E", _times(pe["median"]), f"The middle of {pe['n']:,} companies with a P/E" + (f"; {_times(mpe)} for all listed companies" if rel else "") + "."))
    elif q.get("quarter") and ((q.get("sales") or {}).get("n") or 0) >= MIN_BASE and (q.get("sales") or {}).get("median") is not None:
        md = q["sales"]["median"]
        out.append((f"Revenue, quarter to {q['quarter']}", _chg(md), f"The median company against the same quarter a year before, of {q['sales']['n']:,}.",
                    UP if md > 0 else DOWN if md < 0 else INK))
    kind = lead_kind(v)
    if kind:            # deck119 (LIVE20A-014): the theme type's own lead measures first, then the usual tiles for the rest of the four
        lead = lead_tiles(v, kind)
        keep = [t for t in out if t[0] in ("The theme's market value", "Revenue growth")]
        return (lead + keep)[:4] if lead else out[:4]
    return out[:4]


GLANCE_TITLE = "The industry at a glance"
GLANCE_PARTS = 5              # deck163: the largest parts named on a split bar; the rest one part (3 legend columns fit two rows)
# deck163b (the owner, 11 Dec: "can we give more explanation points like what does the slide mean ... someone who doesn't know anything about
# NBFC can get a brief"): each picture's one plain line on what it measures and how to read it, under its title. Facts about the picture only:
# no view, no advice, no forecast, no figure (the figures are the picture's own)
HOW = {
    "chain_revenue": "Each bar is one layer's revenue: its companies added together.",
    "chain_median": "Each bar is the layer's median company: half above it, half below.",
    "chain_strip": "The bar is all the layers' revenue together; each coloured part is one layer's share of it.",
    "layer_cap": "Each bar is one company's market value: its share price times its shares.",
    "layer_bars": "Each bar is one company's {what}; a bar to the left of zero is a loss.",
    "layer_lines": "Each line follows the same companies year by year, so a change is theirs, not a change in who is counted.",
    "layer_strip": "The bar is the layer's revenue together; each coloured part is one company's share of it.",
    "small": "Each bar is one company's market value (share price times shares); its layer is on its row of the table.",
    "side": "Each pair of columns is one layer's median company: {a} beside {b}.",
    "growth": "Each pair compares the theme's median company (blue) with the median of all listed companies (grey) on one figure.",
    "moved": "Each bar is one company's part of the change in the margin, in points: green added to it, red took from it.",
    "moved_layers": "Each bar is one layer's part of the change, in points: green added to it, red took from it.",
    "size": "Each bar is one company's share of the theme's market value; the rest of the companies make up the remainder.",
    "pe_top": "Each bar is one company's P/E: its share price over a year's earnings per share. A loss-maker has none.",
    "growth_1y": "Each pair of columns is one figure's growth in the latest year: the companies added together (blue) beside the median company (orange).",
    "pe_layers": "Each bar is a layer's median P/E: the share price over a year's earnings per share of its median company.",
    "pb_roe": ("Each dot is one company: further right is a larger ROE (profit over equity), higher up a larger P/B (market value over "
               "equity). The grey lines mark the median company."),
    "pe_ev": "Each dot is one company: further right is a larger EV/EBITDA, higher up a larger P/E. The grey lines mark the median company.",
    "pe_history": "The line is the theme's median P/E, once a week: the middle company's share price over a year's earnings per share.",
    "quarter_bars": "Each bar is one company's revenue against the same quarter a year before: green is higher, red is lower.",
    "quarter_dots": "Each dot is one company: green reported higher revenue than a year before, red lower, grey the same.",
    "price_lines": "Both lines start level, so the gap between them is how far the theme moved against the index over the weeks shown.",
    "price_bars": "Each bar is the share of the theme's companies that meet the test named beside it.",
    "price_cols": "Each pair of columns is one period: the median company's price change (blue) beside the index's (grey).",
    "sector": "Each column is one company's figure as it filed it; the table above gives every company and figure.",
    "sector_strip": "Each dot is one company's figure as it filed it, on one line from smaller to larger; the red mark is the median company.",
    "glossary":"Read this page first: each card says what a figure on the pages after it measures, in plain words.",
}


GLOSSARY_TITLE = "How to read this deck"
GLOSSARY_PART = "Before you start"
# deck163b (the owner, 11 Dec: "someone who doesn't know anything about NBFC can get a brief"): each figure in plain words after its definition
# (metric_registry's, the one source of truth for what a figure is); facts about the figure only, nothing on what a level of it means
GLOSSARY_PLAIN = {
    "revenue": "what the companies sold in their latest full year.",
    "sales_1y": "how far a company's revenue rose or fell from the year before, in percent.",
    "ebitda": "out of each 100 of sales, what is left after the costs of running the business, before depreciation, interest and tax.",
    "net": "out of each 100 of sales, what is left as profit after every cost, interest and tax.",
    "roce": "the operating profit a year as a share of all the money in the business: the owners' and what it borrowed.",
    "roe": "the year's profit as a share of the owners' money in the business.",
    "nii_assets": "a lender's spread: interest earned less interest paid, as a share of everything it owns.",
    "gnpa": "loans that are not being repaid, as a share of all loans.",
    "nnpa": "the same loans after the money already set aside for them, as a share of loans.",
    "pe": "how many years of today's profit the share price adds up to. A loss-maker has none.",
    "pb": "the market value against the owners' money in the books.",
    "ev_ebitda": "the market value with debt added and cash taken away, against a year's operating profit.",
    "cap": "what the stock market puts on the whole company on the day of the prices.",
}
GLOSSARY_DEF = {"net": "Net profit over revenue", "nii_assets": "Interest earned less interest paid, over average total assets",
                "pe": "Price over earnings per share of the last four quarters"}           # the registry's definition, its first clause
LENDER_TERMS = ("nii_assets", "gnpa", "nnpa")
GLOSSARY_ORDER = ("revenue", "sales_1y", "ebitda", "net", "roce", "roe", "nii_assets", "gnpa", "nnpa", "cap", "pe", "pb", "ev_ebitda")
MEDIAN_PLAIN = ("Line the companies up by a figure: the one in the middle is the median, half above it and half below. Shown only when {n} or "
                "more companies have the figure; with fewer, a dash and how many have it.")
GLOSSARY_HEAD = ["Term", "What it is", "In plain words"]
MARKS_HEAD = ["Mark", "What it means", "Mark", "What it means"]


def glossary_marks(slides: list) -> list[tuple[str, str]]:
    """deck163b: (mark, plain words) for the marks the deck's own pages print (a mark said only where a page carries it)."""
    cells = []
    for s in slides:
        for b in s.blocks:
            for r in b.get("rows") or []:
                if not isinstance(r, dict):
                    cells += [_cell_text(c) for c in r]
            for it in b.get("items") or []:
                if isinstance(it, tuple):
                    cells += [str(x) for x in it]
    text = " ".join(cells)
    out = [("–", "No figure here: the company didn't file it, or it isn't stored yet.")]
    for mark, words in (("n/a", "The measure doesn't apply to that kind of business."),
                        ("n.m.", "Not meaningful: a margin beyond plus or minus 100% of revenue; on its row, out of the median."),
                        ("n.c.", "Not comparable: on another basis than the rest of its column, so out of the median."),
                        ("not comparable", "No set of comparable companies outside the theme to set it against."),
                        (ONE_OFF, "A net margin above the operating margin that the company's filed figures don't explain; out of the median."),
                        (GAIN, "A net margin lifted by a gain outside the business that its filings show."),
                        (VERIFIED_MARK, "The figure was checked against the company's filed statement lines.")):
        if (mark == VERIFIED_MARK and re.search(r"\d\*", text)) or (mark != VERIFIED_MARK and mark in text):
            out.append((mark, words))
    if re.search(r"\(\d[\d,]* of \d[\d,]*\)", text):
        out.append(("N of M", "A median of N of the group's M companies, where not every one has the figure."))
    out.append(("(a word)", "In brackets after a name, such as (whole company): why it is outside its layer's figures, or in them in part."))
    return out


def glossary_slide(slides: list, lender: bool, eyebrow: str) -> Slide | None:
    """deck163b: "How to read this deck", right after the contents: each figure the deck shows, its definition (metric_registry, the one
    source of truth) and the same in plain words; what a median is; and the marks its pages print. A lender's own terms only on a lender theme.
    None when the deck shows no figure, or the page can't hold it whole."""
    from .intel.metric_registry import METRICS
    defs = {m.id: m.definition for m in METRICS if not m.group}
    shown = set(shown_metrics(slides))
    shown |= {k[:-2] for k in shown if k.endswith("_f")}           # a sector page's filed figure (gross NPA as filed) is the same term
    keys = [k for k in GLOSSARY_ORDER if k in shown and (lender or k not in LENDER_TERMS)]
    if not keys:
        return None
    npa = "gnpa" in keys and "nnpa" in keys
    rows = [["Median", "The middle company's figure.", MEDIAN_PLAIN.format(n=MIN_BASE)]]
    for k in keys:
        if k == "nnpa" and npa:
            continue                    # gross and net NPA, one row
        what = (GLOSSARY_DEF.get(k) or defs[k].split(";")[0]).rstrip(".") + "."
        plain = GLOSSARY_PLAIN[k][:1].upper() + GLOSSARY_PLAIN[k][1:]
        if k == "gnpa" and npa:
            rows.append(["Gross and net NPA", f"{what} Net: {defs['nnpa'].split(';')[0].rstrip('.').lower()}.", f"{plain} Net NPA: {GLOSSARY_PLAIN['nnpa']}"])
        else:
            rows.append([METRIC_NOTES[k][0], what, plain])
    marks = glossary_marks(slides)
    mrows = [[*marks[i], *(marks[i + 1] if i + 1 < len(marks) else ("", ""))] for i in range(0, len(marks), 2)]
    s = Slide(GLOSSARY_TITLE, "What each figure and mark in this deck means, in plain words; under each chart, a grey line says how to read it",
              eyebrow=eyebrow)

    def tall(head, rows_, widths_):
        return sum(table_layout({"head": head, "rows": rows_, "widths": widths_, "tight": True, "dense": True, "small": True,
                                 "numeric": [False] * len(head)}, CW, 99)["heights"])
    mwidths = [1.1, 4.97, 1.1, 4.97]
    mh = tall(MARKS_HEAD, mrows, mwidths)
    for head, widths, rows_ in ((GLOSSARY_HEAD, [1.7, 4.3, 6.13], rows), (["Term", "In plain words"], [1.7, 10.43], [[r[0], r[2]] for r in rows])):
        th = tall(head, rows_, widths)
        if th + 0.3 + mh <= BOT - TOP:
            gap = min(0.45, BOT - TOP - th - mh)
            s.add("table", (M, TOP, CW, th), head=head, rows=rows_, widths=widths, numeric=[False] * len(head), tight=True, dense=True, small=True)
            s.add("table", (M, TOP + th + gap, CW, mh), head=MARKS_HEAD, rows=mrows, widths=mwidths, numeric=[False] * 4, tight=True, dense=True, small=True)
            return s
    return None


def glance_parts(rows: list, value, label, cap, rest: str, most: int = GLANCE_PARTS) -> list:
    """deck163: [(label, value, amount)] for a split bar, the largest GLANCE_PARTS first and the rest as one part named `rest`."""
    rows = sorted([r for r in rows if (value(r) or 0) > 0], key=lambda r: -value(r))
    if len(rows) == most + 1:              # deck163b: one more is named itself, never "the rest (1)"
        most += 1
    out = [(label(r), value(r), cap(value(r))) for r in rows[:most]]
    more = sum(value(r) for r in rows[most:])
    if more > 0:
        out.append((f"{rest} ({len(rows) - most})", more, cap(more)))
    return out


def _glance(slides: list, v: dict, rows_c: list, cap, eyebrow: str) -> None:
    """deck163 (the owner, 10 Dec: "the deck still feels not a full industry view and a major lack of graphical representation ... infographics"):
    one page of the whole industry in pictures, from the computed figures only: how its revenue splits across the layers, how much of its
    market value the largest companies hold, and a plain note on how to read it (facts, no view). Not drawn when neither picture has two parts."""
    sec = v.get("sections") or {}
    size = sec.get("size") or {}
    cap = (lambda f: (lambda x: whole_figures(f(x))))(cap)         # amounts print whole where they are whole, as every table does (R18)
    by_layer = glance_parts(rows_c, lambda r: r.get("revenue"), lambda r: r["layer"], cap, "Other layers")
    big = [(clean_name(x["name"]), x["cap"], cap(x["cap"])) for x in size.get("biggest") or [] if x.get("cap")]      # a filed name's /DE/ never printed
    total = size.get("total_cap") or 0
    rest = total - sum(c for _, c, _ in big)
    if big and rest > 0:
        big.append((f"The other {max(0, (size.get('with_value') or 0) - len(big)):,} companies", rest, cap(rest)))
    if len(by_layer) < 2 and len(big) < 2:
        return
    rev = sum(x[1] for x in by_layer)
    tiles = [("Companies with figures", f"{size.get('companies') or 0:,}", "Every total and median is of these")]
    if rev:
        tiles.append(("Revenue, latest year", cap(rev), "The layers' companies added up"))      # "Revenue together" is the notes' growth figure
    if total:
        tiles.append(("Market value together", cap(total), f"Prices as of {_day(v.get('as_of'))}" if v.get("as_of") else "Price times shares"))
    if size.get("top3_share") is not None:
        # place182 (RC3: "3 largest 48.5%" with Nestle India's value missing, unsaid): a share of the total says how many have no value
        tiles.append(("The 3 largest companies", _pc(size["top3_share"]), (f"of the market value of {cap(total)}" if total else "of the market value")
                      + no_value_words(size, short=True)))
    lead = by_layer[0] if by_layer else None
    # the headline says only figures its tiles show (the gate's reproduce rule)
    msg = (f"Revenue of {cap(rev)} across {_n(len(rows_c), 'layer')}; the 3 largest companies make up {_pc(size['top3_share'])} of the market value of {cap(total)}"
           + no_value_words(size, short=True) if rev and total and size.get("top3_share") is not None else "How the industry's revenue and market value are split")
    s = Slide(GLANCE_TITLE, msg, eyebrow=eyebrow)
    s.add("stats", (M, TOP, CW, 1.2), items=tiles)
    y = TOP + 1.4
    note = ("How to read this page: each bar is the whole industry, 100%. The top bar splits the companies' revenue, added together, by the "
            "kind of business (layer); the bottom bar shows the largest companies' share of the industry's market value. A long first "
            "part means one layer or a few companies make up most of it. Figures only, not a view.")
    nh = note_h(note)
    # each bar the page's full width, one above the other, so every name fits its legend whole (the gate cuts none with an ellipsis)
    bars = [x for x in (("Revenue by layer, latest year", by_layer), ("Market value: the largest companies and the rest, as shares of the total", big))
            if len(x[1]) >= 2]
    hh = (BOT - y - nh - 0.3 - 0.2 * (len(bars) - 1)) / len(bars)
    for i, (title, items) in enumerate(bars):
        s.add("split", (M, y + i * (hh + 0.2), CW, hh), title=title, items=items)
    s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
    slides.append(s)


def _findings(slides: list, v: dict, cov: dict, ebm, cap, eyebrow: str, today: date, chained: bool = True, lender: bool = False) -> None:
    """The findings up front: what the figures show (with page references), the data-confidence page and "Dated company updates". Every sentence is a
    computed fact from the view; no AI writes a figure here, and nothing says what to buy or what is cheap."""
    chain = v.get("chain") or {}
    sec = v.get("sections") or {}
    layers = [x for x in v.get("layers") or [] if any(c.get("status") != "unverified" for c in x.get("companies") or [])]
    from statistics import median as _median
    from .intel.theme_data import HEADLINE_MIN, headline_ok, of_words, period_basis, rank_pair
    cards = []
    # 1. value-chain economics: only when there are layers to set side by side (R18: no card that says it can't be done)
    # deck96 (the live Fertilizers and agrochemicals deck: "Specialty and fine chemicals makers brings in the most revenue of the map's own
    # layers", a layer of adjacent participants, another kind of business than the theme's): the findings are of the theme's own layers
    own = [x for x in layers if not x.get("official") and not x.get("adjacent") and x.get("revenue")]
    measure, mword = ("roe", "return on equity") if lender else ("ebitda", "EBITDA margin")
    if chained and chain.get("line"):
        lines = [chain["line"]]
        part = partial_map(v, cov)
        if part:                   # d53: a partial map said in the headline it qualifies, before its first word
            lines = [f"A partial map, of the {part.split(': ', 1)[1].split(' companies were checked')[0]} companies checked: {chain['line']}"]
        tot = sum(x["revenue"] for x in own)
        if own and tot and len(own) >= 2:
            # deck101 (the live R99 Alcoholic beverages and Capital markets decks: "Spirits brand owning and bottling (larger) brings in the
            # most revenue", a half of a layer split by market value, the larger half by construction; and "Steel mills brings in"): a layer
            # split into halves is one layer here, its halves' revenue together, and the sentence reads whatever the layer's name
            got = most_revenue_line(own, lambda x: money(x, v.get('unit') or ('$ million' if v.get('region') == 'US' else '₹ crore')))
            if got:
                lines.append(got)
        cards.append({"title": {"roe": "Where the return sits", "ffo_share": "Where FFO sits"}.get(chain.get("measure"), "Where the margin sits"), "lines": lines,
                      "note": "⟦The value chain by layer⟧" + (f", ⟦{COMPARE_TITLE}⟧" if chain.get("basis") else "")})
    # 2. growth beside margin (a lender's: beside its return on equity)
    gm = []
    grew = {}                       # R48: who is in each layer's growth median, by name (the comparison basis)
    for x in own if chained else []:
        cos = [c for c in x["companies"] if in_calc(c) and not c.get("company_wide")]
        g = [c["sales_1y"] for c in cos if c.get("sales_1y") is not None]
        e = (x.get("stats") or {}).get(measure)
        # no finding on a base under 3 (R20), one floor (R25), coverage and model (R27); none whose growth is mostly unusual figures (R27)
        if g and e and headline_ok(e["n"], len(cos), x.get("model")) and not dominated(g) and not x.get("scale"):      # d1: a half never ranked alone
            gm.append((x["layer"], _median(g), e["median"], len(g), len(cos), x.get("model"), period_basis(cos), x.get("intensity")))
            grew[x["layer"]] = ([c["name"] for c in cos if c.get("sales_1y") is not None], x.get("intensity_n"), listed_names(x), x.get("intensity_missing") or [])
    f_ = _pc if lender else ebm
    pair = rank_pair(gm, lambda t: t[1], lambda t: t[3], of=lambda t: t[4], model=lambda t: t[5], basis=lambda t: t[6],
                     intensity=lambda t: t[7]) if chained else None
    if pair:
        fast, slow = pair
        note_basis(v, "Key findings", "revenue growth in the latest year (median)", [
            {"layer": t[0], "value": t[1], "n": t[3], "of": t[4], "model": t[5], "basis": t[6], "intensity": t[7], "intensity_n": grew[t[0]][1],
             "names": grew[t[0]][0], "listed": grew[t[0]][2], "intensity_missing": grew[t[0]][3]} for t in comparable_basis_rows(gm, lambda t: t[1], lambda t: t[3], lambda t: t[4], lambda t: t[5], lambda t: t[6], lambda t: t[7])],
            high=fast[0], low=slow[0])
        # m2: one sentence that says which layers it ranks (the headline floor), the fastest and the slowest in it
        kinds = {(t[5] or {}).get("family") for t in gm if isinstance(t[5], dict)} - {None, ""}       # a layer of another family is left out of it
        # fix20 (LIVE14A-011, the live Semiconductors deck: "median EBITDA margin 8.4%, 27 of 31 companies" beside "8.4% (25 of 31)"): the count
        # said with the growth median it is of, never after the margin
        lines = [f"Revenue grew fastest in the latest year in {fast[0]} "
                 f"(median {_chg(fast[1])} over {of_words(fast[3], fast[4])}; median {mword} {f_(fast[2])}) and slowest in {slow[0]} "
                 f"(median {_chg(slow[1])} over {of_words(slow[3], slow[4])}; {f_(slow[2])}), among layers of at least {HEADLINE_MIN} companies "
                 f"with the figure{' and one kind of business' if len(kinds) > 1 else ''}."]
    else:
        g = (sec.get("growth") or {}).get("median") or {}
        m_ = ((sec.get("medians") or {}).get(measure) or {}).get("median")
        lines = [f"Median company's revenue growth in the latest year: {_med(g.get('revenue_1y'), _chg)}" + (f"; median {mword} {f_(m_)}." if m_ is not None else ".")]
    cards.append({"title": "Growth beside return" if lender else "Growth beside margin", "lines": lines,
                  "note": "⟦Every company's figures⟧" + (f", ⟦{COMPARE_TITLE}⟧" if pair else "")})
    # 3. valuation against companies of similar size, beside growth and ROCE
    peers = dated_peers(v)
    lines = []
    from .intel.theme_data import relative_ok
    val_ = sec.get("valuation") or {}
    if val_.get("pe") and not relative_ok(val_):
        # R29: peers for under half: the theme's own valuation, described, never relative
        lines.append(descriptive_line(val_) + ".")
    elif (peers.get("pe") or {}).get("premium") is not None:
        lines.append(pe_peer_line(peers["pe"]) + ".")
    elif (peers.get("pe") or {}).get("none"):
        lines.append(f"{_n(peers['pe']['none'], 'company', 'companies')} with a P/E and no comparable peer set: no relative P/E is shown.")
    for key, label, f in (("sales_3y", "Revenue growth, 3 years a year", _chg), ("roce", "ROCE", _pc)):
        if (peers.get(key) or {}).get("n") and not (val_.get("pe") and not relative_ok(val_)):        # the population said (R22: a ROCE of the companies with peers beside the theme's own median read as one figure)
            lines.append(f"{label}, the {peers[key]['n']} with such peers: {f(peers[key]['theme'])} against {f(peers[key]['peers'])}.")
    if not lines:
        lines = ["Too few comparable listed companies (same sector, similar market value) have the figures to compare."]
    cards.append({"title": "Price beside growth and returns", "lines": lines, "note": "⟦Valuation⟧"})
    # 4. what changed
    q = sec.get("quarter") or {}
    lines = []
    if q.get("quarter") and (q.get("sales") or {}).get("n", 0) >= MIN_BASE:
        lines.append(quarter_words(q) + ".")
    mg = sec.get("margins") or {}
    pe = [(y, x) for y, x in zip(mg.get("years") or [], mg.get("ebitda") or []) if x is not None]
    if len(pe) >= 2:
        lines.append(f"Aggregate EBITDA margin {_pc(pe[-2][1])} in {pe[-2][0]}, {_pc(pe[-1][1])} in {pe[-1][0]} ({_n(mg.get('n') or 0, 'company', 'companies')}).")
    own_ = sec.get("ownership") or {}
    if own_.get("holdings"):
        lines.append(promoter_words(own_.get("promoter_up", 0), own_.get("promoter_down", 0), len(own_["holdings"])))
    # R48: a card points to a page only when the deck has it (a reference to no page printed nothing, and now fails the gate: provenance_flags)
    cards.append({"title": "What changed", "lines": lines or ["No quarter, margin history or shareholding filing to compare yet."],
                  "note": "⟦The latest quarter⟧" if q.get("companies") else ""})
    sl_ = sector_lines(sec)
    if sl_:                       # R23: the sector's own filed figures
        cards.append({"title": "Sector operating figures", "lines": sl_[:2], "note": f"⟦{SECTOR_TITLE}⟧" if sector_paged(v) else ""})
    far_ = abroad_words(sec.get("size") or {}, cap)
    if far_:                      # deck127 (LIVE22 A N-02): what the total leaves out, said with its value in the findings
        cards.append({"title": "Left out of the market value", "lines": [f"{far_[2:3].upper()}{far_[3:]}."]})
    kind_ = lead_kind(v)
    if kind_:                     # deck119 (LIVE20A-014): the type's lead measures in the headline lines
        cards.append({"title": "Lead measures", "lines": lead_lines(v, kind_)})
    watch = watch_list(v, today)
    conf = confidence_rows(v, cov, today, lender)
    # deck89 (owner, 25 Nov: "it looks absolutely trash"): the findings as a few big numbers, one plain sentence each, then the findings in
    # plain sentences with no page reference; how far the figures go (the membership counts, the checks) is the appendix's "Method and coverage"
    if not watch:                # deck89: said once among the appendix's notes
        v.setdefault("_notes", []).append([UPDATES_TITLE, "No company meets the rules today."])
    if watch:
        cards.append({"title": UPDATES_TITLE, "lines": [f"{_n(len(watch), 'dated update')} at {_n(len({x['name'] for x in watch}), 'company', 'companies')}, "
                                                        "picked by fixed rules, each with its date, status and source."]})
    tiles = findings_tiles(v, cov, ebm, cap, lender)
    s = Slide("Key findings", "What the reported figures show: findings, not advice", eyebrow=eyebrow)
    th = 1.85 if tiles else 0.0
    if tiles:
        s.add("stats", (M, TOP, CW, th), items=tiles, big=True)
    lines = [ln for it in cards for ln in it.get("lines") or [] if ln]
    foot = ("Each figure is from the companies' reported numbers. Every company's figures, how the companies got in and how each figure is built: the "
            "appendix, from ⟦Every company's figures⟧." + (f" Each ranking's layers, companies and rule: ⟦{COMPARE_TITLE}⟧." if pair or chain.get("basis") else ""))
    fh = note_h(foot)
    box = (M, TOP + th + (0.25 if tiles else 0), CW, BOT - fh - 0.12 - (TOP + th + (0.25 if tiles else 0)))
    card = whole_lines([{"title": "What the figures show", "lines": lines}], box, 1, bullets=True)[0]
    # a line that gives way is said in full in the appendix's notes (nothing true lost)
    s.dropped_lines = [ln for ln in lines if ln not in card["lines"]]
    s.add("cards", box, cols=1, items=[card], fill=True, bullets=True, size=14)
    s.add("text", (M, BOT - fh, CW, fh), paras=[foot], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
    slides.append(s)

    # data confidence on ONE page (R19, the owner: "just keep the important ones"): the checks, then every count in one line under them; a
    # check of least weight gives way when they don't fit
    head, widths = ["Check", "What it found", "What the deck does"], [1.8, 6.6, 3.7]
    counts = coverage_line(v, cov)
    nh = note_h(counts)
    cov_rows, cov_w = coverage_table(v, cov, today), [1.8, 1.4, 8.9]
    ch_ = table_height(COVERAGE_HEAD, cov_rows, cov_w, CW) + 0.15 if cov_rows else 0
    room = BOT - TOP - nh - 0.15 - ch_

    def give_way(room_):
        rows_ = list(conf)
        for name in CONF_GIVE_WAY:
            if len(table_pages(head, rows_, widths, CW, room_)) <= 1:
                break
            rows_ = [r for r in rows_ if r[0] != name]
        return rows_

    def named_only(rows_, room_):
        """R46: the verified figures said by name only (each one's record is on the source page) before any check is cut off the page."""
        if len(table_pages(head, rows_, widths, CW, room_)) > 1 and (v.get("checks") or {}).get("verified"):
            return [verified_row(v["checks"]["verified"], short=True) if r[0] == "Verified figures" else r for r in rows_]
        return rows_
    rows = give_way(room)
    # e81 (the R68 Payments replay: its "Same company twice" and "Core and adjacent" checks left off the page once its "Membership" row named
    # five companies with no quotable words): when the checks still don't fit, the rows' lists of names are cut to two each first ("and N more";
    # every name is on the companies' pages), never a check
    if rows and len(table_pages(head, rows, widths, CW, room)) > 1:
        conf = confidence_rows(v, cov, today, lender, most=2)
        rows = give_way(room)
    # d1 (the live Release 41 Semiconductors, Real estate, Telecom and Utilities decks: the checks' table printed its heading and no row, the
    # coverage table under it taking the page): when the checks don't fit beside the coverage, the coverage has a page of its own after them
    apart = bool(cov_rows) and (bool(rows) and len(table_pages(head, rows, widths, CW, room)) > 1 or ch_ > BOT - TOP - nh - 0.15)
    if apart:
        room = BOT - TOP - nh - 0.15
        rows = give_way(room)
    # rel164 (CI, test_fix20: the US theme's "Core and adjacent" check dropped once the checks ran past one page): the checks that don't fit
    # the page are said in full among the appendix's notes to the pages (the deck has no "continued" pages), never left off
    pages_ = table_pages(head, named_only(rows, room), widths, CW, room) if rows else [rows]
    rows = pages_[0]
    for r_ in (r for p_ in pages_[1:] for r in p_):
        v.setdefault("_notes", []).append(["Data confidence", f"{r_[0]}: {r_[1]} {r_[2]}" if len(r_) > 2 else ": ".join(map(str, r_))])
    s = Slide("Data confidence", "The checks every figure went through, what each found and what the deck does with it", eyebrow=eyebrow)
    th = min(room, table_height(head, rows, widths, CW))
    s.add("table", (M, TOP, CW, th), head=head, rows=rows, widths=widths, numeric=[False] * 3, tight=True)
    if apart:                      # the counts under the checks, the coverage table on the next page
        s.add("text", (M, TOP + th + 0.15, CW, nh), paras=[counts], size=BODY_MIN, floor=BODY_MIN, color=INK2)
        slides.append(s)
        # tx2 (R46, the live Release 45 Consumer retail deck: the coverage table ran past its page into the footer): a coverage table taller
        # than a page goes on over as many pages as it needs, each row whole
        cov_pages = table_pages(COVERAGE_HEAD, cov_rows, cov_w, CW, BOT - TOP)
        for k, rows_ in enumerate(cov_pages):
            s = Slide(COVERAGE_TITLE if not k else f"{COVERAGE_TITLE}, continued",
                      "How many of the theme's companies, how much of its market value and which figures each total and median covers",
                      eyebrow=eyebrow)
            s.add("table", (M, TOP, CW, min(BOT - TOP, table_height(COVERAGE_HEAD, rows_, cov_w, CW))), head=COVERAGE_HEAD, rows=rows_,
                  widths=cov_w, numeric=[False] * 3, tight=True)
            slides.append(s)
    else:
        if cov_rows:                   # R30: coverage by count, market value, figure and layer, each on its own row
            s.add("table", (M, TOP + th + 0.15, CW, ch_ - 0.15), head=COVERAGE_HEAD, rows=cov_rows, widths=cov_w, numeric=[False] * 3, tight=True)
            th += ch_
        s.add("text", (M, TOP + th + 0.15, CW, nh), paras=[counts], size=BODY_MIN, floor=BODY_MIN, color=INK2)
        slides.append(s)



def updates_parts(watch: list) -> tuple:
    """The dated updates' table as _updates prints it: (head, widths, rows, note, the note's height, the first page's rows, the headline)."""
    dated = sorted(watch, key=lambda x: str(x.get("at") or ""), reverse=True)
    when = lambda at: _day(at) if re.match(r"^\d{4}-\d{2}-\d{2}", str(at)) else _month(at)      # noqa: E731
    src = lambda x: {"text": x["source"], "url": x["url"]} if x.get("url") and x.get("source") else (x.get("source") or "–")     # noqa: E731
    rows = [[x["name"], x["fact"] + (f". {x['context']}" if x.get("context") else ""), when(x["at"]), x.get("status") or "–", src(x),
             f"⟦{x['ref']}⟧"] for x in dated]         # the source: the filing itself, linked, where its address is held
    note = ("The rules: results filed but not yet in the figures; an auditor's resignation; a promoter stake move of a point or more; results "
            "scheduled in the next week; an operating figure 25% or more above or below a year before. Scheduled: a day the company has given "
            "for an event not yet held. Announced or filed: already made public, in the source named. Each event is as its source states it.")
    nh = note_h(note)
    wh, ww = ["Company", "Update", "Date", "Status", "Source", "Slide"], [2.7, 4.5, 1.35, 1.15, 1.6, 0.7]
    first = table_pages(wh, rows, ww, CW, BOT - TOP - nh - 0.07)[0]
    sub = "Dated events at the theme's companies: what happened or is scheduled, its day, its status and its source; picked by fixed rules, not a view"
    if len(first) < len(rows):
        sub = (f"The {len(first)} latest by date of {len(rows)} dated events at the theme's companies: each with its day, its status and its "
               "source; picked by fixed rules")
    return wh, ww, rows, note, nh, first, sub


def updates_room(watch: list) -> float:
    """deck181 (RC11, the live IT, Chemicals, Telecom and Insurance decks: a page for one to three dated updates, most of it empty): the
    height a short list (MERGE_ROWS rows or fewer) needs under the tailwinds and risks, so their page keeps it; 0 for none or a longer one."""
    if not watch or len(watch) > MERGE_ROWS:
        return 0.0
    wh, ww, rows, _, _, _, sub = updates_parts(watch)
    return 0.25 + note_h(f"{UPDATES_TITLE}. {sub}") + 0.07 + table_height(wh, rows, ww, CW) + 0.1 + 0.3


def _updates(slides: list, watch: list, eyebrow: str) -> None:
    """Dated company updates (m2; "Worth a watch" before): only when a company meets the rules, on one page, the latest day first (R19);
    deck89: after the tailwinds and risks, the news-like part of the story, under that page when it is short and fits there."""
    if watch:
        wh, ww, rows, note, nh, first, sub = updates_parts(watch)
        # e78 (the owner's review of the live R76 decks, P2: Biotech's page of one dated update, most of the page empty): a short list (MERGE_ROWS
        # rows or fewer, all of it) goes under the page before it when it fits there, with its own heading; the page references and the
        # part's contents find it there (the slide's `also`)
        prev = slides[-1] if slides else None
        used = max((b["box"][1] + b["box"][3] for b in prev.blocks), default=TOP) if prev is not None and prev.kind == "content" else None
        hh = note_h(f"{UPDATES_TITLE}. {sub}")
        tall = table_height(wh, rows, ww, CW)
        fl = next((b for b in prev.blocks if b["kind"] == "flow"), None) if prev is not None and prev.title.startswith("Tailwinds and risks") else None
        if fl is not None and len(rows) <= MERGE_ROWS:
            # deck89: under the tailwinds and risks, their type made smaller (down to the flow's own) until the short list fits above the
            # page's footnote
            ft = _footnote(prev)
            floor_ = ft["box"][1] if ft else BOT
            fx, fy, fw, fh0 = fl["box"]
            need = 0.25 + hh + 0.07 + tall + 0.1          # its rules join the page's footnote
            for z in (17, 16, 15, 14, 13, FLOW_TEXT):
                if z > fl.get("size", FLOW_TEXT):
                    continue
                placed = flow_layout({**fl, "size": z})
                if not placed:
                    continue
                if len(placed) < len(fl["items"]):
                    continue
                nat = max(py + ph for _, _, py, _, ph in placed) + FLOW_PAD - fy
                if fy + nat + need <= floor_:
                    fl["box"], fl["size"] = (fx, fy, fw, nat), z
                    used = fy + nat
                    break
            else:
                used = None
            if used is not None:
                y = used + 0.25
                prev.add("text", (M, y, CW, hh), paras=[f"{UPDATES_TITLE}. {sub}"], size=BODY_MIN, floor=BODY_MIN, color=INK2)
                prev.add("table", (M, y + hh + 0.07, CW, tall), head=wh, rows=rows, widths=ww, numeric=[False] * len(wh))
                if ft is not None:
                    ft["paras"] = [" ".join(map(str, ft["paras"])) + f" {UPDATES_TITLE}: {note}"]
                else:
                    prev.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
                prev.also = list(getattr(prev, "also", None) or []) + [UPDATES_TITLE]
                return
        if used is not None and len(rows) <= MERGE_ROWS and used + 0.25 + hh + 0.07 + tall + 0.1 + nh <= BOT:
            y = used + 0.25
            prev.add("text", (M, y, CW, hh), paras=[f"{UPDATES_TITLE}. {sub}"], size=BODY_MIN, floor=BODY_MIN, color=INK2)
            prev.add("table", (M, y + hh + 0.07, CW, tall), head=wh, rows=rows, widths=ww, numeric=[False] * len(wh))
            prev.add("text", (M, y + hh + 0.07 + tall + 0.1, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            prev.also = list(getattr(prev, "also", None) or []) + [UPDATES_TITLE]
            return
        s = Slide(UPDATES_TITLE, sub, eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, BOT - TOP - nh - 0.07), head=wh, rows=first, widths=ww, numeric=[False] * len(wh))
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)


def source_records(ch: dict) -> list[dict]:
    """R46: every checked figure's record (verified, not reconciled, invalid), one list read from theme_data.figure_states; a view kept before
    R44 carries only its verified and † lists."""
    if ch.get("states"):
        return list(ch["states"])
    return [{**x, "key": x.get("key", "net"), "state": x.get("state", "verified_extreme")} for x in ch.get("verified") or []] + \
        [{**x, "key": "net", "value": x.get("net"), "state": "unverified_extreme", "checks": x.get("checks") or []} for x in ch.get("one_off") or []]


SOURCES_HEAD, SOURCES_WIDTHS = ["Company", "Figure, state", "Source, period", "Statement lines, as stored", "What the lines show"], [2.0, 1.4, 2.0, 4.4, 2.4]


def _figure_sources(slides: list, v: dict, eyebrow: str) -> None:
    """R46 (the outside review of the live R45 decks: "verified extremes are kept, but the explanation does not always give a filing reference and
    a traceable extraction record"): one row per checked figure, verified first: the document, period and stored page its year comes from, the
    statement lines it is worked out from with their values in the filing's unit, its state and what the lines show. A part not stored is said
    so, never filled in."""
    recs = source_records(v.get("checks") or {})
    if not recs:
        return
    order = {"verified_extreme": 0, "unverified_extreme": 1, "invalid": 2}
    recs = sorted(recs, key=lambda x: order.get(x.get("state"), 3))
    rows = [[f"{x['name']} ({x['symbol']})" if x.get("symbol") else x["name"], f"{HELD_WORDS.get(x['key'], x['key'])[:1].upper()}{HELD_WORDS.get(x['key'], x['key'])[1:]} "
             + (f"{x['value']}x" if x["key"] == "pb" else _pc(x["value"])) + f", {state_word(x)}",
             source_words(x.get("source"), page=False) + (f"; page built {_day(x['source']['built'])}" if (x.get("source") or {}).get("built") else ""),
             line_words(x.get("lines"), (x.get("source") or {}).get("unit")) or "lines not stored",
             shown_words(x)] for x in recs]
    mk = (v.get("region") or "in").lower()
    note = (f"Each company's year as its stored page holds it (/stocks/{mk}/SYMBOL), in the filing's unit. EBITDA: the operating profit, else "
            "revenue times the EBITDA margin. Items before tax: profit before tax beyond EBITDA, other income, interest and depreciation (exceptional "
            "items); items after tax: net profit beyond profit before tax less its tax (a share of associates' or joint ventures' profit, or another "
            "item after tax). Verified: the calculation, accounting basis and statement lines checked, in every median; arithmetic reproduced: net "
            "profit over revenue worked out again and nothing more, in every median; not reconciled: shown, out of the medians; invalid: shown as –.")
    nh = note_h(note)
    th = BOT - TOP - nh - 0.1
    pages = table_pages(SOURCES_HEAD, rows, SOURCES_WIDTHS, CW, th)
    # d53 (R53, our deck reviewer: "15 checked figures, 15 verified" over rows each "arithmetic reproduced"): the head counts the rows'
    # own states, a figure whose arithmetic alone was worked out again never among the verified
    vn = sum(1 for x in recs if x.get("state") == "verified_extreme" and not only_arithmetic(x))
    an = sum(1 for x in recs if only_arithmetic(x))
    head_ = f"{_n(len(recs), 'checked figure')}, {vn} verified" + (f", {an} arithmetic reproduced only" if an else "")
    for k, chunk in enumerate(pages):
        s = Slide(SOURCES_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                  f"{head_}: where each comes from and the stored lines it is worked out from", eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, min(th, table_height(SOURCES_HEAD, chunk, SOURCES_WIDTHS, CW))), head=SOURCES_HEAD, rows=chunk,
              widths=SOURCES_WIDTHS, numeric=[False] * len(SOURCES_HEAD), tight=True)
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)


PENDING_TITLE, BASIS_TITLE = "Figures pending", "Basis of the figures"
PENDING_HEAD, PENDING_WIDTHS = ["Company", "Market value", "Share of the theme", "Why it has no figures here"], [3.2, 2.0, 1.8, 5.1]
BASIS_HEAD, BASIS_WIDTHS = ["Company", "Basis of its figures", "Year", "Page stored"], [4.6, 3.6, 1.8, 2.1]


def _figures_pending(slides: list, v: dict, eyebrow: str) -> None:
    """deck119 (LIVE20A-012): the members above 1% of the theme's market value (or ₹10,000 crore / $10bn) with no stored figures, listed here
    and in no layer's figures, median or ranking: a large company missing from the figures is said, never left out silently."""
    pend = [x for x in v.get("figures_pending") or [] if isinstance(x, dict) and x.get("symbol")]
    if not pend:
        return
    us = str(v.get("region") or "").upper() == "US"
    amt = (lambda x: money(x, "$ million")) if us else cap_inr
    rows = [[clean_name(x.get("name") or x["symbol"]), amt(x["cap"]), f"{x['share']:g}%",
             "no annual figures stored for it yet: in no figure of the theme until they are"] for x in pend]
    s = Slide(PENDING_TITLE, f"{_n(len(pend), 'large member')} with no figures yet: listed here, in no layer's figures, median or ranking", eyebrow=eyebrow)
    s.add("table", (M, TOP, CW, min(BOT - TOP, table_height(PENDING_HEAD, rows, PENDING_WIDTHS, CW))), head=PENDING_HEAD, rows=rows,
          widths=PENDING_WIDTHS, numeric=[False, True, True, False], tight=True)
    slides.append(s)


def _figure_basis(slides: list, v: dict, eyebrow: str) -> None:
    """deck119 (LIVE20A-013): each member's basis (consolidated, standalone, SEC annual report) and year, and the day the figures were stored,
    the one figure set the company page reads too."""
    fb = v.get("figures_basis") or {}
    got = [x for x in fb.get("rows") or [] if isinstance(x, dict) and x.get("symbol")]
    if not got:
        return
    rows = [[clean_name(x.get("name") or x["symbol"]), x.get("basis") or "not stored", str(x.get("year") or "–"), _day(x["built"]) if x.get("built") else "–"]
            for x in sorted(got, key=lambda x: str(x.get("name") or ""))]
    on = f"Figures as stored on {_day(fb['stored_on'])}" if fb.get("stored_on") else "Figures as stored (the day is not stored)"
    note = ("One figure set for the deck, the company's page and the AI read: the company page's stored results, consolidated where the company "
            "files them. A company page rebuilt on new results changes its row here on the next deck.")
    nh = note_h(note)
    th = BOT - TOP - nh - 0.1
    pages = table_pages(BASIS_HEAD, rows, BASIS_WIDTHS, CW, th)
    for k, chunk in enumerate(pages):
        s = Slide(BASIS_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""), on, eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, min(th, table_height(BASIS_HEAD, chunk, BASIS_WIDTHS, CW))), head=BASIS_HEAD, rows=chunk, widths=BASIS_WIDTHS,
              numeric=[False, False, False, False], tight=True)
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)


COMPARE_TITLE = "Comparison basis"      # R48: the appendix page of what each highest/lowest claim between layers rests on
# ex49 (R49, the outside review of the live R48 decks: "comparison-basis pages are text-heavy with small type: condense without losing
# evidence (clear hierarchy, one table a page)"): each comparison on its own page, its claim the page's takeaway, its rules one short line
# each in larger type, and one table: a row per compared layer (its figure with its count, its capital proxy, its business model and its
# companies by name)
COMPARE_HEAD, COMPARE_WIDTHS = ["Layer", "Figure (companies)", "Capital, a proxy", "Business model", "Companies in the figure"], [2.4, 1.4, 1.2, 2.5, 4.6]
RULES_SIZE = 12                           # ex49: the rules' lines, a size above the notes'


NAMES_SHOWN = 12           # R48: a compared layer's companies named one by one up to this many; beyond it, by the appendix's rows, all but those named


def listed_names(x: dict) -> list[str]:
    """R48: a layer's confirmed companies with figures by name (theme_data.listed_names), as "Every company's figures" lists them."""
    from .intel.theme_data import listed_names as ln
    return ln(x)


def comparable_basis_rows(rows: list, value, count, of, model, basis, intensity) -> list:
    """R48: the rows a rank_pair or rank_top ranked among (theme_data.comparable_rows, the one rule of every ranking)."""
    from .intel.theme_data import comparable_rows
    return comparable_rows(rows, value, count, of=of, model=model, basis=basis, intensity=intensity)


def note_basis(v: dict, where: str, metric: str, groups: list, high: str | None = None, low: str | None = None, said: str = "") -> None:
    """R48: a highest/lowest claim the deck makes, recorded with its basis (theme_data.comparison_basis) for the "Comparison basis" page: one
    record for each metric and set of layers, where it is first made."""
    from .intel.theme_data import comparison_basis
    if len(groups) < 2 or "comparisons" not in v:
        return
    key = (metric, tuple(sorted(g["layer"] for g in groups)))
    for b in v["comparisons"]:            # the same metric over the same layers: one basis, each place that ranks on it named
        if (b["metric"], tuple(sorted(g["layer"] for g in b["groups"]))) == key:
            if where != b["where"] and where not in b.setdefault("also", []):
                b["also"].append(where)
            return
    v["comparisons"].append({**comparison_basis(where, metric, groups, high=high, low=low), "where": where, **({"said": said} if said else {})})


def basis_claim(b: dict) -> str:
    """ex49: a comparison's claim, as its page's takeaway: the metric, the layers named highest and lowest (or not ranked, and why), and where
    the deck makes it."""
    from .intel.theme_data import HEADLINE_MIN
    hi_lo = (f"highest {b['high']}" + (f", lowest {b['low']}" if b.get("low") else "")) if b.get("high") else ""
    # m2: a sentence that names a highest or lowest says the headline floor in it
    scope = f", among layers with at least {HEADLINE_MIN} companies with the figure" if hi_lo and b.get("made") else ""
    return (f"{b['metric'][:1].upper()}{b['metric'][1:]} by layer{scope}: " + (hi_lo if b.get("made") else f"not ranked, {b.get('why') or 'not comparable'}")
            + (f". In {b['said']}, from ⟦{b['where']}⟧" if b.get("said") else f". ⟦{b['where']}⟧")
            + "".join(f", ⟦{w}⟧" for w in b.get("also") or []))


def basis_rules(b: dict) -> list[str]:
    """ex49: a comparison's eligibility rules, one short line each with whether it is met, then each shown layer left out of the ranking with
    why: the metric, the headline floor and coverage, one way of earning, one business model, one period basis and the capital-intensity proxy
    (each layer's figure is in its own row of the table; the line says the ratio, the threshold and the inputs missing)."""
    out = []
    for r in b.get("rules") or []:
        t = r.get("test")
        name = "Capital intensity, a proxy for capital needs" if r["rule"] == "capital intensity" else f"{r['rule'][:1].upper()}{r['rule'][1:]}"
        if t:
            text = (f"the largest layer figure of capital for each unit of revenue is {t['ratio']:.1f} times the smallest; ranked only at "
                    f"{t['threshold']:g} times or less; passing it alone never makes layers comparable")
            miss = r.get("missing") or []
            if miss:
                text += "; inputs missing: " + "; ".join(f"{nm} ({' and '.join(m_)})" for _, nm, m_ in miss[:6]) + (
                    f" and {len(miss) - 6} more" if len(miss) > 6 else "")
        else:
            text = r["text"]
        out.append(f"{name} ({'met' if r.get('passed') else 'not met'}): {text}.")
    if b.get("left"):
        out.append("Shown, not ranked: " + "; ".join(f"{x['layer']}, {x['why']}" for x in b["left"]) + ".")
    return out


def basis_rows(b: dict, h: float = 99.0, w: float = CW) -> list[list[str]]:
    """R48: one comparison's table rows: a row per compared layer with its figure and count, its capital proxy, its business model and its
    companies by name; a layer whose names don't fit one row of a w x h table goes on in rows of its own, "<layer> (continued)", as the
    roll's (roll_rows). ex49: the claim and the rules are the page's own lines (basis_claim, basis_rules), no longer cells."""
    from .intel.theme_data import gpts, pts
    fmt = _chg if "growth" in b["metric"] else gpts if b["metric"] == "EBITDA margin" else pts
    out = []
    for g in b.get("groups") or []:
        fig = ("–" if g.get("value") is None else fmt(g["value"])) + f" ({_of_n(g.get('n') or 0, g.get('of'))})"
        cap = (f"{g['intensity']:.2f}" + (f" ({g['intensity_n']})" if g.get("intensity_n") else "")) if g.get("intensity") else "not stored"
        m = str(g.get("model") or "")
        biz = str(g.get("business") or "") or m.split(", shown for")[0]
        if ", shown for" in m:
            biz += f"; way of earning{m.split(',', 1)[1]}"
        head = [g["layer"], fig, cap, biz or "not read"]
        names = list(g.get("names") or [])
        listed = list(g.get("listed") or [])
        if len(names) > NAMES_SHOWN and listed and set(names) <= set(listed):
            # a long list said by the appendix's own rows: every company it lists under the layer, all but those named (exact either way)
            gone = [x for x in listed if x not in set(names)]
            names = ["Every company of the layer in the appendix's figures table, ⟦Every company's figures⟧" + (f", but {', '.join(gone)}" if gone else "")]
        fits = lambda r: len(table_layout({"head": COMPARE_HEAD, "rows": [r], "widths": COMPARE_WIDTHS, "numeric": [False] * 5}, w, h)["rows"]) == 1  # noqa: E731
        for n in range(1, max(1, len(names)) + 1):
            per = -(-len(names) // n) if names else 1
            parts = [names[j * per:(j + 1) * per] for j in range(n) if names[j * per:(j + 1) * per]] or [[]]
            got = [head + [", ".join(parts[0]) or "not stored"]] + [[g["layer"] + ROLL_MORE, "", "", "", ", ".join(x)] for x in parts[1:]]
            if all(fits(r) for r in got):
                break
        out += got
    return out


def compare_cols(rows: list) -> tuple[list, list]:
    """ex49: the comparison table's columns: the business model's left out when no layer of it has one read."""
    if rows and all(r[3] in ("not read", "") for r in rows):
        return [h for i, h in enumerate(COMPARE_HEAD) if i != 3], [w_ for i, w_ in enumerate(COMPARE_WIDTHS) if i != 3]
    return COMPARE_HEAD, COMPARE_WIDTHS


def _comparison_basis(slides: list, v: dict, eyebrow: str) -> None:
    """R48 (the outside review of the live R46 decks: "every highest/lowest claim has an auditable metric, company set and eligibility
    rule"): every comparison the deck makes or declines to make between layers (the value chain's, the findings', the economics' and the
    questions'), with its metric, the rules with their figures (headline floor and coverage, one way of earning, one business model, one
    period basis, the capital-intensity proxy with each layer's figure and the threshold) and each compared layer's companies by name.
    ex49 (R49): one comparison a page (continued on the next when its table runs over): its claim the takeaway, its rules a line each at
    RULES_SIZE, one table."""
    recs = v.get("comparisons") or []
    if not recs:
        return
    note = ("Each figure: the layer's median company, its count in brackets. Capital, a proxy for capital needs: book equity (market value over "
            "price to book, else debt over debt to equity) plus debt, over the latest year's revenue, both parts stored for the year. Business "
            "model: the one the map's own name for the layer states, else how its companies earn. Companies in the figure: those in its median.")
    if any(r.get("rule") == "operating model" for b in recs for r in b.get("rules") or []):         # r60b
        note += (" Operating model: the one the layer's own name states; layers of two are never ranked against each other, whatever their "
                 "figures.")
    nh = note_h(note)
    made = sum(1 for b in recs if b.get("made", True))
    pages = []                      # (claim, rule lines or None on a page that goes on, table rows)
    for b in recs:
        rules = basis_rules(b)
        rh = sum(len(wrap(x, RULES_SIZE, CW)) * _lh(RULES_SIZE) for x in rules) + 0.06 * (len(rules) - 1) + 0.15
        full = BOT - TOP - nh - 0.1
        first = max(1.0, full - rh)
        rows = basis_rows(b, first)
        head, widths = compare_cols(rows)
        rows = [[c for i, c in enumerate(r) if i != 3] for r in rows] if len(head) < len(COMPARE_HEAD) else rows
        chunks = table_pages(head, rows, widths, CW, full, first=(CW, first))
        for k, chunk in enumerate(chunks):
            pages.append((basis_claim(b) + (" (continued)" if k else ""), rules if k == 0 else None, chunk, rh, first if k == 0 else full, head, widths))
    for k, (claim, rules, chunk, rh, th, head, widths) in enumerate(pages):
        s = Slide(COMPARE_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""), claim, eyebrow=eyebrow)
        y = TOP
        if rules:
            s.add("text", (M, y, CW, rh), paras=rules, size=RULES_SIZE, floor=BODY_MIN)
            y += rh
        s.add("table", (M, y, CW, min(th, table_height(head, chunk, widths, CW))), head=head, rows=chunk,
              widths=widths, numeric=[False] * len(head), tight=True)
        s.add("text", (M, BOT - nh, CW, nh), paras=[note + f" {_n(len(recs), 'comparison')} between layers, {made} ranked."], size=BODY_MIN,
              floor=BODY_MIN, color=MUTED)
        slides.append(s)


COVERAGE_TITLE = "Coverage"
CHART_MIN = 2.2            # R46: inches a chart keeps when the questions the figures raise share its page
CONF_GIVE_WAY = ("Precision", "Old operating figures", "Bases and counts", "Broken series", "One quarter", "Operating figures")


def coverage_line(v: dict, cov: dict) -> str:
    """How many companies each total and median is of, in one line (R19: the counts under the checks, never a page of their own)."""
    parts = []
    for label, n, share in coverage_rows(v, cov):
        if label == "In each median and total":
            parts.append(f"in each median: {share}")
        else:
            parts.append(f"{label[:1].lower() + label[1:]} {n}" + (f" ({share})" if share else ""))
    return f"Counts: {counts_words(reconciled_counts(v, cov))}. {cov['line']}; " + "; ".join(parts[2:-1] if parts[-1:] and parts[-1].startswith("in each median") else parts[2:]) + "."


# ---------- R18: one formatter, one scheme of layers, a short core ----------
def added_said(confirmed: int, added: int) -> str:
    """How many of the companies the AI added are description-verified (deck101: "1 of the 1 added are" no more)."""
    return (("The 1 added is description-verified" if confirmed == 1 else "The 1 added is not description-verified yet") if added == 1
            else f"{confirmed:,} of the {added:,} added are description-verified") + (f"; {added - confirmed:,} not yet." if 1 < added and added > confirmed else ".")


def who_companies(total: int, base_n: int, named: int, added: int, twice: int, words_n: int) -> str:
    """The notes page's companies line, its sources adding up to the companies (r62: the rest by where they came from). e77 (LIVE14A-004: "195
    companies in all, each in one layer: 199 from the exchange's official industries" in the REITs deck, the universe line's "less 4 listed
    twice" not said here): one company listed under two symbols counted once (`twice`), so said, as the universe line does."""
    rest = total - base_n - named - added + twice
    return (f"{_n(total, 'company', 'companies')} in all, each in one layer: {base_n:,} from the exchange's official industries"
            + (f", {named:,} named in the theme's own list" if named else "") + (f", {added:,} added by the AI from other industries" if added else "")
            + ((f", {rest:,} kept on their own words from other industries" if words_n == rest else f", {rest:,} more, their source not kept with this read")
               if rest > 0 else "") + (f", less {twice:,} listed twice under another symbol, counted once" if twice else "") + ".")


THEME_DECK_VERSION = 114                 # deck181 (changed on purpose, rel160, 12 Dec: deck 114): every listed company drawn in its layer chart (the 8 largest named as such), counts that agree between cover, appendix and layer lines, n.m.‡ past ±100%, the pattern's own quarter, layers with under 3 figures show their companies' own, one precision a tile row, lakh crore, no near-empty page, tag chips wrap inside their card, a headline cut by two dots ended whole, balanced tailwinds and risks; place182 (changed on purpose, rel158, 11 Dec: deck 113): a "What it does" cell with no sentence on the company's work shows a dash, a layer cell never adds a one-word act or a head cut inside a phrase, the top-3 shares say how many companies have no market value, a layer whose revenue leaves whole-company figures out adds none back; deck180 (changed on purpose, 11 Dec: deck 112): a "Layers side by side" table whose rows fit one page set close is never split over two half-empty pages (the live NBFC deck: 4 and 3 rows), the layers' chart under it or on the page after it; deck177 (changed on purpose, 11 Dec: deck 111): no ellipsis printed anywhere (a label whole on more lines or its shortest whole form, a tile's note in a shorter whole form, a source's cut headline without its dots), the gate's last look at every text the file prints, a table running past its box fails the gate (the valuation table said shortly, or over two pages), a lone half of a size split by its plain name, no P/E median, range, headline or weekly line from fewer than 3 companies ("the 1 company"), a bank's other income never makes its P/E gain-driven, the layers' medians chart only with a readable plot; fix175 (changed on purpose, 11 Dec: deck 110): a layer table gives no row to a company with no figure in any of its columns (Grand Oak Canyons Distillery's row of "–" in the NBFC deck), named once in the page's note line ("No figures stored yet: ..."), kept in the appendix; deck171 (changed on purpose, 11 Dec: deck 109): no ellipsis on any page (names wrap, the layer's line in whole sentences, a column chart's names numbered with a key, the footer whole), no two value labels over each other, a missing figure never 0.0%, "Other companies", the appendix's no-figures note once; reit149 (changed on purpose, 6 Dec: deck 108): property owners' layers ranked on FFO / revenue, not ROE (LIVE25 A, the REITs deck); rev144 (changed on purpose, 6 Dec: deck 107): too few P/Es for a median say nothing of peers (LIVE25 A, the PSB deck); deck143 (changed on purpose, 6 Dec: deck 106): the cover and findings margin tile lead with the theme's margin together from each company's latest year when no same-companies history is kept (US semiconductors, LIVE24 A); rev140 (changed on purpose, 6 Dec: deck 105): the cover's market-value tile says how many have no value in a few words (LIVE24 A); deck139 (changed on purpose, 6 Dec: deck 104): the cover's company count never below the members or those with figures (LIVE23A-002); deck127 (changed on purpose, deck127, 4 Dec: dive text 64, deck 103): see DIVE_TEXT; rel108 (changed on purpose, rel108 merging lane-acc123 and lane-deck119, 4 Dec: dive text 63, deck 102): acc123 rules (deck P/E held against the page, members with no market value named); deck119 (3 Dec, LIVE20A 010-014: dive text 62, deck 101): description-verified only on a quote naming the theme's product, must-consider recall, Figures pending and Basis of the figures pages, lead measures by theme type (REIT, bank); deck105 (3 Dec, the live R103 review: dive text 60, deck 100): whole-company members with no theme segment out of totals and listed, layers named for the opposite of a narrowed theme and layers of another business model adjacent, off-layer placements flagged and out of layer figures, growth on each company's own latest year with its coverage, ranking headlines naming the layers compared, a by-layer list kept whole, no empty or placeholder layer, past-only descriptions no members, columns mostly n/a dropped, the page of two companies or fewer renamed; rel104 (lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (every live R99 deck read again, 27 Nov; deck 98, Release 102's conv101 taking 97): a layer split into halves has a row of both halves in the value chain table, contents that follow their page's headline, the most revenue ranked without whole-company figures and its halves as one layer, funds said to track a theme only by their names, no price row without a theme figure, no-figure rows after every row with figures, no company's name cut to keep the industry column, one company said as one, thousands set apart in percentages, cells never cut after a word that needs what follows; data100 (27 Nov, changed on purpose): one SEC registrant under two symbols said so in "Same company twice"; a subsidiary in its parent's combined report said in the parents row; conv101: every page's footer names the site and the theme's public page (stratlab.studio/themes/in/defence), so a forwarded PDF leads back; deck99 (the deck96 audit's open items): another listing of one issuer said as that in "Same company twice"; fix98: members no longer listed (off their market's current list of companies) on a page of the appendix and in the method notes, in no figure; deck96 (every live theme deck checked, 26 Nov): a mark said once, pointers that say what the page they name shows, no median row without a median, findings and the largest company of the core members, companies with no figures after those with; deck89 (owner, 25 Nov: "it looks absolutely trash"): the story first (big-number findings, a chart on most pages, plain words, short footnotes), the audit in the appendix's "Method and coverage", no placeholder cells, no sub-themes page; e85 (LIVE21A-002, the R84 decks): the companies described in their own words read again; insurers' ratios never a margin; e84 (LIVE20A-003/004, the R82 decks): a row's own FFO before its layer's family; change-log reasons re-said from a line of the layer's work; e83 (LIVE19B-005, LIVE19A-009, the R81 decks): a layer's figures, counts and top/bottom by the rule every median keeps (n.m. apart), its growth of the rows the appendix prints; a move's quote a line of its work that says its layer, never its legal form, size or history; dives of e83 (DIVE_TEXT 49); e82 (LIVE18A-007, the R80 REITs deck): FFO columns that name no basis, each figure marked (reported) or (derived), every FFO median of one basis and said; a reason quoting a business sentence, never boilerplate; dives of e82 (DIVE_TEXT 48); e81 (the R79 decks): each layer stating none of a profile's measures named, briefly after the first; one "Not available" line for the layers of one profile; a check that doesn't fit the confidence page goes on to the next; a move's quote of a line that says its layer's words, cut at a clause; dives of e81 (DIVE_TEXT 47); e80 (the R78 decks): a layer of companies all based abroad said plainly; the layers stating none of a profile's measures said once; a move's reason of the layer it moved to; dives of e80 (DIVE_TEXT 46); e79 (the live R77 decks): the chain table's units read off its revenue column; dives of e79 (DIVE_TEXT 45); e78 (the live R76 decks): a mortgage REIT's FFO never shown; derived FFO said as an approximation of Nareit FFO with what it leaves out; a way of earning's terminology only on membership evidence; the moves into "Other" over the kept log with their reasons and effect; a short list of dated updates under the page before it; e77 (the live R76 decks): the notes' companies line less those listed twice; the reporting registrant's name; the change log's net move a day; fix20 (the live R75 decks, LIVE14): a layer of companies based abroad, or of holding companies, and the core-and-adjacent row said as what they are; a filer's lone trailing "/" out of every name; a reason of several companies in the plural; the operating profiles' note once a table; plain cover notes and low-confidence note; a growth count beside its median; r69e (R69): one rounding (a half up) for every figure; a table's unit note read off its cells; r68e (R68): the core-and-adjacent row names each company that joined or left the core members, with why; r67e (R67): a screened-out company's own words quoted, every move into "Other" with its reason, how many property owners have FFO and P/FFO and why not the rest, map members and companies with figures said apart under the layer tables, a bank's revenue basis beside its figure, a column empty for every row or of another sector dropped, classification reasons one short clause and said once for companies moved alike; r66e (R66): a removed layer with the one reason its companies' moves give, a stored reason never ended on a joining word, a move's quote without its founding-history opening and never cut before what the company makes, trillions from a thousand billion up; r65e (R65): the growth question asks what each layer's companies offer, a coverage fall's why counting the members past the figures' window; r64e (R64): a universe line whose sources say the companies listed twice, a layer rename with its reason, a stored reason ended on a whole word; r63e (R63): one name for a layer's two halves, one money unit in the operating figures' table, a cell's words keeping the item that says its layer, a sentence never ended at a legal form, the P/E history's other memberships said; r62 (R62, the owner's review of the live R60 decks): members not checked yet said provisional in the layers' counts, NII / assets beyond half of assets n.m., the revenue basis under the tables it is of, FFO / AFFO / P/FFO and loss / expense ratios in their families' columns, the sources of the companies adding up, core / adjacent / outside the core business; r60 (R60): layers of one company whose own words say what they are kept and named as one company on the "Layers of two companies or fewer" page, with no median, range or ranking; the placement's concepts, format and kind rules; r59 (R59): the placement's listed_out (a layer never mostly left out of its figures, a company moved in on no line of its words back where it was) and the figures' window; r582 (R58.2): a description-verified company whose words hold no line a table shows said apart from one with no description, layers of one company gone, names their companies' lines say; r581 (R58.1): layer names reverted where a rename only added words its companies don't say, the quoted words of a company kept in the theme; r58 (R58, the owner's review of the live R57.2 decks): a row taller than a page carried on in pieces, a coverage fall said in companies new to the theme and core vs adjacent, a removal's quoted words with no bracket of their own, a kept company's reason in words; r572 (R57.2, the live R57.1 decks): a company in its layer's figures as the map placed it marked so, a removal the map no longer names said with its own words; p57 (R56, the owner's review of the live R56 decks): a published member kept through a re-check said so, a company leaving the figures never said to leave the theme, a layer named by what its companies say; t56 (R55, the owner's review of the live R55 decks): a removal for a listing reason under its own heading in the change log, every removal with its business-membership or listing reason, a fall in the informative share said with why and a lost layer with where its companies went; v55 (R55, the owner's review of the live R54 decks): a company not checked yet (no words of its own stored, or a listing line whose issuer was not looked up) said apart from one whose own words describe other work, with what is missing; companies outside the theme's definition screened out with their principal business; the membership check's progress said apart from the companies with figures; c54 (R53 review): scope boundaries (lenders, contractors, laboratories and primary producers as adjacent participants outside a theme whose name states them; a layer of such a business an adjacent layer), a member with no stored figures listed as "figures not available", one company under two symbols merged when its stored description names the other, the change log saying a merged symbol and a restored layer, moves judged on what a layer sells (updated on purpose); d53 (R53): the honest membership row, a partial map said in the headline and on the data-confidence page, the same company twice, core and adjacent, spending ahead of revenue, an adjacent layer said on its page, the figure-sources head counting arithmetic-only figures apart, every addition with its reason, moves between layers and layer changes in the cohort row, exclusions held from an earlier version (updated on purpose); gl52 (R52): exclusion reasons say what happened ("no description found in any source"), no low-confidence model printed, a layer line names a way of earning only for 3 or more, acronyms keep their case, a conglomerate's theme segment or "(whole company)" in Size and shape, halves of a split layer ranked as one, stock pay apart not ranked, the cohort row against the versions stored since (updated on purpose); rv51 (R51): business-model reasons from the layer's own records; principal business keeps a company in the theme; financial companies' other income; gl50 (R50): no layer ranked with no way of earning read, the gate failing a deck that does, "N not checked yet", the coverage's "Moved by what its layer is" row, a parent and listed subsidiary (updated on purpose); ex49 (R49): dive text 19, every exclusion's precise reason on layer pages and rolls, the capital-intensity proxy labelled, the business-model rule in each comparison, one condensed comparison per page (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R47): dive text 18, the coverage page's "Coverage flag" row (under 60% in informative layers, or 8 points or more fewer than the previous live placement), layers' lines say who earns another way (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R46, the outside review of the live R45 decks): the coverage's "Screening" row (considered = screened out as another business + members, confirmed, with figures, in informative layers, eligible for each metric), the screened-out companies said to be candidates, never members, "Considered" counting them apart from the members, a coverage table taller than a page continued on the next; c1 (R44, the outside review of the live R43 decks): the coverage's "From other industries" row (each company the map names from another industry, why it is in the theme and, apart from that, whether it is in its layer's figures), a layer named by how its companies earn says on its page why it is never ranked, layers of one official industry made from "Other"; R44 (lane v1, the outside review of the live R43 decks): each unusual figure verified against its own filed figures, not reconciled or invalid, one record each, and the data-confidence page's "Verified figures" with the count; the coverage's "In informative layers: N of M (P%)" said once; d1 (the outside review of the live Release 41 decks): the "Other" count split into fit none and not checked yet, one count on every page; every company in a layer or "Other"; no half of a split layer ranked, no comparison on a gap under a point, the peer P/E gap only against named like-for-like peers; layers of two companies or fewer on the "Smaller layers" page, a layer page of at least 5 companies; the coverage on a page of its own when the checks need the room; a company in its layer's figures on its industry said so; LIVE7A (lane t1): the real minus in every range and median, one precision a column, text or chart, layer parts that add up to the change shown, a row's mark its kept reason and a mark's note only with a row that carries it, the tailwinds' contents line in the page's own counts, medians of whole-point margins printed whole; R41: a coloured table cell (the highest and lowest layer, drawn bold) measured bold, so its row holds it whole; a cut paragraph never ends on a joining word; R40: the peer set said as "this theme" (no "the the" on a wrap), a repeated word said once on the finished pages and counted, a layer named only by how its companies earn shown and never ranked, a market-value half with fewer than 3 companies in its figures undone, the coverage table's "In no layer" and "Another business" rows; R38: foreign legal endings left off a label before any of it is cut, no word of a table cell broken inside; LIVE6: calendar price periods, own words only, one market value per company, short charts and empty tables dropped; q1: the appendix counts "with figures" by the dive's rule, a layer's cohort that fell against the run before on the data-confidence page; n1: the appendix roll names every company over continued rows, the completeness gate (no empty table page, declared counts made by the rows), names without filing tokens, unfilled tokens checked, a card line ends on a whole clause, the capital-per-revenue figures behind "not ranked", buy/sell as advice only as a recommendation; R36: ranking headlines say which layers they rank and why a shown layer is not ranked, "Dated company updates" with day, status, source and context, text repaired before the gate; lane m1: a layer's counts from one record of who is in its calculations ("14 of 17" in every table, head and roll), each left-out company's reason before its name, materials suppliers out of equipment layers; R35: a company line never cut at "Inc.", sub-theme members by their whole description, labels said shorter and never cut, the layout gate, a wide table's chart on its own page, the peer P/E's price date on every line, who is in a layer's calculations and why not, the appendix's layer names in full; R34: ranking scope line, shown-companies label; R32: chip designers as fabless, one layer a model-named primary model, an empty market-value half undone; R31: headline floor of 5, commodity sub-basis, metrics not in the sources, partial reads; part of a kept deck's key (theme_routes.DECK_CACHE): a file made before a deploy is made again
# a figure that is a whole number prints whole: "15.0%" is 15%, "43.0x" is 43x, "0.0 pts" is 0 pts; any other keeps its one decimal. Only a
# figure followed by its unit, a separator or the end, so a name like "Web 3.0 Ltd" is left as written
_WHOLE = re.compile(r"(?<![\w.,])(\d[\d,]*)\.0(?![\d.])(?=%|x\b| ?(?:pts|points|tn|bn|m|cr|lakh|crore|trillion|billion|million|units)\b|\s*$|[,;:)\]](?!\d)|\s(?![A-Za-z]))")


# one money format (R23: "$1,947.2 bn" beside "$4,498 bn"): an amount of 1,000 bn or more prints with no decimal
_BIG_BN = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+)\.(\d+)(?= (?:bn|billion)\b)")


def _big_bn(m) -> str:
    from decimal import ROUND_HALF_UP, Decimal
    v = Decimal(m.group(1).replace(",", "") + "." + m.group(2)).quantize(Decimal("1"), ROUND_HALF_UP)
    return f"{int(v):,}"


# LIVE7A-014 (the live Automotive deck: "36%" beside "35.9%", "27x" beside "27.8x"): a whole figure keeps its ".0" where a figure of the same
# unit beside it (in the same text, the same table column or the same chart) has a decimal, so one place never mixes the two precisions
_DECIMAL = re.compile(r"(?<![\w.,])\d[\d,]*\.(?:[1-9]\d*|0\d*[1-9]\d*)(%|x\b| ?(?:pts|points)\b)")


def _unit(u: str) -> str:
    u = u.strip()
    return "pts" if u in ("pts", "points") else u


def decimal_units(*texts) -> set:
    """The units ("%", "x", "pts") that some figure of these texts prints with a decimal other than ".0"."""
    out = set()
    for t in texts:
        if isinstance(t, dict):
            t = t.get("text") or t.get("group") or ""
        if isinstance(t, str):
            out |= {_unit(m.group(1)) for m in _DECIMAL.finditer(t)}
    return out


def whole_figures(text, keep=None, tokens=None):
    """A text with every whole figure printed whole (the owner, 7 Nov: 149 "15.0%"-like figures in one deck) and every amount of 1,000 bn or
    more with no decimal; anything else as it is. LIVE7A-014: not a figure whose unit (%, x, pts) has a figure with a decimal in the same text
    or in `keep` (the units its table column or chart print with one), so "19.6% to 20.0%" stays as it is. deck181 (RC9, the live Insurance
    deck: "Revenue together grew +7%" over a table's "+7.0%"): nor a figure the page's tables or tiles print with its ".0" (`tokens`)."""
    if not isinstance(text, str):
        return text
    text = _BIG_BN.sub(_big_bn, text)
    held = decimal_units(text) | set(keep or ())

    def one(m):
        tail = text[m.end():m.end() + 7].lstrip()
        u = "%" if tail.startswith("%") else "x" if re.match(r"x\b", tail) else "pts" if re.match(r"(?:pts|points)\b", tail) else ""
        return m.group(0) if u and (u in held or (tokens and f"{m.group(0)}{'' if u in ('%', 'x') else ' '}{u}" in tokens)) else m.group(1)
    return _WHOLE.sub(one, text)


_KEPT_ZERO = re.compile(r"(?<![\w.,])(\d[\d,]*\.0)(%|x\b| ?(?:pts|points)\b)")


def kept_zeros(*texts) -> set:
    """deck181: the figures these printed texts keep with a ".0" ("7.0%", "47.0x", "1.0 pts"), as whole_figures' `tokens`."""
    out = set()
    for t in texts:
        if isinstance(t, dict):
            t = t.get("text") or ""
        if isinstance(t, str):
            out |= {m.group(1) + (m.group(2) if m.group(2) in ("%", "x") else " " + _unit(m.group(2))) for m in _KEPT_ZERO.finditer(t)}
    return out


CHART_FMT = {"pct": "pct1", "chg": "chg1", "x": "x1", "num1": "num1t"}
CHART_FMT_DEC = {"pct": "pctk1", "chg": "chgk1", "x": "xk1", "num1": "numk1"}      # LIVE7A-014: a chart with a decimal value keeps every value's


def _whole_cell(x, keep=None):
    if isinstance(x, dict):
        return {**x, **({"text": whole_figures(x["text"], keep)} if "text" in x else {}), **({"group": whole_figures(x["group"])} if "group" in x else {})}
    return whole_figures(x, keep)


def _whole_rows(rows: list) -> list:
    """A table's rows through whole_figures, each column printing its figures with one precision (LIVE7A-014)."""
    lists = [r for r in rows if isinstance(r, list)]
    cols = max((len(r) for r in lists), default=0)
    keep = [decimal_units(*[r[j] for r in lists if j < len(r)]) for j in range(cols)]
    return [_whole_cell(r) if isinstance(r, dict) else [_whole_cell(x, keep[j] if j < len(keep) else None) for j, x in enumerate(r)] for r in rows]


def _round1(xs):
    return [round(x, 1) if isinstance(x, float) else x for x in xs or []]


def whole_deck(slides: list) -> None:
    """Every figure on every slide through the one formatter (whole_figures): titles, lines, tables, cards, tiles and charts (a chart's values
    rounded to one decimal and printed with the matching format)."""
    for s in slides:
        # deck181 (RC9, the live Hospitals deck's findings tiles: "+20%" and "47x" beside "21.6%"): a row of tiles is read as one, so a
        # tile keeps a whole figure's ".0" where another tile of the row prints a decimal
        for b in s.blocks:
            if b.get("rows"):
                b["rows"] = _whole_rows(b["rows"])
            if b["kind"] == "stats":
                tiles_ = [x for it in b["items"] for x in it if isinstance(x, str)]
                keep_ = {"%", "x", "pts"} if decimal_units(*tiles_) else set()
                b["items"] = [tuple(whole_figures(x, keep_) for x in it) for it in b["items"]]
        # deck181: a text that restates a figure the page's table or tiles print with its ".0" prints it the same way
        toks = kept_zeros(*[x for b in s.blocks for r in b.get("rows") or [] if isinstance(r, list) for x in r],
                          *[x for b in s.blocks if b["kind"] == "stats" for it in b["items"] for x in it])
        s.title, s.subtitle = whole_figures(s.title), whole_figures(s.subtitle, tokens=toks)
        s.contents = [(whole_figures(t), p) for t, p in s.contents]
        for b in s.blocks:
            if b.get("paras"):
                b["paras"] = [whole_figures(x, tokens=toks) for x in b["paras"]]
            if b.get("head"):
                b["head"] = [whole_figures(x) for x in b["head"]]
            if b["kind"] != "stats" and b.get("items") and isinstance(b["items"][0], dict):
                b["items"] = [{k: ([whole_figures(x, tokens=toks) for x in val] if k == "lines" else whole_figures(val, tokens=toks) if isinstance(val, str) else val)
                               for k, val in it.items()} for it in b["items"]]
            if b["kind"] in ("hbars", "columns", "lines"):
                if b.get("vals"):
                    b["vals"] = _round1(b["vals"])
                if b.get("series"):
                    b["series"] = [(x[0], _round1(x[1]), *x[2:]) for x in b["series"]]
                vals = list(b.get("vals") or []) + [v for x in b.get("series") or [] for v in (x[1] or [])]
                dec = any(isinstance(v, float) and not float(v).is_integer() for v in vals)
                b["fmt"] = (CHART_FMT_DEC if dec else CHART_FMT).get(b.get("fmt") or ("pct" if b["kind"] != "columns" else ""), b.get("fmt"))
                if b.get("title"):
                    b["title"] = whole_figures(b["title"])


def precision_problems(slides: list) -> list[str]:
    """The texts of finished slides with a whole figure printed with ".0" where nothing beside it (in the same text, table column or chart)
    has a decimal of that unit: what whole_deck prints whole (R18, LIVE7A-014). [] when there is none."""
    out = []

    def one(t, keep=None, tokens=None):
        if isinstance(t, dict):
            t = t.get("text")
        if isinstance(t, str) and whole_figures(t, keep, tokens) != t:
            out.append(t)
    for s in slides:
        # deck181: as whole_deck prints them: a row of tiles as one, a text's figure as the page's table or tiles print it
        toks = kept_zeros(*[x for b in s.blocks for r in b.get("rows") or [] if isinstance(r, list) for x in r],
                          *[x for b in s.blocks if b["kind"] == "stats" for it in b.get("items") or [] for x in it])
        one(s.title)
        one(s.subtitle, None, toks)
        for t in [x for x, _ in s.contents]:
            one(t)
        for b in s.blocks:
            for t in (b.get("head") or []) + [b.get("title")]:
                one(t)
            for t in b.get("paras") or []:
                one(t, None, toks)
            lists = [r for r in b.get("rows") or [] if isinstance(r, list)]
            cols = max((len(r) for r in lists), default=0)
            keep = [decimal_units(*[r[j] for r in lists if j < len(r)]) for j in range(cols)]
            for r in lists:
                for j, x in enumerate(r):
                    one(x, keep[j])
            if b["kind"] == "stats":
                keep_ = {"%", "x", "pts"} if decimal_units(*[x for it in b.get("items") or [] for x in it if isinstance(x, str)]) else set()
                for it in b.get("items") or []:
                    for x in it:
                        one(x, keep_)
                continue
            for it in b.get("items") or []:
                for x in (it if isinstance(it, tuple) else [v for k, v in it.items() if k != "lines"] + list(it.get("lines") or []) if isinstance(it, dict) else []):
                    one(x, None, toks)
    return out


STATS_SHOWN = ("ebitda", "roce", "net", "roe", "nii_assets", "gnpa", "pb")
VAL_NOTES_MIN = 1.0              # deck177: inches the valuation page keeps under its measures table for the card of what its figures are of
MIN_BASE = 3                     # companies a median needs to be shown as one (R20: "median of 2" is two values, shown as they are)


def _medn(st, of: int | None = None, f=lambda v: _pc(v), n: int | None = None, value=None) -> str:
    """A median with its base (R20): "–" when no company has the figure; "– (2 of 6)" when fewer than MIN_BASE do (the companies' own values
    are beside it); the median with "(5 of 6)" when it is of fewer companies than the `of` it stands for (R25: "N of M" wherever a count is
    shown beside the group's own, never "6" beside "15% (5)")."""
    if st is not None:
        n, value = st.get("n") or 0, st.get("median")
    if value is None or not n:
        return "–"
    base = f" ({n} of {of})" if of and n < of else f" ({n})"
    if n < MIN_BASE:
        return "–" + base
    return f(value) + (base if of and n < of else "")


def drop_empty(head: list, rows: list, widths: list, numeric: list | None = None, keep=(0,)) -> tuple:
    """(head, rows, widths, numeric) without the columns that are empty or "–" in every row (the owner: "Never a column that is '–' for
    every row: drop it"); the columns in `keep` always stay. Heading rows ({"group"}) pass as they are."""
    plain = [r for r in rows if not isinstance(r, dict)]
    # r67e (the owner's review of the live R65 P&C deck, P2: "drop metric columns that are empty"): a median of too few companies to give one,
    # "– (1 of 15)", is no figure either
    # deck105 (LIVE20A-018, Semiconductors' tables of mostly "n/a"): a column empty in more than SPARSE_SHARE of at least SPARSE_ROWS rows goes too
    def filled(i):
        got = sum(1 for r in plain if not _EMPTY_CELL.match(_cell_text(r[i]).strip()))
        return got > 0 and (len(plain) < SPARSE_ROWS or (len(plain) - got) / len(plain) <= SPARSE_SHARE)
    cols = [i for i in range(len(head)) if i in keep or filled(i)]
    pick = lambda xs: [xs[i] for i in cols]       # noqa: E731
    return (pick(head), [r if isinstance(r, dict) else pick(r) for r in rows], pick(widths), pick(numeric) if numeric else None)


_EMPTY_CELL = re.compile(r"^(?:–(?: \(\d[\d,]* of \d[\d,]*\))?|n/a|n\.a\.)?$", re.I)
SPARSE_SHARE, SPARSE_ROWS = 0.8, 5
LENDER_ONLY = ("roe", "nii_assets", "gnpa", "nnpa", "deposit_growth")
FFO_KEYS = ("ffo_share", "affo_share", "p_ffo")


def property_owner(c: dict) -> bool:
    """r67e (P2-1: P&C tables carrying REIT FFO / P-FFO columns): whether a company's FFO measures are of its sector: never a bank's, lender's
    or insurer's (an insurer's investment property makes no property owner of it)."""
    return not c.get("bank") and c.get("profile") not in ("bank", "lender", "insurer")
# R23: each family's filed figures in its layer tables, only where a company of the family is among them (and drop_empty keeps the filled ones);
# a bank's filed gross and net NPA and deposit growth take the place of the page tables' own in the lender's columns (no column more: its table is
# full), its other filed figures are on its sector page
FAMILY_COLS = {"solvency": "insurer", "combined_ratio": "insurer", "sbc_share": "us", "fcf_margin": "us",
               # r62 (the owner's review of the live R60 decks, P0): a P&C insurer's underwriting ratios, a property owner's FFO measures
               "loss_ratio": "insurer", "expense_ratio": "insurer", "ffo_share": "us", "affo_share": "us", "p_ffo": "us"}
# a company's figure columns, the lender's own after the rest: each table keeps the ones its companies have (drop_empty)
CO_COLS = [("revenue", "Revenue", 1.25), ("ebitda", "EBITDA margin", 1.3), ("net", "Net margin", 1.25), ("roce", "ROCE", 1.0),
           ("roe", "ROE", 1.0), ("nii_assets", "NII / assets", 1.2), ("gnpa", "Gross NPA", 1.1), ("nnpa", "Net NPA", 1.0),
           ("deposit_growth", "Deposit growth", 1.1),
           ("solvency", "Solvency", 1.0), ("loss_ratio", "Loss ratio", 1.0), ("expense_ratio", "Expense ratio", 1.1),
           ("combined_ratio", "Combined ratio", 1.1), ("ffo_share", "FFO / revenue", 1.3), ("affo_share", "Derived AFFO / revenue", 1.35),
           ("p_ffo", "P/FFO", 1.05), ("sbc_share", "SBC / revenue", 1.1), ("fcf_margin", "FCF margin", 1.0)]


def is_lender_set(cos: list) -> bool:
    """Whether most of these companies are banks, lenders or insurers (their figures are read on lenders' measures)."""
    cos = [c for c in cos or [] if c.get("status") != "unverified"]
    return bool(cos) and sum(1 for c in cos if c.get("bank")) * 2 >= len(cos)


def co_cols(cos: list) -> list[tuple]:
    """The figure columns for a table of these companies: lenders' own measures only where a lender is among them."""
    bank = any(c.get("bank") and c.get("profile") != "insurer" for c in cos or [])        # R25: an insurer is no bank
    have = {k for k in FAMILY_COLS if any(c.get(k) is not None and (k not in FFO_KEYS or property_owner(c)) for c in cos or [])}
    # r62: a table of property owners with FFO filed shows their FFO measures in place of stock pay and free cash flow
    ffo = "ffo_share" in have
    out = [c for c in CO_COLS if (bank or c[0] not in LENDER_ONLY) and (c[0] not in FAMILY_COLS or c[0] in have)
           and not (ffo and c[0] in ("sbc_share", "fcf_margin"))]
    return [revenue_col(cos, c) if c[0] == "revenue" else c for c in out]


def basis_tag(c: dict) -> str:
    """r67e: the accounting basis a bank's, lender's or insurer's stored revenue is on, as its figure's cell or column says it ("US GAAP",
    "IFRS"; a US bank's revenue is its filed US GAAP lines, never the FTE basis of its own non-GAAP total); "" for none (an Indian company's
    basis is its family's, said on the notes page)."""
    b = c.get("revenue_basis")
    if not isinstance(b, dict) or not b.get("words") or str(b.get("key") or "").startswith("in_") or c.get("revenue") is None:
        return ""
    return str(b.get("standard") or ("US GAAP" if b.get("key") == "not_stored" else "")).strip()


def revenue_col(cos: list, col: tuple) -> tuple:
    """r67e (the owner's review of the live R65 Regional banks deck, P1: "Huntington $8.17bn = GAAP; keep the basis label" beside the figure):
    the revenue column of a table of banks, lenders or insurers with its basis beside the figure: in its head when every company with one
    is on the same ("Revenue (US GAAP)"), else in each cell ("revenue_b": "$8.17 bn (US GAAP)"); as it was with none."""
    tags = [basis_tag(c) for c in cos or [] if c.get("status") != "unverified" and c.get("revenue") is not None]
    have = {t for t in tags if t}
    if not have:
        return col
    if len(have) == 1:
        return (col[0], f"{col[1]} ({next(iter(have))})", col[2] + 0.25)
    return ("revenue_b", col[1], col[2] + 0.5)


def col_fmt(key: str, rng: bool = False):
    """How a figure column's median (or range) prints: a solvency ratio in times, every other share or change in %."""
    if key == "p_ffo":                       # r62: a multiple
        return _times
    return (lambda x: _times(x, 2)) if key == "solvency" else _pc          # LIVE7A-014: a range's figures with the real minus too


NM = "n.m."
NM_NOTE = ("n.m.: not meaningful as a margin, beyond ±100% of revenue (costs more than twice the revenue, or a net profit above it); the company's "
           "own figure, out of every median, range and aggregate")
# r62: an NII / assets beyond half of the company's assets (theme_data.NII_ASSETS_MAX)
NM_SPREAD_NOTE = ("n.m. under NII / assets: not meaningful as a lender's spread, net interest above half of its average assets in one year (its "
                  "stored lines are of another business or basis); the company's own figure, out of every median and range")


def not_meaningful(c: dict, key: str) -> bool:
    """r60b (LIVE9A-012, the live review of R59: Atomera "Revenue $70,000, EBITDA margin −32423.1%", Poet −5884.1%, SmartKem −1811.0%, a
    net margin of 151.3% printed as a margin): an EBITDA or net margin beyond ±100% of revenue is printed n.m. (theme_data.in_median keeps it
    out of every median and range)."""
    from .intel.theme_data import beyond_margin, beyond_spread
    if key == "nii_assets":                   # r62: beyond half of assets in a year, not a lender's spread
        return beyond_spread(c.get(key))
    # deck181 (RC5, the live FMCG and Telecom decks: Neelamalai Agro "116.0%‡" and GTL "260.3%‡" on their layer pages, "n.m.*" in the
    # appendix): one rule for every page, a net margin beyond ±100% is n.m. whatever explains it; one the filed lines cover keeps its ‡ (n.m.‡)
    return key in ("ebitda", "net") and beyond_margin(c.get(key))


_NO_CELL = {"", "–", "—", "-"}


def blank_rows(cos: list, cols: list, amt) -> set:
    """fix175: the symbols of a layer table's companies with no figure in any of its columns (its industry and year apart): each would be a
    row of "–" alone. An empty set when the table has no column of figures."""
    keys = [k for k, _, _ in cols if k != "official_industry"]
    if not keys:
        return set()
    return {c["symbol"] for c in cos if all(str(co_cell(c, k, amt)).strip() in _NO_CELL for k in keys)}


def no_figures_line(cos: list) -> str:
    """fix175: a layer page's note line naming the companies its table gives no row (no figure stored yet), each once."""
    names = list(dict.fromkeys(clean_name(c.get("name") or c.get("symbol") or "").rstrip(" .") for c in cos))
    return f"No figures stored yet: {', '.join(names)}."


def co_cell(c: dict, key: str, amt) -> str:
    from .intel.theme_data import BARE_RATIOS, has_figures
    if key in BARE_RATIOS and c.get(key) == 0 and not has_figures(c):
        return "–"              # deck171: a 0 stored beside no revenue and a nil profit is no figure (a dive kept from before theme_data's rule)
    if key in (c.get("nc") or ()):            # R27: on another basis than its table's (metric_registry: not comparable)
        return "n.c."
    if not_meaningful(c, key):                # r60b (LIVE9A-012): never printed as a margin
        return NM + ((ONE_OFF if c.get("one_off") else GAIN if c.get("gain") else "") if key == "net" else "")
    if key == "revenue":
        return amt(c.get("revenue"))
    if key == "revenue_b":                    # r67e: its basis beside the figure
        return amt(c.get("revenue")) + (f" ({basis_tag(c)})" if basis_tag(c) and c.get("revenue") is not None else "")
    if key == "ebitda":
        return _pcw(c.get("ebitda"), c.get("ebitda_dp") == 0)
    if key == "net":
        return _pc(c.get("net")) + (ONE_OFF if c.get("one_off") else GAIN if c.get("gain") else "")
    if key in ("deposit_growth", "sales_1y", "advances_growth"):
        return _chg(c.get(key))
    if key == "solvency":
        return _times(c.get(key), 2)
    if key in FFO_KEYS and not property_owner(c):        # r67e (P2-1): another sector's measure
        return "–"
    # e81 (the owner's review of the R79 REITs deck, P0): a company's own reported Nareit FFO marked as such on its row, beside the derived
    # ones the column is named for (never one standing in silently for the other)
    # e82 (LIVE18A-007): and a derived one marked derived, under columns that name neither
    rep = ffo_mark(c, key) if key in ("p_ffo", "ffo_share") else ""
    if key == "p_ffo":                        # r62
        return _times(c.get(key)) + rep
    if rep:
        return _pc(c.get(key)) + rep
    if key == "official_industry":
        from .intel.theme_base import plain_industry
        return plain_industry(c.get(key)) or "–"
    return _pc(c.get(key))


def promoter_words(up: int, down: int, n: int) -> str:
    """The quarter's promoter-stake moves in plain words (R21: "rose at 0 and fell at 8 of 32" read awkwardly): the larger count first."""
    if not up and not down:
        return f"Promoters' stake was unchanged at all {n} companies with a filing last quarter."
    first, second = (("fell", down), ("rose", up)) if down >= up else (("rose", up), ("fell", down))
    rest = "none" if not second[1] else f"{second[1]}"
    return f"Promoters' stake {first[0]} at {first[1]} of {n} companies last quarter and {second[0]} at {rest}."


def quarter_words(q: dict) -> str:
    """The quarter's medians, each with its own count, the same counts its slide's tiles show (R20: "net profit +217.1% (3 companies)" beside
    "2 up, 0 down")."""
    sales, profit = q.get("sales") or {}, q.get("profit") or {}
    out = f"Quarter to {q['quarter']}: median revenue {_chg(sales['median'])} on a year before ({_n(sales['n'], 'company', 'companies')})"
    if profit.get("n", 0) >= MIN_BASE:
        out += f", net profit {_chg(profit['median'])} ({_n(profit['n'], 'company', 'companies')})"
    return out


def fx_words(cur: str, rate: float, region: str | None = None) -> str:
    """A rate as people read it: "1 USD = 31.25 TWD" for a currency worth less than a dollar, else "1 EUR = 1.0800 USD"."""
    home = "USD" if region != "IN" else "INR"
    return f"1 {cur} = {rate:.4f} {home}" if rate >= 0.5 else f"1 {home} = {1 / rate:,.2f} {cur}"


def names5(cos: list) -> str:
    """Up to five companies by name, and how many more (R19: a list of companies beyond a count and five names is no page of its own)."""
    names = [c.get("name") or c.get("symbol") or "" for c in cos or []]
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def cover_line(v: dict, sector: str, total: int, cap, us: bool) -> str:
    """The cover's sentence when the AI wrote no overview (R18: "Every listed company in the theme, by layer..." isn't a sentence about the
    theme): how many listed companies, where, what they are worth together and the largest, all from the figures."""
    size = (v.get("sections") or {}).get("size") or {}
    big = [x["name"] for x in size.get("biggest") or []][:3]
    where = "listed in the US" if us else "listed in India"
    wv = size.get("with_value") or 0
    # one denominator for the theme's market value (R20: "worth ₹37.4 lakh cr" over 20 beside "18 with a market value")
    adj = len(v.get("adjacent") or [])
    core = f" core members (the {adj:,} adjacent participants apart)" if adj else ""         # d53: the theme's size is of its core members
    worth = ((f", worth {cap(size['total_cap'])} together" if wv >= total else
              f"; the {wv:,}{core} with figures and a market value are worth {cap(size['total_cap'])} together") if size.get("total_cap") else "")
    lead = (f"; the largest are {', '.join(big[:-1])} and {big[-1]}" if len(big) > 1 else f"; the largest is {big[0]}") if big else ""
    return f"{sector}: {_n(total, 'company', 'companies')} {where}{worth}{lead}."


# ---------- R25 (the owner's outside review of the R23 decks): one floor for comparisons, "N of M", every sentence checked, how figures are built ----------
def companies_cell(n: int, listed: int | None) -> str:
    """A layer's "Companies" cell in a table of layers (lane m1, the live R32 Semiconductors deck: "15" here, "14 of 17" on the layer's page
    and in the appendix): the companies in its calculations, "of" those its page lists where that is more, so the two scopes are named
    wherever they differ; each median beside it is "of" the first."""
    return f"{n} of {listed}" if listed and listed > n else str(n)


COMPANIES_NOTE = "Companies: those in the layer's calculations, “of” those the layer lists where some are left out (who and why: the layer's page)."

# deck181 (RC8, the review of 22 live decks: "Enterprise connectivity and messaging 3 of 4  –  –  –" beside Tata Communications' and
# RailTel's EBITDA margins; a layer of one or two companies a row of dashes): under MIN_BASE companies with a figure, a table of layers shows
# their own figures (R20: "median of 2" is two values, shown as they are), said so under the table
FEW_SAID = f"under {MIN_BASE} companies with the figure: their own figures, lowest first, not a median"


def few_said(st: dict | None, n: int, fmt) -> str:
    """deck181: a layer's figure of fewer than MIN_BASE companies, as their own values ("14.9%, 19.4%"; one company's alone), from the
    layer's stats of the same companies (its median of one, or the lowest and highest of two); "" when they aren't there."""
    st = st or {}
    if not 0 < n < MIN_BASE or (st.get("n") or 0) != n:
        return ""
    vals = [st.get("median")] if n == 1 else [st.get("min"), st.get("max")]
    if any(x is None for x in vals):
        return ""
    return ", ".join(fmt(x) for x in vals)


_SHORT_COUNT = re.compile(r" \((\d[\d,]*) of (\d[\d,]*)\)$")


def few_stats(vals: list) -> dict:
    """deck181: the stats few_said reads, of a list of figures: their count, and the one figure or the lowest and highest."""
    vals = sorted(x for x in vals if x is not None)
    return {"n": len(vals), "median": vals[0] if len(vals) == 1 else None, "min": vals[0] if vals else None, "max": vals[-1] if vals else None}


def all_dash(row: list, skip: int = 2) -> bool:
    """deck181: a table row of a layer whose every figure cell (after its name and count) is empty or a dash: a row that says nothing."""
    cells = [str(c.get("text") if isinstance(c, dict) else c).strip() for c in row[skip:]]
    return bool(cells) and all(not c or c.startswith(("–", "—")) for c in cells)


def _of_n(n: int, of: int | None) -> str:
    """A count beside its group's own: "5 of 6" when the figure is of fewer companies than the group has, else "5" (R25)."""
    return f"{n} of {of}" if of and n < of else str(n)


CHAIN_FAMILY_COLS = (("cet1", "CET1", 0.95), ("solvency", "Solvency", 1.0), ("loss_ratio", "Loss ratio", 1.05), ("combined_ratio", "Combined ratio", 1.15),
                     ("ffo_share", "FFO / revenue", 1.3), ("p_ffo", "P/FFO", 1.05), ("sbc_share", "SBC / revenue", 1.15), ("fcf_margin", "FCF margin", 1.05))


# e85 (the owner's review of the R84 US Insurance deck, P1: its value chain pp.8-10 carried a P/FFO column, from a property owner in one layer):
# a sector's own measures only in its themes: FFO measures in the value chain of a theme of property owners (its name says REITs, real estate,
# property or landlords), never of an insurance or any other theme
REIT_THEME = re.compile(r"\breits?\b|\breal\s*estate|\bpropert|\brealty|\blandlord", re.I)


def chain_family_cols(rows: list, sector: str | None = None) -> list[tuple]:
    """The value chain's columns of the families' filed figures that some layer has a median of (R25: a layer's columns follow its family;
    drop_empty takes away the rest). e85: FFO measures only for a theme of property owners (REIT_THEME), when its name is given."""
    ffo_ok = sector is None or bool(REIT_THEME.search(str(sector or "")))
    return [c for c in CHAIN_FAMILY_COLS if any(r.get(c[0]) is not None for r in rows) and (ffo_ok or c[0] not in FFO_KEYS)]


def unranked_words(chain: dict) -> str:
    """"Shown, not ranked: A, a different kind of business; B and C, fewer than 5 companies with the figure." (m2: each layer a table or
    chart shows a median of beside a ranking that leaves it out, with why, theme_data.unranked_rows); "" when every shown layer is ranked."""
    by: dict = {}
    for r in chain.get("unranked") or []:
        by.setdefault(r["why"], []).append(r["layer"])
    join = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]      # noqa: E731
    return ("Shown, not ranked: " + "; ".join(f"{join(xs)}, {why}" for why, xs in by.items()) + ".") if by else ""


def intensity_note(chain: dict) -> str:
    """Why the value chain's layers are not ranked when their capital for each unit of revenue differs (n1, the outside review of the live
    R33 Chemicals deck: "more than threefold", the figures nowhere): each such layer's median company's capital (book equity plus debt)
    over its revenue, how many times the lowest the highest is, and the threshold (theme_data.INTENSITY_FACTOR); "" when that is not why."""
    from .intel.theme_data import CAPITAL_PROXY, INTENSITY_FACTOR, INTENSITY_WORD
    if INTENSITY_WORD not in str(chain.get("line") or ""):
        return ""
    names = set(chain.get("not_ranked") or [])
    rows = [r for r in chain.get("rows") or [] if r.get("layer") in names and (r.get("intensity") or 0) > 0]
    if len(rows) < 2:
        return ""
    lo, hi = min(rows, key=lambda r: r["intensity"]), max(rows, key=lambda r: r["intensity"])
    each = "; ".join(f"{r['layer']} {r['intensity']:.2f}" for r in rows)
    # ex49 (R48): labelled as the proxy it is, never as proof that layers are comparable
    return (f"Capital for each unit of revenue ({CAPITAL_PROXY}; over the latest year's revenue, the layer's median company): {each}. "
            f"{possessive(hi['layer'])} is {hi['intensity'] / lo['intensity']:.1f} times {possessive(lo['layer'])}; layers are ranked only where the highest is "
            f"at most {INTENSITY_FACTOR:g} times the lowest, and only when they also share a way of earning and a business model.")


def compare_note(chain: dict, key: str) -> str:
    """The value chain's footnote on how layers are compared: the one floor of a ranking (theme_data.HEADLINE_MIN: the headline's and the
    marks', m2: the footnote said 3 while the headline ranked on 5), each shown layer that is not ranked with why, and the floor a median
    is shown on (theme_data.COMPARE_MIN)."""
    from .intel.theme_data import COMPARE_MIN, HEADLINE_MIN, MEASURE_WORDS
    what = MEASURE_WORDS.get(key, "EBITDA margin")
    shown = f" A median is shown for {COMPARE_MIN} companies or more."
    un = unranked_words(chain)
    if chain.get("highest"):
        return (f"Highest median {what} in green, lowest in red, among the layers ranked: those with at least {HEADLINE_MIN} companies with the figure"
                + (" and one kind of business" if "one kind of business" in str(chain.get("line") or "") else "")
                + (f". {un}" if un else "; any other layer is shown, not ranked.") + shown)
    return f"A layer is ranked only on a median of at least {HEADLINE_MIN} companies with the figure; a layer with fewer is shown, not ranked." + shown


def bar_marks(chain: dict, charted: list, key: str) -> tuple[list, list]:
    """(labels, colours) of the value chain's bars (m2: the chart marks what the headline does not rank): each layer with its count, an
    unranked one with "not ranked" in its label and a grey bar; the highest green, the lowest red, the other ranked layers blue."""
    mark = {chain.get("highest"): UP, chain.get("lowest"): DOWN}
    out = {r["layer"] for r in chain.get("unranked") or []} if chain.get("highest") else set()
    # e54: an adjacent layer said so in its label (shown, in no theme figure)
    cats = [f"{r['layer']} ({_of_n(r.get(key + '_n') or 0, r.get('n'))}{', adjacent' if r.get('adjacent') else ''}"
            f"{', not ranked' if r['layer'] in out else ''})" for r in charted]
    return cats, [MUTED if r["layer"] in out else mark.get(r["layer"], BLUE) for r in charted]


def top_of(rows: list, value, count):
    """The one row with the highest `value(row)` among those whose figure is of at least HEADLINE_MIN companies, when two or more qualify and no
    other ties it; else None (R25: a highest is said only against another layer on the same floor; m2: the one floor of every ranking)."""
    from .intel.theme_data import HEADLINE_MIN
    have = sorted((r for r in rows if value(r) is not None and (count(r) or 0) >= HEADLINE_MIN), key=value)
    return have[-1] if len(have) >= 2 and value(have[-1]) != value(have[-2]) else None


NOTES_TITLE = "How the figures are built"
# each figure a theme deck can show: (its name, what it measures and how it is worked out, its period and source, its limitation); facts about
# the figure only, nothing on what a level of it means for a company (R25). Short, so a deck's figures fit one page.
# R27: read from the one registry of figures (intel/metric_registry.py: definition, period and source, limitation), never written twice
def _registry_notes() -> dict:
    from .intel.metric_registry import METRICS
    return {m.id: (m.label, m.definition, m.source, m.limit) for m in METRICS if not m.group}


METRIC_NOTES = _registry_notes()
_NOTE_LABELS = {"Revenue": "revenue", "Growth": "sales_1y", "Revenue growth, 1 year": "sales_1y", "EBITDA margin": "ebitda", "EBITDA": "ebitda",
                "Net margin": "net", "Net": "net", "ROCE": "roce", "ROE": "roe", "NII / assets": "nii_assets", "Gross NPA": "gnpa", "GNPA": "gnpa",
                "Net NPA": "nnpa", "Deposit growth": "deposit_growth", "P/E": "pe", "P/B": "pb", "EV/EBITDA": "ev_ebitda", "Market value": "cap",
                "Solvency": "solvency", "Combined ratio": "combined_ratio", "SBC / revenue": "sbc_share", "FCF margin": "fcf_margin",
                "Loss ratio": "loss_ratio", "Expense ratio": "expense_ratio", "FFO / revenue": "ffo_share", "AFFO / revenue": "affo_share", "P/FFO": "p_ffo",
                "Derived FFO / revenue": "ffo_share", "Derived AFFO / revenue": "affo_share", "P/FFO (derived)": "p_ffo",
                "Capex / revenue": "capex_share", "Inventory days": "inventory_days", "R&D / revenue": "rd_share"}
_NOTE_ORDER = ("revenue", "sales_1y", "ebitda", "net", "roce", "roe", "nii_assets", "gnpa", "nnpa", "deposit_growth", "pe", "pb", "ev_ebitda", "cap",
               "debt_ebitda", "interest_cover", "cfo_to_profit")


def shown_metrics(slides: list) -> list[str]:
    """The figures a deck shows, by key, in one order: from its tables' headings and first column (a measure's row), its charts' titles and its
    tiles (R25: the notes page explains only these). A sector page's columns are its family's filed figures; a filed figure takes the place of the
    page's own of the same name (one number per metric)."""
    from .intel.metric_registry import METRICS
    BY_KEY = {m.id: (m.id, m.label) for m in METRICS if m.group}
    by_label = {m[1]: k for k, m in BY_KEY.items()}
    got = []

    def add(k):
        if k and k not in got:
            got.append(k)

    def label_key(text):
        t = str(text or "").strip()
        if t in _NOTE_LABELS:
            return _NOTE_LABELS[t]
        m = re.match(r"(?:Median )?([A-Za-z/ ]+?)(?:,| \(| by | and |$)", t)
        return _NOTE_LABELS.get(m.group(1).strip()) if m else None
    for s in slides:
        sector = s.title.startswith(SECTOR_TITLE)
        for b in s.blocks:
            for k in b.get("keys") or ():          # m57: a table that names the figures its cells state (each layer on its own measures)
                add(k)
            if b["kind"] == "table":
                for h in b.get("head") or []:
                    add(by_label.get(h) if sector else label_key(h))
                if (b.get("head") or [""])[0] in ("Median", "Measure"):
                    for r in b.get("rows") or []:
                        if not isinstance(r, dict):
                            add(label_key(r[0]))
            elif b["kind"] in ("hbars", "columns", "lines"):
                for part in re.split(r" and |, ", re.sub(r"^Median ", "", str(b.get("title") or ""))):
                    add(label_key(part))
            elif b["kind"] == "stats":
                for it in b.get("items") or []:
                    if isinstance(it, (tuple, list)):
                        add(label_key(it[0]))
    filed = {BY_KEY[k][1] for k in got if k in BY_KEY}
    page = [k for k in _NOTE_ORDER if k in got and METRIC_NOTES[k][0] not in filed]
    return page + [k for k in got if k in BY_KEY]


# a figure's limitation in a deck with no bank, lender or insurer: no word on families the deck doesn't have (R25)
_NO_FINANCIALS = {"ebitda": "Some companies file whole points", "roce": "Latest reported; its year can differ from the margins'",
                  "roe": "Debt raises it", "ev_ebitda": "n/a where debt, cash or EBITDA isn't stored"}


def metric_note_rows(keys: list[str], financials: bool = True) -> list[list[str]]:
    """The notes page's rows for these figures: name, what it measures and how it is worked out, its period and source, its limitation (R25),
    each read from the registry of figures (R27: metric_registry, one source of truth); `financials`: whether the deck has a bank, lender or
    insurer (else no limitation names them)."""
    from .intel.metric_registry import BY_ID, note_row
    return [note_row(k, financials, _NO_FINANCIALS) for k in keys if k in BY_ID]


BASIS_NAMES_MAX = 25            # r60b: the companies a revenue basis other than the most common one names, before "and N more"
FTE_LIMIT = ("As filed: net interest income is not put on a fully taxable-equivalent (FTE) basis, so a bank's own non-GAAP “total revenue, "
             "FTE” is higher by its FTE adjustment (the tax it would pay on its tax-exempt interest)")


def revenue_basis_rows(layers: list) -> list[list[str]]:
    """r60b (R60, the owner's review of the live R59 Regional banks deck: Huntington's revenue $8.17 bn against $8.231 bn in its annual report,
    "the report should name the exact accounting basis for the difference rather than silently treating them as identical"): what the notes
    page's Revenue row adds on a bank's, lender's or insurer's revenue ([label, definition, "", limitation]): each basis (the lines it is made of, its standard; for a US bank, that
    it is as filed, not on the FTE basis of a bank's own non-GAAP total), each naming its companies, the most common one counting them.
    Over the companies in the theme with a revenue figure and a basis (theme_data.revenue_basis_of); [] when there are none."""
    seen, groups = set(), {}
    for x in layers or []:
        for c in x.get("companies") or []:
            b = c.get("revenue_basis")
            if not isinstance(b, dict) or not b.get("words") or c.get("status") == "unverified" or c.get("revenue") is None or c.get("symbol") in seen:
                continue
            seen.add(c.get("symbol"))
            words = b["words"] + (f" ({b['standard']})" if b.get("standard") and b["key"] != "not_stored" else "")
            if b.get("key") == "line" and b.get("concept"):
                words = f"{b['words']}, {b['concept']} ({b.get('standard') or 'US GAAP'})"
            groups.setdefault(words, {"fte": b.get("fte") is False, "names": []})["names"].append(clean_name(c.get("name") or c.get("symbol") or ""))
    if not groups:
        return []
    order = sorted(groups.items(), key=lambda kv: -len(kv[1]["names"]))
    total = sum(len(g["names"]) for _, g in order)
    parts = []
    for i, (words, g) in enumerate(order):
        k = len(g["names"])
        if i == 0 and len(order) > 1:
            parts.append(f"{words}: {k} of the {total}, every one not named below")
        elif i == 0:
            parts.append(f"{words}: all {total}")
        else:
            nm = g["names"][:BASIS_NAMES_MAX]
            parts.append(f"{words}: {', '.join(nm)}" + (f" and {k - len(nm)} more" if k > len(nm) else ""))
    fte = any(g["fte"] for _, g in order)
    return [["Revenue", "A bank's, lender's or insurer's, by the lines it is made of: " + "; ".join(parts), "",
             FTE_LIMIT if fte else "As each company's annual figures state it"]]


def basis_line(cos: list) -> str:
    """r62 (the owner's review of the live R60 Regional banks deck: Huntington's $8.17 bn beside its annual report's $8.231 bn, "a stated basis
    visible in the deck"): the revenue basis of the banks, lenders and insurers a table shows, under that table: "Revenue, as each company
    files it: net interest income plus noninterest income (US GAAP): all 4; not on the FTE basis of a bank's own non-GAAP total revenue";
    a company whose lines are stored says them ("Huntington Bancshares: $5,991 m + $2,175 m = $8,166 m"). "" when none has a basis."""
    groups: dict = {}
    seen: set = set()
    for c in cos or []:
        b = c.get("revenue_basis")
        # (a filer's own lines only: an Indian company's basis is its family's, said once on the notes page)
        if not isinstance(b, dict) or not b.get("words") or str(b.get("key") or "").startswith("in_") or c.get("revenue") is None \
                or c.get("symbol") in seen:
            continue
        seen.add(c.get("symbol"))
        words = b["words"] + (f" ({b['standard']})" if b.get("standard") and b.get("key") != "not_stored" else "")
        groups.setdefault(words, []).append(c)
    if not groups:
        return ""
    order = sorted(groups.items(), key=lambda kv: -len(kv[1]))
    total = sum(len(x) for _, x in order)
    parts = [f"{w}: " + (f"all {total}" if len(order) == 1 else f"{len(xs)} of {total}" if i == 0 else
                         ", ".join(clean_name(x.get("name") or x.get("symbol") or "") for x in xs[:4]) + (f" and {len(xs) - 4} more" if len(xs) > 4 else ""))
             for i, (w, xs) in enumerate(order)]
    lines = []
    for c in sorted((x for xs in groups.values() for x in xs), key=lambda x: -(x.get("cap") or 0)):
        ls_ = (c.get("revenue_basis") or {}).get("lines") or []
        vals = [x.get("value") for x in ls_ if isinstance(x, dict) and isinstance(x.get("value"), (int, float))]
        if len(vals) >= 2:
            terms = "".join((" − " if v < 0 else " + " if i else "") + f"{x.get('line')} ${abs(v):,.0f} m" for i, (x, v) in enumerate(zip(ls_, vals)))
            lines.append(f"{clean_name(c.get('name') or c.get('symbol') or '')}: {terms} = ${sum(vals):,.0f} m")
        if len(lines) >= 2:
            break
    fte = any((x.get("revenue_basis") or {}).get("fte") is False for xs in groups.values() for x in xs)
    return ("Revenue, as each company files it: " + "; ".join(parts)
            + ("; not on the fully taxable-equivalent (FTE) basis of a bank's own non-GAAP total revenue, which adds its FTE adjustment" if fte else "")
            + (f" ({'; '.join(lines)})" if lines else "") + ".")


def notes_slides(slides: list, eyebrow: str, financials: bool = True, layers: list | None = None) -> list[Slide]:
    """One compact page (two at most) on how the figures the deck shows are built (R25): each figure's measure, arithmetic, period and source,
    and limitation, in one table; nothing about what a level of a figure means. r60b: with a bank's, lender's or insurer's revenue basis
    (revenue_basis_rows) after the figures' rows, when the deck shows revenue."""
    keys = shown_metrics(slides)
    rows = metric_note_rows(keys, financials)
    if not rows:
        return []
    if "revenue" in keys and financials:
        for extra in revenue_basis_rows(layers or []):        # r60b: on the Revenue row itself, one row a figure
            at = next((i for i, r in enumerate(rows) if r[0] == "Revenue"), None)
            if at is None:
                continue
            r = rows[at]
            rows[at] = [r[0], f"{r[1]}. {extra[1]}", r[2], f"{r[3]}. {extra[3]}"]
    if any(b["kind"] == "table" and any(not isinstance(r, dict) and r and str(r[0]).startswith(("P/E, companies with", "ROCE, companies with",
                                                                                            "Revenue growth, 3 years a year, companies with"))
                                        for r in b.get("rows") or []) for s in slides for b in s.blocks):
        rows.append(list(PEERS_ROW))            # R27 (P2): who the peers are, said once here, not on the valuation page
    head, widths = ["Figure", "What it measures, how it is worked out", "Period and source", "Limitation"], [1.6, 5.1, 2.6, 2.8]
    pages = table_pages(head, rows, widths, CW, BOT - TOP, most=26)          # every word shown: wrapped, never cut
    out = []
    for k, chunk in enumerate(pages):
        s = Slide(NOTES_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                  "Each figure this deck shows: what it measures, how it is worked out, its period and source, and its limits", eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, min(BOT - TOP, table_height(head, chunk, widths, CW))), head=head, rows=chunk, widths=widths,
              numeric=[False] * 4, tight=True)
        out.append(s)
    return out


def aggregate_margin_rows(mg: dict) -> list[list[str]]:
    """The aggregate EBITDA margin (all the companies' operating profit over their revenue) of the last two years, as rows of the margins table, so
    the figures the findings and the questions state are in a table (R25)."""
    pe = [(y, x) for y, x in zip(mg.get("years") or [], mg.get("ebitda") or []) if x is not None]
    return [[f"EBITDA margin, all together, {pe[-2][0]} to {pe[-1][0]}", f"{_pc(pe[-2][1])} → {_pc(pe[-1][1])}", str(mg.get("n") or "–"), "–"]] if len(pe) >= 2 else []


CLAIM_CARDS = ("Key findings",)                  # the slides whose cards are findings; the questions card is checked wherever it sits
# m2: a ranking's own scope ("Among the 2 layers with at least 5 companies with the figure", "fewer than 5 companies with the figure") is the
# rule and how many layers passed it, not a figure a table shows
_CHECK_SKIP = re.compile(r"within \d+% of|\d+% or more|\b\d+% (?:above|below) or|\(\d+% of (?:the (?:combined )?market value of [^)]*|value)\)|"
                         r"\bAmong (?:the \d+ )?layers (?:with|of) at least \d+ companies with the figure|"
                         r"\b(?:at least|fewer than) \d+ companies with the figure")


def _deck_figures(slides: list) -> dict:
    """Every figure the deck's tables, charts and tiles show (theme_data.shown_numbers), with each table's count of rows."""
    from .intel.theme_data import shown_numbers
    texts = []
    for s in slides:
        if s.title == "Contents":            # the contents repeat the parts' headlines: a sentence never vouches for itself
            continue
        for b in s.blocks:
            if b["kind"] == "table":
                rows = [r for r in b.get("rows") or [] if not isinstance(r, dict)]
                texts += [x if not isinstance(x, dict) else x.get("text") for r in rows for x in r] + [len(rows)]
            elif b["kind"] == "stats":
                texts += [x for it in b.get("items") or [] for x in (it if isinstance(it, (tuple, list)) else [])]
            elif b["kind"] in ("hbars", "columns", "lines"):
                texts += list(b.get("vals") or []) + list(b.get("cats") or []) + [b.get("title")] + [len(b.get("cats") or [])]
                texts += [x for ser in b.get("series") or [] for x in (ser[1] if isinstance(ser, (tuple, list)) else [])]
            elif b["kind"] == "flow":
                texts += [len(b.get("items") or [])]
    out = shown_numbers(texts)
    for s in slides:                         # a gap between two figures of one column ("within 1 point of each other")
        for b in s.blocks:
            if b["kind"] == "table" and s.title != "Contents":
                rows = [r for r in b.get("rows") or [] if not isinstance(r, dict)]
                for c in range(1, len(b.get("head") or [])):
                    col = sorted(shown_numbers([r[c] for r in rows if c < len(r) and not isinstance(r[c], dict)])["pct"])
                    out["gaps"] |= {round(abs(a - b_), 2) for i, a in enumerate(col) for b_ in col[i + 1:]}
    return out


PLACEHOLDER = re.compile(r"\{[a-z_]+\}|(?<![A-Za-z] )\bNone\b(?! of| is| has| shows| was| were| are)|\bnan\b|\bundefined\b|\bshown for [a-z]{1,2}\.")


# ---------- m2 (outside review of the live R32 decks): the text itself is checked before a deck is stored ----------
# a doubled word ("outside the the theme"), doubled punctuation ("Inc.. Revenue"), a space before punctuation ("metals , alloys") and a
# hyphen broken off its word ("aero -engines") are repaired on every slide, whatever wrote the sentence (a template, a company's own
# description, a headline), and each repair is logged and counted in the gate. Generic: fixed patterns, no list of sentences.
# n1 (the outside review of the live R33 decks: "Diodes Inc /del/" on a slide): a filer's state or editing token ("/DE/", "/del/", "/NEW/",
# "\\MD\\"), a double space and a trailing comma are taken out of every name, and so of every text a slide shows (tidy_text, clean_name)
NAME_FIXES = (
    (re.compile(r"\s*[/\\][A-Za-z]{2,5}[/\\](?=[\s,.;:)]|$)|^[/\\][A-Za-z]{2,5}[/\\]\s*"), "", "filing token in a name"),
    (re.compile(r"(?<=\S) {2,}(?=\S)"), " ", "double space"),
    (re.compile(r"\s*,\s*$"), "", "trailing comma"),
    # fix20 (the live R75 US Steel and metals and US Telecom decks: "Southern Copper Corp/", "America Movil Sab De CV/"): a lone "/" a filer's
    # name ends on, after its legal form or at the end of a name (stock_pages.strip_registration drops it at the source)
    # (never "Plywood Boards/ Laminates", an industry's own words: only a slash before punctuation, a figure or the end)
    (re.compile(r"\b(Corp|Inc|Co|Ltd|CV|Corporation|Company|Incorporated|Limited|plc|PLC|Holdings|Group|SA|NV|AG|SE|LP|LLC)(\.?)/"
                r"(?=[,;:.)]|\s*$|\s+[^A-Za-z\s])"), r"\1\2", "filing token in a name"),
    (re.compile(r"(?<=[A-Za-z.])\s*/$"), "", "filing token in a name"),
)


def clean_name(name) -> str:
    """A company's name as a slide shows it: no filer's state or editing token, double space or trailing comma (NAME_FIXES)."""
    t = str(name or "").strip()
    for rx, to, _ in NAME_FIXES:
        t = rx.sub(to, t)
    return t.strip()


_JOIN_WORDS = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "with", "by", "from", "is", "are", "was", "were", "its",
               "their", "this", "these", "than", "as", "be", "it"}
_DOUBLE_OK = {"had", "that", "very", "so", "no", "bye", "more", "many", "much", "far", "long"}       # doubled in ordinary English
_DOUBLED = re.compile(r"\b([A-Za-z]{2,})(\s+)\1\b", re.I)
_TEXT_FIXES = (
    (re.compile(r"\b([A-Z][A-Za-z]{0,5})\.\.(?=\s|$)"), r"\1.", "doubled full stop"),            # "Qualys, Inc..": an abbreviation's stop and the sentence's
    (re.compile(r"(?<=[A-Za-z)])\.\.(?=\s+[A-Z(])"), ".", "doubled full stop"),                 # "Inc.. Revenue": the sentence's own stop
    # deck181: a text cut by its source ("say..") loses its two dots; never an ellipsis printed in their place (deck177)
    (re.compile(r"(?<![.])\.\.(?![.])(?=\s|$)"), "", "two dots of a cut"),
    (re.compile(r"([,;:!?])(?:\s*\1)+"), r"\1", "doubled punctuation"),                         # ",,", "; ;"
    (re.compile(r"[,;:](?=\.(?:\s|$))"), "", "punctuation before a full stop"),                 # ",." and ";."
    (re.compile(r"(?<=[A-Za-z)%’'\"]) +(?=[,;:!?](?:\s|$))|(?<=[0-9]) +(?=[,;!?](?:\s|$))"), "", "space before punctuation"),   # "1 : 2" stays
    (re.compile(r"(?<=[A-Za-z)%]) +(?=\.(?:\s|$))"), "", "space before a full stop"),
    (re.compile(r"\( +"), "(", "space inside a bracket"),
    (re.compile(r"(?<=\S) +\)"), ")", "space inside a bracket"),
    (re.compile(r"(?<=[a-z]) -(?=[a-z])"), "-", "hyphen broken off its word"),                  # "aero -engines"
    (re.compile(r"(?<=[a-z])- (?=[a-z])(?!(?:and|or|to|as|than|but|nor)\b)"), "-", "hyphen broken off its word"),   # "aero- engines"; "pre- and post" stays
) + NAME_FIXES


def _undouble(m) -> str:
    word, rest = m.group(1), m.group(0)[len(m.group(1)) + len(m.group(2)):]
    low = word.lower()
    if low in _JOIN_WORDS or (rest.islower() and len(word) >= 3 and low not in _DOUBLE_OK):
        return word                      # "the the", "The the", "companies companies"; a name ("Bora Bora") and "had had" stay
    return m.group(0)


def tidy_text(text) -> tuple[str, list[str]]:
    """(the text with its mechanical defects repaired, what was repaired) (m2): a doubled word, doubled punctuation, a space before
    punctuation or inside a bracket, a hyphen broken off its word. A text with none is given back as it is; a figure, a date, a name and
    a three-dot ellipsis are never touched."""
    if not isinstance(text, str) or len(text) < 3:
        return text, []
    out, why = text, []
    got = _DOUBLED.sub(_undouble, out)
    if got != out:
        out, why = got, ["doubled word"]
    for rx, to, name in _TEXT_FIXES:
        got = rx.sub(to, out)
        if got != out:
            out = got
            why.append(name)
    return out, why


def text_flags(text) -> list[str]:
    """The mechanical defects a text holds (tidy_text's names); [] for a clean one."""
    return tidy_text(text)[1]


def untwin(text) -> tuple[str, list[str]]:
    """(the text with an immediately repeated word said once, ["repeated word"] or []) (R40, the owner's review of the live Release 39
    decks: "outside the the theme"): "the the", "Of of", "companies companies", whatever the case; a name ("Bora Bora", "R R Kabel") and
    "had had" stay (tidy_text's own rule for a doubled word). Run again on the finished pages, after the last text is fitted (layout_gate)."""
    if not isinstance(text, str) or len(text) < 3:
        return text, []
    got = _DOUBLED.sub(_undouble, text)
    return (got, ["repeated word"]) if got != text else (text, [])


_TOKENS = (
    (re.compile(r"(?:^|(?<=\s))[/\\][A-Za-z]{2,5}[/\\](?=[\s,.;:)]|$)"), "a filing token"),
    (re.compile(r"\{[^{}\n]{0,40}\}"), "a template field"),
    (re.compile(r"^\s*(?:None|none|null|nan|NaN|undefined)\s*$|(?<![.!?]\s)(?<!^)\bNone\b(?! of| is| has| shows| was| were| are)|\bnan\b|\bNaN\b"), "a missing value printed as a word"),
    (re.compile(r"\bTBD\b|\blorem\b", re.I), "placeholder text"),
)


def token_flags(text) -> list[str]:
    """What a slide's text holds that was never filled in (n1): a filing token ("/DE/"), a template field ("{name}"), a missing value
    printed as a word ("None", "nan"; "None of them…" opening a sentence is English) or placeholder text ("TBD", "lorem")."""
    t = str(text or "")
    return [why for rx, why in _TOKENS if rx.search(t)]


def slide_texts(s) -> list[str]:
    """Every text one slide prints: its title, headline, paragraphs, table cells and headings, card titles, values and lines, tiles, chart
    labels."""
    out = [s.title, s.subtitle]
    for b in s.blocks:
        out += list(b.get("paras") or []) + list(b.get("head") or []) + list(b.get("cats") or [])
        out += [r["group"] if isinstance(r, dict) else _cell_text(c) for r in b.get("rows") or [] for c in ([r] if isinstance(r, dict) else r)]
        if isinstance(b.get("title"), str):
            out.append(b["title"])
        if isinstance(b.get("how"), str):          # deck163b: a picture's plain how-to-read line, through every check of the prose
            out.append(b["how"])
        for it in b.get("items") or []:
            if isinstance(it, (tuple, list)):
                out += [str(x) for x in it]
            elif isinstance(it, dict):
                out += [it.get(k) for k in ("title", "value", "note", "text", "sub")] + list(it.get("lines") or [])
    return [str(x) for x in out if isinstance(x, str) and x]


def tidy_deck(slides: list, repair=None) -> list[dict]:
    """Every sentence, label and cell of every slide through tidy_text (m2), as whole_deck sends every figure through one formatter; the
    repairs made: [{"slide", "text" (as it was), "fixed", "why"}], logged. `repair`: another repair of the same shape (R40: untwin)."""
    import logging
    log = logging.getLogger("stratlab.deck")
    done: list[dict] = []
    repair = repair or tidy_text

    def fix(x, where):
        got, why = repair(x)
        if why:
            done.append({"slide": where, "text": x, "fixed": got, "why": ", ".join(why)})
        return got

    def cell(x, where):
        return {**x, "text": fix(x["text"], where)} if isinstance(x, dict) and isinstance(x.get("text"), str) else fix(x, where)
    for s in slides:
        t = s.title
        s.title, s.subtitle = fix(s.title, t), fix(s.subtitle, t)
        for b in s.blocks:
            if b.get("paras"):
                b["paras"] = [fix(x, t) for x in b["paras"]]
            if b.get("rows"):
                b["rows"] = [({**r, "group": fix(r["group"], t)} if "group" in r else r) if isinstance(r, dict) else [cell(x, t) for x in r]
                             for r in b["rows"]]
            if b.get("head"):
                b["head"] = [fix(x, t) for x in b["head"]]
            if b.get("cats"):
                b["cats"] = [fix(x, t) for x in b["cats"]]
            if isinstance(b.get("title"), str):
                b["title"] = fix(b["title"], t)
            if isinstance(b.get("how"), str):
                b["how"] = fix(b["how"], t)
            if b["kind"] == "stats":
                b["items"] = [tuple(fix(x, t) for x in it) if isinstance(it, tuple) else it for it in b.get("items") or []]
            elif b.get("items") and isinstance(b["items"][0], dict):
                b["items"] = [{k: ([fix(x, t) for x in val] if k == "lines" and isinstance(val, list) else fix(val, t) if isinstance(val, str) else val)
                               for k, val in it.items()} for it in b["items"]]
    for d in done:
        log.warning("deck text: repaired on %r (%s): %s", d["slide"], d["why"], d["text"])
    return done


# deck101 (the live R99 Alcoholic beverages deck: its contents row for the value chain read 'the "Other" group, outside the map's layers, is
# not ranked.', the tail of a headline whose lead part a check had dropped, the page itself left with no headline): what a part holds when the
# headline it repeated has gone, plainly
CONTENTS_PLAIN = {"The value chain": "Each layer's companies, their revenue added together, and the layer's median margins and returns.",
                  "Industry economics": "Each layer's margins, returns, growth and valuation side by side, and what moved the aggregate margin.",
                  "The theme in numbers": "Valuation, the latest quarter and price."}


def contents_after(rows: list, gone: set) -> list:
    """The contents' rows once headline parts are dropped (check_deck, _sweep): a row keeps the parts left only while its lead part is
    left, as the page's headline does (a headline that loses its lead part says nothing); else it says plainly what the part holds."""
    out = []
    for r in rows:
        if isinstance(r, dict):
            out.append(r)
            continue
        parts = str(r[1]).split("; ")
        keep = [p for p in parts if p not in gone]
        out.append([r[0], "; ".join(keep) if keep and keep[0] == parts[0] else CONTENTS_PLAIN.get(r[0], r[0]), *r[2:]])
    return out


_LAYER_LIST = re.compile(r"^(Median [^:.]{3,60} by layer: (?:[^.]|(?<=\d)\.(?=\d))*)")


OTHER_SHORT = "Other companies"


def other_shown(name: str) -> str:
    """deck171 (the owner, 11 Dec: "Other non-bank lenders (NBFCs and housing finance companies) companies"): the catch-all group's name as
    the deck prints it: "Other <theme> companies" (theme_base.other_label, the stable key every record keeps) said "Other companies" when the
    theme's name in it carries a bracket, an "&", a comma or a slash, says "companies" itself or runs past four words (32 characters); as it is
    otherwise ("Other cement companies", "Other oil and gas companies")."""
    n = str(name or "")
    m = re.match(r"^Other (.+) companies$", n)
    if not m:
        return n
    mid = m.group(1)
    return OTHER_SHORT if len(mid.split()) > 4 or len(mid) > 32 or re.search(r"[()&,/]|\bcompan", mid, re.I) else n


def other_display(v: dict) -> dict:
    """deck171: `v` with the theme's "Other" group named as the deck prints it (other_shown), the name said the same in every place of the view
    (a layer, a row, a company's layer, a note); a copy, the view's keys and records unchanged. As it is when no layer is so named."""
    from .intel.theme_base import other_label
    long_ = other_label(v.get("sector") or "")
    names = {str(x.get("layer")) for x in v.get("layers") or [] if isinstance(x, dict) and str(x.get("layer") or "").startswith("Other ")}
    names |= {long_} if any(long_ in str(r.get("layer") or "") for r in (v.get("chain") or {}).get("rows") or [] if isinstance(r, dict)) else set()
    swap = {n: other_shown(n) for n in names if other_shown(n) != n}
    if not swap:
        return v
    # each long name with its "&" form too (a table's shorter label: "NBFCs & housing finance companies")
    pairs = sorted([(a, b) for a, b in swap.items()] + [(a.replace(" and ", " & "), b) for a, b in swap.items() if " and " in a],
                   key=lambda p: -len(p[0]))

    def walk(x):
        if isinstance(x, str):
            for a, b in pairs:
                if a in x:
                    x = x.replace(a, b)
            return x
        if isinstance(x, dict):
            return {walk(k): walk(y) for k, y in x.items()}
        if isinstance(x, list):
            return [walk(y) for y in x]
        if isinstance(x, tuple):
            return tuple(walk(y) for y in x)
        return x
    return walk(v)


def layer_line_together(v: dict) -> dict:
    """deck143 (LIVE24 A: the semiconductors findings said "Fabless chip design 7.2%", a median of many small designers, while the layer's
    companies together earn 46.9% on NVIDIA's and Broadcom's revenue): in the "Median EBITDA margin by layer:" list, each layer whose margin
    together (its page's "Together (revenue-weighted)" row, shown when more than AGG_GAP points from the median) is said beside its median.
    `v` with that line; unchanged when it has no such list."""
    chain = v.get("chain") or {}
    line = str(chain.get("line") or "")
    m = _LAYER_LIST.match(line)
    if not m or not line.startswith("Median EBITDA margin by layer: "):
        return v
    head = m.group(1)
    whole_of = {b.get("layer"): b.get("ebitda_whole") for b in v.get("layers") or []}
    for r in chain.get("rows") or []:
        agg, med, name = r.get("aggregate"), r.get("ebitda"), r.get("layer")
        if agg is None or med is None or not name or abs(agg - med) <= AGG_GAP:
            continue
        pat = re.compile(r"(?<=: |; )" + re.escape(str(name)) + r" −?\d[\d.,]*%(?: \([^)]*\))?(?=; |$)")
        head = pat.sub(lambda x: f"{x.group(0)}, {_pcw(agg, whole_of.get(name))} revenue-weighted", head, count=1)
    return {**v, "chain": {**chain, "line": head + line[len(m.group(1)):]}}


def headline_parts(text: str) -> list[str]:
    """deck105 (LIVE20A-035, the live Airlines deck: "Median EBITDA margin by layer: Tour operators ... 5.5%; Hotels and resorts 27.9%. Capital
    for each ..." kept only its first layer): the "; " between the layers of a "by layer:" list is inside one clause, never a part of its own."""
    t = str(text or "")
    m = _LAYER_LIST.match(t)
    if not m:
        return t.split("; ")
    head = m.group(1)
    rest = t[len(head):]
    return [head + (rest.split("; ")[0])] + rest.split("; ")[1:]


def check_deck(slides: list) -> list[dict]:
    """The consistency check before a deck is stored (R25): every percentage, multiple, gap in points and count that a headline (a slide's
    subtitle), a finding or a question states is looked for among the figures the deck's own tables, charts and tiles show, the rows they all
    come from. A headline part or a card line with a figure that isn't there is dropped (never shipped wrong) and logged. The dropped ones."""
    import logging
    from .intel.theme_data import claim_mismatches
    if slides:
        slides[0].tidied = tidy_deck(slides)          # m2: the text's own defects repaired first, so every later check reads the repaired text
    shown = _deck_figures(slides)
    log = logging.getLogger("stratlab.deck")
    dropped = []

    def bad(text):
        return claim_mismatches(_CHECK_SKIP.sub("", text), shown)
    for s in slides[1:]:
        if s.subtitle and s.kind == "content":
            keep = []
            for part in headline_parts(s.subtitle):
                miss = bad(part)
                if miss:
                    dropped.append({"slide": s.title, "text": part, "figures": miss})
                else:
                    keep.append(part)
            s.subtitle = "; ".join(keep) if keep and keep[0] == headline_parts(s.subtitle)[0] else ""
        for b in s.blocks:
            if b["kind"] != "cards" or not (s.title in CLAIM_CARDS or any(it.get("title") == "Questions the figures raise" for it in b.get("items") or [])):
                continue
            for it in b["items"]:
                lines = []
                for ln in it.get("lines") or []:
                    miss = bad(ln) if isinstance(ln, str) else []
                    if miss:
                        dropped.append({"slide": s.title, "text": ln, "figures": miss})
                    else:
                        lines.append(ln)
                it["lines"] = lines
            b["items"] = [it for it in b["items"] if it.get("lines")]
    # R34 (GPT review of R31.7: "No listed company is shown for x."): a sentence that still holds a placeholder (a one-letter name, an
    # unfilled {field}, None, nan) is dropped, never shipped
    for s in slides[1:]:
        if s.subtitle and PLACEHOLDER.search(s.subtitle):
            dropped.append({"slide": s.title, "text": s.subtitle, "figures": ["placeholder"]})
            s.subtitle = ""
        for b in s.blocks:
            if b["kind"] == "text" and b.get("paras"):
                keep = [p for p in b["paras"] if not (isinstance(p, str) and PLACEHOLDER.search(p))]
                dropped += [{"slide": s.title, "text": p, "figures": ["placeholder"]} for p in b["paras"] if p not in keep]
                b["paras"] = keep
    gone = {d["text"] for d in dropped}
    for s in slides:                         # the contents repeat a part's headline: a dropped one goes there too
        for b in s.blocks:
            if s.title == "Contents" and b["kind"] == "table":
                b["rows"] = contents_after(b["rows"], gone)
    for d in dropped:
        log.warning("deck check: dropped a sentence on %r whose figures %s no table shows: %s", d["slide"], d["figures"], d["text"])
    return dropped


# ---------- R27: the publication gate ----------
# before a deck is stored, a checklist runs over its slides; a failing sentence or figure is dropped (never shipped) and logged, and the result
# (pass or fail per item, what was dropped) is stored with the deck and shown in Admin -> Library (the owner's outside review of the R26 decks)
CAUSE_WORDS = re.compile(r"\b(?:because|driven by|due to|owing to|thanks to|as a result of|caused by|on the back of|led by|attributable to|"
                         r"explained by|reflects?|reflecting|one-off gains?|boosted by|dragged by|weighed (?:on|down) by)\b", re.I)
# a business that buys or sells goods is a fact, not advice. n1 (the outside review of the live R33 Metals deck: "turning metal they buy into
# pipes" dropped as advice): "buy", "sell" and "accumulate" are advice only as a recommendation ("buy the stock", "a buy", "should sell",
# "accumulate on dips", "buy now"); every other use of them is a company's own trade and is read past
_TRADE_ADVICE = re.compile(
    r"\b(?:should|must|to consider|consider|a|strong|rated|rating|upgraded to|downgraded to|time to)"
    r"\s+(?:not\s+)?(?:buy|sell|accumulate)\b(?!-)"
    r"|\b(?:buy|sell|accumulate)\s+(?:(?:the|its|this|these|their|more|some|our)\s+)?(?:shares?|stocks?|stakes?|positions?|rating|calls?|signals?|"
    r"now|on (?:dips|weakness|strength|declines)|the dips?|the rally|for the long term)\b"
    r"|^\W*(?:buy|sell|accumulate)\b(?!-|s\b)", re.I)
_TRADE_VERBS = re.compile(r"\b(?:buy|sell)(?:s|ing|ers?|-?backs?)?\b|\bsold\b|\baccumulat\w*", re.I)
_BARE_SHARE = re.compile(r"\b\d+(?:\.\d+)?% of (?:the (?:theme's )?)?(?:market |combined )?value\b(?! of)", re.I)
_PERIOD = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4}\b")
_RANKING = re.compile(r"\b(?:highest|lowest|fastest|slowest)\b", re.I)
_OF_COS = re.compile(r"\b(\d[\d,]*) of (\d[\d,]*) (?:compan(?:y|ies)|banks|insurers)\b")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9⟦(†–])")
MISSING_MARKS = {"None", "none", "nan", "NaN", "N/A", "NA", "-", "—", "null"}     # printed as "–" (missing); "n/a" and "not comparable" are their own
MARKS_LINE = ("Three marks, never one: – not filed or not stored; n/a the measure doesn't apply to that kind of business; not comparable no "
              "comparable peer set.")
PEERS_ROW = ["Comparable peers", f"Same sector and accounts, then half to twice the market value, outside this theme; under {PEER_MIN}, no set",
             "Last close", "Only the company's own sector"]
NOTES_POINTER = "⟦How the figures are built⟧"
GATE_ITEMS = (("sourced", "Figures have a period, source and formula"), ("reproduce", "Headlines reproduce from the tables"),
              ("reconcile", "Counts, periods, shares and rounding reconcile"), ("classified", "Every company has a primary classification"),
              ("applicable", "Metrics pass applicability"), ("peers", "Peers pass comparability"),
              ("headline", "Headline findings pass sample and coverage"), ("marks", "Missing, n/a and not comparable are distinct"),
              ("prose", "No advice words, forecasts or unsupported causes"), ("layout", "No headline, label or sentence is cut short"))
GATE_KEEP = 20                    # dropped sentences kept with the stored result (the log has every one)


def prose_flag(text: str) -> str | None:
    """Why a line of prose can't ship (R27): an inferred cause ("because", "driven by", "one-off gain") or a word that turns a fact into advice
    or a forecast (blog_research.advice_words, the newsletters' list); None when it can. "Sells", "buyback" describe a business, not advice."""
    m = CAUSE_WORDS.search(text or "")
    if m:
        return f"cause: {m.group(0)}"
    from .blog_research import advice_words
    m = _TRADE_ADVICE.search(text or "")
    if m:
        return f"advice or forecast: {m.group(0).strip()}"
    bad = advice_words({"title": _TRADE_VERBS.sub("", text or "")})
    return f"advice or forecast: {bad}" if bad else None


def _deck_periods(slides: list) -> set:
    """Every period ("Sep 2026") the deck's tables, charts and tiles print: a sentence's period is one of these (R27)."""
    got = set()
    for s in slides:
        for b in s.blocks:
            vals = []
            if b["kind"] == "table":
                vals = list(b.get("head") or []) + [x if not isinstance(x, dict) else x.get("text") for r in b.get("rows") or [] if not isinstance(r, dict) for x in r]
            elif b["kind"] in ("hbars", "columns", "lines"):
                vals = list(b.get("cats") or []) + [b.get("title")]
            elif b["kind"] == "stats":
                vals = [x for it in b.get("items") or [] for x in (it if isinstance(it, (tuple, list)) else [])]
            for x in vals:
                got |= set(_PERIOD.findall(str(x or "")))
    return got


def reconcile_flag(text: str, counts: dict, periods: set) -> str | None:
    """Why a sentence doesn't reconcile with the deck (R27, P0): a share of value with no denominator; a count of companies considered,
    confirmed or with figures that isn't the deck's one count; a period no table, chart or tile shows. None when it reconciles."""
    if _BARE_SHARE.search(text):
        return "a share of value with no denominator"
    for pat, key in ((r"\b(\d[\d,]*) with figures\b", "with_figures"), (r"\bwith figures (\d[\d,]*)\b", "with_figures"),
                     (r"\bConsidered (\d[\d,]*)\b", "considered"), (r"\bconfirmed (\d[\d,]*)\b(?! of)", "confirmed")):
        for m in re.finditer(pat, text):
            want = counts.get(key)
            if want is not None and int(m.group(1).replace(",", "")) != want:
                return f"{key.replace('_', ' ')} {m.group(1)}, the deck's count is {want}"
    def year_on(p):                  # the period a year after: "Sep 2025" is the year-ago base of "Sep 2026"
        mon, yr = p.split()
        return f"{mon} {int(yr) + 1}"
    found = _PERIOD.findall(text)
    miss = [p for p in found if p not in periods and not (year_on(p) in periods and year_on(p) in found)]
    return f"period {miss[0]} is in no table" if miss else None


_LAYER_PAGE = re.compile(r"^Layer \d+ · (.+?)(?: \(notes\))?$")         # y57: a layer page's notes page is of the same layer
_HEAD_BOTH = re.compile(r"^(\d[\d,]*) compan(?:y|ies) \((\d[\d,]*) in the layer's calculations\)")
_HEAD_ONE = re.compile(r"^(\d[\d,]*) compan(?:y|ies), revenue")
_ROLL_OF = re.compile(r"In the layer's calculations \((\d[\d,]*) of (\d[\d,]*)\)")
_CELL_OF = re.compile(r"^(\d[\d,]*)(?: of (\d[\d,]*))?\b")


def layer_count_statements(slides: list) -> dict:
    """Every count of a layer's companies the deck states, as {layer: [((in its calculations, listed), slide title)]} (lane m1): the
    "Companies" cell of a table of layers ("14 of 17", or "15" alone: 15 listed and every one counted), a layer page's head ("17 companies
    (14 in the layer's calculations)", or "15 companies, revenue ..."), its roll ("In the layer's calculations (14 of 17)") and the
    appendix's roll ("14 of 17: ...")."""
    num = lambda x: int(str(x).replace(",", ""))          # noqa: E731
    got: dict = {}

    def say(layer, n, listed, where):
        got.setdefault(str(layer), []).append(((num(n), num(listed if listed else n)), where))
    for s in slides:
        page = _LAYER_PAGE.match(str(s.title or ""))
        if page:
            for rx in (_HEAD_BOTH, _HEAD_ONE):
                m = rx.match(str(s.subtitle or ""))
                if m:
                    say(page.group(1), m.group(2) if rx is _HEAD_BOTH else m.group(1), m.group(1), s.title)
                    break
        for b in s.blocks:
            if b["kind"] == "text" and page:
                for p in b.get("paras") or []:
                    for m in _ROLL_OF.finditer(p if isinstance(p, str) else ""):
                        say(page.group(1), m.group(1), m.group(2), s.title)
            if b["kind"] != "table" or not b.get("head") or b["head"][0] != "Layer":
                continue
            at = next((i for i, h in enumerate(b["head"]) if h in ("Companies", "In its calculations")), None)
            if at is None:
                continue
            for r in b.get("rows") or []:
                if isinstance(r, dict) or len(r) <= at:
                    continue
                cell = lambda x: str(x.get("text") if isinstance(x, dict) else x)          # noqa: E731
                m = _CELL_OF.match(cell(r[at]).strip())
                if m:
                    say(re.sub(r" \(adjacent\)$", "", cell(r[0])), m.group(1), m.group(2), s.title)      # e54: the layer, its mark apart
    return got


def layer_count_flags(slides: list) -> list[dict]:
    """What breaks "one set of records behind every count" (lane m1, the live R32 Semiconductors deck: 15 equipment companies in the
    value-chain table, 14 of 17 on the layer's page and in the appendix): a layer whose pages state two different counts without naming
    the scope. Every statement of a layer gives the same pair (in its calculations, listed); a count alone says both are that number.
    [{"layer", "slide", "text"}], [] when they agree."""
    out = []
    for layer, said in layer_count_statements(slides).items():
        pairs = {p for p, _ in said}
        if len(pairs) > 1:
            first = said[0]
            other = next(x for x in said if x[0] != first[0])
            words = lambda x: (f"{x[0][0]} of {x[0][1]}" if x[0][0] != x[0][1] else f"{x[0][0]}") + f" on “{x[1]}”"        # noqa: E731
            out.append({"layer": layer, "slide": other[1], "text": f"{layer}: {words(first)}, {words(other)}"})
    return out


def counts_flags(counts: dict) -> list[str]:
    """What breaks the order of the deck's four counts (R28, the owner's review: "confirmed 59 (of 60 checked) · with figures 60"): each is a
    subset of the one before, so with figures <= confirmed <= considered, and every calculation's count <= with figures. [] when they hold."""
    out = []
    considered, wf = counts.get("considered") or 0, counts.get("with_figures") or 0
    confirmed = counts.get("confirmed") if counts.get("confirmed") is not None else counts.get("counted")
    if confirmed is not None and confirmed > considered:
        out.append(f"confirmed {confirmed:,} above considered {considered:,}")
    if confirmed is not None and wf > confirmed:
        out.append(f"with figures {wf:,} above confirmed {confirmed:,}")
    elif wf > considered:
        out.append(f"with figures {wf:,} above considered {considered:,}")
    out += [f"{label} {k:,} above with figures {wf:,}" for label, k in counts.get("each") or [] if k > wf]
    return out


# l55 (R55, the owner's review of the live R54 decks: "160 checked ... confirmed" for 97 confirmed by their own description and 63 kept on their
# official industry): a count said "confirmed" (one undifferentiated total) instead of by evidence state
_UNSPLIT = re.compile(r"(?<![Nn]ot )(?<![Nn]ot yet )\bconfirmed (?:\(of )?\d|(?<![\d,.])\d[\d,]* (?:of the \d[\d,]* added are )?confirmed\b(?! in the theme)|"
                      r"\bconfirmed,? with (?:figures|the figure)\b|\b\d[\d,]* confirmed compan", re.I)
# the deck's statement of the members by state: "membership checked 160 of 211 (...): 97 description-verified, 63 industry-supported, 51 not checked"
_EV_SPLIT = re.compile(r"\bmembership(?: checked (\d[\d,]*) of (\d[\d,]*)(?: \((?:[^()]|\([^()]*\))*\))?)?: (\d[\d,]*) description-verified, (\d[\d,]*) "
                       r"industry-supported(?:, (\d[\d,]*) list-supported)?(?:, (\d[\d,]*) (?:whose )?own words describe other work)?, (\d[\d,]*) not checked\b")
# a part of the members said by state ("in a layer the map names (by membership evidence: 131 description-verified, ...)")
_EV_PART = re.compile(r"by membership evidence: (\d[\d,]*) description-verified, (\d[\d,]*) industry-supported(?:, (\d[\d,]*) list-supported)?"
                      r"(?:, (\d[\d,]*) (?:whose )?own words describe other work)?, (\d[\d,]*) not checked\b")


def evidence_gate_flags(slides: list, counts: dict) -> list[dict]:
    """l55 (R55): what breaks "every count of the theme's members by evidence state, the same on every page": a count said "confirmed"
    without its states (_UNSPLIT), a statement of the members by state that doesn't add up (states = checked, checked + not checked = the
    companies) or isn't the deck's one tally (reconciled_counts' `tally`), and a part (the informative layers) with more of a state than
    the whole has. [{"slide", "text", "why", "rule"}], [] when they hold."""
    num = lambda x: int(x.replace(",", "")) if x else 0          # noqa: E731
    t = counts.get("tally") or {}
    out = []
    for sl in slides:
        for txt in slide_texts(sl):
            m = _UNSPLIT.search(txt)
            if m:
                out.append({"slide": sl.title, "text": txt[:200], "why": f"a count said confirmed without its evidence states: {m.group(0)!r}", "rule": "reconcile"})
            for m in _EV_SPLIT.finditer(txt):
                chk, of, d, i, li, o, nc = (num(m.group(k)) if m.group(k) else None for k in range(1, 8))
                li, o = li or 0, o or 0
                why = ""
                if chk is not None and (d + i + li + o != chk or chk + nc != of):
                    why = f"states {d + i + li + o} of {chk} checked, {chk} + {nc} not checked of {of}"
                elif t and (d, i, li, nc) != (t["description_verified"], t["industry_code_supported"], t["list_supported"], t["membership_unverified"]):
                    why = (f"{d}/{i}/{nc} against the deck's {t['description_verified']}/{t['industry_code_supported']}/{t['membership_unverified']} "
                           "(description-verified/industry-supported/not checked)")
                if why:
                    out.append({"slide": sl.title, "text": m.group(0)[:200], "why": "evidence counts disagree: " + why, "rule": "reconcile"})
            for m in _EV_PART.finditer(txt):
                d, i, li, o, nc = (num(m.group(k)) for k in range(1, 6))
                if t and (d > t["description_verified"] or i > t["industry_code_supported"] or li > t["list_supported"] or nc > t["membership_unverified"]):
                    out.append({"slide": sl.title, "text": m.group(0)[:200], "why": "evidence counts disagree: a part with more of a state than the theme",
                                "rule": "reconcile"})
    return out


def headline_flag(text: str) -> str | None:
    """Why a ranking sentence can't headline (R27): a highest, lowest, fastest or slowest on a figure of fewer than COMPARE_MIN companies or
    under COVERAGE_MIN of its group ("N of M companies")."""
    from .intel.theme_data import COVERAGE_MIN, HEADLINE_MIN
    if not _RANKING.search(text):
        return None
    for a, b in _OF_COS.findall(text):
        n, of = int(a.replace(",", "")), int(b.replace(",", ""))
        if n < HEADLINE_MIN or n < of * COVERAGE_MIN:           # R31: one headline floor
            return f"ranked on {n} of {of}"
    return None


def layer_families(v: dict) -> dict:
    """{layer: its business-model family, "" when it has none} for the map's own layers (theme_base.by_model's `model`)."""
    return {str(x.get("layer")): ((x.get("model") or {}).get("family") or "") if isinstance(x.get("model"), dict) else ""
            for x in v.get("layers") or [] if isinstance(x, dict) and x.get("layer") and not x.get("official")}


def layers_named(text: str, names) -> list[str]:
    """The layers a sentence names, the longest names first so "Power generation" is never read inside "Renewable power generation"."""
    found, rest = [], str(text or "")
    for nm in sorted(names, key=len, reverse=True):
        rx = re.compile(r"(?<![A-Za-z0-9])" + re.escape(nm) + r"(?![A-Za-z0-9])")
        if rx.search(rest):
            found.append(nm)
            rest = rx.sub(" ", rest)
    return found


_NOT_RANKED = re.compile(r"Shown, not ranked:.*?(?:\.(?=\s|$)|$)")          # to the sentence's end ("20.0%" is no end)


def ranked_part(text: str) -> str:
    """A sentence without its "Shown, not ranked: ..." clause (R36): the layers named there are said to be outside the ranking, so they
    never count as ranked against the others."""
    return _NOT_RANKED.sub("", text or "")


def family_flag(text: str, families: dict) -> str | None:
    """Why a ranking sentence can't ship (lane m1, the live R32 Real estate and Utilities decks: contractors ranked against developers,
    equipment makers against generators): its highest, lowest, fastest or slowest names layers of different kinds of business (their
    business-model families; a layer with none beside one that has). None when it names one layer, or layers of one family."""
    text = ranked_part(text)
    if not _RANKING.search(text or ""):
        return None
    named = layers_named(text, families)
    if len(named) >= 2 and len({families[n] for n in named}) > 1:
        return "ranks layers of different kinds of business: " + ", ".join(named)
    return None


def family_sweep(slides: list, v: dict) -> list[dict]:
    """Drop every ranking that sets layers of different kinds of business against each other (family_flag): a sentence, a card line, or the
    ranking parts of a headline whose parts together name such layers (each part of "highest ROCE in A; fastest growth in B" names one)."""
    fams = layer_families(v)
    if len(set(fams.values())) < 2:
        return []
    whole = {}
    for s in slides[1:]:
        why = family_flag(s.subtitle, fams) if s.subtitle and s.kind == "content" else None
        if why:
            whole.update({part: why for part in headline_parts(s.subtitle) if _RANKING.search(part)})
    return _sweep(slides, lambda t: whole.get(t) or family_flag(t, fams), "headline", claims_only=True)


UNREAD_RANK = "a ranking of layers whose companies' ways of earning were never read"
UNREAD_KIND = "says how it earns is shown and of the layer's kind, where no way of earning was read"
_KIND_SAID = re.compile(r"how (?:it|they) earns? (?:is |are )?shown and (?:is |are )?of the layer's kind|of the layer's kind", re.I)


def unread_sweep(slides: list, v: dict) -> list[dict]:
    """gl50 (R50, the rotating review: the Biotech and Capital goods decks ranked their layers in the headline, and Capital goods said of every
    company "how it earns shown and of the layer's kind", beside the comparison basis's "no way of earning read for these companies"): when
    no layer of the map has a way of earning read, every ranking sentence naming a layer is dropped, and any text saying a company is of the
    layer's kind is listed: both fail the classification item (the pages contradict each other)."""
    fams = layer_families(v)
    if len(fams) < 2 or any(fams.values()):
        return []
    out = _sweep(slides, lambda t: UNREAD_RANK if _RANKING.search(ranked_part(t) or "") and layers_named(t, fams) else None, "classified",
                 claims_only=True)
    for s_ in slides:
        for txt in slide_texts(s_):
            if _KIND_SAID.search(txt):
                out.append({"slide": s_.title, "text": txt, "why": UNREAD_KIND, "rule": "classified"})
    return out


def _sweep(slides: list, judge, rule: str, claims_only: bool = False, text: bool = False) -> list[dict]:
    """Drop every headline part, card line (and, `text`, sentence of a text block) that `judge(text)` faults; the dropped, with the rule. A
    headline that loses its lead part says nothing (check_deck's rule); a card left with no line goes; the contents follow."""
    out = []
    for s in slides[1:]:
        if s.title == "Contents":
            continue
        if s.subtitle and s.kind == "content":
            parts, keep = headline_parts(s.subtitle), []
            for part in parts:
                why = judge(part)
                (out.append({"slide": s.title, "text": part, "why": why, "rule": rule}) if why else keep.append(part))
            s.subtitle = "; ".join(keep) if keep and keep[0] == parts[0] else ""
        for b in s.blocks:
            if b["kind"] == "cards":
                if s.title.startswith("Tailwinds and risks"):          # the AI's claims, each checked against a dated source of its own
                    continue
                if claims_only and not (s.title in CLAIM_CARDS or any(it.get("title") == "Questions the figures raise" for it in b.get("items") or [])):
                    continue
                for it in b["items"]:
                    lines = []
                    for ln in it.get("lines") or []:
                        why = judge(ln) if isinstance(ln, str) else None
                        (out.append({"slide": s.title, "text": ln, "why": why, "rule": rule}) if why else lines.append(ln))
                    it["lines"] = lines
                b["items"] = [it for it in b["items"] if it.get("lines")]
            elif b["kind"] == "text" and text:
                paras = []
                for para in b.get("paras") or []:
                    keep = []
                    for sent in _SENT.split(para):
                        why = judge(sent)
                        (out.append({"slide": s.title, "text": sent, "why": why, "rule": rule}) if why else keep.append(sent))
                    if keep:
                        paras.append(" ".join(keep))
                b["paras"] = paras
    gone = {d["text"] for d in out}
    for s in slides:
        if s.title == "Contents":
            for b in s.blocks:
                if b["kind"] == "table":
                    b["rows"] = contents_after(b["rows"], gone)
    return out


def _marks(slides: list) -> list[dict]:
    """Every missing figure printed as "–" (R27): a cell that says "None", "N/A", "-" is made "–"; "n/a" (doesn't apply) and "not comparable"
    stay their own. The cells changed."""
    out = []
    for s in slides:
        for b in s.blocks:
            if b["kind"] != "table":
                continue
            for r in b.get("rows") or []:
                if isinstance(r, dict):
                    continue
                for i, x in enumerate(r):
                    if isinstance(x, str) and x.strip() in MISSING_MARKS:
                        out.append({"slide": s.title, "text": f"{r[0]}: {x!r} printed as –", "why": "an unclear mark", "rule": "marks"})
                        r[i] = "–"
    return out


def provenance_flags(slides: list, v: dict) -> list[dict]:
    """R48 (the outside review of the live R46 decks, P2: "every provenance reference resolves, every required appendix row renders"): what
    the finished pages leave out of the figures' provenance. Each checked figure (theme_data.figure_states: verified, not reconciled,
    invalid) has its row on the "Figure sources" pages, once; each data-confidence row that names checked figures points to those pages; each
    comparison the deck records (the "Comparison basis" page) has a row for every layer it compares, with its companies. Each {"slide",
    "text", "why", "rule": "sourced"}."""
    out = []
    recs = source_records(v.get("checks") or {})
    printed, slides = slides, with_held(slides)          # deck89 round 2: the records kept with the deck are read as when they were printed
    tabs = lambda title: [r for s_ in slides if s_.title == title or s_.title.startswith(title + " (") for b in s_.blocks if b["kind"] == "table"   # noqa: E731
                          for r in b.get("rows") or [] if not isinstance(r, dict)]
    src = tabs(SOURCES_TITLE)
    for x in recs:
        word = HELD_WORDS.get(x["key"], x["key"])
        hits = [r for r in src if f"({x.get('symbol')})" in _cell_text(r[0]) and _cell_text(r[1]).lower().startswith(word.lower())]
        if len(hits) != 1:
            out.append({"slide": SOURCES_TITLE, "text": f"{x.get('name')} ({x.get('symbol')}), {word}",
                        "why": "a checked figure with no source row" if not hits else "a checked figure's source row printed twice", "rule": "sourced"})
    # deck89: the checks' table is in the appendix's "Method and coverage" (found by its heading, wherever it runs)
    conf = [r for s_ in slides for b in s_.blocks if b["kind"] == "table" and b.get("head") == CONF_HEAD for r in b.get("rows") or [] if not isinstance(r, dict)]
    at = next((f"p. {i}" for i, s_ in enumerate(slides, 1) if s_.title.startswith(SOURCES_TITLE)), None)      # once the references are set
    for r in conf:
        said = _cell_text(r[1])
        if _cell_text(r[0]) in ("Verified figures", "Net above EBITDA margin", "Net margin not reconciled", "Figure checks") and \
                f"⟦{SOURCES_TITLE}⟧" not in said and not (at and re.search(rf"\b{re.escape(at)}\b", said)) and f": {THEME_PAGE}" not in said and f": {RECORDS}" not in said:
            out.append({"slide": RECORDS_TITLE, "text": _cell_text(r[0]), "why": "checked figures named with no reference to their source rows", "rule": "sourced"})
    # deck89 round 2: each figure verified from its filed statement lines carries the mark on its row of the companies' table, and a not
    # reconciled net margin its †, wherever the table shows that company and figure
    for s_ in printed:
        if not s_.title.startswith("Every company's figures"):
            continue
        for b in s_.blocks:
            if b["kind"] != "table" or not b.get("syms"):
                continue
            at = {sym: r for sym, r in zip(b["syms"], b.get("rows") or [])}
            for x in recs:
                lab, r = FIG_LABEL.get(x.get("key")), at.get(x.get("symbol"))
                if r is None or isinstance(r, dict) or lab not in (b.get("head") or []):
                    continue
                cell = _cell_text(r[b["head"].index(lab)])
                want = (VERIFIED_MARK, GAIN) if x.get("state") == "verified_extreme" else (ONE_OFF,) if x.get("state") == "unverified_extreme" and x.get("key") == "net" else ()
                if want and cell not in ("", "–") and not any(w in cell for w in want):
                    out.append({"slide": s_.title, "text": f"{x.get('name')} ({x.get('symbol')}), {HELD_WORDS.get(x['key'], x['key'])}: {cell}",
                                "why": "a checked figure printed without its mark", "rule": "sourced"})
    # and the deck says where every check, source line and comparison is, when it has any of them
    if (recs or v.get("comparisons")) and len(printed) > 2 and not any(POINTER_LINE in t for x in printed for t in slide_texts(x)):
        out.append({"slide": METHOD_TITLE, "text": POINTER_LINE, "why": "the checks and sources kept off the deck with nothing saying where", "rule": "sourced"})
    cmp_ = tabs(COMPARE_TITLE)
    for b in v.get("comparisons") or []:
        for g in b.get("groups") or []:
            if not any(_cell_text(r[0]) == g["layer"] and _cell_text(r[-1]) not in ("", "not stored") for r in cmp_):      # ex49: one table a comparison
                out.append({"slide": COMPARE_TITLE, "text": f"{b.get('metric')}: {g['layer']}", "why": "a compared layer with no row of its companies",
                            "rule": "sourced"})
    return out


def _unsourced(slides: list) -> list[dict]:
    """Every figure the deck shows has its period, source and formula on the notes page (R27): a figure with no full note has its table column
    dropped, never shipped bare. The columns dropped."""
    keys = shown_metrics(slides)
    noted = {}
    for k in keys:
        rows = metric_note_rows([k])
        noted[k] = bool(rows) and all(str(x or "").strip() for x in rows[0][:3])
    bad = {k for k, ok in noted.items() if not ok}
    out = []
    if not bad:
        return out
    for s in slides:
        for b in s.blocks:
            if b["kind"] != "table":
                continue
            cols = [i for i, h in enumerate(b.get("head") or []) if i and _NOTE_LABELS.get(str(h)) in bad]
            for i in reversed(cols):
                out.append({"slide": s.title, "text": f"column {b['head'][i]}", "why": "no period, source or formula on the notes page", "rule": "sourced"})
                b["head"] = b["head"][:i] + b["head"][i + 1:]
                b["widths"] = b["widths"][:i] + b["widths"][i + 1:]
                if b.get("numeric"):
                    b["numeric"] = b["numeric"][:i] + b["numeric"][i + 1:]
                b["rows"] = [r if isinstance(r, dict) else r[:i] + r[i + 1:] for r in b.get("rows") or []]
    return out


def _shorter(text: str) -> str | None:
    """The text one whole part shorter: without its last sentence, else without its last "; " clause. None when it is one clause."""
    t = str(text).rstrip("… ").rstrip()
    parts = _SENT.split(t)
    if len(parts) > 1:
        return " ".join(parts[:-1])
    if "; " in t:
        head = t[:t.rfind("; ")].rstrip(" ,;:")
        return head + ("." if t.endswith(".") and not head.endswith(".") else "")
    # n1 (the outside review of the live R33 decks: three findings cards still ended "…, 7…"): one clause still too long loses its last
    # part, joined by ", " or " and " right after a bracket or a figure ("(13.5%) and slowest in…", "4.1%, a gap of…"), outside any
    # bracket and before a small word (never inside a name: "Chlor-alkali, soda ash and bulk inorganics"), keeping at least half of itself
    depth, cut = 0, None
    for i, ch in enumerate(t):
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and i >= len(t) // 2 and i and (t[i - 1] in ")%x" or t[i - 1].isdigit()) and (t.startswith(", ", i) or t.startswith(" and ", i)):
            nxt = t[i:].lstrip(", ").removeprefix("and ").lstrip()
            if nxt[:1].islower():
                cut = i
    if cut is not None and cut >= 24:
        head = t[:cut].rstrip(" ,;:")
        return head + ("." if t.endswith(".") and not head.endswith(".") else "")
    return None


def _origin(sl, text: str) -> tuple:
    """Where on the slide a text the layout check names was planned: ("headline",), ("para", block, i), ("line", block, card, i),
    ("cell", block, row, column), ("label",) (a title, a name on a chart, a tile's label, a table's heading), or ("other",)."""
    if text == sl.subtitle and sl.kind == "content":
        return ("headline",)
    if text == sl.title:
        return ("label",)
    for b in sl.blocks:
        if b["kind"] == "text":
            for i, para in enumerate(b.get("paras") or []):
                if str(para) == text:
                    return ("para", b, i)
        elif b["kind"] == "cards":
            for it in b.get("items") or []:
                for i, ln in enumerate(it.get("lines") or []):
                    if text in (str(ln), "• " + str(ln)):
                        return ("line", b, it, i)
                if text in (it.get("title"), it.get("value")):
                    return ("label",)
        elif b["kind"] == "table":
            for i, r in enumerate(b.get("rows") or []):
                for c, x in enumerate(() if isinstance(r, dict) else r):
                    if isinstance(x, str) and x == text:
                        return ("cell", b, i, c)
            if any(text == _cell_text(x) for r in b.get("rows") or [] for x in ([r["group"]] if isinstance(r, dict) else r)) or text in map(str, b.get("head") or []):
                return ("label",)
        elif b["kind"] == "stats":
            if any(text == str(x) for it in b.get("items") or [] for x in it[:2]):
                return ("label",)
        if text in map(str, b.get("cats") or []) or text == b.get("title"):
            return ("label",)
    return ("other",)


def fit_slide(sl) -> tuple[list[dict], list[dict]]:
    """One slide re-fitted so nothing on it is cut (R35): the layout check (probe) is run, and what it finds is put right the mildest way
    that works. A headline is set smaller by the page itself (headline_size); one still too long, a note or a card's line loses whole
    parts from its end (a sentence, then a "; " clause, then a card's last line), never part of a word or a sentence. What was changed,
    and what could not be put right (a label no shorter form of which fits, a word broken across lines, rows left off): (refit, failed),
    each {"slide", "text", "why", "rule": "layout"}."""
    refit, failed, done = [], [], set()

    def said(why, text, to):
        to.append({"slide": sl.title, "text": str(text), "why": why, "rule": "layout"})

    def still(text):                                 # whether the page still cuts this text
        return any(f["kind"] == "cut" and f["text"] in (text, "• " + text) for f in probe(sl))

    def whole(get, put, why):                        # the text one part shorter at a time until the page shows all of it
        first = cur = get()
        while True:
            cur = _shorter(cur)
            if cur is None:
                put(first)
                return False
            put(cur)
            if not still(cur):
                said(why, first, refit)
                return True
    if sl.subtitle and sl.kind == "content" and headline_size(sl.subtitle) < 14:
        said(f"headline set at {headline_size(sl.subtitle):g} pt to fit its lines", sl.subtitle, refit)
    for _ in range(40):
        f = next((x for x in probe(sl) if (x["kind"], x["text"]) not in done), None)
        if f is None:
            break
        kind, text, shown = f["kind"], f["text"], f["shown"]
        done.add((kind, text))
        o = _origin(sl, text)
        if kind == "rows":
            said("rows left off the slide", text, failed)
        elif kind == "overflow":
            said("a table's rows run past its box", text, failed)
        elif kind == "broken":
            said("a word broken across two lines", text, failed)
        elif kind == "source":                       # cut before it reached the page (a long description): only a joining word at its end is put right
            fixed = _no_joiner(text[:-1]) + "…"
            if fixed != text and o[0] == "para":
                o[1]["paras"][o[2]] = fixed
                said("ended on a joining word", text, refit)
            elif fixed != text and o[0] == "line":
                o[2]["lines"][o[3]] = fixed
                said("ended on a joining word", text, refit)
            elif fixed != text and o[0] == "cell":
                o[1]["rows"][o[2]][o[3]] = fixed
                said("ended on a joining word", text, refit)
            elif o[0] == "headline" and not whole(lambda: sl.subtitle, lambda t: setattr(sl, "subtitle", t), "a headline's cut clause left off"):
                said("a headline ending in an ellipsis", text, failed)
            elif o[0] != "headline":
                # deck171 (the owner, 11 Dec: "What it does …: These companies lend against commercial vehicles … on the secured…"): a text cut
                # before it reached the page shows its ellipsis all the same; the layout check repaired only a joining word and passed it
                said("an ellipsis on the page (cut before it was laid out)", text, failed)
        elif kind == "ellipsis":
            said("an ellipsis on the page", text, failed)
        elif kind == "overlap":
            said("two labels drawn over each other", text, failed)
        elif o[0] == "headline":
            if kind == "trimmed" and shown:
                sl.subtitle = shown
                said("a headline's last sentence left off to fit", text, refit)
            elif not whole(lambda: sl.subtitle, lambda t: setattr(sl, "subtitle", t), "a headline's last clause left off to fit"):
                said("a headline cut with an ellipsis", text, failed)
        elif o[0] == "para":
            b, i = o[1], o[2]
            if kind == "trimmed":
                b["paras"] = b["paras"][:i] + ([shown] if shown else []) + b["paras"][i + 1:]
                said("its last sentences left off to fit" if shown else "a paragraph left off to fit", text, refit)
            elif not whole(lambda: b["paras"][i], lambda t: b["paras"].__setitem__(i, t), "its last part left off to fit"):
                said("a sentence cut with an ellipsis", text, failed)
        elif o[0] == "line":
            it, i = o[2], o[3]
            if kind == "trimmed":
                keep = shown[2:] if shown.startswith("• ") and not str(it["lines"][i]).startswith("• ") else shown
                it["lines"] = it["lines"][:i] + ([keep] if keep else []) + it["lines"][i + 1:]
                said("its last sentences left off to fit" if keep else "a card's line left off to fit", text, refit)
            elif whole(lambda: it["lines"][i], lambda t: it["lines"].__setitem__(i, t), "its last part left off to fit"):
                pass
            elif len(it["lines"]) > 1:               # R21's rule: a card's last line gives way, whole
                gone = it["lines"].pop()
                done.discard((kind, text))
                said("a card's last line left off to fit", gone, refit)
            else:
                said("a sentence cut with an ellipsis", text, failed)
        elif kind == "cut":
            said("cut with an ellipsis" + (f": {shown}" if shown else ""), text, failed)
        # a title or a label "trimmed" to its whole sentences, and a footer or a legend: nothing is cut mid-sentence, nothing to list
    return refit, failed


_PAGED = re.compile(r"^(.*) \((\d+) of (\d+)\)$")
_DECLARED = re.compile(r"^(\d[\d,]*) (?:[a-z]+ )?(layers?|compan(?:y|ies)|banks?|insurers?)\b")


def _block_shows(b: dict) -> bool:
    """Whether a block puts anything on its page (a table a data row, a text a sentence, a chart a bar)."""
    k = b["kind"]
    if k == "table":
        return any(not isinstance(r, dict) for r in b.get("rows") or [])
    if k == "text":
        return any(str(p).strip() for p in b.get("paras") or [])
    if k in ("cards", "stats", "flow"):
        return bool(b.get("items"))
    if k in ("hbars", "columns", "lines", "stack"):
        return bool(b.get("cats")) or bool(b.get("series"))
    return True


MIN_POINTS = 4                 # LIVE6-008: a line chart needs this many points (the live p.19 drew a "weekly" trend through 2)
_DASHY = re.compile(r"^(?:–|-|n/a|not comparable)?(?: \(\d[\d,]*(?: of \d[\d,]*)?\))?$")
MOSTLY_EMPTY = 0.75           # a table this share of whose figure cells are dashes says too little to keep


def _dashy(v) -> bool:
    return bool(_DASHY.match(_cell_text(v).strip()))


def _points(b: dict) -> int:
    """How many points a line chart draws: the categories where any series has a value."""
    series = b.get("series") or []
    return sum(1 for i in range(len(b.get("cats") or [])) if any(i < len(x[1]) and x[1][i] is not None for x in series))


def _lists(b: dict) -> bool:
    """Whether a table is a list of companies or layers (its rows are what a page's counts are made of: never thinned here)."""
    return bool(b.get("head")) and _cell_text(b["head"][0]).split(":")[0] in ("Company", "Layer", "Part", "Kind", "Date", "Filed", "Ex-date")


def tidy_tables(slides: list) -> list[dict]:
    """LIVE6-008 (the live R34 Cybersecurity deck: a table cut off its card beside a "weekly" line through 2 points, rows of "– (2)", a
    table mostly dashes): on every content page a line chart through fewer than MIN_POINTS points is dropped and the table or cards beside
    it take the page's width; a measure table's row with no figure is dropped; a measure table MOSTLY_EMPTY dashes is replaced by a line
    that says so. Tables that list companies or layers keep every row (the page's counts are made of them). Returns what was changed."""
    done = []
    for s in slides:
        if s.kind != "content":
            continue
        for b in [b for b in s.blocks if b["kind"] == "lines" and _points(b) < MIN_POINTS]:
            s.blocks.remove(b)
            done.append({"slide": s.title, "why": f"a line through {_points(b)} points dropped"})
            for o in s.blocks:
                x, y, w, h = o["box"]
                if o["kind"] in ("table", "cards", "text") and x + w <= b["box"][0] + 0.01 and abs(x - M) < 0.01:
                    o["box"] = (M, y, CW, h)
        for i, b in enumerate(list(s.blocks)):
            if b["kind"] != "table" or _lists(b) or "Slide" in (b.get("head") or []):
                continue
            rows = [r for r in b.get("rows") or [] if isinstance(r, dict) or not all(_dashy(c) for c in r[1:])]
            if len(rows) < len(b.get("rows") or []):
                done.append({"slide": s.title, "why": f"{len(b['rows']) - len(rows)} row(s) with no figure dropped"})
                b["rows"] = rows
            cells = [c for r in rows if not isinstance(r, dict) for c in r[1:] if _cell_text(c).strip()]
            if len([r for r in rows if not isinstance(r, dict)]) >= 2 and cells and sum(map(_dashy, cells)) / len(cells) >= MOSTLY_EMPTY:
                x, y, w, h = b["box"]
                names = ", ".join(_cell_text(r[0]) for r in rows if not isinstance(r, dict))
                s.blocks[s.blocks.index(b)] = {"kind": "text", "box": (x, y, w, 0.6), "size": BODY_MIN, "floor": BODY_MIN, "color": MUTED,
                                               "paras": [clip(f"Left out here, as most of their figures aren't stored yet: {names}.", BODY_MIN, w, 2)]}
                done.append({"slide": s.title, "why": "a table mostly dashes replaced by a line"})
    return done


def complete_flags(slides: list) -> list[dict]:
    """What the finished pages leave out (n1, the outside review of the live R33 decks: Retail's appendix said 3 layers had companies left
    out and its pages named 2 over a table with no row; Real Estate's first roll page was an empty table): a table page that prints no data
    row, a content page with nothing on it, a run of pages "(k of n)" with a page missing, a heading's count ("3 layers with…", "97
    confirmed companies with figures, one row each") that the rows across its pages don't make, and a row printed twice. Each
    {"slide", "text", "why", "rule"}: "layout" for a page, "reconcile" for a count."""
    out = []

    def flag(s, text, why, rule="layout"):
        out.append({"slide": s.title, "text": text, "why": why, "rule": rule})
    runs: dict = {}
    for s in slides:
        if s.kind != "content":
            continue
        if s.blocks and not any(_block_shows(b) for b in s.blocks):          # its blocks all empty (a headline alone is a page's own choice)
            flag(s, s.title, "a page with nothing on it")
        for b in s.blocks:
            if b["kind"] == "lines" and _points(b) < MIN_POINTS:        # LIVE6-008
                flag(s, b.get("title") or s.title, f"a line chart through {_points(b)} points")
            if b["kind"] != "table":
                continue
            x, y, w, h = b["box"]
            lay = table_layout(b, w, h)
            if not any(not isinstance(r, dict) for r in lay["rows"]):
                flag(s, s.title, "a table page that prints no data row")
            data = [r for r in b.get("rows") or [] if not isinstance(r, dict)]
            if not _lists(b) and len(data) >= 2 and sum(_dashy(c) for r in data for c in r[1:]) >= MOSTLY_EMPTY * sum(len(r) - 1 for r in data):
                flag(s, s.title, "a table mostly dashes")
        tabs_ = [b for b in s.blocks if b["kind"] == "table"]
        if len(tabs_) == 1 and not [b for b in s.blocks if b["kind"] not in ("table", "text")] and not _PAGED.match(s.title or "") and "Appendix" not in (s.eyebrow or "") \
                and len([r for r in tabs_[0].get("rows") or [] if not isinstance(r, dict)]) == 1:
            flag(s, s.title, "a page for a table of one row")           # LIVE6-008: one row joins another page
        m = _PAGED.match(s.title or "")
        base, k, n = (m.group(1), int(m.group(2)), int(m.group(3))) if m else (s.title, 1, 1)
        if any(b["kind"] == "table" for b in s.blocks) or m:          # deck89: a numbered page with no table (cards) is still one of its run
            runs.setdefault(base, []).append((k, n, s))
    for base, pages in runs.items():
        ks, ns = [k for k, _, _ in pages], {n for _, n, _ in pages}
        if len(ns) > 1 or sorted(ks) != list(range(1, max(ns) + 1)):
            flag(pages[0][2], base, f"its pages run {', '.join(f'{k} of {n}' for k, n, _ in pages)}")
        tabs = [b for _, _, s in pages for b in s.blocks if b["kind"] == "table"]
        if len(tabs) != len(pages):              # a run's count is of its one table across its pages
            continue
        data = [r for b in tabs for r in b.get("rows") or [] if not isinstance(r, dict)]
        seen = set()
        for r in data:
            key = tuple(_cell_text(c) for c in r)
            if key in seen and len(key) > 2:
                flag(pages[0][2], " | ".join(key)[:160], "a row printed twice", "reconcile")
            seen.add(key)
        said = pages[0][2].subtitle or ""
        d = _DECLARED.match(said)
        if not d:
            continue
        want, what = int(d.group(1).replace(",", "")), d.group(2)
        head = tabs[0].get("head") or []
        if what.startswith("layer") and head and head[0] == "Layer":
            got = len({_cell_text(r[0]).removesuffix(ROLL_MORE) for r in data} - {""})        # d1: a layer said on its first row only
        elif "one row each" in said:
            got = len(data)
        else:
            continue
        if got != want:
            flag(pages[0][2], said, f"says {want} {what}, its pages show {got}", "reconcile")
    return out


def prose_note(tidied: list[dict]) -> str:
    """The prose item's note: how many texts were repaired, and how many of them held a repeated word (R40)."""
    twins = sum(1 for d in tidied if "doubled word" in d.get("why", "") or "repeated word" in d.get("why", ""))
    return f"{_n(len(tidied), 'text repair')} (doubled words, punctuation, hyphens)" + (f"; {_n(twins, 'repeated word')} said once" if twins else "")


LAYER_TABLES = ("The value chain by layer", "Layers side by side")


def empty_flags(slides: list, near_empty: bool = True) -> list[dict]:
    """deck181 (RC8, RC11, the review of 22 live decks): a layer's row of the value chain's or the layers' table with a dash in every figure
    cell ("Makers of their own products  2  –  –  –"), a tag chip past its card's edge, and (`near_empty`, the analysis deck) a page of a
    table of one or two rows filling less than SHORT_FILL of it (one dated update, one company's operating figure, an appendix page of one
    row), each a layout failure."""
    out = []
    for s in slides:
        if s.kind != "content" or s.title in ("Contents",):
            continue
        if s.title.startswith(LAYER_TABLES):
            for b in s.blocks:
                if b["kind"] == "table":
                    for r in b.get("rows") or []:
                        if isinstance(r, list) and all_dash(r):
                            out.append({"rule": "layout", "slide": s.title, "text": str(r[0]), "why": "a layer's row of dashes"})
        for b in s.blocks:              # deck181: no tag chip past its card's edge
            if b["kind"] == "flow":
                for it, _px, _py, pw, _ph in flow_layout(b):
                    for lab in chip_overflow(it.get("tags") or [], pw):
                        out.append({"rule": "layout", "slide": s.title, "text": lab, "why": "a tag chip past its card's edge"})
        # a page of tables only (and its notes) whose rows are one or two: what the review found near-empty (one dated update, one
        # company's operating figure, an appendix page of one row); a page of cards or a chart is drawn so by design
        tabs_ = [b for b in s.blocks if b["kind"] == "table"]
        rows_n = sum(1 for b in tabs_ for r in b.get("rows") or [] if isinstance(r, list))
        if near_empty and tabs_ and all(b["kind"] in ("table", "text") for b in s.blocks) and rows_n <= 2 and body_fill(s) < SHORT_FILL:
            out.append({"rule": "layout", "slide": s.title, "text": s.subtitle or s.title, "why": f"a near-empty page ({body_fill(s):.0%} of it filled)"})
    return out


def layout_gate(slides: list, near_empty: bool = False) -> dict:
    """The publication gate's layout item (R35), run on the finished pages (after the page references and whole figures are set, so each
    text is as long as it will print): every slide is re-fitted (fit_slide), each change logged, and what could not be put right fails
    the item. {"refit": [...], "failed": [...]}."""
    import logging
    log = logging.getLogger("stratlab.deck")
    refit, failed = [], []
    for sl in slides:
        a, b = fit_slide(sl)
        refit += a
        failed += b
    # R40: a word repeated by a text fitted or filled in since the text was repaired is said once before the deck is stored
    twins = tidy_deck(slides, untwin) if slides else []
    if twins:
        slides[0].tidied = list(getattr(slides[0], "tidied", None) or []) + twins
    failed += complete_flags(slides)          # n1: and nothing the pages declare is missing from them
    failed += empty_flags(slides, near_empty)  # deck181: no layer's row of dashes or chip past its card; a deck's: no near-empty page
    failed += complete_flags(held(slides))    # deck89 round 2: nor from the records kept with the deck, as when they were printed
    for d in refit:
        log.info("deck layout: re-fitted on %r (%s): %s", d["slide"], d["why"], d["text"][:200])
    for d in failed:
        log.warning("deck gate: %s: on %r (%s): %s", d["rule"], d["slide"], d["why"], d["text"][:200])
    return {"refit": refit, "failed": failed, "twins": twins}


def with_layout(gate: dict, lay: dict) -> dict:
    """The gate's result with its layout item filled from the finished pages (layout_gate): what failed counts as dropped, what was
    re-fitted is kept beside it ("refit", "refit_n")."""
    cut = lambda d: {"rule": d["rule"], "slide": d["slide"], "text": str(d["text"])[:200], "why": str(d.get("why") or "")[:120]}      # noqa: E731
    of = lambda key: [d for d in lay["failed"] if d["rule"] == key or (key == "layout" and d["rule"] not in ids)]      # noqa: E731
    ids = {x["id"] for x in gate["items"]}
    items = [({**x, "ok": not of("layout"), "dropped": len(of("layout")),
               "note": f"{_n(len(lay['refit']), 'text')} re-fitted to show whole" if lay["refit"] else ""} if x["id"] == "layout"
              else {**x, "ok": False, "dropped": x["dropped"] + len(of(x["id"]))} if of(x["id"]) else x) for x in gate["items"]]
    if lay.get("twins"):          # R40: the repeated words said once on the finished pages counted with the text's other repairs
        items = [{**x, "note": prose_note(lay["all_tidied"])} if x["id"] == "prose" else x for x in items]
    dropped = (list(gate.get("dropped") or []) + [cut(d) for d in lay["failed"]])[:GATE_KEEP]
    return {**gate, "items": items, "passed": sum(1 for x in items if x["ok"]), "dropped": dropped,
            "dropped_n": (gate.get("dropped_n") or 0) + len(lay["failed"]), "refit": [cut(d) for d in lay["refit"][:GATE_KEEP]], "refit_n": len(lay["refit"])}


def publication_gate(slides: list, v: dict, reproduced: list | None = None) -> dict:
    """The checklist run before a deck is stored (R27): each item passes or fails, and what failed is dropped from the deck (a sentence, a card
    line, a table column), logged and listed here. `reproduced`: check_deck's dropped (R25). Items that need a later release's data (a primary
    classification per company, metric applicability) pass with a note until the data is there. {"passed", "items": [...], "dropped": [...]}."""
    import logging
    log = logging.getLogger("stratlab.deck")
    cov = coverage(v)
    counts = reconciled_counts(v, cov)
    printed, slides = slides, with_held(slides)       # deck89 round 2: the records kept with the deck are checked as when they were printed
    periods = _deck_periods(slides)
    fixed = {"considered": counts["considered"], "with_figures": counts["with_figures"], "confirmed": counts["confirmed"]}
    dropped = {k: [] for k, _ in GATE_ITEMS}
    dropped["sourced"] = _unsourced(slides)
    dropped["sourced"] += provenance_flags(slides, v)        # R48: every checked figure's source row and every comparison's rows are there
    dropped["reproduce"] = [{**d, "why": "figures no table shows: " + ", ".join(d.get("figures") or []), "rule": "reproduce"} for d in reproduced or []]
    dropped["reconcile"] = _sweep(slides, lambda t: reconcile_flag(t, fixed, periods), "reconcile", claims_only=True)
    # R28: the four counts nest (with figures within confirmed within considered; each calculation within with figures): a count that
    # doesn't fails the item, whatever the sentences say
    dropped["reconcile"] += [{"slide": "", "text": f"the four counts: {x}", "why": "a count above the one it is part of", "rule": "reconcile"}
                             for x in counts_flags(counts)]
    # l55 (R55): every count of the members by evidence state, never one "confirmed" total, and the same states on every page
    dropped["reconcile"] += evidence_gate_flags(slides, counts)
    # lane m1: a layer's counts are one set of records: two pages that state different totals for it, the scope not named, fail the item
    dropped["reconcile"] += [{"slide": x["slide"], "text": f"layer counts: {x['text']}", "why": "two counts of one layer with no scope named",
                              "rule": "reconcile"} for x in layer_count_flags(slides)]
    # R30: the coverage table (count, market value, each figure, each layer) reconciles, on the page and with the members
    # e54: a coverage table continued on the next page is one table: its rows are checked together
    cov_rows, cov_at = [], ""
    for s_ in slides:
        for b in s_.blocks:
            if b["kind"] == "table" and b.get("head") == COVERAGE_HEAD:
                cov_rows += list(b.get("rows") or [])
                cov_at = cov_at or s_.title
    if cov_at:
        dropped["reconcile"] += [{"slide": cov_at, "text": f"coverage: {x}", "why": "coverage does not reconcile", "rule": "reconcile"}
                                 for x in coverage_table_flags(cov_rows, v, cov)]
    # R29 (P0): every stated share of market value is reproduced from the members (value_share); one that isn't is dropped, the cover's too
    dropped["reconcile"] += _sweep(slides, lambda t: share_flag(t, v), "reconcile", text=True)
    for b in (slides[0].blocks if slides else []):
        if b["kind"] == "stats":
            items = []
            for it in b.get("items") or []:
                why = share_flag(" ".join(str(x) for x in it[1:]), v) if isinstance(it, tuple) else None
                if why:
                    dropped["reconcile"].append({"slide": slides[0].title, "text": " ".join(str(x) for x in it), "why": why, "rule": "reconcile"})
                    it = (it[0], it[1], "")
                items.append(it)
            b["items"] = items
    dropped["headline"] = _sweep(slides, headline_flag, "headline", claims_only=True)
    dropped["headline"] += family_sweep(slides, v)           # lane m1: no ranking across layers of different kinds of business
    dropped["prose"] = _sweep(slides, prose_flag, "prose", text=True)
    dropped["marks"] = _marks(slides)
    notes = {}
    # every company of a layer that carries revenue models (R27, theme_base.by_model) has one, or is left out of its layer's figures
    # ("model_out"); an unknown model inside the figures is listed. Layers of the theme's own "Other" group are never compared.
    rows = [c for b in v.get("layers") or [] if isinstance(b, dict) and not b.get("official") for c in b.get("companies") or [] if isinstance(c, dict)]
    modelled = [c for c in rows if "model" in c]
    if modelled:
        missing = [c.get("name") or c.get("symbol") for c in modelled if not c.get("model") and not c.get("model_out")]
        if missing:
            dropped["classified"] = [{"slide": "", "text": f"{x}: no primary classification, in its layer's figures", "why": "unclassified", "rule": "classified"}
                                     for x in missing]
        notes["classified"] = f"{len(modelled) - len(missing)} of {len(modelled)} companies with a primary way of earning or left out of figures"
    else:
        notes["classified"] = "No way of earning read for this deck's companies: its layers are shown, never ranked"
    dropped["classified"] = (dropped.get("classified") or []) + unread_sweep(slides, v)
    # each sector figure carries its four states (R27, metric_registry via sector_metrics.section): applies / unavailable / n/a / not comparable
    # R29: the dive's sector figures are at sections.sector (the gate read sections.sector.sector, so it never saw them); a family with none
    # read yet (still being read) has no figure to check
    fams = {k: f for k, f in ((((v.get("sections") or {}).get("sector") or {}).get("families") or {})).items() if isinstance(f, dict) and f.get("keys")}
    fams.update(ops_families(v))            # m53: each sector profile's operating measures, in the same four states
    if any(f.get("states") for f in fams.values()):
        notes["applicable"] = "Sector figures carry their applicability and four states"
    elif fams:
        dropped["applicable"] = [{"slide": "", "text": "sector figures without applicability states", "why": "no states", "rule": "applicable"}]
    else:
        notes["applicable"] = "No sector figures in this deck"
    peers = dated_peers(v)       # R34 (GPT review of R31.9: a peer median moved between runs a day apart); R35: set before the slides are written
    wide = sum((x.get("sets") or {}).get("market", 0) for x in peers.values() if isinstance(x, dict))
    if wide:
        dropped["peers"] = [{"slide": "Valuation", "text": f"{wide} figures set against the whole market", "why": "not comparable", "rule": "peers"}]
    none = max([(x.get("none") or 0) for x in peers.values() if isinstance(x, dict)] or [0])
    if none:
        notes["peers"] = f"{_n(none, 'company', 'companies')} with no comparable peer set, counted and left out"
    notes["layout"] = "Checked on the finished pages"           # R35: layout_gate, once the page references are set (theme_plan)
    # m2: what tidy_deck repaired (a doubled word, doubled or spaced punctuation, a broken hyphen) is counted here; a defect that is still
    # in a sentence after the repair fails the prose item and the sentence is listed
    tidied = getattr(slides[0], "tidied", None) if slides else None
    if tidied:
        notes["prose"] = prose_note(tidied)
    for s_ in slides:
        said = [s_.title, s_.subtitle] + [p for b in s_.blocks for p in b.get("paras") or []]
        for txt in said:
            why = text_flags(txt)
            if why:
                dropped["prose"].append({"slide": s_.title, "text": txt, "why": "text: " + ", ".join(why), "rule": "prose"})
        for txt in slide_texts(s_):           # n1: and nothing left unfilled anywhere on the page, a table's cell or a card's line too
            why = token_flags(txt)
            if why:
                dropped["prose"].append({"slide": s_.title, "text": txt, "why": "unfilled: " + ", ".join(why), "rule": "prose"})
            if txt not in said and untwin(txt)[1]:          # R40: and no repeated word left in a label or a cell
                dropped["prose"].append({"slide": s_.title, "text": txt, "why": "text: repeated word", "rule": "prose"})
    marks_noted = any(b["kind"] == "cards" and any(MARKS_LINE in (it.get("lines") or []) for it in b.get("items") or []) for s in printed for b in s.blocks) or \
        any(b["kind"] == "table" and any(MARKS_LINE in _cell_text(x) for r in b.get("rows") or [] if not isinstance(r, dict) for x in r)
            for s in printed for b in s.blocks)       # deck89: or a row of the method page's plain words (round 2: on a printed page)
    if not marks_noted and len(printed) > 2:
        dropped["marks"].append({"slide": METHOD_TITLE, "text": "the key to the three marks", "why": "not in the deck", "rule": "marks"})
    items = []
    for key, label in GATE_ITEMS:
        got = dropped.get(key) or []
        items.append({"id": key, "label": label, "ok": not got, "dropped": len(got), "note": notes.get(key, "")})
    every = [d for k, _ in GATE_ITEMS for d in dropped.get(k) or []]
    for d in every:
        if d["rule"] != "reproduce":         # check_deck logged its own
            log.warning("deck gate: %s: dropped on %r (%s): %s", d["rule"], d["slide"], d["why"], d["text"])
    cohort = cohort_words((v.get("checks") or {}).get("cohort"))
    for line in cohort:                      # q1: a layer's cohort that fell against the run before, logged with who left and why
        log.warning("deck gate: cohort: %s", line)
    return {"passed": sum(1 for x in items if x["ok"]), "of": len(items), "items": items, **({"cohort": cohort} if cohort else {}),
            "dropped": [{"rule": d["rule"], "slide": d["slide"], "text": str(d["text"])[:200], "why": str(d.get("why") or "")[:120]} for d in every[:GATE_KEEP]],
            "dropped_n": len(every)}


# ---------- deck89 (the owner, 25 Nov, of the live alcoholic-beverages deck: "it looks absolutely trash ... sort everything out and get
# fixing everything"): a theme deck that reads like research, not an engine's audit log. The story first (findings, the value chain, each
# layer, growth, valuation, price, tailwinds and risks), a chart on most pages, big readable numbers, plain words and short footnotes; the
# checks, the coverage, the marks' meanings and the long method notes in the appendix's "Method and coverage", so nothing true is lost ----------
METHOD_TITLE = "Method and sources"          # deck89 round 2 (coordinator, 25 Nov, the owner's R19 "just keep the important ones"): the one page of method
RECORDS_TITLE = "Method and coverage"        # the full records (every check, the coverage, the notes to the pages), kept with the deck, not printed
THEME_PAGE = "on the theme's page in StratLab"
# rel90: the theme's page shows each company, its layer and how its place was checked; the figures' statement lines, the comparison basis and
# the full checks are not on it, so a pointer to those says where they truly are: kept with the deck's record (held), never "on the page"
RECORDS = "in StratLab's records for this deck"
POINTER_LINE = ("Each company's place and how it was checked are on the theme's page in StratLab; the full checks, every figure's source lines and "
                "the comparison basis are kept in StratLab's records for this deck.")
VERIFIED_MARK = "*"                          # a figure checked against the company's filed statement lines, on its row of the companies' table
VERIFIED_NOTE = "verified from its filed statement lines"
FIG_LABEL = {"net": "Net", "ebitda": "EBITDA", "roce": "ROCE", "roe": "ROE", "pb": "P/B"}       # a checked figure's column in that table
CONF_HEAD = ["Check", "What it found", "What the deck does"]
PLAIN_HEAD = ["In plain words", "What to know"]
NOTES_HEAD = ["Page", "Note"]
# the engine's own words for how a company got in, said only in the appendix (one small legend line elsewhere is fine)
AUDIT_WORDS = re.compile(r"description-verified|industry-supported|list-supported|\bnot checked\b|membership checked|in each calculation", re.I)
PLACEHOLDER_CELL = re.compile(r"^–\s*\(\d[\d,]*(?: of \d[\d,]*)?\)$")          # "– (2)", "– (1 of 2)": a median of too few companies
FEW_NOTE = f"–: fewer than {MIN_BASE} companies have the figure, so no median is shown."
FILL_MIN = 0.45                   # a content page's blocks fill at least this share of its body's height (the cover and contents apart)
FOOT_LINES = 2                    # a body page's footnote is at most this many lines; the rest of it goes to the appendix's notes
FOOT_H = FOOT_LINES * _lh(BODY_MIN) + 0.05
MORE_NOTES = f"More {THEME_PAGE}."
# the body's parts in the story's order, each with the titles it holds (a title that starts with one of them); the appendix after them
STORY = (("Before you start", ("How to read this deck",)),          # deck163b: the plain-words page first, right after the contents
         ("Findings", ("Key findings", "The industry at a glance")),
         ("The value chain", ("The value chain by layer", "Layer ", "Layers of two companies or fewer",
                              "Operating figures", "Sector operating figures")),
         ("Industry economics", ("Layers side by side", "Median EBITDA margin and ROCE", "Median ROE and Net margin", "Growth and profitability",
                                 "What moved the aggregate margin", "Questions the figures raise")),
         ("The theme in numbers", ("Size and shape", "Valuation", "The latest quarter against a year earlier", "Balance sheet and cash", "Price")),
         ("Tailwinds and risks", ("Tailwinds and risks", "Dated company updates")))
APPENDIX_ORDER = ("Every company's figures", METHOD_TITLE, RECORDS_TITLE, "How the figures are built", "Each layer on its own measures", "Who is in each layer's calculations",
                  "Figure sources", PENDING_TITLE, BASIS_TITLE, "Comparison basis")


def _story_rank(title: str) -> tuple[int, int]:
    """Where a slide goes: (part, place within the part); the appendix's pages after every part, in APPENDIX_ORDER."""
    base = re.sub(r" \(\d+ of \d+\)$", "", title)
    for p, (_, heads) in enumerate(STORY):
        for k, h in enumerate(heads):
            if base.startswith(h):
                return p, k
    for k, h in enumerate(APPENDIX_ORDER):
        if base.startswith(h):
            return len(STORY), k
    return len(STORY) - 1, 99           # anything else: at the end of the body, before the appendix


def is_appendix(sl) -> bool:
    return bool(sl.eyebrow) and sl.eyebrow.endswith("· Appendix")


def placeholder_cells(slides: list) -> list[str]:
    """deck89 (owner: no placeholder cells): every "– (2)" / "– (1 of 2)" cell made "–", a column "–" in every row dropped, and the slide's
    one short note on why ("–: fewer than 3 companies have the figure"). The titles of the slides changed."""
    out = []
    for s in slides:
        hit = False
        for b in s.blocks:
            if b["kind"] == "table":
                for r in b.get("rows") or []:
                    if isinstance(r, dict):
                        continue
                    for i, x in enumerate(r):
                        if isinstance(x, str) and PLACEHOLDER_CELL.match(x.strip()):
                            r[i] = "–"
                            hit = True
                if hit:
                    _drop_dash_columns(b)
                    if all(h in ("Companies", "Slide") for h in b["head"][1:]):          # nothing left but names (and counts): no table
                        b["gone"] = True
            elif b["kind"] == "stats":
                items = []
                for it in b.get("items") or []:
                    if isinstance(it, tuple) and isinstance(it[1], str) and PLACEHOLDER_CELL.match(it[1].strip()):
                        it = (it[0], "–", *it[2:])
                        hit = True
                    items.append(it)
                b["items"] = items
        for g in [b for b in s.blocks if b.get("gone")]:
            # the blocks under a dropped table move up into its room, the lowest of them keeping its foot where it was
            gx, gy, gw, gh = g["box"]
            under = [b for b in s.blocks if not b.get("gone") and b["box"][1] >= gy + gh - 0.01 and b["box"][0] < gx + gw and gx < b["box"][0] + b["box"][2]
                     and not (b["kind"] == "text" and b.get("color") == MUTED and b["box"][1] + b["box"][3] >= BOT - 0.12)]
            if under:
                shift = min(b["box"][1] for b in under) - gy
                low = max(under, key=lambda b: b["box"][1] + b["box"][3])
                for b in under:
                    x_, y_, w_, h_ = b["box"]
                    b["box"] = (x_, y_ - shift, w_, h_ + (shift if b is low and b["kind"] != "text" else 0))
        s.blocks = [b for b in s.blocks if not b.get("gone")]
        if hit:
            out.append(s.title)
            foot = _footnote(s)
            if foot is not None and FEW_NOTE not in " ".join(map(str, foot["paras"])):
                foot["paras"] = [FEW_NOTE + " " + " ".join(map(str, foot["paras"]))]
            elif foot is None:
                s.few = True                   # said in the appendix's notes (short_footnotes)
    return out


_SIGNED = re.compile(r"^[+−]\d[\d,]*(?:\.\d+)?(?:%| pts)$")


def signed_colors(slides: list) -> None:
    """deck89 (owner, 25 Nov: up and down in green and red, never grey): in a table column of changes (one of its cells signed "+"), each
    rise green and each fall red."""
    for s in slides:
        for b in s.blocks:
            if b["kind"] != "table":
                continue
            rows = b.get("rows") or []
            cols = {c for r in rows if not isinstance(r, dict) for c, x in enumerate(r) if c and isinstance(x, str) and x.startswith("+") and _SIGNED.match(x)}
            if not cols:
                continue
            tints, bold = {}, b.get("colors") or {}         # a colour that leaves the cell's weight (and so the table's layout) as it was
            for k, r in enumerate(rows):
                if isinstance(r, dict):
                    continue
                for c in cols:
                    x = _cell_text(r[c]) if c < len(r) else ""
                    if _SIGNED.match(x) and (k, c) not in bold:
                        tints[(k, c)] = UP if x.startswith("+") else DOWN
            b["tints"] = tints


def _drop_dash_columns(b: dict) -> None:
    """A table's columns "–" or empty in every row dropped (the first kept), its colours, bold columns and widths with them."""
    head = b.get("head") or []
    plain = [r for r in b.get("rows") or [] if not isinstance(r, dict)]
    keep = [i for i in range(len(head)) if i == 0 or head[i] == "Slide" or any(_cell_text(r[i]).strip() not in ("", "–") for r in plain if i < len(r))]
    if len(keep) == len(head):
        return
    at = {old: new for new, old in enumerate(keep)}
    b["head"] = [head[i] for i in keep]
    b["widths"] = [b["widths"][i] for i in keep]
    if b.get("numeric"):
        b["numeric"] = [b["numeric"][i] for i in keep]
    b["rows"] = [r if isinstance(r, dict) else [r[i] for i in keep] for r in b.get("rows") or []]
    for key in ("colors", "tints"):
        if b.get(key):
            b[key] = {(r, at[c]): col for (r, c), col in b[key].items() if c in at}
    if b.get("full"):
        b["full"] = [at[c] for c in b["full"] if c in at]


def _footnote(s) -> dict | None:
    """A body page's footnote: its last muted text block that sits on the page's bottom edge."""
    got = [b for b in s.blocks if b["kind"] == "text" and b.get("color") == MUTED and b["box"][1] + b["box"][3] >= BOT - 0.12 and b.get("paras")]
    return got[-1] if got else None


def block_h(b: dict) -> float:
    """deck181: how tall a block is as drawn (a table by its rows' height, a text by its lines, a flow by its items, a card by its lines, a
    chart or tiles by its box), never above its box."""
    x, y, w, h = b["box"]
    k = b["kind"]
    if k == "table":
        rows_ = list(b.get("rows") or [])
        return min(h, sum(table_layout({**{kk: b[kk] for kk in ("head", "widths", "numeric", "strong", "compact") if kk in b}, "rows": rows_,
                                        "tight": True}, w, 99)["heights"])) if rows_ else min(h, 0.3)
    if k == "text":
        return min(h, _lines(b.get("paras") or [], w, b.get("size") or BODY_MIN) * _lh(b.get("size") or BODY_MIN))
    if k == "flow":
        got = flow_layout(b)
        return min(h, max((py + ph for _, _, py, _, ph in got), default=y) - y + FLOW_PAD)
    if k == "cards" and b.get("items"):
        cols_ = b.get("cols") or 1
        cw_ = (w - 0.3 * (cols_ - 1)) / cols_
        return min(h, max(card_height(it, cw_, bool(b.get("bullets")), b.get("size") or 13) for it in b["items"]))
    return h


def body_fill(s) -> float:
    """deck181 (RC11, the review of 22 live decks: pages of one row, "Dated company updates" with one event, an appendix page of one row):
    the share of a content page's body (CW by BOT - TOP) its blocks fill as drawn (block_h), its footnote apart."""
    foot = _footnote(s)
    return sum(max(0.0, b["box"][2]) * max(0.0, block_h(b)) for b in s.blocks if b is not foot) / (CW * (BOT - TOP))


SHORT_FILL = 0.3                 # deck181: a body page filled less than this is near-empty (the layout gate fails it)


def join_short(body: list) -> None:
    """deck181 (RC11, the live IT services deck p.18: "Sector operating figures" for one company, the page near-empty): a near-empty page of
    one table (a sector's operating figures, a short list of dated updates) goes under the page before it where it fits there whole: its
    title and headline as a heading, its table, its note joined to that page's footnote; the page references find it there (`also`)."""
    i = 1
    while i < len(body):
        s, prev = body[i], body[i - 1]
        tabs = [b for b in s.blocks if b["kind"] == "table"]
        ft, pft = _footnote(s), _footnote(prev)
        if (s.kind == "content" and prev.kind == "content" and prev.title != "Contents" and s.title.startswith((SECTOR_TITLE, UPDATES_TITLE))
                and len(tabs) == 1 and all(b is ft or b["kind"] == "table" for b in s.blocks) and body_fill(s) < SHORT_FILL):
            t = tabs[0]
            tall = block_h(t)
            used = max((b["box"][1] + block_h(b) for b in prev.blocks if b is not pft), default=TOP)
            head_t = f"{s.title}. {s.subtitle}" if s.subtitle else s.title
            hh = note_h(head_t)
            note = " ".join(str(x) for x in (ft or {}).get("paras") or [])
            foot_t = (" ".join(str(x) for x in pft["paras"]) + (f" {s.title}: {note}" if note else "")) if pft else note
            fh = note_h(foot_t) if foot_t else 0.0
            if used + 0.25 + hh + 0.07 + tall + 0.1 <= BOT - fh - 0.05:
                y = used + 0.25
                # rel160 (CI: the defence fixture's order books joined under "Operating figures" drew over that page's table, whose box ran
                # to the footnote): every block above keeps only the height it draws at, the room under it is the joined table's
                for b in prev.blocks:
                    if b is not pft:
                        b["box"] = (*b["box"][:3], block_h(b))
                prev.add("text", (M, y, CW, hh), paras=[head_t], size=BODY_MIN, floor=BODY_MIN, color=INK2)
                prev.add("table", (t["box"][0], y + hh + 0.07, t["box"][2], tall), **{k: v for k, v in t.items() if k not in ("kind", "box")})
                if pft is not None:
                    pft["paras"], pft["box"] = [foot_t], (pft["box"][0], BOT - fh, pft["box"][2], fh)
                elif foot_t:
                    prev.add("text", (M, BOT - fh, CW, fh), paras=[foot_t], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
                prev.also = list(getattr(prev, "also", None) or []) + [s.title] + list(getattr(s, "also", None) or [])
                del body[i]
                continue
        i += 1


def _lines(paras, w: float, size: float = BODY_MIN) -> int:
    return sum(len(wrap(str(p), size, w)) for p in paras)


def short_footnotes(slides: list, notes: list) -> None:
    """deck89 (owner, R19 and 25 Nov: short footnotes): a body page's footnote longer than FOOT_LINES lines keeps its first whole sentences
    that fit, with a pointer to the appendix, and its whole text goes to the appendix's notes (`notes`: [page title, note]); the room it
    leaves goes back to the blocks above it."""
    for s in slides:
        if s.kind != "content" or is_appendix(s) or s.title == "Contents":
            continue
        if getattr(s, "few", False):
            notes.append([s.title, FEW_NOTE])
        if s.title.startswith("Layer "):            # a layer page's notes went to the appendix as it was made; it keeps who is in its figures
            continue
        b = _footnote(s)
        if b is None:
            continue
        x, y, w, h = b["box"]
        text = " ".join(str(p) for p in b["paras"])
        if _lines([text], w) <= FOOT_LINES:
            continue
        notes.append([s.title, text])
        # its first sentence, then the sentences that point to a page (the reader's way to the rest), then the others, while they fit
        parts = [x for x in _SENT.split(text) if x.strip()]
        order = [0] + [i for i, x in enumerate(parts) if i and "⟦" in x] + [i for i, x in enumerate(parts) if i and "⟦" not in x]
        keep = []
        for i in order:
            if _lines([" ".join(parts[j] for j in sorted(keep + [i])) + " " + MORE_NOTES], w) <= FOOT_LINES:
                keep.append(i)
        short = " ".join(parts[j] for j in sorted(keep))
        while short and _lines([short + " " + MORE_NOTES], w) > FOOT_LINES:
            short = _shorter(short) or ""
        b["paras"] = [(short + " " + MORE_NOTES).strip()]
        nh = _lines(b["paras"], w) * _lh(BODY_MIN) + 0.05
        gain = h - nh
        if gain <= 0.05:
            continue
        b["box"] = (x, BOT - nh, w, nh)
        for o in s.blocks:                       # the blocks that stood on the old footnote's top take its room
            if o is b:
                continue
            ox, oy, ow, oh = o["box"]
            if 0 <= y - (oy + oh) <= 0.45 and o["kind"] in ("hbars", "columns", "lines", "cards", "flow", "text"):      # a table keeps its box (its type size with it)
                if o["kind"] == "text" and o.get("color") == MUTED:
                    o["box"] = (ox, oy + gain, ow, oh)          # a line under a table moves down with it
                    continue
                o["box"] = (ox, oy, ow, oh + gain)


def body_fill(sl) -> float:
    """The share of a content page's body height its blocks fill, from the top of the body to the bottom of its lowest block that is not a
    footnote (a table at its drawn height)."""
    if sl.kind != "content":
        return 1.0
    low = TOP
    for b in sl.blocks:
        x, y, w, h = b["box"]
        if b["kind"] == "text" and b.get("color") == MUTED and y + h >= BOT - 0.12:
            continue
        if b["kind"] == "table":
            try:
                h = sum(table_layout(b, w, h)["heights"])
            except Exception:              # noqa: BLE001 (a table the layout can't size counts as its box)
                pass
        elif b["kind"] == "flow":
            placed = flow_layout(b)
            h = (max(py + ph for _, _, py, _, ph in placed) + FLOW_PAD - y) if placed and not b.get("fill") else h
        elif b["kind"] == "cards" and not b.get("fill"):
            bx = card_boxes(b)
            h = max(cy + ch for _, cy, _, ch in bx) - y if bx else h
        low = max(low, y + h)
    return (low - TOP) / (BOT - TOP)


def _method_pages(audit: list, cards: list, notes: list, eyebrow: str) -> list:
    """deck89 (owner, 25 Nov: about 12 of 38 pages were the engine's audit): the appendix's "Method and coverage": first, in plain words, how
    the companies got in, who is in the figures, how to read them and what the deck leaves out (four cards); then what the data-confidence
    and coverage pages said (each check and what it found, the counts, the coverage table) and each body page's notes in full. One page
    where it fits, else it runs on, "(2 of 3)"."""
    conf_rows, cov_rows, counts = [], [], []
    for s in audit:
        for b in s.blocks:
            if b["kind"] == "table" and b.get("head") == CONF_HEAD:
                conf_rows += list(b.get("rows") or [])
            elif b["kind"] == "table" and b.get("head") == COVERAGE_HEAD:
                cov_rows += list(b.get("rows") or [])
            elif b["kind"] == "text":
                counts += [str(p) for p in b.get("paras") or [] if str(p).startswith("Counts:")]
    line = "How the companies got in, how far the figures go and how to read them, in plain words; then every check, the coverage and each page's notes"
    pages: list = []
    y = BOT

    def page():
        nonlocal y
        pages.append(Slide(RECORDS_TITLE, line, eyebrow=eyebrow))
        y = TOP

    page()
    cards = [c for c in cards if c.get("lines")]
    y = TOP

    def _ch(head, rows, widths):          # a reference table set close, at 11 pt
        return sum(table_layout({"head": head, "rows": rows, "widths": widths, "tight": True, "small": True}, CW, 99)["heights"])

    def table(head, rows, widths, title=None, pre=()):
        """Whole rows packed onto the pages in turn (a row taller than a page cut into pieces first), the heading repeated on each; `pre`:
        paragraphs said just before the table's first rows, on their page (never a page of their own)."""
        nonlocal y
        rows = split_tall(head, list(rows), widths, CW, BOT - TOP - 0.45)
        lead = title
        pre_h = sum(note_h(p_) + 0.12 for p_ in pre)
        while rows:
            top = y + (0.34 if lead else 0) + pre_h
            k = 0
            while k < len(rows) and top + _ch(head, rows[:k + 1], widths) <= BOT:
                k += 1
            if not k:
                if y > TOP:
                    page()
                    continue
                k = 1
            for p_ in pre:
                ph_ = note_h(p_)
                pages[-1].add("text", (M, y, CW, ph_), paras=[p_], size=BODY_MIN, floor=BODY_MIN, color=INK2)
                y += ph_ + 0.12
            pre, pre_h = (), 0.0
            if lead:
                pages[-1].add("text", (M, y, CW, 0.28), paras=[lead], size=12, floor=12, bold=True, color=INK2)
                lead = None
            h = min(BOT - top, _ch(head, rows[:k], widths))
            pages[-1].add("table", (M, top, CW, h), head=head, rows=rows[:k], widths=widths, numeric=[False] * len(head), tight=True, small=True)
            y = top + h + 0.22
            rows = rows[k:]
            if rows:
                page()

    # first the plain words (the notes on how to read the deck): a topic and its short sentences, a row each
    table(PLAIN_HEAD, [[c["title"], " ".join(str(x) for x in c["lines"])] for c in cards], [2.7, 9.4])
    for x in pages:
        for b in x.blocks:
            if b["kind"] == "table" and b.get("head") == PLAIN_HEAD:
                b["lines"] = {c["title"]: [str(t) for t in c["lines"]] for c in cards}
    table(CONF_HEAD, conf_rows, [1.8, 6.6, 3.7], "Each check on the figures, what it found and what the deck does")
    if cov_rows:
        table(COVERAGE_HEAD, cov_rows, [1.8, 1.4, 8.9], "Coverage: how many companies, how much market value and which figures", pre=counts)
    else:          # the counts with the checks' last rows when there is no coverage table
        for c in counts:
            h = note_h(c)
            if y + h > BOT:
                page()
            pages[-1].add("text", (M, y, CW, h), paras=[c], size=BODY_MIN, floor=BODY_MIN, color=INK2)
            y += h + 0.22
    # each page's notes, a sentence said once: the same mark's meaning under five layers is one sentence, under the first
    said, rows_ = set(), []
    for t, n in notes:
        mark_ = lambda x: x.lstrip().startswith(("(", "†", "‡", "n.m.", "n.c.", "–:"))      # noqa: E731 (a mark's meaning, said once)
        keep = [x for x in _SENT.split(str(n)) if x.strip() and not (mark_(x) and x.strip() in said)]
        said |= {x.strip() for x in keep if mark_(x)}
        if keep:
            rows_.append([t, " ".join(keep)])
    table(NOTES_HEAD, rows_, [2.8, 9.3], "Notes to the pages")
    if len(pages) > 1:
        for k, x in enumerate(pages):
            x.title = f"{RECORDS_TITLE} ({k + 1} of {len(pages)})"
    return pages


def tab_h(head: list, rows: list, widths: list, w: float) -> float:
    """deck89: a compact table's natural height (11 pt, close rows, the label column given the room it needs), as a layer page draws it."""
    strong = list(range(max(0, len(rows) - 3), len(rows)))            # its median and range rows drawn bold, measured so (and a row more)
    return sum(table_layout({"head": head, "rows": rows, "widths": widths, "tight": True, "compact": True, "strong": strong}, w, 99)["heights"])


def tab_whole(head: list, rows: list, widths: list, w: float) -> bool:
    """deck89 round 2: whether a compact table at this width shows every cell whole (no name said shorter or cut)."""
    strong = list(range(max(0, len(rows) - 3), len(rows)))
    lay = table_layout({"head": head, "rows": rows, "widths": widths, "tight": True, "compact": True, "strong": strong}, w, 99)
    return all(isinstance(r, dict) or [_cell_text(x) for x in r] == [_cell_text(x) for x in r0] for r, r0 in zip(lay["rows"], rows))


def name_lines(head: list, rows: list, widths: list, w: float) -> int:
    """deck171: the most lines a compact table at this width gives a row's first cell (a company's name), as a layer page draws it (tab_h)."""
    strong = list(range(max(0, len(rows) - 3), len(rows)))
    lay = table_layout({"head": head, "rows": rows, "widths": widths, "tight": True, "compact": True, "strong": strong}, w, 99)
    return max([len(wrap(_cell_text(r[0]), BODY_MIN, lay["widths"][0] - 0.2, i in strong)) for i, r in enumerate(lay["rows"]) if not isinstance(r, dict)] or [1])


def names_whole(b: dict) -> bool:
    """deck101: whether a table block prints every row's first cell (a company's name) without cutting it ("Chambal Fertilizers…")."""
    lay = table_layout(b, b["box"][2], 99)
    return all(isinstance(r, dict) or not _cell_text(r[0]).endswith("…") or _cell_text(r0[0]).endswith("…") for r, r0 in zip(lay["rows"], b["rows"]))


def joined(slides: list, title: str = RECORDS_TITLE):
    """deck89: every page of a run ("Method and coverage (1 of 3)", ...) read as one slide, its blocks together (for reading, never drawn);
    None when the deck has no such page."""
    got = [s for s in slides if s.title == title or s.title.startswith(title + " (")]
    if not got:
        return None
    one = Slide(title, got[0].subtitle, eyebrow=got[0].eyebrow)
    one.blocks = [b for s in got for b in s.blocks]
    return one


def plain_section(slides: list, title: str) -> list[str]:
    """deck89: the lines of one of "Method and coverage"'s plain-words sections ("How the companies got in", "Who is in it", "Reading the
    figures", "Not in this deck, and what the AI wrote"), each without its bullet; [] when there is none."""
    for t in (METHOD_TITLE, RECORDS_TITLE):          # round 2: the printed method page first, then the records kept with the deck when given
        one = joined(slides, t)
        for b in one.blocks if one else []:
            if b["kind"] == "table" and b.get("head") == PLAIN_HEAD and title in (b.get("lines") or {}):
                return list(b["lines"][title])
    return []


def page_said(slides: list, title: str) -> str:
    """deck89: everything a page says in words (its paragraphs, card lines and headline) and its notes in full among the appendix's notes, for
    the pages whose title starts with `title`."""
    out = []
    for s in slides:
        if s.title.startswith(title):
            out.append(s.subtitle or "")
            out += [str(p) for b in s.blocks for p in b.get("paras") or []]
            out += [str(ln) for b in s.blocks if b["kind"] == "cards" for it in b.get("items") or [] for ln in it.get("lines") or []]
    out += [r[1] for r in (table_with(slides, NOTES_HEAD) or {}).get("rows") or [] if not isinstance(r, dict) and str(r[0]).startswith(title)]
    return " ".join(out)


def findings_lines(slides: list) -> list[str]:
    """deck89: every line of the key findings: the lines of its "What the figures show" card and any that gave way there, said in full among
    the appendix's notes."""
    out = [str(ln) for s in slides if s.title == "Key findings" for b in s.blocks if b["kind"] == "cards" for it in b.get("items") or []
           for ln in it.get("lines") or []]
    return out + [r[1] for r in (table_with(slides, NOTES_HEAD) or {}).get("rows") or [] if not isinstance(r, dict) and r[0] == "Key findings"]


def table_with(slides: list, head: list) -> dict | None:
    """deck89: the deck's table with this heading, its rows from every page it runs over (the checks' table, the coverage table)."""
    tabs = [b for s in slides for b in s.blocks if b["kind"] == "table" and b.get("head") == head]
    return {**tabs[0], "rows": [r for b in tabs for r in b.get("rows") or []]} if tabs else None


def held(slides: list) -> list:
    """deck89 round 2: the records kept with a theme deck and not printed (the full "Method and coverage", how each figure is built, each
    figure's source lines, the comparison basis, who is in each layer's calculations): what the theme's page holds and the deck's last page
    points to. The publication gate reads them, so every item passes or fails on the same records as when they were printed."""
    return list(getattr(slides[0], "held", None) or []) if slides else []


def with_held(slides: list) -> list:
    """deck89 round 2: the printed pages and the records kept with them, read together (never drawn); each page once."""
    have = {id(x) for x in slides}
    return list(slides) + [x for x in held(slides) if id(x) not in have]


def _first_sentence(text: str) -> str:
    t = str(text or "").strip()
    parts = _SENT.split(t)
    out = parts[0].strip() if parts else t
    return out if out[-1:] in ".!?" else out + "."


def _method_page(printed: list, cards: list, built: list, v: dict, asof: str, eyebrow: str) -> list:
    """deck89 round 2 (coordinator, 25 Nov, the owner's R19 rule "just keep the important ones not everything"): the deck's one page of method,
    in short plain sentences: how the companies got in and the membership counts, the period, prices and where the figures come from, how to
    read them (the key to the three marks, the marks on a row), who is too small or too stale to compare, what the deck leaves out and what
    the AI wrote, with the disclaimer, and beside them what each figure is, one line each. The full records are on the theme's page."""
    mk = (v.get("region") or "in").lower()
    lines = {c["title"]: [str(x) for x in c.get("lines") or []] for c in cards if c.get("lines")}
    read = [x for x in lines.get("Reading the figures") or [] if NOTES_POINTER not in x and not x.startswith("What each figure measures")]
    marks_ = ("A word in brackets after a company's name says why it is outside its layer's figures, or in them only in part; each "
              f"company's reason is {THEME_PAGE}.")
    read.append(marks_)
    if any(b["kind"] == "table" and VERIFIED_MARK in " ".join(_cell_text(x) for r in b.get("rows") or [] if not isinstance(r, dict) for x in r)
           for x in printed if x.title.startswith("Every company's figures") for b in x.blocks):
        read.append(f"{VERIFIED_MARK} on a figure in the companies' table: {VERIFIED_NOTE}.")
    period = (f"Each company's latest full year and quarter as it reported them, from its results stored on its StratLab page "
              f"(/stocks/{mk}/SYMBOL); market value is price times shares" + (f", prices to {asof}." if asof else "."))
    fb_ = v.get("figures_basis") or {}
    if fb_.get("stored_on"):          # deck119 (LIVE20A-013): the day the figures were stored, and where each company's basis is said
        period += f" Figures as stored on {_day(fb_['stored_on'])}; each company's basis is in the appendix."
    small_ = [x for x in v.get("too_small") or [] if isinstance(x, dict) and x.get("symbol") and x.get("kind") not in ("demerged", "delisted")]  # lane e89's floor
    moved_ = [x for x in v.get("too_small") or [] if isinstance(x, dict) and x.get("symbol") and x.get("kind") == "demerged"]
    gone_ = [x for x in v.get("too_small") or [] if isinstance(x, dict) and x.get("symbol") and x.get("kind") == "delisted"]      # fix98
    # (e89: each one's reason is a record kept with the deck, never on the theme's page: RECORDS)
    small_line = " ".join(x for x in (
        (f"{_n(len(small_), 'company', 'companies')} of the theme too small or too stale to compare, in no layer's table, median or total: "
         + names5([{"name": clean_name(x.get("name") or x["symbol"])} for x in small_]) + f"; each one's reason {RECORDS}.") if small_ else "",
        (f"{_n(len(moved_), 'company', 'companies')} whose business of the theme was demerged since its year into another listed company, in no "
         "layer's table, median or total: " + names5([{"name": clean_name(x.get("name") or x["symbol"])} for x in moved_]) + f"; why {RECORDS}.")
        if moved_ else "",
        # fix98: members no longer on their market's current list of companies (taken private, merged, delisted)
        (f"{_n(len(gone_), 'company', 'companies')} no longer listed (not on the market's current list of companies), in no layer's "
         "table, median or total: " + names5([{"name": clean_name(x.get("name") or x["symbol"])} for x in gone_]) + f"; why {RECORDS}.")
        if gone_ else "") if x)
    t_ = evidence_tally(v, len(v.get("members") or []))
    who_ = list(lines.get("Who is in it") or [])
    if t_ and who_:          # the membership counts by evidence state, after who is in it
        who_.insert(1, f"Membership of the {len(v.get('members') or []):,}: {evidence_split(t_)}.")
    lines["Who is in it"] = who_
    left = [x for x in lines.get("Not in this deck, and what the AI wrote") or []]
    closing = left.pop() if left and THEME_DISCLAIMER in left[-1] else ""
    left = left + [POINTER_LINE] + ([closing] if closing else [])
    rows = [["How the companies got in", lines.get("How the companies got in") or []], ["Who is in it", lines.get("Who is in it") or []],
            ["Reading the figures", read]] + \
        ([["Left out of every figure" if gone_ else "Too small or too stale to compare", [small_line]]] if small_line else []) + [["Not in this deck, and what the AI wrote", left]]     # fix98: the heading
    rows = [r for r in rows if r[1]]
    keep_ = {MARKS_LINE, POINTER_LINE, closing, period, small_line}
    late_ = {marks_, f"{VERIFIED_MARK} on a figure in the companies' table: {VERIFIED_NOTE}."} | {x for x in left if x.startswith("What the AI wrote")} | \
        {x for x in who_ if not x.startswith(EVIDENCE_KEY[:24])}          # who is in it, and who is left out and why, before the key to the states
    figs = []
    for b in (b for x in built for b in x.blocks if b["kind"] == "table"):
        figs += [[_cell_text(r[0]), _first_sentence(_cell_text(r[1]).split("; ")[0])] for r in b.get("rows") or [] if not isinstance(r, dict)]   # one line each
    wl, wr = (7.6, 4.5) if figs else (12.1, 0)
    lw, rw = CW * wl / (wl + wr + (0.3 if figs else 0)), CW * wr / (wl + wr + (0.3 if figs else 0))

    def h_of(head, rows_, widths, w):
        return sum(table_layout({"head": head, "rows": rows_, "widths": widths, "tight": True, "small": True}, w, 99)["heights"]) if rows_ else 0

    def cells(rows_):
        return [[t, " ".join(ls)] for t, ls in rows_]
    room = BOT - TOP
    theme_ = {x for _, ls in rows for x in ls if "theme's page" in x} - keep_ - late_          # what else is on the theme's page

    def shorten(guard, w):          # the longest topic says its last sentence fewer (or a shorter last clause), never one in `guard`
        while h_of(PLAIN_HEAD, cells(rows), [1.35, 5.95], w) > room:
            cand = [i for i, (_, ls) in enumerate(rows) if any(x not in guard for x in ls[1:]) or (ls and ls[-1] not in guard and _shorter(ls[-1]))]
            if not cand:
                return False
            i = max(cand, key=lambda i: len(" ".join(rows[i][1])))
            ls = rows[i][1]
            j = max(k for k, x in enumerate(ls) if x not in guard and (k or _shorter(x)))
            rows[i][1] = ls[:j] + ls[j + 1:] if j else [_shorter(ls[0])] + ls[1:]
        return True
    apart = False               # the figures' lines on a page of their own, only when the plain words can't keep what matters beside them
    import copy as _copy
    given, fw = _copy.deepcopy(rows), [1.4, 3.3]
    key_ = {x for _, ls in rows for x in ls if x.startswith(EVIDENCE_KEY[:24])}          # the key to the membership states, the first of them to go
    # what goes first, tier by tier: any other sentence; then what else is on the theme's page; then the key to the states; never who is
    # in it, the marks, the period and sources, the pointer to the full records or the disclaimer
    pw, fhead = [1.35, 5.95], ["Figure", "What it is"]
    head4, w4 = fhead + fhead, [1.25, 4.8, 1.25, 4.8]          # under: the figures two a row, under the plain words at the page's width
    figs4 = [figs[i] + (figs[i + 1] if i + 1 < len(figs) else ["", ""]) for i in range(0, len(figs), 2)]
    under = False
    done = False
    for guard_ in (keep_ | late_ | key_ | theme_, keep_ | late_ | key_, keep_ | late_):
        for wl_ in ((7.6, 8.2, 8.8, 9.3) if figs else (12.1,)):          # the widest figures' column that leaves the plain words what matters
            rows[:] = _copy.deepcopy(given)
            lw = CW * wl_ / (12.1 + (0.3 if figs else 0))
            rw = CW - lw - 0.3
            fw = [1.4, 3.3] if wl_ < 8 else [1.2, 2.6] if wl_ < 9 else [1.05, 2.1]
            if shorten(guard_, lw) and (not figs or h_of(fhead, figs, fw, rw) <= room):
                done = True
                break
        if done:
            break
        if figs:                # else the plain words at the page's width and the figures under them, before anything that matters is dropped
            rows[:] = _copy.deepcopy(given)
            lw = CW
            fh4 = h_of(head4, figs4, w4, CW)
            room_, room = room, room - fh4 - 0.25
            ok_ = room > 1.0 and shorten(guard_, lw)
            room = room_
            if ok_:
                done = under = True
                break
    if not done:
        apart, lw = bool(figs), CW
        rows[:] = _copy.deepcopy(given)
        if not shorten(keep_ | late_, lw):
            shorten(keep_, lw)
    pages = [Slide(METHOD_TITLE, period, eyebrow=eyebrow)]          # the page's headline: the period, prices and where the figures come from
    ph = h_of(PLAIN_HEAD, cells(rows), pw, lw)
    pages[0].add("table", (M, TOP, lw, min(room, ph)), head=PLAIN_HEAD, rows=cells(rows), widths=pw, numeric=[False, False], tight=True, small=True)
    pages[0].blocks[-1]["lines"] = {t: list(ls) for t, ls in rows}
    if figs:
        fh = h_of(fhead, figs, fw, rw)
        if under:
            pages[0].add("table", (M, TOP + ph + 0.25, CW, h_of(head4, figs4, w4, CW)), head=head4, rows=figs4, widths=w4, numeric=[False] * 4,
                         tight=True, small=True)
        elif not apart and fh <= room:
            pages[0].add("table", (M + lw + 0.3, TOP, rw, fh), head=fhead, rows=figs, widths=fw, numeric=[False, False], tight=True, small=True)
        else:            # a long list of figures, or plain words that need the page's width, runs on its own page, never cut
            # deck96 (19 of the 49 live decks: "Method and sources (2 of 3)" and "(3 of 3)", eight figures a page and most of each page
            # empty): the figures two a row at the page's width, as under the plain words, so a list of 16 takes one page
            for k, chunk in enumerate(table_pages(head4, figs4, w4, CW, room)):
                s_ = Slide(METHOD_TITLE, "What each figure this deck shows is, one line each", eyebrow=eyebrow)
                s_.add("table", (M, TOP, CW, min(room, h_of(head4, chunk, w4, CW))), head=head4, rows=chunk, widths=w4,
                       numeric=[False] * 4, tight=True, small=True)
                pages.append(s_)
    if len(pages) > 1:
        for k, x in enumerate(pages):
            x.title = f"{METHOD_TITLE} ({k + 1} of {len(pages)})"
    return pages


def bars_fit(cats: list, w: float, h: float, how: str | None = None) -> bool:
    """deck89: whether a bar chart of these names in a w x h box shows each name whole, in the lines its bar's share of the height holds
    (deck163b: under its title and its how-to-read line)."""
    if not cats:
        return False
    h -= how_h(how, w)
    lw, got, size = hbar_labels(cats, w, h - 0.36)
    slot = max(h - 0.46, 0.2) / len(cats)
    return not any(ls and ls[-1].endswith("…") and not str(c).endswith("…") for ls, c in zip(got, cats)) and max(len(ls) for ls in got) * _lh(size) <= slot + 0.02


def settle_tables(slides: list) -> None:
    """deck89: a table that, as it will print, needs more height than its box (its words changed after it was laid out) takes it from the
    chart under it, which moves down and gets shorter (and goes when too little of it would be left), so no row is ever left off."""
    charts = ("hbars", "columns", "lines", "split", "scatter", "waffle", "strip")
    for s in slides:
        for t in [b for b in s.blocks if b["kind"] == "table"]:
            x, y, w, h = t["box"]
            if len(table_layout(t, w, h)["rows"]) >= len(t.get("rows") or []):
                continue
            need = sum(table_layout({**t, "tight": True}, w, 99)["heights"])
            under = [b for b in s.blocks if b["kind"] in charts and b["box"][1] >= y + h - 0.01 and b["box"][0] < x + w and x < b["box"][0] + b["box"][2]]
            if not under or need <= h:
                continue
            delta = need - h + 0.02
            t["box"] = (x, y, w, h + delta)
            for c in under:
                cx, cy, cw, ch = c["box"]
                c["box"] = (cx, cy + delta, cw, ch - delta)
            s.blocks = [b for b in s.blocks if not (b in under and b["box"][3] < 1.2)]


def money_fmt(us: bool) -> str:
    return "usd" if us else "inr"


def theme_address(region: str | None, sector: str) -> str:
    """The theme's public page as the footer writes it ("stratlab.studio/themes/in/defence"), else the market's themes, else the site."""
    try:
        from . import public_themes
        return public_themes.public_address(region, sector)
    except Exception:
        return "stratlab.studio"


# deck101 (the live R99 decks' "Funds that track the theme": Alcoholic beverages' NIFTYBEES (the Nifty 50), CONSUMBEES and MAFANG (a NYSE FANG+
# fund), Airlines' CPSE ETF and Nifty Midcap 100, Media's MAFANG, Insurance's and Utilities' BANKBEES, Hotels and casinos' JETS (airlines),
# Medical devices' IBB and PPH (biotech, pharma)): the AI names funds, and the lookup finds whatever listed fund its words come nearest; a fund
# is said to track the theme only when its own name says the theme's work: a word of the theme's name, or a word of a kind of fund that holds
# such companies (FUND_KINDS: a fund word, then the theme words it stands for)
FUND_HOUSE = frozenset("""nippon india indian etf etfs bees nifty ishares spdr state street ss vanguard invesco global first trust fidelity msci motilal
    oswal mirae asset icici prudential hdfc kotak axis groww amplify direxion daily bull bear shares share ark vaneck schwab sprott us usa u s nyse
    arca nasdaq bse new age ex the and of fund index select sector innovation revolution sp x lt capital powershares proshares wisdomtree
    xtrackers franklin goldman sachs jpmorgan dimensional nuveen principal""".split())
THEME_STOP = frozenset("and companies company other makers maker services service producers producer operators operator owners owner firms the of "
                       "for larger smaller theme india us".split())
FUND_KINDS = (({"health", "healthcare"}, {"hospital", "hospitals", "pharma", "pharmaceutical", "medical", "biotech"}),
              ({"realty", "reit", "reits", "property", "real", "estate"}, {"realty", "real", "estate", "reit", "property"}),
              ({"uranium"}, {"nuclear"}),
              ({"transport", "transportation"}, {"railroad", "railroads", "trucking", "freight", "logistic", "logistics", "shipping", "airline", "port", "ports"}),
              ({"energy"}, {"oil", "gas", "coal", "power", "renewable", "utility", "utilities"}),
              ({"leisure", "entertainment"}, {"hotel", "hotels", "casino", "casinos", "tourism", "media", "entertainment"}),
              ({"infra", "infrastructure"}, {"cement", "construction", "building", "port", "ports"}),
              ({"consumption"}, {"consumer", "fmcg", "durable", "durables", "retail"}),
              ({"financial", "financials", "finance"}, {"lender", "lenders", "insurance", "insurer", "insurers", "nbfc", "nbfcs", "fintech"}))


def _fund_words(text: str, stop) -> set:
    t = re.sub(r"\b([Nn]on)[- ]", r"\1", str(text or ""))
    words = {w for w in re.findall(r"[a-z]+", t.lower()) if w not in stop and len(w) >= 3}
    return words | {w.lower() for w in re.findall(r"\b[A-Z]{2}\b", t) if w.lower() not in stop}       # "IT"


def _same_word(a: str, b: str) -> bool:
    """One word's forms: the same word, or the same first five letters (four when one is that short): "auto" and "automotive"."""
    if a == b:
        return True
    n = min(len(a), len(b), 5)
    return n >= 4 and a[:n] == b[:n]


def theme_funds(etfs: list, sector: str) -> list:
    """deck101: the funds the map names whose own name says the theme's work (see FUND_KINDS); a broad market or another sector's fund is left
    out, never said to track the theme."""
    theme = _fund_words(sector, THEME_STOP)
    out = []
    for e in etfs or []:
        if not isinstance(e, dict):
            continue
        words = _fund_words(e.get("name") or "", FUND_HOUSE)
        if any(_same_word(w, t) for w in words for t in theme) or any(
                any(_same_word(w, f) for w in words for f in fs) and any(_same_word(t, x) for t in theme for x in ts) for fs, ts in FUND_KINDS):
            out.append(e)
    return out


_HALF_MARK = re.compile(r"^(.*\S) \((larger|smaller)\)$")


def lone_halves(v: dict) -> dict:
    """deck177 (the live Real estate deck: "Residential developers (larger)", 72 companies, on its page's title, the value chain and every
    appendix row, with no "(smaller)" layer in the deck): a layer split by market value whose other half the deck doesn't show (empty, every
    company unconfirmed, or gone) is said by its plain name everywhere in the view ("Residential developers"); both halves shown keep their
    marks. A plain name another layer already has is left as it is."""
    layers = [x for x in v.get("layers") or [] if isinstance(x, dict) and x.get("layer")]
    shown = {str(x["layer"]) for x in layers if any(isinstance(c, dict) and c.get("status") != "unverified" for c in x.get("companies") or [])}
    names = {str(x["layer"]) for x in layers}
    swap = {}
    for name in sorted(shown):
        m = _HALF_MARK.match(name)
        if not m:
            continue
        base, other = m.group(1), f"{m.group(1)} ({'smaller' if m.group(2) == 'larger' else 'larger'})"
        if other not in shown and base not in names:
            swap[name] = base
    if not swap:
        return v
    rx = re.compile("|".join(re.escape(k) for k in sorted(swap, key=len, reverse=True)))
    others = [f"{b_} ({'smaller' if k.endswith('(larger)') else 'larger'})" for k, b_ in swap.items()]
    said = re.compile(r" ?The (?:larger|smaller) half of one group by market value; the other half is “(?:"
                      + "|".join(re.escape(o) for o in others) + r")”\.?")

    def walk(o):
        if isinstance(o, str):
            return rx.sub(lambda m_: swap[m_.group(0)], said.sub("", o)) if "(" in o else o
        if isinstance(o, dict):
            return {walk(k) if isinstance(k, str) else k: walk(x) for k, x in o.items()}
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, tuple):
            return tuple(walk(x) for x in o)
        if isinstance(o, (set, frozenset)):
            return type(o)(walk(x) for x in o)
        return o
    out = walk(v)
    for x in out.get("layers") or []:              # no longer a half: no sibling to name, no scale to rank by
        if isinstance(x, dict) and x.get("layer") in swap.values():
            x.pop("scale", None)
            x.pop("sibling", None)
    return out


def theme_plan(v: dict, now: datetime | None = None) -> tuple[list[Slide], str]:
    """A theme deep dive's slides, one for each part of the page and in its order (DECK, 5 Nov: "it doesn't contain everything there is on
    the page about the theme"): the cover (the overview and the core), the theme at a glance (how its companies got in, the funds that track
    it), the value chain by layer (a chart and a table), each layer (what it does, its companies' figures with the median and range, its
    margins by year, its operating updates), the sub-themes, every company (in its own words, how it got in) and every company's figures,
    the tailwinds and risks with their checked sources and dates, the latest headlines, the new listings, the theme in numbers (size, growth,
    margins over time, valuation, the latest quarter, the balance sheet, price, ownership, events, management) and how to read it all.
    A part with nothing to show is said once on the last slide, never drawn empty. `v`: see theme_routes.deck_view."""
    v = layer_line_together(other_display(lone_halves(v)))
    us = v.get("region") == "US"
    unit = v.get("unit") or ("$ million" if us else "₹ crore")
    # r60b (LIVE9A-005, the live review of R59: a US deck made in the 16 Nov New York session said "17 Nov 2026", India's date, and its map
    # "written 08 Nov" beside the app's "Last updated 7 Nov, 16:33 ET"): every date the deck states is the theme's own market's day
    tz = market_tz(v.get("region"))
    today = (now or datetime.now(timezone.utc)).astimezone(tz).strftime("%d %b %Y")
    sector = v.get("sector") or "Theme"
    # conv101 (coordinator, 27 Nov: "a forwarded PDF leads back"): every page's footer names the site and the theme's public page first, where
    # a long theme name can't push it out of the line
    # deck171 (the owner, 11 Dec: every page's footer ended "Theme deep dive · 11…"): the footer always prints whole; a long theme name is said
    # short in it (its bracket left off, then its first words), and the renderer picks the longest form its line holds (footer_fit)
    footer = footer_forms(theme_address(v.get('region'), sector), sector, today)
    asof = v.get("as_of")
    dated_peers(v)              # R35: the peers' P/E knows its price date before the first slide that states it
    # R48: every highest/lowest claim this deck makes between layers, with what it rests on (theme_data.comparison_basis), for the appendix's
    # "Comparison basis" page; the value chain's from the dive, the others added where the deck makes them (note_basis)
    v = {**v, "comparisons": [{**b, "where": "The value chain by layer"} for b in [(v.get("chain") or {}).get("basis")] if b]}
    asof_text = _day(asof) if asof else "–"
    amt = lambda x: "–" if x is None else money(x, unit)      # noqa: E731
    cap = lambda x: "–" if x is None else (money(x, "$ million") if us else cap_inr(x))      # noqa: E731
    p = v.get("placements") or {}
    members = v.get("members") or []
    total = member_total(v)
    added, confirmed, named = p.get("added") or 0, p.get("confirmed") or 0, p.get("named") or 0
    base_n = max(0, (p.get("base") or 0) - named)
    chain = v.get("chain") or {}
    layers = v.get("layers") or []
    # a layer with no confirmed company (every one "not confirmed", or none at all) gets no slide and no operating-figures slide, and the
    # layers are numbered without it (R17-006: "Layer 4 · Tractors | 0 companies, revenue –")
    shown = [x for x in layers if any(c.get("status") != "unverified" for c in x.get("companies") or [])]
    empty = [x["layer"] for x in layers if x not in shown and x.get("layer")]
    # one scheme of layers (R18: "Deposit gathering" beside "Public Sector Bank"): when the map has two or more layers of its own, the companies
    # of the official industries (or the theme's list) it doesn't place are not layers of their own but one list in the appendix
    own_layers = [x for x in shown if not x.get("official")]
    unplaced = [x for x in shown if x.get("official") and not x.get("by_industry") and x.get("basis") != "rest"] if len(own_layers) >= 2 else []
    shown = [x for x in shown if x not in unplaced]
    # one layer, or none: nothing to set side by side, so no value chain, no industry economics and no highest-and-lowest finding (R18)
    chained = len(shown) >= 2
    sec = v.get("sections") or {}
    wide = set(v.get("company_wide") or [])
    med = v.get("median_ebitda")
    left_out: list[tuple] = []               # ("none" | "unread", what): what the page can show that this theme has none of, said once at the end
    page_notes: list[list] = []              # deck89: [page title, note]: a body page's long notes, in full in the appendix's "Method and coverage"
    slides: list[Slide] = []
    eb = lambda part: f"{sector} · {part}"  # noqa: E731
    size = sec.get("size") or {}

    checks = v.get("checks") or {}
    status = v.get("status") or {}
    whole = mostly_whole(checks.get("whole_points"), checks.get("with_ebitda"))     # EBITDA margins mostly filed in whole points (LIVE7A-009)
    ebm = lambda x: _pcw(x, whole)      # noqa: E731
    parts: list[list] = []                  # [title, line, the part's first slide]: the contents page (R18: no divider slide in the core)

    def section(part: str, title: str, line: str):
        if title == "Appendix":
            s = Slide(title, line, kind="section")
            s.part = "A"
            slides.append(s)
            return
        parts.append([title, line, len(slides)])

    # e89 (the live R90 deck: IGL Spirits' ₹8,416 cr unmarked in "Every company's figures", the smaller layers' row marked): a company whose
    # revenue is on a basis that can't be checked (theme_data.basis_apart) is marked on every row that prints its revenue
    basis_ = {c.get("symbol") for b in v.get("layers") or [] for c in b.get("companies") or [] if c.get("basis_apart")}

    def name_of(sym, nm):
        nm = clean_name(nm)
        return f"{nm} (whole company)" if sym in wide else f"{nm} (not confirmed)" if status.get(sym) == "unverified" else \
            f"{nm} ({ROLL_TAG['revenue basis not confirmed']})" if sym in basis_ else nm

    for m in members:                       # what a company does, as one business sentence (headings, glued words, results lines left off)
        if m.get("what"):
            m["what"] = _what(m["what"], m.get("name") or "")
    cov = coverage(v)
    mem = v.get("membership") or {}

    # a lender theme (most of its confirmed companies banks, lenders or insurers) is read on lenders' measures (R18)
    lender = is_lender_set([c for x in shown for c in x.get("companies") or []] or list(sec.get("leaders") or []))

    # 1. cover: the overview the AI wrote, the core, and the figures that frame the theme
    s = Slide(sector, f"{'US' if us else 'India (NSE and BSE)'} · Theme deep dive", dark=True)
    over = [sentences(v.get("summary") or "", 430) or cover_line(v, sector, total, cap, us)]
    if v.get("core"):
        over.append(f"Everything converges on {v['core']}.")
    s.add("text", (M, 2.75, 9.6, 2.15), paras=over, size=17, floor=12, color=ON_DARK)
    s.add("stats", (M, 4.98, CW, 1.45), dark=True, items=[       # R35: tall enough for a three-line note under its figure
        # fix20 (LIVE14B-005, the IT services sample deck's cover: "3 own words: other work", "98% of the value of the 241 with one"): each
        # tile's note a plain phrase (short enough for its tile)
        ("Companies", f"{total:,}", cov["universe"].split(" ", 1)[1] + (f"; {other_work(v, total):,} describe other work"
                                                                         if other_work(v, total) else "")), *([("Layers", str(len(shown)))] if chained else []),
        ("Core with figures" if cov.get("adjacent") else "With figures", f"{cov['n']:,}",
         f"{cov['share']}% of the market value of the {cov['valued']:,} valued" if cov.get("share") is not None else ""),
        # R29: the total is of the confirmed companies with figures and a market value, said so (the live R27 Semiconductors cover had "58 of
        # 112 with one" beside "the 105 with one")
        ("Their market value", cap(size.get("total_cap")) if size.get("total_cap") is not None else "–", f"{_n(size.get('with_value', 0), 'company', 'companies')} with figures and a market value" + no_value_words(size, short=True)),
        ("Median ROE", _med((sec.get("medians") or {}).get("roe"))) if lender else cover_margin(sec, med, ebm, v), ("Prices as of", asof_text, price_dates_note(v))])
    written = ""
    if v.get("generated_at"):
        try:
            written = f" The AI's map was written {datetime.fromtimestamp(float(v['generated_at']), timezone.utc).astimezone(tz).strftime('%d %b %Y')}."
        except (TypeError, ValueError, OverflowError):
            written = ""
    s.add("text", (M, 6.55, CW, 0.4), paras=[f"Prepared {today} with StratLab.{written} The overview and each layer's description are written by AI; "
                                              f"every figure is from the companies' reported numbers. {THEME_DISCLAIMER}"], size=10, floor=10, color=DARK_MUTED)
    slides.append(s)

    # 2. the theme at a glance: how its companies got in, its official industries, the funds that track it
    top3 = size.get("top3_share")
    msg = f"{membership_words(v, total)}; {_n(len(shown), 'layer')}; {cov['line']}"
    s = Slide("The theme at a glance", msg, eyebrow=eb("Overview"))
    etfs = theme_funds(v.get("etfs") or [], str(v.get("sector") or ""))
    lw = CW if not etfs else 7.4
    tally = evidence_tally(v, total)
    # e54 (R54): what the checked companies' places rest on, one state each, the counts the universe line and the coverage say
    tiles = [("From the official industry list", f"{base_n:,}", "Kept unless their own words describe other work")]
    if tally and tally["checked"]:
        # l55 (R55): each state by its name, the same names as every count of the deck
        # h56 (R56): its share of the theme's companies first, never read as a share of those checked only
        tiles.append(("Description-verified", f"{tally['description_verified']:,}",
                      f"{_pct_of(tally['description_verified'], tally['total'])} of the theme's {tally['total']:,}: their own words show the work"))
        tiles.append(("Industry-supported", f"{tally['industry_code_supported'] + tally['list_supported']:,}",
                      "Of those checked: on their official industry only" + (" or the theme's own list" if tally["list_supported"] else "")))
    if named:
        tiles.append(("Named in the theme's list", f"{named:,}", "The theme's own named companies"))
    if added or not named:
        tiles.append(("Added by the AI", f"{added:,}", f"{confirmed:,} description-verified" + (f", {added - confirmed:,} not" if added > confirmed else "")
                      if added else "From other industries"))
    if other_work(v, total):            # the one count of companies whose own words describe other work (R18; l55: by its state's name, l55b: the tally's)
        tiles.append(("Own words: other work", f"{other_work(v, total):,}", "Their own words describe other work: listed, in no figure"))
    if tally and tally["membership_unverified"]:              # e54: the companies the membership check hasn't reached yet
        tiles.append(("Not checked yet", f"{tally['membership_unverified']:,}", f"Beyond the {tally['checked']:,} checked, the largest by market value first"))
    elif not tally and mem.get("placed") and mem["placed"] < total:          # gl50: the companies past the check, said as not checked yet
        tiles.append(("Not checked yet", f"{total - mem['placed']:,}", f"Beyond the {mem['placed']:,} checked, the largest by market value"))
    s.add("stats", (M, TOP, lw, 1.55), items=tiles)
    inds = p.get("industries") or []
    how = []
    if inds:
        by = {"words": ", matched by the theme's own words", "ai": ", picked by AI from the exchange's own list"}.get(p.get("industries_by"), "")
        how.append(f"Official industries{by}: {' · '.join(inds)}. The base is every listed company the exchange's own industry classification "
                   "puts in these industries" + (", and the theme's own named list." if named else "."))
    elif named:
        how.append("No official industry is this theme's core on its own; its companies are the theme's own named list"
                   + (" and the ones the map names." if added else "."))
    else:
        how.append("The theme's official industries are still being picked; until then the companies are the ones the map names." if p.get("industries_by") == "pending"
                   else map_how(evidence_tally(v, total)))
    if any(x.get("by_industry") for x in shown):
        how.append("Its layers are the companies' own official industries.")
    elif own_layers:
        how.append("The AI sorts companies into layers" + (" and adds companies from other industries." if added else ".")
                   + (f" {sum(len(x.get('companies') or []) for x in unplaced):,} companies it doesn't place are listed in the appendix." if unplaced else ""))
    how.append("Each company is in one layer. A company whose own words don't show the theme's work is listed as not confirmed and left out of every "
               "median and total.")
    if p.get("unclassified"):
        how.append(f"{p['unclassified']:,} US-listed companies have no industry on file yet, so they can't join a theme by industry until their SEC record is read.")
    s.add("cards", (M, TOP + 1.8, lw, BOT - TOP - 1.8), cols=1, fill=True, size=14, items=[{"title": "How the companies got in", "lines": how}])
    if etfs:
        rows = [[e.get("ticker") or "", e.get("name") or ""] for e in etfs]
        s.add("table", (M + lw + 0.35, TOP + 0.36, CW - lw - 0.35, BOT - TOP - 0.36), head=["Fund", "Name"], rows=rows[:12], widths=[1.2, 3.2], numeric=[False, False])
        s.add("text", (M + lw + 0.35, TOP, CW - lw - 0.35, 0.3), paras=["Funds that track the theme"], size=12, floor=12, bold=True, color=INK2)
    # R19 (the owner: "just keep the important ones"): the cover and the data-confidence page carry these counts, so how the companies got
    # in and the funds that track the theme are lines of the notes, not a page
    overview_how = how + ([f"Funds that track the theme: {', '.join(e.get('ticker') or e.get('name') or '' for e in etfs[:8])}."] if etfs else [])

    contents = Slide("Contents", "The parts of this deck and the page each starts on; the appendix holds every company's figures", eyebrow=eb("Contents"))
    slides.append(contents)

    # 3. the findings (the owner, 7 Nov: about five pages up front, with page references): what the figures show, how far they can be
    # trusted and the companies' dated updates, each from computed facts only (no AI writes a number here)
    names_shown = {x["layer"] for x in shown}
    unplaced_cos = sorted((c for x in unplaced for c in x.get("companies") or [] if c.get("status") != "unverified"), key=lambda c: -(c.get("cap") or 0))
    rows_c = [r for r in chain.get("rows") or [] if r.get("n") and r["layer"] in names_shown]
    section("", "Findings", "What the figures show, how far they can be trusted, and the companies' dated updates.")
    _findings(slides, v, cov, ebm, cap, eb("Findings"), now_d := (now or datetime.now(timezone.utc)).astimezone(IST).date(), chained=chained, lender=lender)
    _glance(slides, v, rows_c, cap, eb("Findings"))

    # 4. the value chain: where the margin sits, a chart and the table (only with two layers or more to set side by side)
    vc_part = "The value chain" if chained else "The companies"
    later_slides: list[Slide] = []           # the layers' full tables and the companies the map doesn't place: the appendix (R18: a short core)
    if chained:
        section("", "The value chain", chain.get("line") or f"{_n(len(shown), 'layer')}, each with its companies' revenue and median margins.")
    if chained and rows_c:
        lend_chain = lender or chain.get("measure") == "roe"
        cols = [("n", "Companies", 1.25), ("revenue", "Revenue", 1.35), ("ebitda", "EBITDA margin", 1.2), ("net", "Net margin", 1.1), ("roce", "ROCE", 1.0)]
        if lend_chain:
            cols += [("roe", "ROE", 1.0), ("nii_assets", "NII / assets", 1.15), ("gnpa", "Gross NPA", 1.1), ("pb", "P/B", 0.9)]
        cols += chain_family_cols(rows_c, str(v.get("sector") or ""))            # R25: each family's own filed figures (CET1, solvency, combined ratio, SBC, FCF) where its layers have them
        fmt_ = {"ebitda": ebm, "pb": _times, "solvency": lambda x: _times(x, 2)}

        stats_of = {x["layer"]: x.get("stats") or {} for x in shown}
        few_ = []

        def cell(r, k):                    # each median with its base: none under 3 companies, a count when under the layer's (R20)
            if k == "n":
                return companies_cell(r["n"], r.get("listed"))
            if k == "revenue":
                return amt(r.get("revenue"))
            own_ = few_said((stats_of.get(r["layer"]) or {}).get(k), r.get(f"{k}_n") or 0, fmt_.get(k) or metric_fmt(k)) if r.get(k) is not None else ""
            if own_:                       # deck181: a layer of fewer than 3 with the figure shows its companies' own figures
                few_.append(r["layer"])
                return own_
            got = _medn(None, r["n"], fmt_.get(k) or metric_fmt(k), n=r.get(f"{k}_n"), value=r.get(k))
            # e82 (LIVE18A-007): a layer's FFO median is of one basis, said on it
            return got + (f" ({r['ffo_basis']})" if k in ("ffo_share", "p_ffo") and r.get("ffo_basis") and r.get(k) is not None else "")
        head, widths = ["Layer"] + [c[1] for c in cols], [2.9] + [c[2] for c in cols]
        rows = [[adjacent_label(r["layer"], r.get("adjacent"))] + [cell(r, k) for k, _, _ in cols] for r in rows_c]
        # deck101 (the live R99 Alcoholic beverages deck: its ranking "highest in Spirits brand owning and bottling (its larger and smaller
        # halves together, 11.8%)" dropped from the value chain's page and the findings, 11.8% on no row of the table, the page left with no
        # headline; Airlines' "Hotels and resorts 27.9%" likewise): a layer split into halves by market value has a row of its own, its two
        # halves' companies together, right after its halves, so the figure every ranking of the whole layer states is on the table
        whole_rows = {w["of"][-1]: w for w in halves_rows([x for x in layers if x["layer"] in names_shown])
                      if all(h in {r["layer"] for r in rows_c} for h in w["of"])}
        for i in range(len(rows_c) - 1, -1, -1):
            w = whole_rows.get(rows_c[i]["layer"])
            if w:
                rows.insert(i + 1, [halves_label(w["layer"])] + [cell(w, k) for k, _, _ in cols])
        # deck181 (RC8): a layer with no figure at all is no row of dashes: named under the table
        blank_ = [r_[0] for r_ in rows if all_dash(r_)]
        rows = [r_ for r_ in rows if not all_dash(r_)] or rows
        head, rows, widths, _ = drop_empty(head, rows, widths)
        mark = {chain.get("highest"): UP, chain.get("lowest"): DOWN}
        mark.update({halves_label(w["layer"]): mark[w["layer"]] for w in whole_rows.values() if w["layer"] in mark})
        key = chain.get("measure") or "ebitda"
        # deck89 (owner, 25 Nov): the value chain's chart is its revenue by layer, beside a narrow table or under a wide one; the layers'
        # medians side by side are charted on "Layers side by side"
        charted = [r for r in rows_c if r.get("revenue")]
        chart = 2 <= len(charted) <= 14 and len(head) <= 5         # a wide table keeps the full width (R25; R34, GPT review of R31.5: label columns pressed to a few letters)
        tw = 7.3 if chart else CW
        # e79 (LIVE15A-012, the live R77 Semiconductors deck: "amounts in $ million" under "$191.7 bn" cells): the units read off the table's
        # amount column, wherever it stands (the companies' count is the column after the layer's name)
        at_ = next((i for i, h in enumerate(head) if str(h).lower().startswith("revenue")), 1)
        foot = [f"Each company's latest full year, amounts in {units_shown([x[at_] for x in rows if len(x) > at_], unit)}; how each figure is built: ⟦{NOTES_TITLE}⟧.",
                "Layer revenue: its companies added together; margins and returns: its median company"
                + (f" ({FEW_SAID})." if few_ else ".")]
        if blank_ and len(blank_) < len(rows_c):
            foot.append(f"No figure stored for the companies of {', '.join(blank_)}: no row.")
        foot.append(compare_note(chain, key))
        if intensity_note(chain):                 # n1: the figures behind "not ranked", so the suppression can be reproduced
            foot.append(intensity_note(chain))
        if chain.get("basis"):                    # R48: the comparison's companies by name, its rules and their figures
            foot.append(f"Each compared layer's companies by name, the rules and the capital figures: ⟦{COMPARE_TITLE}⟧.")
        if any((r.get("listed") or 0) > r["n"] for r in rows_c):          # lane m1: the two scopes named where a layer's counts differ
            foot.append(COMPANIES_NOTE)
        if any(r.get("adjacent") for r in rows_c):        # e54: which population each row is of
            foot.append((ADJACENT_NOTE_ABROAD if any(r.get("abroad") for r in rows_c) else ADJACENT_NOTE)
                        + f" The theme's totals are of its {population(v)['core']:,} core members with figures.")
        cons_ = consolidated_layers(shown)
        if cons_:                                          # e54: whole-company figures standing for a layer, said where its median is
            foot.append(CONSOLIDATED_HEAD + "; ".join(f"{k} ({n})" for k, n in cons_) + "; each layer's page names them.")
        prof_ = profiles_note([r for r in rows_c if not r.get("adjacent")], {x["layer"]: x for x in shown})
        if prof_:
            foot.append(prof_)
        # R34 (GPT review of R31.7, Defence: "No listed company is shown for x."): a layer name with no word in it is no layer to name
        none_ = [x["layer"] for x in layers if not x.get("companies") and re.search(r"[A-Za-z]{3,}", str(x.get("layer") or ""))]
        unsure_ = [x for x in empty if x not in none_ and re.search(r"[A-Za-z]{3,}", str(x or ""))]
        # y57 (R57, the audit of the live R56 decks, SW-6: "No listed company is shown for ... Payment networks and processors: none of the
        # companies the map named has a description that shows it does the work" while a member in "Other" says it processes payments): the
        # sentence only after no member's own words name the layer's work; a member whose words do is named, with the layer it sits in
        # r69e (the live R67 Fertilizers deck: "No listed company is shown for Distribution and trading, Property developers: no member of the
        # theme is placed there" beside a change log moving companies into both): a layer whose members are all beyond the companies whose
        # figures are worked out is said as that, with how many it lists, never as a layer nobody is placed in
        beyond = {}
        for mb in v.get("members") or []:
            if mb.get("layer") in none_ and mb.get("symbol"):
                beyond.setdefault(mb["layer"], set()).add(mb["symbol"])
        if beyond:
            foot.append("; ".join(f"{x}: {_n(len(beyond[x]), 'company', 'companies')} listed in it, none among the companies whose figures are "
                                  "worked out, so no figure of it is shown" for x in none_ if x in beyond) + ".")
        none_ = [x for x in none_ if x not in beyond]
        named_by = {x: words_naming(x, v) for x in none_}
        quiet = [x for x in none_ if not named_by[x]]
        if quiet:
            foot.append(f"No listed company is shown for {', '.join(quiet)}: no member of the theme is placed there, and no member's own words name its work.")
        for x in none_:
            if named_by[x]:
                foot.append(f"No company is placed in {x}; " + "; ".join(f"{possessive(nm)} own words name its work, and it sits in “{ly}”" for nm, ly in named_by[x][:3])
                            + (f"; and {len(named_by[x]) - 3} more" if len(named_by[x]) > 3 else "") + ".")
        if unsure_:
            foot.append(f"No slide for {', '.join(unsure_)}: none of its companies is in the theme (each one's own words describe other work).")
        if unplaced:
            foot.append(f"{_n(len(unplaced_cos), 'more company', 'more companies')} of the theme's industries the map doesn't place in a layer: {names5(unplaced_cos)}; "
                        "in every median and total, and in the appendix.")
        if figures_scope(v):              # r67e (P1-2): the map's members and the companies whose figures are worked out, said apart
            foot.append(figures_scope(v))
        # e54: room for the population, consolidated-figures and ways-of-earning notes too (the table goes on over more pages)
        fh = min(FOOT_H, len(wrap(" ".join(foot), BODY_MIN, CW)) * _lh(BODY_MIN) + 0.05)      # deck89: two lines on the page, the rest in the appendix
        th = BOT - TOP - fh - 0.2
        pages = table_pages(head, rows, widths, tw, th)
        # deck163b (the owner, 10-11 Dec: "a major lack of graphical representation ... graph explains everything better"): the page always
        # carries a picture of the layers. A table too wide for the bars beside it and too long for them under it keeps a strip of each layer's
        # share of the revenue under it instead, its rows going on to the next page where the strip needs their room
        capw = lambda x: whole_figures(amt(x))      # noqa: E731
        strip_items = glance_parts(charted, lambda r: r.get("revenue"), lambda r: adjacent_label(r["layer"], r.get("adjacent")), capw, "Other layers")
        strip_t, strip_how = "Each layer's share of the revenue, latest year", HOW["chain_strip"]
        sh_ = split_h(strip_items, CW, strip_t, strip_how) if len(strip_items) >= 2 else 0.0
        if not chart and sh_ and pages:
            tall0 = sum(table_layout({"head": head, "rows": pages[0], "widths": widths, "tight": True, "compact": True}, tw, 99)["heights"])
            bars0 = 2 <= len(charted) <= 14 and th - tall0 - 0.3 >= max(1.7, 0.22 * len(charted) + 0.45 - 0.22 * len(whole_rows)
                                                                     + how_h(HOW["chain_revenue"], (CW - 0.4) / 2))
            if not bars0 and th - tall0 - 0.3 < sh_ and th - sh_ - 0.3 >= 1.2:
                pages = table_pages(head, rows, widths, tw, th, first=(tw, th - sh_ - 0.3))
        for k, chunk in enumerate(pages):
            s = Slide("The value chain by layer" + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                      chain.get("line") or f"Each layer's companies, their revenue added together ({unit}), and the layer's median margins",
                      eyebrow=eb("The value chain"))
            # deck101: a layer's both-halves row takes no more than its share of a bar's room from the charts under the table
            need_ = max(1.7, 0.22 * len(charted) + 0.45 - 0.22 * len(whole_rows) + how_h(HOW["chain_revenue"], (CW - 0.4) / 2))
            tall, close_ = table_height(head, chunk, widths, tw), False
            if th - tall - 0.3 < need_:          # set close (11 pt) only when the chart needs the room
                tall, close_ = sum(table_layout({"head": head, "rows": chunk, "widths": widths, "tight": True, "compact": True}, tw, 99)["heights"]), True
            below = k == 0 and not chart and 2 <= len(charted) <= 14 and th - tall - 0.3 >= need_
            s.add("table", (M, TOP, tw, tall if below else th), head=head, rows=chunk, widths=widths, tight=below, compact=below and close_,
                  colors={(i, 0): mark[r[0]] for i, r in enumerate(chunk) if r[0] in mark and r[0]})
            rv = dict(title=f"Revenue by layer ({unit}, its companies added together)", cats=[adjacent_label(r["layer"], r.get("adjacent")) for r in charted],
                      vals=[r["revenue"] for r in charted], fmt=money_fmt(us), how=HOW["chain_revenue"])
            # beside it, the layers' median margin (a lender's ROE) where two layers or more have one of MIN_BASE companies (R21), the highest
            # and lowest the headline names marked (bar_marks)
            ranked = [r for r in rows_c if r.get(key) is not None and (r.get(f"{key}_n") or 0) >= MIN_BASE]
            mv = None
            if 2 <= len(ranked) <= 14:
                bcats, bcols = bar_marks(chain, ranked, key)
                from .intel.theme_data import MEASURE_LABEL
                mv = dict(title=f"Median {MEASURE_LABEL.get(key, 'EBITDA margin')} by layer", cats=bcats, vals=[r[key] for r in ranked], colors=bcols,
                          fmt="pctw" if whole and key == "ebitda" else "pct", how=HOW["chain_median"])
            if chart and k == 0:
                if mv and th >= 2 * 1.9 + 0.3 and bars_fit(rv["cats"], CW - tw - 0.35, (th - 0.3) / 2, rv["how"]) and \
                        bars_fit(mv["cats"], CW - tw - 0.35, (th - 0.3) / 2, mv["how"]):
                    s.add("hbars", (M + tw + 0.35, TOP, CW - tw - 0.35, (th - 0.3) / 2), **rv)
                    s.add("hbars", (M + tw + 0.35, TOP + (th - 0.3) / 2 + 0.3, CW - tw - 0.35, (th - 0.3) / 2), **mv)
                else:
                    s.add("hbars", (M + tw + 0.35, TOP, CW - tw - 0.35, th), **rv)
            elif below:              # bars no fatter than they need; the margins beside the revenue when both have room
                hh_ = min(th - tall - 0.3, 0.6 * len(charted) + 0.7)
                half = (CW - 0.4) / 2
                if mv and bars_fit(rv["cats"], half, hh_, rv["how"]) and bars_fit(mv["cats"], half, hh_, mv["how"]):
                    s.add("hbars", (M, TOP + tall + 0.3, (CW - 0.4) / 2, hh_), **rv)
                    s.add("hbars", (M + (CW - 0.4) / 2 + 0.4, TOP + tall + 0.3, (CW - 0.4) / 2, hh_), **mv)
                else:
                    s.add("hbars", (M, TOP + tall + 0.3, CW, hh_), **rv)
            elif k == 0 and sh_ and th - tall - 0.3 >= sh_:
                s.blocks[-1]["box"] = (M, TOP, tw, tall)              # the table at its height, the layers' strip under it
                s.blocks[-1]["tight"], s.blocks[-1]["compact"] = True, close_
                s.add("split", (M, TOP + tall + 0.3, CW, min(th - tall - 0.3, sh_ + 0.3)), title=strip_t, how=strip_how, items=strip_items)
            s.add("text", (M, BOT - fh, CW, fh), paras=[" ".join(foot)], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
        # deck89: no page of one chart after the table; "Layers side by side" charts the layers' medians
    elif v.get("members_with_figures") == 0 or not shown:
        left_out.append(("none", "the value chain's figures (no company has stored figures)"))

    # 4. each layer on ONE page (R18, the owner: the value chain alone ran 15 pages): what it does, its largest companies by market value with the
    # layer's median and range, its margins by year or by company; the full table is in the appendix, said with its page
    biz = v.get("business") or {}
    # R28 (the owner's review: "only important pages"): a layer with one confirmed company has no page of its own; it stays in the value
    # chain's table, and every such layer is one row of the "Layers of two companies or fewer" page after the layer pages
    # d1 (the outside review of the live Release 41 decks: IT's and Cybersecurity's 2-company layers, a page each, every median "– (2)"): a
    # layer of SMALL_MAX confirmed companies or fewer has no median and no page of its own; each is rows of the "Layers of two companies or fewer" page
    paged = [x for x in shown if confirmed_n(x) > SMALL_MAX] if chained else []
    small = [x for x in shown if x not in paged] if chained else []
    rolls: list[tuple] = []             # R35: (layer, in, left out, whether its page left a name off) of each layer with a company left out
    for i, layer in enumerate(paged):     # numbered as shown: a layer with no company leaves no gap (Layer 4, then Layer 6)
        from .intel.theme_data import calc_of
        # deck96 (the live Airlines deck: "Spicejet (no figures)  –  –  –  –" the second row of its layer's table, between companies with
        # figures): a company with no figure stored is listed after every company with figures
        # deck101 (8 live R99 decks: "Travels & Rentals Ltd (no figures)  –  –  –" above "Mach Travel Solutions Ltd (insufficient evidence)
        # ₹230 cr …"): after every company with figures, those left out of the layer's figures included
        cos = sorted(layer.get("companies") or [], key=lambda c: (calc_of(c)["why"] == "no revenue figure", c.get("status") == "unverified",
                                                                  bool(c.get("model_out")), -(c.get("cap") or 0), c.get("name") or ""))
        st = layer.get("stats") or {}
        title = f"Layer {i + 1} · {layer['layer']}"
        lwide = set(layer.get("company_wide") or []) | {c["symbol"] for c in cos if c.get("company_wide")}
        lwhole = whole or (bool([c for c in cos if c.get("ebitda") is not None]) and all(c.get("ebitda_dp") == 0 for c in cos if c.get("ebitda") is not None))
        unsure = {c["symbol"] for c in cos if c.get("status") == "unverified"}
        unmodelled = {c["symbol"] for c in cos if c.get("model_out")} - unsure       # R27: how it earns not shown clearly: out of the layer's figures
        from .intel.theme_data import calc_of
        nofig = {c["symbol"] for c in cos if calc_of(c)["why"] == "no revenue figure"}        # lane m1: its row says why it is in no median
        lend = is_lender_set(cos)
        cols = co_cols(cos)
        if not layer.get("official") and len({c.get("official_industry") for c in cos if c.get("official_industry")}) >= 2:
            cols = [("official_industry", "Industry", 1.7)] + cols        # an AI layer: the exchange's industry is a column, not a layer (R20)
        # LIVE7A-005/014: a row's mark is its one reason, in the order of its kept record (theme_data.calc_record: not confirmed, how it earns,
        # no revenue figure), then the whole company's figures, so the deck gives the reason the page gives (the live Automotive deck marked
        # Mahindra & Mahindra "(whole company)" where its page said its evidence doesn't show how it earns); each mark's note is said only
        # when a row carries it
        def tag(c):
            if c["symbol"] in unsure:
                # v55 (R55): a company whose membership is not checked yet (no words of its own stored) is never said to lack the work
                return "not checked yet" if c.get("evidence", "not_confirmed") != "not_confirmed" else "not confirmed"
            if c["symbol"] in unmodelled:
                if calc_of(c).get("abroad"):          # e79: based abroad, never "another business"
                    return ABROAD_TAG
                return ROLL_TAG.get(why_kind(calc_of(c)), "insufficient evidence")      # ex49: the reason's kind
            if c["symbol"] in nofig:
                return ROLL_TAG["no figure stored"]
            if c.get("basis_apart") and not calc_of(c).get("in"):          # e89: its revenue basis (excise duty) can't be checked
                return ROLL_TAG["revenue basis not confirmed"]
            if c.get("distress"):          # y57 (R57, TEL-5): its margins on its row, out of every median and range
                return "in distress"
            return "whole company" if c["symbol"] in lwide else "on its industry" if c.get("on_industry") else "own design" if c.get("own_goods") else \
                "on its words" if on_words(c) else LOW_TAG if c.get("read_low") else MAP_TAG if c.get("by_map") or c.get("by_words") else ""
        tags = {c["symbol"]: tag(c) for c in cos}
        # e54 (R54): a company whose whole-company figures, of another way of earning too, stand in the layer's figures says so on its row
        cons = consolidated_of(layer, cos)
        for c_, _ in cons:
            if not tags.get(c_["symbol"]):
                tags[c_["symbol"]] = "consolidated"
        # fix175 (the owner's live NBFC deck, 11 Dec: Grand Oak Canyons Distillery, a renamed NBFC with no stored figures, a row of "–" in
        # "Gold loan lenders and small NBFCs"): a company with no figure among the table's columns (only its year or industry) takes no row;
        # it is named once in the page's note line and stays in the appendix. Its place in the order: after every row (cos[:len(body)] are
        # the rows); the chart keeps its own rules
        blank = blank_rows(cos, cols, amt)
        if blank and len(blank) < len(cos):
            cos = [c for c in cos if c["symbol"] not in blank] + [c for c in cos if c["symbol"] in blank]
        else:
            blank = set()
        body = [[f"{c['name']} ({tags[c['symbol']]})" if tags[c["symbol"]] else c["name"]]
                + [co_cell(c, k, amt) for k, _, _ in cols] + [c.get("year") or "–"] for c in cos if c["symbol"] not in blank]
        ns = [(st.get(k) or {}).get("n") or 0 for k, _, _ in cols if k not in ("revenue", "revenue_b", "official_industry")]
        n_st = max(ns or [0])
        n_lay = layer.get("n") or len([c for c in cos if c["symbol"] not in unsure])
        label = f"Median of {_n(n_st, 'company', 'companies')}" if len(set(x for x in ns if x)) <= 1 and n_st >= MIN_BASE else "Median (companies)"
        med_row = [label + (" (company-wide figures)" if layer.get("stats_over") == "all" else "")] + \
            ["" if k in ("revenue", "revenue_b", "official_industry") else _medn(st.get(k), n_lay, (lambda x: _pcw(x, lwhole)) if k == "ebitda" else col_fmt(k)) for k, _, _ in cols] + [""]
        rng_row = ["Range"] + ["" if k in ("revenue", "revenue_b", "official_industry") or ((st.get(k) or {}).get("n") or 0) < MIN_BASE else
                               _span(st.get(k), (lambda x: _pcw(x, lwhole)) if k == "ebitda" else col_fmt(k, True)) for k, _, _ in cols] + [""]
        head = ["Company"] + [c[1] for c in cols] + ["Year"]
        widths = [2.6] + [c[2] for c in cols] + [1.1]
        # deck96 (the live Airlines and Hotels decks: "Median (companies)  –  –  –" under a layer of fewer than 3 companies with a figure): a
        # median row with no median in it is no row
        tail = ([] if no_median(med_row) else [med_row]) + ([rng_row] if n_st >= MIN_BASE else [])
        # y57 (R57, the audit of the live R56 decks, MD-9, SEMI-6: "Orthopedic and surgical device makers −0.5%" while its largest earn 22-27%;
        # Fabless 7.0% beside NVIDIA and Broadcom): the layer's companies' EBITDA margin together (revenue-weighted) as a row of its own when it
        # is more than AGG_GAP points from the median, so a few micro-caps don't stand for the layer's economics unseen
        agg = next((r_.get("aggregate") for r_ in (v.get("chain") or {}).get("rows") or [] if r_.get("layer") == layer.get("layer")), None)
        med_e = (st.get("ebitda") or {}).get("median")
        agg_said = ""
        if not lend and agg is not None and med_e is not None and abs(agg - med_e) > AGG_GAP and any(k == "ebitda" for k, _, _ in cols):
            tail.append(["Together (revenue-weighted)"] + [_pcw(agg, lwhole) if k == "ebitda" else "" for k, _, _ in cols] + [""])
            agg_said = f"EBITDA margin together {_pcw(agg, lwhole)} (revenue-weighted)"
        head, every, widths, _ = drop_empty(head, body + tail, widths)
        body, tail = every[:len(body)], every[len(body):]
        meds_ = [(nm_, _medn(st.get(k_), n_lay, f_)) for k_, nm_, f_ in ((("roe", "ROE", _pc),) if lend else (("ebitda", "EBITDA margin", lambda x: _pcw(x, lwhole)),))
                 + (("net", "net margin", _pc),)]
        meds_ = [f"median {nm_} {t_}" for nm_, t_ in meds_ if not t_.startswith("–")]           # a median under 3 companies isn't said (R20)
        if agg_said and meds_:
            meds_.insert(1, agg_said)
        # rv51 (R51, the outside review of the live Release 49 Real estate deck: 20 net margins above EBITDA left out unreconciled): the
        # layer's median net margin with them too, when leaving them out moves it as printed
        dag, alln = layer.get("one_off") or [], (layer.get("net_all") or {}).get("median")
        net_label = next((c[1] for c in cols if c[0] == "net"), None)
        if dag and alln is not None and (st.get("net") or {}).get("median") is not None and _pc(alln) != _pc(st["net"]["median"]) \
                and net_label in head:
            with_ = f"{_pc(alln)} with the {_n(len(dag), '† company', '† companies')}"
            at = head.index(net_label)
            if tail and tail[0][at] and not tail[0][at].startswith("–"):
                tail[0][at] = f"{tail[0][at]}; {with_}"             # the table shows it, so the header may say it (the provenance gate)
                meds_ = [x + f", {with_}" if x.startswith("median net margin") else x for x in meds_]
        # y57 (R57, the audit of the live R56 decks, FMCG-11: "1 figure is the whole company's ... medians.; 31 in this group in all"): the
        # header always starts with the layer's companies; the layer's own line (which figures are the whole company's) comes after them
        msg = layer_head(layer, cos, amt) + (f"; {', '.join(meds_)}" if meds_ else "")
        rc_ = rest_count(v) if layer.get("basis") == "rest" else None
        if rc_ and rc_[0] > len(cos):       # d1: one count of "Other" on every page: the group's whole count, and why this page lists fewer
            msg += (f"; {rc_[0]:,} in this group in all" + (f" ({rc_[3]:,} not placed yet)" if rc_[3] else "")
                    # deck101 (the live R99 Airlines deck: "the other 1 smaller companies whose figures ..."): one company said as one
                    + f", the other {_n(rc_[0] - len(cos), 'smaller company', 'smaller companies')} whose figures the deck doesn't work out")
        if layer.get("line"):
            msg += ". " + str(layer["line"]).strip()
            msg = msg.rstrip(".") + "."
        desc = layer.get("description") or ""
        unread_n = sum(1 for c in cos if c.get("unread"))
        # v55 (R55): which of them are not checked yet, by name, so a reader (and the deck check) can tell them from the in-scope companies
        # that fit none of the layers
        unread_names = [clean_name(c.get("name") or c.get("symbol") or "").rstrip(".") for c in cos if c.get("unread")]
        official = (("Companies that fit none of the map's layers, by the AI's answer or their own words"
                     + (f"; {unread_n} of them not placed yet ({', '.join(unread_names[:6])}{f' and {unread_n - 6} more' if unread_n > 6 else ''}): "
                        "no description of their own is kept, so nothing placed them." if unread_n else "."))
                    if layer.get("basis") == "rest" else
                    "Companies of the theme's list that the exchange files under this industry." if layer.get("by_industry") else
                    "The theme's own named companies that the layers above don't place." if layer.get("basis") == "list" else
                    "Companies the exchange classifies under this industry that the layers above don't place.") if layer.get("official") else ""
        common = recount_line(layer_common(layer), cos, unmodelled)          # deck181: the line's left-out count is the rows'
        if layer.get("adjacent"):          # d53 (R53): an adjacent layer said so where its companies are shown
            adj_ = layer["adjacent"]
            # fix20 (the live R75 US Oil and gas deck: "most of its companies' principal business is of listed in the US, based abroad"):
            # a layer of companies based abroad, or of holding companies, said as what they are (theme_data.adjacent_layer_said)
            common = (f"Adjacent participants: {adjacent_layer_said(adj_)}; shown here, in no total, median or ranking of the theme. "
                      + (common or "")).strip()
        card = {"title": "What this layer does", "lines": [clip(desc, 13, CW - 0.5, 3)] + [x for x in (common, official) if x], "note": AI_NOTE} if desc else \
            {"title": "Who is here", "lines": [x for x in (common, official) if x]} if official or common else None
        # deck89 (owner, 25 Nov: more room for the figures and a chart): what the layer does in two lines above its table, who wrote it said
        # with it; what its companies have in common and who is here go to the appendix's notes
        # deck89 round 2 (coordinator, 25 Nov: one line of intro at most above a table)
        # deck171 (the owner, 11 Dec: the line cut mid-sentence with "…"): its whole sentences in up to three lines, the first one whole
        # however long, the line given the height it needs; the rest, if any, in the appendix's notes
        lead_, full_ = "", f"What it does (written by AI, with no figures): {desc}" if desc else ""
        if desc:
            lead_ = said_whole(full_, 12, CW, 3)
        rest_ = [x for x in (common, official) if x]
        if not lead_ and rest_:
            full_ = rest_[0]
            lead_, rest_ = said_whole(rest_[0], 12, CW, 2), rest_[1:]
        if rest_ or lead_ != full_:
            page_notes.append([title, " ".join(([full_] if lead_ != full_ else []) + rest_)])
        card, intro_lead = None, [lead_] if lead_ else []
        hist = layer.get("history") or {}
        mkey, mname = ("roe", "ROE") if lend else ("ebitda", "EBITDA margin")
        # r60b (R60, deck_check's "outlier range" on the live R59 Software deck, p.30: a company spending ahead of its revenue, −1080.1% EBITDA
        # margin on $7 m, charted beside a 24.3% one, its bar's label printed on the layer's median row): a company counted apart from every
        # margin median and range (spending ahead of its revenue, or in distress) keeps its figure on its row and is not charted beside the
        # layer's others
        from .intel.theme_data import DEVELOPER_KEYS, DISTRESS_KEYS
        bars = [c for c in cos if c.get(mkey) is not None and c["symbol"] not in unsure | unmodelled and not not_meaningful(c, mkey)
                and not (c.get("developer") and mkey in DEVELOPER_KEYS) and not (c.get("distress") and mkey in DISTRESS_KEYS)]
        chart = None
        # deck89 (owner, 25 Nov): a layer's chart is its companies' market value, the largest first (each one's margins are on its row)
        # deck181 (RC4, the live IT services deck p.12: the chart drew ACS and Tera only, leaving out Black Box and Netweb, the layer's
        # largest; p.13 left out BLS beside Inventurus, both "(on its words)"): every company the page lists with a market value is drawn,
        # those left out of the layer's figures in grey, and who isn't drawn (no market value, beyond the largest) said with the chart
        chart = cap_chart(cos, unsure | unmodelled | {c["symbol"] for c in cos if not calc_of(c)["in"]}, money_fmt(us), HOW["layer_cap"])
        if chart:
            pass                     # the market value chart first; else the margins by year, else each company's margin
        elif len(hist.get("years") or []) >= 2 and not lend and (hist.get("n") or 0) >= MIN_BASE:       # an aggregate of 3 or more (R21)
            chart = {"kind": "lines", "title": f"Margins by year, the same {_n(hist.get('n') or 0, 'company', 'companies')}",
                     "cats": hist["years"], "series": [("EBITDA margin", hist["ebitda"], BLUE), ("Net margin", hist["net"], ORANGE)], "fmt": "pct", "labels": True,
                     "how": HOW["layer_lines"]}
        elif len(bars) >= 2:
            top = sorted(bars, key=lambda c: -(c[mkey] or 0))[:8]
            chart = {"kind": "hbars", "title": f"{mname} by company", "cats": [c["name"] for c in top], "vals": [c[mkey] for c in top],
                     "fmt": "pctw" if whole and mkey == "ebitda" else "pct", "colors": [DOWN if c[mkey] < 0 else BLUE for c in top],
                     "how": HOW["layer_bars"].format(what=mname)}
        fparts = []
        # l55 (R55): what its companies' places rest on, by state, the page's first note (a headline's figures are a table's: check_deck)
        lev = layer_evidence(v, layer, cos)
        if lev:
            fparts.append(lev)
        r_in, r_out = layer_roll(layer, cos, ("roe", "net") if lend else ("ebitda", "net"))
        rline = ""             # R35: who the "(4 in the layer's calculations)" are and why each other is not, where the rows can't say it (below)
        shown_tags = set(tags.values())
        if "whole company" in shown_tags:
            fparts.append("(whole company): it runs other businesses too, so its figures are the whole company's and left out of the medians.")
        if "on its industry" in shown_tags:          # d1
            # gl52 (R52): said as it is: its own words don't state how it earns (or there are none), and its official industry is the one most
            # of the layer's companies share, or the one the layer's name names
            fparts.append("(on its industry): its own words don't state how it earns; it is in the layer's figures by its official industry, "
                          "that of most of the layer's companies or the one the layer's name names.")
        if cons:                            # e54: and the layer's median note says what their figures bring in
            fparts.append(consolidated_note(cons, "consolidated" in shown_tags))
        if "own design" in shown_tags:      # ex49
            fparts.append("(own design): read as a retailer, its own words say it designs the goods it sells, so it sells products of its own, "
                          "as the layer's companies do, and is in the layer's figures.")
        if "on its words" in shown_tags:    # ex49 (G3); x57 (RC4 c): never "no other way of earning" from an absence of words
            fparts.append(ON_WORDS_NOTE + also_notes([c_ for c_ in cos if tags.get(c_["symbol"]) == "on its words"]))
        if LOW_TAG in shown_tags:           # x57 (RC4): the read at low confidence agrees with the layer it was placed in
            fparts.append(LOW_NOTE + also_notes([c_ for c_ in cos if tags.get(c_["symbol"]) == LOW_TAG]))
        if MAP_TAG in shown_tags:           # r572: the map placed it here, its own words contradicting nothing
            fparts.append(MAP_NOTE + also_notes([c_ for c_ in cos if tags.get(c_["symbol"]) == MAP_TAG]))
        if "not confirmed" in shown_tags:
            fparts.append("(not confirmed): its own words don't show this work, so it is left out of the medians and the revenue total.")
        for c_ in cos:          # v55: an adjacent kind of business too few for a layer of its own, said where it is
            if c_.get("fallback") and layer.get("basis") == "rest":
                fparts.append(f"{clean_name(c_['name']).rstrip('.')}: {c_['fallback']}.")
        for c_ in cos:          # v55: what is missing for each one not checked yet (no description of its own, or of the issuer it lists)
            if tags.get(c_["symbol"]) == "not checked yet":
                fparts.append(f"(not checked yet): {clean_name(c_['name'])}, {(c_.get('theme') or {}).get('unchecked') or 'its membership is not checked yet'}; "
                              "it is left out of the medians and the revenue total.")
        # ex49 (R48): each left-out mark's note says exactly why, per company where it differs: both ways of earning for a different revenue
        # model, what is missing for insufficient evidence (R34: every company left out carries its reason)
        fparts += kind_notes([c for c in cos if c["symbol"] in unmodelled], shown_tags)
        nf_note = f"({ROLL_TAG['no figure stored']}): no revenue or other figure is stored for it, so it is in none of this layer's medians or totals."
        if nofig:           # lane m1: every company left out of a layer's calculations carries its reason on its row or in the roll's line
            fparts.append(nf_note)
        if any(c.get("one_off") for c in cos):
            fparts.append(f"{ONE_OFF}: {ONE_OFF_NOTE} ({ANOMALY_WHY}); left out of the net margin's median.")
        if any(c.get("gain") and not c.get("one_off") for c in cos):
            fparts.append(f"{GAIN}: {GAIN_NOTE}.")
        hurt = [c for c in cos if c.get("distress")]
        if hurt:                            # y57 (R57, TEL-5): each one with its reason
            fparts.append("(in distress): " + "; ".join(f"{clean_name(c['name'])}, {c['distress']}" for c in hurt[:4])
                          + (f"; and {len(hurt) - 4} more" if len(hurt) > 4 else "") + "; its margins and returns are shown on its row and left out of "
                          "every median and range.")
        if any(not_meaningful(c, k) for c in cos for k in ("ebitda", "net")):          # r60b (LIVE9A-012)
            fparts.append(f"{NM_NOTE}.")
        if any(not_meaningful(c, "nii_assets") for c in cos):          # r62
            fparts.append(f"{NM_SPREAD_NOTE}.")
        bl_ = basis_line([c for c in cos if c.get("status") != "unverified"])    # r62: the revenue basis under the figures it is of
        if bl_:
            fparts.append(bl_)
        if any(c.get("nc") for c in cos):
            fparts.append("n.c.: not comparable, the figure is on another basis than the rest of its column (latest full year against filed "
                          "results annualised), so it is left out of the median.")
        if fparts:
            # deck89 (owner, 25 Nov: short footnotes): what the marks on the layer's rows mean and who is in its figures, in full in the
            # appendix's notes; the page keeps one line that says where
            page_notes.append([title, " ".join(fparts)])
            # deck96 (the live decks: "What the marks on its rows mean, and who is in its figures: p. 28", a page with the key to the marks
            # and no layer's list): the pointer says what the page it names shows, and where each company's own reason is
            fparts = [f"{MARKS_POINTER}: ⟦{METHOD_TITLE}⟧; {REASON_WHERE}."]
            # deck163 (the owner, 11 Dec: "what is this weird symbol we have"): the marks on this page's rows said in plain words on the page
            cells_ = " ".join(str(c.get("text") if isinstance(c, dict) else c) for r_ in body for c in r_)
            said_marks = [w for m_, w in ((ONE_OFF, f"{ONE_OFF} a net margin above its operating margin that its filed figures "
                                                   "don't explain: read it with care"),
                                          (GAIN, f"{GAIN} a net margin lifted by a gain outside the business that its filings show"),
                                          (VERIFIED_MARK + " ", f"{VERIFIED_MARK} checked against its filed statement lines")) if m_ in cells_ + " "]
            if said_marks:
                fparts = ["; ".join(said_marks) + "."] + fparts
        if blank:              # fix175: the companies given no row, named once
            fparts.append(no_figures_line([c for c in cos if c["symbol"] in blank]))
        chh = 0.0
        intro = list(intro_lead)
        below = TOP + (len(wrap(intro[0], 12, CW)) * _lh(12) + 0.15 if intro else 0)
        rest_h = REST_H if len(body) > 1 else 0
        def foot(parts):            # the page's notes and the room they need: who is in the calculations, then what the marks mean
            ps = [x for x in (rline, " ".join(parts)) if x]
            return ps, (sum(note_h(x) for x in ps) + 0.06 * (len(ps) - 1) + 0.12) if ps else 0
        fnote, fh = foot(fparts)
        room = BOT - fh - below

        def fits(tw_):
            k = len(body)
            while k > 1 and tab_h(head, body[:k] + tail, widths, tw_) > room - (rest_h if k < len(body) else 0):
                k -= 1
            return k
        chart0 = chart                     # deck89: kept for a place under the table when there is none beside it
        if chart and len(head) > 8:          # a wide table (a lender's own measures and its filed figures, R23) keeps the full width: no words broken
            chart = None
        # deck181 (RC10, the live Automotive deck p.10: "11.3% to / 36.0%", a range on two lines in a table narrowed for the chart beside it):
        # the industry column gives its room first (the appendix keeps it), else the chart goes under the table
        if chart and tail_wraps(head, body, tail, widths, CW - 3.9):
            j_ = head.index("Industry") if "Industry" in head else None
            if j_ is not None:
                head, widths = head[:j_] + head[j_ + 1:], widths[:j_] + widths[j_ + 1:]
                body, tail = [r_[:j_] + r_[j_ + 1:] for r_ in body], [r_[:j_] + r_[j_ + 1:] for r_ in tail]
            if tail_wraps(head, body, tail, widths, CW - 3.9):
                chart = None
        tw = CW - 3.9 if chart else CW
        k_fit = fits(tw)
        if chart and k_fit == len(body) and fits(CW - 4.7) == len(body) and tab_whole(head, body + tail, widths, CW - 4.7) \
                and not tail_wraps(head, body, tail, widths, CW - 4.7):
            tw = CW - 4.7              # deck89 round 2: a wider chart where the table keeps every row and every word
        if chart and k_fit < len(body) and fits(CW) > k_fit:      # the companies before the chart: a table that shows more of them goes full width
            chart, tw, k_fit = None, CW, fits(CW)
        if chart and k_fit == len(body) and fits(CW) == len(body) and name_lines(head, body + tail, widths, tw) > 2 >= name_lines(head, body + tail, widths, CW) \
                and room - tab_h(head, body + tail, widths, CW) - 0.3 >= max(1.6, 0.26 * len(chart.get("cats") or []) + 0.45) + how_h(chart.get("how"), CW):
            # deck171: names that beside the chart would take three lines or more ("Assorted / Credit / Services 0") keep one or two at the full
            # width, the chart under the table where every row shows and its bars have their room
            chart, tw = None, CW
        # deck89: a page that shows every company still names who is in its figures when a row left out of them carries no mark that says so
        left_tags = {"not confirmed", "not checked yet", ABROAD_TAG, *ROLL_TAG.values()}
        untagged_out = any(tags.get(c["symbol"]) not in left_tags for c in cos if not calc_of(c)["in"])
        if r_out and (k_fit < len(body) or untagged_out):
            # R35 (GPT reviews of R31.5-R31.9, live IT: "13 companies (4 in the layer's calculations)", three rows shown, nobody named): the
            # page doesn't show every company, so a line of its own names who is in and why each other is not. A page that shows them all
            # says it on their rows ("(insufficient evidence)", "(different model)", "(not confirmed)") and keeps its room for them.
            rline, rcut = roll_line(r_in, r_out)
            rolls.append((layer["layer"], r_in, r_out, rcut))
            fnote, fh = foot(fparts)
            room = BOT - fh - below
            k_fit = fits(tw)
            if chart and fits(CW) > k_fit:
                chart, tw, k_fit = None, CW, fits(CW)
        # d1 (the outside review of the live Release 41 decks: "The largest 1 of 78 by market value", a layer page with one row): a layer's page
        # shows at least LAYER_ROWS_MIN of its companies (all of a smaller layer): first without the chart, then without the industry
        # column (the appendix keeps it), then with the layer's description cut to two lines
        want = min(LAYER_ROWS_MIN, len(body))
        if k_fit < want and chart:
            chart, tw = None, CW
            k_fit = fits(tw)
        if k_fit < want and "Industry" in head:
            j_ = head.index("Industry")
            head, widths = head[:j_] + head[j_ + 1:], widths[:j_] + widths[j_ + 1:]
            body, tail = [r_[:j_] + r_[j_ + 1:] for r_ in body], [r_[:j_] + r_[j_ + 1:] for r_ in tail]
            k_fit = fits(tw)
        if k_fit < want and card:
            # the card's words as a paragraph at the notes' size above the table (what the layer does, in two lines of whole sentences
            # where they fit, who wrote it, and what its companies have in common)
            ai_ = "written by AI from general knowledge, with no figures"
            lead = ""
            for n_l in (1, 2, 3):                 # the fewest lines of whole sentences that say what it does
                lead = clip(f"What this layer does ({ai_}): {desc}", BODY_MIN, CW, n_l) if desc else ""
                if lead and lead[-1:] in ".!?":
                    break
            lead = lead if lead and lead[-1:] in ".!?" else (f"What this layer does ({ai_}): {desc}" if desc else "")
            intro = [x for x in [lead] + [x for x in card["lines"] if x and x != card["lines"][0]] if x] if desc else list(card["lines"])
            card, chh = None, 0.0
            below = TOP + sum(note_h(x) for x in intro) + 0.06 * (len(intro) - 1) + 0.1
            room = BOT - fh - below
            k_fit = fits(tw)
        if k_fit < want and rline:          # the roll's line names fewer of each group (every one is in the appendix)
            for short in (False, True):        # ex49: each reason in full where it fits its lines, else its kind alone (in full in the appendix)
                in_, out_, _ = roll_words(r_in, r_out, max(1, ROLL_NAMES // 3), short)
                rline = roll_said(len(r_in), len(r_in) + len(r_out), len(r_out), in_, out_, True)
                if len(wrap(rline.replace(f"⟦{ROLL_TITLE}⟧", "p. 00"), BODY_MIN, CW)) <= ROLL_LINES:
                    break
            rolls[-1] = (layer["layer"], r_in, r_out, True)
            fnote, fh = foot(fparts)
            room = BOT - fh - below
            k_fit = fits(tw)
        fparts_all = list(fparts)          # y57: every note, before those of marks no shown row carries are dropped
        on_page = {c["symbol"] for c in cos[:k_fit]}
        on_tags = {tags[x] for x in on_page}
        # ex49: a left-out mark's note (each kind's, kind_notes) and the own-design note only with a row on the page that carries it
        drop = [p for p in fparts for t_ in ("different model", "another business", "insufficient evidence", "own design", "on its words", LOW_TAG, MAP_TAG, "in distress",
                                             ABROAD_TAG)
                if p.startswith(f"({t_})") and t_ not in on_tags]
        drop += [p for p in fparts if p.startswith("(whole company)") and "whole company" not in on_tags]
        drop += [p for p in fparts if p.startswith("(on its industry)") and "on its industry" not in on_tags]
        if "consolidated" not in on_tags:          # e54: no marked row shown: the note names them without the mark
            fparts = [consolidated_note(cons, False) if p.startswith("(consolidated)") else p for p in fparts]
            fnote = foot(fparts)[0]
        drop += [nf_note] if not nofig & on_page else []
        if rline and not unsure & on_page:          # R35: the roll's line says who isn't confirmed, so the mark's own note goes with its rows
            drop += [p for p in fparts if p.startswith("(not confirmed)")]
        if (unmodelled or rline or nofig or lwide or {"on its industry", "own design", "on its words", LOW_TAG, MAP_TAG, "consolidated", "in distress"} & shown_tags) and any(p in fparts for p in drop):       # no marked row shown: its note isn't either
            fparts = [p for p in fparts if p not in drop]
            fnote, fh2 = foot(fparts)
            if rline and fh2 < fh:          # R35: the roll's line took room from the table: the room the dropped notes leave goes back to its rows,
                room_was, room = room, BOT - fh2 - below        # unless a row that comes back carries a mark whose note was just dropped
                k2 = fits(tw)
                if k2 > k_fit and not {c["symbol"] for c in cos[k_fit:k2]} & (unmodelled | unsure | nofig):
                    k_fit = k2
                else:
                    room = room_was
            fh = fh2
        # y57 (R57, the audit of the live R56 decks: Biotech's largest layer printed its table's heading and no row, its notes over the line
        # under it; Software's "The largest 1 of 12", 60 layer pages under min(5, N) rows): a page that can't show min(5, N) of its companies
        # under its notes, or whose table can't hold the rows it is given, sends its notes (and then all but the first line of its intro) to a
        # notes page right after it, so its table keeps the room
        cont: list = []

        def short_of(k_, room_):
            return k_ < want or tab_h(head, body[:k_] + tail, widths, tw) > room_ - (REST_H if k_ < len(body) else 0) + 1e-6
        if short_of(k_fit, room) and (fnote or len(intro) > 1):
            room = BOT - below
            k_fit = fits(tw)
            if short_of(k_fit, room) and len(intro) > 1:
                cont_intro, intro = intro[1:], intro[:1]
                below = TOP + note_h(intro[0]) + 0.1
                room = BOT - below
                k_fit = fits(tw)
            else:
                cont_intro = []
            on_now = {c["symbol"] for c in cos[:k_fit]}
            tags_now = {tags[x] for x in on_now}
            keep = []
            for p_ in fparts_all:            # the notes of the marks the shown rows carry, as the rules above keep them
                if any(p_.startswith(f"({t_})") and t_ not in tags_now for t_ in ("different model", "another business", "insufficient evidence",
                                                                                   "own design", "on its words", "whole company", "on its industry",
                                                                                   "in distress")):
                    continue
                if (p_ == nf_note and not nofig & on_now) or (p_.startswith("(not confirmed)") and rline and not unsure & on_now):
                    continue
                keep.append(consolidated_note(cons, False) if p_.startswith("(consolidated)") and "consolidated" not in tags_now else p_)
            cont = cont_intro + foot(keep)[0]
            fnote, fh = [], 0.0
        # r60b (R60, the owner's review of the live R59 decks: Medical devices p.27 and Restaurants p.22 held one membership note and the
        # footer): notes of SPARSE_LINES lines or fewer never go on a page of their own; they go with the layer's next companies on its
        # "(continued)" page (a page that shows every company sends its last one there)
        carry = bool(cont) and sum(len(wrap(x, BODY_MIN, CW)) for x in cont) <= SPARSE_LINES
        if carry and k_fit >= len(body) and k_fit > 1:
            k_fit -= 1
            while k_fit > 1 and tab_h(head, body[:k_fit] + tail, widths, tw) > room - REST_H:
                k_fit -= 1
        elif carry and k_fit >= len(body):
            carry = False
        # deck163b (the owner, 10-11 Dec: "a major lack of graphical representation"): a layer page whose table takes the full width and has
        # no room for its chart under it keeps a strip of each company's share of the layer's revenue under the table. Where the strip needs
        # the room of a few rows, the last plain rows (no mark, nobody left out of the figures unsaid) go to the appendix's table, as every
        # row past the page does; never below the page's minimum of rows
        strip_l, need_l = None, 0.0
        n_bars = len(chart0.get("cats") or chart0.get("series") or []) if chart0 else 0
        bars_h = max(1.6, 0.26 * n_bars + 0.45) + (how_h(chart0.get("how"), CW) if chart0 else 0.0)
        if not chart and not carry and k_fit >= want:
            in_ = [c for c in cos if c["symbol"] not in unsure | unmodelled and calc_of(c)["in"] and (c.get("revenue") or 0) > 0]
            capw = lambda x: whole_figures(amt(x))      # noqa: E731
            # each name without its legal ending ("Limited"), so the legend keeps three columns
            items_l = glance_parts(in_, lambda c: c.get("revenue"), lambda c: label_forms(clean_name(c.get("name") or c.get("symbol") or ""), deep=False)[-1],
                                   capw, "The other companies", 3)
            if len(items_l) >= 2:
                strip_l = dict(title="Each company's share of the layer's revenue, latest year", how=HOW["layer_strip"], items=items_l)
                need_l = split_h(items_l, CW, strip_l["title"], strip_l["how"])
            full_under = chart0 and k_fit == len(body) and tw == CW and room - tab_h(head, body + tail, widths, CW) - 0.3 >= bars_h
            if strip_l and not full_under:
                def free(k_):
                    return room - tab_h(head, body[:k_] + tail, widths, tw) - (REST_H if k_ < len(body) else 0) - 0.3
                k2 = k_fit
                while free(k2) < need_l and k2 > want and (k2 < len(body) or not r_out) and not tags.get(cos[k2 - 1]["symbol"]) \
                        and cos[k2 - 1]["symbol"] not in unsure | unmodelled | nofig:
                    k2 -= 1
                if free(k2) >= need_l:
                    k_fit = k2
                else:
                    strip_l = None
            else:
                strip_l = None
        s = Slide(title, msg, eyebrow=eb("The value chain"))
        if card:
            s.add("cards", (M, TOP, CW, chh), cols=1, fill=True, items=[card])
        elif intro:
            s.add("text", (M, TOP, CW, below - TOP - 0.1), paras=intro, size=12 if intro == intro_lead else BODY_MIN, floor=BODY_MIN, color=INK2)
        th = room - (REST_H if k_fit < len(body) else 0)
        # deck89: a chart that has no room beside the table goes under it, where every row shows and room is left for its bars
        tall_ = tab_h(head, body[:k_fit] + tail, widths, CW)
        under = not chart and chart0 and k_fit == len(body) and tw == CW and room - tall_ - 0.3 >= bars_h
        if under or chart:
            strip_l = None
        # deck89 round 2 (coordinator: the table and chart fill the page): a table that shows every company beside its chart, or alone, takes
        # the page's height, its rows a little taller
        if strip_l:
            th = tall_
        s.add("table", (M, below, tw, tall_ if under else th), head=head, rows=body[:k_fit] + tail, widths=widths, strong=list(range(k_fit, k_fit + len(tail))),
              tight=bool(under or strip_l or k_fit < len(body)), compact=True)
        if "Industry" in head and not names_whole(s.blocks[-1]):
            # deck101 (the live R99 Fertilizers deck: "Chambal Fertilizers…", "Rashtriya Chemicals…", "Fertilizers & Chemicals…", the names
            # cut beside the chart to keep an industry column that says "Fertilizers" on most rows): a company's name is never cut to keep the
            # industry column (the appendix and the theme's page keep it); its width goes to the other columns
            tb = s.blocks[-1]
            j_ = tb["head"].index("Industry")
            tb["head"] = tb["head"][:j_] + tb["head"][j_ + 1:]
            tb["widths"] = tb["widths"][:j_] + tb["widths"][j_ + 1:]
            tb["rows"] = [r_ if isinstance(r_, dict) else r_[:j_] + r_[j_ + 1:] for r_ in tb["rows"]]
            if tb.get("numeric"):
                tb["numeric"] = tb["numeric"][:j_] + tb["numeric"][j_ + 1:]
            head = tb["head"]
        if chart:
            c = dict(chart)
            s.add(c.pop("kind"), (M + tw + 0.4, below, CW - tw - 0.4, room), **c)
        elif under:
            c = dict(chart0)
            s.add(c.pop("kind"), (M, below + tall_ + 0.3, CW, room - tall_ - 0.3), **c)
        if k_fit < len(body):
            s.add("text", (M, below + th + 0.04, CW, REST_H - 0.04), paras=[f"{shown_label(cos, k_fit)}; every one: appendix, ⟦Every company's figures⟧."],
                  size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        if strip_l:
            y_l = below + th + (REST_H if k_fit < len(body) else 0) + 0.3
            s.add("split", (M, y_l, CW, min(below + room - y_l, need_l + 0.4)), **strip_l)
        if fnote:
            s.add("text", (M, BOT - fh + 0.08, CW, fh - 0.08), paras=fnote, size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
        # r572 round 2 (the live R57.1 decks: "Fabless chip design: The largest 4 of 38", "eVTOL and drone aircraft developers: The largest 4
        # of 20", five layer pages under min(5, N) rows after every step above, their long names wrapping over three lines): the next of its
        # companies go on a page of their own right after it, "<layer> (continued)", until min(5, N) of them are shown
        ch2 = sum(note_h(x) for x in cont) + 0.06 * (len(cont) - 1) + 0.12 if cont else 0.0
        if k_fit < want or carry:
            more = body[k_fit:]
            room_c = BOT - TOP - REST_H - (ch2 if carry else 0.0)
            k_c = len(more)
            while k_c > 1 and tab_h(head, more[:k_c], widths, CW) > room_c:
                k_c -= 1
            k_c = max(k_c, min(len(more), want - k_fit))
            if carry and tab_h(head, more[:k_c], widths, CW) > room_c:
                carry, room_c = False, BOT - TOP - REST_H          # (the rows it must show leave the notes no room: they keep a page)
                k_c = len(more)
                while k_c > 1 and tab_h(head, more[:k_c], widths, CW) > room_c:
                    k_c -= 1
                k_c = max(k_c, min(len(more), want - k_fit))
            s3 = Slide(f"{title} (continued)", f"Its companies {k_fit + 1} to {k_fit + k_c} of {len(cos)}"
                       + (", and who is in the layer's calculations" if carry else ""), eyebrow=eb("The value chain"))
            th3 = min(room_c, tab_h(head, more[:k_c], widths, CW))
            s3.add("table", (M, TOP, CW, th3), head=head, rows=more[:k_c], widths=widths, tight=True, compact=True)
            s3.add("text", (M, TOP + th3 + 0.04, CW, REST_H - 0.04),
                   paras=[f"Companies {k_fit + 1} to {k_fit + k_c} of {len(cos)}, in the order of the table before; every one: appendix, "
                          f"⟦Every company's figures⟧."], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            if carry:
                s3.add("text", (M, TOP + th3 + REST_H + 0.08, CW, min(ch2, BOT - TOP - th3 - REST_H - 0.08)), paras=cont, size=BODY_MIN,
                       floor=BODY_MIN, color=MUTED)
            slides.append(s3)
        if cont and not carry:
            s2 = Slide(f"{title} (notes)", "Who is in the layer's calculations, and what its table's marks mean", eyebrow=eb("The value chain"))
            s2.add("text", (M, TOP, CW, min(BOT - TOP, ch2)), paras=cont, size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s2)

    # r60: a layer kept with one company on its own words (single_kept) shows those words, on the page, even as its one row
    if sum(confirmed_n(x) for x in small) >= 2 or any(x.get("single_kept") for x in small):      # LIVE6-008: no page for a table of one row: one such layer is a row of the value chain's
        _smaller_layers(slides, small, amt, eb("The value chain"), money_fmt(us))         # table and its company a row of the appendix

    # the operating figures of every layer and sub-theme on one or two pages, each company once, grouped by layer (R18: a page for each layer,
    # and HDFC Bank's figures on two layers' pages); the rest of a long list is in the appendix
    if not chained:
        section("", "The companies", f"{cov['line']}.")
    groups_b, seen_b = [], set()
    for g in [{"name": x.get("layer"), "rows": x.get("rows") or []} for x in biz.get("layers") or []] + list(biz.get("subs") or []):
        if g["name"] in {x["layer"] for x in unplaced}:
            g = {**g, "name": "Not placed in a layer"}
        fresh = [r for r in g.get("rows") or [] if r["symbol"] not in seen_b]
        if fresh:
            groups_b.append((g["name"], fresh))
            seen_b |= {r["symbol"] for r in fresh}
    n_biz = sum(len(rows_) for _, rows_ in groups_b)
    if n_biz and n_biz < MIN_BASE:            # one or two companies' figures: no page of their own; data confidence says how many (R21)
        groups_b = []
    if groups_b:
        flat = []
        for name, rows_ in groups_b:
            if len(groups_b) > 1:
                flat.append({"group": name or "–"})
            flat += rows_
        before = len(slides)
        _biz_slides(slides, "Operating figures", flat, eb(vc_part), now_d)
        made = slides[before:]
        if len(made) > 1:              # one page (R19): the rest of the companies' figures are on the theme's page
            del slides[before + 1:]
            kept = sum(1 for b in made[0].blocks if b["kind"] == "table" for r in b["rows"] if not isinstance(r, dict))
            made[0].title = "Operating figures"
            made[0].subtitle = (f"Operating figures filed with the exchange between results, as filed: {kept} of "
                                f"{sum(1 for r in flat if 'group' not in r)} companies' figures; the rest are on the theme's page")       # R20: the rows, not the headings

    # 5. sub-themes (deck89, owner 25 Nov: "Sub-themes" repeats the layers): no page; how many there are, and that each with its companies is on
    # the theme's page, is said in the appendix's "Method and coverage"
    all_subs = v.get("subs") or []
    subs = [sub for sub in all_subs if sub.get("companies")]           # a sub-theme with no confirmed company is a count, not a row

    # 5b. industry economics: the layers side by side, what moved the aggregate margin, and the questions the figures raise (R17-015)
    if chained:
        _economics(slides, v, shown, sec, ebm, eb("Industry economics"), section, lender)

    # 6. the appendix: ONE compact table of every confirmed company's key figures, one row each, so any figure can be checked (R19)
    layer_of = {c["symbol"]: x["layer"] for x in layers for c in x.get("companies") or []}
    prof_of = {c["symbol"]: c.get("profile") for x in layers for c in x.get("companies") or []}          # R25: an insurer has no GNPA column
    from .intel.theme_data import has_figures as figs_of        # q1: the dive's own rule for "with figures", so the appendix counts as page 4 does
    confirmed_ = [x for x in sec.get("leaders") or [] if status.get(x["symbol"]) != "unverified"]
    bare = [x for x in confirmed_ if not figs_of(x)]           # a stored page with no key figure isn't "with figures" (R20)
    lead = sorted((x for x in confirmed_ if figs_of(x)), key=lambda x: -(x.get("cap") or 0))
    # R36 (GPT review of the live R33 Retail deck: "Leslie's, Inc." on two identical rows): one company listed under two symbols is one row
    seen_, once_ = set(), []
    for x in lead:
        key_ = (re.sub(r"[^a-z0-9]+", " ", clean_name(str(x.get("name") or "")).lower()).strip(), x.get("revenue"))
        if key_[0] and key_[1] is not None and key_ in seen_:
            continue
        seen_.add(key_)
        once_.append(x)
    lead = once_
    # l55 (R55): the appendix's companies by evidence state, never "confirmed" as one total
    of_ = evidence_of(v)
    mix_ = evidence_mix(of_(x["symbol"]) for x in lead) if of_ else None
    lead_mix = evidence_words(mix_) if mix_ and not mix_["membership_unverified"] and not mix_["not_confirmed"] else ""
    # y57 (R57, PAY-9): the appendix lists adjacent participants too: its count says how many are core members, the cover's count
    adj_ = {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")} | {c.get("symbol") for b in layers if b.get("adjacent")
                                                                                    for c in b.get("companies") or []}
    # deck181 (RC5, the live Hospitals, FMCG and Power decks: the cover's "Core with figures 52" beside the appendix's "50 core members"): one
    # count of the core, the cover's (the dive's members in every total); the appendix's rows that aren't are its adjacent participants (the
    # dive marks each one's row) and, apart, those left out of every total for another way of earning
    row_ = {c["symbol"]: c for b in layers for c in b.get("companies") or [] if c.get("symbol")}
    if any("adjacent" in c for c in row_.values()):
        adj_ = {x["symbol"] for x in lead if (row_.get(x["symbol"]) or {}).get("adjacent")} | \
            {x["symbol"] for x in lead if x["symbol"] not in row_ and x["symbol"] in adj_}
    n_adj = sum(1 for x in lead if x["symbol"] in adj_)
    n_core = len(lead) - n_adj
    apart_n = n_core - cov["n"] if n_adj and 0 <= cov["n"] < n_core else 0
    lead_core = (f": {n_core - apart_n:,} core members, {_n(apart_n, 'company', 'companies')} left out of every total and "
                 f"{_n(n_adj, 'adjacent participant')}" if apart_n else f": {n_core:,} core members and {_n(n_adj, 'adjacent participant')}") if n_adj else ""
    # deck96 (the live Automotive deck: "Bajaj Finance Limited is the largest at ₹6.83 lakh cr", a lender, an adjacent participant): the
    # company the heading names as the largest is the largest core member
    top_ = next((x for x in lead if x["symbol"] not in adj_), lead[0] if lead else None)
    top_said = (f"{top_['name']} is the largest{' core member' if n_adj else ''} at {cap(top_.get('cap'))}") if top_ else ""
    if lead:
        # short headings on one line, so 20 or more rows fit a page (R20: 8 rows a page)
        lcols = [("revenue", "Revenue", 1.15), ("sales_1y", "Growth", 0.95), ("ebitda", "EBITDA", 0.95), ("net", "Net", 0.9), ("roce", "ROCE", 0.85)]
        if any(x.get("bank") for x in lead):
            lcols += [("roe", "ROE", 0.85)] + ([("gnpa", "GNPA", 0.85)] if any(x.get("bank") and (x.get("profile") or prof_of.get(x["symbol"])) != "insurer" for x in lead) else [])
        lcols += [("pe", "P/E", 0.8), ("pb", "P/B", 0.8)]
        lcols[0] = revenue_col(lead, lcols[0])            # r67e (P1-3): a bank's revenue basis beside its figure
        lcell = {"sales_1y": lambda x: _chg(x.get("sales_1y")), "pe": lambda x: _times(x.get("pe")), "pb": lambda x: _times(x.get("pb"))}
        head = ["Company", "Layer", "Market value"] + [c[1] for c in lcols]
        widths = [2.5, 1.9, 1.2] + [c[2] for c in lcols]
        rows = [[name_of(x["symbol"], x["name"]), layer_of.get(x["symbol"]) or "–", cap(x.get("cap"))]
                + [lcell.get(k, lambda x, k=k: co_cell(x, k, amt))(x) for k, _, _ in lcols] for x in lead]
        # deck89 round 2 (coordinator, 25 Nov: no figure-sources pages): a figure checked against the company's filed statement lines carries
        # the mark on its own row (a gain outside the business already carries ‡, verified too)
        at_ = {x["symbol"]: i for i, x in enumerate(lead)}
        marked_ = False
        for rec in source_records(v.get("checks") or {}):
            i, lab = at_.get(rec.get("symbol")), FIG_LABEL.get(rec.get("key"))
            if rec.get("state") != "verified_extreme" or i is None or lab not in head:
                continue
            j = head.index(lab)
            if rows[i][j] not in ("", "–") and not rows[i][j].endswith((GAIN, VERIFIED_MARK)):
                rows[i][j] += VERIFIED_MARK
                marked_ = True
        syms_ = [x["symbol"] for x in lead]
        if len({r[1] for r in rows}) <= 1:              # one layer for every company says nothing: no column (R19)
            head, rows, widths = [head[0]] + head[2:], [[r[0]] + r[2:] for r in rows], [widths[0]] + widths[2:]
        head, rows, widths, _ = drop_empty(head, rows, widths)
        note = ("Latest full year: revenue, its growth, EBITDA and net margins, ROCE; P/E on the last four quarters (–: a loss over them, or no "
                "four quarters stored)."
                + (" (whole company): whole-company figures." if wide else "")
                # e89: its margins are on that revenue and in no median; P/E and P/B are of its profit and book, whatever the revenue's basis
                + (f" ({ROLL_TAG['revenue basis not confirmed']}): its revenue's basis (with or net of excise duty) can't be checked against "
                   "the others', so its revenue and margins are in no total or median; its P/E and P/B do not rest on revenue."
                   if any(x["symbol"] in basis_ for x in lead) else "")
                + (f" {ONE_OFF} {ONE_OFF_NOTE}." if any(x.get("one_off") for x in lead) else "")
                + (f" {GAIN} {GAIN_NOTE}." if any(x.get("gain") and not x.get("one_off") for x in lead) else "")
                + (f" {VERIFIED_MARK} {VERIFIED_NOTE}." if marked_ else "")
                + (f" {NM_NOTE}." if any(not_meaningful(x, k) for x in lead for k in ("ebitda", "net")) else "")
                + (f" {basis_line(lead)}" if basis_line(lead) else ""))          # r62: the revenue basis beside the revenue
        # deck171 (the owner, 11 Dec: "No reported figures yet: …" under every one of 8 appendix pages): said once, under the first page
        bare_said = f" No reported figures yet: {names5(bare)}." if bare else ""
        full = {c["symbol"]: c for x in layers for c in x.get("companies") or []}          # the layers' rows carry each company's years
        gb = growth_base_line([{**full.get(x["symbol"], {}), **x} for x in lead], amt)
        if gb:
            note += " " + gb
        cbase = {"compact": True, "full": [head.index("Layer")] if "Layer" in head else []}
        # R35 (GPT reviews of R31.5-R31.9: "Large-scale…", "Digital engineering and…" with the full names nowhere on the page): a page that
        # shows a layer's name cut says each such name in full under its table; every page keeps the room the longest such line needs
        lcol = head.index("Layer") if "Layer" in head else None           # its names get the room the figure columns don't use (table_layout)
        with_key = lambda rows_, first=True: (note + (bare_said if first else "")      # noqa: E731
                                              + (" " + short_names(head, rows_, widths, lcol) if short_names(head, rows_, widths, lcol) else ""))
        nh = note_h(with_key(rows))
        for _ in range(3):              # a page's own columns can cut a name the whole table's don't: paged again with the room its key needs
            th = BOT - TOP - nh - 0.07
            pages = table_pages(head, rows, widths, CW, th, most=26, compact=True)
            tallest = max(note_h(with_key(chunk, k_ == 0)) for k_, chunk in enumerate(pages))
            if tallest <= nh + 1e-6:
                break
            nh = tallest
        for k, chunk in enumerate(pages):
            s = Slide("Every company's figures" + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                      f"{_n(len(lead), 'company', 'companies')} with figures" + (f" ({lead_mix})" if lead_mix else "") + lead_core
                      + f", one row each; {top_said}",
                      eyebrow=eb("Appendix"))
            s.add("table", (M, TOP, CW, th), head=head, rows=chunk, widths=widths, **cbase)
            s.blocks[-1]["syms"] = syms_[sum(len(c_) for c_ in pages[:k]):][:len(chunk)]        # each row's company, for the gate's marks check
            s.add("text", (M, BOT - nh, CW, nh), paras=[with_key(chunk, k == 0)], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            later_slides.append(s)
    fig_pages = len(later_slides)
    if any(cut for _, _, _, cut in rolls):       # R35: a layer's page left names off: every layer's full roll, one row each, in the appendix
        rhead, rwidths = ROLL_HEAD, ROLL_WIDTHS
        kind_ = ("how it earns shown and of the layer's kind, " if any(layer_families(v).values())
                 else "with no way of earning read for this theme's companies (so no layer is ranked), ")      # gl50: never "of the layer's kind" then
        rnote = (f"In a layer's calculations: description-verified or industry-supported, {kind_}with a revenue figure. "
                 "(partial: ...): in the calculations in part, the part named: the whole company's figures (revenue only, not its medians), a "
                 "figure not stored, or one not reconciled, invalid or on another period basis (out of its median). Left out, each reason before "
                 "the companies it is of: different revenue model, the company's way of earning and the layer's named; another business than its "
                 "official industry, by its own words; insufficient evidence, what is missing named; not confirmed in the theme, its own words "
                 "don't show this work; no figure stored.")
        rnh = note_h(rnote)
        rth = BOT - TOP - rnh - 0.1
        rrows = [r for name, r_in, r_out, _ in rolls for r in roll_rows(name, r_in, r_out, rth)]
        rpages = table_pages(rhead, rrows, rwidths, CW, rth)
        for k, chunk in enumerate(rpages):
            s = Slide(ROLL_TITLE + (f" ({k + 1} of {len(rpages)})" if len(rpages) > 1 else ""),
                      f"{_n(len(rolls), 'layer')} with a listed company left out of the calculations: who is in, and why each of the others is not",
                      eyebrow=eb("Appendix"))
            s.add("table", (M, TOP, CW, min(rth, table_height(rhead, chunk, rwidths, CW))), head=rhead, rows=chunk, widths=rwidths,
                  numeric=[False, False, False], tight=True)
            s.add("text", (M, BOT - rnh, CW, rnh), paras=[rnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            later_slides.append(s)

    # e89 (the owner's Alcoholic beverages deck: Tahmar, Winsome, Silver Oak, Cupid and Kati Patang rows of n.m. in layer tables): the
    # companies under the theme's size and quality floor (theme_data.dust_of), in no layer's table, median or total, each listed once here
    small_all = [x for x in v.get("too_small") or [] if isinstance(x, dict) and x.get("symbol")]
    # e89: a company whose business of the theme was demerged since its year into another listed company, said once on its own page
    for small_, title_, lead_ in ((([x for x in small_all if x.get("kind") not in ("demerged", "delisted")]), DUST_TITLE, "too small or too stale to compare"),
                                  ([x for x in small_all if x.get("kind") == "demerged"], DEMERGED_TITLE,
                                   "whose business of the theme was demerged since its year into another listed company"),
                                  # fix98: members no longer on their market's current list of companies, said once on their own page
                                  ([x for x in small_all if x.get("kind") == "delisted"], NOT_LISTED_TITLE,
                                   "no longer listed (not on the market's current list of companies)")):
        if small_:
            shead, swidths = ["Company", "Layer", "Why it is not compared"], [2.6, 2.6, 7.1]
            srows = [[clean_name(x.get("name") or x["symbol"]), x.get("layer") or "", str(x.get("why") or "")] for x in small_]
            for k, chunk in enumerate(spages := table_pages(shead, srows, swidths, CW, BOT - TOP)):
                s = Slide(title_ + (f" ({k + 1} of {len(spages)})" if len(spages) > 1 else ""),
                          f"{_n(len(small_), 'company', 'companies')} of the theme {lead_}: listed here once, in no "
                          "layer's table, median or total", eyebrow=eb("Appendix"))
                s.add("table", (M, TOP, CW, min(BOT - TOP, table_height(shead, chunk, swidths, CW))), head=shead, rows=chunk, widths=swidths,
                      numeric=[False, False, False], tight=True)
                later_slides.append(s)

    roll_end = len(later_slides)
    _figure_sources(later_slides, v, eb("Appendix"))       # R46: every checked figure's source record, after the figures it is of
    sources_end = len(later_slides)
    _figures_pending(later_slides, v, eb("Appendix"))      # deck119 (LIVE20A-012): large members with no figures yet
    _figure_basis(later_slides, v, eb("Appendix"))         # deck119 (LIVE20A-013): each member's basis and the day its figures were stored
    _comparison_basis(later_slides, v, eb("Appendix"))     # R48: every comparison's metric, companies by name and rule

    # 7. tailwinds and risks, on one page (R19); the headlines and new listings stay on the theme's page
    tw_, rk_ = v.get("tailwinds") or [], v.get("risks") or []
    claims = [("Tailwind", c) for c in tw_] + [("Risk", c) for c in rk_]
    if claims:
        def claim_item(kind, c):
            src = c.get("source") if c.get("status") == "current" else None
            tags = [(kind, UP if kind == "Tailwind" else DOWN, UP_SOFT if kind == "Tailwind" else DOWN_SOFT),
                    ("Dated source", INK2, CHIP) if src else ("General background (AI, no dated source)", MUTED, CHIP)]
            tied = claim_layers(c.get("text") or "", [x["layer"] for x in shown], v.get("members") or [])
            sub = f"{whole_headline(src['headline'])} · {_day(src.get('at'))} · {src.get('outlet') or ''}".rstrip(" ·") if src else None
            if tied:
                sub = (sub + " · " if sub else "") + "Layer: " + ", ".join(tied)
            return {"tags": tags, "text": c.get("text") or "", "url": (src or {}).get("url") or None, "sub": sub}

        cnote = ("Dated source: a dated headline or filing exists; it is not a check of the claim. General background: written by AI from general "
                 "knowledge, with no dated source. A claim a headline showed had ended is left out.")
        cnh = note_h(cnote)
        box = (M, TOP, CW, BOT - TOP - cnh - 0.1)
        # deck181 (RC13, the live Hospitals and Private banks decks: 2 of the map's 4 risks shown beside all 3 tailwinds, and a headline of "3
        # tailwinds" over a page that drew 2): the claims balanced_claims picks (the guide's rule too), each whole, a tailwind's column beside
        # a risk's; what one page doesn't hold goes on to the next, and the headline counts every one shown
        tw_k, rk_k = balanced_claims(tw_, rk_)
        items = claim_turns([claim_item("Tailwind", c) for c in tw_k], [claim_item("Risk", c) for c in rk_k])
        # deck181 (RC11): a short list of dated updates keeps its room under the last page's claims (_updates puts it there)
        room_ = updates_room(watch_list(v, now_d))
        pages = claim_pages(items, box, room_)
        nt, nr = len(tw_k), len(rk_k)
        # R27: the count is of the claims these pages show, never of every claim the map holds
        dated_n = sum(1 for x in items if x["tags"][1][0] == "Dated source")
        sub_line = f"{_n(nt, 'tailwind')} and {_n(nr, 'risk')}, {dated_n} of the {len(items)} with a dated source"
        if len(rk_) < len(tw_):
            sub_line += f"; the map names fewer risks ({len(rk_)}) than tailwinds ({len(tw_)})"
        elif len(tw_) < len(rk_):
            sub_line += f"; the map names fewer tailwinds ({len(tw_)}) than risks ({len(rk_)})"
        if len(items) < len(claims):
            sub_line += "; the rest are on the theme's page"
        # LIVE7A-014: the contents line says what this page shows, with the page's own counts and words (the live Automotive deck's contents
        # said "4 tailwinds and 4 risks; 5 with a dated headline ... that shows it is still current" over a page of 2 and 2, "not a check")
        section("", "Tailwinds and risks", f"{_n(nt, 'tailwind')} and {_n(nr, 'risk')} shown, {dated_n} with a dated source"
                + ("; the rest are on the theme's page." if len(items) < len(claims) else "."))
        for k_, (page_, cols, fsize, spread_) in enumerate(pages):
            s = Slide("Tailwinds and risks" + (f" ({k_ + 1} of {len(pages)})" if len(pages) > 1 else ""), sub_line, eyebrow=eb("Tailwinds and risks"))
            s.add("flow", box, cols=cols, items=page_, size=fsize, fill=True, spread=spread_)
            s.add("text", (M, BOT - cnh, CW, cnh), paras=[cnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
    _updates(slides, watch_list(v, now_d), eb("Tailwinds and risks"))      # deck89: the dated updates after the tailwinds and risks
    left_out.append(("unread", "the latest headlines and new listings"))

    # 8. the theme in numbers
    if sec and (v.get("members_with_figures") or shown):
        section("", "The theme in numbers", f"Reported figures from each company's stored page{', prices to ' + asof_text if asof else ''}; each slide says what it is on.")
        _numbers(slides, v, sec, cap, eb, left_out, name_of)
        _sector_slides(slides, v, amt, eb("The theme in numbers"))

    # 9. the notes, on one page: how the companies got in, who is confirmed, how to read the figures and what isn't in this deck (R19)
    who = [who_companies(total, base_n, named, added, len([x for x in p.get("same_company") or [] if isinstance(x, dict)]),
                         sum(1 for m_ in members if m_.get("source") == "words"))]
    if added:
        # deck101 (the live R99 Airlines, Alcoholic beverages and Capital markets decks: "1 of the 1 added are description-verified"): the one
        # company added said as one
        who.append(added_said(confirmed, added))
    unv = checks.get("unverified") or []
    if unv:
        who.append(f"{_n(len(unv), 'company', 'companies')} whose own words don't show the work, left out of every median and total: {names5(unv)}.")
    unc = checks.get("unchecked") or []
    if unc:                 # v55 (R55): not checked yet (no words of its own stored), said apart from any whose words describe other work
        who.append(f"{_n(len(unc), 'company', 'companies')} whose membership is not checked yet, left out of every median and total: {names5(unc)}.")
    if p.get("timed_out"):
        who.append(f"{p['timed_out']:,} couldn't be checked just now; the check runs again later.")
    if evidence_tally(v, total):          # l55 (R55): what each evidence state the deck counts by means, once, after who is in it
        who.append(EVIDENCE_KEY + (EVIDENCE_KEY_LIST if (evidence_tally(v, total) or {}).get("list_supported") else ""))
    figs = v.get("figures") or {}
    read = [f"What each figure measures, how it is worked out, its period, source and limits: ⟦{NOTES_TITLE}⟧.", MARKS_LINE]      # R27: the marks, once
    if figs.get("of") and figs.get("shown") and figs["of"] > figs["shown"]:
        read.append(f"Figures are worked out for {figs['shown']:,} of the theme's {figs['of']:,} companies: every one the map names, then the largest of the rest.")
    if wide:
        read.append("(whole company): a company that runs other businesses too; its figures are the whole company's.")
    none_ = [t for k, t in left_out if k == "none"]
    unread = [t for k, t in left_out if k == "unread"]
    lo_text = ([f"Nothing to show for this theme's companies yet: {'; '.join(none_)}."] if none_ else []) + \
        ([f"On the theme's page: {', '.join(unread)}, ownership, events and every company in its own words."] if unread else []) + \
        ["What the AI wrote: the overview, what each layer and sub-theme does and the general-background claims, from general knowledge with no figures."]
    cards_n = [{"title": "How the companies got in", "lines": overview_how}, {"title": "Who is in it", "lines": who},
               {"title": "Reading the figures", "lines": read}, {"title": "Not in this deck, and what the AI wrote", "lines": lo_text}]
    closing = THEME_DISCLAIMER + " The AI's layers and additions can be wrong: check a company's own description."
    if subs:              # deck89: no sub-themes page (it repeats the layers)
        lo_text.insert(len(lo_text) - 1, f"The {_n(len(subs), 'sub-theme')} with a listed company, each with its companies: on the theme's page.")
    lo_text.append(closing)
    fin = any(c.get("bank") for x in layers for c in x.get("companies") or []) or any(x.get("bank") for x in sec.get("leaders") or [])
    built = notes_slides(slides + later_slides, eb("Appendix"), fin, layers)      # R25: how the figures shown are built (deck89: in the appendix)
    if not members:
        s = Slide("No company yet", "No company has been placed in this theme yet", eyebrow=eb("Notes"))
        s.add("cards", (M, TOP, CW, 1.2), cols=1, fill=True, items=[{"title": "What to do", "lines": ["Try a more specific theme on the Themes page, then download the deck again."]}])
        slides.append(s)
    # deck89 (owner, 25 Nov): the story first, the appendix after it. The data-confidence and coverage pages and the notes on how to read the
    # deck become the appendix's "Method and coverage", with every long footnote of a body page and every placeholder said once there
    audit = [x for x in slides if x.title == "Data confidence" or x.title.startswith(COVERAGE_TITLE)]
    # a reference page made among the body's (each layer on its own measures) goes to the appendix with the others
    moved = [x for x in slides if x not in audit and x.kind == "content" and x is not contents and _story_rank(x.title)[0] == len(STORY)]
    body = [x for x in slides if x not in audit and x not in moved]
    # deck163b: "How to read this deck" right after the contents, of the figures and marks this deck's own pages print
    gl_ = glossary_slide([x for x in body if x is not contents and x.kind == "content"] + later_slides, lender or fin, eb(GLOSSARY_PART))
    if gl_:
        body.append(gl_)
    apx_ = later_slides + built + moved
    for x in apx_:
        x.eyebrow = eb("Appendix")
    placeholder_cells(body + apx_ + audit)
    short_footnotes(body, page_notes)
    page_notes += v.get("_notes") or []
    heads_ = {str(x.subtitle or "").rstrip(".") for x in body}
    for x in body:
        for ln in getattr(x, "dropped_lines", None) or []:          # a findings line that gave way on its page, said in full (unless a page's headline says it)
            if ln.rstrip(".") not in heads_:
                page_notes.append([x.title, ln])
    method = _method_pages(audit, cards_n, page_notes, eb("Appendix"))
    order = sorted(range(len(body)), key=lambda i: (0, 0, i) if i == 0 else (1, 0, i) if body[i] is contents else (2, *_story_rank(body[i].title), i))
    body = [body[i] for i in order]
    join_short(body)                # deck181 (RC11): a near-empty page of one table under the page before it, where it fits
    for x in body:              # each page's eyebrow says the part of the story it is in
        if x.kind == "content" and x is not contents and x.eyebrow and _story_rank(x.title)[1] != 99:
            x.eyebrow = eb(STORY[_story_rank(x.title)[0]][0])
    # the appendix in APPENDIX_ORDER; a reference page of another name keeps its place after the figures, in the order it was made
    apx_ = sorted(apx_ + method, key=lambda x: (_story_rank(x.title) if _story_rank(x.title)[0] == len(STORY) else (len(STORY), 0.5), (apx_ + method).index(x)))
    # deck89 round 2 (coordinator, 25 Nov, the owner's R19 rule "just keep the important ones not everything"): the file's appendix is every
    # company's figures and one page of method; the full records (every check, the coverage, the notes to the pages, how each figure is built,
    # each figure's source lines, the comparison basis, who is in each layer's calculations) are kept with the deck for the gate and are on
    # the theme's page
    figs_ = [x for x in apx_ if x.title.startswith("Every company's figures")]
    kept_ = [x for x in apx_ if x not in figs_]
    slides[:] = body + figs_ + _method_page(body + figs_, cards_n, built, v, asof_text if asof else "", eb("Appendix"))
    slides[0].held = kept_
    # the contents: each part of the story with its first page, then the appendix
    lines_ = {t: line for t, line, _ in parts}
    lines_["Findings"] = "The theme's big numbers, and what the reported figures show, in plain sentences."
    lines_[GLOSSARY_PART] = "What each figure and mark in this deck means, in plain words."
    lines_.setdefault("Industry economics", "Each layer's margins, returns, growth and valuation side by side, and what moved the aggregate margin.")
    lines_["The theme in numbers"] = lines_.get("The theme in numbers") or "Valuation, the latest quarter and price."
    crow = []
    for k, (part, _) in enumerate(STORY):
        got = [i for i, x in enumerate(slides) if x.kind == "content" and not is_appendix(x) and x is not contents and _story_rank(x.title)[0] == k]
        if got:
            line_ = lines_.get(part) or ""
            if part == "Tailwinds and risks" and any(x.title == UPDATES_TITLE or UPDATES_TITLE in (getattr(x, "also", None) or []) for x in slides):
                line_ = line_.rstrip(".") + "; then the companies' dated updates."
            crow.append([part, line_, str(got[0] + 1)])
    fig_pages = sum(1 for x in slides if x.title.startswith("Every company's figures"))
    apx = [x for x in (f"Every member company's key figures, one row each ({_n(fig_pages, 'page')})" if fig_pages else "",
                       "how the companies got in, what each figure is, the period and where the figures come from",
                       f"the full checks and every figure's source lines are {RECORDS}") if x]
    first_apx = next((i for i, x in enumerate(slides) if is_appendix(x)), None)
    if first_apx is not None:
        crow.append(["Appendix", "; ".join(apx)[:1].upper() + "; ".join(apx)[1:] + ".", str(first_apx + 1)])
    contents.add("table", (M, TOP, CW, min(BOT - TOP, table_height(["Part", "What it holds", "Page"], crow, [2.6, 8.4, 0.9], CW))),
                 head=["Part", "What it holds", "Page"], rows=crow, widths=[2.6, 8.4, 0.9], numeric=[False, False, True], tight=True)
    slides[0].tidied = tidy_tables(slides)          # LIVE6-008: no line through under 4 points, no row of dashes, no table mostly dashes
    slides[0].checked = check_deck(with_held(slides))          # R25: every headline and finding figure found again in the tables, else dropped
    slides[0].gate = publication_gate(slides, v, slides[0].checked)        # R27: the checklist before a deck is stored, its result kept with it
    _sections(sector, slides)
    _refs(slides)
    for x in slides:                  # a "Slide" column whose pages aren't in this deck says nothing: dropped (R19)
        for b in x.blocks:
            if b["kind"] == "table" and "Slide" in b["head"]:
                b["head"], b["rows"], b["widths"], b["numeric"] = drop_empty(b["head"], b["rows"], b["widths"], b.get("numeric"), keep=tuple(range(len(b["head"]) - 1)))
    signed_colors(slides)             # deck89: rises green, falls red, on the tables as they will print
    whole_deck(slides)
    whole_deck(held(slides))          # deck89 round 2: the records kept with the deck through the same formatter
    settle_tables(slides)             # deck89: and every row of a table above a chart on its page
    for x in slides:                  # deck171: the layout check reads each page's footer as it will print (a cut footer fails the gate)
        x.footer = footer
    lay = layout_gate(slides, near_empty=True)
    # R48: a page reference that found no page (a provenance or comparison reference that would print as nothing) fails the source item
    lay["failed"] += [{"slide": t, "text": f"⟦{ref}⟧", "why": "a page reference that finds no page", "rule": "sourced"}
                      for t, ref in getattr(slides[0], "unresolved", None) or []]
    slides[0].gate = with_layout(slides[0].gate, {**lay, "all_tidied": getattr(slides[0], "tidied", None) or []})       # R35: nothing cut short, checked on the pages as they will print
    return slides, footer


def small_base_split(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """deck162: (the companies whose quarter revenue change is unusual by the appendix's own rule, metric_registry.is_extreme: above
    GROWTH_EXTREME either way, or from a year-ago quarter under SMALL_BASE of the median company's; the rest). The first are said with their
    base, never charted as moves."""
    from .intel.metric_registry import is_extreme
    bases = sorted(x["sales_base"] for x in rows if isinstance(x.get("sales_base"), (int, float)) and x["sales_base"] > 0)
    mid = bases[len(bases) // 2] if len(bases) >= 3 else None
    odd = lambda x: is_extreme(x["sales"], x.get("sales_base") if isinstance(x.get("sales_base"), (int, float)) else None, mid)   # noqa: E731
    return [x for x in rows if odd(x)], [x for x in rows if not odd(x)]


def small_base_words(x: dict, amt=None) -> str:
    """"Grand Oak Canyons Distillery Ltd +349,585.7%, from ₹0.01 cr to ₹35 cr" (its base when known and an amount formatter is given)."""
    b, n = x.get("sales_base"), x.get("sales_now")
    return f"{x['name']} {_chg(x['sales'])}" + (f", from {amt(b)} to {amt(n)}" if amt and isinstance(b, (int, float)) and isinstance(n, (int, float)) else "")


def base_quarter(label: str | None) -> str | None:
    """The quarter a year before one named like "Sep 2026": "Sep 2025"."""
    m = re.match(r"\s*([A-Za-z]{3})\w*\s+(\d{4})", str(label or ""))
    return f"{m.group(1).title()} {int(m.group(2)) - 1}" if m else None


def layer_evidence(v: dict, layer: dict, cos: list) -> str:
    """l55 (R55, the owner's review of the live R54 Biotech deck: 242 companies in informative layers while 160 had their membership checked,
    every layer's list reading as equally verified): a layer's companies by evidence state, the map's whole list of the layer (its page shows
    those whose figures were read): "Membership of its 24 companies: 5 description-verified, 0 industry-supported, 19 not checked (figures
    read for this page's 5)." "" for a view without states."""
    of = evidence_of(v)
    if not of:
        return ""
    syms = list(dict.fromkeys([c["symbol"] for c in cos if c.get("symbol")]
                              + [mb["symbol"] for mb in v.get("members") or [] if mb.get("symbol") and mb.get("layer") == layer.get("layer")]))
    if not syms:
        return ""
    mix = evidence_mix(of(s_) for s_ in syms)
    more = len(syms) > len(cos)
    # y57 (R57, the audit of the live R56 decks, BIO-12: "43 companies" in the header beside "Membership of its 214 companies"): a count other
    # than the header's says what it is of, the layer's companies stored in all, and how many of them this page's header counts
    if more:
        return (f"Membership of its {_n(len(syms), 'company', 'companies')} stored in all (figures read for the header's {len(cos):,}): {evidence_split(mix)}"
                f"{provisional_words(mix.get('membership_unverified') or 0)}.")
    return f"Membership of its {_n(len(syms), 'company', 'companies')}: {evidence_split(mix)}{provisional_words(mix.get('membership_unverified') or 0)}."


def confirmed_n(layer: dict) -> int:
    """How many of a layer's companies are confirmed members (an unconfirmed one is listed, never in the figures)."""
    return sum(1 for c in layer.get("companies") or [] if c.get("status") != "unverified")


TILE_GAP = 5.0                  # deck127: points between the theme's margin together and its median company's that put the margin together first in the key findings
AGG_GAP = 10.0                  # y57: points between a layer's median EBITDA margin and its companies' margin together that its page shows
SMALL_TITLE = "Layers of two companies or fewer"
SMALL_MAX = 2                   # d1: a layer of this many confirmed companies or fewer has no page of its own (a median is of MIN_BASE or more)
LAYER_ROWS_MIN = 5              # d1: a layer's page shows at least this many of its companies (all of a smaller layer)
SPARSE_LINES = 2                # r60b: notes of this many lines or fewer never make a page of their own (they go with the layer's next rows)


CAP_BARS = 8                     # deck181: the most companies a layer's "Market value by company" chart draws, the largest first


def cap_chart(cos: list, apart: set, fmt: str, how: str, most: int = CAP_BARS) -> dict | None:
    """deck181 (RC4, the review of 22 live decks: the "Market value by company" panels drew only the companies that passed a filter, the
    layer's largest left out with no note): every listed company with a market value is a bar, the largest `most` first; one left out of the
    layer's figures (`apart`) is drawn in grey, and who isn't drawn is said with the chart: the smaller ones beyond the largest (in the
    title), and those with no market value stored, by name. None with fewer than 2 to draw."""
    valued = sorted((c for c in cos if (c.get("cap") or 0) > 0), key=lambda c: -c["cap"])
    if len(valued) < 2:
        return None
    top = valued[:most]
    how_ = [how]
    if any(c["symbol"] in apart for c in top):
        how_.append("A grey bar: listed, but left out of the layer's figures (its row says why).")
    none_ = [clean_name(c.get("name") or c.get("symbol") or "").rstrip(".") for c in cos if not (c.get("cap") or 0) > 0]
    if none_:
        how_.append(f"Not drawn, no market value stored: {', '.join(none_[:4])}" + (f" and {len(none_) - 4} more" if len(none_) > 4 else "") + ".")
    title = "Market value by company" if len(valued) <= most else f"Market value, the {most} largest of {len(valued)} companies"
    return {"kind": "hbars", "title": title, "cats": [c["name"] for c in top], "vals": [c["cap"] for c in top], "fmt": fmt,
            "colors": [MUTED if c["symbol"] in apart else BLUE for c in top], "how": " ".join(how_)}


def _smaller_layers(slides: list, small: list, amt, eyebrow: str, mfmt: str = "inr") -> None:
    """Every layer with SMALL_MAX confirmed companies or fewer on one compact page (R28; d1: two as well as one): one row a company, in the
    value chain's order (never ranked): the layer (said on its first row), its company, what it does in its own words, and its key figures.
    A table that runs over a page goes on to the next."""
    rows_, cos = [], []
    for x in small:
        sure = sorted((c for c in x.get("companies") or [] if c.get("status") != "unverified"), key=lambda c: -(c.get("cap") or 0))
        others = [o.get("name") or o.get("symbol") for o in x.get("companies") or [] if o.get("status") == "unverified"]
        for i, c in enumerate(sure):
            from .intel.theme_data import calc_of
            why = why_kind(calc_of(c))        # LIVE7A-005: a row's mark is its kept reason first, the whole company's figures after (ex49: its kind)
            mark = ABROAD_TAG if calc_of(c).get("abroad") and not calc_of(c).get("in") else ROLL_TAG.get(why) if why else ("whole company" if c.get("company_wide") or c["symbol"] in (x.get("company_wide") or []) else
                                                  "on its industry" if c.get("on_industry") else "own design" if c.get("own_goods") else
                                                  "on its words" if on_words(c) else LOW_TAG if c.get("read_low") else
                                                  MAP_TAG if c.get("by_map") or c.get("by_words") else "")
            name = (f"{c['name']} ({mark})" if mark else c["name"]) \
                + (f"; also listed, not confirmed: {', '.join(others)}" if others and i == len(sure) - 1 else "")
            rows_.append(({**x, "layer": x["layer"] if i == 0 else "", "_of": x["layer"]}, c, name))
            cos.append(c)
    lend = is_lender_set(cos)
    keys = ("revenue", "roe", "net") if lend else ("revenue", "ebitda", "net", "roce")
    cols = [col for col in co_cols(cos) if col[0] in keys or col[0] == "revenue_b"]
    head = ["Layer", "Company", "What it does"] + [col[1] for col in cols] + ["Year"]
    widths = [2.3, 2.3, 3.6] + [col[2] for col in cols] + [1.0]
    # r60 (LIVE9A-004, the live R59 decks: a company "Description-verified" beside "No description in its own words yet"): one whose stored
    # description was read and verified its membership, with no sentence on its work a table can show, is said so, never "no description"
    body = [[x["layer"], name, layer_cell(_what(c.get("what") or "", c.get("name") or ""),
                                       re.sub(r" \((?:larger|smaller)\)$", "", str(x.get("_of") or "")), 110)
             or (READ_NO_LINE if c.get("evidence") == "description_verified" else NO_WORDS)]
            + [co_cell(c, k, amt) for k, _, _ in cols] + [c.get("year") or "–"] for x, c, name in rows_]
    head, body, widths, numeric = drop_empty(head, body, widths, [False, False, False] + [True] * len(cols) + [False], keep=(0, 1, 2))
    ones = all(confirmed_n(x) == 1 for x in small)
    marks_ = {re.search(r"\(([^()]+)\)(?:;|$)", nm).group(1) for _, _, nm in rows_ if re.search(r"\(([^()]+)\)(?:;|$)", nm)}
    said_ = {"insufficient evidence": "(insufficient evidence): its evidence doesn't show clearly how it earns, so it is left out of its layer's figures.",
             "different model": "(different model): it earns another way than its layer's other companies, so it is left out of its figures.",
             "another business": "(another business): its own words describe another business than its official industry, so it is left out of its figures.",
             ABROAD_TAG: f"({ABROAD_TAG}): {FOREIGN_SAID}, an adjacent participant in no total, median or ranking of the theme.",
             "own design": "(own design): read as a retailer, its own words say it designs the goods it sells; in its layer's figures.",
             "on its words": "(on its words): the map placed it here and its own words say the layer's name; in its figures.",
             LOW_TAG: f"({LOW_TAG}): its way of earning could be read only with low confidence, but it is its layer's and its own words on its "
                      "principal business name no other; in its figures.",
             MAP_TAG: f"({MAP_TAG}): the map placed it here and nothing in its own words contradicts that; in its figures.",
             ROLL_TAG["no figure stored"]: f"({ROLL_TAG['no figure stored']}): no revenue figure is stored for it.",
             "whole company": "(whole company): it runs other businesses too, so its figures are the whole company's.",
             "on its industry": "(on its industry): no description of its own; in its layer by its official industry, that of most of the "
                                "layer's companies."}
    # r60 (R60, the owner's R59 review P0: a layer of one company whose own words say what it is stands): each layer of one company is
    # named as one, so no reader takes a figure of its one company for a layer's statistic
    singles_ = [x["layer"] for x in small if confirmed_n(x) == 1 and not str(x.get("layer") or "").startswith("Other ")]
    note = (("Each of these layers has one member company" if ones else f"Each of these layers has {SMALL_MAX} member companies or fewer")
            + f", so it has no median, range or ranking (a median is of {MIN_BASE} or more) and no page of its own; it is in the value chain's table. "
            + ("" if ones or not singles_ else ", ".join(f"“{n_}”" for n_ in singles_[:-1]) + (" and " if len(singles_) > 1 else "")
               + f"“{singles_[-1]}” {'have' if len(singles_) > 1 else 'has'} one company{' each' if len(singles_) > 1 else ''}. ")
            + "Rows in the value chain's order; each company's latest full year; how each figure is built: ⟦" + NOTES_TITLE + "⟧."
            + "".join(f" {said_[k]}" for k in said_ if k in marks_))
    # d1: what each of these layers does, its description's first sentence (written by AI), since none has a page of its own
    firsts = [(x["layer"], re.split(r"(?<=[.!?])\s", str(x.get("description") or "").strip(), maxsplit=1)[0]) for x in small if x.get("description")]
    if firsts:
        note += (" What each layer does (written by AI from general knowledge, with no figures): "
                 + "; ".join(f"{n_}: {d_[:1].lower() + d_[1:].rstrip('.')}" for n_, d_ in firsts) + ".")
    nh = min(FOOT_H, note_h(note))          # deck89: two lines on the page, the rest in the appendix (short_footnotes)
    th = BOT - TOP - nh - 0.1
    pages = table_pages(head, body, widths, CW, th)
    for k, chunk in enumerate(pages):
        s = Slide(SMALL_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                  (f"{_n(len(small), 'layer')} with one member company each" if ones else
                   f"{_n(len(small), 'layer')} of {SMALL_MAX} member companies or fewer, {len(rows_)} companies")
                  + ": the company, what it does and its key figures, one row each",
                  eyebrow=eyebrow)
        # deck89 (owner, 25 Nov: no page with a box at the top and nothing under it): their companies' market value under a short table
        tall = table_height(head, chunk, widths, CW)
        # deck181 (RC4): every company with a market value, those left out of their layer's figures in grey, who isn't drawn said
        from .intel.theme_data import calc_of
        cc_ = cap_chart(cos, {c["symbol"] for c in cos if not calc_of(c)["in"]}, mfmt, HOW["small"]) if k == 0 else None
        nb_ = len(cc_["cats"]) if cc_ else 0
        below = nb_ >= 2 and th - tall - 0.3 >= max(1.7, 0.24 * nb_ + 0.45 + how_h(cc_["how"], CW))
        s.add("table", (M, TOP, CW, tall if below else th), head=head, rows=chunk, widths=widths, numeric=numeric, tight=below)
        if below:
            cc_.pop("kind")
            s.add("hbars", (M, TOP + tall + 0.3, CW, min(th - tall - 0.3, 0.55 * nb_ + 0.7 + how_h(cc_["how"], CW))), **cc_)
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)


def economics_questions(v: dict, shown: list, sec: dict, ebm) -> list[str]:
    """Questions the figures raise, each stating the computed facts it rests on (R17-015). Facts and questions only: no answer, no view of
    what to do; a question is asked only when its figures exist."""
    out = []
    chain = v.get("chain") or {}
    rows = {r["layer"]: r for r in chain.get("rows") or []}
    hi, lo = rows.get(chain.get("highest")), rows.get(chain.get("lowest"))
    from .intel.theme_data import HEADLINE_MIN, of_words as ow, period_basis, rank_pair
    # m2: the question says which layers its highest and lowest are of, as the headline it repeats does
    # r69e (LIVE13A-009): the finding first, the layers it ranks after it
    scope_ = f", among the {len(chain.get('compared') or [])} layers with at least {HEADLINE_MIN} companies with the figure" if len(chain.get("compared") or []) >= 2 else ""
    if hi and lo and chain.get("measure") == "ffo_share":            # reit149: property owners' layers ranked on FFO / revenue
        out.append(f"{hi['layer']} has the highest median FFO as a share of revenue ({_pc(hi['ffo_share'])}, {ow(hi['ffo_share_n'], hi.get('n'))}) and "
                   f"{lo['layer']} the lowest ({_pc(lo['ffo_share'])}, {ow(lo['ffo_share_n'], lo.get('n'))}){scope_}. What in each layer's leases and "
                   "costs makes that gap? The figures show the gap, not its cause.")
    elif hi and lo and chain.get("measure") == "roe":
        out.append(f"{hi['layer']} has the highest median return on equity ({_pc(hi['roe'])}, {ow(hi['roe_n'], hi.get('n'))}) and {lo['layer']} the lowest "
                   f"({_pc(lo['roe'])}, {ow(lo['roe_n'], lo.get('n'))}){scope_}. What in each layer's business makes that gap? The figures show the gap, not its cause.")
    elif hi and lo:
        out.append(f"{hi['layer']} has the highest median EBITDA margin ({ebm(hi['ebitda'])}, {ow(hi['ebitda_n'], hi.get('n'))}) and {lo['layer']} the lowest "
                   f"({ebm(lo['ebitda'])}, {ow(lo['ebitda_n'], lo.get('n'))}){scope_}. What in each layer's business makes that gap? The figures show the gap, not its cause.")
    q = sec.get("quarter") or {}
    if q.get("quarter") and (q.get("sales") or {}).get("n", 0) >= MIN_BASE:
        base = base_quarter(q["quarter"])
        out.append(f"The quarter to {q['quarter']}: median revenue {_chg(q['sales']['median'])} on the quarter to {base} "
                   f"({_n(q['sales']['n'], 'company', 'companies')}). How much of the change is the base: was the quarter to {base} "
                   "itself unusually high or low? The deck holds only this one comparison.")
    md = sec.get("margin_drivers") or {}
    if md.get("companies"):
        t = md["companies"][0]
        out.append(f"The aggregate EBITDA margin went from {_pc(md['start'])} in {md['from']} to {_pc(md['end'])} in {md['to']} ({_n(md['n'], 'company', 'companies')}). "
                   f"{t['name']} accounts for {_pts(t['part'])} of the move: its own margin went from {_pc(t['margin_from'])} to {_pc(t['margin_to'])} and its "
                   f"share of the group's revenue from {_pc(t['share_from'])} to {_pc(t['share_to'])}. Was it the margin or the weight?")
    peers = dated_peers(v)
    from .intel.theme_data import relative_ok as _rel
    if (peers.get("pe") or {}).get("premium") is not None and (peers.get("sales_3y") or {}).get("n") and _rel(sec.get("valuation") or {}):
        g = peers["sales_3y"]
        out.append(f"{pe_peer_line(peers['pe'])}; their revenue grew {_chg(g['theme'])} a year over 3 years against {_chg(g['peers'])} for their peers. "
                   "What do the prices take into account that past growth doesn't show?")
    gm = []
    for x in shown:
        cos = [c for c in x.get("companies") or [] if in_calc(c) and not c.get("company_wide")]
        g = sorted(c["sales_1y"] for c in cos if c.get("sales_1y") is not None)
        if g and x.get("basis") != "rest" and not x.get("scale"):      # the "Other" group is never compared (R22), nor a half alone (d1)
            from statistics import median as _m
            gm.append((x["layer"], _m(g), len(g), len(cos), x.get("model"), period_basis(cos), x.get("intensity"),
                       [c["name"] for c in cos if c.get("sales_1y") is not None], x.get("intensity_n"), listed_names(x), x.get("intensity_missing") or []))
    pair = rank_pair(gm, lambda t: t[1], lambda t: t[2], of=lambda t: t[3], model=lambda t: t[4], basis=lambda t: t[5], intensity=lambda t: t[6])
    if pair:
        f_, s_ = pair
        note_basis(v, "Layers side by side", "revenue growth in the latest year (median)", [
            {"layer": t[0], "value": t[1], "n": t[2], "of": t[3], "model": t[4], "basis": t[5], "intensity": t[6], "intensity_n": t[8], "names": t[7], "listed": t[9],
             "intensity_missing": t[10]}
            for t in comparable_basis_rows(gm, lambda t: t[1], lambda t: t[2], lambda t: t[3], lambda t: t[4], lambda t: t[5], lambda t: t[6])],
            high=f_[0], low=s_[0], said="the questions the figures raise")
        out.append(f"Median revenue growth in the latest year: {_chg(f_[1])} in {f_[0]} ({ow(f_[2], f_[3])}), {_chg(s_[1])} in {s_[0]} ({ow(s_[2], s_[3])}). "
                   # r65e (the live R64 Regional banks, P&C insurance, REITs, Software, Utilities decks: "the products each layer's
                   # companies make", asked of banks, insurers and landlords, which make no products): what they sell, whatever it is
                   "Is the difference in demand, in prices, or in what each layer's companies offer?")       # "offer", not "sell": buy/sell reads as advice (test_r17)
    return out[:1] + sector_questions(sec) + out[1:]


def _economics(slides: list, v: dict, shown: list, sec: dict, ebm, eyebrow: str, section, lender: bool = False) -> None:
    """Industry economics (R17-015), a short part: each layer's margins, returns, growth and valuation side by side; what moved the aggregate
    EBITDA margin between the last two years (companies and layers, in points that add up to the change); and the questions the figures raise.
    Every number is computed from the stored figures; a page whose figures don't exist is not drawn, and the part is left out when none is."""
    from statistics import median as _m
    lay = []
    for x in shown:
        every = [c for c in x.get("companies") or [] if in_calc(c)]            # the layer's one record of who is in its calculations (lane m1)
        cos = [c for c in every if not c.get("company_wide")] or every
        st = x.get("stats") or {}
        g = [c["sales_1y"] for c in cos if c.get("sales_1y") is not None]
        pe = [c["pe"] for c in cos if c.get("pe") and c["pe"] > 0]
        # a median of fewer than MIN_BASE companies is no median here (R20): no value, its count kept for the cell
        med = lambda k: (st.get(k) or {}).get("median") if ((st.get(k) or {}).get("n") or 0) >= MIN_BASE else None      # noqa: E731
        from .intel.theme_data import period_basis
        lay.append({"layer": x["layer"], "n": len(every), "listed": len(x.get("companies") or []), "rest": x.get("basis") == "rest" or bool(x.get("scale")),
                    "adjacent": bool(x.get("adjacent")),
                    "abroad": isinstance(x.get("adjacent"), dict) and x["adjacent"].get("kind") == FOREIGN_KIND,      # fix20
                    "intensity_n": x.get("intensity_n"), "listed_names": listed_names(x), "intensity_missing": x.get("intensity_missing") or [],
                    # R48: who is in each median by name (the comparison basis): the layer's own records, growth from its companies
                    "names": {**{k: list(n) for k, n in (x.get("in_stats") or {}).items()}, "growth": [c["name"] for c in cos if c.get("sales_1y") is not None]},
                    "model": x.get("model"), "basis": period_basis(cos), "intensity": x.get("intensity"), "ebitda": med("ebitda"), "roce": med("roce"),
                    "growth": _m(g) if len(g) >= MIN_BASE else None, "growth_n": len(g), "pe": _m(pe) if len(pe) >= MIN_BASE else None, "pe_n": len(pe),
                    **{k: med(k) for k in ("net", "roe", "nii_assets", "gnpa", "pb")}, **{f"{k}_n": (st.get(k) or {}).get("n") or 0 for k in STATS_SHOWN},
                    # deck181 (RC8): the stats a layer of fewer than MIN_BASE companies with a figure shows as their own figures
                    "st": {**st, "growth": few_stats(g), "pe": few_stats(pe)}})
    lay = [x for x in lay if x["n"]]
    if len(lay) < 2:          # one layer: its own slide already shows its medians, so no page that sets it beside nothing
        lay = []
    # deck89 (owner, 25 Nov: a slide with nothing meaningful is not made): no layer with a median of any figure, no page of the layers' medians
    if not any(x.get(k) is not None for x in lay for k in ("ebitda", "roce", "growth", "pe", "net", "roe", "nii_assets", "gnpa", "pb")):
        lay = []
    md = sec.get("margin_drivers") or {}
    qs = economics_questions(v, shown, sec, ebm)
    if not lay and not md and not qs:
        return
    section("", "Industry economics", "Each layer's margins, returns, growth and valuation side by side, what moved the aggregate margin, and the questions "
                                      "the figures raise, each computed from the reported figures.")
    room = []              # (slide, x, y, w, h): the space a page leaves under its table, where the questions go when they fit
    shrink = []            # R46: (slide, chart block): a chart page of this part whose chart can give the questions room under it
    if lay:
        # a lender's layers on lenders' measures (R18): net margin, ROE, net interest income over assets, gross NPA and P/B beside growth and P/E
        few_ = []

        def cellm(x, k, f):
            own_ = few_said(x["st"].get(k), x[f"{k}_n"], f)       # deck181 (RC8): under 3 with the figure, their own figures
            if own_:
                few_.append(x["layer"])
                return own_
            return _medn(None, x["n"], f, n=x[f"{k}_n"], value=x[k] if x[f"{k}_n"] >= MIN_BASE else (x[k] or 0) or 1)
        rows = [[adjacent_label(x["layer"], x["adjacent"]), companies_cell(x["n"], x["listed"]), cellm(x, "ebitda", ebm), cellm(x, "roce", _pc)]
                + ([cellm(x, "net", _pc), cellm(x, "roe", _pc), cellm(x, "nii_assets", _pc), cellm(x, "gnpa", _pc)] if lender else [])
                + [cellm(x, "growth", _chg), cellm(x, "pe", _times)]
                + ([cellm(x, "pb", _times)] if lender else []) for x in lay]
        blank_ = [r_[0] for r_ in rows if all_dash(r_)]          # deck181 (RC8): a layer with no figure at all is no row of dashes
        rows = [r_ for r_ in rows if not all_dash(r_)] or rows
        head = ["Layer", "Companies", "EBITDA margin", "ROCE"] + (["Net margin", "ROE", "NII / assets", "Gross NPA"] if lender else []) + ["Revenue growth, 1 year", "P/E"] + (["P/B"] if lender else [])
        widths = [3.0, 1.1, 1.3, 1.0] + ([1.1, 1.0, 1.2, 1.1] if lender else []) + [1.7, 1.2] + ([0.9] if lender else [])
        head, rows, widths, _ = drop_empty(head, rows, widths)
        a_, b_ = ("roe", "net") if lender else ("ebitda", "roce")
        both = [{**x, "ebitda": x[a_], "roce": x[b_]} for x in lay if x[a_] is not None and x[b_] is not None]
        chart = 2 <= len(both) <= 10
        # R35: a chart sits beside a table of four figure columns at most. A wider table keeps the full width, and its chart has a page of
        # its own after it unless the value chain's page already charts the layers' medians (one such page a deck, not two)
        beside = chart and len(head) <= 5
        charted_ = any(b["kind"] == "hbars" for s_ in slides if s_.title.startswith(("The value chain by layer", "Median ")) for b in s_.blocks)
        tw = 7.6 if beside else CW
        rk, rname = ("roe", "ROE") if lender else ("roce", "ROCE")
        cmp_ = [x for x in lay if not x.get("rest") and not x.get("adjacent")]     # the "Other" group is never called highest or fastest (R22), nor an adjacent layer (e54)
        # lane m1 (the live R32 Real estate and Utilities decks: contractors ranked against developers, equipment makers against generators
        # and distributors): a highest or a fastest is said only among layers of one kind of business, by the rule of every other ranking
        # (theme_data.comparable_rows: one business-model family and sub-basis, the headline floor and coverage, one period basis, alike
        # in asset intensity); the headline says how many layers that is when it isn't all of them
        from .intel.theme_data import rank_top
        same = dict(of=lambda x: x["n"], model=lambda x: x["model"], basis=lambda x: x["basis"], intensity=lambda x: x["intensity"])
        got_r = rank_top(cmp_, lambda x: x[rk], lambda x: x[f"{rk}_n"], **same)
        got_g = rank_top(cmp_, lambda x: x["growth"], lambda x: x["growth_n"], **same)
        best_r, fast = (got_r[0] if got_r else None), (got_g[0] if got_g else None)
        for got, key, what in ((got_r, rk, f"median {rname}"), (got_g, "growth", "revenue growth in the latest year (median)")):
            if got:                       # R48: the layers each "highest" is among, their companies by name and the rule
                note_basis(v, "Layers side by side", what, [{"layer": x["layer"], "value": x[key], "n": x[f"{key}_n"], "of": x["n"], "model": x["model"],
                                                            "basis": x["basis"], "intensity": x["intensity"], "intensity_n": x.get("intensity_n"),
                                                            "intensity_missing": x.get("intensity_missing") or [],
                                                            "names": x["names"].get(key) or [], "listed": x["listed_names"]} for x in got[1]],
                           high=got[0]["layer"])
        sizes = {len(g[1]) for g in (got_r, got_g) if g}
        scope = lambda g: f" among the {len(g[1])} layers of one kind of business" if len(sizes) > 1 and len(g[1]) < len(cmp_) else ""      # noqa: E731
        bits = []
        if best_r:
            bits.append(f"highest median {rname} in {best_r['layer']} ({_pc(best_r[rk])})" + scope(got_r))
        if fast:
            bits.append(f"fastest median revenue growth in {fast['layer']} ({_chg(fast['growth'])})" + scope(got_g))
        from .intel.theme_data import HEADLINE_MIN
        if len(sizes) == 1 and min(sizes) < len(cmp_):
            bits.append(f"among the {min(sizes)} layers of one kind of business")
        msg = (f"Medians by layer, among the layers with at least {HEADLINE_MIN} companies with the figure: " + "; ".join(bits)
               + ("; the \"Other\" group left out" if len(cmp_) < len(lay) else "")) if bits else \
            f"{_n(len(lay), 'layer')}: its median company's margins, returns, growth and P/E"
        # e54 (R54): the population each row is of (core layers, adjacent ones marked), whose medians stand on consolidated figures, and why
        # layers of different ways of earning are side by side but never ranked against each other
        cons_ = consolidated_layers(shown)
        prof_ = profiles_note([x for x in lay if not x["adjacent"]], {b["layer"]: b for b in shown})
        note = ("Medians of each layer's member companies (whole-company figures left out where the layer has its own); a median of fewer companies "
                f"than the layer has shows its count, as N of M" + (f"; {FEW_SAID}" if few_ else "") + f". Periods: ⟦{NOTES_TITLE}⟧."
                + (f" No figure stored for the companies of {', '.join(blank_)}: no row." if blank_ and len(blank_) < len(lay) else "")
                + (f" {figures_scope(v)}" if figures_scope(v) else "")          # r67e (P1-2)
                + (f" {ADJACENT_NOTE_ABROAD if any(x.get('abroad') for x in lay) else ADJACENT_NOTE}" if any(x["adjacent"] for x in lay) else "")
                + (" " + CONSOLIDATED_HEAD + "; ".join(f"{k} ({n})" for k, n in cons_) + "." if cons_ else "")
                + (f" {prof_}" if prof_ else "")
                + (f" Each ranking's layers, companies and rule: ⟦{COMPARE_TITLE}⟧." if bits else ""))
        nh = min(FOOT_H, note_h(note))          # deck89: two lines on the page, the rest in the appendix (short_footnotes)
        side_done = False
        avail_ = BOT - TOP - nh - 0.07
        pages, dense_, compact_ = table_pages(head, rows, widths, tw, avail_), False, False
        # deck180 (the live NBFC deck, 11 Dec: seven layers' rows over two half-empty pages, 4 and 3, the chart on a third; and a run kept on
        # one page that drew a row too few, measured without the figures' columns it is drawn with): each row set at its natural size is two
        # or three lines tall (a median with its count, "1.6x (7 of 8)", takes two lines). A table whose rows fit one page set close
        # ("dense": its words wrapped, never shortened), measured as it is drawn, is never split and never short of a row: it fills its one
        # page, and the layers' chart goes under it where its plot stays readable (SIDE_PLOT_MIN), else on the page after it
        whole_ = lambda **kw: len(table_layout({"head": head, "rows": rows, "widths": widths, "tight": True, **kw}, tw, avail_)["rows"]) == len(rows)  # noqa: E731
        if not (len(pages) == 1 and whole_()) and whole_(dense=True):
            pages, dense_ = [rows], True
        elif len(pages) > 1:
            # deck181 (the live NBFC deck after deck180: "Layers side by side (1 of 2)" of 4 rows and "(2 of 2)" of 3, both half empty, the
            # chart on a third page; its counts "26.1% (12 of 13)" kept every figure column wide and its layer names wrapped to four lines):
            # the counts said shortly ("26.1% (12/13)", the note says so), then the table set dense, then close (one line a cell)
            short_ = [[_SHORT_COUNT.sub(r" (\1/\2)", c) if isinstance(c, str) and not c.startswith("–") else c for c in r_]
                      if isinstance(r_, list) else r_ for r_ in rows]
            for kw_ in ({"dense": True}, {"compact": True}):
                if len(table_layout({"head": head, "rows": short_, "widths": widths, "tight": True, **kw_}, tw, avail_)["rows"]) == len(short_):
                    rows, pages, dense_ = short_, [short_], "dense" in kw_
                    note = note.replace("shows its count, as N of M", "shows its count, as N/M (N of M)")
                    compact_ = "compact" in kw_
                    break
        for k, chunk in enumerate(pages):
            s = Slide("Layers side by side" + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""), msg, eyebrow=eyebrow)
            th = min(avail_, sum(table_layout({"head": head, "rows": chunk, "widths": widths, "tight": True, "dense": True}, tw, avail_)["heights"])
                     if dense_ else table_height(head, chunk, widths, tw))
            thc = tab_h(head, chunk, widths, tw)
            small = chart and k == 0 and not beside and BOT - nh - 0.15 - (TOP + th + 0.3) < CHART_MIN <= BOT - nh - 0.15 - (TOP + thc + 0.3)
            if chart and k in (0, len(pages) - 1) and not beside and not small and thc < th:
                # deck177 (CI: a "Layers side by side" page left with its table and no picture once the chart needs a readable plot): the
                # table set close where that gives the chart its readable plot under it
                n1_, n2_ = ("ROE", "Net margin") if lender else ("EBITDA margin", "ROCE")
                ser_ = [(n1_, [x["ebitda"] for x in both], BLUE), (n2_, [x["roce"] for x in both], ORANGE)]
                def plot_at(h_):
                    sp_ = BOT - nh - 0.15 - (TOP + h_ + 0.3)
                    return sp_ >= CHART_MIN and plot_height({"kind": "columns", "box": (M, TOP + h_ + 0.3, CW, sp_), "title": f"Median {n1_} and {n2_} by layer",
                                                             "fmt": "pct", "cats": [x["layer"] for x in both], "series": ser_,
                                                             "how": HOW["side"].format(a=n1_, b=n2_)}) >= SIDE_PLOT_MIN
                small = not plot_at(th) and plot_at(thc)
            if small:                  # deck89: the table set close so the layers' chart fits under it
                th = thc
            if compact_:             # deck181: set close, one line a cell, to keep every row on one page
                small, th = True, min(avail_, thc)
            s.add("table", (M, TOP, tw, th), head=head, rows=chunk, widths=widths, tight=True, compact=small, **({"dense": True} if dense_ and not small else {}))
            n1, n2 = ("ROE", "Net margin") if lender else ("EBITDA margin", "ROCE")
            series = [(n1, [x["ebitda"] for x in both], BLUE), (n2, [x["roce"] for x in both], ORANGE)]
            space = BOT - nh - 0.15 - (TOP + th + 0.3)
            if beside and k == 0:
                room.append((s, M, TOP + th + 0.25, tw, BOT - nh - 0.15 - (TOP + th + 0.25)))
                s.add("columns", (M + tw + 0.4, TOP, CW - tw - 0.4, BOT - TOP - nh - 0.07), title=f"Median {n1} and {n2}", fmt="pct",
                      cats=[x["layer"] for x in both], series=series, how=HOW["side"].format(a=n1, b=n2))
            elif chart and not side_done and (k == 0 or k == len(pages) - 1) and space >= CHART_MIN and \
                    plot_height({"kind": "columns", "box": (M, TOP + th + 0.3, CW, space), "title": f"Median {n1} and {n2} by layer", "fmt": "pct",
                                 "cats": [x["layer"] for x in both], "series": series, "how": HOW["side"].format(a=n1, b=n2)}) >= SIDE_PLOT_MIN:
                # deck89 (owner, 25 Nov: no page with a box at the top and nothing under it): the layers' medians charted under the table
                # deck177 (the live NBFC deck: the chart squashed to a plot of 0.6 in under the first page's table while the second page was
                # half empty): only where its plot keeps SIDE_PLOT_MIN, under the first page's table or else the run's last page's
                s.add("columns", (M, TOP + th + 0.3, CW, space), title=f"Median {n1} and {n2} by layer", fmt="pct", cats=[x["layer"] for x in both], series=series,
                      how=HOW["side"].format(a=n1, b=n2))
                shrink.append((s, s.blocks[-1]))
                charted_ = side_done = True
            else:
                room.append((s, M, TOP + th + 0.25, tw, BOT - nh - 0.15 - (TOP + th + 0.25)))
            s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
        if chart and not beside and not charted_:
            cnote = (f"Each pair of columns: the layer's median company, latest full year. A layer is drawn when both figures are medians of {MIN_BASE} "
                     f"companies or more; every layer is in the table before this page. Periods: ⟦{NOTES_TITLE}⟧.")
            ch_ = note_h(cnote)
            s = Slide(f"Median {n1} and {n2} by layer", f"Each layer's median company: {n1} beside {n2}, the layers side by side", eyebrow=eyebrow)
            s.add("columns", (M, TOP, CW, BOT - TOP - ch_ - 0.2), fmt="pct", cats=[x["layer"] for x in both], series=series, how=HOW["side"].format(a=n1, b=n2))
            s.add("text", (M, BOT - ch_, CW, ch_), paras=[cnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
            shrink.append((s, s.blocks[0]))
    if md.get("companies"):
        lead = md["layers"][0] if md.get("layers") else None
        msg = (f"The aggregate EBITDA margin went from {_pc(md['start'])} in {md['from']} to {_pc(md['end'])} in {md['to']} ({_pts(md['change'])}, "
               f"{_n(md['n'], 'company', 'companies')})" + (f"; {lead['layer']} accounts for {_pts(lead['part'])} of it" if lead and len(md["layers"]) > 1 else ""))
        rows = [[x["name"], x.get("layer") or "–", f"{ebm(x['margin_from'])} → {ebm(x['margin_to'])}", f"{_pc(x['share_from'])} → {_pc(x['share_to'])}", _pts(x["part"])]
                for x in md["companies"]]
        rows.append([f"All {md['n']} companies", "", f"{_pc(md['start'])} → {_pc(md['end'])}", "", _pts(md["change"])])      # the headline's figures (R25)
        head, widths = ["Company", "Layer", "EBITDA margin", "Share of revenue", "Part of the move"], [2.6, 2.2, 1.6, 1.6, 1.3]
        lw = 8.6 if len(md.get("layers") or []) > 1 else CW
        note = (f"Each company's part: its EBITDA as a share of all {md['n']} companies' revenue in {md['to']}, less the same in {md['from']}; the parts "
                "add up to the change. A part moves with the company's own margin and with its weight in the group's revenue. The companies that moved it most.")
        nh = min(FOOT_H, note_h(note))
        if lw < CW:
            # deck163b: where the layers' names don't fit bars beside a table of 8.6 inches, the table a little narrower so they do, when it keeps
            # every row there (the layers' parts are then drawn, not only listed)
            lcats, avail_ = [x["layer"] for x in md["layers"]], BOT - TOP - nh - 0.07
            if not bars_fit(lcats, CW - lw - 0.3, avail_, HOW["moved_layers"]):
                lw = next((w_ for w_ in (8.3, 8.0, 7.7, 7.4) if bars_fit(lcats, CW - w_ - 0.3, avail_, HOW["moved_layers"])
                           and table_height(head, rows, widths, w_) <= avail_), lw)
        while len(rows) > 2 and table_height(head, rows, widths, lw) > BOT - TOP - nh - 0.07:
            rows.pop(-2)          # R35: long names made the table taller than its page and the total's row was left off; a company's row gives way
        s = Slide("What moved the aggregate margin", msg, eyebrow=eyebrow)
        th = min(BOT - TOP - nh - 0.07, table_height(head, rows, widths, lw))
        cos_ = md["companies"][:6]
        need_ = max(1.7, 0.24 * len(cos_) + 0.45) + how_h(HOW["moved"], lw)
        thc = tab_h(head, rows, widths, lw)
        small = len(cos_) >= 2 and BOT - nh - 0.15 - (TOP + th + 0.3) < need_ <= BOT - nh - 0.15 - (TOP + thc + 0.3)
        if small:                       # deck89: the table set close so each company's part can be charted under it
            th = thc
        s.add("table", (M, TOP, lw, th), head=head, rows=rows, widths=widths, tight=True, strong=[len(rows) - 1], compact=small)
        space = BOT - nh - 0.15 - (TOP + th + 0.3)
        if len(cos_) >= 2 and space >= need_:
            # deck89: each company's part of the move charted under the table, a rise green and a fall red
            s.add("hbars", (M, TOP + th + 0.3, lw, space), title="Each company's part of the move, in points", cats=[x["name"] for x in cos_],
                  vals=[x["part"] for x in cos_], fmt="pts", colors=[UP if (x["part"] or 0) >= 0 else DOWN for x in cos_], how=HOW["moved"])
            shrink.append((s, s.blocks[-1]))
        else:
            room.append((s, M, TOP + th + 0.25, lw, BOT - nh - 0.15 - (TOP + th + 0.25)))
        if lw < CW:
            lrows = [[x["layer"], _pts(x["part"])] for x in md["layers"]]
            charted_m = any(b["kind"] == "hbars" for b in s.blocks)
            lt_ = table_height(["Layer", "Part"], lrows, [2.0, 1.0], CW - lw - 0.3)
            rw_, how_ = CW - lw - 0.3, HOW["moved_layers"]
            lneed = max(1.6, 0.3 * len(lrows) + 0.45 + how_h(how_, rw_))
            room_l = BOT - nh - 0.15 - (TOP + lt_ + 0.3)
            if not charted_m and len(lrows) >= 2 and room_l >= lneed and bars_fit([r[0] for r in lrows], rw_, room_l, how_):
                # deck163b (the owner: "graph explains everything better"): with no room for the companies' parts under the table, each
                # layer's part drawn under its own table
                s.add("table", (M + lw + 0.3, TOP, rw_, lt_), head=["Layer", "Part"], rows=lrows, widths=[2.0, 1.0], tight=True)
                s.add("hbars", (M + lw + 0.3, TOP + lt_ + 0.3, rw_, room_l), title="Each layer's part, in points", how=how_, cats=[r[0] for r in lrows],
                      vals=[x["part"] for x in md["layers"]], fmt="pts", colors=[UP if (x["part"] or 0) >= 0 else DOWN for x in md["layers"]])
            elif not charted_m and len(lrows) >= 2 and bars_fit([r[0] for r in lrows], rw_, BOT - TOP - nh - 0.07, how_):
                # no room for both: the layers' parts drawn in the table's place, each layer's part printed at its bar
                s.add("hbars", (M + lw + 0.3, TOP, rw_, BOT - TOP - nh - 0.07), title="Each layer's part, in points", how=how_, cats=[r[0] for r in lrows],
                      vals=[x["part"] for x in md["layers"]], fmt="pts", colors=[UP if (x["part"] or 0) >= 0 else DOWN for x in md["layers"]])
            else:
                s.add("table", (M + lw + 0.3, TOP, rw_, BOT - TOP - nh - 0.07), head=["Layer", "Part"], rows=lrows, widths=[2.0, 1.0])
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
    if qs:
        # under a table of this part where they fit (no half-empty page), else on a page of their own
        card = {"title": "Questions the figures raise", "lines": qs[:5]}
        spot = next((r for r in room if card_height(card, r[3], True, 12) + 0.1 <= r[4]), None)
        # R46 (the outside review of the live R45 Insurance deck: one question alone on a page, a large blank under it): else under this part's
        # chart, the chart made shorter, when the chart keeps at least CHART_MIN of height; a page of their own only when neither has room
        # deck171: a column chart made shorter or narrower keeps a plot to read (its names numbered with a key take their room: chart_readable)
        fit = next(((sl, b) for sl, b in shrink if b["box"][3] - (card_height(card, b["box"][2], True, 12) + 0.1 + 0.25) >= CHART_MIN
                    and chart_readable(b, (*b["box"][:3], b["box"][3] - (card_height(card, b["box"][2], True, 12) + 0.1 + 0.25)))), None)
        # deck89: else beside a chart under a table, the chart made narrower, the questions that fit there (the rest in the appendix's notes)
        # deck171: a column chart whose names would need a key beside a card of 45% gives the card less of the width (38%, 32%), where the
        # card's first question still fits
        side = next(((sl, b, k_) for sl, b in shrink if b["box"][2] >= 10 and b["box"][3] >= 1.7 for k_ in (0.45, 0.38, 0.32)
                     if card_height({**card, "lines": card["lines"][:1]}, round(b["box"][2] * k_, 2), True, BODY_MIN) <= b["box"][3]
                     and chart_readable(b, (b["box"][0], b["box"][1], b["box"][2] - round(b["box"][2] * k_, 2) - 0.3, b["box"][3]))), None)
        if spot:
            sl, x, y, w, _ = spot
            sl.add("cards", (x, y, w, card_height(card, w, True, 12) + 0.1), cols=1, fill=True, bullets=True, size=12, items=[card])
        elif side and not fit:
            sl, b, k_ = side
            x, y, w, h = b["box"]
            cw_ = round(w * k_, 2)
            b["box"] = (x, y, w - cw_ - 0.3, h)
            got = whole_lines([card], (x + w - cw_, y, cw_, h), 1, bullets=True)[0]
            # a question that has no room there is said in full among the appendix's notes (short_footnotes' notes)
            sl.dropped_lines = list(getattr(sl, "dropped_lines", None) or []) + [q for q in card["lines"] if q not in got["lines"]]
            sl.add("cards", (x + w - cw_, y, cw_, h), cols=1, fill=True, bullets=True, size=12, items=[got])
            sl.subtitle += "; the questions the figures raise beside it"
        elif fit:
            sl, b = fit
            x, y, w, h = b["box"]
            ch = card_height(card, w, True, 12) + 0.1
            b["box"] = (x, y, w, h - ch - 0.25)
            sl.add("cards", (x, y + h - ch, w, ch), cols=1, fill=True, bullets=True, size=12, items=[card])
            sl.subtitle += "; the questions the figures raise under it"
        else:
            s = Slide("Questions the figures raise", "Each question with the computed figures it rests on; the figures don't answer them", eyebrow=eyebrow)
            # deck89: the page's one card in type large enough to fill it
            big = next((z for z in (18, 16, 15, 14) if card_height(card, CW, True, z) <= BOT - TOP), 13)
            s.add("cards", (M, TOP, CW, max(min(BOT - TOP, card_height(card, CW, True, big) + 0.1), 0.5 * (BOT - TOP))), cols=1, fill=True, bullets=True,
                  size=big, items=[card])
            slides.append(s)


# ---------- R23: each sector's own operating figures, as filed; R27: whom each applies to (metric_registry) ----------
SECTOR_TITLE = "Sector operating figures"
SECTOR_LEAD = {"bank": ("gnpa_f", "cet1", "advances_growth", "credit_cost"), "insurer": ("solvency", "combined_ratio", "claims_ratio", "persistency_13"),
               "us": ("sbc_share", "fcf_margin", "capex_share", "rd_share", "inventory_days", "rpo_growth", "deferred_growth")}
SECTOR_PAGE = {"bank": "banks", "insurer": "insurers", "us": "US companies", "orders": "order books"}
SECTOR_WHO = {"bank": ("bank", "banks"), "insurer": ("insurer", "insurers"), "us": ("company", "companies"), "orders": ("company", "companies")}
# m53 (R53): each sector profile's operating measures (sector_ops), a page each, named by its companies
from .intel.sector_ops import PROFILES as _OPS_PROFILES  # noqa: E402
for _p in _OPS_PROFILES:
    SECTOR_PAGE[_p.id], SECTOR_WHO[_p.id] = _p.many, (_p.one, _p.many)
_SHORT = {"npa": "NPA", "cet1": "CET1", "sbc": "SBC", "rpo": "RPO", "fcf": "FCF", "r&d": "R&D", "nii": "NII", "vnb": "VNB"}


def metric_fmt(key: str, amt=None):
    """deck105 (LIVE20A-001: US REIT deck "P/FFO 24.9%", a multiple the dive holds as one): one formatter for a figure by its registry unit
    (metric_registry.BY_ID), the default of every table column; a key the registry doesn't hold (a margin, a return) prints as a share."""
    from .intel.metric_registry import BY_ID
    return sector_fmt(key, amt) if key in BY_ID else _pc


def sector_fmt(key: str, amt=None):
    """How one filed sector figure prints: a share in %, a change signed, a ratio in times, days whole, an amount in the theme's money."""
    from .intel.metric_registry import BY_ID
    kind = BY_ID[key].unit
    if kind == "chg":
        return _chg
    if kind == "x":
        return lambda x: _times(x, 1 if key == "p_ffo" else 2)          # deck127 (032: "14.70x" beside "14.7x" in one REIT deck): P/FFO to one decimal everywhere
    if kind == "days":
        return lambda x: f"{x:,.0f} days"
    if kind == "amt":
        return amt or (lambda x: f"{x:,.0f}")
    if kind == "num":               # m53: a count or a price in the unit its label names, as stated
        return lambda x: f"{x:,.0f}" if abs(x) >= 1000 or float(x).is_integer() else f"{x:,.2f}"
    return _pc


def _low(label: str) -> str:
    # gl52 (R52): an acronym keeps its case ("IT services", never "it services")
    return " ".join(_SHORT.get(w.lower(), w if sum(ch.isupper() for ch in w) >= 2 else w.lower()) for w in label.split())


def _med_of(st: dict, fmt) -> str:
    """A headline median with its base: "4.6% (52 of 53)" (R27: M is those it applies to; R29: every sector figure states its own sample
    wherever it appears, "(19 of 19)" too, so a smaller sample is never silent)."""
    return fmt(st["median"]) + (f" ({st['n']} of {st['of']})" if st.get("of") else "")


def type_medians(f: dict, t: str, keys: list) -> dict:
    """deck181: a sector family's medians for one type of company (an insurer's: life, general, health), of the rows its table prints of
    that type: each figure's median over the rows with a value ("n"), of the rows it applies to ("of": not n/a). {"medians": {...}}."""
    from statistics import median
    from .intel.metric_registry import NOT_APPLICABLE as NA, VALUE
    sts = f.get("states") or {}
    rows = list(enumerate(f.get("rows") or []))
    mine = [(i, r) for i, r in rows if (r.get("type") or "") == t]
    out = {}
    for k in keys:
        st_k = sts.get(k) or [None] * len(rows)
        vals = [r[k] for i, r in mine if isinstance(r.get(k), (int, float)) and (st_k[i] if i < len(st_k) else None) in (None, VALUE)]
        of = sum(1 for i, _ in mine if (st_k[i] if i < len(st_k) else None) != NA)
        if vals:
            out[k] = {"n": len(vals), "median": median(vals), "of": of}
    return {"medians": out, "n": len(mine)}


def _medn_of(st: dict, of: int | None, fmt) -> str:
    """_medn with the base always "N of M" (R29: a sector figure states its own sample everywhere): "1.2% (7 of 19)", "1.2% (19 of 19)"."""
    got = _medn(st, of, fmt)
    n = (st or {}).get("n") or 0
    return got[:-len(f" ({n})")] + f" ({n} of {of})" if of and n and got.endswith(f" ({n})") else got


def read_so_far(f: dict, one: str, many: str) -> str:
    """R29: a family whose filed figures are still being read says so, with the count read: "Filed figures read for 7 of 19 banks so far; 12
    still being read." (the live R27 Banks deck showed a median of 7 as if it were the theme's); "" when none is waiting."""
    if not f.get("pending"):
        return ""
    of = f.get("of") or 0
    return f"Filed figures read for {f.get('read', of - f['pending'])} of {of} {one if of == 1 else many} so far; {f['pending']} still being read."


def _lead_keys(fam: str, f: dict) -> list[str]:
    """The figures a family's findings line may state: those the registry lets headline (metric_registry.headline_ok), lead figures first;
    a family summary made before R27 (no "headline") its lead figures."""
    if "headline" not in f:
        return list(SECTOR_LEAD.get(fam, ()))
    ok = set(f.get("headline") or ())
    return [k for k in SECTOR_LEAD.get(fam, ()) if k in ok] + [k for k in f.get("keys") or () if k in ok and k not in SECTOR_LEAD.get(fam, ())]


def sector_lines(sec: dict, waiting: bool = True) -> list[str]:
    """The findings' lines for the sector figures: for each family, the medians of its headline figures over at least MIN_BASE companies (R20),
    each "N of M" of the companies it applies to and covering at least half of them (R27); insurers by type, never one median across types.
    R29: a family still being read says how many are read so far (`waiting`: its own line first)."""
    from .intel.metric_registry import BY_ID
    from .intel.sector_metrics import TYPE_NAMES
    from .intel.theme_data import headline_ok
    out = []
    for fam, f in ((sec.get("sector") or {}).get("families") or {}).items():
        if waiting and read_so_far(f, *SECTOR_WHO[fam]):
            out.append(read_so_far(f, *SECTOR_WHO[fam]))
        groups = [(fam, f, SECTOR_WHO[fam])]
        if fam == "insurer" and len(f.get("types") or {}) > 1:
            groups = [(fam, t, TYPE_NAMES[k]) for k, t in f["types"].items()]
        for fam_, g, (one, many) in groups:
            parts = []
            for k in _lead_keys(fam_, g):
                st = (g.get("medians") or {}).get(k)
                if st and st.get("median") is not None and headline_ok(st.get("n", 0), st.get("of") or g.get("n"), floor=MIN_BASE):
                    st = {**st, "of": st.get("of") or g.get("n")}
                    # e82: an FFO median names its one basis
                    on = f" on {st['basis']} FFO" if st.get("basis") and k != "ffo" else f" ({st['basis']})" if st.get("basis") else ""
                    parts.append(f"{_low(BY_ID[k].label)}{on} {_med_of(st, sector_fmt(k))}")
            if parts:
                apart = (f"; FFO medians of {g['ffo_basis']} FFO only, {g['ffo_apart']:,} on "
                         f"{'derived' if g['ffo_basis'] == 'reported' else 'reported'} FFO apart") if g.get("ffo_apart") else ""
                out.append(f"Median of the {_n(g['n'], one, many)} with filed figures: {', '.join(parts[:4])}{apart}.")
    return out


def sector_questions(sec: dict) -> list[str]:
    """Questions the filed sector figures raise, each with its computed medians (facts and questions only; asked only when the figures exist
    and may headline: R27, never RPO for chip makers)."""
    fams = (sec.get("sector") or {}).get("families") or {}
    from .intel.theme_data import headline_ok

    def med(f, k):
        st = (f.get("medians") or {}).get(k) or {}
        if not headline_ok(st.get("n", 0), st.get("of") or f.get("n"), floor=MIN_BASE) or ("headline" in f and k not in (f.get("headline") or ())):
            return None
        return st
    out = []
    b = fams.get("bank") or {}
    a, d = med(b, "advances_growth"), med(b, "deposit_growth_f")
    if a and d:
        out.append(f"Median advances growth {_chg(a['median'])} ({a['n']} banks) against median deposit growth {_chg(d['median'])} ({d['n']}), each on a "
                   "year before. Where does the rest of the lending's funding come from, or go? The figures show the two rates, not the funding mix.")
    i = fams.get("insurer") or {}
    i = ((i.get("types") or {}).get("general") or i) if len(i.get("types") or {}) > 1 else i
    c, cl = med(i, "combined_ratio"), med(i, "claims_ratio")
    if c and cl:
        out.append(f"Median combined ratio {_pc(c['median'])} and claims ratio {_pc(cl['median'])} ({c['n']} general insurers). How much of the "
                   "underwriting result does investment income make up? The filings give the ratios, not the split.")
    u = fams.get("us") or {}
    r, dg = med(u, "rpo_growth"), med(u, "deferred_growth")
    if r and dg:
        out.append(f"Median RPO growth {_chg(r['median'])} ({r['n']} companies) against median deferred revenue growth {_chg(dg['median'])} ({dg['n']}). "
                   "How much of the contracted revenue is billed ahead? The figures show both rates, not the contracts' terms.")
    return out


def _state_cell(r: dict, k: str, state: str | None, fmt) -> str:
    """A company's cell for one figure in its state (metric_registry): the value, "–" unavailable, "n/a" not applicable, "n.c." not comparable."""
    from .intel.metric_registry import MARK, VALUE
    if state is None:
        return fmt(r[k]) + ffo_mark(r, k) if r.get(k) is not None else "–"
    return fmt(r[k]) + ffo_mark(r, k) if state == VALUE else MARK[state]


def ffo_mark(r: dict, k: str) -> str:
    """e82 (LIVE18A-007): an FFO figure's basis on its own cell: " (reported)" for the company's own Nareit FFO, " (derived)" else; "" for
    another figure or none."""
    from .intel.metric_registry import FFO_BASIS_KEYS
    if k not in FFO_BASIS_KEYS or r.get(k) is None:
        return ""
    return " (reported)" if r.get("ffo_basis") == "reported" else " (derived)"


def _amount(v, unit) -> str:
    """A base amount as filed, in its unit: "₹1,234 cr", "USD 5,600 million"."""
    if v is None:
        return "–"
    if unit == "₹ crore":
        return f"₹{v:,.0f} cr"
    if str(unit or "").endswith(" million"):
        cur = unit.split()[0]
        return f"{'$' if cur == 'USD' else cur + ' '}{v:,.0f} m"
    return f"{v:,.0f}" + (f" {unit}" if unit else "")


def extreme_line(f: dict, limit: int = 4) -> str:
    """The unusual growth figures of a family, each with its base said as filed ("from ₹X cr to ₹Y cr"); no cause given (R27)."""
    from .intel.metric_registry import GROWTH_EXTREME
    from .intel.metric_registry import BY_ID
    xs = f.get("extreme") or []
    if not xs:
        return ""
    parts = [f"{x['name']}, {_low(BY_ID[x['key']].label)} {_chg(x['v'])}" + (f", from {_amount(x['base'][0], x.get('unit'))} to {_amount(x['base'][1], x.get('unit'))}"
                                                                           if x.get("base") else "") for x in xs[:limit]]
    more = f"; {len(xs) - limit} more in the table" if len(xs) > limit else ""
    return (f"Unusual growth (above {GROWTH_EXTREME:.0f}% either way, or from a small base), with its base: " + "; ".join(parts) + more
            + ". Kept out of the headline when it makes up a third of a figure's values.")


def order_family(v: dict) -> dict | None:
    """India defence and capital goods: the order book and order inflow, only where a company's own business update the app read states them
    (metric_registry.orders_from_business), with their periods; never a forecast from them. None when no company's update states one."""
    from .intel import metric_registry as R
    from .intel.theme_data import stat
    if v.get("region") != "IN":
        return None
    got = R.orders_from_business(v.get("business"))
    cos = {c["symbol"]: c for x in v.get("layers") or [] for c in x.get("companies") or [] if c.get("status") != "unverified"}
    rows, tagsets = [], []
    for sym, figs in got.items():
        c = cos.get(sym)
        if c is None:
            continue
        t = R.tags("IN", c, ((next((x for x in v["layers"] if any(y["symbol"] == sym for y in x.get("companies") or [])), {}).get("model") or {}).get("family")))
        if not any(R.applies(k, "IN", t) for k in figs):
            continue
        rows.append({"symbol": sym, "name": c.get("name") or sym, "as_of": next(iter(figs.values()))["period"], **{k: x["v"] for k, x in figs.items()},
                     "src": {k: {"period": x["period"], "source": x["source"]} for k, x in figs.items()}})
        tagsets.append(t)
    keys = [k for k in ("order_book", "order_inflow") if any(r.get(k) is not None for r in rows)]
    if not rows or not keys:
        return None
    sts = {k: R.states(k, "IN", rows, tagsets) for k in keys}
    return {"keys": keys, "rows": rows, "n": len(rows), "of": len(rows), "states": sts, "headline": [],
            "medians": {k: R.coverage([r.get(k) for r in rows], sts[k], stat) for k in keys},
            "checked": "the business updates the companies file with the exchange, as the app read them",
            "not_filed": "a company whose update doesn't state its order book or inflow has none here; no figure is worked out from another"}


def ops_families(v: dict) -> dict:
    """m53 (R53): each sector profile's operating measures (sector_ops.family): from the companies' own stored documents the dive read, and
    from their business updates where the deck has them (the plan's own gate), each with its period and source; a profile none of whose
    companies states a measure has no page."""
    from .intel import sector_ops
    from .intel.theme_data import stat
    out = {}
    for pid, prof in (((v.get("sections") or {}).get("ops") or {}).get("profiles") or {}).items():
        if pid not in sector_ops.BY_PROFILE:
            continue
        f = sector_ops.family(pid, prof, v.get("region") or "IN", stat, v.get("business"))
        if f:
            out[pid] = f
    return out


def sector_paged(v: dict) -> bool:
    """R48: whether the deck has a page of filed operating figures (_sector_slides draws one for each family with figures and rows)."""
    fams = dict(((v.get("sections") or {}).get("sector") or {}).get("families") or {})
    return bool(order_family(v)) or bool(ops_families(v)) or any(isinstance(f, dict) and f.get("keys") and f.get("rows") for f in fams.values())


def _src_short(src: dict) -> str:
    """m53: where a company's operating measures are from, in a table cell: "Presentation, p. 15", "Earnings release", "Business update"."""
    out = []
    for x in (src or {}).values():
        s = str(x.get("source") or "")
        word = ("Presentation" if s.startswith("Investor presentation") else "Earnings release" if s.startswith("Earnings release")
                else "Business update" if s.startswith("Business update") else s.split(" filed")[0])
        word += f", p. {x['page']}" if x.get("page") and word == "Presentation" else ""
        if word and word not in out:
            out.append(word)
    return "; ".join(out[:2]) or "–"


LAYER_PROFILE_TITLE = "Each layer on its own measures"
LAYER_PROFILE_HEAD = ["Layer", "How its companies earn", "Its own figures: median (companies with it)", "Sector operating measures, as stated",
                      "Top and bottom in the layer"]
NOT_AVAILABLE = "Not available"


def _lp_fmt(key: str, amt=None):
    """m57: how a layer profile's figure prints: an EBITDA margin as precise as it is filed, a multiple to one decimal (a solvency ratio to two)."""
    if key == "ebitda":
        return lambda x: _pcw(x, float(x).is_integer())
    from .intel.metric_registry import BY_ID
    if key == "solvency":
        return lambda x: _times(x, 2)
    if BY_ID[key].unit == "x":
        return lambda x: _times(x, 1)
    return sector_fmt(key, amt)


def _lp_label(key: str) -> str:
    from .intel.metric_registry import BY_ID
    return BY_ID[key].label


def layer_fin_cell(fin: dict, amt=None) -> str:
    """m57: a layer's own figures, each its median and "N of M" (M its companies in its calculations), "– (n of M)" under the floor; the figures
    of its way of earning that none of its companies has, and those no source the app reads stores, said."""
    parts, none = [], []
    for f in fin["figs"]:
        lab = _lp_label(f["key"])
        if not f["n"]:
            none.append(_low(lab))
        elif f["median"] is not None:
            parts.append(f"{lab} {_lp_fmt(f['key'], amt)(f['median'])} ({f['n']} of {f['of']})")
        else:
            parts.append(f"{lab} – ({f['n']} of {f['of']})")
    text = "; ".join(parts)
    if none:
        text += ("; " if text else "") + "none of its companies has " + ", ".join(none)
    if fin.get("not_stored"):
        text += ("; " if text else "") + "not stored: " + fin["not_stored"]
    return text or "–"


def layer_ops_cell(ops: dict | None, amt=None) -> str:
    """m57: a layer's sector operating measures as its companies' own documents state them: a share's median where at least half of the
    companies the profile fits state it (three or more), an amount's or count's range, else the count only; one "Not available" line when none
    of them states any, never a gap."""
    if not ops:
        return "–"
    from .intel import sector_ops
    p = sector_ops.BY_PROFILE[ops["profile"]]
    of = ops["of"]
    if not ops["measures"]:
        labs = ", ".join(_low(_lp_label(k)) for k in ops["none"])
        return f"{NOT_AVAILABLE}: {labs} (stated in no document the app holds from its {_n(of, p.one, p.many)})"
    parts, under = [], []
    for m in ops["measures"]:
        lab, fmt = _lp_label(m["key"]), _lp_fmt(m["key"], amt)
        if not m["ok"]:
            under.append(f"{_low(lab)} {m['n']} of {of}")
        elif m["median"] is not None:
            parts.append(f"{lab} {fmt(m['median'])} ({m['n']} of {of})")
        elif m["min"] == m["max"]:
            parts.append(f"{lab} {fmt(m['min'])} ({m['n']} of {of})")
        else:
            parts.append(f"{lab} {fmt(m['min'])} to {fmt(m['max'])} ({m['n']} of {of})")
    from .intel.metric_registry import period_end
    latest = max((m["period"] for m in ops["measures"] if m.get("period")), default="", key=lambda x: period_end(x) or date.min)
    if under:
        parts.append("stated by under half, no layer figure: " + ", ".join(under))
    text = "; ".join(parts) + (f"; latest {latest}" if latest else "")
    text = text[0].upper() + text[1:]
    if ops["none"]:
        text += "; not stated: " + ", ".join(_low(_lp_label(k)) for k in ops["none"])
    return text


def layer_top_cell(fin: dict) -> str:
    """m57: the layer's highest and lowest company on its lead figure (the first with a median), within the layer only."""
    t = fin.get("top")
    if not t:
        return "–"
    fmt, lab = _lp_fmt(t["key"]), _low(_lp_label(t["key"]))
    return f"{lab}: top {t['high'][1]} {fmt(t['high'][0])}, bottom {t['low'][1]} {fmt(t['low'][0])} (of {t['n']})"


def _layer_profile_slides(slides: list, v: dict, amt, eyebrow: str) -> None:
    """m57 (R57, the owner's review of the live R56 decks): each layer on the figures that fit how its companies earn (layer_profiles.FIN: power
    producers on debt over EBITDA and interest cover, contractors on cash conversion, lenders on interest income over assets and bad loans) and
    on its sector's operating measures as its companies' own documents state them, with each one's count; a layer whose companies fit an
    operating profile but state none of its measures says so in one line. Layers that earn differently are never ranked against each other."""
    from .intel import layer_profiles as LP
    from .intel import sector_ops
    region = v.get("region") or "IN"
    figs = {pid: sector_ops.merged_figs(pid, prof, region, v.get("business"))
            for pid, prof in (((v.get("sections") or {}).get("ops") or {}).get("profiles") or {}).items() if pid in sector_ops.BY_PROFILE}
    figs = LP.figs_with_orders(figs, order_family(v))
    got = LP.rows(v, figs)
    if not got:
        return
    # e81 (LIVE17B-007, the IT services deck: "Not available: headcount, attrition (stated in no document ...)" on 5 layers): the layers of one
    # profile that state none of the same measures say it once, the first of them; each other one points to it
    first_none: dict = {}
    ops_cells = []
    for r in got:
        o = r["ops"]
        if o and not o["measures"]:
            k_ = (o["profile"], tuple(o["none"]))
            if k_ in first_none:
                ops_cells.append(f"{NOT_AVAILABLE}: as for {first_none[k_]}")
                continue
            first_none[k_] = r["layer"]
        ops_cells.append(layer_ops_cell(o, amt))
    body = [[adjacent_label(r["layer"], r["adjacent"]), _earns(r["model"], r["family"]), layer_fin_cell(r["fin"], amt), cell,
             layer_top_cell(r["fin"])] for r, cell in zip(got, ops_cells)]
    with_ops = [r for r in got if r["ops"]]
    stated = [r for r in with_ops if any(m["ok"] for m in r["ops"]["measures"])]
    fams = len({r["family"] for r in got})
    sub = (f"{_n(len(got), 'layer')}, each on the figures that fit how its companies earn"
           + (f" ({fams} ways of earning, never ranked against each other)" if fams > 1 else "")
           + (f"; {len(with_ops)} with sector operating measures, {len(stated)} of them with one stated by at least half of their companies"
              if with_ops else "; no layer's companies fit a sector operating profile"))
    big, of_big = LP.largest_cover(v, figs)
    paged = bool(ops_families(v)) or bool(order_family(v))
    source_rows = [r for r in got if (r["family"], region) in LP.EBITDA_SOURCE]
    others = [x.get("layer") for x in v.get("layers") or [] if x.get("layer") and not LP.fin_keys((x.get("model") or {}).get("family"), region)]
    note = (f"Its own figures: each layer's companies in its calculations, latest full year; how each is worked out: ⟦{NOTES_TITLE}⟧. A median "
            f"where at least {LP.MIN_BASE} companies and half of the layer have the figure, else “–” with the count. Sector operating measures: "
            f"from {sector_ops.NOTE_CHECKED.get(region, sector_ops.NOTE_CHECKED['US'])}, as each company states them; a layer figure only "
            "where at least half of the companies the profile fits state the measure, else the count; an amount or a count (capacity, rooms, "
            "beds, orders) as its range, never a median" + (f"; each company's figure, period and source: ⟦{SECTOR_TITLE}⟧" if paged else "")
            + "." + (" " + profile_summary(with_ops, profile_short(got)) if with_ops or profile_short(got) else "")
            # R57 audit RC12: how far the measures reach among the largest companies they fit
            + (f" The {_n(of_big, 'largest company', 'largest companies')} a profile fits: {big} state one of its measures." if of_big else "")
            + (" Its last column: the layer's own companies with the top and the bottom value of its first figure with a median, inside the "
               "layer only." if any(r["fin"].get("top") for r in got) else "")
            + (f" Not in this table (no one way of earning): {', '.join(others)}." if others else "")
            + (f" {', '.join(r['layer'] for r in source_rows)}: {LP.EBITDA_SOURCE_NOTE}." if source_rows else ""))
    nh = note_h(note)
    room = BOT - TOP - nh - 0.15
    keys = sorted({f["key"] for r in got for f in r["fin"]["figs"] if f["n"]} | {m["key"] for r in with_ops for m in r["ops"]["measures"] if m["ok"]})
    if len(body) == 1:              # one layer: its lines on a card (a page for a table of one row joins nothing: LIVE6-008)
        s = Slide(LAYER_PROFILE_TITLE, sub, eyebrow=eyebrow)
        card = {"title": body[0][0], "lines": [f"{h}: {c}" for h, c in zip(LAYER_PROFILE_HEAD[1:], body[0][1:]) if c and c != "–"]}
        s.add("cards", (M, TOP, CW, min(room, card_height(card, CW, True, 12) + 0.1)), cols=1, fill=True, bullets=True, size=12, items=[card],
              keys=keys)
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
        return
    head0, body, widths0, _ = drop_empty(LAYER_PROFILE_HEAD, body, [2.0, 1.9, 3.4, 3.1, 1.75])     # never a column of "–" in every row
    pages = table_pages(head0, body, widths0, CW, room, most=12)
    for k, chunk in enumerate(pages):
        head, chunk, widths, _ = drop_empty(head0, chunk, widths0)           # ...on each page of the table too
        s = Slide(LAYER_PROFILE_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""), sub, eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, min(room, table_height(head, chunk, widths, CW))), head=head, rows=chunk,
              widths=widths, numeric=[False] * len(head), tight=True, keys=keys)
        # fix20 (LIVE14B-005, the IT services sample deck: the same six-line note on each of pp. 36-40): the note in full on the table's
        # first page, a pointer to it on the pages that continue the table
        s.add("text", (M, BOT - nh, CW, nh), paras=[note if k == 0 else PROFILE_MORE.format(notes=NOTES_TITLE)], size=BODY_MIN, floor=BODY_MIN,
              color=MUTED)
        slides.append(s)


PROFILES_SAID = "Operating profiles"
PROFILE_MORE = ("Its own figures: each layer's companies in its calculations, latest full year; how each is worked out: ⟦{notes}⟧. The table "
                "continued; which sector operating measures each layer's companies state: its first page.")


def profile_short(rows_: list) -> list:
    """r572 round 2 (the live R57.1 Restaurants deck: "Restaurants and food service and hotels and resorts", a layer whose name says hotels, with
    no operating measures and no line saying why): each layer whose name says a sector operating profile and whose way of earning fits it, but
    fewer than half of whose companies are of it, so no measures of it are shown: [(layer, the profile's plural name)]."""
    from .intel import sector_ops
    from .intel.theme_check import model_family
    out = []
    for r in rows_:
        if r.get("ops") or not r.get("evidenced", 1):
            continue                  # (e78: never of a layer with no company of it with figures: a sector's words need membership evidence)
        fam = model_family((r.get("model") or {}).get("id")) or (r.get("model") or {}).get("family") or ""
        for p_ in sector_ops.PROFILES:
            if re.search(p_.words, str(r.get("layer") or ""), re.I) and fam in p_.models:
                out.append((r["layer"], p_.many))
                break
    return out


def profile_summary(rows_: list, short: list | None = None) -> str:
    """m57: each layer with a sector operating profile and how many of its measures its companies' documents state, in one sentence a reader
    (and deck_check) reads whole: "Operating profiles: Airlines, airlines: none of its 4 measures stated; Hotels, hotel operators: 2 of 4
    stated, 1 by half or more of its companies."."""
    from .intel import sector_ops
    items = []
    # r69e (LIVE13B-009, the live Fertilizers deck: "Property developers, property developers: ..."): a layer named as its profile's companies
    # is said once
    who = lambda layer, many: layer if str(layer).strip().lower() == str(many).strip().lower() else f"{layer}, {many}"      # noqa: E731
    # e80 (LIVE16B-007, the IT services deck: "...: none of its 2 measures stated" five times in one paragraph): the layers of one profile that
    # state none of its measures said once, together
    none_of: dict = {}
    for r in rows_:
        o = r["ops"]
        if not o["measures"]:
            none_of.setdefault((o["profile"], len(o["none"])), []).append(r["layer"])
    said_none: set = set()
    for r in rows_:
        o = r["ops"]
        k = len(o["measures"]) + len(o["none"])
        many = sector_ops.BY_PROFILE[o["profile"]].many
        if not o["measures"]:
            group = none_of.get((o["profile"], len(o["none"]))) or [r["layer"]]
            # e81 (the R79 Airlines, Hotels, Payments and US utilities decks: "profile unsaid" for every layer after the first of a merged
            # line, its name no longer said): the first layer of the group says it whole, each other one briefly, by its own name
            if len(group) > 1 and (o["profile"], k) in said_none:
                items.append(f"{r['layer']}: none of them either")
                continue
            said_none.add((o["profile"], k))
            items.append(f"{who(r['layer'], many)}: none of its {k} measures stated")
        else:
            ok = sum(1 for m in o["measures"] if m["ok"])
            items.append(f"{who(r['layer'], many)}: {len(o['measures'])} of {k} stated, {ok} by half or more of its companies")
    items += [f"{who(layer, many)}: fewer than half of its companies are {many}, so no measures of theirs are shown" for layer, many in short or []]
    return f"{PROFILES_SAID}: " + "; ".join(items) + "."


def pooled_ways(v: dict) -> bool:
    """m57 (R57 audit REN-2): whether the theme's own medians pool core layers of more than one way of earning (layer_profiles.FIN families)."""
    from .intel import layer_profiles as LP
    return len({r["family"] for r in LP.rows(v) if not r["adjacent"]}) > 1


def _earns(model: dict, family: str) -> str:
    """m57: how a layer's companies earn, in a few words: its model's name, else its family's."""
    from .intel.theme_check import FAMILIES, MODELS
    if model.get("id") in MODELS:
        return MODELS[model["id"]][1]
    if family in FAMILIES:
        return FAMILIES[family][0]
    return next((m[1] for m in MODELS.values() if m[0] == family), family or "–")


def _sector_slides(slides: list, v: dict, amt, eyebrow: str) -> None:
    """A page for each family's filed operating figures (R23): every company's figures in their state (R27: value, "–", "n/a", "n.c.", one
    legend line), the median of each over the companies that have it with "N of M" the companies it applies to (none under MIN_BASE), insurers'
    medians by type, unusual growth with its base, and how each is worked out, where it is from and what the filings don't state."""
    from .intel.metric_registry import LEGEND
    from .intel.metric_registry import BY_ID
    from .intel.sector_metrics import TYPE_NAMES
    _layer_profile_slides(slides, v, amt, eyebrow)      # m57: each layer on its own measures first
    sec = (v.get("sections") or {}).get("sector") or {}
    fams = dict(sec.get("families") or {})
    orders = order_family(v)
    if orders:
        fams["orders"] = orders
    fams.update(ops_families(v))            # m53: each sector profile's operating measures
    for fam, f in fams.items():
        keys = list(f.get("keys") or [])
        if not keys or not f.get("rows"):
            continue
        fmts = {k: sector_fmt(k, amt) for k in keys}
        sts = f.get("states") or {}
        order = sorted(range(len(f["rows"])), key=lambda i: (f["rows"][i].get("type") or "", f["rows"][i].get("name") or ""))
        typed = fam == "insurer" and len(f.get("types") or {}) > 1
        ops = bool(f.get("profile"))        # m53: a sector profile's operating measures say where each company's are from
        head = ["Company"] + (["Type"] if typed else []) + [BY_ID[k].label for k in keys] + (["Source"] if ops else []) + ["Period"]
        widths = ([2.6 if len(keys) < 8 else 2.3] + ([1.1] if typed else []) + [1.05 if len(keys) < 8 else 0.95] * len(keys) + ([1.7] if ops else [])
                  + [1.15 if len(keys) < 8 else 1.35])
        body = [[f["rows"][i]["name"]] + ([f["rows"][i].get("type", "").capitalize()] if typed else [])
                + [_state_cell(f["rows"][i], k, (sts.get(k) or [None] * len(f["rows"]))[i], fmts[k]) for k in keys]
                + ([_src_short(f["rows"][i].get("src"))] if ops else []) + [f["rows"][i].get("as_of") or "–"]
                for i in order]

        def med_row(label, g, gkeys):
            meds = g.get("medians") or {}
            # R29: "N of M" in every median cell, M the companies the figure applies to (those still being read included)
            cells = [_medn_of(meds.get(k), (meds.get(k) or {}).get("of") or g.get("n"), fmts[k]) if k in gkeys and meds.get(k) else "" for k in keys]
            return [label] + ([""] if typed else []) + cells + ([""] if ops else []) + [""]
        if typed:
            # deck181 (RC5, the live Insurance deck: "Median, health insurers 2.43x / 68.5% (3 of 4)" under one health insurer with figures,
            # 68.5% in no row of its column): each type's median is of the rows the table shows of that type, so every median is of its column
            tail = [med_row(f"Median, {TYPE_NAMES[t][1]} (companies)", type_medians(f, t, keys), g.get("keys") or ()) for t, g in f["types"].items()]
        elif fam == "orders" or (ops and not any((f.get("medians") or {}).get(k, {}).get("median") is not None for k in keys)):
            tail = []               # each company's own stated amount: no median across companies of different sizes
        else:
            tail = [med_row("Median (companies)", f, keys)]
        head, every, widths, _ = drop_empty(head, body + tail, widths)
        body, tail = every[:len(body)], every[len(body):]
        one, many = SECTOR_WHO[fam]
        lead = sector_lines({"sector": {"families": {fam: f}}}, waiting=False)
        if fam == "orders":
            msg = f"{_n(f['n'], one, many)} whose own business update states an order figure, each with its period"
        elif ops:                   # m53: the companies whose own documents state a measure, of those the profile fits
            msg = (lead[0].rstrip(".") if lead else f"{_n(f['n'], one, many)} whose own documents state these measures, each with its period and source") + (
                f"; {f['of'] - f['n']} more without" if f.get("of", 0) > f["n"] else "")
        else:
            # R29: still being read is said with the count read so far; companies read with none filed are said apart
            late = f.get("pending") or 0
            none_filed = max(0, f.get("of", 0) - f["n"] - late)
            msg = ((lead[0].rstrip(".") if len(lead) == 1 else f"{_n(f['n'], one, many)} with filed figures, each type's medians apart") if lead
                   else f"{_n(f['n'], one, many)} with filed figures") + (
                f"; filed figures read for {f.get('read', f['of'] - late)} of {f['of']} so far, {late} still being read" if late else "") + (
                f"; {none_filed} more without" if none_filed else "")
        shown = {c for r in body for c in r[1:] if isinstance(c, str)}
        legend = LEGEND if shown & {"n/a", "n.c."} else ""
        ext = extreme_line(f)
        note = (f"From {f['checked']}, each company's latest; the period is the latest it covers; how each figure is worked out: ⟦{NOTES_TITLE}⟧."
                + (f" Not shown: {f['not_filed']}." if f.get("not_filed") else "")
                + ((" Medians: the companies that have the figure, the count in brackets when fewer than those it applies to"
                    + (", each type of insurer on its own" if typed else "") + f"; none under {MIN_BASE}.") if tail else "")
                + (f" {legend}" if legend else "") + (f" {ext}" if ext else ""))
        nh = note_h(note)
        room = BOT - TOP - nh - 0.15
        compact = len(body) > 10    # a long family: one line a company, so a page holds them (no half-empty second page)
        pages = table_pages(head, body + tail, widths, CW, room, most=26, compact=compact)
        if len(pages) > 1:          # the median rows stay together at the foot of the last page, every other page full
            fits = lambda rows_: sum(table_layout({"head": head, "rows": rows_, "widths": widths, "tight": True, "compact": compact}, CW, 99)["heights"]) <= room  # noqa: E731
            pages = table_pages(head, body, widths, CW, room, most=26, compact=compact)
            last = pages[-1]
            if fits(last + tail):
                pages[-1] = last + tail
            else:                   # the fewest rows carried over with the medians, so the page before stays full
                m_ = next((m_ for m_ in range(1, len(last)) if fits(last[-m_:] + tail)), max(1, len(last) - 1))
                pages[-1:] = [last[:-m_], last[-m_:] + tail]
        # deck163b (the owner, 10-11 Dec: "graph explains everything better"): the family's lead figure drawn, one bar a company as it filed
        # it, under the table where the page has room (a percentage or a multiple; amounts of different sizes are never set side by side)
        from .intel.metric_registry import VALUE
        bar_k, bar_rows = None, []
        for k in ([] if fam == "orders" else _lead_keys(fam, f) + keys):
            if k not in keys or (BY_ID[k].unit or "") not in ("pct", "chg", "x"):
                continue
            got_ = [f["rows"][i] for i in order if isinstance(f["rows"][i].get(k), (int, float))
                    and (sts.get(k) or [None] * len(f["rows"]))[i] in (None, VALUE)]
            if len(got_) >= MIN_BASE:
                bar_k, bar_rows = k, got_[:12]
                break
        for k_, chunk in enumerate(pages):
            s = Slide(f"{SECTOR_TITLE}: {SECTOR_PAGE[fam]}" + (f" ({k_ + 1} of {len(pages)})" if len(pages) > 1 else ""), msg, eyebrow=eyebrow)
            close_ = compact
            th = min(room, sum(table_layout({"head": head, "rows": chunk, "widths": widths, "tight": True, "compact": compact}, CW, 99)["heights"]))
            how_ = HOW["sector"]
            need_ = 1.75 + how_h(how_, CW)            # a column a company: the chart's height doesn't grow with their number
            if bar_k and k_ == len(pages) - 1 and room - th - 0.3 < need_ and not compact:
                th_c = sum(table_layout({"head": head, "rows": chunk, "widths": widths, "tight": True, "compact": True}, CW, 99)["heights"])
                if room - th_c - 0.3 >= 0.36 + how_h(HOW["sector_strip"], CW) + 0.75 and tab_whole(head, chunk, widths, CW):
                    th, close_ = th_c, True           # the rows set close, one line each, so the chart has its room
            s.add("table", (M, TOP, CW, th), head=head, rows=chunk, widths=widths, tight=True, compact=close_,
                  strong=[i for i, r in enumerate(chunk) if any(r is t for t in tail)])
            if bar_k and k_ == len(pages) - 1 and room - th - 0.3 >= need_:
                s.add("columns", (M, TOP + th + 0.3, CW, min(room - th - 0.3, need_ + 0.8)), title=f"As filed: {BY_ID[bar_k].label}, one column a company", how=how_,
                      cats=[label_forms(clean_name(r_["name"]), deep=False)[-1] for r_ in bar_rows],
                      series=[(BY_ID[bar_k].label, [r_[bar_k] for r_ in bar_rows], BLUE)], fmt={"pct": "pct1", "chg": "chg1"}.get(BY_ID[bar_k].unit, "x1"))
            elif bar_k and k_ == len(pages) - 1 and room - th - 0.3 >= 0.36 + how_h(HOW["sector_strip"], CW) + 0.75:
                # too little height for a column a company: the spread on one line, one dot a company, the median company marked
                s.add("strip", (M, TOP + th + 0.3, CW, min(room - th - 0.3, 0.36 + how_h(HOW["sector_strip"], CW) + 0.95)), title=f"As filed: {BY_ID[bar_k].label}, one dot a company", how=HOW["sector_strip"],
                      items=[(r_["name"], r_[bar_k]) for r_ in bar_rows], fmt={"pct": "pct1", "chg": "chg1"}.get(BY_ID[bar_k].unit, "x1"))
            s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)


CLAIMS_EACH = 4                 # tailwinds and risks shown at most, each (R21: the same number of each)
REST_H = 0.32           # the room the first page of a long table keeps for the line that says where the rest of it is
# long tables whose first page stays in the core and the rest goes to the appendix (R17-008: the core ran 51 pages)
SPILL = ("Operating figures", "Latest on this theme")
APPENDIX_TABLES = ("The latest quarter against a year earlier", "Ownership", "Events", "Management report cards")       # wholly in the appendix
SPILL_KEEP = {"Operating figures": 2}          # pages a table keeps in the core (the owner: operating figures for all layers on one or two pages)


def _rest_line(s, base: str, rest: int, y: float) -> None:
    """The line under the first page of a long table: how many more rows and the appendix page they are on."""
    s.add("text", (M, y, CW, REST_H - 0.04), paras=[f"The rest of this table, {_n(rest, 'more row')}: appendix, ⟦{base}, continued⟧."],
          size=BODY_MIN, floor=BODY_MIN, color=MUTED)


def _spill(slides: list) -> None:
    """Pages 2 onwards of the SPILL tables move to the start of the appendix, titled "<table>, continued (k of n)"; the first page keeps the
    table's own title and says where the rest is (_rest_line). The core keeps each table's summary line and its top rows."""
    at = next((i for i, s in enumerate(slides) if s.kind == "section" and s.title == "Appendix"), None)
    if at is None:
        return
    moved = []
    for base in SPILL:
        group = [s for s in slides if re.fullmatch(re.escape(base) + r" \(\d+ of \d+\)", s.title)]
        keep = SPILL_KEEP.get(base, 1)
        if len(group) <= keep:
            continue
        for k, s in enumerate(group[:keep], 1):
            s.title = base + (f" ({k} of {keep})" if keep > 1 else "")
        rest = group[keep:]
        for k, s in enumerate(rest, 1):
            s.title = f"{base}, continued" + (f" ({k} of {len(rest)})" if len(rest) > 1 else "")
        moved += rest
        last = group[keep - 1]
        if not any(p_.startswith("The rest of this table") for b in last.blocks for p_ in b.get("paras") or []):
            last.subtitle = f"{last.subtitle}; the rest: appendix, ⟦{base}, continued⟧"      # where the rest is, on the core's last page of it
    if not moved:
        return
    keep = [s for s in slides if s not in moved]
    at = next(i for i, s in enumerate(keep) if s.kind == "section" and s.title == "Appendix")
    slides[:] = keep[:at + 1] + moved + keep[at + 1:]


def _group_keys(chunk: list, tint: dict) -> dict:
    """`colors` keys count every row of a table, heading rows too: a tint keyed by plain rows, moved onto the full count."""
    out, k = {}, 0
    for j, r in enumerate(chunk):
        if isinstance(r, dict):
            continue
        for (pj, c), col in tint.items():
            if pj == k:
                out[(j, c)] = col
        k += 1
    return out


def _bizval(v, unit) -> str:
    """2,36,013 units, ₹33,275 billion, 34.2%: the unit as filed, Indian digit grouping (lib/biz.ts bizValue)."""
    if v is None:
        return "–"
    whole, _, frac = f"{abs(v):.2f}".partition(".")
    text = _cr(float(whole)) + ("." + frac.rstrip("0") if frac.rstrip("0") else "")
    text = ("−" if v < 0 else "") + text
    u = (unit or "").strip()
    if u == "%":
        return f"{text}%"
    if re.fullmatch(r"₹\s*crores?", u) and abs(v) >= 1e5:
        # deck181 (RC9, the live Private banks deck: "₹33,27,500 crore"): a lakh crore and more as every other page prints it
        from decimal import ROUND_HALF_UP, Decimal
        return f"{'−' if v < 0 else ''}₹{(Decimal(str(abs(v))) / Decimal(100000)).quantize(Decimal('0.01'), ROUND_HALF_UP)} lakh crore"
    if u.startswith("₹"):
        return f"₹{text} {u[1:].strip()}".strip()
    if u[:1] in "$€£" and u[1:2] == " ":           # r63e: "$2,000 million", the sign before the amount as "₹" is
        return f"{u[0]}{text} {u[1:].strip()}".strip()
    return f"{text} {u}".strip()


# r63e (LIVE10A-018, the live Private banks theme: operating figures "₹33,275 billion" beside "₹6,51,491 crore"): one money unit in a table.
# A currency's amounts filed in another scale are put in the one the table prints: rupees in crore, the deck's Indian unit; any other
# currency in the scale most of its rows file
_CURRENCY = (("₹", r"₹|rs\.?|inr|rupees?"), ("$", r"us\$|\$|usd"), ("€", r"€|eur"), ("£", r"£|gbp"))
_SCALE = (("crore", r"crores?|cr", 1e7), ("lakh", r"lakhs?", 1e5), ("billion", r"billions?|bn", 1e9), ("million", r"millions?|mn|mln|m", 1e6),
          ("thousand", r"thousands?|k", 1e3))


def money_unit(unit) -> tuple[str, str, float] | None:
    """("₹", "crore", 1e7) for "₹ Cr", "Rs crore" or "INR crore"; ("$", "million", 1e6) for "USD million"; None for a unit that is no
    amount of money (units, %, MW) or names no scale."""
    u = str(unit or "").strip().lower()
    for sym, rx in _CURRENCY:
        m = re.match(rf"^(?:{rx})\s*", u)
        if m:
            rest = u[m.end():].strip()
            for name, srx, f in _SCALE:
                if re.fullmatch(srx, rest):
                    return sym, name, f
            return None
    return None


def one_money_unit(rows: list) -> list:
    """The operating figures' rows with each currency's amounts in one scale (value, previous and year-ago; the changes are ratios and stay),
    the unit said as "₹ crore" or "$ million"; rows of a unit that is no money, and headings, as they are. Rows already in one scale are
    unchanged."""
    by: dict = {}
    for r in rows:
        mu = None if isinstance(r, dict) and "group" in r else money_unit(r.get("unit"))
        if mu:
            by.setdefault(mu[0], {}).setdefault((mu[1], mu[2]), 0)
            by[mu[0]][(mu[1], mu[2])] += 1
    to = {}
    for sym, cnt in by.items():
        if len(cnt) < 2 and not (sym == "₹" and next(iter(cnt))[0] != "crore"):
            continue
        to[sym] = ("crore", 1e7) if sym == "₹" else max(cnt.items(), key=lambda kv: (kv[1], kv[0][1] == 1e6))[0]
    if not to:
        return rows
    out = []
    for r in rows:
        mu = None if isinstance(r, dict) and "group" in r else money_unit(r.get("unit"))
        if not mu or mu[0] not in to or mu[1] == to[mu[0]][0]:
            out.append(r)
            continue
        k = mu[2] / to[mu[0]][1]
        out.append({**r, "unit": f"{mu[0]} {to[mu[0]][0]}", "unit_filed": r.get("unit"),
                    **{f: round(r[f] * k, 2) for f in ("value", "prev", "year_ago") if isinstance(r.get(f), (int, float))}})
    return out


def _bizchg(c, unit) -> str:
    if c is None:
        return "–"
    s = "+" if c > 0 else "−" if c < 0 else ""
    return f"{s}{abs(c):.2f} pts" if "%" in (unit or "") else f"{s}{abs(c):.1f}%"


def _period(p: str, span: str = "month") -> str:
    try:
        y, m = (int(x) for x in str(p).split("-")[:2])
    except ValueError:
        return str(p)
    if span == "quarter" and m in (6, 9, 12, 3):
        return f"Q{ {6: 1, 9: 2, 12: 3, 3: 4}[m]} FY{(y + 1 if m >= 4 else y) % 100:02d}"
    return f"{date(2000, m, 1).strftime('%b')} {y}"


STALE_MONTHS = {"month": 3, "quarter": 6}       # an operating figure for a period this many months before the deck's day is marked old


def biz_stale(r: dict, today: date) -> bool:
    """Whether an operating figure's period ended long before the deck was made (Bharat Forge's Q1 FY26 in a November 2026 deck)."""
    try:
        y, m = (int(x) for x in str(r.get("period")).split("-")[:2])
    except ValueError:
        return False
    return (today.year - y) * 12 + today.month - m > STALE_MONTHS.get(r.get("span") or "month", 3)


def _biz_slides(slides: list, title: str, rows: list, eyebrow: str, today: date | None = None) -> None:
    """The operating figures companies file between results (the page's business-update tables), each with its filing's day (linked). A figure
    for an old period is marked "(old)" in red; a figure held for checking (theme_data.hold_suspect) shows "held" for what it was compared with,
    and for both comparisons when the latest figure itself is in doubt (R18). A row {"group": name} heads a layer's figures."""
    today = today or datetime.now(IST).date()
    head = ["Company", "Period", "Latest", "Previous", "Year ago", "On previous", "On the year", "Filed"]
    widths = [3.2, 1.35, 1.6, 1.5, 1.5, 1.15, 1.15, 1.3]
    out, held = [], False
    for r in one_money_unit(rows):
        if isinstance(r, dict) and "group" in r:
            out.append(r)
            continue
        old = biz_stale(r, today)
        hold = r.get("held") or ""
        held = held or bool(hold)

        def cmp_(k, r=r, hold=hold):
            if r.get(k) is None and (r.get("held_latest") or ("previous" in hold if k == "prev" else "year" in hold)):
                return "held"
            return _bizval(r.get(k), r.get("unit"))
        out.append([f"{r['name']}: {r.get('metric') or ''}".rstrip(": "), _period(r.get("period"), r.get("span") or "month") + (" (old)" if old else ""),
                    _bizval(r.get("value"), r.get("unit")), cmp_("prev"), cmp_("year_ago"),
                    _bizchg(r.get("change_prev"), r.get("unit")), _bizchg(r.get("change_year"), r.get("unit")),
                    {"text": _day(r.get("filed")), "url": r["url"]} if r.get("url") else _day(r.get("filed"))])
    note = ("Monthly or quarterly figures the companies filed with the exchange between results, as filed; changes are plain changes, not a view. "
            "(old): a period that ended months before this deck." + (" held: the compared figure is held for checking (the same figure as another "
                                                                     "company's, or a move too large to take as filed, when neither comparison is shown)." if held else ""))
    nh = note_h(note)
    pages = table_pages(head, out, widths, CW, BOT - TOP - nh - 0.1)
    for k, chunk in enumerate(pages):
        s = Slide(title + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else ""),
                  "Operating figures filed with the exchange between results, as filed", eyebrow=eyebrow)
        s.add("table", (M, TOP, CW, BOT - TOP - nh - 0.1), head=head, rows=chunk, widths=widths,
              colors={(j, 1): DOWN for j, r in enumerate(chunk) if not isinstance(r, dict) and str(r[1]).endswith("(old)")})
        s.add("text", (M, BOT - nh, CW, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)


def size_mark(x: dict) -> str:
    """gl52 (R52): a largest company's mark when it runs other businesses too: the theme's segment counted, or its whole market value."""
    if x.get("segment"):
        return f" (its {x['segment']} segment, {x['segment_pct']:.1f}% of revenue)"
    return " (whole company)" if x.get("whole") else ""


def no_median(row: list) -> bool:
    """deck96: whether a table's median row holds no median: every cell after its label empty or a dash ("–", "– (2 of 4)")."""
    return all(not str(_cell_text(c)).strip() or str(_cell_text(c)).strip().startswith("–") for c in row[1:])


def once_marked(name: str, mark: str) -> str:
    """deck96: a name with its bracketed mark added, said once: a name that already carries that mark keeps it once."""
    return name if mark and mark.strip() in name else name + mark


def size_note(size: dict) -> str:
    """gl52: how a company that runs other businesses too is counted in the theme's market value."""
    parts = []
    if size.get("segment_counted"):
        parts.append("a company that runs other businesses too counts the share of its market value of its segment that is the theme's, by that "
                     "segment's share of its revenue")
    if size.get("whole_listed"):
        parts.append(f"{_n(len(size['whole_listed']), 'company that runs', 'companies that run')} other businesses too with no such segment stored "
                     "are in no total or share, and are listed under the table with their market value")
    return (" " + "; ".join(parts)[:1].upper() + "; ".join(parts)[1:] + ".") if parts else ""


def _numbers(slides: list, v: dict, sec: dict, cap, eb, left_out: list, name_of) -> None:
    """The theme in numbers, a slide for each of the page's cards (NumbersCards): a chart where figures compare, the table beside it."""
    E = lambda: eb("The theme in numbers")  # noqa: E731
    size = sec.get("size") or {}
    big = size.get("biggest") or []
    if big:
        nv = size.get("with_value", 0)
        msg = (f"The three largest make up {_pc(size['top3_share'])} of the theme's market value of {cap(size.get('total_cap'))} ({_n(nv, 'company', 'companies')} with figures and a market value"
               f"{no_value_words(size, short=True)})"
               if size.get("top3_share") is not None else f"The theme's {_n(nv, 'company', 'companies')} with figures and a market value are worth {cap(size.get('total_cap'))} together"
               + no_value_words(size, short=True))
        s = Slide("Size and shape", msg, eyebrow=E())
        # deck96 (the live Capital goods deck: "Larsen & Toubro Limited (whole company) (whole company)"): a mark is said once on a name
        rows = [[once_marked(name_of(x["symbol"], x["name"]), size_mark(x)), cap(x.get("cap")), _pc(x.get("share"))] for x in big]
        if size.get("top3_share") is not None:          # the headline's share is a row of the table (R25)
            rows.append(["The three largest together", cap(sum(x.get("cap") or 0 for x in big[:3])), _pc(size["top3_share"])])
        rows.append([f"All {size.get('with_value', 0):,} companies with figures and a market value", cap(size.get("total_cap")), "100.0%"])
        ab_ = size.get("abroad_listed") or {}
        if ab_.get("n"):         # deck127 (LIVE22 A N-02): what the total leaves out, a row of the table the findings' sentence reproduces from
            rows.append([f"Not in the total: {_n(ab_['n'], 'US-listed company', 'US-listed companies')} based abroad", cap(ab_.get("total_cap")), "–"])
        lw = 6.2
        wl = size.get("whole_listed") or []       # deck105: whole-company members with no theme segment stored, under the table, in no total
        wl_note = (f"Not in the total or shares (whole companies, no theme segment stored): "
                   + "; ".join(f"{name_of(x['symbol'], x['name'])} {cap(x.get('cap'))}" for x in wl[:6]) + (f"; and {len(wl) - 6} more" if len(wl) > 6 else "")) if wl else ""
        ab = size.get("abroad_listed") or {}
        if ab.get("n"):          # deck127 (LIVE22 A N-02): US-listed companies based abroad, in no total (a foreign issuer's figures), said with their value
            ab_note = (f"Also not in the total or shares (US-listed, based abroad, {cap(ab.get('total_cap'))} together): "
                       + "; ".join(f"{x.get('name') or x.get('symbol')} {cap(x.get('cap'))}" for x in (ab.get("names") or [])) + (f"; and {ab['n'] - len(ab['names'])} more" if ab["n"] > len(ab["names"]) else ""))
            wl_note = f"{wl_note} {ab_note}." if wl_note else f"{ab_note}."
        wh_ = (0.85 if wl and ab.get("n") else 0.5) if wl_note else 0
        s.add("table", (M, TOP, lw, BOT - TOP - 0.3 - wh_), head=["Company", "Market value", "Share of the theme"], rows=rows, widths=[3.2, 1.5, 1.5], strong=list(range(len(big), len(rows))))
        if wl_note:
            s.add("text", (M, BOT - 0.3 - wh_ + 0.05, lw, wh_ - 0.05), paras=[wl_note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        top = big[:10]
        s.add("hbars", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP - 0.3), title="Share of the theme's market value", cats=[x["name"] for x in top],
              vals=[x.get("share") or 0 for x in top], fmt="pct", how=HOW["size"])
        s.add("text", (M, BOT - 0.25, CW, 0.25), paras=["Market value: price times shares in issue, as each company's page shows it." + size_note(size)],
              size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    gm = sec.get("growth") or {}
    agg, gmed = gm.get("aggregate") or {}, gm.get("median") or {}
    mk = sec.get("market") or {}
    meds = sec.get("medians") or {}
    if agg or gmed or any(meds.values()):          # c54: members listed with no figure give no median, and no page of none
        grow = [[label, _chg((agg.get(f"{k}_1y") or {}).get("value")), _chg((agg.get(f"{k}_3y") or {}).get("value")),
                 _chg((gmed.get(f"{k}_1y") or {}).get("median")), _chg((gmed.get(f"{k}_3y") or {}).get("median"))] for k, label in (("revenue", "Revenue"), ("profit", "Net profit"))]
        whole = mostly_whole((v.get("checks") or {}).get("whole_points"), (v.get("checks") or {}).get("with_ebitda"))
        # deck162: a theme figure of fewer than MIN_BASE companies shows their count, never a median ("– (2)", R20)
        vs = [["EBITDA margin", _medn(meds.get("ebitda"), None, lambda x: _pcw(x, bool(whole))), str((meds.get("ebitda") or {}).get("n", "–")), _pcw((mk.get("opm") or {}).get("median"), bool(whole))],
              ["Net margin", _medn(meds.get("net")), str((meds.get("net") or {}).get("n", "–")), _med(mk.get("net_margin"))],
              ["ROCE", _medn(meds.get("roce")), str((meds.get("roce") or {}).get("n", "–")), _med(mk.get("roce"))],
              ["ROE", _medn(meds.get("roe")) if (v.get("checks") or {}).get("lenders") else "–", str((meds.get("roe") or {}).get("n", "–")), "–"],
              # deck162: fewer than MIN_BASE companies: their count, never a median ("– (2)", R20)
              ["Revenue growth, 3 years a year", _medn(gmed.get("revenue_3y"), None, _chg), str((gmed.get("revenue_3y") or {}).get("n", "–")), _med(mk.get("sales_cagr_3y"), _chg)]]
        vs = [r_ for r_ in vs if r_[1] != "–"]          # a median no company has (lenders' EBITDA margin) is no row (R18)
        vs += aggregate_margin_rows(sec.get("margins") or {})
        vh_, vs, vw_, _ = drop_empty(["Median", "Theme", "Companies", "All listed"], vs, [2.8, 1.3, 1.3, 1.3], keep=(0, 1))
        r1 = (agg.get("revenue_1y") or {}).get("value")
        a1 = agg.get("revenue_1y") or {}
        cov = f", {a1['cover']}% of the theme's revenue" if a1.get("cover") is not None else ""       # deck105 (LIVE20A-002): the tile says its coverage
        # deck181 (RC10, the live FMCG deck p.17 with no headline: its first part's "99% of the theme's revenue", on no table, made the check
        # drop the whole line): the companies and their share of revenue a part of their own, so only that part can give way
        msg = (f"Revenue together grew {_chg(r1)} in the latest year, each company on its own latest financial year; "
               f"{_n(a1.get('n') or 0, 'company', 'companies')}{cov}" if r1 is not None else "Growth and margins of the theme's companies")
        if meds.get("ebitda") and mk.get("opm") and (meds["ebitda"].get("n") or 0) >= MIN_BASE:
            msg += (f"; the median company's EBITDA margin is {_pcw(meds['ebitda']['median'], bool(whole))} ({meds['ebitda']['n']}) against {_pcw(mk['opm']['median'], bool(whole))} "
                    "for all listed companies")
        if pooled_ways(v):          # m57 (R57 audit REN-2): figures over layers that earn differently say they are pooled, and where each is apart
            msg += f"; pooled across layers that earn in different ways (each layer on its own figures: ⟦{LAYER_PROFILE_TITLE}⟧)"
        s = Slide("Growth and profitability", msg, eyebrow=E())
        lw = 7.0
        gh_ = ["Measure", "Together, 1 year", "Together, 3 years a year", "Median company, 1 year", "Median company, 3 years a year"]
        gw = [1.5, 1.3, 1.5, 1.4, 1.6]
        g_h = table_height(gh_, grow, gw, lw)
        s.add("text", (M, TOP, lw, 0.3), paras=["Revenue and profit growth"], size=12, floor=12, bold=True, color=INK2)
        s.add("table", (M, TOP + 0.36, lw, g_h), head=gh_, rows=grow, widths=gw, tight=True)
        y2 = TOP + 0.36 + g_h + 0.22
        s.add("text", (M, y2, lw, 0.3), paras=["Margins and returns: the theme against all listed companies"], size=12, floor=12, bold=True, color=INK2)
        note = ("Together: the companies' figures added up, for those that report both ends of the period. Median: the middle company's own rate. "
                "Companies that run other businesses too, and net margins not reconciled with their own filed figures, are left out.")
        if gmed.get("revenue_5y") or gmed.get("profit_5y"):
            note += f" Median company, 5 years a year: revenue {_med(gmed.get('revenue_5y'), _chg)}, profit {_med(gmed.get('profit_5y'), _chg)}."
        cats, th, al = [], [], []
        for label, a, bm in (("EBITDA margin", meds.get("ebitda"), mk.get("opm")), ("Net margin", meds.get("net"), mk.get("net_margin")),
                             ("ROCE", meds.get("roce"), mk.get("roce")), ("Revenue growth, 3y", gmed.get("revenue_3y"), mk.get("sales_cagr_3y"))):
            if a and bm and (a.get("n") or 0) >= MIN_BASE:        # deck162: no bar of a "median" of one or two companies
                cats.append(label)
                th.append(a["median"])
                al.append(bm["median"])
        # R25: the note sits under the chart, so the margins table has room for the aggregate margin the findings state
        rw = CW - lw - 0.4
        nh = note_h(note, rw)
        gtitle = "Median company: the theme against all listed"
        ghow = HOW["growth"]
        gseries = [("Theme", th, BLUE), ("All listed", al, LINE2)]
        if not cats:
            # deck163b (the owner: "graph explains everything better"): with no all-listed figure to set beside (a lender theme), the page's
            # growth drawn: each figure's growth in the latest year, the companies added together beside the median company (a median of
            # MIN_BASE or more)
            for k_, label_ in (("revenue", "Revenue"), ("profit", "Net profit")):
                t_, m_ = (agg.get(f"{k_}_1y") or {}).get("value"), gmed.get(f"{k_}_1y") or {}
                if t_ is not None and m_.get("median") is not None and (m_.get("n") or 0) >= MIN_BASE:
                    cats.append(label_)
                    th.append(round(t_, 1))
                    al.append(round(m_["median"], 1))
            gtitle, ghow = "Growth in the latest year", HOW["growth_1y"]
            gseries = [("Together", th, BLUE), ("Median company", al, ORANGE)]
        s.add("table", (M, y2 + 0.36, lw, BOT - y2 - 0.36 - 0.1), head=vh_, rows=vs, widths=vw_)
        if cats:
            s.add("columns", (M + lw + 0.4, TOP, rw, BOT - TOP - nh - 0.15), title=gtitle, cats=cats, fmt="pct" if gtitle != "Growth in the latest year" else "chg",
                  series=gseries, how=ghow)
        s.add("text", (M + lw + 0.4, BOT - nh, rw, nh) if cats else (M + lw + 0.4, TOP + 0.36, rw, nh), paras=[note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    # margins over time: the findings and "What moved the aggregate margin" carry the change, so no page of its own (R19)
    val = sec.get("valuation") or {}
    if val.get("pe") or val.get("pb") or val.get("ev_ebitda"):
        peers = dated_peers(v)
        pp = peers.get("pe") or {}
        # who the P/E is of (R20): the profitable companies, with how many loss-makers have none and the profitable share
        pe_n, losses = (val.get("pe") or {}).get("n", 0), val.get("losses") or 0
        other = val.get("no_pe_profit") or 0           # y57 (R57): no P/E but a profit in the latest year, never called a loss-maker
        pop = val.get("n") or (pe_n + losses + other)
        apart = "; ".join(x for x in (f"{_n(losses, 'loss-maker')} with none" if losses else "",
                                      f"{other:,} with a profit in the latest year and no P/E stored" if other else "") if x)
        # deck177 (the live PSB deck: "P/E, the 1 companies with one", a range of one company, "The theme's median P/E is 10.2x now" and a
        # weekly median line through medians of one bank): no median, range, headline or median line of the theme's P/E from fewer than
        # MIN_BASE companies, and one company said as one
        pe_ok = pe_n >= MIN_BASE
        pe_label = (f"P/E, the {_n(pe_n, 'company', 'companies')} with one ({round(pe_n / pop * 100)}% of {pop}; {apart})"
                    if apart and pe_n else "P/E (last four quarters)")
        pe_span = span_mid(val.get("pe"), _times) if pe_ok else "–"
        rows = [[pe_label, _medn(val.get("pe"), None, _times), pe_span, str((val.get("pe") or {}).get("n", "–")),
                 "–", _med(val.get("market_pe"), _times)]]
        if pp.get("n"):     # the same basis as the headline: the companies with comparable peers, against their peers' median (R17-010)
            rows.append([f"P/E, companies with comparable peers {peer_set_words(pp)}", _times(pp.get("theme")), f"{premium_words(pp['premium'])} peers"
                         if pp.get("premium") is not None else "", str(pp.get("n", "–")), _times(pp.get("peers")), "–"])
        if (pp.get("none") or 0) and pe_n:     # R27: counted as such, never set against the whole market
            rows.append(["P/E, companies with no comparable peer set", "not comparable", "", str(pp["none"]), "not comparable", "–"])
        rows += [r_ for r_ in (
                ["P/B", _med(val.get("pb"), _times), span_mid(val.get("pb"), _times), str((val.get("pb") or {}).get("n", "–")), "–", _med(val.get("market_pb"), _times)],
                ["EV/EBITDA (latest year)", _med(val.get("ev_ebitda"), _times), span_mid(val.get("ev_ebitda"), _times), str((val.get("ev_ebitda") or {}).get("n", "–")), "n/a", "n/a"])
                 if r_[1] != "–"]           # a measure no company has (EV/EBITDA for lenders) is no row (R18)
        for key, label, f in (("sales_3y", "Revenue growth, 3 years a year", _chg), ("roce", "ROCE", _pc)):
            if (peers.get(key) or {}).get("n"):
                rows.append([f"{label}, companies with comparable peers {peer_set_words(peers[key])}", f(peers[key]["theme"]), "", str(peers[key]["n"]),
                             f(peers[key]["peers"]), "–"])
        from .intel.theme_data import relative_ok
        descriptive = not relative_ok(val)
        if descriptive:
            # R29 (P1): comparable peers for under half of the companies with a P/E: the theme's own medians and spread, by layer and over
            # time, each with its count; no column or sentence sets them against peers or the whole market
            rows = [r_ for r_ in (
                [pe_label, _medn(val.get("pe"), None, _times), pe_span, str((val.get("pe") or {}).get("n", "–"))],
                ["P/B", _med(val.get("pb"), _times), span_mid(val.get("pb"), _times), str((val.get("pb") or {}).get("n", "–"))],
                ["EV/EBITDA (latest year)", _med(val.get("ev_ebitda"), _times), span_mid(val.get("ev_ebitda"), _times), str((val.get("ev_ebitda") or {}).get("n", "–"))])
                if r_[1] != "–"]
        if descriptive:
            msg = descriptive_line(val)
        elif pp.get("premium") is not None:
            msg = pe_peer_line(pp)
        elif val.get("pe") and val.get("market_pe") and pe_ok:
            msg = f"The theme's median P/E is {_times(val['pe']['median'])} against {_times(val['market_pe']['median'])} for all {val.get('market_n', 0):,} listed companies with one"
        else:
            msg = "Price against earnings, book value and EBITDA, the theme against companies of similar market value"
        if apart and pe_n:
            msg += f"; P/E of {pe_n} of the {pop} companies, {apart.replace('; ', ', ')}"
        s = Slide("Valuation", msg, eyebrow=E())
        rng_head = ("Range (10th to 90th percentile)" if any((val.get(k) or {}).get("p10") is not None for k in ("pe", "pb", "ev_ebitda"))
                    else "Range")
        # deck177: the weekly line only of medians of MIN_BASE companies or more (a point that keeps its count), and none while the theme's
        # own P/E now is of fewer
        hist = [x for x in val.get("history") or [] if (x.get("pe_n") is None or x["pe_n"] >= MIN_BASE)] if pe_ok else []
        # deck181 (RC5, the live Telecom deck: "38.2x" in the headline, its weekly line's 11 Dec point 37.6x): the line's point of the deck's
        # own day is the median the page states, from the one set of prices (a point kept earlier that day was of earlier prices)
        if hist and (val.get("pe") or {}).get("median") is not None and str(hist[-1].get("d"))[:10] == str(v.get("as_of") or "")[:10]:
            hist = hist[:-1] + [{**hist[-1], "pe": val["pe"]["median"]}]
        # deck89 (owner, 25 Nov: a chart on most pages): with no P/E history to draw, the P/E of the largest companies that have one
        pe_top = sorted((x for x in sec.get("leaders") or [] if (x.get("pe") or 0) > 0 and x.get("cap") and (v.get("status") or {}).get(x.get("symbol")) != "unverified"),
                        key=lambda x: -x["cap"])[:10] if len(hist) < MIN_POINTS else []
        lw = 7.0 if len(hist) >= MIN_POINTS or len(pe_top) >= 3 else CW         # LIVE6-008: no "weekly" line through 2 points; the table keeps the page's width
        # R27 (P2): how each is worked out, and who the peers are, live on the notes page; this page says only what its figures are of
        notes = []
        if val.get("losses"):
            notes.append(f"A loss-maker has no P/E: {_n(val['losses'], 'company', 'companies')} left out of the P/E median.")
        if other:
            notes.append(f"{_n(other, 'company', 'companies')} with a profit in the latest full year {'has' if other == 1 else 'have'} no P/E stored "
                         "(a loss over the last four quarters, or no four quarters on record): left out of the P/E median, not counted as loss-makers.")
        if val.get("ev_missing"):
            notes.append(f"EV/EBITDA is n/a for {_n(val['ev_missing'], 'company', 'companies')} where debt, cash or EBITDA isn't stored; the market's debt and "
                         "cash aren't kept, so it has no comparison.")
        if val.get("history_apart"):            # r63e: kept weekly points of another membership, out of the line
            ha = val["history_apart"]
            notes.append(f"{_n(ha['points'], 'earlier weekly median', 'earlier weekly medians')} of another membership "
                         f"({', '.join(f'{k:,}' for k in ha['n'])} companies, against its {ha['now']:,} now) left out of the theme's P/E history.")
        own5 = val.get("own_5y")
        if own5 and val.get("pe") and val.get("market_pe") and pe_ok:         # ai117 (024): the theme's median P/E against its own history and the market's
            notes.insert(0, f"The theme's median P/E is {_times(val['pe']['median'])} now; its own median over {_n(own5['n'], 'week')} kept since "
                            f"{_day(own5['since'])} is {_times(own5['median'])}; the median of all {val.get('market_n', 0):,} listed companies with one is "
                            f"{_times(val['market_pe']['median'])}.")
        if len(hist) < MIN_POINTS:
            notes.append("The theme's own P/E history builds forward from its page: it keeps the median once a week"
                         + (f" ({_n(len(hist), 'week')} so far; a line is drawn from {MIN_POINTS})." if hist else "."))
        if descriptive:
            notes.append(peer_cover_words(val) + " Each figure is the theme's own: no peer or market comparison is made.")
        elif peer_moved_line(pp):          # R35: the stored run before this one, when the peers' median is more than 5% away from it
            notes.insert(0, peer_moved_line(pp))
        notes.append(f"How each is worked out, and who the comparable peers are: {NOTES_POINTER}.")
        if descriptive:
            vhead, rows, vw, _ = drop_empty(["Measure", "Theme median", rng_head, "Companies"], rows, [2.6, 1.3, 1.8, 1.2], keep=(0, 1))
        else:
            vhead, rows, vw, _ = drop_empty(["Measure", "Theme median", rng_head, "Companies", "Comparable peers", "All listed"], rows,
                                            [2.3, 1.2, 1.7, 1.1, 1.4, 1.1], keep=(0, 1))
        lay = layer_valuation_rows(val) if descriptive else None
        # deck177 (the live Real estate deck: the measures table ran past its card, its last row "ROCE, companies with comparable peers (own
        # sector, similar market value: outside this theme for 20, with this theme's other ..." under the notes): where the table and a card
        # of notes don't both fit, each row names its measure shortly and its peer set and counts are said once in the notes
        if TOP + table_height(vhead, rows, vw, lw) + 0.25 + VAL_NOTES_MIN > BOT:
            short_ = {r_[0]: r_[0][:r_[0].find(" (")] for r_ in rows if " (" in r_[0] and r_[0].endswith(")") and len(r_[0]) - r_[0].find(" (") > 24}
            if short_:
                rows = [[short_.get(r_[0], r_[0])] + list(r_[1:]) for r_ in rows]
                own_ = "own sector, similar market value"
                peer_ = [f"{lab.removesuffix(', companies with comparable peers')} {long_[len(lab) + 2:-1].removeprefix(own_).lstrip(':, ')}"
                         for long_, lab in short_.items() if lab.endswith(", companies with comparable peers") and long_[len(lab) + 2:-1].startswith(own_)]
                if peer_:
                    notes.insert(0, f"Comparable peers ({own_}): " + "; ".join(peer_) + ".")
        if pe_top and len(hist) < MIN_POINTS:
            # deck89: the P/E chart only where the page's table and every note still fit beside it at full size (else the full width)
            need_ = table_height(vhead, rows, vw, lw) + 0.25 + card_height({"title": "What the figures are of", "lines": notes}, lw, False, 12)
            if lay:
                lh0, lr0, lw0, _ = drop_empty(*lay, keep=(0,))
                need_ += table_height(lh0, lr0, lw0, lw) + 0.25
            if TOP + need_ > BOT:
                pe_top, lw = [], CW
        # deck163b (the owner, 10-11 Dec: "graph explains everything better"): a valuation page with no chart draws one: P/B against ROE, one
        # dot a company, for lenders; else each layer's median P/E; else the largest companies' P/E. Beside the page's tables and notes where
        # they fit narrower at the notes' size, else beside the notes under the tables
        vis = valuation_visual(v, sec, val, name_of) if lw == CW and len(hist) < MIN_POINTS else None
        said_v = {"title": "What the figures are of", "lines": [re.sub(r"⟦[^⟧]*⟧", "p. 00", x) for x in notes]}      # a page reference prints as its page
        vis_beside = False
        if vis:
            need_ = table_height(vhead, rows, vw, 7.0) + 0.25 + card_height(said_v, 7.0, False, BODY_MIN)
            if lay:
                lh0, lr0, lw0, _ = drop_empty(*lay, keep=(0,))
                need_ += table_height(lh0, lr0, lw0, 7.0) + 0.25
            if TOP + need_ <= BOT - 0.05:
                lw, vis_beside = 7.0, True
        vh = table_height(vhead, rows, vw, lw)
        if TOP + vh + 0.25 + VAL_NOTES_MIN > BOT:
            # deck177: a table that leaves its notes no room even said shortly takes the page's width, then goes on over two pages ("Valuation
            # (1 of 2)", the notes under its last rows), never cut and never under the notes
            lw, pe_top, hist, vis, vis_beside = CW, [], [], None, False
            vh = table_height(vhead, rows, vw, lw)
        if TOP + vh + 0.25 + VAL_NOTES_MIN > BOT:
            parts_ = table_pages(vhead, rows, vw, lw, BOT - TOP)
            parts_ = parts_ if len(parts_) > 1 else [rows[:-1], rows[-1:]]
            s.title = "Valuation (1 of 2)"
            s.add("table", (M, TOP, lw, table_height(vhead, parts_[0], vw, lw)), head=vhead, rows=parts_[0], widths=vw, tight=True)
            slides.append(s)
            rows = [r_ for p_ in parts_[1:] for r_ in p_]
            vh = table_height(vhead, rows, vw, lw)
            s = Slide("Valuation (2 of 2)", msg, eyebrow=E())
        s.add("table", (M, TOP, lw, vh), head=vhead, rows=rows, widths=vw, tight=True)
        y_ = TOP + vh + 0.25
        if lay:
            lh_, lr_, lwd, _ = drop_empty(*lay, keep=(0,))
            lt = table_height(lh_, lr_, lwd, lw)
            bars_v = valuation_visual(v, sec, val, name_of, dots=False) if vis and not vis_beside else None
            if bars_v and bars_v["kind"] == "hbars":
                # deck163b: the layers' own medians and the bars side by side, the notes under both, where the dots or bars have no room
                # beside the notes
                ltw = round(CW * 0.5, 2)
                lt_n = table_height(lh_, lr_, lwd, ltw)
                rowh = max(lt_n, 0.26 * len(bars_v["cats"]) + 0.45 + how_h(bars_v["how"], CW - ltw - 0.4))
                if BOT - y_ - rowh - 0.25 >= card_height(said_v, CW, False, BODY_MIN) + 0.05 and \
                        BOT - y_ < (2.4 if vis["kind"] == "scatter" else 0.26 * len(vis.get("cats") or []) + 0.45 + how_h(vis["how"], CW * 0.4)) + lt + 0.25:
                    s.add("table", (M, y_, ltw, lt_n), head=lh_, rows=lr_, widths=lwd, tight=True)
                    k_ = bars_v.pop("kind")
                    s.add(k_, (M + ltw + 0.4, y_, CW - ltw - 0.4, rowh), **bars_v)
                    y_ += rowh + 0.25
                    lt, vis = None, None
            if lt is not None and BOT - y_ - lt - 0.25 >= 1.0:          # the notes keep room for their lines
                s.add("table", (M, y_, lw, lt), head=lh_, rows=lr_, widths=lwd, tight=True)
                y_ += lt + 0.25
        card_v = {"title": "What the figures are of", "lines": notes}
        if vis and not vis_beside and vis["kind"] == "scatter" and BOT - y_ < 2.4:
            vis = valuation_visual(v, sec, val, name_of, dots=False)          # too short for the dots: the bars, which need less height
        if vis and not vis_beside and vis["kind"] == "hbars":
            vneed = 0.26 * len(vis["cats"]) + 0.45 + how_h(vis["how"], CW * 0.4)
        else:
            vneed = 2.4
        cw_v = next((round(CW * f_, 2) for f_ in (0.5, 0.56, 0.62) if card_height(said_v, round(CW * f_, 2), False, BODY_MIN) <= BOT - y_ - 0.05), None) \
            if vis and not vis_beside and BOT - y_ >= max(1.5, vneed) else None
        if vis and vis_beside:
            s.add("cards", (M, y_, lw, BOT - y_), cols=1, fill=True, size=12, items=[card_v])
            k_ = vis.pop("kind")
            s.add(k_, (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), **vis)
        elif vis and cw_v:
            s.add("cards", (M, y_, cw_v, BOT - y_), cols=1, fill=True, size=12, items=[card_v])
            k_ = vis.pop("kind")
            s.add(k_, (M + cw_v + 0.4, y_, CW - cw_v - 0.4, BOT - y_), **vis)
        else:
            s.add("cards", (M, y_, lw, BOT - y_), cols=1, fill=True, size=12, items=[card_v])
        if len(pe_top) >= 3:
            s.add("hbars", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title=f"P/E of the {_n(len(pe_top), 'largest company', 'largest companies')} with one",
                  cats=[name_of(x["symbol"], x["name"]) for x in pe_top], vals=[x["pe"] for x in pe_top], fmt="x", how=HOW["pe_top"])
        if len(hist) >= MIN_POINTS:
            h = hist[-26:]
            s.add("lines", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title=f"The theme's median P/E, weekly ({_day(h[0]['d'])} to {_day(h[-1]['d'])})",
                  cats=[_day(x["d"])[:6] for x in h], series=[("Median P/E", [x["pe"] for x in h], BLUE)], fmt="x", labels=len(h) <= 8, how=HOW["pe_history"])
        slides.append(s)

    # the latest quarter against a year earlier: the summary only, the median and how many rose or fell, with each company's change in a chart
    # (R19: no per-company table; each company's figures are in the appendix)
    qt = sec.get("quarter") or {}
    qc = qt.get("companies") or []
    if qc:
        bars = [x for x in qc if x.get("sales") is not None]
        later = qt.get("earlier") or []
        # d1: a median of fewer than MIN_BASE companies is never said (the tile shows "– (2)")
        med_q = (qt.get("sales") or {}) if ((qt.get("sales") or {}).get("n") or 0) >= MIN_BASE else {}
        msg = (f"In the quarter to {qt.get('quarter') or 'the latest'}, {qt.get('sales_up', 0)} of {len(bars)} companies reported higher revenue than a year "
               "before" + (f"; the median change is {_chg(med_q.get('median'))}" if med_q.get("median") is not None else ""))
        s = Slide("The latest quarter against a year earlier", msg, eyebrow=E())
        sn = (qt.get("sales") or {}).get("n") or (qt.get("sales_up", 0) + qt.get("sales_down", 0))
        pn = (qt.get("profit") or {}).get("n") or (qt.get("profit_up", 0) + qt.get("profit_down", 0))
        tiles = [("Quarter", qt.get("quarter") or "–", f"{_n(len(qc), 'company', 'companies')} reporting it"),
                 ("Median revenue change", _medn(qt.get("sales"), None, _chg), f"{qt.get('sales_up', 0)} up, {qt.get('sales_down', 0)} down, of {sn}"),
                 ("Median net profit change", _medn(qt.get("profit"), None, _chg), f"{qt.get('profit_up', 0)} up, {qt.get('profit_down', 0)} down, of {pn}")]
        lw = 6.4 if len(bars) >= 2 else CW
        s.add("stats", (M, TOP, lw, 1.5), items=tiles)
        lines = [f"Each company against its own quarter a year before; a median of the {_n(len(qc), 'company', 'companies')} reporting {qt.get('quarter') or 'it'}"
                 + (f", {qt['fiscal']:,} of them on their latest fiscal quarter, ending within two months of it." if qt.get("fiscal") else ".")]
        if later:
            late = [x for x in later if x.get("filed_unread")]
            lines.append(f"{_n(len(later), 'company', 'companies')} still on an earlier quarter, left out of the median: {names5(later)}.")
            if late:
                lines.append(f"Newer results filed but not yet in the figures: {names5(late)}.")
        # deck162 (the owner, 10 Dec: the NBFC deck's chart led with a distillery at +349,585.7%): a change from a small base (above
        # SMALL_BASE_CHG either way, or a year-ago quarter under SMALL_BASE_SHARE of the median company's) is said with its base in the notes,
        # never ranked as one of the largest moves, as the appendix does for the full year; the moves shown are the largest either way
        apart, bars = small_base_split(bars)
        if apart:
            lines.append("Unusual changes, left out of the chart and kept in the median (above 100% either way, or from a small year-ago quarter): "
                         + "; ".join(small_base_words(x, cap) for x in apart[:5])
                         + (f" and {len(apart) - 5} more" if len(apart) > 5 else "") + ".")
        up_, dn_ = qt.get("sales_up", 0), qt.get("sales_down", 0)
        flat_ = max(0, sum(1 for x in qc if x.get("sales") is not None) - up_ - dn_)
        # deck163: the count at a glance, one dot a company, only where the notes still fit whole above it
        need_ = 0.75 + note_h(" ".join(lines), lw - 0.5) * 1.25
        if up_ + dn_ >= 3 and len(lines) == 1 and BOT - TOP - 1.75 - need_ - 0.15 >= 1.5:      # a page with more notes keeps them whole
            ch_ = min(2.3, BOT - TOP - 1.75 - need_ - 0.15)
            s.add("cards", (M, TOP + 1.75, lw, BOT - TOP - 1.75 - ch_ - 0.15), cols=1, fill=True, size=12, items=[{"title": "What the median is of", "lines": lines}])
            s.add("waffle", (M, BOT - ch_, lw, ch_), title="Revenue against a year before, one dot a company", how=HOW["quarter_dots"],
                  items=[("Up", up_, UP), ("Down", dn_, DOWN), ("Flat", flat_, LINE2)])
        else:
            s.add("cards", (M, TOP + 1.75, lw, BOT - TOP - 1.75), cols=1, fill=True, size=13, items=[{"title": "What the median is of", "lines": lines}])
        if len(bars) >= 2:
            srt = sorted(sorted(bars, key=lambda x: -abs(x["sales"]))[:14], key=lambda x: -x["sales"])
            s.add("hbars", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title="Revenue against the same quarter a year before" + (", the 14 largest moves either way" if len(bars) > 14 else ""),
                  cats=[x["name"] for x in srt], vals=[x["sales"] for x in srt], fmt="chg", colors=[UP if x["sales"] >= 0 else DOWN for x in srt],
                  how=HOW["quarter_bars"])
        slides.append(s)
    else:
        left_out.append(("none", "a latest quarter against a year before"))

    bal = sec.get("balance") or {}
    lend_ = is_lender_set(sec.get("leaders") or [])
    # only when it shows something (R19): a quarter or more of the companies borrowing above their equity, or two or more covering their interest
    # less than twice
    finding = bool(bal.get("with_debt_equity")) and bal.get("above_1", 0) * 4 >= bal["with_debt_equity"] or bal.get("cover_under_2", 0) >= 2
    if not lend_ and finding and (bal.get("debt_equity") or bal.get("interest_cover") or bal.get("cfo_to_profit")):
        de, ic, cf = bal.get("debt_equity"), bal.get("interest_cover"), bal.get("cfo_to_profit")
        def tile(label, st, f, n, more=""):          # a figure no company has is said in words, never "0 companies"
            return (label, _med(st, f), f"Range {_span(st, f)} · {_n(n, 'company', 'companies')}{more}" if st and n else "No company has the figures it needs")
        # deck181 (RC10, the live Chemicals deck p.21 with no headline: "19 of 93 cover their interest less than twice" dropped by the check, 19
        # on no tile): the counts the headline states are on their tiles
        tiles = [tile("Debt to equity, median", de, lambda x: _times(x, 2), bal.get("with_debt_equity") or 0,
                      f" · {bal.get('above_1', 0)} above 1x" if bal.get("with_debt_equity") else ""),
                 tile("Interest cover, median", ic, _times, (ic or {}).get("n") or 0, f" · {bal.get('cover_under_2', 0)} under 2x" if ic else ""),
                 tile("Cash from operations over net profit, median", cf, lambda x: _times(x, 2), bal.get("cfo_n") or 0)]
        tiles = [t_ for t_ in tiles if t_[1] != "–"] or tiles          # a figure no company has is no tile (R18)
        said = []
        if bal.get("with_debt_equity"):
            said.append(f"{bal.get('above_1', 0)} of {bal['with_debt_equity']} companies have borrowings above their equity.")
        if ic:
            said.append(f"{bal.get('cover_under_2', 0)} of {ic['n']} cover their interest less than twice.")
        s = Slide("Balance sheet and cash", " ".join(said) or "Borrowings, interest cover and cash from operations of the theme's companies", eyebrow=E())
        s.add("stats", (M, TOP, CW, 2.1), items=tiles)
        s.add("cards", (M, TOP + 2.4, CW, BOT - TOP - 2.4), cols=1, fill=True, size=14, items=[{"title": "How to read these", "lines": said + [
            "Debt to equity: borrowings over shareholders' equity (not for lenders).",
            "Interest cover: profit before interest and tax over interest. A company with no interest cost has no interest cover.",
            "Cash from operations over profit: the latest year's cash from operations as a multiple of its net profit."]}])
        slides.append(s)

    pr = sec.get("price") or {}
    prices = v.get("prices") or {}
    # d1 (the outside review of the live R41 decks: "Stage 2 / Supertrend" unexplained): each row says what it measures in plain words
    breadth = [(lbl, pr.get(k) or {}) for k, lbl in (("stage2", "Above a rising 150-day average"), ("supertrend_up", "Above their trend-following stop line"),
                                                       ("near_high", "Within 5% of the 52-week high"), ("near_low", "Within 10% of the 52-week low"))]
    if prices.get("above200"):
        breadth.append(("Above the 200-day average", prices["above200"]))
    breadth = [(lbl, x) for lbl, x in breadth if x.get("n")]
    ret = prices.get("returns") or {}
    # only when it shows something (R19): the theme 5 points or more above or below its index over a year, or 70% or more (30% or less) of its
    # companies in Stage 2
    y1 = ret.get("1Y") or {}
    st_ = pr.get("stage2") or {}
    finding = (y1.get("theme") is not None and y1.get("bench") is not None and abs(y1["theme"] - y1["bench"]) >= 5) or \
        (bool(st_.get("n")) and st_.get("n", 0) >= 4 and (st_.get("share") or 0) >= 70 or (st_.get("n") or 0) >= 4 and (st_.get("share") if st_.get("share") is not None else 50) <= 30)
    if finding and (breadth or ret):
        st2 = pr.get("stage2") or {}
        nh = pr.get("near_high") or {}
        msg = (f"{st2.get('count', 0)} of {st2.get('n', 0)} companies trade above a rising 150-day average; {nh.get('count', 0)} {'is' if nh.get('count', 0) == 1 else 'are'} within 5% of their 52-week high"
               if st2.get("n") else "Price change and breadth inside the theme")
        s = Slide("Price", msg, eyebrow=E())
        if ret:
            bench = prices.get("benchmark") or "Index"
            rows = [[lbl, _chg(((prices.get("median") or {}).get(k) or {}).get("median")), _chg((ret.get(k) or {}).get("theme")), _chg((ret.get(k) or {}).get("bench")),
                     str(((prices.get("median") or {}).get(k) or {}).get("n", "–"))] for k, lbl in (("1M", "1 month"), ("3M", "3 months"), ("1Y", "1 year"), ("3Y", "3 years"))]
            # deck101 (every live R99 deck: "3 years  –  –  +35.7%  –", the theme's companies with no three years of closes): a period the
            # theme has no figure for is no row; the index's figure alone compares nothing
            rows = [r for r in rows if not (r[1] == "–" and r[2] == "–")] or rows
            lw = 6.6
            # LIVE6-002: calendar periods to one last close, said in the table's head
            over = f"Over, to {_day(prices['returns_to'])}" if prices.get("returns_to") else "Over"
            s.add("table", (M, TOP, lw, 2.3), head=[over, "Median company", "Average company", bench, "Companies"], rows=rows, widths=[1.2, 1.4, 1.6, 1.3, 1.1])
            if breadth:
                s.add("table", (M, TOP + 2.55, lw, BOT - TOP - 2.55), head=["Companies that are", "Count", "Share"],
                      rows=[[lbl, f"{x['count']} of {x['n']}", f"{x['share']}%" if x.get("share") is not None else "–"] for lbl, x in breadth], widths=[3.6, 1.3, 1.0])
            line = prices.get("line")
            if line and len([x for x in line.get("theme") or [] if x is not None]) < MIN_POINTS:
                line = None             # (LIVE6-008: no "weekly" line through fewer points; tidy_tables would drop it)
            if not line and breadth:
                # deck163b (the owner: "graph explains everything better"): with no weekly line to draw, the breadth rows drawn beside
                s.add("hbars", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title="Share of the theme's companies", cats=[lbl for lbl, _ in breadth],
                      vals=[x.get("share") or 0 for _, x in breadth], fmt="pct0", how=HOW["price_bars"])
            elif not line and len([r for r in rows if r[1] != "–" and r[3] != "–"]) >= 2:
                got_ = [r for r in rows if r[1] != "–" and r[3] != "–"]
                pk_ = {"1 month": "1M", "3 months": "3M", "1 year": "1Y", "3 years": "3Y"}
                s.add("columns", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title=f"Price change: the median company against {bench}",
                      cats=[r[0] for r in got_], fmt="chg", how=HOW["price_cols"],
                      series=[("Median company", [((prices.get("median") or {}).get(pk_[r[0]]) or {}).get("median") for r in got_], BLUE),
                              (bench, [(ret.get(pk_[r[0]]) or {}).get("bench") for r in got_], LINE2)])
            if line:
                s.add("lines", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP), title=f"The theme against {bench}, weekly, rebased to 100",
                      cats=[_day(w)[3:] for w in line["weeks"]], fmt="num1",        # "Nov 2026": the axis says the year (LIVE6-002)
                      series=[("Theme", line["theme"], BLUE), (bench, line["bench"], MUTED), ("Relative strength", line["rs"], ORANGE, True)], how=HOW["price_lines"])
        else:
            lw = 6.6
            s.add("table", (M, TOP, lw, BOT - TOP - 0.5), head=["Companies that are", "Count", "Share"],
                  rows=[[lbl, f"{x['count']} of {x['n']}", f"{x['share']}%" if x.get("share") is not None else "–"] for lbl, x in breadth], widths=[3.6, 1.3, 1.0])
            s.add("hbars", (M + lw + 0.4, TOP, CW - lw - 0.4, BOT - TOP - 0.5), title="Share of the theme's companies", cats=[lbl for lbl, _ in breadth],
                  vals=[x.get("share") or 0 for _, x in breadth], fmt="pct0", how=HOW["price_bars"])
            s.add("text", (M, BOT - 0.36, CW, 0.36), paras=["Price changes against the index, from daily closes, are on the theme's page."],
                  size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    # ownership, events and management report cards are per-company lists: on the theme's page, and their dated facts in "Dated company updates" (R19; m2: its name)


# serve170 (the owner, 13 Dec: "a known-issues notice whenever the version served has any P0"): a theme engine version served with a P0
# finding says so on its cover, "Under review: N known issues, listed on the last page", and lists them on a last page, "Known issues": each
# in plain words with where it is (theme_engine/known_issues.py writes the items; the view carries them as "known_issues"). A deck whose view
# has none (every v1 deck, every passing engine version) is as it was.
ISSUES_TITLE = "Known issues"
ISSUES_ROWS = 9


def _pages_said(pages: list[int]) -> str:
    ps = [str(p) for p in sorted(set(pages))]
    if len(ps) == 1:
        return f"page {ps[0]}"
    if len(ps) > 4:
        return f"pages {', '.join(ps[:4])} and {len(ps) - 4} more"
    return f"pages {', '.join(ps[:-1])} and {ps[-1]}"


def issue_rows(slides: list, ki: dict) -> list[list[str]]:
    """The last page's rows, [what, where]: where an item names a company or a part, the pages of this file that print it are said too."""
    texts = [" ".join(slide_texts(sl)) for sl in slides]
    rows = []
    for it in ki.get("items") or []:
        where = str(it.get("where") or "Throughout")
        if not it.get("pages") and it.get("find"):
            found = [i + 1 for i, t in enumerate(texts) if any(str(nm) and str(nm) in t for nm in it["find"])]
            if found:
                where = f"{where}: {_pages_said(found)}"
        rows.append([str(it.get("what") or ""), where])
    if ki.get("more"):
        rows.append([f"{_n(int(ki['more']), 'further point')} of the kinds above, being reviewed too.", "Throughout"])
    return rows


def with_known_issues(slides: list, ki: dict | None, eyebrow: str = "") -> list:
    """The slides with the cover's line and the "Known issues" page(s) at the end, when `ki` lists any; else the slides as they are."""
    if not ki or not ki.get("items") or not slides:
        return slides
    count = int(ki.get("count") or len(ki["items"]))
    line = f"Under review: {_n(count, 'known issue')}, listed on the last page"
    slides[0].add("text", (W_IN - M - 7.4, 0.66, 7.4, 0.36), paras=[line], size=12, floor=BODY_MIN, color=ON_DARK, align="right")
    rows = issue_rows(slides, ki)
    head = ["What is being reviewed", "Where"]
    widths = [8.2, 3.9]
    box_h = BOT - TOP - 0.62
    pages = table_pages(head, rows, widths, CW, box_h, most=ISSUES_ROWS)
    intro = str(ki.get("intro") or "")
    for k, chunk in enumerate(pages):
        title = ISSUES_TITLE + (f" ({k + 1} of {len(pages)})" if len(pages) > 1 else "")
        sl = Slide(title, f"{_n(count, 'point')} in this version our checks flagged, in plain words, with where each is", eyebrow=eyebrow or "Known issues")
        if intro:
            sl.add("text", (M, TOP, CW, 0.5), paras=[intro], size=12, floor=BODY_MIN, color=INK2)
        sl.add("table", (M, TOP + 0.62, CW, box_h), head=head, rows=chunk, widths=widths, numeric=[False, False])
        slides.append(sl)
    return slides


def build_theme(v: dict, pdf: bool = False, marked: bool = False) -> bytes:
    """A theme's deck, PowerPoint or (`pdf`) the same slides as a PDF."""
    return build_theme_gated(v, pdf, marked)[0]


def build_theme_gated(v: dict, pdf: bool = False, marked: bool = False) -> tuple[bytes, dict]:
    """A theme's deck and its publication gate's result (R27: stored with the deck, shown in Admin -> Library). `marked`: a Free plan's
    deck (price102), every page marked MADE_WITH with the theme's public link."""
    with _one_deck():
        slides, footer = theme_plan(v)
        slides = with_known_issues(slides, v.get("known_issues"), f"{v.get('sector') or 'Theme'} · Known issues")
        line = f"{MADE_WITH} · {theme_address(v.get('region'), v.get('sector') or 'Theme')}" if marked else None
        seen: list = []
        body = _render(slides, footer, f"{v.get('sector') or 'Theme'}: theme deep dive", pdf=pdf, mark_line=line, seen=seen)
        return body, printed_ellipsis(getattr(slides[0], "gate", None) or {}, seen)
