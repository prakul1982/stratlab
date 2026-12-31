"""B: family bounds (F3, F4, F7). A figure outside its family's plausible range is not meaningful (n.m.), decided here on the model, never by
a renderer; a figure inside the range but unusual is flagged for review (F4, P1). Bounds are data: FAMILY_BOUNDS overrides DEFAULT_BOUNDS by
lens family."""
from __future__ import annotations

from ...deepdive import TINY_BASE
from ..contracts import FigureValue

# key: (low, high): outside -> state "not_meaningful". None for an open end.
DEFAULT_BOUNDS = {
    "ebitda": (-100.0, 100.0), "net": (-100.0, 100.0), "roce": (-200.0, 200.0), "roe": (-200.0, 200.0),
    "pe": (0.0, 1000.0), "pb": (0.0, 200.0), "ev_ebitda": (0.0, 500.0), "debt_equity": (0.0, 50.0), "debt_ebitda": (-50.0, 100.0),
    "cfo_to_profit": (-50.0, 50.0), "interest_cover": (-1000.0, 1000.0),
    "nii_assets": (-50.0, 50.0), "roa": (-50.0, 50.0), "gnpa": (0.0, 100.0), "nnpa": (0.0, 100.0),
    "sales_1y": (-100.0, 1000.0), "sales_3y": (-100.0, 1000.0), "sales_5y": (-100.0, 1000.0),
    "cap": (0.0, None), "revenue": (0.0, None),
}
FAMILY_BOUNDS: dict[str, dict] = {
    "banks": {"roe": (-100.0, 60.0), "pb": (0.0, 20.0)},
    "nbfc": {"roe": (-100.0, 60.0), "pb": (0.0, 30.0)},
    "insurance": {"roe": (-100.0, 80.0)},
}
# F4 (P1): unusual but possible; flagged, kept
UNUSUAL = {"roce": 100.0, "roe": 100.0}
# ov r36 (B2Gold: sales "+289.8%" a year over five years, 900 times a first year of $3 m): the yearly rate from which a growth says more of its first year than
# of the business (deepdive.tiny_base, read from the rate alone). A company deck prints it n.m. (its own and its peers'); a theme's median, which no one
# size moves, still counts it (left out, the fastest growers would pull it down) and its row says so
GROWTH = {f"sales_{n}y": max(100.0, (TINY_BASE ** (1 / n) - 1) * 100) for n in (3, 5)}
MULTIPLES = ("pe", "pb", "ev_ebitda")
MARGIN_JUMP = 15.0                      # points a margin moved in a year that is flagged (F4)
SHOWN = ("ok", "not_meaningful")        # the states of an EBITDA margin a row prints as its figure (a held one is not printed: "–")


def bounds_for(family: str) -> dict:
    return {**DEFAULT_BOUNDS, **FAMILY_BOUNDS.get(family or "", {})}


def from_a_tiny_base(key: str, value: float | None) -> bool:
    """Whether a sales growth (sales_3y, sales_5y, a year) starts from next to nothing."""
    return key in GROWTH and value is not None and value >= GROWTH[key]


def outside(key: str, value: float | None, family: str = "") -> bool:
    b = bounds_for(family).get(key)
    if b is None or value is None:
        return False
    lo, hi = b
    if key in MULTIPLES and value <= 0:        # ov r1 ("SciSparc P/B 0.0x" as the cheapest circle): a price is never nil times anything
        return True
    return (lo is not None and value < lo) or (hi is not None and value > hi)


def _flag(fv: FigureValue, text: str) -> None:
    if text not in fv.flags:                    # applying the bounds twice flags a figure once
        fv.flags.append(text)


def _year_before(label: str, before: str) -> bool:
    """Whether period `before` is the fiscal year just before `label` ("Mar 2025" before "Mar 2026"): same month, one year earlier."""
    a, b = str(label or "").split(), str(before or "").split()
    return len(a) == 2 and len(b) == 2 and a[0] == b[0] and a[1].isdigit() and b[1].isdigit() and int(a[1]) - int(b[1]) == 1


def _jump(fv: FigureValue, hist: list[FigureValue] | None, family: str) -> float | None:
    """f4: how many points a margin moved from the year before to its own year (F4's year-on-year jump), or None when the history does not
    give that move: the figure's own year is not the last year its history holds, the year before it is not stored, or either year's margin
    is outside its family bounds (a margin beyond them is not meaningful, F3/v1's n.m., so a move to or from it is no margin's move)."""
    by = {h.period.label: h.value for h in hist or [] if h.value is not None}
    own = fv.period.label if fv.period else ""
    if own not in by:
        return None
    prev = [lab for lab in by if _year_before(own, lab)]
    if not prev:
        return None
    a, b = by[prev[0]], by[own]
    if outside(fv.key, a, family) or outside(fv.key, b, family):
        return None
    return b - a


