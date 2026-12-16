"""B: the marks a figure prints with, one table every document reads (f4 round 2, the coordinator's decision: v2's marks mean what v1's do).

- ‡ "gain": a net margin, or the return on equity worked out on it, lifted by a gain outside the business that the company's own filed lines
  cover (v1 deck.GAIN); verified, out of its median and range. Beyond ±100% of revenue it prints n.m.‡, as v1 (deck181).
- † "unreconciled": a figure the company's own filed lines do not give (v1 deck.ONE_OFF, R44: not reconciled); out of every median.
- § "check": under another check (an invalid calculation, distress, a price or market value the company page does not agree with, an
  operating measure outside its range, a held revenue); out of every median. v1 prints none of these with a mark of its own (it shows "–"
  and lists them on its data-confidence page); § is used by no v1 page.
- ◊ "unusual": F4's anomaly on a figure the theme counts (a return beyond ±100%, a net margin above the EBITDA margin, a margin that moved
  more than MARGIN_JUMP points on the year): kept in the figures, marked, its note saying which.
- n.m., n.a., n.c. and "–" are states printed in place of the value (docs/fmt.STATE_TEXT).

`mark_of` and `note_of` decide a figure's mark and note from its state and flags; figures/bounds.apply stores them on the figure, so
every surface prints what was decided once. The meanings carry no digits: they print as legend text, where a number would need a model id
(C1)."""
from __future__ import annotations

from ..contracts import FigureValue

MARKS: dict[str, tuple[str, str]] = {
    "gain": ("‡", "lifted by a gain outside the business that the company's own filed lines cover (other income, an exceptional gain, a "
                  "tax credit or a share of associates); verified, and left out of its median and range"),
    "unreconciled": ("†", "not reconciled: the company's own filed lines do not give it; left out of every median"),
    "check": ("§", "under check for another reason (an invalid calculation, distress, a price or market value its company page does not "
                   "agree with, a measure outside its range); left out of every median"),
    "unusual": ("◊", "unusual for its kind and kept in the figures: a return beyond plus or minus one hundred per cent, a net margin above "
                     "the EBITDA margin, or a margin that moved more than fifteen points on the year; its note says which"),
}
STATES: list[tuple[str, str]] = [
    ("n.m.", "not meaningful: outside its business family's bounds (a margin beyond plus or minus one hundred per cent of revenue), so "
             "left out of medians"),
    ("n.a.", "not applicable: a lender files no EBITDA margin; a loss has no P/E"),
    ("n.c.", "not comparable: filed on another basis than its part's"),
    ("–", "not stored: the figure is missing, never a zero"),
    ("few", "fewer than three companies have the figure: too few to compare, so no median is printed; each company's own figure is in "
            "its row"),
]
NOTE_MAX = 16                 # words of a check's own reason in its note (whole words, never an ellipsis)


def glyph(code: str) -> str:
    return MARKS[code][0] if code in MARKS else ""


def meaning(code: str) -> str:
    return MARKS[code][1] if code in MARKS else ""


def _gain(fv: FigureValue) -> bool:
    from .rows import GAIN_NOTE, GAIN_ROE_NOTE
    return GAIN_NOTE in fv.flags or GAIN_ROE_NOTE in fv.flags


def mark_of(fv: FigureValue | None) -> str:
    """The figure's mark code: the one stored on it, else decided from its state and flags ("" for none)."""
    if fv is None:
        return ""
    if fv.mark:
        return fv.mark
    if fv.state in ("one_off", "not_meaningful") and _gain(fv):
        return "gain"
    if fv.state == "one_off":
        return "unreconciled"                # a row kept before R44 carries only its † (theme_data.in_median)
    if fv.state == "check":
        return "unreconciled" if (fv.flags[:1] == ["not_reconciled"]) else "check"
    return ""


def _words(text: str, n: int = NOTE_MAX) -> str:
    """A reason in at most n whole words, up to its first clause's end (no ellipsis)."""
    t = str(text or "").split(";")[0].strip().rstrip(".,:")
    ws = t.split()
    return " ".join(ws[:n]).rstrip(".,:;(") if ws else ""


def note_of(fv: FigureValue | None) -> str:
    """The figure's short note: the one stored on it, else what its mark says of it."""
    if fv is None:
        return ""
    if fv.note:
        return fv.note
    code = mark_of(fv)
    if code == "gain":
        if fv.key == "roe":
            return "worked out on a net profit a gain outside the business lifts"
        return ("beyond ±100% of revenue; " if fv.state == "not_meaningful" else "") + "a gain outside the business, covered by its filed lines"
    if code == "unreconciled":
        return "not reconciled with its filed lines"
    if code == "check":
        why = next((f for f in fv.flags if f and f not in ("invalid", "not_reconciled", "verified against its own filed figures")), "")
        head = "invalid" if fv.flags[:1] == ["invalid"] else "under check"
        return head + (f": {_words(why)}" if _words(why) else "")
    return ""


def with_mark(fv: FigureValue, unusual: list[str] | None = None) -> FigureValue:
    """The figure with its mark and note stored (in place): ◊ and F4's notes on an "ok" figure with an anomaly, else its state's mark."""
    if fv.state == "ok" and unusual:
        fv.mark, fv.note = "unusual", "; ".join(unusual)
        return fv
    fv.mark = mark_of(fv.model_copy(update={"mark": ""}))
    fv.note = note_of(fv.model_copy(update={"note": ""})) if fv.mark else ""
    return fv


def legend_text(codes) -> str:
    """The meanings of the marks `codes`, as one line ("‡ lifted by ...; ◊ unusual ...")."""
    return "; ".join(f"{glyph(c)} {meaning(c)}" for c in MARKS if c in set(codes))
