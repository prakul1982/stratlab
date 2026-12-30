"""B: the kept quarters passed through (lens185: the stored page facts hold the last 8 quarters, never passed to the dive), each labelled from
its period end (F8; RC7: quarters were labelled by their filing date). A label that names no month and year is kept with state "check" and no
period end, so nothing builds a series on it."""
from __future__ import annotations

from datetime import date

from ... import old_quarters
from ..contracts import Quarter
from .rows import period_end

KEEP = 8


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def quarters_of(facts: dict | None, rate: float | None = 1.0) -> list[Quarter]:
    """The page's quarters, oldest first, the last KEEP, money in the theme's currency (`rate`; None: no rate, money left out)."""
    out = []
    for q in (old_quarters.facts(facts) or {}).get("quarters") or []:
        if not isinstance(q, dict):
            continue
        end = period_end(q.get("quarter"))
        money = (lambda v: None if v is None or rate is None else v * rate)          # noqa: E731
        label = date.fromisoformat(end).strftime("%b %Y") if end else str(q.get("quarter") or "")
        out.append(Quarter(period_end=end, label=label, sales=money(_n(q.get("sales"))), profit=money(_n(q.get("profit"))),
                           sales_yoy=_n(q.get("sales_yoy")), state="ok" if end else "check"))
    out.sort(key=lambda q: q.period_end or "")
    return out[-KEEP:]
