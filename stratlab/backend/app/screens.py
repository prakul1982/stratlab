"""Stock screens: companies filtered by plain facts (sector, size, growth, margins, debt, returns, yield, P/E, Stage,
where the price sits against its 52-week high, red-flag filings) and shown as a table.

Facts only. Nothing here ranks companies as better or worse, scores them or calls one cheap: a screen keeps the
companies that meet the user's own conditions, sorted alphabetically or by a column the user picks.

The numbers come only from what is already stored: the public company pages (stock_pages) keep each company's
facts for a day, and a background job gathers them into one index per market (screens:index:<region>). Running a
screen reads that index from memory; it never calls a data source or AI. The same job tops the stored pages up a
few at a time, through the pages' own per-minute ration, so the index grows without a burst on any source.

Saved screens live in one app_settings row per user (screens:user:<uid>). A saved screen can send a weekly note of the
companies that newly match it, through the newsletter's schedule (run markers, so a restart never sends twice), the
newsletter's confirmed-address rule and the stock alerts' per-user message limits."""
import hashlib
import json
import math
import re
import secrets
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone

from . import db, deals, figure_scale, half_years, job_status, leader, memguard, old_quarters, refigured, sector_members, stock_pages, surveillance, us_industry
from .intel.screener import ROE_WORDS
from .newsletter import job as news_job

INDEX_KEY = "screens:index:"          # screens:index:IN = {"at", "rows": [...]}
BEHIND_FIRST = 1e12                   # added to a page's market value to build it before every other old page (stock_pages.annual_behind)
KEY = "screens:user:"                 # screens:user:<uid> = {"uid", "items": [...], "sent": [...]}
KNOWN_KEY = "screens:known:"          # screens:known:IN = the symbols in the index at the last weekly run
REGIONS = ("IN", "US")
RED_DAYS = 90                         # "recent" red-flag filings: the last three months
INSIDER_DAYS = 90                     # "a promoter or insider bought in the last N days": N unless the user picks
MEMORY = 600                          # the index is read from storage at most every ten minutes
MAX_ROWS = 500                        # rows one request can page through at a time
MAX_NAME = 60
MAX_SECTORS = 40
LIMIT_NUM = 1e7                       # any bound beyond this is a typo, not a condition

# the number filters: id -> (plain label, unit, help). The help text is what the (i) next to the filter says.
RANGES = {
    "sales_cagr_3y": ("Revenue growth, 3 years (a year)", "%",
                      "How fast revenue grew each year, on average, over the last three reported years (compounded)."),
    # Release 226 (the investor review: "for an Indian investor promoter holding is a first filter", and no 5-year or profit growth rule)
    "sales_cagr_5y": ("Revenue growth, 5 years (a year)", "%", "How fast revenue grew each year, on average, over the last five reported years (compounded)."),
    "profit_cagr_3y": ("Profit growth, 3 years (a year)", "%", "How fast net profit grew each year, on average, over the last three reported years "
                                                               "(compounded). A company with a loss at either end has none, nor one whose latest profit is a one-off gain."),
    "profit_cagr_5y": ("Profit growth, 5 years (a year)", "%", "How fast net profit grew each year, on average, over the last five reported years "
                                                               "(compounded). A company with a loss at either end has none, nor one whose latest profit is a one-off gain."),
    "net_margin": ("Net profit margin", "%", "Net profit as a share of revenue in the last reported year."),
    "opm": ("EBITDA margin", "%", "Operating profit before interest, tax and depreciation (EBITDA) as a share of revenue. "
                                      "Banks and lenders don't report one."),
    "debt_equity": ("Debt to equity", "x", "Borrowings divided by shareholders' equity. 0.5 means half as much debt as equity."),
    "roe": ("Return on equity (ROE), last financial year", "%", ROE_WORDS),
    "roce": ("Return on capital employed (ROCE)", "%",
             "Operating profit as a share of the capital the business uses: equity plus borrowings."),
    "div_yield": ("Dividend yield", "%", "The regular dividends with an ex-date in the 12 months to the last close, as a share of that close. Special dividends, which are one-offs, are left out."),
    "pe": ("P/E (price to earnings)", "x", "The last close divided by earnings per share over the last four reported quarters. "
                                          "Companies with a loss have no P/E."),
    "promoters": ("Promoter holding", "%", "The promoters' share of the company in its latest shareholding pattern, filed each quarter. A company with no "
                                           "promoter, such as ITC or HDFC Bank, is at 0. India only."),
    "from_high": ("Price vs 52-week high", "%", "How far the last price is from the highest price of the last year. "
                                                "-10 means 10% below the high; 0 means at the high."),
    # Release 241 (the owner: "maximum level of filtering"): the size as an amount and the moves the heatmap already keeps for every listed stock
    "market_cap": ("Market value", "cap", "The share price times the shares, in ₹ crore for India and $ million for the US."),
    "chg_1m": ("1-month price change", "%", "The last close against the close a month earlier." + (NO_MOVE := " A stock listed later than that, or with no recent closes, has none. A business split off in between isn't counted as a fall.")),
    "chg_3m": ("3-month price change", "%", "The last close against the close three months earlier." + NO_MOVE),
    "chg_1y": ("1-year price change", "%", "The last close against the close a year earlier." + NO_MOVE),
    "vol_x": ("Volume against its average", "x", "The last day's shares traded as a multiple of the 20 sessions before it. 2 means twice as many."),
}
INDIA_RANGES = {"promoters"}          # filed only in India: not offered on the US list, and left out of a screen carried over to it
# size bands. India: by rank in market value, as SEBI's categories for mutual funds define large (the 100 largest
# listed companies) and mid caps (the 101st to 250th); small and micro split the rest at the 500th, as the NIFTY
# indices do. id -> (label, first rank, last rank). The US: the usual fixed amounts, in $ million: id -> (label, low, high).
CAP_BANDS = {
    "IN": {"large": ("Large (the 100 largest)", 1, 100), "mid": ("Mid (101st to 250th largest)", 101, 250),
           "small": ("Small (251st to 500th largest)", 251, 500), "micro": ("Micro (smaller than the 500th)", 501, None)},
    "US": {"large": ("Large ($10 billion and up)", 10000, None), "mid": ("Mid ($2 to 10 billion)", 2000, 10000),
           "small": ("Small ($300 million to 2 billion)", 300, 2000), "micro": ("Micro (under $300 million)", None, 300)},
}
STAGES = {1: "Stage 1 (basing)", 2: "Stage 2 (advancing)", 3: "Stage 3 (topping)", 4: "Stage 4 (declining)"}
# the US column is the SEC's industry division, which reads like a sector but is not one (R13S-015)
# us149 (LIVE25 A): now the industry group read off that classification's own description (us_industry), about ninety kinds of business
SECTOR_HELP_US = ("The kind of business, read from the industry the company files under with the SEC (its Standard Industrial "
                  "Classification), such as Semiconductors, Software, Banks or REITs. A company whose classification names none of "
                  "these is under its broad SEC division, such as Manufacturing or Services. It is not a market sector.")
HELP = {
    "market": "India (NSE and BSE) or the US.",
    "sector": "The company's sector, from its industry classification.",
    "cap": "The company's market value: share price times shares. In India the bands are by rank in market value among "
           "the listed companies here (large: the 100 largest, mid: the 101st to 250th, as SEBI defines them for mutual "
           "funds; small: the 251st to 500th; micro: the rest). In the US they are fixed amounts.",
    "stage": "Where the price sits against its 150-day average. " + "; ".join(
        f"{v}: {stock_pages.STAGE_WHY[k]}" for k, v in STAGES.items()) + ".",
    "insider_buy": "Purchases on the open market by the company's promoters, directors or key staff, from the "
                   "insider-trading disclosures they file with the exchange. Off-market transfers, employee stock "
                   "options and pledges don't count. India only.",
    "surveillance": "Whether the stock is on one of the exchange's surveillance lists today: ASM (long or short "
                    "term), GSM, ESM, trade-to-trade settlement, or the F&O ban period. These are the exchange's own "
                    "trading measures (higher margins, narrower price bands, delivery-only trades), applied for a time. "
                    "India only.",
    "red_flags": "Filings in the last three months that match fixed red-flag rules: fund raises (QIP, preferential, "
                 "rights, warrants), promoter pledges, auditor resignations, defaults, insolvency, regulator action "
                 "and rating downgrades. For US companies it counts Form 8-K items for bankruptcy, a delisting notice, a change "
                 "of auditor and earlier financial statements that must not be relied on (S&P 500 companies).",
}
# the table's columns; sorting is allowed on any of them
COLUMNS = ("name", "symbol", "sector", "market_cap", "price", "from_high", "sales_cagr_3y", "sales_cagr_5y", "profit_cagr_3y", "profit_cagr_5y", "net_margin", "opm",
           "debt_equity", "roe", "roce", "div_yield", "pe", "promoters", "stage", "red_flags", "chg_1m", "chg_3m", "chg_1y", "vol_x")
MOVES = ("chg_1m", "chg_3m", "chg_1y", "vol_x")
# Release 241: the sliders' pictures (spread) and the matches' (points)
SPREAD_BINS = 36
LOG_SPREAD = {"market_cap", "vol_x", "pe"}          # a few are hundreds of times the middle one: drawn on a scale of multiples
MAX_POINTS = 500                                    # circles one picture draws: the largest matches, and the page says so
PLOTS = tuple(RANGES) + ("price", "red_flags", "stage")
# The price change over a period the reader types ("Custom…"; the owner: "people can input whatever they want to"): a number filter, a column and a measure
# of the picture like the others, worked out from the stored daily closes (closes.py). chg_d90: the last 90 days, moving on with each session;
# chg_20260303_20261119: between two days.
PERIOD = re.compile(r"chg_(?:d(\d{1,3})|(\d{8})_(\d{8}))")
MAX_PERIODS = 6                                     # of them in one screen


class ScreenError(ValueError):
    """A screen that can't be run or saved; the message says why in plain words."""


class LimitReached(Exception):
    def __init__(self, limit: int):
        super().__init__(limit)
        self.limit = limit


def period(k) -> tuple[str, str] | int | None:
    """What a measure's id says of its period: a number of days, two days (the first, the last), or None for one that isn't a period."""
    m = PERIOD.fullmatch(k) if isinstance(k, str) else None
    if not m:
        return None
    if m[1]:
        return int(m[1]) or None
    try:
        a, b = (date.fromisoformat(f"{d[:4]}-{d[4:6]}-{d[6:]}").isoformat() for d in (m[2], m[3]))
    except ValueError:
        return None
    return (a, b) if a < b else None


