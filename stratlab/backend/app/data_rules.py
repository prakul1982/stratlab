"""Shared accuracy rules for company figures (acc113, the LIVE20 reviewer A report). Pure functions, no I/O: the pages, the screens, the
theme decks and the daily job all read these, so a rule is written once and never per company."""
from __future__ import annotations

from calendar import monthrange
from datetime import date

from . import year_ends

EARLY_DAYS = 5           # R211: a period ending in these first days of a month is of the month before
NEAR_DAYS = 10           # ...and a quarter ending this near one of its fiscal year's quarter months is that month's


def sales_change(now: float | None, before: float | None) -> float | None:
    """Release 264: the change of sales on a period before, in %, or None where it isn't one: on nil or less (a trader whose quarter's dealings lost money), or to less than
    nil (Lasa Supergenerics' quarter to Mar 2026, -0.13 as filed: goods taken back over goods sold; its page said -100.3% on a year before)."""
    return None if now is None or before is None or before <= 0 or now < 0 else (now / before - 1) * 100


def drop_growth_below_nil(p: dict) -> dict:
    """Release 265: the source's own row of a period's sales growth ("YoY Sales growth") under sales_change's rule: none for sales below nil, none on nil or less a year before
    (Lasa's quarter to Mar 2026 still said -100.33% in the quarters' table, beside a page that gave none). Changes `p` and returns it."""
    for t in ("quarters", "pl"):
        cols, rows = (p.get(t) or {}).get("cols") or [], (p.get(t) or {}).get("rows") or {}
        sales = next((v for k, v in rows.items() if str(k).strip().lower().startswith(("sales", "revenue")) and "growth" not in str(k).lower()), None)
        if not sales:
            continue
        at = {" ".join(str(c).split()): v for c, v in zip(cols, sales) if isinstance(v, (int, float))}

        def no_change(c) -> bool:
            label = " ".join(str(c).split())
            month, _, year = label.partition(" ")
            before = at.get(f"{month} {int(year) - 1}") if year.isdigit() else None
            return at.get(label, 0) < 0 or (before is not None and before <= 0)
        for k in [k for k in rows if "growth" in str(k).lower() and ("sales" in str(k).lower() or "revenue" in str(k).lower())]:
            rows[k] = [None if i < len(cols) and no_change(cols[i]) else v for i, v in enumerate(rows[k])]
    return p


SHOWN = {"pl": 5, "quarters": 8}          # the years and quarters a page prints


# the industries whose sales the Indian source gives net of excise duty where the company's own results state them before it (183 companies against their
# filings: ITC's year to Mar 2026 78,868 and 89,913, Reliance 10,55,780 and 10,75,675, Oil India 33,081 and 37,050). Liquor is the theme decks' own rule
NET_OF_EXCISE = ("breweries & distilleries", "cigarettes & tobacco products", "refineries & marketing", "oil exploration & production", "diversified fmcg",
                 "other beverages")            # (ITC is filed under diversified consumer goods; Varun Beverages pays it abroad)
EXCISE_SAID = ("Sales here are net of excise duty and similar levies, where the source splits them out: the company's own results can state its revenue before them, which is higher.")


def excise_note(p: dict) -> str:
    """Release 264: said on an Indian page of an industry whose products carry excise duty, "" on any other."""
    return EXCISE_SAID if {str(x).strip().lower() for x in p.get("industry_path") or []} & set(NET_OF_EXCISE) else ""


QUARTERS_APART = .03                      # four quarters and their year this far apart are stated on two bases, not rounded


