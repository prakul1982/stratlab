"""A company's old quarters, held in one place (ov252). A company based abroad files its year in full and its quarters, if at all, as papers no figure can
be read from, so the newest quarter the SEC's facts hold can be from years ago: Agnico Eagle's page, deck and theme said "Sales in the Jun 2014 quarter
were $438 m, +30.1% on a year before" beside its year to Dec 2025 (53 of 1,146 US companies of our themes, Dec 2026).

The rule, for a page, a deck, a theme and a list, India and US: quarters whose newest ended more than BEHIND months before the newest filed year did are
not "the latest quarter" of anything, and are left out with everything worked out on them. (A filer whose last quarter is the third of the year just
filed keeps them: its fourth is in the yearly report alone.)

A half-year kept in the same table is told from a quarter on the way (half_years, ov r32): every read of a page's quarters passes here."""
from __future__ import annotations

import re

BEHIND = 4
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
ON_THEM = ("quarters", "q", "latest_yoy")                 # of a page's stored facts


def _at(label) -> int | None:
    """The month a label such as "Jun 2014" ends in, counted from year 0; None when it names none."""
    m = re.match(r"\s*([A-Za-z]{3})[a-z]*\s+(\d{4})\b", str(label or ""))
    n = _MONTHS.get(m[1].lower()) if m else None
    return int(m[2]) * 12 + n if n else None


def behind(quarters: list, years: list) -> bool:
    """Whether the newest of the quarters' labels ended more than BEHIND months before the newest of the years'."""
    q, y = max((x for x in map(_at, quarters) if x), default=None), max((x for x in map(_at, years) if x), default=None)
    return q is not None and y is not None and y - q > BEHIND


def tables(p: dict | None) -> dict | None:
    """A company in the deep dive's shape (sec.build, screener.parse), its old quarters' table empty; `p` itself when they are not old."""
    from . import half_years
    q = (p or {}).get("quarters")
    if not isinstance(q, dict) or not behind(q.get("cols") or [], [c for c in ((p.get("pl") or {}).get("cols") or []) if str(c).strip().upper() != "TTM"]):
        return half_years.tables(p)
    return {**p, "quarters": {**q, "cols": [], "rows": {k: [] for k in q.get("rows") or {}}}, **({"eps_quarters": []} if "eps_quarters" in p else {})}


def facts(f: dict | None) -> dict | None:
    """A page's stored facts without quarters older than its newest year; `f` itself when they are not."""
    from . import half_years
    if not isinstance(f, dict):
        return f
    of = [str((f.get(k) or {}).get("of") or "").split(" vs ")[0] for k in ("q", "latest_yoy") if isinstance(f.get(k), dict) and (f[k].get("basis") or "quarter") == "quarter"]
    named = [x.get("quarter") for x in f.get("quarters") or [] if isinstance(x, dict)]
    if not behind([*named, *of], [y.get("year") for y in f.get("years") or [] if isinstance(y, dict)]):
        return half_years.facts(f)
    return {k: [] if k == "quarters" else None if k in ON_THEM else v for k, v in f.items()}