def measure(k: str) -> tuple[str, str, str] | None:
    """A number filter's label, unit and help: one of RANGES, or a price change over the reader's own period."""
    if k in RANGES:
        return RANGES[k]
    p = period(k)
    if p is None:
        return None
    if isinstance(p, int):
        return (f"Price change, last {p} day{'' if p == 1 else 's'}", "%", f"The last close against the close {p} day{'' if p == 1 else 's'} earlier." + NO_MOVE)
    a, b = (fmt_day(d) for d in p)
    return (f"Price change, {a[:-5] if a[-4:] == b[-4:] else a} to {b}", "%", f"The last close by {b} against the last close by {a}." + NO_MOVE)


def own_moves(region: str, ids) -> dict[str, dict]:
    """{measure id: {"from", "to", "stocks"}} for each of `ids` that is a price change over the reader's own period, from the stored daily closes.
    Raises ScreenError in plain words when its days aren't held."""
    from . import closes
    out = {}
    for k in dict.fromkeys(ids):
        p = period(k)
        if p is None:
            continue
        if len(out) == MAX_PERIODS:
            raise ScreenError(f"A screen takes up to {MAX_PERIODS} periods of your own.")
        try:
            if isinstance(p, int):
                end = (closes.load(region).get("days") or [date.today().isoformat()])[-1]
                p = ((date.fromisoformat(end) - timedelta(days=p)).isoformat(), end)
            out[k] = closes.moves(region, *p)
        except closes.Unheld as e:
            raise ScreenError(f"{measure(k)[0]}: {e}") from None
    return out


def with_own(rows: list[dict], own: dict[str, dict]) -> list[dict]:
    """The index's rows with the reader's own price changes beside their other figures; the index itself is left as it is."""
    return [{**r, **{k: m["stocks"].get(r["symbol"]) for k, m in own.items()}} for r in rows] if own else rows


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# ---------- the index ----------
def _promoters(f: dict) -> float | None:
    """The promoters' share of a company in its latest filed pattern, %: 0 where the pattern is there and names no promoter (ITC, HDFC Bank),
    None with no pattern read."""
    h = f.get("holding")
    if not isinstance(h, dict):
        return None
    v = _num(h.get("promoters"))
    return v if v is not None else 0.0 if any(_num(h.get(k)) is not None for k in ("fiis", "diis", "public")) else None


def _red_count(f: dict) -> int | None:
    """Red-flag filings in the last three months: stored with the page, or worked out from its filings list for a
    page built before the count was kept."""
    if f.get("red_flags") is not None:
        return int(_num(f["red_flags"]) or 0)
    if f.get("region") == "US":
        return None
    from .intel.filings import classify
    try:
        built = datetime.fromisoformat(str(f.get("built_at"))[:19])
    except ValueError:
        return None
    cut = (built - timedelta(days=RED_DAYS)).date().isoformat()
    return sum(1 for x in f.get("filings") or [] if str(x.get("at") or "") >= cut and classify(str(x.get("title") or ""), "")[1] == "red")


def _division(region: str, f: dict) -> str | None:
    """us149: a US company's SIC division (Manufacturing, Services), kept beside its industry group so a screen saved on a division
    still finds its companies."""
    ind = [str(x) for x in f.get("industry") or [] if x]
    return ind[0][:80] if region == "US" and ind else None


def _sector(region: str, symbol: str, f: dict) -> str | None:
    ind = [str(x) for x in f.get("industry") or [] if x]
    if ind and region == "US":
        # us149 (LIVE25 A): a US company's industry group from its SEC industry description (us_industry), its division when none fits
        return (us_industry.group(ind[-1] if len(ind) > 1 else None, ind[0]) or ind[0])[:80]
    if ind:
        return ind[0][:80]
    for name, members in sector_members.BY_MARKET.get(region, {}).items():
        if symbol in members:
            return name.replace("NIFTY ", "").title()
    return None


def us_red_counts(today=None) -> dict[str, int] | None:
    """Red 8-K filings of the last three months for every S&P 500 company, from the stored daily read (redflags.py):
    {symbol: count}, a company with none at 0. None until that read has run once. Other US companies are not in it."""
    from . import redflags, universes
    st = redflags.state("US")
    if not st.get("at"):
        return None
    today = today or datetime.now(timezone.utc).date()
    counts = {s: 0 for s in universes.sp500_symbols()}
    for i in redflags.flags.between("US", today - timedelta(days=RED_DAYS), today):
        if i.get("severity") == "red" and i.get("symbol") in counts:
            counts[i["symbol"]] += 1
    return counts


def with_us_red(rows: list[dict]) -> list[dict]:
    """Fill US rows' `red_flags` from the stored 8-K counts (None for a company the read doesn't cover)."""
    try:
        counts = us_red_counts()
    except Exception as e:                       # the store being down leaves the column empty, not the screen
        print("screens: US red flags:", str(e)[:120])
        counts = None
    for r in rows:
        r["red_flags"] = None if counts is None else counts.get(r["symbol"])
    return rows


def row(region: str, symbol: str, f: dict) -> dict | None:
    """One company's line in the index, from its stored page facts; None when there's nothing to screen on."""
    if not isinstance(f, dict) or not f or f.get("not_company"):
        return None                              # a fund or a note filed under a company's name isn't screened
    f = refigured.withheld(f)
    price, high = _num(f.get("price")), _num(f.get("high52"))
    g = f.get("growth") if isinstance(f.get("growth"), dict) else {}
    # a US company reporting in another currency, from a page built before depositary shares were read the way the
    # public page now reads them: its value is left out until the page is built again (R7O-004: Ecopetrol at $697.3 bn
    # here, $34.8 bn on its public page)
    stale_adr = region == "US" and (f.get("v") or 1) < stock_pages.ADR_CHECKED and not str(f.get("unit") or "$").startswith("$")
    # the newest year's own figures as the public page shows them: n/a when that year ended more than 15 months before
    # the price (figures_stale), and the margins n/a beyond ±100% (extreme), so a screen never ranks on them (R10C-002)
    old, wild = stock_pages.figures_stale(f), stock_pages.extreme(f)
    year = lambda v: None if old else _num(v)              # noqa: E731
    margin = lambda v: None if old or wild else _num(v)    # noqa: E731
    gain = bool(f.get("gain_why"))                         # acc131 (LIVE23A-004): a net margin on a gain isn't screened on
    out = {"symbol": symbol, "name": str(f.get("name") or symbol)[:120], "sector": _sector(region, symbol, f),
           **({"division": _division(region, f)} if region == "US" and _division(region, f) else {}),
           "industry": str((f.get("industry") or [None])[-1] or "")[:80] or None,
           # a market value (and P/E) that fails its checks is left out, so it never tops a list by size (R6V-001)
           "market_cap": None if stale_adr else stock_pages.shown_cap(f), "cap_checked": True, "price": price,
           "from_high": round((price / high - 1) * 100, 2) if price and high and high > 0 else None,
           "sales_cagr_3y": _num(g.get("sales_cagr_3y")), "sales_cagr_5y": _num(g.get("sales_cagr_5y")),
           "profit_cagr_3y": None if gain else _num(g.get("profit_cagr_3y")), "profit_cagr_5y": None if gain else _num(g.get("profit_cagr_5y")),
           "promoters": _promoters(f) if region == "IN" else None, "net_margin": None if gain else margin(f.get("net_margin")),
           "opm": None if f.get("bank") else margin(f.get("opm")), "debt_equity": None if f.get("bank") else year(f.get("debt_equity")),
           "roe": year(stock_pages.shown_roe(f)), "roce": year(f.get("roce")), "div_yield": None if stale_adr else stock_pages.shown_yield(f), "pe": None if stale_adr else stock_pages.shown_pe(f),
           "pb": None if stale_adr or old else _num(f.get("pb")),
           "stage": int(f["stage"]) if _num(f.get("stage")) in STAGES else None,
           "red_flags": _red_count(f) if region == "IN" else None,
           # a foreign company's page (a 20-F filer, depositary shares): a US company's peers aren't foreign filers (R10V-007)
           "foreign": bool(f["foreign"]) if region == "US" and f.get("foreign") is not None else None,
           "price_at": str(f.get("price_at") or "")[:10] or None, "built_at": f.get("built_at")}
    if price is not None and not stock_pages.is_close(f):
        out["price_last"] = True                 # rx260: a trade read during that day, not its close: every table that says "Last close" says so
    # LIVE16A-005: the currency a US-listed company reports in when it isn't the dollar (a foreign filer), and today's dollars for one unit of
    # it, for the results page, which printed Alibaba's RMB 270 billion revenue as "$270.00 billion"
    cur = str(f.get("report_currency") or "").upper()
    if region == "US" and re.fullmatch(r"[A-Z]{3}", cur) and cur != "USD":
        fx = f.get("fx") if isinstance(f.get("fx"), dict) else {}
        out["report_currency"], out["fx_usd"] = cur, _num(fx.get("rate"))
    # LIVE10A-007: the newest full year's revenue as the page files it, for the public theme pages' Revenue column (29 of 49 pages had it
    # empty: their theme's stored dive is kept only under the current rules, so a page waited for someone to open the theme in the app)
    unit = str(f.get("unit") or ("$ million" if region == "US" else "₹ crore"))
    yrs = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM" and (_num(y.get("sales")) or 0) > 0]
    if yrs and not old and unit in ("₹ crore", "$ million"):
        out["sales"], out["sales_year"], out["sales_unit"] = _num(yrs[-1]["sales"]), str(yrs[-1].get("year") or "")[:20] or None, unit
    q = f.get("q") if isinstance(f.get("q"), dict) and half_years.per(f) == 3 else None       # the latest quarter against its year-ago quarter, for the results calendar and the screens: a half-year stands beside no quarter
    if q:
        out["q_sales"], out["q_profit"], out["q_of"] = _num(q.get("sales")), _num(q.get("profit")), str(q.get("of") or "")[:40] or None
    return out


# pages built since the index was last gathered: {region: {symbol: (when, row or None)}}. The index takes each at once, so
# a company's value in the screens and in "the largest companies" is its page's own from the moment the page is built,
# not half an hour later (R8O-005: Visa, $700.5B on its page, missing from both while its row was a page from before
# every class of shares was counted)
_built: dict[str, dict[str, tuple[float, dict | None]]] = {}


