"""B: family bounds (F3, F4, F7). A figure outside its family's plausible range is not meaningful (n.m.), decided here on the model, never by
a renderer; a figure inside the range but unusual is flagged for review (F4, P1). Bounds are data: FAMILY_BOUNDS overrides DEFAULT_BOUNDS by
lens family."""
from __future__ import annotations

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
MARGIN_JUMP = 15.0                      # points a margin moved in a year that is flagged (F4)


def bounds_for(family: str) -> dict:
    return {**DEFAULT_BOUNDS, **FAMILY_BOUNDS.get(family or "", {})}


def outside(key: str, value: float | None, family: str = "") -> bool:
    b = bounds_for(family).get(key)
    if b is None or value is None:
        return False
    lo, hi = b
    return (lo is not None and value < lo) or (hi is not None and value > hi)


def apply(figs: dict[str, FigureValue], family: str = "", history: dict | None = None) -> dict[str, FigureValue]:
    """The figures with F3 applied (an "ok" value outside its family bounds becomes "not_meaningful") and F4's flags added. Returns new
    FigureValues; the input is unchanged."""
    out = {}
    for k, fv in figs.items():
        fv = fv.model_copy(deep=True)
        if fv.state == "ok" and outside(k, fv.value, family):
            fv.state = "not_meaningful"
            fv.flags.append(f"outside the {family or 'default'} bounds {bounds_for(family)[k]}")
        if fv.state == "ok" and k in UNUSUAL and fv.value is not None and abs(fv.value) > UNUSUAL[k]:
            fv.flags.append(f"F4: {k} above {UNUSUAL[k]:g}%")
        out[k] = fv
    e, n = out.get("ebitda"), out.get("net")
    if e and n and e.value is not None and n.value is not None and n.value > e.value and "F4: net above EBITDA" not in n.flags:
        n.flags.append("F4: net above EBITDA")
    for k in ("ebitda", "net"):
        hs = [h for h in (history or {}).get(k) or [] if h.value is not None]
        if len(hs) >= 2 and abs(hs[-1].value - hs[-2].value) > MARGIN_JUMP and k in out:
            out[k].flags.append(f"F4: {k} moved {hs[-1].value - hs[-2].value:+.1f} points in a year")
    return out
