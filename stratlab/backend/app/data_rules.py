"""Shared accuracy rules for company figures (acc113, the LIVE20 reviewer A report). Pure functions, no I/O: the pages, the screens, the
theme decks and the daily job all read these, so a rule is written once and never per company."""
from __future__ import annotations

from calendar import monthrange
from datetime import date

EARLY_DAYS = 5           # R211: a period ending in these first days of a month is of the month before
NEAR_DAYS = 10           # ...and a quarter ending this near one of its fiscal year's quarter months is that month's


def _last_day(y: int, m: int) -> date:
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return date(y, m, monthrange(y, m)[1])


def fiscal_month_end(end: str, fye_month: int | None = None) -> str:
    """The last day of the month a reported period belongs to (ISO). R211 (the live US decks: Deere's year to 1 Nov 2026 labelled "Nov 2026"
    beside "Oct 2022"; Coca-Cola's quarter to 2 Oct 2026 "Oct 2026", which lost its growth on "Sep 2025"): a 52/53-week year or quarter ends a
    few days either side of a month's end, so one ending in the first EARLY_DAYS days of a month is the month before's. With the month its
    fiscal year ends in (`fye_month`), a quarter is of the year's quarter month it ends within NEAR_DAYS of, and of its own calendar month
    when it is near none (a year of 12- and 16-week quarters: a third quarter to 4 May one year and 10 May the next is May's in both). Every
    US period is labelled, ordered into seasons and matched to its year-ago one by this month; an Indian period ends on the month's last day
    and is unchanged."""
    d = date.fromisoformat(str(end)[:10])
    here, before = _last_day(d.year, d.month), _last_day(d.year, d.month - 1)
    if fye_month:
        near = [m for m in (before, here) if (m.month - fye_month) % 3 == 0 and abs((d - m).days) <= NEAR_DAYS]
        return (near[0] if near else here).isoformat()
    return (before if d.day <= EARLY_DAYS else here).isoformat()


def period_label(end: str, fye_month: int | None = None) -> str:
    """"Oct 2026": the month a reported period ending on `end` (ISO) belongs to (fiscal_month_end)."""
    return date.fromisoformat(fiscal_month_end(end, fye_month)).strftime("%b %Y")


STALE_QUARTERS = 2       # LIVE20-008: a figure from a quarter older than this many reported quarters back is stale


def stale_quarter(cols: list, at: int) -> bool:
    """Whether the figure at column `at` of a quarterly table is older than STALE_QUARTERS reported quarters (the table's last
    column is the latest reported quarter): SBIN's gross NPA "Quarter to Sep 2024" on a December 2026 page."""
    return at < len(cols) - STALE_QUARTERS


# LIVE20-023: capex out of line with the company's own depreciation (a year's capex under this share of it is not a capex figure)
CAPEX_DEP_MIN = 0.25
CAPEX_FAR = 1 / 3            # ...unless its other years are as low: a filed line is out only at under a third of its own usual share of depreciation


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


def capex_misread(filed: list, dep: list, cfi: list) -> list[bool]:
    """Release 236: for each year, whether its filed purchases of fixed assets are out of line with the company's own other years, so they are a
    misread or an unsplit line and not its capex. Depreciation alone can't say: it holds the amortisation of what was bought with whole companies
    (Broadcom's capex is 7% of it) and of leased planes (IndiGo's 16%), in every year alike. So a year is out only where it isn't capex_plausible
    and is under CAPEX_FAR of the middle of its other years' shares of depreciation, and of what it bought in the years beside it (AMD's $546 m of
    2023 stands between 450 and 636, though the depreciation of a company bought made it a small share); and a nil only where the company usually buys, and spent over
    half its depreciation on investing that year (Tata Power's Mar 2025: nil bought, ₹15,436 cr spent)."""
    at = lambda xs, i: xs[i] if xs and i < len(xs) else None        # noqa: E731
    share = [abs(c) / d if (c := at(filed, i)) is not None and (d := at(dep, i)) and d > 0 else None for i in range(len(filed))]
    out = []
    for i, s in enumerate(share):
        rest = sorted(x for j, x in enumerate(share) if j != i and x)
        usual = rest[len(rest) // 2] if rest else None
        if s is None or usual is None or s >= CAPEX_FAR * usual:
            out.append(False)
        elif s > 0:
            near = sorted(abs(c) for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j and (c := at(filed, j)))
            out.append(not capex_plausible(filed[i], dep[i]) and (not near or abs(filed[i]) < CAPEX_FAR * near[len(near) // 2]))
        else:
            out.append(usual >= CAPEX_DEP_MIN and (at(cfi, i) or 0) < -0.5 * dep[i])
    return out


# Release 236: the version of the rules a stored company page's EBITDA (sec.da_lines) and capex (deepdive.numbers) are worked out under; a page kept from
# before it is built again once, the larger companies first (stock_pages.figure_rule_due)
FIGURE_RULE = 1