def note_page(region: str, symbol: str, facts: dict | None) -> None:
    """A company page was just built: its row in the index now (the page's own market value, P/E and yield), when the
    index's row for it has no market value (a page from before every class of shares was counted, R8O-005). Any other
    row, and a company the index doesn't have yet, follow at the index's next gathering."""
    try:
        r = row(region, symbol, facts or {})
    except Exception as e:
        print("screens: row for a new page failed:", region, symbol, str(e)[:120])
        return
    if not r or r.get("market_cap") is None:
        return
    try:
        have = next((x for x in load_index(region).get("rows") or [] if x.get("symbol") == symbol), None)
    except Exception:
        return
    if have is None or have.get("market_cap") is not None:
        return
    with _mem_lock:
        _built.setdefault(region, {})[symbol] = (time.time(), r)
        hit = _mem.get(region)
        if hit:
            _mem[region] = (hit[0], _with_built(region, hit[1]))
        _changed(region)


# LIVE3-003: the theme table showed BDL at ₹37,205 cr (the 3 Nov close) beside ₹39,327 cr on its own page (4 Nov). The price job moves
# every stored page to the newest close in the evening, but the index (the themes, the screens, the peers, the watchlist's facts) took
# the new prices only at its next gathering. Now each page the job moves tells the index, which takes the page's own price, market value,
# P/E, yield and distance from the high at once: one small entry a company, dropped once a gathering has them.
PRICE_FIELDS = ("price", "price_at", "price_last", "market_cap", "pe", "div_yield", "from_high")
_priced: dict[str, dict[str, tuple[float, dict]]] = {}


def note_price(region: str, symbol: str, facts: dict | None) -> None:
    """A stored page's price was moved to a newer close (Pages.refresh_prices): its index row shows the page's figures now."""
    try:
        r = row(region, symbol, facts or {})
    except Exception as e:
        print("screens: row for a new close failed:", region, symbol, str(e)[:120])
        return
    if not r or not r.get("price_at"):
        return
    fields = {k: r.get(k) for k in PRICE_FIELDS}
    with _mem_lock:
        _priced.setdefault(region, {})[symbol] = (time.time(), fields)
        hit = _mem.get(region)
        if hit:
            _with_prices(region, hit[1], {symbol})
        _changed(region)


def _with_prices(region: str, index: dict, only: set | None = None) -> dict:
    """The index's rows with the newer closes the price job has noted since it was gathered (in place: the rows are this index's own)."""
    got = _priced.get(region) or {}
    if not got:
        return index
    for r in index.get("rows") or []:
        hit = got.get(r.get("symbol")) if only is None or r.get("symbol") in only else None
        if hit and str(hit[1].get("price_at") or "") >= str(r.get("price_at") or ""):
            r.update(hit[1])
    return index


def _with_built(region: str, index: dict) -> dict:
    """The index with the rows of pages built since it was gathered in place of the rows it has for them."""
    fresh = _built.get(region) or {}
    if not fresh:
        return index
    old = {r["symbol"]: r for r in index.get("rows") or []}
    rows = [r for r in index.get("rows") or [] if r["symbol"] not in fresh]
    for sym, (_, r) in fresh.items():
        if r:
            if region == "IN":
                r = {**r, "insider_buy_at": (old.get(sym) or {}).get("insider_buy_at")}
            rows.append(r)
    rows.sort(key=lambda r: (r["name"].lower(), r["symbol"]))
    if region == "US":
        rows = with_us_red(rows)
    else:
        rows = with_ranks(one_per_company(rows, stock_pages.nse_twins()))
    return {**index, "rows": rows}