def apply(figs: dict[str, FigureValue], family: str = "", history: dict | None = None) -> dict[str, FigureValue]:
    """The figures with F3 applied (an "ok" value outside its family bounds becomes "not_meaningful") and F4's flags added. Returns new
    FigureValues; the input is unchanged.

    F4 flags a figure the theme counts ("ok") that is unusual but possible: a ROCE or ROE beyond ±100%, a net margin above the EBITDA margin
    beside it, a margin that moved more than MARGIN_JUMP points from the year before. f4 (lanes20, the golden switch-over verdicts: 196 "net
    above EBITDA" and 1,040 "moved N points" flags, most on figures the figures stage had already treated): a figure that is not "ok" is
    already marked on its row and out of every median and total with its own note (n.m. beyond its bounds, a gain outside the business,
    not reconciled, invalid, held), as v1 marks it (deck.py: n.m.; theme_data.in_median), so F4 does not flag it again; the EBITDA
    margin a net margin is set against is the one its row shows (SHOWN: counted, or printed n.m.; never one held as not reconciled or
    invalid), as v1's one_off compares the row's margins; and a move is measured between the
    figure's own year and the year before it, both inside their bounds (_jump), never between two earlier years the history happens to keep."""
    out = {}
    for k, fv in figs.items():
        fv = fv.model_copy(deep=True)
        nil = fv.state == "check" and k in MULTIPLES and fv.value is not None and fv.value <= 0        # ov r1 (NextTrip's "P/B 0.0x" on its cover): held, and still no multiple
        if nil or (fv.state == "ok" and outside(k, fv.value, family)):
            fv.state = "not_meaningful"
            _flag(fv, f"outside the {family or 'default'} bounds {bounds_for(family)[k]}")
        out[k] = fv
    found = anomalies(out, family, history)
    for k, items in found.items():
        for flag, _note in items:
            _flag(out[k], flag)
    # f4 round 2: every figure's mark and note decided here, once (figures/marks): "unusual" with F4's notes on a counted figure with an anomaly,
    # else the mark of its state (a covered gain, not reconciled, under check)
    from . import marks
    for k, fv in out.items():
        marks.with_mark(fv, [n for _f, n in found.get(k, [])])
    return out


LABEL = {"ebitda": "EBITDA margin", "net": "net margin", "roce": "ROCE", "roe": "ROE"}


def anomalies(figs: dict[str, FigureValue], family: str = "", history: dict | None = None) -> dict[str, list[tuple[str, str]]]:
    """F4's anomalies among the figures the theme counts ("ok"), each as (its F4 flag, the short note said of it): a ROCE or ROE
    beyond ±100%, a growth from a tiny first year, a net margin above the EBITDA margin its row shows, a margin that moved more than MARGIN_JUMP points from the year before
    (_jump). gates/figures.f4 reads the same anomalies and fires when one reaches print without its mark and note."""
    out: dict[str, list[tuple[str, str]]] = {}
    for k, fv in figs.items():
        if fv.state == "ok" and k in UNUSUAL and fv.value is not None and abs(fv.value) > UNUSUAL[k]:
            out.setdefault(k, []).append((f"F4: {k} beyond ±{UNUSUAL[k]:g}%", f"{LABEL[k]} beyond ±{UNUSUAL[k]:g}%"))
        if fv.state == "ok" and from_a_tiny_base(k, fv.value):
            out.setdefault(k, []).append((f"F4: {k} from a tiny base", "grown from a tiny first year"))
    e, n = figs.get("ebitda"), figs.get("net")
    if e and n and e.state in SHOWN and n.state == "ok" and e.value is not None and n.value is not None and n.value > e.value:
        verified = "verified against its own filed figures" in n.flags
        out.setdefault("net", []).append(("F4: net above EBITDA", "above the EBITDA margin" + (", covered by its filed lines" if verified else "")))
    for k in ("ebitda", "net"):
        fv = figs.get(k)
        if fv is None or fv.state != "ok" or fv.value is None:
            continue
        mv = _jump(fv, (history or {}).get(k), family)
        if mv is not None and abs(mv) > MARGIN_JUMP:
            out.setdefault(k, []).append((f"F4: {k} moved {mv:+.1f} points in a year", f"moved {mv:+.1f} pts on the year".replace("-", "−")))
    return out