def quarters_apart_note(p: dict) -> str:
    """Release 264: what a page says where the four quarters of a year don't add up to the year, "" where they do. The source restates a quarter when a later
    filing gives it again and leaves the year as it was first filed (insurers moving to the new insurance accounts in 2026: Star Health's quarters to Mar
    2026 are 5% over its year; businesses since sold: SecureKloud, Vedanta), or nets one and not the other (ONGC's excise duty). Both are as filed."""
    pl = p.get("pl") or {}
    cols, sales = pl.get("cols") or [], year_ends.sales_row(pl)
    for i in range(len(cols) - 1, max(len(cols) - 1 - SHOWN["pl"], -1), -1):
        label = " ".join(str(cols[i]).split())
        four = next((y for n in ("Sales", "Revenue") if (y := year_ends.four_quarters(p.get("quarters"), n, label)) is not None), None)
        year = sales[i] if i < len(sales) else None
        if four is None or not year or year <= 0 or year_ends.part(label) or abs(four - year) <= max(2.1, QUARTERS_APART * year):
            continue
        gap = abs(four / year - 1) * 100
        far = f"{gap:.0f}% {'more' if four > year else 'less'} than" if gap < 100 else "more than twice"
        return (f"The four quarters to {label} add up to {far} the year's own revenue: the quarters and the year here are stated on two bases, as when a later "
                "filing restates a quarter. So a quarter is compared with a quarter, and a year with a year.")
    return ""


def below_nil_note(p: dict) -> str:
    """Release 264: what a page says beside sales it prints below nil, as filed: a reader takes them for a mistake else. `p`: a company's tables, India's or a US one's."""
    named = []
    for t, n in SHOWN.items():
        cols, rows = (p.get(t) or {}).get("cols") or [], (p.get(t) or {}).get("rows") or {}
        sales = next((v for k, v in rows.items() if str(k).startswith(("Sales", "Revenue")) and "growth" not in str(k)), None) or []
        at = [(str(c), v) for c, v in zip(cols, sales) if str(c).strip().upper() != "TTM"][-n:]
        named += [c if t == "pl" else f"the {c} quarter" for c, v in at if v is not None and round(v, 2) < 0]
    return f"Revenue below nil for {', '.join(named)} is as the company filed it: more was taken back or lost than was earned." if named else ""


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


# Release 236 (TCS's constant-currency growth and North America share, both in its releases, "Not disclosed (looked for, not found)"): what a page says of
# a figure no document we read gave. We know what we have read, never that a company doesn't give it, so no page says a company doesn't disclose it. The
# engines keep their own state for it ("not_disclosed"); these are its only words on a page
NOT_FOUND = "Not found"
NOT_FOUND_IN = "not found in what we have read"

# Release 236 (TCS's "Other income −₹124 crore" for the year to Mar 2026, when it earned interest and paid one-off charges for the new labour codes and a
# lawsuit): both markets' line is everything between EBITDA and profit before tax that is not interest or depreciation, one-off gains and charges with
# it (Screener's own rule; sec.py works a US filer's out so), so its name on a page says so
OTHER_INCOME = "Other income and one-offs"


# Release 236: the version of the rules a stored company page's EBITDA (sec.da_lines) and capex (deepdive.numbers) are worked out under; a page kept from
# before it is built again once, the larger companies first (stock_pages.figure_rule_due)
FIGURE_RULE = 1


def growth_means(of: str, book: bool = False) -> str:
    """Release 236 (Microsoft at one 12% rate: "sales growth of 21.8%" in the calculator, "profit growth of 8.1%" in its analysis, and nothing said why):
    the line beside each growth today's price needs, saying what it measures and why the other differs. `of`: "cash" (the discounted cash flow sum: the
    page's calculator, the Excel sheets) or "multiple" ("What the price assumes": the page, the deck, the PDF, the Excel sheet). `book`: a lender's or
    insurer's, on book value. Both methods stay: they answer two questions, and one is the reader's to change to match the other."""
    grows, flows = ("book value", "ten years of returns above the cost of equity") if book else ("sales", "ten years of free cash flow")
    profit, over = ("book value", "a multiple of its book value") if book else ("profit", "a multiple of its earnings")
    cash = f"the growth in {grows} that {flows}, then the slower growth set for all the years after, need to add up to today's price"
    multiple = f"the growth in {profit} that gets to today's price if the share still sells at {over} after ten years"
    if of == "cash":
        return (f"This is {cash}. The growth under \"What the price assumes\" is another measure: {multiple}. That multiple already counts on good growth after "
                "year ten, so it is often the lower of the two.")
    return (f"This is {multiple}. The growth in the discounted cash flow sum (\"Value it yourself\", and the DCF sheets in Excel) is another measure: {cash}. "
            "It is often the higher of the two, because it counts on little growth after year ten.")