def build_index(region: str, store: bool = True) -> dict:
    """Every stored company page in a market, gathered into the screens' index (and saved)."""
    started = time.time()
    prefix = f"stocks:page:{region}:"
    rows, ages, empty, old = [], {}, set(), {}
    again: dict[str, float] = {}                 # Release 261: pages whose figures today's rules read otherwise (refigured), by market value
    bought = deals.buys()["buys"] if region == "IN" else {}
    marks = stock_pages.due_marks(region)          # pages behind a results filing a theme saw (stock_pages.mark_due)
    shown, versions = [], []
    full: list[tuple[float, str]] = []           # speed175: the listed pages with full figures, by market value
    prints: dict[str, tuple[str, str]] = {}       # seo102: what each page reports, for the sitemap's lastmod (stock_pages.note_content)
    subs: dict[str, str] = {}                     # seo208: the sub-pages each listed Indian page has something for (company_subpages.letters)
    closes: dict[str, str | None] = {}            # seo102: each listed page's close: one a month older than the market's newest is left out
    for key, raw in db.all_settings_with_prefix(prefix):
        stored = db.json_value(raw, {})
        sym = key[len(prefix):]
        ages[sym] = stored.get("ts") or 0
        scale_due = figure_scale.page_due(stored.get("facts"))                 # ov252: and shown without the wrong year until then
        facts = old_quarters.facts(figure_scale.facts_checked(stored.get("facts") or {}))
        versions.append({"v": facts.get("v"), "not_company": facts.get("not_company"), "no_numbers": facts.get("no_numbers")} if facts else None)
        # built again first when a large company's (see Indexer._due): nothing stored, or a page from before the facts
        # it shows now (every class of shares counted, one P/E: R7V-001, R7V-002; India's yield from its own dividends
        # list: R8O-001)
        # ...or a page whose table is a year behind the company's newest annual report (R10V-002: Dr. Reddy's and Caledonia
        # kept a table to the report before the last one, as long as nobody opened the page)
        # (a page still behind after a build that came after its report was out waits a week, R12-006: see behind_due)
        due = stock_pages.behind_due(facts, ages[sym], started) or stock_pages.filing_due(marks.get(sym), ages[sym], started)
        # r581: a bank's or insurer's page with its net profit above its revenue (built before the sector schema) is built again first,
        # at most once in a FRESH period (a source that still gives the same line is not asked again and again)
        due = due or (stock_pages.financial_mismatch(facts) and started - (ages[sym] or 0) >= stock_pages.FRESH)
        due = due or scale_due and started - (ages[sym] or 0) >= stock_pages.FRESH
        # r60b: a US financial filer's page built before its revenue's lines were kept is built again (once: the build keeps the key)
        due = due or (stock_pages.basis_missing(facts) and started - (ages[sym] or 0) >= stock_pages.FRESH)
        # e78: a US page whose revenue is below its net profit, built before the principal revenue line was read: built again (once)
        # (Release 261: a company of refigured's list in its own turn below, a bounded number a run)
        behind = stock_pages.revenue_part_due(facts) and started - (ages[sym] or 0) >= stock_pages.UNREAD_FRESH
        if behind and refigured.lines(facts):
            again[sym] = _num(facts.get("market_cap")) or 0.0
        due = due or behind and sym not in again
        # a US page whose P/E is on the year though the company files quarters, built before they were read whole: built again (once)
        due = due or (stock_pages.eps_rule_due(facts) and started - (ages[sym] or 0) >= stock_pages.UNREAD_FRESH)
        # LIVE15A-016: an Indian page built before today's share-count rules (TCS ₹8.49 lakh cr on the source's count): built again (once)
        due = due or (stock_pages.cap_rule_due(facts) and started - (ages[sym] or 0) >= stock_pages.UNREAD_FRESH)
        # an Indian page whose range and trend still count a business split off within the year as a fall (demergers.level): built again (once)
        due = due or (stock_pages.level_due(facts) and started - (ages[sym] or 0) >= stock_pages.UNREAD_FRESH)
        # Release 236: a page built before today's rules for EBITDA (US) and capex (India): built again (once), behind the pages with stale numbers
        # round 38: and a US page whose P/B is on the year's book value, built before it was the newest quarter's
        rule = not due and (stock_pages.figure_rule_due(facts) or stock_pages.book_rule_due(facts)) and started - (ages[sym] or 0) >= stock_pages.UNREAD_FRESH
        # Release 230: a business of some size with a price and no market value (McDonald's, SBI Cards)
        # after the pages behind their company's report, before every other
        gap = rule or not due and stock_pages.cap_gap_due(facts, started - (ages[sym] or 0))
        if not facts or (facts.get("v") or 1) < stock_pages.FACTS_VERSION or due or gap:
            empty.add(sym)
            if stock_pages.has_content(facts):
                # every other company's page from before: rebuilt next, the largest first (R8V-003: Toyota's, Infosys's
                # and Itaú's pages were a year behind hours after the fix went live, rebuilt only when the ration allowed)
                # (a table a year behind its company's newest report goes before them all: its numbers are the stale ones)
                old[sym] = (_num(facts.get("market_cap")) or 0.0) + (BEHIND_FIRST if due else BEHIND_FIRST / 2 if gap else 0.0)
        if stock_pages.sitemap_ok(facts):        # never a page whose build couldn't tell a fund from a company (R12-013)
            shown.append(sym)
            prints[sym] = (stock_pages.content_print(facts), stock_pages.first_day(facts, ages[sym]))
            if region == "IN":
                from .company_subpages import letters
                got = letters(facts, facts.get("acts"))
                if got:
                    subs[sym] = got
            closes[sym] = facts.get("price_at")
            if stock_pages.full_figures(facts):  # speed175: listed first in the sitemap, the largest first
                full.append((-(stock_pages.shown_cap(facts) or 0.0), sym))
        r = row(region, sym, stored.get("facts") or {})
        if r:
            if region == "IN":
                r["insider_buy_at"] = bought.get(sym)
            rows.append(r)
    turn = refigured.first(again)
    for i, sym in enumerate(turn):
        empty.add(sym)
        old[sym] = BEHIND_FIRST * 2 - i          # in this order, ahead of the other old pages
    if again:
        print("screens:", len(again), "US pages wait to be built with today's rules for sales and profit;", len(turn), "are next")
    newest = stock_pages.newest_day(closes.values())
    stale = {s for s, d in closes.items() if stock_pages.price_stale({"price_at": d}, newest)}
    if stale:                                    # seo102: untraded a month: noindex, so not in the sitemap or the directory
        shown = [s for s in shown if s not in stale]
        prints = {s: v for s, v in prints.items() if s not in stale}
        full = [x for x in full if x[1] not in stale]
    rows.sort(key=lambda r: (r["name"].lower(), r["symbol"]))
    if region == "US":
        with_us_red(rows)
    else:
        rows = with_ranks(one_per_company(rows, stock_pages.nse_twins()))
    index = {"region": region, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": rows}
    if region == "IN":              # the first day the purchase dates above cover (RC3M-009)
        index["insider_from"] = deals.buys().get("from")
    if store:
        db.set_setting(INDEX_KEY + region, json.dumps(index))
        with _mem_lock:
            _mem.pop(region, None)
            _changed(region)
            # the pages built before this gathering began are in it now; those built while it ran stay on top of it
            _built[region] = {s: v for s, v in (_built.get(region) or {}).items() if v[0] >= started}
            _priced[region] = {s: v for s, v in (_priced.get(region) or {}).items() if v[0] >= started}
        # which stored pages have something to show, for the sitemaps: a page with no price and no numbers is noindex,
        # so it isn't listed (R7V-007)
        listed_now = set(shown)
        try:
            db.set_setting(stock_pages.BUILT_KEY + region, json.dumps({"at": index["at"], "pages": sorted(ages), "shown": sorted(shown),
                                                                       "full": [sym for _, sym in sorted(full)],
                                                                       **({"subs": {k: v for k, v in subs.items() if k in listed_now}} if subs else {})}))
        except Exception as e:
            print("screens: could not save the built pages list", region, str(e)[:120])
        # seo102: the day each listed page's reported content last changed, for the sitemap's lastmod
        try:
            stock_pages.note_content(region, prints)
        except Exception as e:
            print("screens: could not note the pages' changes", region, str(e)[:120])
        # how far the pages are rebuilt to the facts a page shows now, for Admin (stock_pages.rebuild_progress)
        try:
            db.set_setting(stock_pages.REBUILD_KEY + region, json.dumps({"at": index["at"], "pages": len(ages), **stock_pages.rebuild_counts(versions)}))
        except Exception as e:
            print("screens: could not save the rebuild count", region, str(e)[:120])
    index["_ages"], index["_empty"], index["_old"] = ages, empty, old
    return index


_mem: dict[str, tuple[float, dict]] = {}
_mem_lock = threading.Lock()
# mem100: bumped whenever a market's index in memory is replaced or a row of it changed in place (a page's new close, a page built), so
# what is worked out from the index once (stock_pages._sized: the market's companies by checked value, on every company page) is worked
# out again then, and only then
_version: dict[str, int] = {}


def with_moves(region: str, rows: list[dict]) -> list[dict]:
    """Release 241: each row with the changes over a month, three months and a year and the last day's volume against its average, from the
    rows the daily breadth run keeps for the heatmap (one stored read; no price source). None where it keeps none for a stock."""
    try:
        from . import heatmap
        got, at = heatmap.load(region).get("stocks") or {}, heatmap.PERIODS
    except Exception as e:
        print("screens: no price changes:", region, str(e)[:120])
        got, at = {}, ()
    for r in rows:
        h = got.get(r["symbol"])
        vol, avg = (_num(h[-2]), _num(h[-1])) if h else (None, None)
        r.update({f"chg_{p}": _num(h[1 + at.index(p)]) if h else None for p in ("1m", "3m", "1y")}, vol_x=round(vol / avg, 2) if vol is not None and avg else None)
    return rows


def _changed(region: str) -> None:
    """The market's index in memory was replaced, or a row of it changed: what was worked out from it is let go now (mem253: five stores each
    kept the rows of the index they last read, so a market whose index had been read again held up to six whole copies of it)."""
    _version[region] = _version.get(region, 0) + 1
    memguard.let_go("screens index", region)


def version(region: str) -> int:
    return _version.get(region, 0)


def load_index(region: str) -> dict:
    """The market's index: from memory, else storage. Empty (no rows) before the first build."""
    with _mem_lock:
        hit = _mem.get(region)
        if hit and time.time() - hit[0] < MEMORY:
            return hit[1]
        # speed175: a request (a crawled company page: its peers, its rank) is never the one that reads the whole index again when its ten
        # minutes are over (7 MB of rows, read and ranked: 0.3 s and more of a page): it is answered from the copy there is while one thread
        # reads it again behind it. A job, and anyone with no copy at all, reads it as before.
        if hit and db.in_request() and _reread(region):
            return hit[1]
    return _read_index(region)


def held(region: str) -> bool:
    """Whether the market's index is in memory, however old."""
    with _mem_lock:
        return region in _mem


_rereading: set = set()


def _reread(region: str) -> bool:
    """speed175: start the one background read of the market's index (call with _mem_lock held); False when no thread could be started."""
    if region in _rereading:
        return True
    _rereading.add(region)

    def run():
        try:
            _read_index(region)
            stock_pages._sized_view(region)          # the company pages' list by size worked out here too, not by the next page
        except Exception as e:
            print("screens: index not read again:", region, str(e)[:120])
        finally:
            with _mem_lock:
                _rereading.discard(region)
    try:
        threading.Thread(target=run, daemon=True, name="screens-index").start()
    except RuntimeError:
        _rereading.discard(region)
        return False
    return True


SAID_ONCE = ("sector", "division", "industry", "price_at", "sales_year", "sales_unit", "q_of", "report_currency")
AT_READ = ("red_flags", "chg_1m", "chg_3m", "chg_1y", "vol_x")        # a row's figures put in when the index is read, from other stored lists


def _still(region: str, read: str, twins: dict) -> dict | None:
    """mem253: the index in memory, when the stored one is still the text it was read from: only the figures put in at a read (AT_READ) are read
    again, in place, and what was worked out from the index stands unless one of them changed. Every ten minutes a market's whole index was read
    and parsed into new rows beside the old ones, the same figures almost every time. None: read it whole."""
    with _mem_lock:
        hit = _mem.get(region)
    if not hit or hit[1].get("_read") != (read, twins):
        return None
    rows = hit[1]["rows"]
    if not all("vol_x" in r and "red_flags" in r for r in rows):         # a row of a page built since: it has no such figures yet
        return None
    was = [tuple(r[k] for k in AT_READ) for r in rows]
    if region == "US":
        with_us_red(rows)
    with_moves(region, rows)
    with _mem_lock:
        now = _mem.get(region)
        if now is None or now[1] is not hit[1]:                          # gathered again, or a page's row taken in, meanwhile
            return None
        _mem[region] = (time.time(), hit[1])
        if was != [tuple(r[k] for k in AT_READ) for r in rows]:
            _changed(region)
    return hit[1]


_index_reads: dict = {}          # market -> the lock one whole read of its index holds


def _read_index(region: str) -> dict:
    """The market's index read from storage into memory. speed260: one read at a time: a theme's page asks for its companies, its figures and its
    prices at once, and right after a start each of them read and parsed the same whole index beside the others; now the first does and the
    others take what it read."""
    asked = time.time()
    with _mem_lock:
        turn = _index_reads.setdefault(region, threading.RLock())
    with turn:
        with _mem_lock:
            hit = _mem.get(region)
        if hit and hit[0] > asked:               # read while this one waited
            return hit[1]
        return _read_index_now(region)


def _read_index_now(region: str) -> dict:
    try:
        raw = db.get_setting(INDEX_KEY + region)
        read = hashlib.blake2b(str(raw or "").encode("utf-8", "replace"), digest_size=16).hexdigest()
    except Exception:            # storage down: an empty index, tried again next time
        return {"region": region, "at": None, "rows": []}
    twins = {} if region == "US" else stock_pages.nse_twins()
    if (same := _still(region, read, twins)) is not None:
        return same
    index = db.json_value(raw, {})
    raw = None
    kept = {"insider_from": index["insider_from"]} if "insider_from" in index else {}      # RC3M-009
    index = {"region": region, "at": index.get("at"), "rows": [r for r in index.get("rows") or [] if isinstance(r, dict) and r.get("symbol")], **kept,
             "_read": (read, twins)}
    for r in index["rows"]:                      # mem253: the few hundred sectors, industries and days said once in memory, not once a company
        for k in SAID_ONCE:
            if type(v := r.get(k)) is str:
                r[k] = sys.intern(v)
    if region == "US":
        with_us_red(index["rows"])               # always the newest stored count, whenever the index was built
    else:                                        # an index stored before: each company once, ranked by size
        index["rows"] = with_ranks(one_per_company(index["rows"], twins))
    with_moves(region, index["rows"])
    with _mem_lock:
        index = _with_prices(region, _with_built(region, index))
        _mem[region] = (time.time(), index)
        _changed(region)
    return index


_CLOSES: dict = memguard.goes_with("screens index", {})          # region -> (the index's rows it was made from, their mark, the rows of close_rows)


def close_rows(region: str) -> list[dict]:
    """The index's rows for whoever names the close a figure stands on (a theme, a comparison, a deck, a table of peers): the rows themselves, and one
    priced at a last trade (`price_last`) with no day, since no close is its (ov r43: one such company made a theme say "prices of 28 Oct" at 11:00
    that day). Made once for the index as it is; read it, never change it."""
    rows = load_index(region).get("rows") or []
    if not any(r.get("price_last") for r in rows):
        return rows
    mark, hit = (version(region), len(rows)), _CLOSES.get(region)
    if hit is not None and hit[0] is rows and hit[1] == mark:
        return hit[2]
    got = [without_day(r) for r in rows]
    if version(region) == mark[0]:
        _CLOSES[region] = (rows, mark, got)
    return got


def without_day(r: dict) -> dict:
    """A row priced at a last trade, with no day of a close; any other as it is."""
    return {**r, "price_at": None} if r.get("price_last") else r


def as_of(index: dict) -> str | None:
    """When the index's prices are from: the latest close any company in it shows, else when it was built."""
    days = [r["price_at"] for r in index.get("rows") or [] if r.get("price_at")]
    return max(days) if days else index.get("at")


STALE_DAYS = 3           # a close older than the newest by more days than this (a weekend is 3) is one stock's data gap, not the list's date


def _day_gap(newer: str, older: str) -> int:
    from datetime import date as _d
    return (_d.fromisoformat(newer[:10]) - _d.fromisoformat(older[:10])).days


def rows_as_of(rows: list[dict], fallback: str | None) -> tuple[str | None, str | None]:
    """(oldest, newest) price day among the rows a screen shows: the header says the oldest, so it never claims a newer
    close than a row has (R7O-004: "Prices as of 8 Oct" above 7 Oct closes). A close more than STALE_DAYS older than the
    newest is one stock's data gap (R10O-012: "Oldest close 2 Oct" above rows that all said 8 Oct): `stale_rows` names
    it, and it is left out of the oldest."""
    days = sorted({str(r["price_at"])[:10] for r in rows if r.get("price_at")})
    if not days:
        return (fallback, fallback)
    return ([d for d in days if _day_gap(days[-1], d) <= STALE_DAYS][0], days[-1])


def stale_rows(rows: list[dict]) -> list[dict]:
    """The rows whose close is more than STALE_DAYS older than the newest among them, as {symbol, name, price_at}."""
    days = [str(r["price_at"])[:10] for r in rows if r.get("price_at")]
    if not days:
        return []
    newest = max(days)
    return [{"symbol": r["symbol"], "name": r.get("name"), "price_at": str(r["price_at"])[:10]}
            for r in rows if r.get("price_at") and r.get("symbol") and _day_gap(newest, str(r["price_at"])) > STALE_DAYS]


# ---------- the conditions ----------
def clean(region, filters) -> dict:
    """A screen's conditions, checked: raises ScreenError with a plain reason when one doesn't make sense."""
    region = str(region or "").upper()
    if region not in REGIONS:
        raise ScreenError("Screens cover India (IN) and US companies.")
    if filters is None:
        filters = {}
    if not isinstance(filters, dict):
        raise ScreenError("Those filters didn't arrive in a form StratLab can read.")
    out: dict = {"sector": [], "cap": [], "stage": [], "red_flags": None, "insider_buy": None, "insider_days": INSIDER_DAYS,
                 "surveillance": None, "surv_lists": [], "ranges": {}}
    sectors = filters.get("sector") or []
    if not isinstance(sectors, list) or len(sectors) > MAX_SECTORS or not all(isinstance(s, str) and 0 < len(s) <= 80 for s in sectors):
        raise ScreenError("Pick sectors from the list.")
    out["sector"] = sorted(set(sectors))
    caps = filters.get("cap") or []
    if not isinstance(caps, list) or not all(isinstance(c, str) and c in CAP_BANDS[region] for c in caps):
        raise ScreenError("Pick company sizes from the list.")
    out["cap"] = [c for c in CAP_BANDS[region] if c in caps]
    stages = filters.get("stage") or []
    if not isinstance(stages, list) or not all(_num(s) is not None and int(s) == s and int(s) in STAGES for s in stages):
        raise ScreenError("Pick Stage 1, 2, 3 or 4.")
    out["stage"] = sorted({int(s) for s in stages})
    red = filters.get("red_flags")
    if red not in (None, "", "any", "yes", "no"):
        raise ScreenError("Recent red-flag filings: choose yes, no or either.")
    out["red_flags"] = red if red in ("yes", "no") else None
    bought, days = filters.get("insider_buy"), filters.get("insider_days")
    if bought not in (None, "", "any", "yes", "no"):
        raise ScreenError("Promoter or insider bought: choose yes, no or either.")
    if days not in (None, "") and (isinstance(days, bool) or not isinstance(days, (int, float)) or not 1 <= days <= max(deals.SCREEN_DAYS) or int(days) != days):
        raise ScreenError(f"Promoter or insider bought: give a whole number of days, 1 to {max(deals.SCREEN_DAYS)}.")
    out["insider_buy"] = bought if bought in ("yes", "no") and region == "IN" else None
    out["insider_days"] = int(days) if days not in (None, "") else INSIDER_DAYS
    surv, lists = filters.get("surveillance"), filters.get("surv_lists")
    if surv not in (None, "", "any", "on", "off"):
        raise ScreenError("Exchange surveillance: choose on a list, on none, or either.")
    if lists not in (None, "") and (not isinstance(lists, list) or not all(isinstance(x, str) and x in surveillance.FAMILIES for x in lists)):
        raise ScreenError("Exchange surveillance: pick lists from the choices.")
    out["surveillance"] = surv if surv in ("on", "off") and region == "IN" else None
    out["surv_lists"] = [x for x in surveillance.FAMILIES if x in (lists or [])] if out["surveillance"] else []
    ranges = filters.get("ranges")
    ranges = {} if ranges is None else ranges
    if not isinstance(ranges, dict):
        raise ScreenError("Those number filters didn't arrive in a form StratLab can read.")
    for k, v in ranges.items():
        if not measure(k):
            raise ScreenError("One of the number filters isn't one StratLab knows.")
        if not isinstance(v, dict):
            raise ScreenError(f"{measure(k)[0]}: enter a lowest and highest value, or leave them empty.")
        lo, hi = v.get("min"), v.get("max")
        bounds = []
        for b in (lo, hi):
            if b is None or b == "":
                bounds.append(None)
                continue
            n = _num(b)
            if n is None or isinstance(b, str) or abs(n) > LIMIT_NUM:
                raise ScreenError(f"{measure(k)[0]}: enter plain numbers.")
            bounds.append(n)
        if bounds[0] is not None and bounds[1] is not None and bounds[0] > bounds[1]:
            raise ScreenError(f"{measure(k)[0]}: the lowest value is above the highest.")
        if bounds != [None, None] and (region == "IN" or k not in INDIA_RANGES):
            out["ranges"][k] = {"min": bounds[0], "max": bounds[1]}
    return out


def _in_band(region: str, r: dict, bands: list[str]) -> bool:
    if region == "IN":                       # by rank in market value (load_index numbers them)
        rank = r.get("cap_rank")
        return rank is not None and any(CAP_BANDS[region][b][1] <= rank and (CAP_BANDS[region][b][2] is None or rank <= CAP_BANDS[region][b][2])
                                        for b in bands)
    cap = _num(r.get("market_cap"))
    if cap is None:
        return False
    for b in bands:
        _, lo, hi = CAP_BANDS[region][b]
        if (lo is None or cap >= lo) and (hi is None or cap < hi):
            return True
    return False


_NAME_WORDS = re.compile(r"\b(ltd|limited|the)\b|[^a-z0-9]+")


def one_per_company(rows: list[dict], twins: dict[str, str] | None = None) -> list[dict]:
    """Each company once: a company on both exchanges has a page under its NSE symbol and one under its BSE code
    (3B Films: 3BFILMS at Rs14.00 and 544412 at Rs13.33), and the NSE one is kept. A BSE code row goes when `twins` names
    its NSE symbol, or when an NSE row has the same name."""
    twins = twins or {}
    nse = {r["symbol"] for r in rows if not r["symbol"].isdigit()}
    names = {_NAME_WORDS.sub(" ", r["name"].lower()).strip() for r in rows if not r["symbol"].isdigit()}
    keep = []
    for r in rows:
        if r["symbol"].isdigit() and (twins.get(r["symbol"]) in nse or _NAME_WORDS.sub(" ", r["name"].lower()).strip() in names):
            continue
        if not r["symbol"].isdigit() and twins.get(r["symbol"]) in nse and twins[r["symbol"]] != r["symbol"]:
            continue                     # a BSE page symbol of a company NSE lists too (DK-025)
        keep.append(r)
    return keep


def with_ranks(rows: list[dict]) -> list[dict]:
    """Each row with its rank in market value (1 the largest), for India's size bands."""
    ranked = sorted((r for r in rows if _num(r.get("market_cap"))), key=lambda r: -_num(r["market_cap"]))
    for n, r in enumerate(ranked, 1):
        r["cap_rank"] = n
    return rows


_LIVE = object()


def insider_cover(region: str, index: dict) -> str | None:
    """The first day the stored promoter and insider purchases cover, as the index was built with them (RC3M-009), else
    the day they cover now (an index built before it was kept). None when none are stored (or not India)."""
    if region != "IN":
        return None
    return index["insider_from"] if "insider_from" in index else deals.buys().get("from")


def insider_cut(f: dict) -> str:
    """The first day of the window "bought in the last N days" asks about."""
    return (deals.ist_now().date() - timedelta(days=f.get("insider_days") or INSIDER_DAYS)).isoformat()


def insider_note(f: dict, cover: str | None) -> str | None:
    """Said when the purchases stored don't reach back over the whole window picked (RC3M-009): a company with none stored
    may have bought before the first stored day, so "no promoter or insider bought" can't be told for any company."""
    if not f.get("insider_buy") or (cover is not None and cover <= insider_cut(f)):
        return None
    days = f.get("insider_days") or INSIDER_DAYS
    since = f"are stored only from {fmt_day(cover)}" if cover else "aren't stored yet"
    if f["insider_buy"] == "no":
        return (f"Promoter and insider purchases {since}, which is less than the last {days} days, so no company can be shown "
                "as having had none in that time. Pick a shorter period.")
    return (f"Promoter and insider purchases {since}, which is less than the last {days} days: a purchase from before then "
            "is not in this list.")


def fmt_day(d: str) -> str:
    return date.fromisoformat(d).strftime("%-d %b %Y")


def matches(region: str, r: dict, f: dict, cover=_LIVE) -> bool:
    """The company meets every condition. A number the company doesn't report never meets a condition on it. `cover`: the
    first day of the stored promoter and insider purchases (insider_cover); with a window longer than that, nobody meets
    "no promoter or insider bought" (RC3M-009), as a purchase before the first stored day can't be ruled out."""
    if f["sector"] and r.get("sector") not in f["sector"] and not (r.get("division") and r["division"] in f["sector"]):
        return False         # us149: a US screen saved on an SIC division (before the industry groups) still finds its companies
    if f["cap"] and not _in_band(region, r, f["cap"]):
        return False
    if f["stage"] and r.get("stage") not in f["stage"]:
        return False
    if f["red_flags"]:
        n = r.get("red_flags")
        if n is None or (f["red_flags"] == "yes") != (n > 0):
            return False
    if f.get("insider_buy"):
        cut = insider_cut(f)
        if cover is _LIVE:
            cover = deals.buys().get("from")
        if f["insider_buy"] == "no" and (cover is None or cover > cut):
            return False
        if (f["insider_buy"] == "yes") != (str(r.get("insider_buy_at") or "") >= cut):
            return False
    if f.get("surveillance"):
        if (f["surveillance"] == "on") != surveillance.on_family(r["symbol"], f.get("surv_lists")):
            return False
    for k, b in f["ranges"].items():
        v = _num(r.get(k))
        if v is None or (b["min"] is not None and v < b["min"]) or (b["max"] is not None and v > b["max"]):
            return False
    return True


def run(region: str, filters: dict, sort: str = "market_cap", desc: bool | None = None, limit: int = 100, offset: int = 0,
        index: dict | None = None, points: list[str] | None = None, periods: list[str] | None = None) -> dict:
    """The companies that meet the conditions, sorted by the column picked (the largest market value first by
    default). Companies without a value in the sort column come last, whichever way it's sorted. `periods`: price changes
    over the reader's own periods to show as columns too, whether or not a condition is set on them."""
    f = clean(region, filters)
    region = region.upper()
    if desc is None:                     # unsaid: market value from the largest, anything else from the lowest or A
        desc = sort == "market_cap"
    if sort not in COLUMNS and not period(sort):
        raise ScreenError("Sort by one of the table's columns.")
    index = index or load_index(region)
    cover = insider_cover(region, index)
    own = own_moves(region, [*f["ranges"], sort, *(points or []), *(periods or [])])
    every = with_own(index["rows"], own)
    hit = [r for r in every if matches(region, r, f, cover)]
    flags = surveillance.snapshot()["flags"] if region == "IN" else {}
    text = sort in ("name", "symbol", "sector")
    have = [r for r in hit if r.get(sort) is not None]
    rest = sorted((r for r in hit if r.get(sort) is None), key=lambda r: r["name"].lower())
    have.sort(key=lambda r: r["name"].lower())                       # ties stay alphabetical either way
    have.sort(key=(lambda r: str(r[sort]).lower()) if text else (lambda r: r[sort]), reverse=bool(desc))
    rows = have + rest
    limit, offset = max(1, min(MAX_ROWS, int(limit or 100))), max(0, int(offset or 0))
    page = [_shown(region, r, flags) for r in rows[offset:offset + limit]]
    oldest, newest = rows_as_of(page, as_of(index))
    return {"region": region, "filters": f, "sort": sort, "desc": bool(desc), "total": len(rows), "offset": offset,
            "rows": page, "indexed": len(index["rows"]), "as_of": oldest, "as_of_newest": newest, "stale": stale_rows(page), "index_at": index.get("at"),
            "no_value": no_value(region, every, f, cover) if offset == 0 else {}, "insider_note": insider_note(f, cover),
            **({"periods": {k: [m["from"], m["to"]] for k, m in own.items()}} if own else {}), **({"points": plotted(rows, points)} if points and offset == 0 else {})}


def plotted(rows: list[dict], points: list[str]) -> dict:
    """Release 241: the matches as the picture draws them, the largest MAX_POINTS by market value: {"columns", "rows": [[symbol, name, sector,
    market value, one value a column asked for]], "of"}: every match, not only the table's page of them, in one short list."""
    cols = [c for c in dict.fromkeys(points) if c in PLOTS or period(c)][:4]
    if not cols:
        raise ScreenError("Pick what the picture shows from its lists.")
    big = sorted(rows, key=lambda r: (-(_num(r.get("market_cap")) or 0.0), r["name"].lower()))[:MAX_POINTS]
    return {"columns": cols, "of": len(rows), "rows": [[r["symbol"], r["name"], r.get("sector"), _num(r.get("market_cap")), *(_num(r.get(c)) for c in cols)] for r in big]}


_spreads: dict[str, tuple[int, dict]] = {}


def _nice(v: float, up: bool) -> float:
    """v moved outward to a round figure (two digits), so a slider's end reads as one."""
    if not v:
        return 0.0
    step = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return float(f"{(math.ceil if up else math.floor)(round(v / step, 6)) * step:.6g}")


def _bins(vals: list[float], log: bool) -> dict | None:
    """One measure's bars, from its values in order: round ends outside the middle 96% of them, one past an end counted in the bar at it."""
    if len(vals) < 2:
        return None
    lo, hi = _nice(vals[int(0.02 * (len(vals) - 1))], False), _nice(vals[math.ceil(0.98 * (len(vals) - 1))], True)
    if hi <= lo:
        return None
    g = math.log if log else float
    a, z, bins = g(lo), g(hi), [0] * SPREAD_BINS
    for v in vals:
        bins[max(0, min(SPREAD_BINS - 1, int((g(min(max(v, lo), hi)) - a) / (z - a) * SPREAD_BINS)))] += 1
    return {"lo": lo, "hi": hi, "log": log, "bins": bins, "n": len(vals)}


def spread(region: str, periods: list[str] | None = None) -> dict:
    """Release 241: where every company sits on each number filter, for the sliders: {"measures": {id: {"lo", "hi", "log", "bins", "n"}}}, worked out
    once for each state of the index; with the reader's own `periods` beside them."""
    region = region.upper() if str(region).upper() in REGIONS else "IN"
    index, at = load_index(region), version(region)
    hit = _spreads.get(region)
    if not hit or hit[0] != at:
        out = {}
        for k in RANGES:
            if region != "IN" and k in INDIA_RANGES:
                continue
            log = k in LOG_SPREAD
            if got := _bins(sorted(v for v in (_num(r.get(k)) for r in index["rows"]) if v is not None and (v > 0 or not log)), log):
                out[k] = got
        hit = _spreads[region] = (at, {"region": region, "indexed": len(index["rows"]), "measures": out})
    own = own_moves(region, periods or [])
    if not own:
        return hit[1]
    here = [r["symbol"] for r in index["rows"]]
    more = {k: _bins(sorted(v for s in here if (v := m["stocks"].get(s)) is not None), False) for k, m in own.items()}
    return {**hit[1], "measures": {**hit[1]["measures"], **{k: b for k, b in more.items() if b}}}


def no_value(region: str, rows: list[dict], f: dict, cover=_LIVE) -> dict[str, int]:
    """For each number or Stage condition, how many companies meet every other condition but have no value for this one,
    so are left out by it (DE-009: TCS and INFY, with no Stage worked out, dropped from a Stage 1 screen without a word).
    {column: count}, only the ones above zero."""
    out = {}
    for k in (["stage"] if f["stage"] else []) + list(f["ranges"]):
        rest = {**f, "stage": [] if k == "stage" else f["stage"], "ranges": {x: b for x, b in f["ranges"].items() if x != k}}
        n = sum(1 for r in rows if _num(r.get(k)) is None and matches(region, r, rest, cover))
        if n:
            out[k] = n
    return out


# the ready screens on the Screener's page (the redesign, 30 Dec 2026): plain filters a reader starts from and changes, never a pick. The words are the page's
READY = (("growing", {"ranges": {"sales_cagr_3y": {"min": 15}, "debt_equity": {"max": 0.5}}}),
         ("dividend", {"ranges": {"div_yield": {"min": 2}}}),
         ("returns", {"ranges": {"roce": {"min": 20}}}),
         ("cheap", {"ranges": {"pe": {"max": 15}}}),                      # a company with a loss has no P/E, so it never meets this
         ("high", {"ranges": {"from_high": {"min": -5}}}),
         ("clean", {"red_flags": "no"}))
_ready: dict = {}


def ready(region: str) -> dict:
    """Each ready screen's filters and how many companies meet them now: counted once for each reading of the index, then kept."""
    region = region.upper() if str(region).upper() in REGIONS else "IN"
    index = load_index(region)
    key = (version(region), index.get("at"), len(index["rows"]))
    kept = _ready.get(region)
    if not kept or kept[0] != key:
        out = []
        for sid, filters in READY:
            f = clean(region, filters)
            out.append({"id": sid, "filters": f, "count": sum(1 for r in index["rows"] if matches(region, r, f))})
        kept = _ready[region] = (key, out)
    return {"region": region, "indexed": len(index["rows"]), "screens": kept[1]}


def _shown(region: str, r: dict, flags: dict) -> dict:
    """One row as the table shows it, with the stock's surveillance flags today (India)."""
    out = {k: v for k, v in r.items() if k not in ("built_at", "cap_rank")}
    if region == "IN":
        out["surveillance"] = flags.get(r["symbol"], [])
    return out


def meta(region: str) -> dict:
    """What the filters offer in a market: the sectors in the index, the size bands and every label's help."""
    region = region.upper() if str(region).upper() in REGIONS else "IN"
    from . import heatmap
    index = load_index(region)
    return {"region": region, "sectors": sorted({r["sector"] for r in index["rows"] if r.get("sector")}),
            "cap": [{"id": k, "label": v[0]} for k, v in CAP_BANDS[region].items()],
            "stages": [{"id": k, "label": v} for k, v in STAGES.items()],
            "ranges": [{"id": k, "label": v[0], "unit": v[1], "help": v[2]} for k, v in RANGES.items() if region == "IN" or k not in INDIA_RANGES],
            "help": {**HELP, "sector": SECTOR_HELP_US} if region == "US" else HELP, "red_flags": True, "columns": list(COLUMNS),
            "periods": heatmap.load(region).get("held"),
            "insider": {"days": list(deals.SCREEN_DAYS), "default": INSIDER_DAYS, "from": deals.buys().get("from")} if region == "IN" else None,
            "surveillance": {"lists": [{"id": k, "label": v} for k, v in surveillance.FAMILY_NAME.items()]} if region == "IN" else None,
            "indexed": len(index["rows"]), "as_of": as_of(index), "index_at": index.get("at")}


def describe(region: str, f: dict) -> list[str]:
    """The conditions in words: "Sector: Energy", "P/E between 5 and 20"."""
    out = []
    if f["sector"]:
        out.append(("Industry: " if region == "US" else "Sector: ") + ", ".join(f["sector"]))
    if f["cap"]:
        out.append("Size: " + ", ".join(CAP_BANDS[region][c][0].split(" (")[0] for c in f["cap"]))
    for k, b in f["ranges"].items():
        label, unit, _ = measure(k)
        def n(x, unit=unit):
            if unit == "cap":                # Release 241: "Market value at least ₹20,000 crore"
                return f"₹{x:,.0f} crore" if region == "IN" else f"${x:,.0f} million"
            return f"{x:g}{'%' if unit == '%' else ''}"
        if b["min"] is not None and b["max"] is not None:
            out.append(f"{label} between {n(b['min'])} and {n(b['max'])}")
        elif b["min"] is not None:
            out.append(f"{label} at least {n(b['min'])}")
        else:
            out.append(f"{label} at most {n(b['max'])}")
    if f["stage"]:
        out.append("Stage " + " or ".join(str(s) for s in f["stage"]))
    if f.get("insider_buy"):
        days = f.get("insider_days") or INSIDER_DAYS
        out.append(f"A promoter or insider bought on the open market in the last {days} days" if f["insider_buy"] == "yes"
                   else f"No promoter or insider bought on the open market in the last {days} days")
    if f.get("surveillance"):
        names = " or ".join(surveillance.FAMILY_NAME[x] for x in f.get("surv_lists") or []) or "any exchange surveillance list"
        out.append(f"On {names}" if f["surveillance"] == "on" else f"Not on {names}")
    if f["red_flags"]:
        out.append("Red-flag filings in the last 3 months" if f["red_flags"] == "yes" else "No red-flag filings in the last 3 months")
    return out


# ---------- saved screens ----------
_lock = threading.Lock()
_ID = re.compile(r"^[0-9a-f]{6,24}\Z")


def _read(uid: str) -> dict:
    try:
        row_ = db.json_value(db.get_setting(KEY + uid), {})
    except Exception:
        row_ = {}
    items = row_.get("items")
    row_["items"] = [s for s in items if isinstance(s, dict) and s.get("id")] if isinstance(items, list) else []
    row_["sent"] = row_.get("sent") if isinstance(row_.get("sent"), list) else []
    row_["uid"] = uid
    return row_


def _write(uid: str, row_: dict) -> None:
    db.set_setting(KEY + uid, json.dumps(row_))


def items(uid: str) -> list[dict]:
    return _read(uid)["items"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_saved(req: dict) -> dict:
    name = re.sub(r"\s+", " ", str(req.get("name") or "")).strip()[:MAX_NAME]
    if not name:
        raise ScreenError("Give the screen a name.")
    region = str(req.get("region") or "").upper()
    f = clean(region, req.get("filters"))
    sort = req.get("sort") or "name"
    if sort not in COLUMNS and not period(sort):
        raise ScreenError("Sort by one of the table's columns.")
    return {"name": name, "region": region, "filters": f, "sort": sort, "desc": bool(req.get("desc")), "notify": bool(req.get("notify"))}


def _symbols(region: str, f: dict) -> list[str]:
    index = load_index(region)
    cover = insider_cover(region, index)
    return sorted(r["symbol"] for r in with_own(index["rows"], own_moves(region, f["ranges"])) if matches(region, r, f, cover))


def save(uid: str, req: dict, limit: int, sid: str | None = None) -> dict | None:
    """Add a screen (or change one, when `sid` is given; None if it's gone). The companies matching now are noted,
    so the weekly note only lists the ones that match later."""
    s = _clean_saved(req)
    with _lock:
        row_ = _read(uid)
        if sid:
            old = next((x for x in row_["items"] if x["id"] == sid), None)
            if not old:
                return None
            changed = old.get("filters") != s["filters"] or old.get("region") != s["region"]
            old.update(s, updated_at=_now())
            if changed:
                old["matched"] = _symbols(s["region"], s["filters"])
            _write(uid, row_)
            return old
        # LIVE10B-019: the same name, market and conditions again is refused in words, not saved as a twin chip beside the first
        same = next((x for x in row_["items"] if str(x.get("name") or "").strip().lower() == str(s.get("name") or "").strip().lower()
                     and x.get("region") == s["region"] and x.get("filters") == s["filters"]), None)
        if len(row_["items"]) >= limit:
            raise LimitReached(limit)
        if same:
            raise ScreenError(f"“{same['name']}” is already saved with these conditions.")
        s.update(id=secrets.token_hex(6), created_at=_now(), updated_at=None, matched=_symbols(s["region"], s["filters"]),
                 last_sent_at=None)
        row_["items"].append(s)
        _write(uid, row_)
        return s


def delete(uid: str, sid: str) -> bool:
    with _lock:
        row_ = _read(uid)
        keep = [x for x in row_["items"] if x["id"] != sid]
        if len(keep) == len(row_["items"]):
            return False
        row_["items"] = keep
        _write(uid, row_)
    return True


def mute(uid: str) -> None:
    """Turn off every weekly note (the email's unsubscribe link)."""
    with _lock:
        row_ = _read(uid)
        if any(x.get("notify") for x in row_["items"]):
            for x in row_["items"]:
                x["notify"] = False
            _write(uid, row_)


def view(s: dict) -> dict:
    """A saved screen for the page: its conditions in words, without the stored match list."""
    return {**{k: v for k, v in s.items() if k != "matched"}, "conditions": describe(s["region"], s["filters"]),
            "matched_count": len(s.get("matched") or [])}


def valid_id(sid: str) -> bool:
    return bool(_ID.match(sid or ""))


# ---------- the weekly note ----------
def note(parts: list[tuple[dict, list[dict]]], index_as_of: str | None) -> tuple[str, str, str]:
    """(subject, text, html): for each of a user's screens, the companies that newly match it. One message a week,
    however many screens. Facts only: what matched, under which conditions, and when the numbers are from."""
    from . import email_kit as kit
    from .newsletter import write
    total = sum(len(new) for _, new in parts)
    many = f"{total} compan{'y newly matches' if total == 1 else 'ies newly match'}"
    subject = (f"StratLab: {many} your screen \u201c{parts[0][0]['name']}\u201d" if len(parts) == 1
               else f"StratLab: {many} {len(parts)} of your screens")[:150]
    when = _when(index_as_of)
    blocks = [kit.tiles([kit.Tile("New matches", str(total)), kit.Tile("Screens", str(len(parts)))])]
    for screen, new in parts:
        region, shown = screen["region"], new[:25]
        conds = "; ".join(describe(region, screen["filters"]) or ["Every company in the market"])
        rows = [kit.Row(f"{r['name']} ({r['symbol']})", url=write.stock_url(region, r["symbol"])) for r in shown]
        more = f"and {len(new) - len(shown)} more in StratLab" if len(new) > len(shown) else None
        blocks.append(kit.card(screen["name"], rows, foot=f"Conditions: {conds}" + (f". {more.capitalize()}" if more else "")))
    if when:
        blocks.append(kit.note(f"Numbers as of {when}."))
    title = f"{total} new match{'' if total == 1 else 'es'} on your screen{'' if len(parts) == 1 else 's'}"
    html, text = kit.render(
        title, blocks, kit.Footer(why="You get this weekly because you turned on emails for your saved screens.",
                                  frequency=None, unsubscribe="Turn off screen emails", manage="/research/screens",
                                  legal="These companies meet the conditions you set. Facts, not advice."),
        label="Weekly screens", date=kit.today_label(), summary="Companies that meet your screen\u2019s conditions now and didn\u2019t last week.",
        cta=("Open your screens", "/research/screens"), subject=subject)
    return subject, text, html


def _when(iso: str | None) -> str | None:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    if len(str(iso)) <= 10:
        return f"{d.day} {d:%b %Y}"
    # India time, as every other email gives its times (R6V-016: this one said UTC beside briefs in IST)
    from zoneinfo import ZoneInfo
    d = (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo("Asia/Kolkata"))
    return f"{d.day} {d:%b %Y}, {d:%H:%M} IST"


def deliver(profile: dict, subject: str, text: str, html: str) -> list[str]:
    """Email to the confirmed newsletter address (with one-click unsubscribe), and a two-line teaser by phone or
    Telegram for those who set them up. Returns the channels reached."""
    from . import alerts
    sent = []
    to = alerts.newsletter_email(profile)
    if to and alerts.email_ready() and alerts.email_confirmed(profile):
        unsub = alerts.unsubscribe_url(profile["id"], "screens")
        try:
            alerts.send_email(to, subject, text.replace("{unsubscribe_url}", unsub), html=html.replace("{unsubscribe_url}", unsub),
                              headers=alerts.list_unsubscribe_headers(profile["id"], "screens"))
            sent.append("email")
        except Exception as e:
            print("screen email failed:", str(e)[:160])
    quiet = {**profile, "alert_email": None, "email": None}          # never a second email
    try:
        sent += alerts.notify(quiet, subject, subject, url="/research/screens")
    except Exception as e:
        print("screen teaser failed:", str(e)[:160])
    return sent


def weekly(now: datetime, profile_fn, limit_fn, send=deliver) -> int:
    """For each user with a weekly note on: the companies that match their screens now and didn't last week, in one
    message, within the stock alerts' per-user message limits. A note held back by the limits leaves the screens as
    they were, so those companies are still new next week. Returns notes sent.

    A company counts as new only if it was already in the index at the last run: one the background job has only
    just gathered didn't start matching, it just wasn't known before. One user's trouble never stops the others'."""
    known = {r: _known(r) for r in REGIONS}
    sent = 0
    for key, raw in db.all_settings_with_prefix(KEY):
        uid = key[len(KEY):]
        if not any(isinstance(s, dict) and s.get("notify") for s in db.json_value(raw, {}).get("items") or []):
            continue
        try:
            sent += _weekly_one(uid, now, profile_fn, limit_fn, send, known)
        except Exception as e:
            print("screen note failed:", uid, str(e)[:160])
    for region in REGIONS:
        rows = load_index(region)["rows"]
        if rows:
            db.set_setting(KNOWN_KEY + region, json.dumps(sorted(r["symbol"] for r in rows)))
    return sent


def _known(region: str) -> set[str] | None:
    """The companies in a market's index at the last weekly run; None before the first one."""
    try:
        return {s for s in db.json_value(db.get_setting(KNOWN_KEY + region), []) if isinstance(s, str)} or None
    except Exception:            # storage down: every match counts, as before the first run
        return None


def _weekly_one(uid: str, now: datetime, profile_fn, limit_fn, send, known: dict) -> int:
    """One user's weekly note (see weekly); 1 when it went out."""
    from .stock_alerts import may_send
    profile = profile_fn(uid)
    allowed = limit_fn(profile)
    with _lock:
        row_ = _read(uid)
        if not may_send(row_["sent"], now):
            return 0
        parts, matched, at = [], {}, None
        for s in sorted(row_["items"], key=lambda x: x.get("created_at") or "")[:allowed]:   # over the plan: the oldest
            try:
                f = clean(s["region"], s.get("filters"))
            except (ScreenError, KeyError):
                continue
            index = load_index(s["region"])
            if not index["rows"]:
                continue
            cover = insider_cover(s["region"], index)
            try:
                rows = with_own(index["rows"], own_moves(s["region"], f["ranges"]))
            except ScreenError:              # its days have passed out of those held: nothing to say of it, and what matched stays
                continue
            now_match = [r for r in rows if matches(s["region"], r, f, cover)]
            before, seen = set(s.get("matched") or []), known.get(s["region"])
            matched[s["id"]] = sorted(r["symbol"] for r in now_match)
            new = [r for r in now_match if r["symbol"] not in before and (seen is None or r["symbol"] in seen)]
            if s.get("notify") and new:
                parts.append((s, new))
                at = max(filter(None, (at, as_of(index))), default=None)
        msg = note(parts, at) if parts else None
    if msg and not send(profile, *msg):
        return 0                                    # nowhere to send it: the matches stay new for next week
    with _lock:
        row_ = _read(uid)
        for s in row_["items"]:
            if s["id"] in matched:
                s["matched"] = matched[s["id"]]
                if msg and any(p["id"] == s["id"] for p, _ in parts):
                    s["last_sent_at"] = now.isoformat()
        if msg:
            row_["sent"] = [t for t in row_["sent"] if _recent(t, now)] + [now.isoformat()]
        _write(uid, row_)
    return 1 if msg else 0


def _recent(t: str, now: datetime) -> bool:
    try:
        return now - datetime.fromisoformat(t) < timedelta(days=1)
    except (ValueError, TypeError):
        return False


# ---------- the background job ----------
NIGHT_UTC = (18.5, 1.0)        # India's night, 00:00-06:30 IST
FAST_RATION = 6                # company pages built a minute in India's night and at the weekend: six times the configured ration (6: config)


def fast_window(now: datetime | None = None) -> str | None:
    """"weekend" (Saturday and Sunday in India: both markets closed), "night" (India's night) or None: the hours when few people
    open pages, so more of them are built a minute (the pages' ration, main) and the screens' indexer builds more a run."""
    now = now or datetime.now(timezone.utc)
    if (now + timedelta(hours=5, minutes=30)).weekday() >= 5:
        return "weekend"
    h = now.hour + now.minute / 60
    start, end = NIGHT_UTC
    return "night" if ((h >= start or h < end) if start > end else (start <= h < end)) else None


class Indexer:
    """Every half hour: top up a few stored company pages (through the pages' own ration), then gather every stored
    page into each market's index. `warm(region, symbol, company)` builds one page; it may raise when a source is
    busy, which only means trying again next time."""

    # India's night (00:00-06:30 IST): few people open pages, so a run builds three times as many (the owner, 14 Nov: 13,700 pages
    # rebuilt to new facts at 20 a market a run took about six days); Saturday and Sunday in India (both markets closed): all day, six
    # times as many with a shorter gap. Past the pages' per-minute ration a page is served as stored, not rebuilt, so the gap keeps the
    # indexer under the ration of these hours (FAST_RATION times the configured one) with room left for people opening pages
    NIGHT_UTC = NIGHT_UTC
    FAST_GAP = 2.0                       # night and weekend: 30 builds a minute at most, under the ration of those hours (36)
    BUSY_STOP = 3                        # busy answers in a row before a market rests till the next run
    MIN_REST = 60.0                      # seconds between runs at least
    # 31 Dec 2026: a mail to the owner said "IN DCL: Busy": one company's page whose source was busy stood as the whole job's failure, and
    # stayed so through the runs that went well. A page not built is asked for again next run and only said in the job's log (`skipped`); the
    # job has a problem when a market's figures can't be gathered, or when none of its due pages could be built for this many runs in a row
    DRY_RUNS = 6

    def __init__(self, warm=None, every: float = 1800, warm_per_run: int = 20, gap: float = 12.0, night_per_run: int | None = None):
        self.warm, self.every, self.warm_per_run, self.gap = warm, every, warm_per_run, gap
        self.night_per_run = night_per_run
        self.saved: set[str] = set()          # Release 231: the markets whose index this process has saved at a run's start
        self.status = {"last_run": None, "rows": {}, "warmed": 0, "last_error": None, "skipped": []}
        self.dry: dict[str, int] = {}         # region -> the runs in a row that built none of its due pages

    def pace(self, now: datetime | None = None) -> tuple[int, float]:
        """(pages built a run, seconds between them): more in India's night and all weekend, never more than fit in the half hour
        with the gap between them (both markets)."""
        if not self.night_per_run:
            return self.warm_per_run, self.gap
        window = fast_window(now)
        if window not in ("night", "weekend"):
            return self.warm_per_run, self.gap
        # India's night and the weekend at one pace (owner, 15 Nov: finish the rebuild by tonight): as many pages as fit in the half
        # hour with the short gap, both markets taken in turn
        gap = min(self.gap, self.FAST_GAP)
        fit = int(self.every * 0.8 / max(gap, 1.0) / max(len(REGIONS), 1))
        want = self.night_per_run * 4
        return max(self.warm_per_run, min(want, fit)), gap

    def per_run(self, now: datetime | None = None) -> int:
        return self.pace(now)[0]

    def _due(self, region: str, ages: dict, empty: set | None = None, old: dict | None = None, n: int | None = None) -> list[tuple[str, dict]]:
        """Companies to build next: those with no stored page in the sector lists and the S&P 500, then the sector
        lists' and the S&P 500's own companies whose stored page had nothing (a source down when it was built: a large
        company missing from every list by size until someone opened it, R7V-001) or was built before the facts a page
        shows now (`empty`), then every other page built before the facts a page shows now (`old`: {symbol: its stored
        market value}), the largest first (R8V-003), then the other companies with no stored page (a foreign company's
        over-the-counter line last: it rarely files results here), then the stalest."""
        cos = stock_pages.companies(region)
        seeds = stock_pages._seeds(region)
        now = time.time()
        # the S&P 500 right after the sector lists: a large company without a stored page is missing from every list by
        # size and every peer list (R7V-009: HP Inc. absent from Apple's industry)
        big = set(stock_pages._sp500_sectors()) if region == "US" else set()
        missing = sorted((s for s in cos if s not in ages), key=lambda s: (s not in seeds, s not in big,
                                                                             bool(region == "US" and stock_pages.FOREIGN_OTC.match(s)), s))
        known = [s for s in missing if s in seeds or s in big]
        hollow = sorted((s for s in empty or () if (s in seeds or s in big) and s in cos and now - ages.get(s, 0) > stock_pages.EMPTY_FOR),
                        key=lambda s: (s not in seeds, ages.get(s, 0)))
        first = set(hollow)
        behind = sorted((s for s in old or {} if s in cos and s not in first), key=lambda s: (-(old[s] or 0), s))
        first |= set(behind)
        rest = [s for s in missing if s not in seeds and s not in big]
        stale = sorted((s for s, t in ages.items() if s in cos and s not in first and now - t > stock_pages.FRESH), key=lambda s: ages[s])
        return [(s, cos[s]) for s in (known + hollow + behind + rest + stale)[:n if n is not None else self.per_run()]]

    def run_once(self, sleep=time.sleep) -> dict:
        warmed, problem, skipped, built = 0, None, {}, set()
        due, failed = {}, set()
        for region in REGIONS:
            try:
                # Release 231 (25 Dec: Everpure's market value on the map, gone after the next deploy): a page built since the last saved
                # index is in it only in the memory of the process that built it, and a run takes up to half an hour to save one, so the
                # first run after a deploy saves it at once
                with memguard.heavy("screens-index"):         # every stored page of the market gathered: one heavy job at a time (MEM-001)
                    index = build_index(region, store=region not in self.saved)
                self.saved.add(region)
                index = {k: v for k, v in index.items() if k != "rows"}      # only the pages' ages are needed through the warming pauses
                due[region] = list(self._due(region, index["_ages"], index.get("_empty"), index.get("_old"))) if self.warm else []
            except Exception as e:
                failed.add(region)
                problem = f"{region}: {str(e)[:160] or e.__class__.__name__}"
                print("screens index failed:", region, str(e)[:160])
        # both markets' pages taken in turn, one at a time (owner, 15 Nov: "speed it up, finish by tonight"): each market's source
        # sees half the pace, and a busy source skips that page instead of ending the market's run (a run used to stop at the first
        # busy answer, so the pages behind it waited the half hour); past BUSY_STOP busy answers in a row the market rests till next run
        gap = self.pace()[1]              # _due takes the paced number itself
        queues = {r: list(q) for r, q in due.items()}
        busy = {r: 0 for r in queues}
        turn = 0
        while any(queues.values()):
            for region in [r for r in REGIONS if queues.get(r)]:
                sym, co = queues[region].pop(0)
                if turn:
                    sleep(gap)                  # leave room in the ration for people opening pages
                turn += 1
                try:
                    with memguard.heavy("screens-index"):     # a page is built in its turn, not through the pause between pages
                        self.warm(region, sym, co)
                    warmed += 1
                    built.add(region)
                    busy[region] = 0
                except Exception as e:           # busy or down: this page next run
                    skipped.setdefault(region, []).append((sym, str(e)[:120] or "busy just then"))
                    busy[region] += 1
                    if busy[region] >= self.BUSY_STOP:
                        queues[region] = []
        for region in REGIONS:
            if region in failed:
                continue
            try:
                with memguard.heavy("screens-index", force_release=True):
                    index = build_index(region)
                self.status["rows"][region] = len(index["rows"])
            except Exception as e:
                problem = f"{region}: {str(e)[:160] or e.__class__.__name__}"
                print("screens index failed:", region, str(e)[:160])
        for region in REGIONS:
            none = region in skipped and region not in built
            self.dry[region] = self.dry.get(region, 0) + 1 if none else 0
            if none and self.dry[region] >= self.DRY_RUNS:
                problem = problem or f"{region}: no company page could be built in the last {self.dry[region]} runs ({skipped[region][-1][1]})"
        said = [f"{r}: {len(got)} page{'' if len(got) == 1 else 's'} left for the next run ({got[-1][0]}: {got[-1][1]})" for r, got in skipped.items()]
        self.status.update(last_run=_now(), warmed=warmed, last_error=problem, skipped=said)
        return self.status

    def loop(self, clock=None, sleep=None, runs: int | None = None):
        # looked up at each call, not bound at definition: tests (and the leader check) replace this module's time
        clock, sleep = clock or time.time, sleep or time.sleep
        sleep(300)                               # after startup traffic and the company lists
        while runs is None or runs > 0:
            start = clock()
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("screens-index", self.run_once, self.status, "screens index")      # one bad run used to end the loop for good
            # every half hour from the START of a run: a long run (hundreds of pages at night) is followed by a short rest, not a
            # full half hour on top of it (the rebuild ran about half the time, 15 Nov)
            sleep(max(self.MIN_REST, self.every - (clock() - start)))
            if runs is not None:
                runs -= 1


class Job(news_job.Job):
    """The weekly notes, on Saturday morning (India time) after the weekly newsletter. Uses the newsletter job's run
    markers (newsjob:screens), so a restart never sends a week's notes twice."""
    AT = ("Asia/Kolkata", 5, "09:00")

    def __init__(self, profile_fn, limit_fn):
        super().__init__("screen-notes")            # its last run is kept across a restart, for Admin's row
        self.profile_fn, self.limit_fn = profile_fn, limit_fn

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="screen-notes").start()

    def tick(self, now: datetime) -> int:
        tz, weekday, at = self.AT
        day = self.due("screens", now, tz, at, weekday=weekday)
        if not day:
            return 0
        self.mark("screens", day)
        sent = weekly(now, self.profile_fn, self.limit_fn)
        self.status.update(last_run=now.isoformat(), sent=sent, last_error=None)
        return sent
