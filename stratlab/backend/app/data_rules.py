"""Shared accuracy rules for company figures (acc113, the LIVE20 reviewer A report). Pure functions, no I/O: the pages, the screens, the
theme decks and the daily job all read these, so a rule is written once and never per company."""
from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta

EARLY_DAYS = 7           # R211: a period ending in these first days of a month is of the month before


def fiscal_month_end(end: str) -> str:
    """The last day of the month a reported period belongs to (ISO). R211 (the live US decks: Deere's year to 1 Nov 2026 labelled "Nov 2026"
    beside "Oct 2022"; Coca-Cola's quarter to 2 Oct 2026 "Oct 2026", which lost its growth on "Sep 2025"): a 52/53-week year or quarter ends a
    few days either side of a month's end, so one ending in the first EARLY_DAYS days of a month is the month before's. Every US period is
    labelled, ordered into seasons and matched to its year-ago one by this month; an Indian period ends on the month's last day and is
    unchanged."""
    d = date.fromisoformat(str(end)[:10])
    if d.day <= EARLY_DAYS:
        d = d.replace(day=1) - timedelta(days=1)
    return d.replace(day=monthrange(d.year, d.month)[1]).isoformat()


def period_label(end: str) -> str:
    """"Oct 2026": the month a reported period ending on `end` (ISO) belongs to (fiscal_month_end)."""
    return date.fromisoformat(fiscal_month_end(end)).strftime("%b %Y")


STALE_QUARTERS = 2       # LIVE20-008: a figure from a quarter older than this many reported quarters back is stale


def stale_quarter(cols: list, at: int) -> bool:
    """Whether the figure at column `at` of a quarterly table is older than STALE_QUARTERS reported quarters (the table's last
    column is the latest reported quarter): SBIN's gross NPA "Quarter to Sep 2024" on a December 2026 page."""
    return at < len(cols) - STALE_QUARTERS


# LIVE20-023: capex out of line with the company's own depreciation (a year's capex under this share of it is not a capex figure)
CAPEX_DEP_MIN = 0.25
CAPEX_EST_DEP_MIN = 0.5     # an estimate (growth in fixed assets plus the year's depreciation) below half of the depreciation: an asset sold or reclassified


def capex_plausible(capex: float | None, dep: float | None, gross_block: float | None = None, floor: float = CAPEX_DEP_MIN) -> bool:
    """Whether a year's capex can be right beside the same year's depreciation and gross block: capex under CAPEX_DEP_MIN of depreciation
    (RELIANCE's Mar 2019 ₹7,864 cr against ₹20,000 cr of depreciation) or over the gross block itself is out. Unknown inputs pass."""
    if capex is None:
        return True
    c = abs(capex)
    if c == 0:
        return True          # a nil is a statement of the filings (no purchases that year), not a misread line
    if dep and dep > 0 and c < floor * dep:
        return False
    if gross_block and gross_block > 0 and c > gross_block:
        return False
    return True
