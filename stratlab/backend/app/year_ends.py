"""Release 263: how far apart two columns of a yearly table are. A company that moves its year end has a column 15 months after the one before it (Oshkosh: Sep 2021, then
Dec 2022) or 23 (Greif: Oct 2024, Sep 2026), and a growth rate over one, three or five years is over whole years or it is none. A 52/53-week year may end a month to either side."""
from __future__ import annotations

from datetime import datetime

OFF = 1                        # months either side of whole years


def month(label) -> int | None:
    """A yearly column ("Sep 2021") as a count of months, None for one that isn't a month."""
    try:
        d = datetime.strptime(" ".join(str(label or "").split()[:2]), "%b %Y")
    except ValueError:
        return None
    return d.year * 12 + d.month


def whole_years(older, newer) -> int | None:
    """The years between two columns, None where they aren't a whole number of them (or a column isn't a month)."""
    a, b = month(older), month(newer)
    if a is None or b is None:
        return None
    years = round((b - a) / 12)
    return years if abs(b - a - 12 * years) <= OFF else None


def apart(older, newer, years: int = 1) -> bool:
    """Whether two columns are this many years apart, as far as their names say."""
    return month(older) is None or month(newer) is None or whole_years(older, newer) == years
