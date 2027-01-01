"""Release 263: how far apart two columns of a yearly table are. A company that moves its year end has a column 15 months after the one before it (Oshkosh: Sep 2021, then
Dec 2022) or 23 (Greif: Oct 2024, Sep 2026), and a growth rate over one, three or five years is over whole years or it is none. A 52/53-week year may end a month to either side."""
from __future__ import annotations

import re
from datetime import datetime

ISO_DAY = re.compile(r"(\d{4})-(\d\d)-\d\d")
OFF = 1                        # months either side of whole years


def month(label) -> int | None:
    """A yearly column ("Sep 2021") or its last day ("2021-09-30") as a count of months, None for one that isn't a month."""
    if (iso := ISO_DAY.fullmatch(str(label or "").strip())) and 1 <= int(iso[2]) <= 12:
        return int(iso[1]) * 12 + int(iso[2])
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
    return month(older) is None or month(newer) is None or (whole_years(older, newer) == years and not (part(older) or part(newer)))


def plain(label) -> str:
    """A column's name without its length ("Mar 2023 15m" -> "Mar 2023")."""
    return str(label or "").strip().rsplit(" ", 1)[0].strip() if part(label) else str(label or "").strip()


def part(label) -> bool:
    """Whether a column names itself a shorter or longer year ("Mar 2023 15m"): twelve months after it is no year's growth (Release 264: ACC's Mar 2024
    read as 10% below the fifteen months before it)."""
    words = str(label or "").split()
    return bool(words) and words[-1][-1:] == "m" and words[-1][:-1].isdigit() and words[-1] != "12m"


def four_quarters(quarters: dict | None, name: str, label: str) -> float | None:
    """What the four quarters that end with a year's column add up to, None where one of them isn't there."""
    cols = [" ".join(str(c).split()) for c in (quarters or {}).get("cols") or []]
    row = next((v for k, v in ((quarters or {}).get("rows") or {}).items() if k.lower().startswith(name.lower())), None)
    if row is None or label not in cols or (i := cols.index(label)) < 3 or i >= len(row) or month(cols[i]) != (month(cols[i - 3]) or 0) + 9:
        return None
    four = row[i - 3:i + 1]
    return None if None in four else sum(four)


def sales_row(table: dict | None) -> list:
    """A table's line of sales (a lender's revenue)."""
    return next((v for k, v in ((table or {}).get("rows") or {}).items() if k.lower().startswith(("sales", "revenue"))), None) or []


def with_short_years(p: dict) -> dict:
    """Release 264: a company's yearly columns with the short one named. A company that moves its year end from June to March reports nine months to March
    once (Gillette India and P&G Hygiene, Mar 2025), and the source names some of these ("Mar 2016 9m") and leaves others plain: the year after then read as
    growing 39% over nine months. Short: three to ten months after the column before it, unless the four quarters that end there add up to it."""
    pl = p.get("pl") or {}
    cols, sales = pl.get("cols") or [], sales_row(pl)
    out = list(cols)
    for i in range(1, len(cols)):
        a, b = month(cols[i - 1]), month(cols[i])
        label = " ".join(str(cols[i]).split())
        if a is None or b is None or not 3 <= b - a <= 10 or label[-1:] == "m" or str(cols[i - 1]).strip()[-1:] == "m":
            continue
        whole = next((y for n in ("Sales", "Revenue") if (y := four_quarters(p.get("quarters"), n, label)) is not None), None)
        if whole and i < len(sales) and sales[i] is not None and abs(sales[i] / whole - 1) <= .03:
            continue
        out[i] = f"{label} {b - a}m"
    return p if out == cols else {**p, "pl": {**pl, "cols": out}}
