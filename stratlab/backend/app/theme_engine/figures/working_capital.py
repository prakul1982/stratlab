"""B: working-capital days and fixed assets (plan 3.4, lens185: not stored until release 3 keeps Screener's Ratios table). Each is a
FigureValue in state "unavailable" until then; a page that keeps a "ratios" block (release 3) is read from it."""
from __future__ import annotations

from ..contracts import FigureValue, Period, SourceRef

KEYS = (("inventory_days", "days"), ("receivable_days", "days"), ("payable_days", "days"), ("ccc", "days"), ("fixed_assets", "amt"))


def working_capital(facts: dict | None, src: SourceRef, unit: str = "") -> dict[str, FigureValue]:
    ratios = (facts or {}).get("ratios") if isinstance((facts or {}).get("ratios"), dict) else {}
    out = {}
    for k, u in KEYS:
        v = ratios.get(k)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        out[k] = FigureValue(key=k, value=float(v) if ok else None, unit="days" if u == "days" else unit, state="ok" if ok else "unavailable",
                             period=Period(label=str(ratios.get("year") or "")), source=src,
                             flags=[] if ok else ["not stored until the Ratios table is kept (release 3)"])
    return out
