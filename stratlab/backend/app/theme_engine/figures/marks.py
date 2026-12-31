"""B: the figures our checks flag, one table every document reads (f4 round 2). Release 230 (the owner, 25 Dec 2026, of "\u2013\u00a7": "this bs symbol
dont put it anywhere"; and of \u2020 on 11 Dec: "what is this weird symbol"): no symbol is printed beside a figure any more, on the page, in the slides or in
the workbook. A flagged figure is said in words: its company, the figure and why, in the "Figures to read with care" table of the section that prints it.

- "gain": a net margin, or the return on equity worked out on it, lifted by a gain outside the business that the company's own filed lines
  cover; verified, out of its median and range. Beyond \u00b1100% of revenue it prints n.m.
- "unreconciled": a figure the company's own filed lines do not give (R44); out of every median.
- "check": under another check (an invalid calculation, distress, a price or market value the company page does not agree with, an
  operating measure outside its range, a held revenue); out of every median.
- "unusual": F4's anomaly on a figure the theme counts (a return beyond \u00b1100%, a net margin above the EBITDA margin, a margin that moved
  more than MARGIN_JUMP points on the year): kept in the figures, its note saying which.
- n.m., n.a., n.c. and "\u2013" are states printed in place of the value (docs/fmt.STATE_TEXT).

`mark_of` and `note_of` decide a figure's flag and note from its state and flags; figures/bounds.apply stores them on the figure, so
every surface says what was decided once. The meanings carry no digits: they print as legend text, where a number would need a model id
(C1)."""
from __future__ import annotations

import re

from ..contracts import FigureValue

SYMBOLS = "\u00a7\u25ca\u2021\u2020"          # what was printed beside a figure until Release 230; the gate F4 finds one that comes back
MARKS: dict[str, tuple[str, str]] = {
    "gain": ("Lifted by a gain", "raised by a gain outside the business that the company's own filed lines cover (other income, an exceptional gain, a "
                  "tax credit or a share of associates); verified, and left out of its median and range"),
    "unreconciled": ("Not reconciled", "the company's own filed lines do not give it; left out of every median"),
    "check": ("Under check", "held for a check (an invalid calculation, distress, a price or market value its company page does not "
                   "agree with, a measure outside its range); left out of every median"),
    "unusual": ("Unusual", "kept in the figures: a return beyond plus or minus one hundred per cent, growth from a tiny first year, "
                     "a net margin above the EBITDA margin, or a margin that moved more than fifteen points on the year; the row says which"),
}
STATES: list[tuple[str, str]] = [
    ("n.m.", "not meaningful: outside its business family's bounds (a margin beyond plus or minus one hundred per cent of revenue), so "
             "left out of medians"),
    ("n.a.", "not applicable: a lender files no EBITDA margin; a company with no profit has no P/E"),
    ("n.c.", "not comparable: filed on another basis than its part's"),
    ("–", "not stored: the figure is missing, never a zero"),
    ("few", "fewer than three companies have the figure, or a few that are a small part of their group (for growth together, less than "
            "seventy per cent of its revenue): too few to compare, so no median is printed; each company's own figure is in its row"),
]
NOTE_MAX = 16                 # words of a check's own reason in its note (whole words, never an ellipsis)


def name(code: str) -> str:
    """The flag's name in words ("Not reconciled")."""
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
    """A reason in at most n whole words, up to its first clause's end (no ellipsis). One longer ends where its last whole clause does
    (ov r1, Resolution Minerals: "net profit or loss 10 times its revenue or more: net profit −53 AUD million on")."""
    t = str(text or "").split(";")[0].strip().rstrip(".,:")
    ws = t.split()
    if len(ws) > n and (ends := [i for i, w in enumerate(ws[:n]) if w[-1] in ":,"]):
        return " ".join(ws[:ends[-1] + 1]).rstrip(".,:;(")
    return " ".join(ws[:n]).rstrip(".,:;(") if ws else ""


_GUESS = re.compile(r"\s*\((?:the two out of scale: )?a unit gap(?: between years)?\)")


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
        # ov r1 (Atomera, a small company's loss: "invalid: net profit 10 times its revenue or more (the two out of scale: a unit gap)"): what was found, in
        # words that are true of a loss too; that it may be a unit slip is the check's guess
        why = _GUESS.sub("", why)
        why = re.sub(r"^net profit (?=\d+ times its revenue)", "net profit or loss ", why)
        head = "invalid" if fv.flags[:1] == ["invalid"] else "under check"
        return head + (f": {_words(why)}" if _words(why) else "")
    return ""


def with_mark(fv: FigureValue, unusual: list[str] | None = None) -> FigureValue:
    """The figure with its mark and note stored (in place): "unusual" and F4's notes on an "ok" figure with an anomaly, else its state's mark."""
    if fv.state == "ok" and unusual:
        fv.mark, fv.note = "unusual", "; ".join(unusual)
        return fv
    fv.mark = mark_of(fv.model_copy(update={"mark": ""}))
    fv.note = note_of(fv.model_copy(update={"note": ""})) if fv.mark else ""
    return fv


def legend_text(codes) -> str:
    """The meanings of the flags `codes`, as one line ("Not reconciled: the company's ...; Unusual: ...")."""
    return "; ".join(f"{name(c)}: {meaning(c)}" for c in MARKS if c in set(codes))
