"""Public company pages for search engines: one plain HTML page per listed company (India, NSE and BSE-only; the US),
plus robots and sitemaps, so people searching for a company can find StratLab and sign up.

The app itself is a single-page app, so crawlers would see an empty shell. These pages are rendered here instead and
the site's host forwards /stocks/*, /sitemap.xml and /sitemaps/* to the API, the way public verdict links work. They
wear the site's own header and footer, type and colours, so a visitor from a search lands on StratLab, not on a
different-looking site.

Facts only: price, the 1-year range, reported numbers, recent filings and the Stage/trend facts, never advice. A
page is built from the cheap sources the deep dive already uses (reported numbers, the filings list, daily prices),
never from AI. Fresh builds are rationed per minute, so a crawler going through thousands of companies can't hammer the
data sources: past the ration it gets the stored copy, or a "busy, come back later" answer.

One price rule on every page: the last close, with its date ("As of 7 Oct 2026 close"). A session still trading is
left out (its candle isn't a close yet, and an Indian day's official close is only taken some hours after the bell), a
stored page is rebuilt once its market has closed again, and a background job re-reads the price of every stored page
after each close (Pages.refresh_prices). A page whose price is still older than the market's last close says so: "Last
price, 5 Oct 2026", never "close" (R6V-002).

Market values are checked before they are shown or ranked (cap_problem): an American depositary share counted as an
ordinary share, a share count a thousand times off or a shell's stray trade can make a $46 trillion bank. Such a value
is n/a on the page and left out of every "largest" list, and so is a P/E above 1,000 (R6V-001)."""
import contextlib
import contextvars
import hashlib
import json
import math
import re
import threading
import time
import traceback
import unicodedata
from collections import deque
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import date, datetime, time as dtime, timedelta, timezone
from functools import lru_cache
from html import escape as e
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from . import dividends as div_rules
from . import blog, db, instrument_kinds, kept_texts, memguard, page_blocks, sector_members, site_pages, universes
from .branding import public_text
from .config import settings
from . import figure_scale, half_years, old_quarters, refigured, year_ends
from .data_rules import FIGURE_RULE, period_label, stale_quarter
from .intel.net import SourceError, TTLCache
from .titles import page_title

REGIONS = {"in": "IN", "us": "US"}
FRESH = 24 * 3600              # the longest a stored page is kept, whatever the market did (the reported numbers change quarterly)
EMPTY_FOR = 6 * 3600           # a company the sources had nothing on: not asked again for this long
SETTLE = 45 * 60               # a market's closing prices are taken as final this long after its close (past the price caches)
# India's official closing prices (the last half hour's average, not the last trade) reach the daily candles some time
# after the bell; until then the day's candle can carry a last-traded price, so the page keeps the day before (R6V-002)
SETTLE_BY = {"IN": 3 * 3600}
# pages built before market values (and depositary shares, R7O-004) were checked, or before every class of shares was
# counted and P/E had one definition (R7V-001, R7V-002), or (5) before an Indian page's dividend yield came from the
# company's own dividends list (R8O-001: TCS's stored page kept 3.08%, the last reported year's, after the fix went
# live, since only US pages were checked for their version), or (6) before a foreign filer's market value was checked
# against its own profit and an Indian market value stopped counting shares net of those its employee trusts hold
# (R8V-001, R8V-005), or (7) before a profit tagged for the consolidated entity was read (Deutsche Bank), a share count
# from a cover page that gives one per class (Baidu, BP), every ratio came from one year's own column, a year's range ran
# over exactly 365 days held to the exchange's 52-week report, and a company with no reported numbers could show its price
# (R10V-001, 003, 004), or (8) before an Indian year's range was of candles as traded, the broker's scaling for an
# extraordinary dividend undone (R12-001: INFY, ULTRACEMCO), a year split at a change of control was added up, a cover
# page's issued count was taken net of treasury shares, and a page knew whether its ticker's type was read (R12-005 to
# 013), are rebuilt when next opened, in either market. Until then such a page is served brought in line
# where that's cheap (main.stock_page_older_facts), and the screens' indexer rebuilds the largest first (R8V-003)
# (9: or before a US page kept each quarter's filed EPS and whether its annual report gives an interest expense, which the
# app's results rows are checked by: RC1 DD-030, AAPL's Jun 2026 quarter stayed 1.91 against a filed 2.02)
# (10: or before a page kept each year's operating profit, interest, depreciation, profit before tax and tax rate beside its other income,
# which a theme reconciles a net margin above the EBITDA margin with: R46, the outside review of the live R45 decks, 17 Real estate net
# margins above their EBITDA margins left out with nothing stored to explain them; pages stored before 8 Nov hold no other income either)
FACTS_VERSION = 12        # val154: 11, each year's ROE and equity kept (every page built again, the largest first, through the ration)
# Release 236: 12. RULE: a release that changes how a stored figure is worked out raises this, or the public page keeps the old figure beside the
# signed-in page's new one (RELIANCE's return on equity: 11.0% stored before rel225, 9.2% signed in).
QUARTER_KEYS = ("quarter", "sales", "profit", "sales_yoy")
QUARTERS_SHOWN = 8
YEAR_KEYS = ("year", "sales", "profit", "opm", "debt", "cfo", "other_income", "capex_pct_sales", "op", "interest", "dep", "pbt", "tax_pct",
             "roe", "worth", "owners")      # val154: each year's return on equity and shareholders' equity, for the value screens' backtests
ADR_CHECKED = 3                # the version from which a depositary share's market value was checked (screens.row)
PE_GAIN_SHARE = 0.5          # acc123: other income above this share of a year's profit before tax makes its P/E gain-driven (pe_problem)
PE_BASIS_KEPT = 4              # the version from which a page keeps what its P/E's earnings cover (pe_basis, pe_end)
PE_STALE_DAYS = 456            # a P/E on a year that ended more than about 15 months before the price is n/a (R7V-003)
ANNUAL_BEHIND_DAYS = 395       # a newest annual report filed this long after the table's newest year ended isn't in the table
CHUNK = 5000                   # companies per sitemap file (the limit is 50,000; smaller files are quicker to fetch)
PEERS = 12
# SEO-1: a company, directory or blog page is kept by the site's cache (the host's edge, which serves the API's pages through a
# rewrite: vercel.json's x-vercel-enable-rewrite-caching) for a day, and stale for a week while it is read again. A cold build
# took 0.6 to 1.8 s, which Google counts against crawling a site it has found 13,000 addresses on and not yet read. The price on
# a page is the close its "As of" names, so a copy a day old still says what is true of it; only a page that is already a close
# behind (BEHIND_CACHE) is kept a minute, so it follows its refresh at once. Browsers keep a page five minutes.
CACHE_CONTROL = "public, max-age=300, s-maxage=86400, stale-while-revalidate=604800"
FEED_CACHE = "public, max-age=300, s-maxage=900, stale-while-revalidate=600"     # robots, the sitemaps and search results: a list that changes by the hour
BEHIND_CACHE = "public, max-age=60, s-maxage=60, stale-while-revalidate=30"   # a page waiting for its new close
MIN_CACHE = 60
EXTREME = 100.0                # a margin beyond ±100% says revenue is tiny next to costs or profit
NOT_MEANINGFUL = 1000.0        # a margin or return beyond ±1,000% is arithmetic on near-zero revenue: shown as "n/m", not a number (DK-024)
FINANCIAL_GROUPS = {"lender", "insurer", "bdc"}     # industry.classify groups for which EBITDA margin and debt to equity mean nothing (DK-023)
STAGE = {1: "Stage 1 (basing)", 2: "Stage 2 (advancing)", 3: "Stage 3 (topping)", 4: "Stage 4 (declining)"}
STAGE_WHY = {1: "the 150-day average has stopped falling, or the price has climbed above a falling average",
             2: "the price is above a rising 150-day average", 3: "the 150-day average has stopped rising, or the price is below a rising one",
             4: "the price is below a falling 150-day average"}
# well-known US funds and the index names people type: not companies, so no company page, but a page that says so
US_FUNDS = {"SPY", "QQQ", "IVV", "VOO", "VTI", "DIA", "IWM", "EFA", "EEM", "GLD", "SLV", "TLT", "AGG", "BND", "ARKK", "SCHD",
            "VGT", "VEA", "VWO", "SOXX", "SMH", "HYG", "LQD", "VNQ", "XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLU",
            "XLB", "XLRE", "XLC", "IGV", "XBI", "KRE", "KBE", "ITA", "XOP", "GDX", "ITB", "XHB", "XRT", "JETS", "TAN", "IYT",
            "CIBR", "PAVE", "IEMG", "IJH", "IJR", "VUG", "VTV", "VYM", "RSP", "IBIT"}
US_INDICES = {"SPX", "GSPC", "^GSPC", "NDX", "IXIC", "^IXIC", "DJI", "^DJI", "DJIA", "RUT", "VIX", "^VIX"}
IN_INDEX = re.compile(r"^(NIFTY|SENSEX|BANKNIFTY|FINNIFTY|MIDCPNIFTY|BANKEX|INDIAVIX|CNX)[A-Z0-9 &-]*$")
# a market value above this (in the page's unit: $ million, ₹ crore) is a data error: no company is worth $8 trillion
CAP_CEILING = {"US": 8_000_000.0, "IN": 10_000_000.0}
# an Indian company's implied share count (market value ÷ price) above this is a unit or share-count error (R26-001); LIVE9A-024: 30 billion
# left YES Bank (about 31 billion shares) without a value, and Vodafone Idea has over 100 billion
IN_SHARES_MAX = 150e9
IN_PS_MAX = 50              # an Indian market value over this many times its latest year's revenue is out of line (R26-001)...
IN_PE_BACKED = 150          # ...unless its latest year's profit bears it out (LIVE9A-024: a holding company, Bajaj Holdings, earns little revenue)
# an exchange operator that is not itself a listed company, which an instrument list can carry under its own code (R26-001)
UNLISTED_NAMES = re.compile(r"^\s*national stock exchange of india\b", re.I)
PE_MAX = 1000.0                # a P/E above this says the market value or the profit is off, not the company: n/a
# a foreign filer's (20-F, depositary shares) market value against its own reported profit (R8V-001: Mizuho at a P/E of
# 1.8, its depositary ratio read ten times too high): a P/E under PE_MIN_FOREIGN on a profit, or a P/E and the market
# value over that profit more than PE_GAP times apart, says the share count or the ratio is off, not the company
PE_MIN_FOREIGN = 3.0
PE_GAP = 2.0
UNREAD_FRESH = 3600            # seconds a page built without its latest annual report (unreadable just then) is kept
PS_MAX = 250.0                 # market value over a year's revenue, for a company with $1 billion of revenue or more
PRE_REVENUE_MAX = 20_000.0     # $ million: a company with under $10 million of revenue isn't worth $20 billion
# a US market value under a year's profit (a P/E under 1) is a share count far too low, not a company (R10C: AYR's 17,840
# shares at $100 gave $1.8 million against $178 million of profit, a P/E of 0.0 and a dividend yield of 3,519%)
PE_MIN_US = 1.0
PB_MAX_BANK = 8.0              # (acc113, LIVE20-005) a bank or lender at more than 8 times its book, any other company at more than 30 times: a value that cannot be right
PB_MAX = 30.0
# rel105 (merge of acc113): a company worth $100 billion or more (₹ 8.5 lakh crore) can really trade above 30 times its book (Apple, Nvidia, Eli Lilly: buybacks and
# intangibles shrink the book), so the 30x limit is for smaller companies, where it is a share count or a price that cannot be right
PB_MAX_FREE = {"US": 100_000.0, "IN": 850_000.0}
PE_VS_FY = 2.5                 # (acc113, LIVE20-019) a P/E more than this many times off the market value over the latest year's profit
YIELD_MAX = 50.0               # a dividend yield above this (%) is a share count or dividend error: n/a, never ranked
# what the price source calls something that trades but isn't a company's stock
FUND_TYPES = {"ETF": "an exchange-traded product (an ETF or ETN)", "MUTUALFUND": "a fund", "INDEX": "an index",
              "CURRENCY": "a currency", "CRYPTOCURRENCY": "a crypto asset", "FUTURE": "a futures contract"}



def _source_down(ex: Exception) -> bool:
    """The market data source is down for every company, not just this one: India's broker login has ended."""
    try:
        from .kite_service import KiteNotReady
    except Exception:
        return False
    return isinstance(ex, KiteNotReady)

def _ready(fn) -> bool:
    """Whether a source says it can be read; a check that itself fails counts as ready, so the reads (and their own errors) decide."""
    try:
        return bool(fn())
    except Exception:
        return True


class Busy(Exception):
    """Too many fresh pages built this minute, and no stored copy to show."""


# mem100: a person's view of a page due a rebuild waits for it at most this many seconds when a stored copy can be shown meanwhile (the build
# goes on behind it); builds run on at most BUILDERS threads at once
BUILD_WAIT = 2.0
REFIGURE_WAIT = 8.0
BUILDERS = 2
LISTS_WAIT = 1.0        # a page asked for before the market's lists are in memory waits this long for them (_lists_ready)
_served_behind = threading.local()        # set while a request is served the stored copy of a page whose build goes on behind it
# seo102 (Search Console: 13,426 company pages "Discovered, currently not indexed", that is crawls put off because the site looked
# slow): a search engine's crawler is served a stored copy at once, never kept the BUILD_WAIT seconds a person waits for a fresh build
# (live: 1.5-2.6 s to the first byte of a crawled page). The build still starts behind it, within the minute's ration, for the next view.
SEARCH_CRAWLER = re.compile(r"Googlebot|Google-InspectionTool|GoogleOther|Storebot-Google|AdsBot-Google|Mediapartners-Google|bingbot|"
                            r"BingPreview|DuckDuckBot|YandexBot|Applebot|Baiduspider", re.I)
_crawler_visit = contextvars.ContextVar("stock_page_crawler", default=False)


def is_crawler(user_agent: str | None) -> bool:
    """Whether a request's User-Agent names a search engine's crawler (SEARCH_CRAWLER)."""
    return bool(user_agent) and bool(SEARCH_CRAWLER.search(str(user_agent)[:400]))


def crawler_visit(user_agent: str | None):
    """Mark the request as a search crawler's (or not) for the page store; returns the token to reset it with."""
    return _crawler_visit.set(is_crawler(user_agent))


_read_failed: contextvars.ContextVar = contextvars.ContextVar("stock_pages_read_failed", default=None)


def _unconfigured(ex: Exception) -> bool:
    """A read that failed because no storage is set up at all (a local run or a test world with no database: the client refuses
    to start without its address), which means nothing is stored, not that stored lists are out of reach (seo172)."""
    return type(ex).__name__ == "SupabaseException" and "is required" in str(ex)


def _setting(key: str):
    try:
        raw = db.get_setting(key)
    except Exception as ex:      # storage down: as if nothing were stored, noted for a caller that must tell the two apart (seo172)
        failed = _read_failed.get()
        if failed is not None and not _unconfigured(ex):
            failed.append(key)
        return None
    try:
        return json.loads(raw) if raw else None
    except Exception:            # a damaged value: as if nothing were stored
        return None


def _put(key: str, value):
    try:
        db.set_setting(key, json.dumps(value))
    except Exception as ex:
        print("stock pages: could not save", key, str(ex)[:120])


# ---------- the names of reporting registrants ----------
# e77 (owner, 18 Nov: "Exxon Mobil Corporation"; the R76 US Oil and gas deck printed "ExxonMobil Holdings Corp" 10 times, from a page stored
# before r69e kept the registrant): a listed company put under a new holding company is named as the registrant whose reports its figures
# are, in every place a name shows (its stock page, the directory, a theme's rows, dive, deck and public page), without waiting for its page
# to be rebuilt: stocks:reporting:<region> = {"at", "rows": {symbol: {"name": the reporting name ("" for none), "listed", "at": day checked}}},
# kept by the daily list job from the SEC's filings (sec.SEC.successor_names, bounded) and by each page build that finds one (Pages._get)
REPORTING_KEY = "stocks:reporting:"
REPORTING_RECHECK = 30            # days before a company checked is asked again
_reporting: dict[str, tuple[float, dict]] = {}


def reporting_rows(region: str) -> dict:
    """{symbol: {"name", "listed", "at"}} as stored (kept in memory ten minutes)."""
    hit = _reporting.get(region)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    rows = ((_setting(REPORTING_KEY + region) or {}).get("rows")) or {}
    rows = rows if isinstance(rows, dict) else {}
    _reporting[region] = (time.time(), rows)
    return rows


def reporting_name(region: str, symbol: str | None) -> str:
    """The reporting registrant's name a listed company is shown by, or ""."""
    if region != "US" or not symbol:
        return ""
    row = reporting_rows(region).get(str(symbol).upper())
    return " ".join(str((row or {}).get("name") or "").split()) if isinstance(row, dict) else ""


def reporting_skip(region: str, today: date | None = None) -> set[str]:
    """The companies checked in the last REPORTING_RECHECK days (not asked again)."""
    cut = ((today or date.today()) - timedelta(days=REPORTING_RECHECK)).isoformat()
    return {s for s, r in reporting_rows(region).items() if isinstance(r, dict) and str(r.get("at") or "") >= cut}


def keep_reporting_names(region: str, got: dict, today: date | None = None) -> None:
    """Keep what a check found ({symbol: {"name", "listed"}}, a name "" for none) beside what was kept before."""
    if not got:
        return
    day = (today or date.today()).isoformat()
    rows = dict(((_setting(REPORTING_KEY + region) or {}).get("rows")) or {})
    changed = False
    for sym, r in got.items():
        new = {"name": " ".join(str((r or {}).get("name") or "").split()), "listed": str((r or {}).get("listed") or ""), "at": day}
        if rows.get(sym) != new:
            rows[sym], changed = new, True
    if changed:
        _put(REPORTING_KEY + region, {"at": datetime.now(timezone.utc).isoformat(), "rows": rows})
        _reporting.pop(region, None)
        _dir.pop(region, None)


def with_reporting_name(region: str, symbol: str | None, f: dict | None) -> dict | None:
    """A US page's facts named as its reporting registrant names itself, the listed name kept as "registrant" (what a page built since
    r69e keeps itself): unchanged for a page that keeps its registrant, or a company with no reporting name stored."""
    if region != "US" or not isinstance(f, dict) or not f or f.get("registrant"):
        return f
    name = reporting_name(region, symbol)
    if not name or name.lower() == " ".join(str(f.get("name") or "").split()).lower():
        return f
    return {**f, "name": name, "registrant": str(f.get("name") or "")}


# ---------- which companies have a page ----------
# seo172 (Search Console, 14 Dec: "Not found (404)" for 170 company pages, 127 of them in the sitemap, all 200 again since): a read of the
# stored lists that failed was taken for "nothing stored", the list then held only what the reads that worked gave (StratLab's own sector
# lists at worst), and that list was kept for an hour, every other company's page a 404 meanwhile. Now a list built while a read failed, or
# with every stored list empty where the last one had rows, is degraded: the last good list is kept (one per market, in memory) and the
# lists are read again within LIST_RETRY seconds; with no good list yet the degraded one is served meanwhile (`partial`). While the lists
# are degraded, a symbol not found is a 503 that asks again (list_degraded), never a 404.
# {region: (served until, the list, whether the last read was degraded)}
_companies: dict[str, tuple[float, "Listed", bool]] = {}
_companies_lock = threading.Lock()
LIST_FOR = 3600                  # seconds a list read whole is served before the lists are read again
LIST_RETRY = 60                  # ...and a degraded one


def save_list(region: str, rows: list[dict]):
    """Keep the day's list of listed companies ([{symbol, name}]); the daily job calls this."""
    if len(rows) >= 100:          # a broken answer keeps the last good list
        _put(f"stocks:list:{region}", {"at": datetime.now(timezone.utc).isoformat(),
                                       "rows": {r["symbol"]: r.get("name") or r["symbol"] for r in rows if r.get("symbol")}})
        with _companies_lock:            # read again at the next ask; the list held stays the last good one should that read fail (seo172)
            hit = _companies.get(region)
            if hit:
                _companies[region] = (0.0, hit[1], hit[2])
        _dir.pop(region, None)
        _dir_index.pop(region, None)


def _seeds(region: str) -> set[str]:
    out = {s for members in sector_members.BY_MARKET.get(region, {}).values() for s in members}
    return out | {s for p in universes.PRESETS.get(region, []) for s in p["symbols"]}


class Listed(dict):
    """The companies with a page ({page symbol: {name, sym, bse}}), with `twins`: {a BSE-listed page's names (its scrip
    code and its page symbol): the NSE page symbol} for the companies that are listed on both exchanges and so have
    no page of their own (DK-025). `stored`: the rows the stored lists gave; `partial`: built while a read of them failed (seo172)."""
    twins: dict[str, str] = {}
    stored: int = 0
    partial: bool = False


_NAME_DROP = {"ltd", "limited", "the", "co", "company", "india", "inds", "industries", "pvt", "private"}
TRUNCATED_MIN = 12             # characters a BSE name must have before it counts as a cut-off form of a longer NSE name


def name_words(name) -> list[str]:
    """A company name as words for matching across exchanges: lower case, no punctuation, without Ltd, Limited, India…"""
    return [w for w in re.sub(r"[^a-z0-9 ]", " ", str(name or "").lower()).split() if w not in _NAME_DROP]


def cut_form_of(short: list[str], long: list[str]) -> bool:
    """Whether `short` is `long` cut short: every word the same, the last one possibly cut part-way ("relic technolog"
    for "relic technologies"). BSE's list cuts long names, so its entry reads as a start of the NSE one."""
    if len(short) < 2 or len(short) > len(long) or len(" ".join(short)) < TRUNCATED_MIN:
        return False
    return short[:-1] == long[:len(short) - 1] and long[len(short) - 1].startswith(short[-1])


def same_company(bse_name, nse_name, same_symbol: bool = False) -> bool:
    """Whether two exchanges' names for a company are one company: the same words, or BSE's cut-off form of NSE's. With
    `same_symbol` (BSE trades it under the symbol NSE uses), the first word agreeing is enough: the symbol is shared by
    some unrelated companies, and a different first word says it is one of them."""
    a, b = name_words(bse_name), name_words(nse_name)
    if not a or not b:
        return False
    if a == b or cut_form_of(a, b):
        return True
    return same_symbol and a[0] == b[0]


def twin_pages(out: dict[str, dict], bse_ts: dict[str, str]) -> dict[str, str]:
    """{BSE page symbol (and scrip code): NSE page symbol} for each BSE-only entry of `out` that is a company NSE also
    lists (DK-025: RELICTEC and 511712 were two pages, with two canonical addresses, for one company). `bse_ts` is
    {scrip code: BSE trading symbol}. Matched on the symbol BSE trades it under when NSE has that symbol and the names
    agree on their first word, else on the name (the same words, or BSE's cut-off form of NSE's, one NSE company
    only). No ISIN is kept for a BSE listing, so the name is what a match rests on."""
    nse = {k: name_words(v.get("name")) for k, v in out.items() if not v.get("bse") and v.get("name")}
    by_first: dict[str, list[str]] = {}
    for k, w in nse.items():
        if w:
            by_first.setdefault(w[0], []).append(k)
    twins: dict[str, str] = {}
    for page, v in out.items():
        code = v.get("bse")
        if not code or not v.get("name"):
            continue
        ts = bse_ts.get(code, "")
        hit = ts if ts in out and not out[ts].get("bse") and same_company(v["name"], out[ts].get("name"), same_symbol=True) else None
        if not hit and ts in out and not out[ts].get("bse") and not out[ts].get("name"):
            hit = ts                       # NSE's entry has no name to compare (one of StratLab's own lists): the shared symbol stands
        if not hit:
            words = name_words(v["name"])
            found = [k for k in by_first.get(words[0], []) if same_company(v["name"], out[k]["name"])] if words else []
            hit = found[0] if len(found) == 1 else None
        if hit:
            twins[page] = twins[code] = hit
    return twins


def companies(region: str) -> dict[str, dict]:
    """{page symbol: {name, sym, bse}} for every company with a page. From the stored lists (the whole-market audit's
    and this module's daily one), and StratLab's own sector lists so there is always something. A BSE-only company's
    page is under its BSE trading symbol (or its scrip code when that isn't known); `sym` is what the sources take. A
    BSE listing of a company NSE also lists has no page of its own: its names are in `.twins`, which find() sends to the
    NSE page (DK-025). A BSE name, which BSE writes in capitals, is in proper case."""
    with _companies_lock:
        hit = _companies.get(region)
        if hit and time.time() < hit[0]:
            return hit[1]
    out: dict[str, dict] = {s: {"name": None, "sym": s, "bse": None} for s in _seeds(region)}
    unread: list[str] = []                # the keys whose read failed (seo172), as _setting notes them
    token = _read_failed.set(unread)
    try:
        own = (_setting(f"stocks:list:{region}") or {}).get("rows") or {}
        audit = _setting("audit:market-us:list" if region == "US" else "audit:market:list") or {}
        bse = (_setting("audit:bse-only") or {}) if region == "IN" else {}
    finally:
        _read_failed.reset(token)
    for rows in (own, audit):
        for sym, v in rows.items():
            name = v.get("name") if isinstance(v, dict) else v
            if sym.startswith("BSE:"):
                code = sym.split(":", 1)[1]
                ts = str((bse.get(code) or {}).get("ts") or "").upper()
                page = ts if ts and ts not in out else code
                out[page] = {"name": proper_name(name), "sym": code, "bse": code}
            else:
                out[sym.upper()] = {"name": name, "sym": sym.upper(), "bse": None}
    out = {k: v for k, v in out.items() if k and len(k) <= 20 and "/" not in k and not UNLISTED_NAMES.match(str(v.get("name") or ""))}
    listed = Listed()
    if region == "IN":
        listed.twins = twin_pages(out, {c: str((v or {}).get("ts") or "").upper() for c, v in bse.items() if isinstance(v, dict)})
    listed.update({k: v for k, v in out.items() if k not in listed.twins})
    listed.stored = len(own) + len(audit)
    last = hit[1] if hit and not getattr(hit[1], "partial", False) else None      # the last good list, however old
    degraded = bool(unread) or (not listed.stored and last is not None and getattr(last, "stored", 0) > 0)
    if degraded:
        listed.partial = True
        keep = last if last is not None else listed
        # one line a minute at most per market while it lasts, for the daily check
        print(f"stock pages: company list degraded: {region} unread={','.join(unread) or '-'} stored={listed.stored}; serving "
              + (f"the last good list ({len(keep)})" if keep is last else f"a partial list ({len(listed)})") + f", read again in {LIST_RETRY} s")
        with _companies_lock:
            _companies[region] = (time.time() + LIST_RETRY, keep, True)
        return keep
    with _companies_lock:
        _companies[region] = (time.time() + LIST_FOR, listed, False)
    return listed


def list_degraded(region: str | None) -> bool:
    """Whether the last read of a market's stored lists of companies failed (seo172): a symbol not found then may be a company whose list
    couldn't be read, so its address answers 503 and asks again, never 404."""
    if region not in REGIONS.values():
        return False
    companies(region)
    hit = _companies.get(region)
    return bool(hit and hit[2])


def list_partial(region: str | None) -> bool:
    """Whether the list of companies served is itself incomplete: built while a read failed, with no good list to keep (seo172). A
    directory page or sitemap file isn't built from it."""
    return region in REGIONS.values() and bool(getattr(companies(region), "partial", False))


def nse_twins() -> dict[str, str]:
    """{BSE scrip code or BSE page symbol: NSE symbol} for companies listed on both exchanges, whose BSE listing has no
    page of its own, so a list of companies can keep each one once."""
    return dict(getattr(companies("IN"), "twins", {}) or {})


def find(region: str, symbol: str) -> tuple[str, dict] | None:
    """(page symbol, company) for a symbol in an address, case-insensitively; None for a company with no page. A US
    share class reads the same written either way (BRK.B, BRK-B, BRK/B), and the address then redirects to one."""
    cos = companies(region)
    s = (symbol or "").strip().upper()
    if s in cos:
        return s, cos[s]
    if region == "IN":
        from .us_ticker import canon_in
        s = canon_in(s)          # TCS.NS, TCS.BO and NSE:TCS are TCS's page, at TCS's address (RC5-010)
        if s in cos:
            return s, cos[s]
    twin = getattr(cos, "twins", {}).get(s)          # a BSE listing of a company NSE lists too: its one page is NSE's (DK-025)
    if twin in cos:
        return twin, cos[twin]
    if region == "US":
        from .us_ticker import canon_us
        if canon_us(s) in cos:          # NYSE:JPM and NASDAQ:AAPL are JPM's and AAPL's pages
            return canon_us(s), cos[canon_us(s)]
        for alt in (re.sub(r"[./]", "-", s), s.replace("-", ".")):
            if alt in cos:
                return alt, cos[alt]
    if s.isdigit() and len(s) == 6:          # a BSE-only company by its scrip code: its page is under its symbol
        return next(((k, v) for k, v in cos.items() if v["bse"] == s), None)
    if region == "US" and callable(share_class_page):
        # another class of the same company's common stock (GOOG beside GOOGL, BRK-A beside BRK-B): its one page
        # (R7V-001: /stocks/us/GOOG was a 404); the address then redirects there
        try:
            other = share_class_page(s)
        except Exception:
            other = None
        if other and other in cos:
            return other, cos[other]
    return None


RENAME_HOPS = 3                  # an old symbol that was renamed again is followed this far


def _rename_of(region: str, symbol: str) -> str | None:
    """What one old symbol became, from the places the app already records it: the exchange's F&O circulars that rename a
    stock (fo_changes), a company merged into another (intel.company.MERGED), the known symbol changes the company-data reader
    keeps (Tata Motors' demerger), and the short names and former names the search resolves to exactly one company
    (name_search.ALIASES: ZOMATO is ETERNAL). None when nothing says."""
    if region == "IN":
        try:
            from . import fo_changes
            events = [x for x in fo_changes.load_events() if x.get("kind") == "rename" and str(x.get("was_symbol") or "").upper() == symbol and x.get("symbol")]
            if events:
                return str(max(events, key=lambda x: str(x.get("effective") or ""))["symbol"]).upper()
        except Exception as ex:                  # storage down: the other sources still answer
            print("stock pages: renames not read:", str(ex)[:120])
        from .intel.company import MERGED
        from .intel.screener import Screener
        into = (MERGED.get(symbol) or {}).get("into_symbol") or Screener.RENAMED.get(symbol)
        if into:
            return into
        row = (((_setting(RENAMED_IN_KEY) or {}).get("rows")) or {}).get(symbol)          # the exchange's own files name it (former_tickers)
        if isinstance(row, dict) and row.get("to"):
            return str(row["to"])
    if region == "US":
        hit = us_renamed(symbol)
        if hit:
            return hit
    from . import name_search
    one = name_search.ALIASES.get(region, {}).get(symbol) or []
    return one[0] if len(one) == 1 else None


# ---------- data100: a US ticker renamed (fix98's replay: PSKY is SKYD now, TCBI is TXCP, SKK is RNTZ; production's /stocks/us/PSKY a 404) ----------
# The SEC's list names each registrant (its SEC number) under its tickers now; a ticker that left it while its registrant stayed was renamed.
# Two places say which registrant an old ticker was: the daily list's tickers kept from the day before (stocks:ciks:US, compared each day:
# stocks:renamed:US), and the old ticker's own stored page (its SEC number, or the SEC addresses of its filings for a page stored before it
# kept the number). The registrant's page is found now (us_page_of_cik), so a ticker renamed twice lands on the current page.
CIKS_KEY = "stocks:ciks:US"
RENAMED_KEY = "stocks:renamed:US"
RENAMED_MAX = 3000                 # old tickers kept, newest first: years of the SEC list's changes
_CIK_IN_URL = re.compile(r"/Archives/edgar/data/(\d+)/")
us_page_of_cik = None              # (SEC number) -> the page symbol of that registrant on the SEC's list now, or None (set by main)
_renames_memo: dict = {}           # old ticker -> (time, page symbol or None), bounded


def ticker_changes(before: dict, now: dict) -> dict[str, int]:
    """{old ticker: its registrant's SEC number} for each ticker of yesterday's list ({ticker: SEC number}) that today's doesn't hold while
    its registrant is still on it under another ticker. A registrant gone from the list (taken private, merged away) renamed nothing."""
    live = set(now.values())
    return {t: int(c) for t, c in (before or {}).items() if t not in now and c in live}


def keep_us_tickers(names: dict, today: date | None = None) -> dict[str, int]:
    """The daily US list's read: today's {ticker: SEC number} kept, and each ticker renamed since the last kept list added to the renames
    (ticker_changes). Returns what was added. A list too short to be the SEC's whole one (a broken answer) changes nothing."""
    now = {str(t).upper(): int(v["cik"]) for t, v in (names or {}).items() if isinstance(v, dict) and str(v.get("cik") or "").isdigit()}
    if len(now) < 1000:
        return {}
    before = ((_setting(CIKS_KEY) or {}).get("rows")) or {}
    changed = ticker_changes(before, now) if isinstance(before, dict) and len(before) >= 1000 else {}
    _put(CIKS_KEY, {"at": datetime.now(timezone.utc).isoformat(), "rows": now})
    if changed:
        day = (today or date.today()).isoformat()
        rows = dict(((_setting(RENAMED_KEY) or {}).get("rows")) or {})
        rows.update({t: {"cik": c, "at": day} for t, c in changed.items()})
        for t in [t for t in now if t in rows]:            # a ticker listed again (given to another company) is no old one
            rows.pop(t, None)
        rows = dict(sorted(rows.items(), key=lambda kv: str(kv[1].get("at") or ""), reverse=True)[:RENAMED_MAX])
        _put(RENAMED_KEY, {"at": datetime.now(timezone.utc).isoformat(), "rows": rows})
        _renames_memo.clear()
    return changed


_REPORT_FILE = re.compile(r"/Archives/edgar/data/(\d+)/\d+/([a-z]{1,5})-20\d{6}\w*\.htm")


_NSE_FILE = re.compile(r"nseindia\.\w+/corporate/([A-Z0-9&-]{2,20})_\d{14}_")
RENAMED_IN_KEY = "stocks:renamed:IN"      # India's: {old symbol: {"to": the page symbol whose filings name it, "at"}}


def former_tickers(symbol: str, f: dict | None, region: str = "US") -> dict[str, int | str]:
    """{former ticker: its registrant's SEC number} a page's own filings say: a company files its reports as "psky-20260630.htm", its ticker on
    that day and the period, so SKYD's page still names PSKY after the old ticker's own page is gone. India the same: NSE keeps a filing as
    "TAJGVK_12112026125342_UFR30092026.pdf", the symbol on that day, so KRISHNAGVK's page names TAJGVK: {former symbol: the page's symbol}."""
    out = {}
    if region == "IN":
        for x in (f or {}).get("filings") or []:
            m = _NSE_FILE.search(str((x or {}).get("url") or "")) if isinstance(x, dict) else None
            if m and m.group(1) != symbol.upper():
                out[m.group(1)] = symbol.upper()
        return out
    for x in (f or {}).get("filings") or []:
        m = _REPORT_FILE.search(str((x or {}).get("url") or "").lower().replace("/archives", "/Archives")) if isinstance(x, dict) else None
        if m and m.group(2).upper() != symbol.upper():
            out[m.group(2).upper()] = int(m.group(1))
    return out


def keep_former_tickers(symbol: str, f: dict | None, region: str = "US") -> None:
    """A page's facts: the former tickers its filings name (former_tickers) kept with the renames (keep_formers)."""
    try:
        old = former_tickers(symbol, f, region)
    except Exception as ex:
        print("stock pages: former tickers not read:", symbol, str(ex)[:120])
        return
    keep_formers(old, region)


_formers_lock = threading.Lock()
_formers_seen: set[tuple[str, str]] = set()        # the former tickers settled in this process (kept, or found to be listed), so a page that names one costs no read; bounded


def keep_formers(old: dict, region: str = "US") -> bool:
    """Former tickers (former_tickers) kept with the renames, in one write, but for one that a listed company has today, or one kept already.
    Whether they were settled (False: the market's list isn't there to ask, or the storage failed)."""
    if not old:
        return True
    try:
        with _formers_lock:
            key, name = (RENAMED_KEY, "cik") if region == "US" else (RENAMED_IN_KEY, "to")
            have = dict(((_setting(key) or {}).get("rows")) or {})
            now = (((_setting(CIKS_KEY) or {}).get("rows")) or {}) if region == "US" else {} if list_degraded(region) else companies(region)
            if not now:
                return False
            new = {t: c for t, c in old.items() if t not in now and t not in have and (region == "US" or not find(region, t))}
            if new:
                day = date.today().isoformat()
                rows = {**have, **{t: {name: c, "at": day} for t, c in new.items()}}
                rows = dict(sorted(rows.items(), key=lambda kv: str((kv[1] or {}).get("at") or ""), reverse=True)[:RENAMED_MAX])
                _put(key, {"at": datetime.now(timezone.utc).isoformat(), "rows": rows})
                for t in new:
                    _renames_memo.pop(t, None)
        return True
    except Exception as ex:
        print("stock pages: former tickers not kept:", ",".join(list(old)[:5]), str(ex)[:120])
        return False


def note_formers(old: dict, region: str = "US") -> None:
    """keep_formers for a page only served or gone through, not built (PSKY's address stayed a 404 until SKYD's page was next built, though
    the stored page named it): the storage is asked once a ticker, not on every view."""
    old = {t: c for t, c in old.items() if (region, t) not in _formers_seen}
    if old and keep_formers(old, region):
        if len(_formers_seen) + len(old) > 2 * RENAMED_MAX:
            _formers_seen.clear()
        _formers_seen.update((region, t) for t in old)


def stored_cik(symbol: str) -> int | None:
    """The SEC number a US ticker's stored page names: its own (pages built since data100), else the one in its filings' SEC addresses."""
    f = ((_setting(f"stocks:page:US:{symbol}") or {}).get("facts")) or {}
    if not isinstance(f, dict):
        return None
    if str(f.get("cik") or "").isdigit():
        return int(f["cik"])
    for x in f.get("filings") or []:
        m = _CIK_IN_URL.search(str((x or {}).get("url") or "")) if isinstance(x, dict) else None
        if m:
            return int(m.group(1))
    return None


def us_renamed(symbol: str) -> str | None:
    """The page symbol of the registrant an old US ticker was (see above), or None. Kept an hour a ticker (a crawler's 404s read storage once),
    a None ten minutes: the first ones after a restart may only mean the SEC's list was not read yet."""
    s = (symbol or "").strip().upper()
    if not s or not callable(us_page_of_cik):
        return None
    hit = _renames_memo.get(s)
    if hit and time.time() - hit[0] < (3600 if hit[1] else 600):
        return hit[1]
    cik = None
    row = (((_setting(RENAMED_KEY) or {}).get("rows")) or {}).get(s)
    if isinstance(row, dict) and str(row.get("cik") or "").isdigit():
        cik = int(row["cik"])
    if cik is None:
        cik = stored_cik(s)
    try:
        page = us_page_of_cik(cik) if cik is not None else None
    except Exception:
        page = None
    page = page if page and page != s else None
    if len(_renames_memo) >= 2000:
        _renames_memo.pop(next(iter(_renames_memo)))
    _renames_memo[s] = (time.time(), page)
    return page


def rename_aliases(region: str) -> dict[str, list[str]]:
    """{old ticker: [its page symbol now]} of the renames kept, for search to take a renamed ticker typed to the company now."""
    if region == "IN":
        return {t: [str(r["to"])] for t, r in (((_setting(RENAMED_IN_KEY) or {}).get("rows")) or {}).items() if isinstance(r, dict) and r.get("to")}
    if region != "US" or not callable(us_page_of_cik):
        return {}
    out = {}
    for t, row in ((((_setting(RENAMED_KEY) or {}).get("rows")) or {}).items()):
        try:
            page = us_page_of_cik(int(row["cik"])) if isinstance(row, dict) else None
        except Exception:
            page = None
        if page and page != t:
            out[t] = [page]
    return out


def current_symbol(region: str, symbol: str) -> str:
    """A symbol as its page has it now: itself when it has a page (or nothing says otherwise), else the page it was renamed to (renamed_to)."""
    s = (symbol or "").strip().upper()
    if not s or region not in REGIONS.values():
        return symbol
    try:
        if find(region, s):
            return symbol
        return renamed_to(region, s) or symbol
    except Exception:
        return symbol


def renamed_to(region: str, symbol: str) -> str | None:
    """The page symbol a company's old ticker now has (ZOMATO -> ETERNAL), for a ticker with no page of its own: the address
    then redirects there for good, so the pages Google found under the old ticker pass to the new one. None for a ticker
    nothing says was renamed, which stays a 404."""
    cur = (symbol or "").strip().upper()
    if not cur or len(cur) > 20 or region not in REGIONS.values():
        return None
    seen = {cur}
    for _ in range(RENAME_HOPS):
        nxt = _rename_of(region, cur)
        if not nxt or nxt in seen:
            return None
        seen.add(nxt)
        hit = find(region, nxt)
        if hit:
            return hit[0]
        cur = nxt
    return None


share_class_page = None          # (US ticker) -> the page symbol of the same company's other class, or None (set by main)


def path(region: str, symbol: str) -> str:
    return f"/stocks/{region.lower()}/{quote(symbol, safe='-.')}"


def page_path(region: str, symbol: str) -> str | None:
    """The address a public page may link a company to: its page, the page of the company it was renamed to or merged into, or None when it has
    none (gone from the market, a trust, a symbol that names no company). The one rule for every public page's links, so none leads to a
    404. While the market's list of companies can't be read, or was never read, the address stays (it answers "ask again" then, not 404)."""
    s = (symbol or "").strip().upper()
    if not s:
        return None
    try:
        hit = find(region, s)
        page = hit[0] if hit else renamed_to(region, s)
        if page:
            return None if page in no_page_symbols(region) else path(region, page)
        return path(region, s) if list_degraded(region) or not companies(region) else None
    except Exception as ex:
        print("stock pages: link not checked:", region, s, str(ex)[:120])
        return None


def linked(region: str, symbol: str, label: str) -> str:
    """`label` (HTML) linked to the company's public page, or as it is when there is none (page_path)."""
    to = page_path(region, symbol)
    return f'<a href="{e(to)}">{label}</a>' if to else label


def not_a_company(region: str | None, symbol: str) -> str | None:
    """What a symbol with no company page is, when it's plainly a fund or an index: "an ETF", "an index"…; None when
    nothing can be said (a mistyped or delisted symbol)."""
    s = (symbol or "").strip().upper()
    if region == "IN":
        kind = instrument_kinds.classify(s)
        if kind.startswith("etf"):
            return "an exchange-traded fund (ETF)"
        if kind == "reit":
            return "a REIT (a real-estate trust's units)"
        if kind == "invit":
            return "an InvIT (an infrastructure trust's units)"
        if kind == "sgb":
            return "a Sovereign Gold Bond"
        if IN_INDEX.match(s):
            return "an index"
    if region == "US":
        if s in US_FUNDS:
            return "an exchange-traded fund (ETF)"
        if s in US_INDICES:
            return "an index"
    return None


# ---------- the market's last close ----------
def settle(region: str | None) -> int:
    """Seconds after a market's close before its closing prices are taken as final."""
    return SETTLE_BY.get(region or "", SETTLE)


def close_of(region: str, d: date) -> str | None:
    """The market's closing time ("HH:MM") on a day: the calendar's (early closes included), else its usual hours."""
    from .data.calendar import day_close
    from .data.markets import BY_ID
    return day_close(region, d) or ((BY_ID.get(region) or {}).get("hours") or {}).get("close")


def next_settle(region: str, now: datetime | None = None) -> datetime | None:
    """When the market's next close settles (its close plus settle(region)), after `now`; None without its hours."""
    from .data.calendar import is_trading_day
    from .data.markets import BY_ID
    m = BY_ID.get(region) or {}
    if not (m.get("hours") or {}).get("close"):
        return None
    tz = ZoneInfo(m.get("tz") or "UTC")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    d = local.date()
    for _ in range(15):
        hh, mm = (close_of(region, d) or m["hours"]["close"]).split(":")
        at = datetime.combine(d, dtime(int(hh), int(mm)), tz) + timedelta(seconds=settle(region))
        if at > local and is_trading_day(region, d):
            return at
        d += timedelta(days=1)
    return None


OFFICIAL_WAIT_CACHE = "public, max-age=300, s-maxage=900, stale-while-revalidate=300"   # an India page at the close, before the official close
OFFICIAL_BY_HOUR = 9           # India hour of the next morning after which a day's official close is no longer waited for (official_close.settled)


def edge_cache(regions, now: datetime | None = None) -> str:
    """CACHE_CONTROL with the edge's copy ending at the next settle point of the page's market(s), at most a day (LIVE3-002: a page
    stored at the 3 Nov close and cached that evening was served with "the market has closed since" until the evening of 4 Nov, as
    s-maxage was a day whatever the clock). Past that point the edge serves its copy once while it reads the page again
    (stale-while-revalidate), so a crawler still never waits on a cold build. No job: the header alone does it."""
    now = now or datetime.now(timezone.utc)
    left = [int((n - now).total_seconds()) for n in (next_settle(r, now) for r in regions if r) if n]
    if not left or min(left) >= 86400:
        return CACHE_CONTROL
    s = max(MIN_CACHE, min(left))
    return f"public, max-age={min(300, s)}, s-maxage={s}, stale-while-revalidate=604800"


def official_due(f: dict, now: datetime | None = None) -> bool:
    """An India page at its market's latest close whose price isn't the exchange's official close yet (it comes in the evening)."""
    if f.get("region") != "IN" or f.get("price_official") or not is_close(f):
        return False
    try:
        day = last_close("IN", now)[0]
    except Exception:
        return False
    if str(f.get("price_at") or "")[:10] != day.isoformat():
        return False
    by = datetime.combine(day + timedelta(days=1), dtime(OFFICIAL_BY_HOUR, 0), ZoneInfo("Asia/Kolkata"))
    return (now or datetime.now(timezone.utc)) < by


def cache_control(region: str | None, f: dict | None = None, now: datetime | None = None) -> str:
    """A company page's Cache-Control: a minute (BEHIND_CACHE) for a page whose price is from before its market's latest close, so
    that page follows its refresh within a minute or two and never says "the market has closed since" for long after it has caught up
    (R13-006); a quarter of an hour for an India page at the close whose official close isn't in yet (LIVE3-002); otherwise kept until
    the market's next settle point, at most a day (edge_cache). A page that is up to date says "As of <the close>" and stays true of
    that close until the next one (SEO-1: the day-long copy that ends then still spares a crawler most cold builds)."""
    if f and region and (f.get("without_lists") or behind(f, now)):
        return BEHIND_CACHE
    if f and region == "IN" and official_due(f, now):
        return OFFICIAL_WAIT_CACHE
    return edge_cache([region], now) if region else CACHE_CONTROL


def html_ttl(region: str | None, now: datetime | None = None) -> int:
    """How long a rendered page is kept in memory: ten minutes, never past the market's next settle point."""
    nxt = next_settle(region, now) if region else None
    if nxt is None:
        return 600
    return max(MIN_CACHE, min(600, int((nxt - (now or datetime.now(timezone.utc))).total_seconds())))


def last_close(region: str, now: datetime | None = None) -> tuple[date, datetime]:
    """(day, when) of the market's latest settled close: the latest trading day whose close was at least settle(region)
    ago. Before then, today's candle is still a session in progress (or not yet the official close), not a close."""
    return last_session(region, now, settle(region))


def last_session(region: str, now: datetime | None = None, after: int = 0) -> tuple[date, datetime]:
    """(day, when) of the latest trading day whose close was at least `after` seconds ago (LIVE11A-007: a reader that takes the day's
    last candle before the official close is out)."""
    from .data.calendar import is_trading_day
    from .data.markets import BY_ID
    m = BY_ID.get(region) or {}
    tz = ZoneInfo(m.get("tz") or "UTC")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    d = local.date()
    for _ in range(15):
        hh, mm = (close_of(region, d) or "23:59").split(":")
        at = datetime.combine(d, dtime(int(hh), int(mm)), tz)
        if is_trading_day(region, d) and at + timedelta(seconds=after) <= local:
            return d, at
        d -= timedelta(days=1)
    hh, mm = (close_of(region, d) or "23:59").split(":")
    return d, datetime.combine(d, dtime(int(hh), int(mm)), tz)


SETTLING_MARKETS = ("US",)      # where the app's prices say they are still settling after the bell (India: R8B-001's official close)


def settling(region: str, now: datetime | None = None) -> str | None:
    """The day (ISO) whose closing prints are still settling: from a trading day's close until settle(region) after it,
    in a market whose app prices say so; None otherwise. R13-005: from 16:00 to about 16:30 ET the company header, the
    scans and the chart showed provisional prints, all labelled "Last close" and disagreeing by a few cents."""
    if region not in SETTLING_MARKETS:
        return None
    from .data.calendar import is_trading_day
    from .data.markets import BY_ID
    m = BY_ID.get(region) or {}
    tz = ZoneInfo(m.get("tz") or "UTC")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    close = close_of(region, local.date())
    if not close:
        return None
    hh, mm = close.split(":")
    at = datetime.combine(local.date(), dtime(int(hh), int(mm)), tz)
    try:
        trading = is_trading_day(region, local.date())
    except Exception:
        return None
    return local.date().isoformat() if trading and at <= local < at + timedelta(seconds=settle(region)) else None


DUE_AT = {"IN": "18:30 IST"}     # when the evening's stored numbers (breadth, screens, public pages) are usually in


def day_due(region: str, have: str | None, now: datetime | None = None, due: str | None = None, during: bool = False) -> dict | None:
    """When numbers stored once a day are still of an older session than the one that closed today: {"day" (today's
    session), "due" (about when its numbers come, or None)}; else None. A page then says "Latest: 8 Oct · 9 Oct due
    about 18:30 IST" instead of "Today's numbers · 8 Oct" on the evening of 9 Oct (R8B-008). `due` names another time
    than DUE_AT's. With `during`, a session still trading counts too, answered with "during": True (R9R-007: the US
    breadth page said "Today's numbers · 8 Oct" three minutes after the US open, with no live view to explain it)."""
    from .data.calendar import is_trading_day
    from .data.markets import BY_ID
    if not have:
        return None
    m = BY_ID.get(region) or {}
    tz = ZoneInfo(m.get("tz") or "UTC")
    oh, om = ((m.get("hours") or {}).get("open") or "00:00").split(":")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    d = local.date()
    if not is_trading_day(region, d) or str(have)[:10] >= d.isoformat():
        return None
    hh, mm = (close_of(region, d) or "23:59").split(":")
    closed = local >= datetime.combine(d, dtime(int(hh), int(mm)), tz)
    if not closed and not (during and local >= datetime.combine(d, dtime(int(oh), int(om)), tz)):
        return None
    out = {"day": d.isoformat(), "due": due or DUE_AT.get(region)}
    return out if closed else {**out, "during": True}


def session_day(region: str, now: datetime | None = None) -> date:
    """The trading session a price read now belongs to: today once the market has opened, else the latest trading day
    before (R7V-004: a price read at 07:15 in India on 9 Oct is 8 Oct's, not 9 Oct's)."""
    from .data.calendar import is_trading_day
    from .data.markets import BY_ID
    m = BY_ID.get(region) or {}
    tz = ZoneInfo(m.get("tz") or "UTC")
    hh, mm = ((m.get("hours") or {}).get("open") or "00:00").split(":")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    d = local.date()
    for _ in range(15):
        if is_trading_day(region, d) and datetime.combine(d, dtime(int(hh), int(mm)), tz) <= local:
            return d
        d -= timedelta(days=1)
    return d


def closed_bars(bars: list[dict], region: str | None, now: datetime | None = None) -> list[dict]:
    """Daily candles up to the market's latest settled close: a session still trading (or only just shut) is left out,
    so the last candle is always a close."""
    if not region or not bars:
        return bars
    day = last_close(region, now)[0].isoformat()
    return [b for b in bars if str(b.get("t") or "")[:10] <= day]


# ---------- the facts on a page ----------
def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


NEW_LISTING_DAYS = 340         # candles reaching back less than this are of a share listed within the year (as intel/company.py counts it)
RANGE_DAYS = 365               # the 1-year range runs over exactly this many days back from the last close
RANGE_SLACK = 1.25             # an exchange figure further than this from the candle's is another basis (an unadjusted one)


def year_bars(bars: list[dict]) -> list[dict]:
    """The candles of the last 365 days: those dated after the same date a year before the last candle (R10V-003: the
    last 252 candles of TITAN reached back to 3 Oct 2025, 371 days before 9 Oct 2026, and showed that day's low)."""
    last = str(bars[-1].get("t") or "")[:10] if bars else ""
    try:
        start = (date.fromisoformat(last) - timedelta(days=RANGE_DAYS)).isoformat()
    except ValueError:
        return bars[-252:]
    return [b for b in bars if str(b.get("t") or "")[:10] > start]


def year_low_high(bars: list[dict]) -> tuple[float | None, float | None]:
    """The lowest low and highest high of the last 365 days of daily candles (year_bars): the one 1-year window every
    page uses, the app's company page, the public pages, the screens built from them (R12-003: the app's TITAN low was
    ₹3,401.00 of 6 Oct 2025, 368 days back, from its last 252 candles, against the public page's ₹3,506.50)."""
    year = year_bars(bars) if bars else []
    highs = [x for x in (_num(b.get("h")) for b in year) if x is not None]
    lows = [x for x in (_num(b.get("l")) for b in year) if x is not None]
    return (min(lows) if lows else None), (max(highs) if highs else None)


# The broker's daily candles of an Indian stock are adjusted back for an extraordinary dividend, one above 2% of the price
# the day before it went ex (the exchange's rule for its derivatives): every candle before the ex-date is scaled by
# (P - D) / P (R12-001: INFY's ₹25 of 10 Jun 2026, 2.12% of its 1,180.30 close, scaled its 3 Feb 2026 high of 1,728.00 to
# 1,691.40; ULTRACEMCO's ₹240 of 30 Jul 2026, 2.00% of 11,998.00, took its 13,110.00 high to 12,848 and its 10,325.00 low
# to 10,118, a print no session had). A 1-year range is of prices as they traded, so the adjustment is undone for it.
EXTRA_DIVIDEND = 0.0198        # a dividend above this share of the cum-dividend close was adjusted for (2%, less rounding)
TRADED_MATCH = 0.006           # another source's as-traded candle within this of the undone close is the same session's print


def dividend_list(rows, restate: bool = False) -> list[dict]:
    """[{"date", "amount"}] from a dividends list in either shape: the price history's ({"date", "amount"}) or the
    corporate actions card's ({"ex_date", "kind": "dividend", "amount"}). `restate`: each amount as declared, divided by
    the factor of every split or bonus in the list with a later ex-date, to the price after them (the exchange's amounts
    are per share at the time; the price history's are already adjusted)."""
    out = []
    later = restating_actions(rows) if restate else []
    for d in rows or []:
        if not isinstance(d, dict) or (d.get("kind") not in (None, "dividend")):
            continue
        day, amt = str(d.get("date") or d.get("ex_date") or "")[:10], _num(d.get("amount"))
        if day and amt and amt > 0:
            from .corp_actions import is_special
            parted = _parted_after(rows, d, day)
            out.append({"date": day, "amount": amt / restated_by(later, day), **({"parted": parted} if parted else {}), **({"special": True} if is_special(d) else {}),
                        **({"named": True} if d.get("region") == "IN" or d.get("sub") in ("interim", "final") else {})})
    return out


def _parted_after(rows, d: dict, day: str) -> list[list]:
    """[[ex-date, the part of the price that stayed with the company, or None when that isn't known]] of each business split off after a dividend,
    for the one rule (dividends.of_today). India: the exchange's list, and the company's own. A US history is in today's terms already (1.0)."""
    from . import demergers
    region, sym = d.get("region"), str(d.get("symbol") or "").upper()
    if region not in ("IN", "US") or not sym:
        return []
    acts = {a["ex_date"]: a for a in demergers.known(region, sym)}
    acts.update({str(a["ex_date"])[:10]: a for a in rows or [] if isinstance(a, dict) and a.get("kind") == "demerger" and a.get("ex_date")})
    if region == "US":
        return [[ex, 1.0] for ex in sorted(acts) if ex > day and (demergers.ratio_of(acts[ex]) or 0) > 1.03]
    # (a price history's own dividends may be stepped its own way: not known)
    return [[ex, demergers.kept(sym, ex) if d.get("ex_date") else None] for ex in sorted(acts) if ex > day and demergers.named(acts[ex])]


def special_in_year(dividends: list[dict], as_of: str | None) -> float | None:
    """The special dividends with an ex-date in the year to `as_of`, per share, which dividend_yield leaves out; None when none."""
    got = div_rules.year(dividends, as_of)
    return round(got["special"], 2) or None if got else None


def restating_actions(rows) -> list[tuple[str, float]]:
    """(ex-date, factor) of each split or bonus in a corporate actions list."""
    from .corp_actions import adjusts
    return [(str(a.get("ex_date") or "")[:10], a["factor"]) for a in rows or [] if isinstance(a, dict) and adjusts(a)]


def restated_by(actions: list[tuple[str, float]], day: str) -> float:
    """The product of the factors of the splits and bonuses with an ex-date after `day`."""
    out = 1.0
    for ex, f in actions:
        if ex > day:
            out *= f
    return out


def as_traded(bars: list[dict], dividends, reference=None, symbol: str | None = None) -> list[dict]:
    """Daily candles as the exchange printed them: the broker's scaling for each extraordinary dividend (see
    EXTRA_DIVIDEND) undone on the candles before its ex-date. A candle the broker scaled has the close (P - D) the day
    before the ex-date, so the dividend's share of the price is D / (close + D), and the scale close / (close + D).
    The broker rounds the scaled prices, so an undone price can be a tick or so off: `reference()`, when given, is called
    only if something was undone and gives another source's daily candles of the same listing as traded; a candle whose
    close agrees with the undone one (TRADED_MATCH) takes that candle's own prices. The candles given are not changed;
    the ones undone carry "traded": True. A dividend from before `symbol` split off a business stays as the broker has it: the candles before
    that day are set level (demergers.py), and a dividend per share of the whole company is no share of a level price."""
    if not bars:
        return bars
    divs = sorted(dividend_list(dividends), key=lambda d: d["date"], reverse=True)
    if divs and symbol:
        from . import demergers
        parted = max((a["ex_date"] for a in demergers.since("IN", symbol, str(bars[0].get("t") or "")[:10], str(bars[-1].get("t") or "")[:10]) if demergers.named(a)), default="")
        divs = [d for d in divs if d["date"] > parted]
    if not divs:
        return bars
    days = [str(b.get("t") or "")[:10] for b in bars]
    out = None
    for d in divs:                                  # newest first: an older one's close is read with the newer undone
        i = next((k for k, day in enumerate(days) if day >= d["date"]), None)
        if not i:                                   # after the last candle, or before the first: nothing to undo
            continue
        cur = out or bars
        prev = _num(cur[i - 1].get("c"))
        if not prev or prev <= 0 or d["amount"] / (prev + d["amount"]) <= EXTRA_DIVIDEND:
            continue
        k = (prev + d["amount"]) / prev
        out = list(cur)
        for j in range(i):
            b = out[j]
            out[j] = {**b, **{x: round(_num(b[x]) * k, 2) for x in ("o", "h", "l", "c") if _num(b.get(x)) is not None},
                      "traded": True}
    if out is None:
        return bars
    if reference:
        try:
            ref = {str(r.get("t") or "")[:10]: r for r in (reference() or []) if isinstance(r, dict)}
        except Exception as ex:                     # the undone candles rather than none
            print("as-traded candles: reference not read:", str(ex)[:120])
            ref = {}
        for j, b in enumerate(out):
            r = ref.get(days[j]) if b.get("traded") else None
            rc, bc = (_num(r.get("c")), _num(b.get("c"))) if r else (None, None)
            if rc and bc and abs(rc / bc - 1) <= TRADED_MATCH and all(_num(r.get(x)) is not None for x in ("o", "h", "l")):
                out[j] = {**b, **{x: float(r[x]) for x in ("o", "h", "l", "c")}}
    return out


def broker_as_traded(bars: list[dict], symbol: str) -> list[dict]:
    """An Indian stock's daily candles from the broker as the exchange printed them, for the trend scans and the breadth run
    (LIVE21B-013): the broker scales every candle before an extraordinary dividend's ex-date (see EXTRA_DIVIDEND), so a 52-week
    low read from its candles was a price no session had. ONGC's ₹8 of 9 Nov 2026 (3.4% of its close) took its 8 Oct low of
    ₹218.53 to ₹211.08, and "Near 52-week low" (the close within 5%) missed it at ₹223.46, 2.3% above the low its own page
    shows. The dividends are the company's stored list (no source is read); without one, the candles as they are."""
    if not bars or not symbol:
        return bars
    try:
        from . import corp_actions
        divs = dividend_list(corp_actions.actions_for("IN", str(symbol).upper(), None, fetch=False), restate=True)
    except Exception as e:                       # the candles as they are rather than none
        print("as-traded candles:", symbol, str(e)[:120])
        return bars
    return held_to_exchange(as_traded(bars, divs, symbol=symbol) if divs else bars, symbol)


def held_to_exchange(bars: list[dict], symbol: str) -> list[dict]:
    """An Indian stock's candles, undone (as_traded), held to the exchange's newest 52-week report (fit_to_exchange_range). A candle already
    brought out to the exchange's high (official_close.widen_to_range) was scaled up a second time when the dividend was undone: INFY's high of
    3 Feb 2026 drew as 1,805.83 beside a 52-week high of 1,728.00 (the owner's review, December 2026)."""
    if not bars:
        return bars
    try:
        from . import official_close
        rep = official_close.ranges() or {}
        return fit_to_exchange_range(bars, official_close.range_row(symbol, rep), rep.get("day"), official_close.report_through(rep))
    except Exception as e:                       # the candles as they are rather than none
        print("52-week report for candles:", symbol, str(e)[:120])
        return bars


def fit_to_exchange_range(bars: list[dict], row, report_day: str | None, through: str | None = None) -> list[dict]:
    """Daily candles held to the exchange's own 52-week high and low for the stock (`row`: [high, its day, low, its day],
    from the report of `report_day`; official_close.ranges). A candle's extreme beyond the exchange's, within the report's
    year, is a stray print the exchange doesn't count (R10V-003: ULTRACEMCO's 10,118.00 low matched no bar of the
    exchange's or any price history, whose lowest was 10,325.00 on 23 Mar 2026): it is brought back to the exchange's
    figure. A candle short of the exchange's high or low on the day the report names is brought out to it (INFY's
    1,728.00 of 3 Feb 2026, which the broker's candle clipped at 1,691.40). A figure further than RANGE_SLACK off is another
    basis (unadjusted), and left alone. The candles given are not changed. `through`: the newest session the report's own
    figures cover (official_close.report_through); a candle after it is never brought back, since the report can't know its
    prints (LIVE12B-015: the report of 17 Nov still ended on 16 Nov, so ETERNAL's 378.00 high of 17 Nov was cut to its own
    close, 375.05, and "vs 52-week high" read 0.0% instead of -0.8%)."""
    if not bars or not row or not report_day or len(row) < 4:
        return bars
    hi, hi_day, lo, lo_day = row[:4]
    try:
        start = (date.fromisoformat(report_day) - timedelta(days=RANGE_DAYS + 1)).isoformat()
    except ValueError:
        return bars
    covered = min(report_day, str(through)[:10]) if through else report_day
    out = None
    for i, b in enumerate(bars):
        d = str(b.get("t") or "")[:10]
        if not d or d > report_day:
            continue
        stray_ok = d <= covered           # a print beyond the report's figures is called stray only on a session the report covers
        h, l, c = _num(b.get("h")), _num(b.get("l")), _num(b.get("c"))
        # (a candle's extremes are never brought inside its own close: the exchange's figure leaves out a closing auction's print, and
        # a page whose "Last close" is beyond its own 1-year range is wrong, RC4-011)
        top = lambda v: max(float(v), c) if c is not None else float(v)         # noqa: E731
        bottom = lambda v: min(float(v), c) if c is not None else float(v)      # noqa: E731
        nb = None
        if hi and h is not None:
            if d == hi_day and h < hi <= h * RANGE_SLACK:
                nb = {**b, "h": top(hi)}
            elif stray_ok and d >= start and h > hi and h <= hi * RANGE_SLACK:
                nb = {**b, "h": top(hi)}
        if lo and l is not None:
            if d == lo_day and l > lo >= l / RANGE_SLACK:
                nb = {**(nb or b), "l": bottom(lo)}
            elif stray_ok and d >= start and l < lo and l >= lo / RANGE_SLACK:
                nb = {**(nb or b), "l": bottom(lo)}
        if nb:
            out = out or list(bars)
            out[i] = nb
    return out if out is not None else bars


FLAT_SESSIONS = 5              # (acc113, LIVE20-005) this many closed sessions in a row with no trade or open = high = low = close: a stale price


def flat_sessions(bars: list[dict]) -> int:
    """How many of the latest closed sessions in a row show no trade: no volume, or open, high, low and close all the same price (a thin
    OTC share's standing quote, WBHC's $6.83 bn of deck value on a flat candle). 0 when the last session traded."""
    n = 0
    for b in reversed(bars or []):
        o, h, l_, c = (_num(b.get(k)) for k in ("o", "h", "l", "c"))
        if c is not None and o == h == l_ == c:
            n += 1
        else:
            break
    return n


THIN_TRADED = 10               # acc123 (LIVE21 N-09): fewer sessions than this with a trade in the last 30 make a share thin: no one-year return or price sentence
THIN_WINDOW = 30


def traded_sessions(bars: list[dict], n: int = THIN_WINDOW) -> int | None:
    """acc123: how many of the latest `n` sessions show a trade (an open, high, low and close that are not all one price, and a volume when
    the bar has one); None with fewer than `n` sessions (a new listing is not thin by this rule)."""
    last = [b for b in bars or [] if isinstance(b, dict)][-n:]
    if len(last) < n:
        return None
    k = 0
    for b in last:
        o, h, l_, c = (_num(b.get(x)) for x in ("o", "h", "l", "c"))
        v = _num(b.get("v"))
        if c is not None and not (o == h == l_ == c) and v != 0:
            k += 1
    return k


def is_thin(bars: list[dict]) -> bool:
    got = traded_sessions(bars)
    return got is not None and got < THIN_TRADED


def price_facts(bars: list[dict], region: str | None = None, now: datetime | None = None, who: tuple[str, str | None] | None = None) -> dict:
    """The last close, its date and the range over the last 365 days of daily candles. With `region`, only closed
    sessions count (see closed_bars), so the price is the close of the day it's dated. With `who` (region, symbol), a history cut at a
    demerger whose first price couldn't be read has no year's range and is no new listing (demergers.level)."""
    bars = closed_bars(bars, region, now)
    if not bars:
        return {}
    low, high = year_low_high(bars)
    out = {"price": _num(bars[-1].get("c")), "price_at": str(bars[-1].get("t") or "")[:10], "price_basis": "close",
           "high52": high, "low52": low, "price_official": bool(bars[-1].get("official")),
           "price_flat": flat_sessions(bars), **({"thin_trading": True} if is_thin(bars) else {})}
    if who:
        from . import demergers
        if cut := demergers.cut_from(*who, bars):
            return {**out, "high52": None, "low52": None, "cut_on": cut}
    # a share listed within the year: its range is since its first day of trading, and the page says so (RC1-007: ZETWERK's
    # "1-year range" two days after listing)
    try:
        first, last = str(bars[0].get("t") or "")[:10], out["price_at"]
        if (date.fromisoformat(last) - date.fromisoformat(first)).days < NEW_LISTING_DAYS:
            out["range_since"] = first
    except ValueError:
        pass
    return out


MOVE_BOUNDS = (0.6, 1.7)      # a day's move beyond this is a split or bonus, not the price: ratios are not scaled by it


def split_since(region: str, symbol: str | None, since) -> bool:
    """Whether a split or bonus of the company has an ex-date after `since` (a day, or a time, as ISO text), from the
    stored corporate actions (no read of any source). False without a symbol or a stored history."""
    since = str(since or "")[:10]
    if not symbol or not since:
        return False
    try:
        from .corp_actions import actions_for
        return any(ex > since for ex, _ in restating_actions(actions_for(region, symbol, None, fetch=False)))
    except Exception:
        return False


def can_reprice(old, new, region: str = "IN", symbol: str | None = None, since=None) -> bool:
    """Whether ratios worked out at the price `old` can be scaled to `new`: not across a move outside MOVE_BOUNDS, and not
    across a split or bonus with an ex-date after `since` (it changes the price, not the company's value)."""
    if not (MOVE_BOUNDS[0] <= new / old <= MOVE_BOUNDS[1]):
        return False
    return not (since and abs(new / old - 1) > 0.03 and split_since(region, symbol, since))


def with_new_close(f: dict, bars: list[dict], analyse=None) -> dict:
    """A page's facts at a newer close (already only closed sessions): the price, its date and the year's range from
    the candles, the trend when `analyse` is given, and the market value and P/E scaled by the price's move (shares and
    profit as reported), the dividend yield against it. Unchanged when the candles have no newer close."""
    new = price_facts(bars, who=(f.get("region") or "IN", f.get("symbol"))) if bars else {}
    old_p, new_p = _num(f.get("price")), _num(new.get("price"))
    newer = str(new.get("price_at") or "") > str(f.get("price_at") or "")
    # a last trade (no candles when the page was built) gives way to that session's close (R7V-004)
    same_day_close = not is_close(f) and str(new.get("price_at") or "") == str(f.get("price_at") or "")
    if not new_p or new_p <= 0 or not (newer or same_day_close):
        return f
    out = {**f, **{k: new[k] for k in ("price", "price_at", "price_basis", "high52", "low52", "price_official", "price_flat", "thin_trading") if new.get(k) is not None}}
    if old_p and old_p > 0 and can_reprice(old_p, new_p, f.get("region") or "IN", f.get("symbol"), f.get("price_at")):
        k = new_p / old_p
        for key in ("market_cap", "pe"):
            if _num(f.get(key)) is not None:
                out[key] = round(_num(f[key]) * k, 2)
        if _num(f.get("div_yield")) is not None:
            out["div_yield"] = round(_num(f["div_yield"]) / k, 2)
    if analyse:
        try:
            t = analyse(bars) or {}
            # a read with too few candles for the 150-day average has no Stage: the page's own stays rather than going
            # blank (DE-009: TCS and INFY had no Stage in the screens, while their candles give Stage 1)
            if t.get("stage") is not None or f.get("stage") is None:
                out.update({k: t.get(k) for k in ("stage", "stage_days", "st_up", "st_days")})
        except Exception:                 # too few candles for the trend: the old one stays
            pass
    return out


def with_official_close(f: dict, close, day_range: tuple | None = None) -> dict:
    """A page's facts with the exchange's official close of the same day in place of the candle's last trade
    (R7O-004): the market value and P/E move with it, the dividend yield against it, the year's range takes it in, and the
    session's own high and low from the same file when given (LIVE11B-012: a high made that day was left out of the range, so
    "vs 52-week high" read 0.0% for ETERNAL at 375.05 under its 378.00 high of the day)."""
    old, new = _num(f.get("price")), _num(close)
    if not new or new <= 0:
        return f
    if day_range:
        f = with_day_range(f, new, *day_range)
    out = {**f, "price_official": True, "price_basis": "close"}
    if not old or old <= 0 or old == new:
        return out
    k = new / old
    out["price"] = new
    if can_reprice(old, new):
        for key in ("market_cap", "pe"):
            if _num(f.get(key)) is not None:
                out[key] = round(_num(f[key]) * k, 2)
        if _num(f.get("div_yield")) is not None:
            out["div_yield"] = round(_num(f["div_yield"]) / k, 2)
    if _num(f.get("high52")) is not None and new > _num(f["high52"]):
        out["high52"] = new
    if _num(f.get("low52")) is not None and new < _num(f["low52"]):
        out["low52"] = new
    return out


def with_day_range(f: dict, close: float, high, low) -> dict:
    """The year's range widened by one session's high and low (never narrowed), each a print of that session: a high at or above
    the close and a low at or below it, within RANGE_SLACK of the page's range (a figure beyond it is another basis)."""
    hi, lo, cur_hi, cur_lo = _num(high), _num(low), _num(f.get("high52")), _num(f.get("low52"))
    out = dict(f)
    if hi is not None and hi >= close and cur_hi is not None and cur_hi < hi <= cur_hi * RANGE_SLACK:
        out["high52"] = hi
    if lo is not None and 0 < lo <= close and cur_lo is not None and cur_lo / RANGE_SLACK <= lo < cur_lo:
        out["low52"] = lo
    return out


RANGE_SLACK = 1.25      # as official_close.RANGE_SLACK: a report figure this far beyond the page's is another basis (unadjusted)


def with_week52_report(f: dict | None, report: dict | None, symbol: str | None = None) -> dict | None:
    """A page's facts with the exchange's own 52-week high and low taken in (never narrowing the range): a page stored
    before that report widened the candles kept the candles' range (R10O-007: the public INFY page read ₹1,691.40 after the
    app, on the corrected candles, read ₹1,728.00). Served that way, with no rebuild, so every stored page agrees with the
    app from the first request. `report` is official_close.ranges(): {"rows": {symbol: [high, day, low, day]}}."""
    if not f or f.get("region") != "IN":
        return f
    from .official_close import range_row
    row = range_row(symbol or f.get("symbol") or "", report)        # None for a report on the basis before a split
    if not row:
        return f
    hi, lo = _num(row[0]), _num(row[2])
    # LIVE1B-074: the exchange's report lags a session, so its 52-week window starts a day earlier than the page's own year: a high or low it
    # set on a day before the page's year (SBIN's ₹906.00 of 27 Oct 2025 on a page of 28 Oct 2026) is not this page's
    try:
        start = (date.fromisoformat(str(f.get("price_at") or "")[:10]) - timedelta(days=RANGE_DAYS)).isoformat()
    except ValueError:
        start = None
    if start:
        hi = hi if str(row[1] or "")[:10] > start else None
        lo = lo if str(row[3] or "")[:10] > start else None
    cur_hi, cur_lo = _num(f.get("high52")), _num(f.get("low52"))
    out = dict(f)
    if hi is not None and cur_hi is not None and cur_hi < hi <= cur_hi * RANGE_SLACK:
        out["high52"] = hi
    if lo is not None and cur_lo is not None and cur_lo / RANGE_SLACK <= lo < cur_lo:
        out["low52"] = lo
    # a figure in whole rupees (the fundamentals source's, cut down, when the page was built with no daily candles; the
    # page says so with range_whole) with the exchange's within a rupee of it: the same price, to the paisa (DK-028: TCS
    # ₹1,976.00 against 1,976.80, INFY ₹980.00 against 980.40). A page stored before that was marked is told by the
    # figure being whole.
    whole = lambda v: v is not None and v == int(v)          # noqa: E731
    if hi is not None and cur_hi is not None and 0 < abs(hi - cur_hi) < 1 and (f.get("range_whole") or whole(cur_hi)):
        out["high52"] = hi
    if lo is not None and cur_lo is not None and 0 < abs(lo - cur_lo) < 1 and (f.get("range_whole") or whole(cur_lo)):
        out["low52"] = lo
    return out if (out.get("high52"), out.get("low52")) != (f.get("high52"), f.get("low52")) else f


def dividend_yield(dividends: list[dict], price, as_of: str | None) -> float | None:
    """The regular dividends with an ex-date in the year to `as_of`, per share, as a share of `price` (%), by the one rule (app/dividends.py: a
    special dividend is left out, and shown apart). 0 when the year had none: the price history lists every dividend, so none is a fact, not a
    gap. None without a price."""
    got = div_rules.shown(dividends, price, as_of)
    return got["div_yield"] if got else None


DIV_KEYS = ("div_yield", "div_special", "div_special_at", "div_special_n", "div_parted", "div_parted_out", "div_rule")


def with_regular_yield(region: str, symbol: str, f: dict | None, rows=None) -> dict | None:
    """A stored page's facts with their dividend yield worked out by today's rule from the company's stored dividends list, when the page was
    built before the rule or shows a special dividend (which leaves the 12 months in time); no source is read, nothing is built. Unchanged
    without a stored list. `rows`: the list, when the caller has it."""
    if not isinstance(f, dict) or _num(f.get("price")) is None or not f.get("price_at") or (_num(f.get("div_yield")) is None and not f.get("div_parted_out")):
        return f
    from . import demergers
    at = div_rules._day(f["price_at"])
    if (f.get("div_rule") or 0) >= div_rules.RULE and not f.get("div_special") and not f.get("div_parted") and not (
            at and demergers.since(region, symbol, (at - timedelta(days=365)).isoformat(), at.isoformat())):
        return f
    try:
        from . import corp_actions
        rows = corp_actions.hist_load(region, symbol)["rows"] if rows is None else rows
    except Exception:
        return f
    divs = dividend_list(rows, restate=region == "IN")
    got = div_rules.shown(divs, f["price"], f["price_at"]) if divs else None
    return {**{k: v for k, v in f.items() if k not in ("div_parted", "div_parted_out")}, **got} if got else f


def _latest_sales(f: dict):
    """The latest year's revenue from the page's own table, when it is in the market value's unit."""
    unit, cap_unit = str(f.get("unit") or ""), str(f.get("market_cap_unit") or "")
    if not unit or unit != cap_unit:
        return None
    vals = [_num(y.get("sales")) for y in f.get("years") or []]
    vals = [v for v in vals if v is not None]
    return vals[-1] if vals else None


def _latest_profit(f: dict):
    """The latest year's profit from the page's own table, when it is in the market value's unit (LIVE9A-024)."""
    unit, cap_unit = str(f.get("unit") or ""), str(f.get("market_cap_unit") or "")
    if not unit or unit != cap_unit:
        return None
    vals = [_num(y.get("profit")) for y in f.get("years") or [] if str(y.get("year") or "").strip().upper() != "TTM"]
    vals = [v for v in vals if v is not None]
    return vals[-1] if vals else None


# place182 (the review of 22 live theme decks, 11 Dec, RC3: Nestle India at 43 times its book, SBI Life and Max Financial at 9 and 8, had no market
# value, so the FMCG and Insurance decks' totals and "3 largest" shares left out companies of ₹1.8-2.5 lakh crore): a price to book above its
# ceiling is a value that cannot be right only when nothing of the company's own accounts bears it out. It is borne out when the market value
# over the latest year's profit is a P/E of PB_BACKED_PE or less and the return on equity the page states agrees, within PB_ROE_GAP times,
# with the one the P/B and that P/E give (P/B over P/E): a small book a high return explains (a company that pays out most of its profit)
PB_BACKED_PE = 120.0
PB_ROE_GAP = 2.0


def pb_backed(f: dict, cap: float, pb: float) -> bool:
    """place182: whether a price to book above its ceiling is borne out by the company's own profit and return on equity (PB_BACKED_PE,
    PB_ROE_GAP). False with no positive profit in the market value's unit or no positive return on equity stored."""
    profit, roe = _latest_profit(f), shown_roe(f)
    if not profit or profit <= 0 or not roe or roe <= 0 or not cap or cap <= 0 or not pb or pb <= 0:
        return False
    pe = cap / profit
    if not 0 < pe <= PB_BACKED_PE:
        return False
    implied = pb / pe * 100
    return 1 / PB_ROE_GAP <= implied / roe <= PB_ROE_GAP


# R213 (the live US Software and Semiconductors decks: Atlassian at 31 times its book, Roblox at 142 and Lattice at 37 had no market value): a US
# company's book is often small (buybacks, stock pay, losses carried), so a year's revenue bears its value out too: a business of this many
# $ million of revenue valued at no more than this many times it, on a share count a count of its own accounts agrees with (shares_agree)
PB_SALES_MIN = 250.0
PB_SALES_PS = 40.0


# Release 230 (the owner, 25 Dec 2026: IndiGo, "very public companies", with no market value in Airlines and travel; then 6 of the NIFTY 500:
# Nykaa, FACT, Max Financial, PTC Industries, Cupid): losses, a young business or a dear share leave an Indian company a high price to book or
# to sales, and neither makes its share count wrong. The value stands when the business is a real size (this much ₹ crore of revenue), the equity
# its value and price to book imply is its own latest balance sheet's (PB_WORTH_GAP) and it is under the US ceiling on revenue (PS_MAX)
PB_SALES_MIN_IN = 250.0
PB_WORTH_GAP = 2.0


def sales_backed_in(f: dict, cap: float, pb: float | None) -> bool:
    """Whether an Indian market value on a high price to book or to sales is borne out by the company's revenue and its own equity."""
    sales = _latest_sales(f)
    worth = next((_num(y.get("worth")) for y in reversed(f.get("years") or []) if isinstance(y, dict) and _num(y.get("worth")) is not None), None)
    if sales is None or sales < PB_SALES_MIN_IN or not 0 < cap / sales <= PS_MAX or not worth or worth <= 0 or not pb or pb <= 0:
        return False
    return 1 / PB_WORTH_GAP <= cap / pb / worth <= PB_WORTH_GAP


def sales_backed(f: dict, cap: float) -> bool:
    """R213: whether a US market value is borne out by the company's latest year of revenue, in dollars (PB_SALES_MIN, PB_SALES_PS)."""
    sales = _num(f.get("sales_usd"))
    if sales is None and str(f.get("unit") or "$").startswith("$"):
        sales = _latest_sales(f)
    return bool(f.get("shares_agree")) and not f.get("bank") and sales is not None and sales >= PB_SALES_MIN and 0 < cap / sales <= PB_SALES_PS


# ov252 (AgomAb: "$2 m" of market value beside EUR 160 m of equity, a price of $5.37 on a share count from before its listing): the value of every share
# under this part of the year-end equity is a share count or a unit out of date, or a price nobody trades at, far more often than a price
CAP_BOOK_MIN = 0.05
UNDER_BOOK = "under a twentieth of its own equity"


def under_book(f: dict, cap: float) -> bool:
    """Whether a market value is a small part of the company's own equity: that of its latest year (in the currency it reports in, brought to the
    market's at the page's rate), else what the price to book says."""
    worth = next((_num(y.get("worth")) for y in reversed(f.get("years") or []) if isinstance(y, dict) and _num(y.get("worth")) is not None), None)
    rate = _num((f.get("fx") or {}).get("rate")) if f.get("report_currency") or not str(f.get("unit") or "$").startswith(("$", "₹")) else 1.0
    if worth is not None and rate:
        return worth > 0 and cap / (worth * rate) < CAP_BOOK_MIN
    pb = _num(f.get("pb"))
    return pb is not None and 0 <= pb < CAP_BOOK_MIN


def cap_problem(f: dict | None) -> str | None:
    """Why a page's market value can't be right, or None when it passes every check (or there is none). Checked:
    - depositary shares whose ratio to ordinary shares couldn't be read (the value counts ordinary shares at the ADS price);
    - above any company's worth (CAP_CEILING);
    - under CAP_BOOK_MIN of its own equity (under_book: AgomAb's shares from before its listing);
    - a US company's value against its revenue: over PS_MAX times a year's revenue of $1 billion or more, or over
      PRE_REVENUE_MAX with almost no revenue (a shell's stray trade, a share count far off);
    - a P/E above PE_MAX on a company reporting in another currency (a page built before the revenue was stored);
    - a US value under a year's profit (PE_MIN_US): a share count far too low;
    - a foreign filer's (see foreign_filer) value against its own profit: a P/E under PE_MIN_FOREIGN on a profit, or a
      P/E and the market value over the reported profit ("profit_usd") more than PE_GAP times apart (R8V-001);
    - a foreign company's page stored before depositary shares were checked (the screens leave its value out too, so
      the page and the lists by size agree: R8V-004)."""
    if not f:
        return None
    cap = _num(f.get("market_cap"))
    if cap is None or cap <= 0:
        return None
    region = f.get("region") or ("US" if f.get("currency") == "USD" else "IN")
    if f.get("not_company"):
        return "not a company"
    if f.get("cap_unverified"):
        return "depositary share ratio unknown"
    if f.get("shares_apart"):          # data100: a share count every count of the company's own accounts puts far apart (sec.build)
        return SHARES_APART
    if cap > CAP_CEILING.get(region, float("inf")):
        return "above any company's value"
    if under_book(f, cap):
        return UNDER_BOOK
    # (acc113, LIVE20-005) a value off a price that has not traded, or off a book value no company trades at: left out, never totalled
    if (_num(f.get("price_flat")) or 0) >= FLAT_SESSIONS:
        return "price has not traded"
    pb = _num(f.get("pb"))
    if pb is not None and pb > (PB_MAX_BANK if f.get("bank") else PB_MAX) and (f.get("bank") or cap < PB_MAX_FREE.get(region, float("inf"))) \
            and not pb_backed(f, cap, pb) and not (sales_backed(f, cap) if region == "US" else sales_backed_in(f, cap, pb)):
        return "price to book out of range"
    if region == "US" and foreign_filer(f):
        if _num(f.get("v")) is not None and f["v"] < ADR_CHECKED and not str(f.get("unit") or "$").startswith("$"):
            return "not checked for depositary shares"
        pe, profit = _num(f.get("pe")), _num(f.get("profit_usd"))
        if pe is not None and 0 < pe < PE_MIN_FOREIGN:
            return "out of line with profit"
        if profit is not None and profit > 0:
            by_profit = cap / profit
            if by_profit < PE_MIN_FOREIGN or pe is not None and pe > 0 and not 1 / PE_GAP <= pe / by_profit <= PE_GAP:
                return "out of line with profit"
    if region == "IN":
        price, sales = _num(f.get("price")), _latest_sales(f)
        if price and price > 0 and cap * 1e7 / price > IN_SHARES_MAX:
            return "implied share count out of range"
        if sales is not None and sales > 0 and cap / sales > IN_PS_MAX:
            profit = _latest_profit(f)
            if not (profit is not None and profit > 0 and cap / profit <= IN_PE_BACKED) and not sales_backed_in(f, cap, pb):
                return "out of line with revenue"
    if region == "US":
        profit, pe = _num(f.get("profit_usd")), _num(f.get("pe"))
        if profit is None and str(f.get("unit") or "$").startswith("$"):
            profit = _num(f.get("profit_ttm"))
        if pe is not None and 0 < pe < PE_MIN_US or profit is not None and profit > 0 and cap / profit < PE_MIN_US:
            return "implied share count out of range"
        sales = _num(f.get("sales_usd"))
        if sales is None:
            sales = _latest_sales(f)
        if sales is not None:
            if sales < 10 and cap > PRE_REVENUE_MAX:
                return "no revenue to match the value"
            if sales >= 1000 and cap / sales > PS_MAX:
                return "out of line with revenue"
        elif not str(f.get("unit") or "$").startswith("$") and (_num(f.get("pe")) or 0) > PE_MAX:
            return "out of line with profit"
    return None


SHARES_APART = "share count out of line with the accounts"


CAP_UNAVAILABLE = ("Market cap unavailable: the value worked out from the share count and the price doesn't agree with the "
                   "company's reported figures, so it isn't shown, nor is P/E.")


def india_snap_checked(snap: dict, p: dict) -> dict:
    """An Indian company's fundamentals summary (after at_live_price) with the public page's market value check
    (cap_problem) applied: the Research page, the deep dive, the deck, the valuation and the AI read show no market value,
    and nothing worked out from it, where the public page says "Market cap unavailable". A failed value is blanked with
    the P/E (as shown_pe does), and "cap_problem" says why."""
    pl = p.get("pl") or {}
    sales = next((v for k, v in (pl.get("rows") or {}).items() if str(k).lower().startswith(("sales", "revenue"))), [])
    years = [{"year": c, "sales": s} for c, s in zip(pl.get("cols") or [], sales) if str(c).strip().upper() != "TTM"][-5:]
    why = cap_problem({"region": "IN", "market_cap": snap.get("market_cap_cr"), "price": snap.get("price"),
                       "unit": p.get("unit") or "₹ crore", "market_cap_unit": "₹ crore", "years": years})
    if why:
        return {**snap, "market_cap_cr": None, "pe": None, "cap_problem": why}
    # the P/E left out where it is far off the profit, as the public page leaves it out (shown_pe, LIVE1C-019); the audit says so
    if snap.get("pe") and pe_off_profit({"region": "IN", "pe": snap["pe"], "market_cap": snap.get("market_cap_cr"), "profit_ttm": _ttm_profit(p)}):
        return {**snap, "pe": None, "pe_off_profit": snap["pe"]}
    return snap


def foreign_filer(f: dict | None) -> bool:
    """Whether a US page is a foreign company's: one filing a 20-F or with depositary shares (said when the page was
    built), or, on a page stored before that was said, one reporting in another currency."""
    f = f or {}
    if f.get("foreign") is not None:
        return bool(f["foreign"])
    return not str(f.get("unit") or "$").startswith("$")


def shown_cap(f: dict | None):
    """The market value to show and rank on: None when there is none or it fails a check."""
    if not f or cap_problem(f):
        return None
    v = _num(f.get("market_cap"))
    return v if v is not None and v > 0 else None


def _month_end(label: str) -> str | None:
    """"Mar 2025" → "2025-03-31": a table column's year end."""
    try:
        d = datetime.strptime(str(label).strip(), "%b %Y").date()
    except ValueError:
        return None
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


def pe_period(f: dict | None) -> tuple[str | None, str | None]:
    """(basis, end) of the earnings a page's P/E is on: "ttm" or "year", and the day they run to. As the page was built
    told it; a US page stored before that was kept (R8V-003: Toyota's, ASML's and Itaú's showed a bare "P/E" on a year
    up to 18 months old) has no trailing-twelve-months profit when its P/E was on the latest year in its table, so that
    year it is."""
    f = f or {}
    if f.get("pe_basis"):
        return f["pe_basis"], (str(f.get("pe_end") or "")[:10] or None)
    if (f.get("region") == "US" and (f.get("v") or 1) < PE_BASIS_KEPT and _num(f.get("pe")) is not None
            and f.get("profit_ttm") is None):
        years = [y for y in f.get("years") or [] if isinstance(y, dict) and y.get("year")]
        end = _month_end(years[-1]["year"]) if years else None
        if end:
            return "year", end
    return None, None


def pe_stale(f: dict | None) -> bool:
    """Whether the P/E's earnings ended more than about 15 months before the price (PE_STALE_DAYS): a foreign company
    whose latest annual report couldn't be read (R7V-003: TSMC's P/E of 65.5 was on its 2024 profit)."""
    f = f or {}
    end, at = str(pe_period(f)[1] or "")[:10], str(f.get("price_at") or "")[:10]
    try:
        return bool(end and at) and (date.fromisoformat(at) - date.fromisoformat(end)).days > PE_STALE_DAYS
    except ValueError:
        return False


def figures_end(f: dict | None) -> str | None:
    """The day the newest year in a page's table ended: what its return on equity, margins and debt to equity are on."""
    years = [y for y in (f or {}).get("years") or [] if isinstance(y, dict) and y.get("year")]
    return _month_end(re.sub(r"\s+\d+m$", "", str(years[-1]["year"]))) if years else None


def figures_stale(f: dict | None) -> bool:
    """Whether the newest year in the table ended more than about 15 months before the price (PE_STALE_DAYS, the rule
    P/E has): then the return on equity and the margins in the key figures, which are that year's, are n/a rather than
    presented as current (R10V-002: Dr. Reddy's key figures were its year to Mar 2025 beside a Sep 2026 price, its 20-F
    of 29 May 2026 not read yet)."""
    f = f or {}
    end, at = figures_end(f), str(f.get("price_at") or "")[:10]
    try:
        return bool(end and at) and (date.fromisoformat(at) - date.fromisoformat(end)).days > PE_STALE_DAYS
    except ValueError:
        return False


def annual_behind(f: dict | None) -> bool:
    """Whether the company's newest annual report (the filing date the page was built with) was filed more than a year
    and a month after the newest year in its table ended: that report's year isn't in the table, so the page is built
    again soon rather than kept (R10V-002: a 20-F filed on 29 May 2026 beside a table to Mar 2025)."""
    f = f or {}
    end, filed = figures_end(f), str(f.get("annual_filed") or "")[:10]
    if not filed and (f.get("v") or 1) < FACTS_VERSION:
        filed = str(f.get("price_at") or "")[:10]         # a page from before the filing date was kept: the price's date, a sweep of the old tables
    try:
        return bool(end and filed) and (date.fromisoformat(filed) - date.fromisoformat(end)).days > ANNUAL_BEHIND_DAYS
    except ValueError:
        return False


# ---------- pages behind a results filing (R18) ----------
# A page is read as stored by a theme (peek never builds), so a company whose quarter was filed days ago still showed the quarter before
# (Akamai, Varonis, Rapid7: filed 3 to 5 Nov, still "Jun 2026" on 7 Nov) until someone opened its page. A reader that sees a filing newer
# than a page's figures marks it; the screens' sweep builds a marked page before the others, until a build came after the filing's data.
DUE_KEY = "stocks:due:"                # stocks:due:<region> = {symbol: the filing's day}
DUE_KEEP = 300
DUE_RETRY = 6 * 3600                   # a marked page is built again at most this often while the filing's data may still be on its way


def mark_due(region: str, filed: dict) -> None:
    """Note pages whose company filed results newer than the page's figures ({symbol: "YYYY-MM-DD"}): built first by the next sweep."""
    if not filed:
        return
    marks = _setting(DUE_KEY + region) or {}
    new = {s: d for s, d in filed.items() if s and d and marks.get(s) != d}
    if not new:
        return
    marks.update(new)
    if len(marks) > DUE_KEEP:
        marks = dict(sorted(marks.items(), key=lambda kv: kv[1])[-DUE_KEEP:])
    _put(DUE_KEY + region, marks)


def due_marks(region: str) -> dict:
    return _setting(DUE_KEY + region) or {}


def filing_due(filed: str | None, ts: float | None, now: float | None = None) -> bool:
    """Whether a page marked behind a results filing on `filed` should be built now: its build came before the filing's data could be out
    (SEC_DATA_LAG after the filing) and not within DUE_RETRY."""
    if not filed:
        return False
    now = time.time() if now is None else now
    ts = ts or 0.0
    try:
        filed_ts = datetime.fromisoformat(str(filed)[:10]).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return ts < filed_ts + SEC_DATA_LAG and now - ts >= DUE_RETRY


BEHIND_RETRY = 7 * 86400       # a page still behind after a build that came after its report was filed: swept again weekly
SEC_DATA_LAG = 4 * 86400       # how long after a filing the SEC's data has it


# r581 (the live R58 Regional banks deck: Fifth Third $80 m of revenue and a 3,152.5% net margin, Huntington, M&T, UMB and others, from
# pages stored before R58's sector accounting schema (intel.sec.sector_revenue) and not opened since, so never built again): a bank's or
# insurer's page whose newest year's net profit is above its revenue holds a revenue line that is not its total revenue; it is built again
_FINANCIAL = re.compile(r"\bbanks?\b|savings institution|\binsur|financial institution|\bnbfc\b|non[- ]?banking", re.I)


def financial_mismatch(f: dict | None) -> bool:
    """Whether a stored page is a bank's, lender's or insurer's (its industry path, or its page's bank flag) whose newest reported year has a
    net profit above its revenue (a revenue line read from the wrong source field)."""
    if not isinstance(f, dict) or not f:
        return False
    if not (f.get("bank") or any(_FINANCIAL.search(str(x)) for x in f.get("industry") or [])):
        return False
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"]
    if not years:
        return False
    y = years[-1]
    try:
        sales, profit = float(y.get("sales")), float(y.get("profit"))
    except (TypeError, ValueError):
        return False
    return sales > 0 and profit > sales


def revenue_part_due(f: dict | None) -> bool:
    """e78 (the owner's review of the live R76 REITs deck: Camden Property Trust's revenue $13 m, a part of its $1,573.5 m of property revenue,
    beside a profit many times it): whether a stored US company page built before its principal revenue line was read beside a part of it
    (sec.principal_lines, PRINCIPAL_RULE) has a newest reported year whose net profit is above its revenue: it is built again, so the revenue
    a theme reads is the whole. A page built with the rule is never built again by it."""
    if not isinstance(f, dict) or f.get("region") != "US" or f.get("no_numbers") or f.get("not_company"):
        return False
    from .intel.sec import PRINCIPAL_RULE
    if (f.get("rev_rule") or 0) >= PRINCIPAL_RULE:
        return False
    if refigured.lines(f):                    # Release 261: one of the companies whose figures today's rules read otherwise
        return True
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"]
    if not years:
        return False
    try:
        sales, profit = float(years[-1].get("sales")), float(years[-1].get("profit"))
    except (TypeError, ValueError):
        return False
    return sales > 0 and profit > sales


def eps_rule_due(f: dict | None) -> bool:
    """Costco, 25 Dec 2026: P/E and EPS on the year to Aug, "the company reports yearly", because its stored page was built before its 16-week
    quarter was read (sec.LONG_QUARTER). Whether a stored US page whose P/E is on the latest year, though the company files quarterly earnings
    per share, was built before today's reading of them (sec.EPS_RULE): it is built again, once."""
    if not isinstance(f, dict) or f.get("region") != "US" or f.get("no_numbers") or f.get("not_company"):
        return False
    from .intel.sec import EPS_RULE
    return (f.get("eps_rule") or 0) < EPS_RULE and f.get("pe_basis") == "year" and files_quarters(f)


BOOK_RULE = 1                   # a US page's P/B is on the newest filed quarter's book value (rel225); a page kept from before has no number here


def book_rule_behind(f: dict | None) -> bool:
    """Round 38 (Pinnacle Financial Partners: 1.8x its book, the $7.0 bn of the year before its merger over the shares of after it; its newest quarter's
    book is $14.6 bn, 0.9x): whether a US page, or a theme's kept piece of one, of a company that files quarters gives a P/B worked out
    before the book value was the newest quarter's. Its price is read again every day, its book value only when the page is built."""
    if not isinstance(f, dict) or f.get("region") != "US" or f.get("no_numbers") or f.get("not_company") or _num(f.get("pb")) is None:
        return False
    return (f.get("book_rule") or 0) < BOOK_RULE and not f.get("book_as_of") and files_quarters(f)


def book_rule_due(f: dict | None) -> bool:
    """...and it is built again ahead of its turn, once: a bank's, lender's or insurer's page, which is read on its P/B, and a larger company's."""
    return book_rule_behind(f) and (bool(f.get("bank")) or (_num(f.get("market_cap")) or 0) >= FIGURE_RULE_MIN["US"])


def files_quarters(f: dict | None) -> bool:
    """Whether a US company's filings give it quarterly earnings per share: it doesn't "report yearly", whatever its P/E is on."""
    return bool((f or {}).get("eps_q"))


def year_basis_why(f: dict | None) -> str:
    """Why a P/E or an EPS is on the latest year and not on the last four quarters, in words that are true of the company."""
    return ("its filings don't give four quarters in a row up to its latest one" if files_quarters(f) else "the company reports yearly")


CAP_RULE_MIN = 5000.0          # ₹ crore: the Indian pages built again under new share-count rules first, by market value (LIVE15A-016)


def cap_rule_due(f: dict | None) -> bool:
    """LIVE15A-016 / LIVE15B-005: whether a stored Indian page worth at least CAP_RULE_MIN was built before today's share-count rules
    (intel.screener.CAP_RULE): TCS's page kept the source's 356.8 crore shares (₹8.49 lakh cr) a day after the rule that takes the share
    capital's 361.8 (₹8.61 lakh cr) went live, and the company page, the peers and the screens all read that stored count. It is built
    again, the largest first; a page built under the rules is never built again by it."""
    if not isinstance(f, dict) or f.get("region") != "IN" or f.get("no_numbers") or f.get("not_company"):
        return False
    from .intel.screener import CAP_RULE
    return (f.get("cap_rule") or 0) < CAP_RULE and (_num(f.get("market_cap")) or 0) >= CAP_RULE_MIN


FIGURE_RULE_MIN = {"IN": 5000.0, "US": 2000.0}          # ₹ crore, $ million of market value: the pages built again first for a rule of the figures


def figure_rule_due(f: dict | None) -> bool:
    """Release 236: whether a stored page of a company of some size was built before today's rules for EBITDA (a US filer's whole depreciation and
    amortisation: AbbVie's 25.9% margin is 38.0%) and capex (an Indian company's filed purchases: TCS's 14,969 crore is 4,146): it is built again,
    the largest first, in the ration every other rebuild waits in; a page built under the rules is never built again by it. A bank, lender or
    insurer shows neither figure; a smaller company's page gets them at its next usual build."""
    if not figure_rule_behind(f):
        return False
    least = FIGURE_RULE_MIN.get(str(f.get("region")))
    return least is not None and (_num(f.get("market_cap")) or 0) >= least


def figure_rule_behind(f: dict | None) -> bool:
    """Whether a page or a theme's kept piece of it, of a company of any size, is from before today's rules for EBITDA and capex."""
    if not isinstance(f, dict) or f.get("bank") or f.get("no_numbers") or f.get("not_company") or not f.get("years"):
        return False
    return (f.get("fig_rule") or 0) < FIGURE_RULE


CAP_CHECKS = 3                 # the version of cap_problem's checks a page was built under: raised when they let through values they hid
CAP_GAP_SALES = 250.0          # ₹ crore or $ million of revenue: a business whose page should have a market value
CAP_GAP_RETRY = 3 * 86400      # and how often one that still has none is built again first
CAP_UNKNOWN_RETRY = 6 * 3600   # or one with none and no reason for it (an Indian page whose build found no ratios)


def cap_gap_due(f: dict | None, age: float) -> bool:
    """Release 230 (McDonald's, Colgate, Clorox, SBI Cards and 15 more of the two indexes with no market value, some of them fixed releases
    ago, waiting for someone to open the page): whether a stored page of a business of CAP_GAP_SALES or more, with a price and no market value
    shown, is built again before the others: once under each version of the checks, then every CAP_GAP_RETRY. Release 237 (Arch Capital): one whose
    report couldn't be read just then, so that whether its shares are depositary shares isn't known, within the hour."""
    if not isinstance(f, dict) or f.get("no_numbers") or f.get("not_company") or f.get("filed_with") or _num(f.get("price")) is None:
        return False
    if shown_cap(f) is not None:
        return False
    sales = _num(f.get("sales_usd")) if f.get("region") == "US" else None
    if sales is None:
        sales = next((v for y in reversed(f.get("years") or []) if isinstance(y, dict) and (v := _num(y.get("sales"))) is not None), None)
    if sales is None or sales < CAP_GAP_SALES:
        return False
    if cap_missing_reason(f) in ("unknown", "again"):
        # rel247 (Karur Vysya Bank, ₹29,848 crore on its company page and nothing on its stored one, which a theme's deck reads): no market
        # value and no reason for it, so nothing says the next build won't have it
        return age >= CAP_UNKNOWN_RETRY
    return age >= (UNREAD_FRESH if (f.get("cap_checks") or 0) < CAP_CHECKS or f.get("ads_unread") else CAP_GAP_RETRY)


def basis_missing(f: dict | None) -> bool:
    """r60b (R60, the owner's review of the live R59 decks: a regional bank's revenue beside its annual report's, the basis of neither said):
    whether a stored US page of a bank, lender or insurer with reported years was built before its revenue's lines were kept
    (sec.revenue_parts): it is built again once, so a theme can say each financial filer's revenue basis."""
    if not isinstance(f, dict) or f.get("region") != "US" or not f.get("bank") or f.get("no_numbers") or f.get("not_company"):
        return False
    return "revenue_basis" not in f and any(isinstance(y, dict) and y.get("sales") is not None for y in f.get("years") or [])


def behind_due(f: dict | None, ts: float | None, now: float | None = None) -> bool:
    """Whether the screens' sweep should build a page that is behind its newest annual report (annual_behind) ahead of
    the rest: it was built before that report's data could be out, or not for a week. A page built after it and still
    behind is one whose report doesn't give the year as one period (R12-006: Bally's 2025 10-K gives 1 Jan to 7 Feb and
    8 Feb to 31 Dec) or can't be read: building it every half hour first kept the sweep from ever reaching the others
    (Simec's and Synthesis's pages kept tables a year or more behind until someone opened them)."""
    if not annual_behind(f):
        return False
    now = time.time() if now is None else now
    ts = ts or 0.0
    filed = str((f or {}).get("annual_filed") or "")[:10]
    try:
        filed_ts = datetime.fromisoformat(filed).replace(tzinfo=timezone.utc).timestamp() if filed else 0.0
    except ValueError:
        filed_ts = 0.0
    return ts < filed_ts + SEC_DATA_LAG or now - ts >= BEHIND_RETRY


def cap_missing_reason(f: dict | None) -> str | None:
    """Why a page has no market cap at all (not why a cap failed its checks: see cap_problem), in words, when the page
    knows: None when it has one or has no price to multiply (R10V-004: Baidu and BP showed nothing). A page that doesn't
    know why (one stored before the reason was kept) is "unknown": the item is still shown, as n/a, with a note that
    claims no cause (R12-005: BP's stored page showed no Market cap item at all)."""
    f = f or {}
    if _num(f.get("market_cap")) is not None or _num(f.get("price")) is None or f.get("not_company"):
        return None
    if f.get("no_numbers"):
        return "no_numbers"
    if refigured.again(f, "market_cap"):
        return "again"                            # Release 263: withheld, not missing
    return f["cap_why"] if f.get("cap_why") in ("shares", "subsidiary") else "unknown"


def pe_label(f: dict | None) -> str:
    """"P/E", or "P/E (year to Dec 2025)" whenever its earnings are a reported year's, not the last four quarters'."""
    basis, end = pe_period(f)
    if basis == "year" and end:
        try:
            return f"P/E (year to {period_label(end)})"
        except ValueError:
            pass
    return "P/E"


def pe_off_profit(f: dict | None, pe: float | None = None) -> bool:
    """Whether an Indian company's stated P/E and its market value over the last 12 months' net profit are more than PE_GAP
    times apart, either way. A minority holders' share or a one-off explains a gap of a few tenths (pe_profit_gap says it
    on the page), not a P/E of 48 beside 627, so the P/E is left out rather than shown beside a profit it cannot match
    (LIVE1C-019: five companies with the page's P/E 1.3 to 13 times off market cap over profit)."""
    f = f or {}
    if f.get("region") != "IN":
        return False
    pe = pe if pe is not None else _num(f.get("pe"))
    cap, profit = _num(f.get("market_cap")), _num(f.get("profit_ttm"))
    if not pe or pe <= 0 or not cap or cap <= 0 or not profit or profit <= 0:
        return False
    return not 1 / PE_GAP <= pe / (cap / profit) <= PE_GAP


def shown_roe(f: dict | None) -> float | None:
    """The return on equity a page shows: kept_roe, none when the book value is below zero (Release 227: AbbVie's 127.1%, its profit over the one
    year-end of two with equity above nil). A theme takes kept_roe and leaves it out itself, with the reason (theme_data.validate_row)."""
    return None if (_num((f or {}).get("book_value")) or 0) < 0 else kept_roe(f)


def kept_roe(f: dict | None) -> float | None:
    """rel225: the one return on equity a stored page gives, on every surface: its latest full year's (deepdive.numbers, screener.roe_by_year: the
    shareholders' profit over the average of the two year-ends' equity), else the figure kept on its own (a page stored before the years held it)."""
    f = f or {}
    last = next((y for y in reversed(f.get("years") or []) if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"), None)
    if last is not None and "roe" in last and (last.get("roe") is not None or last.get("worth") is not None):
        return _num(last["roe"])
    return _num(f.get("roe"))


def shown_pe(f: dict | None):
    """The P/E to show: None for a loss, a P/E above PE_MAX, a market value that fails a check, earnings from a year
    that ended more than about 15 months before the price (pe_stale), or an Indian P/E far off the profit (pe_off_profit)."""
    pe = _num((f or {}).get("pe"))
    if (f or {}).get("thin_trading"):
        return None                  # acc126 (LIVE22 A N-15): a price with no trade behind it is no price to divide earnings into
    if pe is None or pe <= 0 or pe > PE_MAX or cap_problem(f) or pe_stale(f) or pe_off_profit(f, pe) or pe_problem(f, pe):
        return None
    return pe


_PE_SAID = {"full-year loss": "the last full year was a loss",
            "far from market value over the year's profit": "the last four quarters' earnings are far from the last full year's (a one-off charge or gain), so a P/E on them says little",
            "earnings from before a demerger or spin-off": "the last four quarters' earnings include a business since demerged or spun off",
            "negative book value": "its book value is below zero after losses"}


def pe_missing_why(f: dict | None) -> str | None:
    """Why a stored page shows no P/E, in a reader's words (Release 227: Merck's and KLA's was a dash with no reason, on the page and in the themes);
    None when it shows one, or when no reason is known."""
    f = f or {}
    if shown_pe(f) is not None or f.get("thin_trading"):
        return None
    pe, eps = _num(f.get("pe")), _num(f.get("eps"))
    if refigured.again(f, "pe") and not (_num(f.get("profit_ttm")) or 0) < 0:          # Release 263: withheld, whatever its old page said of it
        return refigured.AGAIN
    if f.get("pe_why"):                          # two ways of working it out disagree (LIVE2-025)
        return str(f["pe_why"])[:1].lower() + str(f["pe_why"])[1:]
    if (eps is not None and eps <= 0) or (pe is not None and pe <= 0) or (_num(f.get("profit_ttm")) or 0) < 0:
        return "the company made a loss over the last 12 months, and a loss has no P/E"
    if pe is None:
        return None
    if pe > PE_MAX:
        return f"it is above {PE_MAX:,.0f}: the last four quarters' earnings are close to nil"
    if cap_problem(f):
        return "its market value fails a check"
    if pe_stale(f):
        return "its latest earnings are more than about 15 months old"
    why = pe_problem(f, pe)
    return _PE_SAID.get(why, why) if why else None


def pe_problem(f: dict | None, pe: float | None = None) -> str | None:
    """(acc113, LIVE20-019) why a positive P/E doesn't fit the company's own latest full year: that year is a loss (JSW Cement, Kesoram,
    ideaForge, Centum: a P/E on four quarters beside a year of losses), or the P/E is more than PE_VS_FY times off the market value over
    that year's profit (a gain-driven P/E: LTC 4.3, NHI, CoreCivic). Such a P/E is flagged and kept out of every median and ranking
    (shown_pe is None). None when it fits, or when the year's profit is in another unit than the market value."""
    f = f or {}
    pe = pe if pe is not None else _num(f.get("pe"))
    if not pe or pe <= 0:
        return None
    cut = str(f.get("demerger_on") or "")[:10]
    end = pe_period(f)[1] or figures_end(f)
    if cut and end:
        try:
            # earnings of a twelve months that began before the demerger or spin-off are the whole company's, the price is the rest's (LIVE20-007)
            if date.fromisoformat(cut) > date.fromisoformat(end) - timedelta(days=365):
                return "earnings from before a demerger or spin-off"
        except ValueError:
            pass
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"]
    fy = _num(years[-1].get("profit")) if years else None
    if fy is None:
        return None
    if fy < 0:
        return "full-year loss"
    # acc123 (LIVE21 N-05: Vodafone Idea P/E 3.5 beside ONGC and Coal India; other income of Rs 57,595 crore in the year, book value below zero): a
    # profit that is mostly other income (a one-off gain) or earned on negative book value is not earnings a P/E can price
    last = years[-1]
    oi, pbt = _num(last.get("other_income")), _num(last.get("pbt"))
    # deck177 (the live Public sector banks deck: a P/E for 1 of 12 banks): a bank's, lender's or insurer's other income is its fees,
    # commissions, treasury and investment income, part of its business and often more than half its profit before tax (SBI, Canara, PNB),
    # never a one-off gain; the gain-driven test is for other companies only
    if f.get("bank"):
        oi = None
    if oi and oi > 0 and ((pbt and pbt > 0 and oi > PE_GAIN_SHARE * pbt) or (not pbt and fy > 0 and oi > PE_GAIN_SHARE * fy)):
        return "gain-driven: other income is over half the year's profit before tax"
    bv, pbv = _num(f.get("book_value")), _num(f.get("pb"))
    # Release 227 (AbbVie, a dash beside $4 bn of profit a year): a book value below zero after losses says the profit is not to be priced (Vodafone Idea);
    # after three full years of profit it is what buybacks and dividends left (AbbVie, McDonald's, Lowe's), and the P/E is the market's own
    earned = [_num(y.get("profit")) for y in years[-3:]]
    if ((bv is not None and bv < 0) or (pbv is not None and pbv < 0)) and not (len(earned) == 3 and all(v and v > 0 for v in earned)):
        return "negative book value"
    cap = _num(f.get("market_cap"))
    unit, cap_unit = str(f.get("unit") or ""), str(f.get("market_cap_unit") or "")
    if cap and fy > 0 and unit and unit == cap_unit and not 1 / PE_VS_FY <= pe / (cap / fy) <= PE_VS_FY:
        return "far from market value over the year's profit"
    return None


def shown_yield(f: dict | None):
    """The dividend yield to show: None when unknown, above YIELD_MAX, when the market value it's measured on fails a
    check, and a 0% from a price history that lists no dividend while the company's own accounts show dividends paid (R6V-011)."""
    f = f or {}
    dy = _num(f.get("div_yield"))
    if dy is None or dy > YIELD_MAX or (f.get("region") == "US" and cap_problem(f)):
        return None
    if dy == 0 and f.get("divs_paid") and not f.get("div_special"):
        return None
    return dy


def shown_industry(parts, plain: bool = False) -> list[str]:
    """The industry path as a page shows it: a filing category that starts with the division before it, "Services" then
    "Services-Prepackaged Software", without that word again. `plain`: the SEC's classification worded for a reader
    (plain_industry)."""
    out: list[str] = []
    for x in _dedupe(parts):
        for o in out:
            if x.lower().startswith(o.lower() + "-"):
                x = x[len(o) + 1:].strip()
        out.append(plain_industry(x) if plain else x)
    return out


_SIC_ACRONYMS = {"tv": "TV", "us": "US", "hmos": "HMOs", "reits": "REITs", "reit": "REIT", "ii": "II", "iii": "III", "ev": "EV"}
# the shortened words of the SEC's own titles ("Apparel & Other Finishd Prods Of Fabrics & Similar Matl"), whole
_SIC_WHOLE = {"finishd": "finished", "prods": "products", "misc": "miscellaneous", "matl": "materials", "bldg": "building", "bldgs": "buildings", "meas": "measuring", "elec": "electrical",
              "furnishgs": "furnishings", "clothg": "clothing", "equip": "equipment", "sys": "systems", "comm": "communications", "navagation": "navigation", 
              "mfg": "manufacturing", "eqpt": "equipment", "trans": "transport", "svcs": "services", "svc": "service", "whsle": "wholesale", "chems": "chemicals", "instr": "instruments", "comps": "computers",
              "mach": "machinery", "constr": "construction", "nonmetallc": "nonmetallic", "indl": "industrial", "petro": "petroleum"}
_SIC_PREFIX = re.compile(r"^(?:services|retail|wholesale)\s*-\s*", re.I)
_SIC_CATCHALL = re.compile(r"[,\s]*\(?\b(?:nec|not elsewhere classified)\b\)?\s*$", re.I)


def plain_industry(text: str) -> str:
    """The SEC's industry title worded for a reader (DK-024: "Motor Vehicles & Passenger Car Bodies"): "&" as "and",
    sentence case, without a "Retail-" or "Services-" prefix (the division beside it says that) or the catch-all "NEC",
    and with TV and the like in capitals. Names that have lower case already, an Indian industry's, are left alone."""
    t = str(text or "").strip()
    if not t or t != t.title():
        return t
    t = _SIC_CATCHALL.sub("", _SIC_PREFIX.sub("", t)).strip(" ,-") or t
    t = re.sub(r",?\s*\(No [^()]*\)$", "", t) or t          # "Biological Products, (No Diagnostic Substances)": what the class leaves out
    words = re.sub(r"\bOf Fices\b", "Offices", t).replace(" & ", " and ").lower().split()
    out = " ".join(re.sub(r"[a-z']+", lambda m: _SIC_ACRONYMS.get(m[0]) or _SIC_WHOLE.get(m[0]) or m[0], w) for w in words)
    return out[:1].upper() + out[1:]


def _dedupe(parts) -> list[str]:
    """An industry path without repeats ("Information Technology · Information Technology" once)."""
    out: list[str] = []
    for x in parts or []:
        x = str(x or "").strip()
        if x and x.lower() not in {o.lower() for o in out}:
            out.append(x)
    return out


def _ttm_profit(p: dict):
    """The last twelve months' net profit, when the numbers have a trailing-twelve-months column."""
    pl = p.get("pl") or {}
    cols = [str(c).strip().upper() for c in pl.get("cols") or []]
    row = next((v for k, v in (pl.get("rows") or {}).items() if str(k).lower().startswith("net profit")), None)
    if not cols or cols[-1] != "TTM" or not row or len(row) < len(cols):
        return None
    return _num(row[len(cols) - 1])


def _owners_ttm(p: dict):
    """rel225: the shareholders' part of the last twelve months' net profit (screener.OWNERS_ROW), when the page's table gives it."""
    from .intel.screener import OWNERS_ROW
    pl = p.get("pl") or {}
    cols, row = [str(c).strip().upper() for c in pl.get("cols") or []], (pl.get("rows") or {}).get(OWNERS_ROW)
    return _num(row[-1]) if cols and cols[-1] == "TTM" and row and len(row) == len(cols) else None


def _theme_figures(p: dict, snap: dict, financial: bool) -> dict:
    """book_value, pb, interest_cover (None for a lender or a company with no interest cost), cash (₹ crore, India), latest_yoy."""
    from .intel import key_facts
    cash = None
    for label, vals in ((p.get("balance") or {}).get("rows") or {}).items():
        if str(label).lower().startswith("cash equivalents"):
            cash = next((v for v in reversed(vals) if isinstance(v, (int, float))), None)
            break
    cover = None if financial else key_facts.interest_cover_value(p.get("pl"))
    if cover is None and not financial and p.get("region") == "US":
        # rel225 (F4): a US page's interest and profit before tax are kept beside its table (sec.more_lines)
        cover = key_facts.interest_cover_value({"cols": (p.get("pl") or {}).get("cols"), "rows": (p.get("more") or {}).get("pl") or {}})
    return {"book_value": snap.get("book_value"), "pb": snap.get("pb"), "interest_cover": cover if cover else None,
            "cash": None if financial else cash, "latest_yoy": snap.get("latest_yoy")}


def _row_of(table: dict | None, *prefixes: str) -> list:
    for label, vals in ((table or {}).get("rows") or {}).items():
        if any(str(label).lower().startswith(x) for x in prefixes):
            return list(vals or [])
    return []


def _at(vals: list, i: int):
    return _num(vals[i]) if 0 <= i < len(vals) else None


def lender_figures(p: dict) -> dict | None:
    """A lender's own measures from its reported tables, for a theme's figures (R18, the owner: a bank theme showed EBITDA margin, ROCE and
    EV/EBITDA as "–" everywhere): gross and net NPA from the latest quarter that gives them; for the latest full year, net interest income
    (interest earned less interest paid) and the net profit over average total assets ("nii_assets" and "roa", %), and net interest income's
    growth on the year before. Only what the tables hold: CASA, capital adequacy and cost to income aren't in them. None when none is."""
    out: dict = {}
    qt = p.get("quarters") or {}
    qcols = [str(c).strip() for c in qt.get("cols") or []]
    for key, label in (("gnpa", "gross npa"), ("nnpa", "net npa")):
        vals = _row_of(qt, label)
        at = next((i for i in range(min(len(vals), len(qcols)) - 1, -1, -1) if _num(vals[i]) is not None), None)
        if at is not None and stale_quarter(qcols, at):
            out["npa_stale"] = qcols[at]          # (acc113, LIVE20-008) older than two reported quarters: not shown, the date kept
        elif at is not None:
            out[key], out["npa_of"] = round(_num(vals[at]), 2), qcols[at]
    pl, bal = p.get("pl") or {}, p.get("balance") or {}
    cols = [str(c).strip() for c in pl.get("cols") or []]
    years = [i for i, c in enumerate(cols) if c.upper() != "TTM"]
    rev, paid, net = _row_of(pl, "revenue", "sales"), _row_of(pl, "interest"), _row_of(pl, "net profit")
    if years:
        i = years[-1]
        bcols = [str(c).strip() for c in bal.get("cols") or []]
        assets = dict(zip(bcols, (_num(x) for x in _row_of(bal, "total assets"))))
        prev = cols[years[-2]] if len(years) > 1 else None
        avg = [a for a in (assets.get(cols[i]), assets.get(prev)) if a]
        nii = (_at(rev, i) - _at(paid, i)) if _at(rev, i) is not None and _at(paid, i) is not None else None
        if avg:
            base = sum(avg) / len(avg)
            if nii is not None:
                out["nii_assets"] = round(nii / base * 100, 2)
            if _at(net, i) is not None:
                out["roa"] = round(_at(net, i) / base * 100, 2)
        if nii is not None and len(years) > 1:
            j = years[-2]
            before = (_at(rev, j) - _at(paid, j)) if _at(rev, j) is not None and _at(paid, j) is not None else None
            if before and before > 0 and nii > 0 and year_ends.apart(cols[j], cols[i]):
                out["nii_growth"] = round((nii / before - 1) * 100, 1)
        # deposits on the year, from the balance sheet's last two years (advances aren't a line of these tables, so no loan growth)
        dep = dict(zip(bcols, (_num(x) for x in _row_of(bal, "deposits"))))
        if len(bcols) > 1 and dep.get(bcols[-1]) and dep.get(bcols[-2]) and dep[bcols[-2]] > 0 and year_ends.apart(bcols[-2], bcols[-1]):          # (never a half year's)
            out["deposit_growth"] = round((dep[bcols[-1]] / dep[bcols[-2]] - 1) * 100, 1)
        if out:
            out["year"] = cols[i]
    return out or None


# r3a (theme engine, release 3: lens185 "Screener's Ratios table is parsed for exports and then thrown away"): the working-capital rows of the
# fundamentals page's Ratios table, and the fixed assets and sales of the same years (for fixed-assets turnover), kept on the page so a theme
# reads them from what is stored. Each row as the source gives it, on the same year columns, the last WC_YEARS years; a page whose tables have
# none of them keeps nothing (no key). Added without a FACTS_VERSION bump: a page keeps them from its next build (within FRESH).
WC_YEARS = 5
WC_ROWS = (("ratios_table", "receivable_days", ("debtor days", "receivable days")), ("ratios_table", "inventory_days", ("inventory days",)),
           ("ratios_table", "payable_days", ("days payable", "payable days")), ("ratios_table", "ccc", ("cash conversion cycle",)),
           ("ratios_table", "wc_days", ("working capital days",)), ("balance", "fixed_assets", ("fixed assets", "net block")),
           ("pl", "sales", ("sales", "revenue")))


CYCLE_PARTS = ("receivable_days", "inventory_days", "payable_days")


def whole_cycles(rows: dict[str, list]) -> list:
    """ov r1 (Tata Power: a cash conversion cycle of 51 days in Mar 2017 and 46 in Mar 2023 beside -566 and -607: those two years have no inventory and
    no payable days in the source, which then prints the receivable days as the cycle): the cycle's row with a year left out where one of its three
    parts is missing that most of the row's years have. A company that never has a part (no stock to count) keeps its cycle."""
    ccc = list(rows.get("ccc") or [])
    for k in CYCLE_PARTS:
        part = list(rows.get(k) or [])
        part += [None] * (len(ccc) - len(part))
        if sum(1 for v in part[:len(ccc)] if v is not None) * 2 > len(ccc):
            ccc = [None if part[i] is None else v for i, v in enumerate(ccc)]
    return ccc


def kept_ratios(p: dict) -> dict | None:
    """{"cols": [year, ...], "rows": {key: [value per year]}} (keys: WC_ROWS) or None when the page's tables hold none of the days rows and
    no fixed assets."""
    cols = [str(c).strip() for c in ((p.get("ratios_table") or {}).get("cols") or (p.get("balance") or {}).get("cols") or [])
            if str(c).strip() and str(c).strip().upper() != "TTM"][-WC_YEARS:]
    if not cols:
        return None
    rows = {}
    for table, key, labels in WC_ROWS:
        t = p.get(table) or {}
        at = {str(c).strip(): i for i, c in enumerate(t.get("cols") or [])}
        vals = next((list(v or []) for label, v in (t.get("rows") or {}).items() if str(label).lower().strip(" +").startswith(labels)), None)
        if vals is None:
            continue
        got = [_num(vals[at[c]]) if c in at and at[c] < len(vals) else None for c in cols]
        if any(v is not None for v in got):
            rows[key] = got
    if "ccc" in rows:
        rows["ccc"] = whole_cycles(rows)
        if not any(v is not None for v in rows["ccc"]):
            del rows["ccc"]
    if not any(k in rows for k in ("receivable_days", "inventory_days", "payable_days", "ccc", "wc_days", "fixed_assets")):
        return None
    return {"cols": cols, "rows": rows}


def quarter_yoy(snap: dict) -> dict | None:
    """The latest reported quarter's revenue and profit against the same quarter a year before, as the results calendar's table
    shows them: {"sales": %, "profit": %, "of": "Sep 2026 vs Sep 2025"}. None unless the source gave a quarter (a year's figures
    are not a quarter's, so a company with no quarterly table has none)."""
    ly = snap.get("latest_yoy") if isinstance(snap, dict) else None
    if not isinstance(ly, dict) or ly.get("basis") not in ("quarter", "half"):
        return None
    out = {"of": str(ly.get("of") or "")[:40] or None, **({"basis": "half"} if ly["basis"] == "half" else {})}
    for k in ("sales", "profit"):
        v = _num(ly.get(k))
        out[k] = round(v, 1) if v is not None else None
    return out if out["sales"] is not None or out["profit"] is not None else None


def facts(region: str, symbol: str, p: dict, nums: dict, snap: dict, trend: dict | None, prices: dict | None,
          filings: list[dict], exchange: str, red_flags: int | None = None, checks: dict | None = None) -> dict:
    """What a page shows, from what the deep dive already works out. Plain numbers and words; nothing from AI.
    `red_flags` is how many red-flag filings (India) the last three months held, for the stock screens. `checks` carries
    what the market value is checked against (see cap_problem): "sales_usd" (a year's revenue, $ million),
    "cap_unverified" (depositary shares whose ratio couldn't be read) and "not_company" (what the symbol is instead)."""
    # (cash from operations too, for a theme's cash-against-profit line: THEME-1; a page stored before has none, and the line says how many it counts)
    # R30: and income outside operations and capex over revenue, for a theme's checks of a figure before it is used (theme_data.validate_row)
    # R46: and the statement's lines between EBITDA and net profit (operating profit, interest, depreciation, profit before tax, tax rate), so
    # a theme reconciles a net margin above its EBITDA margin from the year's own lines and names the line that covers the gap
    years = [{k: y.get(k) for k in YEAR_KEYS} for y in (nums.get("years") or [])[-5:]]
    # ux128 (C21-6): the last eight reported quarters (revenue, net profit, revenue against the same quarter a year before), for a table under
    # the yearly one; a page stored before has none and shows none until its next build (a page is rebuilt within FRESH, a day)
    quarters = [{k: q.get(k) for k in QUARTER_KEYS} for q in (nums.get("quarters") or [])[-QUARTERS_SHOWN:]]
    prices = dict(prices or {})
    checks = checks or {}
    if _num(prices.get("price")) is None and _num(snap.get("price")) is not None:
        # no daily candles: the fundamentals source's price, a last trade, dated by the session it is from and never
        # called a close (R7V-004: HAL "Last price ₹4,647.00" with no date, the page "as of" the day it was built)
        prices.update(price=snap["price"], price_at=session_day(region).isoformat(), price_basis="last")
    # the EBITDA margin of the latest year in the table, as the net margin is: one period for the headline and the table
    # (R8V-010: Kinetic Seas' "EBITDA margin 43.7%" was its last twelve months', above a table whose latest year says
    # −1,634.4%)
    opm = years[-1].get("opm") if years else snap.get("opm")
    # a bank or lender (its results have no operating margin), or an insurer or other financial: EBITDA margin and debt to
    # equity mean nothing for them, and the page leaves them out (DK-023: LICI showed both)
    financial = bool(nums.get("bank")) or _financial(p, nums, symbol)
    # no daily candles: the year's range is the fundamentals source's, in whole rupees cut down (TCS ₹1,976 against the
    # exchange's 1,976.80), which the exchange's 52-week report replaces when the page is served (DK-028)
    whole_range = _num(prices.get("low52")) is None and _num(snap.get("low52")) is not None
    name = p.get("name") or symbol             # a name is its owner's: never reworded (Release 236: branding.public_text is for our own messages)
    if region == "US":
        name = strip_registration(name)
        if p.get("registrant") and name:
            # fix20 (owner, 18 Nov: "Exxon Mobil Corporation"): a company whose figures are its predecessor's reports is named as that
            # registrant names itself (sec.SEC.company); the listed holding company's own name kept beside it, so a theme shows this one
            checks = {**checks, "registrant": str(p["registrant"])}
    return {
        "v": FACTS_VERSION, "cap_checks": CAP_CHECKS, "fig_rule": FIGURE_RULE, **{k: checks[k] for k in ("sales_usd", "cap_unverified", "not_company", "divs_paid", "pe_basis", "pe_end", "eps",
                                                      "foreign", "profit_usd", "annual_unread", "quarters_unread", "cover_unread", "ads_unread", "annual_filed", "annual_form", "no_numbers", "cap_why",
                                                      "type_unread", "eps_q", "no_interest", "pe_oneoff", "revenue_basis", "registrant", "filed_with",
                                                      "shares_apart", "shares_agree", "cap_rule", "eps_rule", "demerger_on", "level_on", "cut_on", "acts")
                               if checks.get(k) is not None},
        **({"book_rule": BOOK_RULE} if region == "US" else {}),
        **({"book_as_of": p["balance_now"]["at"]} if region == "US" and (p.get("balance_now") or {}).get("equity") is not None else {}),
        "region": region, "symbol": symbol, "name": name, "exchange": exchange,
        # data100: a US company's SEC number, so an old ticker of it that has no page of its own finds its page now (renamed_to)
        **({"cik": int(p["cik"])} if region == "US" and str(p.get("cik") or "").isdigit() else {}),
        "industry": _dedupe(str(x) for x in (p.get("industry_path") or []) if x)[:4],
        "currency": "USD" if region == "US" else "INR", "unit": nums.get("unit") or ("$ million" if region == "US" else "₹ crore"),
        # the currency the figures are reported in and today's dollar rate for it (R22: a theme converts every money figure to one currency)
        **({"report_currency": p["currency"], "fx": p["fx"]} if p.get("currency") and p.get("currency") not in ("USD", "INR") and p.get("fx") else
           {"report_currency": p["currency"]} if p.get("currency") and p.get("currency") not in ("USD", "INR") else {}),
        "price": prices.get("price"), "price_at": prices.get("price_at"),
        "price_basis": prices.get("price_basis"), **({"price_flat": prices["price_flat"]} if prices.get("price_flat") else {}),
        **({"thin_trading": True} if prices.get("thin_trading") else {}),
        "high52": prices.get("high52") or snap.get("high52"), "low52": prices.get("low52") or snap.get("low52"),
        **({"range_whole": True} if whole_range else {}),
        **({"range_since": prices["range_since"]} if prices.get("range_since") else {}),
        "market_cap": snap.get("market_cap_cr"), "market_cap_unit": "$ million" if region == "US" else "₹ crore", "pe": snap.get("pe"),
        **({"pe_why": snap["pe_why"]} if snap.get("pe_why") else {}),
        **({"basis": p["basis"]} if region == "IN" and p.get("basis") in ("consolidated", "standalone") else {}), "roe": snap.get("roe"), "roce": snap.get("roce"),
        "div_yield": snap.get("div_yield"), **{k: snap[k] for k in DIV_KEYS[1:] if snap.get(k) is not None}, "profit_ttm": _ttm_profit(p), **({"owners_ttm": o} if (o := _owners_ttm(p)) is not None else {}),
        "net_margin": snap.get("net_margin"), **({"gain_why": snap["gain_why"]} if snap.get("gain_why") else {}), "opm": opm, "debt": snap.get("debt_cr"), "debt_equity": snap.get("debt_equity"),
        **({"debt_as_of": snap["debt_as_of"]} if snap.get("debt_as_of") else {}),
        "bank": financial, "years": years, **({"quarters": quarters} if quarters else {}), "currency_note": " ".join(x for x in (p.get("currency_note"), p.get("scale_note"), p.get("sales_note"), p.get("restated_note")) if x) or None,
        **{k: p[k] for k in ("sales_below_nil", "sales_in_part", "sales_two_ways", "stated_apart", "years_apart", "rev_rule") if p.get(k)},
        "scale_rule": figure_scale.RULE, **({"scale_left_out": p["scale_left_out"]} if p.get("scale_left_out") else {}), "basis": nums.get("basis"),
        # for a theme's deep dive (THEME-1), from the figures the company page shows: book value and P/B (the page's Valuation), interest cover (its Debt
        # and cash), cash on hand (the balance sheet's breakdown, for enterprise value) and the latest quarter against the year-ago quarter
        **_theme_figures(p, snap, financial),
        # a lender's own measures (NPA, net interest income and profit over assets) for a theme's lender columns (R18)
        **({"lender": lf} if (lf := lender_figures(p) if financial and region == "IN" else None) else {}),
        # r3a: the Ratios table's working-capital days and the fixed assets of the same years, for a theme's working capital (kept_ratios)
        **({"wc_table": wc} if (wc := kept_ratios(p)) else {}),
        "growth": {k: (nums.get("growth") or {}).get(k) for k in ("sales_cagr_3y", "profit_cagr_3y", "sales_cagr_5y", "profit_cagr_5y")},
        "q": quarter_yoy(snap),
        # seo208: the latest quarter's shareholding pattern (promoters, FIIs, DIIs, the public, the count of shareholders), for the company's
        # public shareholding page; only the latest quarter, what a visitor and a Free account see (twelve quarters are Basic's)
        **({"holding": h} if region == "IN" and (h := latest_holding(p)) else {}),
        "stage": (trend or {}).get("stage"), "stage_days": (trend or {}).get("stage_days"),
        "st_up": (trend or {}).get("st_up"), "st_days": (trend or {}).get("st_days"),
        "filings": listed_filings(filings)[:6],
        "red_flags": red_flags, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def latest_holding(p: dict | None) -> dict | None:
    """seo208: the newest quarter of the shareholding table the fundamentals page carries, {"quarter", "promoters", "fiis", "diis",
    "government", "public", "others", "shareholders"} (percent of shares, the count of shareholders); None without one."""
    try:
        from .company_tables import holding_quarters
        qs = holding_quarters((p or {}).get("shareholding"))
    except Exception:
        return None
    for q in reversed(qs):
        if any(q.get(k) is not None for k in ("promoters", "fiis", "diis", "public")):
            return {k: v for k, v in q.items() if v is not None and k != "pledge"}
    return None


_EMPTY_SUBJECTS = {"update", "updates", "general update", "general updates", "other", "others", "miscellaneous"}
_EMPTY_LABELS = {"other update", "general update", "update"}
# filings that are routine paperwork, not news (DK-018: "Copy of Newspaper Publication" and its like filled RELIANCE's list)
FILING_NOISE = re.compile(r"newspaper|trading window|(?:loss|duplicate)\b.{0,30}\bcertificate|investor complaints|regulation 74\s*\(5\)|"
                          r"depositories and participants|compliance certificate", re.I)
# "Reliance Industries Limited has informed the Exchange regarding …": the part before what the filing is about
_FILING_LEAD = re.compile(r"^.{0,140}?\b(?:has|have|had)\s+(?:informed|intimated|apprised|submitted|filed|enclosed)\s+(?:the\s+)?"
                          r"(?:stock\s+)?exchanges?\b[,.]?\s*(?:(?:about|regarding|that|on|of|the|with respect to|in respect of)\s+)*", re.I)
FILING_SUMMARY_MAX = 110


def filing_title(t: str) -> str:
    """A filing's "type: subject" with the part that says nothing left out: "Credit rating: Credit Rating" and "Other
    update: Updates" read as the type alone, "Other update: Copy of Newspaper Publication" as the subject alone
    (R91-004: RELIANCE's list was hard to scan)."""
    label, sep, rest = str(t or "").partition(": ")
    if not sep:
        return str(t or "")
    lab, sub = label.strip(), rest.strip()
    if not sub or sub.lower() == lab.lower() or sub.lower() in _EMPTY_SUBJECTS:
        return lab
    if lab.lower() in _EMPTY_LABELS:
        return sub
    return f"{lab}: {sub}"


def filing_summary(text: str, label: str = "") -> str:
    """What a filing is about, from the exchange's summary of it: the first sentence without the company's "has informed
    the Exchange regarding" lead, at most FILING_SUMMARY_MAX characters; "" when nothing but the type is left."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    m = _FILING_LEAD.match(t)
    if m:
        t = t[m.end():]
    t = t.strip(" .:-–")
    if label and t.lower().startswith(label.lower()):
        t = t[len(label):].lstrip(" .:-–,")
    t = re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])", t, maxsplit=1)[0].rstrip(" .")
    if len(t) < 6 or t.lower() in _EMPTY_SUBJECTS or t.lower() == label.lower():
        return ""
    if len(t) > FILING_SUMMARY_MAX:
        t = t[:FILING_SUMMARY_MAX].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"
    return t[:1].upper() + t[1:]


def filing_entry(x: dict) -> dict | None:
    """One filing as the page lists it, {at, title, name, url}: `name` says what the filing is (the exchange's subject, or
    its summary when the subject is a generic "Updates"), `url` is the document on the exchange or the SEC. None for
    routine paperwork (FILING_NOISE) and for an "Other update" that says nothing (DK-018: "Other update", "Credit
    rating" and "Copy of Newspaper Publication" as bare text with no document behind them). A row that has a name
    already is returned as it is; one stored before names were kept is worked out from its title."""
    if x.get("name"):
        return x
    title = str(x.get("title") or "").strip()
    text = str(x.get("text") or "")
    lab, sep, sub = title.partition(": ")
    lab, sub = lab.strip(), sub.strip()
    generic = bool(sep) and (not sub or sub.lower() == lab.lower() or sub.lower() in _EMPTY_SUBJECTS)
    if FILING_NOISE.search(title) or (generic and FILING_NOISE.search(text[:240])):
        return None
    if not sep:
        name = title
    elif not generic:
        name = filing_title(title)
    else:
        about = filing_summary(text, lab)
        if lab.lower() in _EMPTY_LABELS:
            name = about
        else:
            name = f"{lab}: {about}" if about else lab
    if not name:
        return None
    url = str(x.get("url") or "")
    return {"at": str(x.get("at") or "")[:10], "title": title, "name": name, **({"url": url} if url.startswith("https://") else {})}


def listed_filings(rows: list[dict]) -> list[dict]:
    """The filings a page lists: each with a name and a link (filing_entry), routine paperwork left out, a repeat
    (the same date and name) shown once. A filing's words are the company's own: shown as filed, never reworded (Release 236)."""
    out = []
    for x in rows or []:
        y = filing_entry({**x, "title": str(x.get("title") or "")[:200], "text": str(x.get("text") or "")[:600]}) if isinstance(x, dict) else None
        if y:
            out.append(y)
    return unique_filings(out)


def unique_filings(rows: list[dict]) -> list[dict]:
    """Filing rows with an exact repeat (the same date and title) dropped, as the exchange lists a general update twice
    (R26-009: RELIANCE's "14 Oct 2026 Other update: General Updates" in a row twice)."""
    seen, out = set(), []
    for x in rows or []:
        k = (str(x.get("at") or "")[:10], re.sub(r"\s+", " ", str(x.get("name") or x.get("title") or "")).strip().lower())
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


# "/DE/", "/MD/", "/CAN/" (any case), "/NEW"; fix20 (the live R75 US Steel and metals deck: "Southern Copper Corp/"): a lone trailing "/"
_REGISTRATION = re.compile(r"\s*[/\\]\s*(?:(?:[A-Za-z]{2,3}|NEW)\s*[/\\]?)?\s*$")


def strip_registration(name: str | None) -> str | None:
    """A US filer's name without the state of incorporation or the re-registration mark its filing appends: "Rivian
    Automotive, Inc. / DE", "APPLIED MATERIALS INC /DE/", "COSTCO WHOLESALE CORP /NEW" (DK-024)."""
    if not name:
        return name
    out = str(name).strip()
    for _ in range(2):
        out = _REGISTRATION.sub("", out).strip() or out
    return out.replace("\\", "").strip() or out       # (acc113, LIVE20-033: "US BANCORP \DE\": a stray backslash mark goes too)


def _financial(p: dict, nums: dict, symbol: str) -> bool:
    """Whether the company is a lender, insurer or other financial, by the industry it is filed under: EBITDA margin and
    debt to equity aren't measures of such a business (DK-023)."""
    try:
        from . import industry
        return industry.classify(p, nums, symbol)["group"] in FINANCIAL_GROUPS
    except Exception:
        return False


def parted_in_year(region: str, symbol: str | None, to) -> str | None:
    """The ex-date of the last Indian demerger inside the year of prices that ends on `to`; None without one, or with the list unread."""
    try:
        from . import demergers
        got = [a for a in demergers.since(region, symbol, (date.fromisoformat(str(to)[:10]) - timedelta(days=RANGE_DAYS)).isoformat(), str(to)[:10]) if demergers.named(a)]
        return got[-1]["ex_date"] if got and region == "IN" else None
    except Exception:
        return None


def level_due(f: dict | None) -> bool:
    """Whether a stored page's range, trend and market value were read before its prices were set level over a demerger inside their year:
    Vedanta's page gave a 52-week high of 416.10 and no word of the business it split off. Built again when opened."""
    if not isinstance(f, dict) or f.get("region") != "IN" or not f.get("price_at"):
        return False
    cut = parted_in_year("IN", f.get("symbol"), f["price_at"])
    return bool(cut) and f.get("level_on") != cut


def fresh(stored: dict | None, region: str, now: float | None = None) -> bool:
    """Whether a stored page can be shown as it is: a page with facts until its market closes again (then its price is a
    session behind), and never past FRESH; a page the sources had nothing on for EMPTY_FOR."""
    if not stored:
        return False
    now = now if now is not None else time.time()
    ts = stored.get("ts", 0) or 0
    if not stored.get("facts"):
        return now - ts < EMPTY_FOR
    if now - ts >= FRESH:
        return False
    if (stored["facts"].get("v") or 1) < FACTS_VERSION:
        return False                     # a page built before the facts a page shows now: rebuilt when next opened
    if cap_rule_due(stored["facts"]):
        # LIVE16B-002: an Indian page built before today's share-count rules is built again when next opened, not only in its turn in the
        # screens' sweep (20 pages a half hour, behind the pages with none): TCS's page still said ₹8.35 lakh cr 1.5 h after Release 78
        return False
    if figure_rule_due(stored["facts"]):
        return False                     # Release 236: built before today's rules for EBITDA and capex
    if level_due(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # its prices still count a demerger as a fall (at most hourly, in case the list was read in between)
    if figure_scale.page_due(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # ov252: a year or an amount at the wrong scale, built before the rule that leaves it out: built again when opened
    if financial_mismatch(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # r581: a financial filer's revenue below its net profit: built again (at most hourly)
    if revenue_part_due(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # e78: a revenue below the net profit, built before the principal line was read: built again
    if book_rule_behind(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # round 38: a P/B on the year's book value, built before it was the newest quarter's
    if eps_rule_due(stored["facts"]) and now - ts >= UNREAD_FRESH:
        return False                     # a P/E on the year for a company that files quarters, built before they were read whole
    if (stored["facts"].get("annual_unread") or stored["facts"].get("quarters_unread") or stored["facts"].get("type_unread")
            or stored["facts"].get("ads_unread") or stored["facts"].get("cover_unread") or annual_behind(stored["facts"])) \
            and now - ts >= UNREAD_FRESH:
        return False                     # built without its latest annual report, which couldn't be read then (R8V-003, R10V-002)
    if region == "IN" and cap_missing_reason(stored["facts"]) == "unknown" and cap_gap_due(stored["facts"], now - ts):
        return False                     # rel247: no market value and no reason for it: built again when next opened
    settled = last_close(region, datetime.fromtimestamp(now, timezone.utc))[1].timestamp() + settle(region)
    # its own build, or the price job's re-read of its price, came after the market's latest settled close
    return ts >= settled or (stored.get("price_ts") or 0) >= settled


BUILT_KEY = "stocks:built:"          # stocks:built:<region> = {"at", "pages": every stored page, "shown": those with something to show}
# seo102: the day each company page's reported content last changed, for the sitemap's <lastmod> (it said the companies list's refresh day,
# that is today, for all 13,400 pages every day, which teaches a search engine to ignore it). stocks:mod:<region> = {symbol: [print, day]}:
# `print` is a short hash of what the page reports (CONTENT_KEYS: the name, industry, yearly figures, growth, latest quarter and filings),
# never the price, the range, the market value or the trend, which move with every close. Kept by the screens' gathering of the stored
# pages (screens.build_index), which reads every stored page anyway; a page first seen takes the newest of its filings' dates and its
# annual report's filing date, else the day it was built.
MOD_KEY = "stocks:mod:"
CONTENT_KEYS = ("name", "exchange", "industry", "unit", "basis", "currency_note", "report_currency", "years", "growth", "q", "lender",
                "no_numbers", "not_company", "annual_filed")
ISO_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


def content_print(f: dict | None) -> str:
    """A short hash of what a page reports (CONTENT_KEYS and its filings' dates and names), the same for two builds that differ only in
    the price and what moves with it."""
    f = f or {}
    got = {k: f.get(k) for k in CONTENT_KEYS if f.get(k) not in (None, "", [], {})}
    got["filings"] = [[str(x.get("at") or "")[:10], str(x.get("name") or "")] for x in f.get("filings") or [] if isinstance(x, dict)]
    return hashlib.sha1(json.dumps(got, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def first_day(f: dict | None, ts: float | None) -> str:
    """The day a page first seen by the change log is taken to have last changed: the newest date it reports (a filing's, its annual
    report's), never after the day it was built; else that day."""
    built = datetime.fromtimestamp(float(ts or time.time()), timezone.utc).date().isoformat()
    days = [str(x.get("at") or "")[:10] for x in (f or {}).get("filings") or [] if isinstance(x, dict)]
    days.append(str((f or {}).get("annual_filed") or "")[:10])
    days = [d for d in days if ISO_DAY.match(d) and d <= built]
    return max(days) if days else built


def content_days(region: str) -> dict[str, str]:
    """{symbol: the day its page's reported content last changed} (MOD_KEY); {} before the first gathering or when storage is down."""
    got = _setting(MOD_KEY + region) or {}
    return {s: v[1] for s, v in got.items() if isinstance(v, list) and len(v) == 2 and ISO_DAY.match(str(v[1]))} if isinstance(got, dict) else {}


def note_content(region: str, prints: dict[str, tuple[str, str]], today: str | None = None) -> dict[str, list]:
    """Bring the change log up to date with the stored pages as gathered now: `prints` is {symbol: (content_print, first_day)}. A page whose
    print is unchanged keeps its day; a changed one takes `today`; a page first seen takes its first_day; a page no longer stored is
    dropped. Written only when something changed. Returns the log."""
    today = today or datetime.now(timezone.utc).date().isoformat()
    old = _setting(MOD_KEY + region)
    old = old if isinstance(old, dict) else {}
    new: dict[str, list] = {}
    for sym, (fp, first) in prints.items():
        was = old.get(sym)
        if isinstance(was, list) and len(was) == 2 and ISO_DAY.match(str(was[1])):
            new[sym] = was if was[0] == fp else [fp, today]
        else:
            new[sym] = [fp, first if ISO_DAY.match(str(first or "")) else today]
    if new != old:
        try:
            _put(MOD_KEY + region, new)
        except Exception as ex:
            print("stock pages: could not save the change log", region, str(ex)[:120])
    return new
# how far the stored pages are rebuilt to the facts a page shows now (owner, 13 Nov: "show how far the company-page rebuild has got"):
# stocks:rebuild:<region> = {"at", "version", "current": pages with facts at FACTS_VERSION, "of": pages with facts, "pages": every stored
# page}, counted while the screens' index gathers every stored page (no read of its own), and read by Admin, kept REBUILD_MEMORY
REBUILD_KEY = "stocks:rebuild:"
REBUILD_MEMORY = 300
_rebuild_mem: dict = {"at": 0.0, "value": None}


def rebuild_counts(facts_list) -> dict:
    """Of the stored pages' facts, those with something to show (`of`) and among them those built at FACTS_VERSION (`current`)."""
    current = of = 0
    for f in facts_list:
        if has_content(f):
            of += 1
            current += (f.get("v") or 1) >= FACTS_VERSION
    return {"version": FACTS_VERSION, "current": current, "of": of}


def rebuild_progress(now: float | None = None, regions=("IN", "US")) -> dict:
    """Admin's line on the rebuild: per market, the stored pages at the current facts version N of M and when they were counted.
    A count kept at an earlier version (a new version deployed, the index not gathered since) is not this version's: `counted` False."""
    now = now if now is not None else time.time()
    hit = _rebuild_mem.get("value")
    if hit is not None and now - _rebuild_mem["at"] < REBUILD_MEMORY:
        return hit
    markets = []
    for region in regions:
        got = _setting(REBUILD_KEY + region) or {}
        if got.get("version") == FACTS_VERSION and isinstance(got.get("of"), int):
            markets.append({"region": region, "counted": True, "current": int(got.get("current") or 0), "of": got["of"],
                            "pages": got.get("pages"), "at": got.get("at")})
        else:
            markets.append({"region": region, "counted": False, "at": got.get("at")})
    value = {"version": FACTS_VERSION, "markets": markets}
    _rebuild_mem.update(at=now, value=value)
    return value
FOREIGN_OTC = re.compile(r"^[A-Z]{4}[FY]$")      # a foreign company's US over-the-counter line: it rarely files results here


def has_content(f: dict | None) -> bool:
    """Whether a page has something to show and may be indexed: facts of a company. A listed company the sources had
    nothing on (no price and no numbers) is a short noindex page, and a fund or a note filed under a company's name a
    404 (see render)."""
    return bool(f) and not f.get("not_company") and not f.get("no_numbers")


def indexable(f: dict | None, newest: str | None = None) -> bool:
    """Whether a company's page is offered to search engines: it has reported numbers to show (has_content) AND a recent share
    price. A page with only one of the two (no recent price: suspended, delisted or untraded; or no reported numbers) is thin,
    so it is noindex and left out of the sitemap; a visitor who opens it still reads what there is (AS1: AdSense's
    low-value-content rule, docs/ADMIN.md). seo102: a price is recent when it is no more than STALE_PRICE_DAYS older than `newest`,
    the market's newest close among the stored pages (market_newest); a share untraded that long is suspended or delisted, and its
    page, a month-old price over old figures, was one of thousands Google left uncrawled. Without `newest` any price counts."""
    return has_content(f) and _num((f or {}).get("price")) is not None and not price_stale(f, newest)


def sitemap_ok(f: dict | None, newest: str | None = None) -> bool:
    """Whether a stored page may be listed in the sitemap: it is indexable, and the build knew
    what the ticker is, so it can't turn out to be a fund's 404 when next built (R12-013: GSMT). A page whose build
    couldn't read that is built again within the hour when opened, like one whose annual report couldn't be read."""
    return indexable(f, newest) and not (f or {}).get("type_unread")


FULL_YEARS = 2                 # speed175: the years of revenue and profit a page with full figures shows at least


def full_figures(f: dict | None, newest: str | None = None) -> bool:
    """speed175: whether a listed page shows the full set of figures (the pages a company sitemap leads with): it may be listed
    (sitemap_ok), its market value passes every check, its table has at least FULL_YEARS years with both a revenue and a profit, and its
    newest year isn't more than about 15 months behind its price (figures_stale)."""
    if not sitemap_ok(f, newest) or shown_cap(f) is None or figures_stale(f):
        return False
    years = [y for y in (f or {}).get("years") or [] if isinstance(y, dict)
             and str(y.get("year") or "").strip().upper() != "TTM" and _num(y.get("sales")) is not None and _num(y.get("profit")) is not None]
    return len(years) >= FULL_YEARS


STALE_PRICE_DAYS = 30          # seo102: a last close this many days older than the market's newest says the share isn't trading


def price_stale(f: dict | None, newest: str | None) -> bool:
    """Whether a page's price is more than STALE_PRICE_DAYS older than `newest` (an ISO day); False when either day is unknown."""
    at = str((f or {}).get("price_at") or "")[:10]
    if not newest or not ISO_DAY.match(at) or not ISO_DAY.match(str(newest)[:10]):
        return False
    return (date.fromisoformat(str(newest)[:10]) - date.fromisoformat(at)).days > STALE_PRICE_DAYS


def newest_day(days) -> str | None:
    """The newest ISO day of `days` that isn't after tomorrow (a damaged date in the future never makes every other page stale)."""
    cap = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    return max((d for d in (str(x or "")[:10] for x in days) if ISO_DAY.match(d) and d <= cap), default=None)


_NEWEST: dict = memguard.goes_with("screens index", {})             # region -> (the index rows it was worked out from, their mark, the newest close)


def market_newest(region: str) -> str | None:
    """The newest close among the screens' index of stored pages (worked out once per index, as _sized is), or None before the first."""
    from . import screens
    rows = _index_rows(region)
    mark = (screens.version(region), len(rows))
    hit = _NEWEST.get(region)
    if hit is not None and hit[0] is rows and hit[1] == mark:
        return hit[2]
    newest = newest_day(r.get("price_at") for r in rows)
    if screens.version(region) == mark[0]:
        _NEWEST[region] = (rows, mark, newest)
    return newest


_thin: set[tuple[str, str]] = set()          # companies already marked in this process


_no_page: set[tuple[str, str]] = set()       # those marked as no company at all (a fund, a note): their address answers 404
_no_page_kept: dict = {}                     # region -> (time, the symbols), ten minutes


def _mark_thin(region: str, symbol: str, thin: bool, no_page: bool = False):
    """Remember which companies' pages had nothing to show (the page says so and is kept out of search results), so the
    sitemap doesn't list them. One tiny setting per company; written once, cleared when facts turn up. `no_page`: what the
    symbol names isn't a company (a fund, a note), so its address is a 404: no public page links there (no_page_symbols)."""
    key = f"stocks:thin:{region}:{symbol}"
    try:
        if thin and ((region, symbol) not in _thin or (no_page and (region, symbol) not in _no_page)):
            _thin.add((region, symbol))
            if no_page:
                _no_page.add((region, symbol))
            _put(key, 2 if no_page else 1)
        elif not thin:
            _thin.discard((region, symbol))
            _no_page.discard((region, symbol))
            if _setting(key):
                db.delete_setting(key)
    except Exception as ex:
        print("stock pages: could not mark", key, str(ex)[:120])


def thin_symbols(region: str) -> set[str]:
    """The companies whose last build had nothing to show."""
    try:
        return {k.rsplit(":", 1)[1] for k, _ in db.all_settings_with_prefix(f"stocks:thin:{region}:")}
    except Exception:
        return set()


def no_page_symbols(region: str) -> set[str]:
    """The listed symbols whose address is a 404 because they name no company (_mark_thin's `no_page`), kept ten minutes: a public page that
    names one writes its name without a link (ESMR on the software theme and SWDR on the property trusts' sent Google to a 404)."""
    hit = _no_page_kept.get(region)
    if callable(lists_may_load) and not lists_may_load():      # the minute the old container still runs: no list is read, the ones known here are used
        return (hit[1] if hit else set()) | {s for r, s in _no_page if r == region}
    if not hit or time.time() - hit[0] > 600:
        try:
            got = {k.rsplit(":", 1)[1] for k, v in db.all_settings_with_prefix(f"stocks:thin:{region}:") if str(v).strip() == "2"}
        except Exception:
            got = hit[1] if hit else set()
        hit = _no_page_kept[region] = (time.time(), got)
    return hit[1] | {s for r, s in _no_page if r == region}


LONG_STALE_DAYS = 10           # a page whose own close is older than this (calendar days) is read after the rest


class Pages:
    """Built pages: in memory for a few minutes, stored until the market's next close, and rebuilt at most `per_minute`
    times a minute. `gather(region, company)` builds one company's facts from the sources, or returns None when they
    have nothing."""

    def __init__(self, gather, per_minute: int = 6, older=None):
        # `older(region, symbol, facts)`: a stored page from before FACTS_VERSION, served while it can't be rebuilt,
        # brought in line where that's cheap (see main.stock_page_older_facts)
        self.gather, self.per_minute, self.older = gather, per_minute, older
        self.limit = None              # () -> builds a minute now, when it moves with the hour (main: more in India's night and at the weekend)
        self.on_built = None           # (region, symbol, facts) after a page is built and stored: screens.note_page
        self.on_priced = None          # (region, symbol, facts) after a stored page is moved to a newer close: screens.note_price (LIVE3-003)
        self.mem = TTLCache(max_items=3000)
        self.recent: deque = deque()
        self.lock = threading.Lock()
        self.building: dict[str, threading.Lock] = {}
        self.inflight: dict = {}       # mem100: page key -> the Future of its build under way
        self.pool = None               # mem100: the builders' threads, made on the first build
        # deck139 (the live logs of 6 Dec 04:55-07:49 UTC: "Screener.in isn't answering" every 5 s for hours): when a source is down the
        # stored copy is served, so a job asking for the page saw no failure and kept asking at the night pace; the last failed build of
        # each page, {"IN:SYM": time}, so the indexer can count it as the busy answer it is (failed_since). Bounded: one entry a page
        self.failed_at: dict[str, float] = {}
        self.prices_done: dict[str, str] = {}          # {region: the close every stored page's price was read at}
        self.settled: dict[str, tuple] = {}            # {region: (the close, {page: its stored text that needs nothing at it}, {...that waits for the official close})}
        self.tried_at: dict[str, tuple[str, dict[str, float]]] = {}      # {region: (close, {symbol: when it was last read with no newer close})}
        self.tries: dict[str, tuple[str, dict[str, int]]] = {}    # {region: (close, {symbol: reads with no newer close})}

    MAX_TRIES = 8              # reads of one page at one close that found no newer candle, before it waits for its next build
    # acc131 (LIVE23A-001: the deck, the public theme page and the US screener at the 3 Dec close 76 minutes after the 4 Dec close, NVDA
    # $3.63 tn against $3.35 tn on its own page, which reads its candles live): eight quick tries (3 minutes apart) ran out before the
    # source's candle for the day was in, and the page then waited for the next close. A page out of quick tries is read once more every
    # LATE_RETRY seconds for LATE_FOR seconds after the close settled: only the LATE_TOP largest such pages a pass, and none whose last close
    # is weeks old (a suspended company), so a source is never asked for the long tail again and again.
    LATE_RETRY = 20 * 60
    LATE_FOR = 8 * 3600
    LATE_TOP = 40


    def _may_build(self) -> bool:
        with self.lock:
            now = time.time()
            while self.recent and now - self.recent[0] > 60:
                self.recent.popleft()
            if len(self.recent) >= (self.limit() if self.limit else self.per_minute):
                return False
            self.recent.append(now)
            return True

    def _as_served(self, region: str, symbol: str, f: dict | None) -> dict | None:
        """A stored page as it is served: its former tickers kept (a page kept in memory was noted when it was read), an older one brought in line."""
        if f:
            note_formers(former_tickers(symbol, f, region), region)
        if f and self.older and (f.get("v") or 1) < FACTS_VERSION:
            try:
                return self.older(region, symbol, f)
            except Exception as ex:
                print("stock pages: older page not brought in line:", region, symbol, str(ex)[:120])
        return f

    def peek(self, region: str, symbol: str) -> dict | None:
        """A company's stored facts as they are, however old, without building anything: for the app's company page to
        use the same reported earnings as the public page (R7O-004). None when nothing is stored."""
        key = f"stocks:page:{region}:{symbol}"
        hit = self.mem.get(key)
        if hit is not None:
            return with_reporting_name(region, symbol, hit or None)
        try:
            stored = _setting(key)
        except Exception:
            return None
        facts = old_quarters.facts(figure_scale.facts_checked(with_regular_yield(region, symbol, (stored or {}).get("facts") or None)))
        if facts and fresh(stored, region):
            self.mem.set(key, facts, 600)            # what _get keeps for a fresh stored page, so the next view skips the parse
        return with_reporting_name(region, symbol, facts)          # e77

    adjust = None              # (region, symbol, facts) -> facts as served: the exchange's 52-week report taken in (R10O-007)

    def get(self, region: str, symbol: str, co: dict) -> dict | None:
        """The company's facts as served: stored or built (see `_get`), with `adjust` applied."""
        f = old_quarters.facts(figure_scale.facts_checked(with_reporting_name(region, symbol, self._get(region, symbol, co))))          # e77, ov252
        if f and self.adjust:
            try:
                return self.adjust(region, symbol, f) or f
            except Exception as ex:                  # the page as stored rather than none
                print("stock pages: adjust failed:", region, symbol, str(ex)[:120])
        return f

    def _get(self, region: str, symbol: str, co: dict) -> dict | None:
        """The company's facts; None when the sources have nothing on it. Raises Busy when a fresh build is due,
        none is allowed right now and nothing is stored."""
        key = f"stocks:page:{region}:{symbol}"
        hit = self.mem.get(key)
        if hit is not None:
            return hit or None
        stored = _setting(key)
        if fresh(stored, region):
            self.mem.set(key, stored.get("facts") or {}, 600)
            if not stored.get("facts"):
                _mark_thin(region, symbol, True)       # a page stored before the sitemap kept track of these
            else:
                note_formers(former_tickers(symbol, stored["facts"], region), region)
            return stored.get("facts")
        with self.lock:
            if len(self.building) > 5000:          # mem100: one lock a company ever built, never let go: the idle ones go
                self.building = {k: v for k, v in self.building.items() if v.locked()}
            one = self.building.setdefault(key, threading.Lock())
        # speed175: the page's lock is held only to see whether a build is under way and start one, never while a build is waited for. It was
        # held through the wait, so a crawler asking for a page with a stored copy waited behind a person's BUILD_WAIT, or behind the whole
        # build a job (the screens' indexer, a theme's gaps) waits for, though the stored copy was there to serve. Two asks for the same page
        # still share one build (`inflight`).
        with one:
            hit = self.mem.get(key)
            if hit is not None:
                return hit or None
            with self.lock:
                fut = self.inflight.get(key)
            if fut is None:
                if not self._may_build():
                    if stored:
                        return self._as_served(region, symbol, stored.get("facts"))
                    raise Busy()
                fut = self._submit(key, lambda: self._build(region, symbol, co, key, stored))
        # mem100 (live: crawled pages 2-7 s, each a rebuild of a page a day old from the sources): a person's request with a stored
        # copy to show waits for the build at most BUILD_WAIT seconds, then is served that copy (as when the minute's builds are used
        # up) while the build finishes behind it, for the next view; anyone else (a job, a page with nothing stored) waits for it
        wait = BUILD_WAIT if stored and stored.get("facts") and db.in_request() else None
        if wait is not None and refigured.lines(stored["facts"]):
            wait = REFIGURE_WAIT                  # Release 261: its figures are known to be read otherwise now: the build itself, when it takes a few seconds
        if wait is not None and _crawler_visit.get():
            wait = 0                 # seo102: a crawler is served the stored copy at once, the build going on behind it
        try:
            return fut.result(timeout=wait)
        except FutureTimeout:
            _served_behind.on = True
            return self._as_served(region, symbol, stored.get("facts"))

    def failed_since(self, region: str, symbol: str, since: float) -> bool:
        """deck139: whether the page's build failed (a source down) at or after `since`, though a stored copy was served."""
        return self.failed_at.get(f"{region}:{symbol}", 0) >= since

    def _submit(self, key: str, fn):
        """mem100: a page's build on the builders' threads (at most BUILDERS at once: a US build reads the SEC's company facts, megabytes of
        JSON, so builds that crawlers set off at the same moment no longer each hold their own), in the asker's context (its request's
        deadlines, as when it was built in the request itself), shared by everyone asking for the same page meanwhile."""
        import contextvars
        from concurrent.futures import ThreadPoolExecutor
        ctx = contextvars.copy_context()
        with self.lock:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(max_workers=BUILDERS, thread_name_prefix="page-build")
            fut = self.inflight[key] = self.pool.submit(ctx.run, fn)

        def done(_):
            with self.lock:
                if self.inflight.get(key) is fut:
                    del self.inflight[key]
        fut.add_done_callback(done)
        return fut

    def _build(self, region: str, symbol: str, co: dict, key: str, stored: dict | None) -> dict | None:
        """One page built from the sources and kept (or, when a source is down, the stored copy kept in memory a while); Busy when a
        source is down and nothing is stored."""
        db._memo.set(None)               # the request's own copy of the settings is not carried past its end (a build may outlast it)
        try:
            got = self.gather(region, co)
        except Exception as ex:      # a source down: the stored copy, however old, or busy
            at = traceback.extract_tb(ex.__traceback__)[-1]          # Release 234: a fault of ours names its line (a source that is down needs none)
            print("stock page build failed:", region, symbol, str(ex)[:160], "" if isinstance(ex, SourceError) else f"({Path(at.filename).name}:{at.lineno})")
            if len(self.failed_at) > 20000:
                self.failed_at.clear()
            self.failed_at[f"{region}:{symbol}"] = time.time()
            if stored:
                f = self._as_served(region, symbol, stored.get("facts"))
                self.mem.set(key, f or {}, 600)
                return f
            raise Busy() from None
        if got:
            got["symbol"] = symbol
            keep_former_tickers(symbol, got, region)
            if region == "US" and got.get("registrant") and got.get("name"):
                # e77: a page that found its reporting registrant names it for the directory and the themes too
                keep_reporting_names(region, {symbol: {"name": got["name"], "listed": got["registrant"]}})
        _put(key, {"ts": time.time(), "facts": got})
        _mark_thin(region, symbol, not indexable(got, market_newest(region)), bool((got or {}).get("not_company")))   # nothing to show, no recent price (or a fund): not in the sitemap
        self.mem.set(key, got or {}, 600)
        self.mem.pop(f"html:{region}:{symbol}")     # mem100: a copy rendered from the stored page while this build ran is not served on
        if self.on_built:
            try:
                self.on_built(region, symbol, got)   # the screens' index takes the page's figures at once (R8O-005)
            except Exception as ex:
                print("stock pages: index not told of", region, symbol, str(ex)[:120])
        return got

    def refresh_prices(self, region: str, bars_of, analyse=None, limit: int = 200, gap: float = 1.0, sleep=time.sleep,
                       now: datetime | None = None, official=None, official_ready=None, official_range=None, ready=None) -> dict:
        """After a market's close: re-read the price of stored pages whose last close is older than the market's, the
        largest companies first, at most `limit` a run with `gap` seconds between reads (so people's pages and
        backtests keep the price sources' room). `bars_of(region, symbol)` gives a company's daily candles, read after
        the close settled. The price, its date, the year's range and the trend move to the new close; the market value
        and P/E move with the price (the share count and the profit stay what was reported); the dividend yield moves
        against it. The reported numbers wait for the page's next full build. `ready()`: whether the market's price source can be
        read at all (India: the broker's daily login); while it can't, no page's candles are asked for and nothing is logged, the
        pages wait for the next pass after it is back (fix98: "price refresh failed: IN 544937 Indian market data is offline: the
        broker login has ended." every minute from IST midnight to the 08:00 login). {"refreshed", "left", "failed"}."""
        now = now or datetime.now(timezone.utc)
        day, at = last_close(region, now)
        if self.prices_done.get(region) == day.isoformat():
            return {"refreshed": 0, "left": 0, "failed": 0}       # every page already read at this close: no storage read
        settled = at.timestamp() + settle(region)
        prefix = f"stocks:page:{region}:"
        due = []
        try:
            rows = db.all_settings_with_prefix(prefix)
        except Exception as ex:                       # storage down: next run
            print("stock pages: price refresh could not read", region, str(ex)[:120])
            return {"refreshed": 0, "left": 0, "failed": 0}
        swapped = 0
        if self.tries.get(region, ("", {}))[0] != day.isoformat():
            self.tries[region] = (day.isoformat(), {})            # each close starts its own count of tries
        tries = self.tries[region][1]
        if self.tried_at.get(region, ("", {}))[0] != day.isoformat():
            self.tried_at[region] = (day.isoformat(), {})
        tried_at = self.tried_at[region][1]
        clock = now.timestamp()
        in_window = clock - settled <= self.LATE_FOR
        paused: list[str] = []

        def spent(symbol: str, stale: int) -> bool:
            """Out of tries for now: the quick tries are used and a late retry isn't due, or isn't allowed (window over, a stale page)."""
            if tries.get(symbol, 0) < self.MAX_TRIES:
                return False
            if not in_window or stale > 0:
                return True
            if clock - tried_at.get(symbol, 0) < self.LATE_RETRY:
                paused.append(symbol)                                 # its next late retry is still to come
                return True
            return False

        def long_stale(stored: dict) -> int:
            try:
                return int((day - date.fromisoformat(str(stored["facts"].get("price_at") or "")[:10])).days > LONG_STALE_DAYS)
            except ValueError:
                return 1
        # ov257: a page that needed nothing at this close is not unpacked and parsed again until its stored text changes: a pass a minute or
        # three parsed every page of the market (some 13,000) for the few hundred it had to read
        if self.settled.get(region, ("",))[0] != day.isoformat():
            self.settled[region] = (day.isoformat(), {}, {})
        _, fine, waits = self.settled[region]
        held = rows.packed() if isinstance(rows, kept_texts.Pairs) else rows
        formers: dict[str, set] = {}              # the former tickers the stored pages name, kept in one write below: no page is built for it
        with memguard.heavy("page-prices"):         # the pass goes through every stored page of the market, one after another
            for at_row, (key, kept) in enumerate(held):
                if kept is not None and (fine.get(key) is kept or official and waits.get(key) is kept and official(key[len(prefix):], day.isoformat()) is None):
                    continue
                raw = rows[at_row][1]
                stored = db.json_value(raw, {}) if not isinstance(raw, dict) else raw
                f = stored.get("facts") or {}
                symbol = key[len(prefix):]
                if f:
                    for t, c in former_tickers(symbol, f, region).items():
                        formers.setdefault(t, set()).add(c)
                # a page read at today's close before the exchange's official close was known: that close now, with no read
                # of prices (R7O-004)
                if f and official and str(f.get("price_at") or "") == day.isoformat() and not f.get("price_official"):
                    c = official(symbol, day.isoformat())
                    if c is not None:
                        # the day's high and low from the same file (LIVE11B-012)
                        moved = with_regular_yield(region, symbol, with_official_close(f, c, official_range(symbol, day.isoformat()) if official_range else None))
                        _put(key, {**stored, "facts": moved})
                        self._priced(region, symbol, moved)
                        self.mem.pop(key)
                        self.mem.pop(f"html:{region}:{symbol}")
                        swapped += 1
                        continue
                at_close = str(f.get("price_at") or "") >= day.isoformat() and is_close(f)
                if not f or at_close or (stored.get("price_ts") or 0) >= settled:
                    waiting = f and official and str(f.get("price_at") or "") == day.isoformat() and not f.get("price_official")
                    (waits if waiting else fine)[key] = kept
                    continue
                if spent(symbol, long_stale(stored)):                # the source has no newer close for it yet (late retries: see LATE_RETRY)
                    continue
                # only the sort key and where the stored text is are kept: parsed, thousands of due pages were some 70 MB held for the few
                # hundred a run reads (MEM-001), and as text some 130 (mem253); a page is unpacked and parsed again when its turn comes
                due.append(((tries.get(symbol, 0), long_stale(stored), -(shown_cap(stored["facts"]) or 0)), symbol, at_row))
        note_formers({t: next(iter(c)) for t, c in formers.items() if len(c) == 1}, region)        # (a name several companies' files share is no ticker)
        # the largest companies first, and a page the source had no newer close for at an earlier try after the rest; a
        # page whose own last close is weeks old (a suspended or delisted company) after those a close or two behind: the
        # tries start again at every deploy, and such pages took every pass (R90-002: "0 updated" for 17 hours, the pages
        # read being 504375 and IDREAM at 29 Sep, WBD at 5 Oct, ICICIPRULI and QRVO with no candles at all)
        due.sort(key=lambda x: x[0])
        spent_n = 0
        kept_due = []
        for x in due:
            if x[0][0] >= self.MAX_TRIES:
                spent_n += 1
                if spent_n > self.LATE_TOP:
                    continue                                          # a late retry is for the largest few only
            kept_due.append(x)
        due = kept_due
        done = failed = errors = 0     # errors: reads that raised, of the failed (the rest had no newer close yet)
        behind: list[str] = []         # a few pages read with no newer close: "SYMBOL (last candle 2026-10-21)", for Admin
        stopped = 0             # pages not tried because the source is down for every one of them
        ok: set[str] = set()
        if due and ready is not None and not _ready(ready):
            stopped, due_now = len(due[:limit]), []          # the source's login has ended: none asked for, none logged
        else:
            due_now = due[:limit]
        for i, (_, symbol, at_row) in enumerate(due_now):
            if i and gap:
                sleep(gap)
            raw = rows[at_row][1]
            stored = db.json_value(raw, {}) if not isinstance(raw, dict) else raw
            try:
                with memguard.heavy("page-prices"):       # a page's candles are read in its turn, not through the pause between pages
                    bars = closed_bars(bars_of(region, symbol) or [], region, now)
            except Exception as ex:                   # no prices for this one today: tried again at its next build
                failed += 1
                errors += 1
                print("stock pages: price refresh failed:", region, symbol, str(ex)[:120])
                if _source_down(ex):
                    # the broker's login has ended (overnight): every other page would fail the same way, one a second;
                    # they are left for the next run instead of tried and logged one by one
                    stopped = len(due[:limit]) - i - 1
                    break
                continue
            stored_before = stored["facts"]
            facts_now = with_regular_yield(region, symbol, with_new_close(stored_before, bars, analyse))
            stored = {**stored, "facts": facts_now}
            if str(facts_now.get("price_at") or "") >= day.isoformat():
                stored["price_ts"] = time.time()      # read at this close: not read again until the next one
                done += 1
                ok.add(symbol)
            else:
                # the source had no candle for the market's last close yet (a small company's day comes in late): tried
                # again at the next runs, a few times, instead of being marked read and left a session behind until the
                # next close (R7V-005: a long tail one or two sessions behind)
                tries[symbol] = tries.get(symbol, 0) + 1
                tried_at[symbol] = clock
                failed += 1
                if len(behind) < 5:
                    behind.append(f"{symbol} (last candle {str(bars[-1].get('t') or '')[:10] if bars else 'none'})")
            _put(prefix + symbol, stored)
            if facts_now is not stored_before:
                self._priced(region, symbol, facts_now)
            self.mem.pop(prefix + symbol)
            self.mem.pop(f"html:{region}:{symbol}")
        retry = sum(1 for _, s, _raw in due[:limit] if s not in ok and 0 < tries.get(s, 0) < self.MAX_TRIES)
        # a page out of quick tries inside the late window keeps the close open: the next pass reads it again once its pause is over
        late = bool(paused) or any(s not in ok and tries.get(s, 0) >= self.MAX_TRIES for _, s, _raw in due[:limit])
        if not stopped and len(due) <= limit and not retry and not late and (official_ready is None or official_ready(day.isoformat())):
            self.prices_done[region] = day.isoformat()            # a page still behind is tried again at its next build
            self.settled.pop(region, None)
        return {"refreshed": done, "left": max(0, len(due) - limit) + stopped, "failed": failed, "errors": errors,
                **({"behind": behind} if behind else {}),
                **({"source_down": True} if stopped else {}), **({"retry": retry} if retry else {}),
                **({"official": swapped} if official else {})}

    def _priced(self, region: str, symbol: str, facts: dict) -> None:
        if self.on_priced:
            try:
                self.on_priced(region, symbol, facts)
            except Exception as ex:
                print("stock pages: index not told of a new close", region, symbol, str(ex)[:120])

    PRICE_KEYS = ("region", "price_at", "price_basis", "price_official", "not_company")

    def html(self, region: str, symbol: str, co: dict) -> str:
        """The rendered page, kept in memory for ten minutes (the sector links read the screens' index)."""
        return self.served(region, symbol, co)[0]

    def served(self, region: str, symbol: str, co: dict) -> tuple[str, dict]:
        """(the rendered page, the price facts it was rendered from), kept together: the page's Cache-Control is worked out from the
        same facts as its words (LIVE3-002: the rendered copy outlived the facts kept beside it, so a page saying "the market has closed
        since" was sent with no facts to go on, and so with the day-long header instead of a minute's)."""
        key = f"html:{region}:{symbol}"
        hit = self.mem.get(key)
        if isinstance(hit, tuple):
            return hit[0].decode("utf-8"), hit[1]
        _served_behind.on = False
        f = self.get(region, symbol, co)
        with market_lists(region) as whole:
            page = render(f, region, symbol, co["name"], faq_extras(region, symbol) if has_content(f) else None)
        facts = {k: (f or {}).get(k) for k in self.PRICE_KEYS if (f or {}).get(k) is not None}
        if not whole:                            # not kept here, and a minute at most in the site's cache (cache_control)
            _served_behind.on = facts["without_lists"] = True
        if not getattr(_served_behind, "on", False):         # mem100: a stored copy shown while its build goes on is not kept
            # mem100: kept as UTF-8 (a page with one "₹" is two bytes a character as text: 82 KB a page, 41 KB as bytes), so the same memory
            # keeps twice the pages; never served past the next close's settle point (R13-006)
            self.mem.set(key, (page.encode("utf-8"), facts), html_ttl(region))
        return page, facts


# ---------- a page before the market's lists are in memory ----------
# 31 Dec 2026: what a company page says of other companies (its peers, its rank, its place in the A to Z, the themes that list it) comes from
# lists of the whole market: the screens' index, every public theme's stored map. The first page after a restart read them all itself. Now one
# thread a market reads them; a request waits LISTS_WAIT for it, then goes out with the company's own facts and without those lists, not kept,
# and the next one has them. In the seconds two containers run side by side nothing is read for it at all (`lists_may_load`, main: mem100).
_without_lists = contextvars.ContextVar("page_without_lists", default=False)
lists_may_load = None                      # () -> whether the market's lists may be read into memory yet
_lists_flight: dict = {}                   # region -> the Event of the read under way
_lists_lock = threading.Lock()


def _lists_ready(region: str) -> bool:
    from . import public_themes, screens
    if screens.held(region) and region in public_themes._THEMES_OF and region in _dir:
        return True                        # the copies there are, read again behind the request when they are old
    if not db.in_request():
        return True                        # a job reads them itself, as before
    if callable(lists_may_load) and not lists_may_load():
        return False
    with _lists_lock:
        done = _lists_flight.get(region)
        if done is None:
            done = _lists_flight[region] = threading.Event()

            def run():
                try:
                    load_lists(region)
                finally:
                    with _lists_lock:
                        _lists_flight.pop(region, None)
                    done.set()
            try:
                threading.Thread(target=run, daemon=True, name=f"page-lists-{region}").start()
            except RuntimeError:           # no thread to be had: read here, as before
                _lists_flight.pop(region, None)
                return True
    return done.wait(LISTS_WAIT)


@contextlib.contextmanager
def market_lists(region: str):
    """Around the making of a public page about one company: gives whether the market's lists may be read for it. When not, _index_rows, the
    themes and the A to Z answer empty inside, and the page is not to be kept (cache_control's "without_lists")."""
    without = _without_lists.set(not _lists_ready(region))
    try:
        yield not _without_lists.get()
    finally:
        _without_lists.reset(without)


def load_lists(region: str) -> None:
    """The market's lists every company page of it reads, into memory: each by itself, one that can't be read is left for the page to try."""
    from . import public_themes, screens
    for name, fn in (("index", lambda: (screens.load_index(region), _sized_view(region))), ("themes", lambda: public_themes.themes_of(region)),
                     ("directory", lambda: directory(region)), ("index lists", lambda: index_lists(region))):
        try:
            fn()
        except Exception as ex:
            print("stock pages: lists not read:", region, name, str(ex)[:120])


# ---------- companies in the same industry ----------
def _index_rows(region: str) -> list[dict]:
    if _without_lists.get():
        return []
    from . import screens               # the screens' index of stored pages: names, industries and market values
    try:
        return screens.load_index(region).get("rows") or []
    except Exception:                    # no index yet, or storage down: StratLab's own sector lists instead
        return []


def _row_cap(region: str, r: dict | None):
    """An index row's market value, None when it fails what cap_problem can check from the row (CAP_CEILING, and for
    India the share count the value and price imply): a row stored before those checks existed never ranks on a value
    its page wouldn't show."""
    r = r or {}
    cap = _num(r.get("market_cap"))
    if cap is None or cap <= 0:
        return None
    # speed175: the checks cap_problem makes on a value, a price and a market and nothing else, said here directly (13,000 rows went through
    # the whole of cap_problem each time the index changed: 0.2 s of a company page). tests/test_speed175.py holds the two to the same answer.
    if cap > CAP_CEILING.get(region, float("inf")):
        return None
    if region == "IN":
        price = _num(r.get("price"))
        if price and price > 0 and cap * 1e7 / price > IN_SHARES_MAX:
            return None
    return cap


_SIZED: dict = memguard.goes_with("screens index", {})          # mem100: region -> (the inputs it was worked out from, the list): one market's list, not one per company page


def _sized(region: str) -> list[dict]:
    """The index's companies whose market value passed its checks, largest first. A US row must come from an index
    built after the checks existed ("cap_checked"); any row whose value fails the checks a row allows (_row_cap) is left
    out whatever its age.

    mem100 (live: crawled company pages taking 2-7 s): every company page worked this out afresh, a cap check and a sort over the market's
    whole index (13,000 rows, ~75 ms a page at production size); now once for the index and the company list as they are (the same objects,
    neither changed since: screens.version counts every change made to the index in memory), the same list as before."""
    from . import screens
    cos = companies(region)
    rows = _index_rows(region)
    mark = (screens.version(region), len(rows), len(cos))
    hit = _SIZED.get(region)
    if hit is not None and hit[0] is rows and hit[1] is cos and hit[2] == mark:
        return hit[3]
    # seo182 (500 on a company page, 14 Dec: "bad operand type for unary -: 'NoneType'" in the sort): the price job changes an index row in
    # place (screens.note_price, under the screens' lock, not this one), so a row checked here could have no market value by the time it was
    # sorted. Each row is now ordered by the value it was checked with, read once, and a row whose value has gone meanwhile is left out of the
    # list rather than placed by a value it no longer shows (the change bumps screens.version: the next ask works the list out again).
    kept = []
    for r in rows:
        if r.get("symbol") not in cos:
            continue
        cap = _row_cap(region, r)
        if cap is None:
            continue
        if region == "US" and not r.get("cap_checked"):
            continue
        kept.append((cap, r))
    kept.sort(key=lambda cr: -cr[0])
    out = [r for _, r in kept if _num(r.get("market_cap")) is not None]
    if screens.version(region) == mark[0]:             # mem253: worked out from an index replaced meanwhile: not kept (it would hold the old rows)
        _SIZED[region] = (rows, cos, mark, out)
    return out


_VIEWS: dict = memguard.goes_with("screens index", {})          # speed175: region -> (the _sized list it was worked out from, its view)


def _sized_view(region: str) -> dict:
    """speed175: what every company page reads out of the market's list by size, worked out once per list (as _sized is) rather than once per
    page (a page filtered and grouped the market's 13,000 rows three times: ~50 ms): {"sized": the list, "fresh": _fresh_rows of it, "ind" and
    "sector": {name lower-cased: its fresh rows, largest first}, "own": {symbol: its row}, "newest": the newest close and "at_newest": the
    symbols at it (None past a few)}. References to the list's own rows, nothing copied."""
    sized = _sized(region)
    hit = _VIEWS.get(region)
    if hit is not None and hit[0] is sized:
        return hit[1]
    fresh = _fresh_rows(sized)
    ind: dict[str, list] = {}
    sector: dict[str, list] = {}
    for r in fresh:
        ind.setdefault(str(r.get("industry") or "").lower(), []).append(r)
        sector.setdefault(str(r.get("sector") or "").lower(), []).append(r)
    own: dict = {}
    for r in sized:
        own.setdefault(r.get("symbol"), r)
    days = [str(r.get("price_at") or "")[:10] for r in sized if r.get("price_at")]
    newest = max(days) if days else None
    at_newest = [r.get("symbol") for r in sized if r.get("price_at") and str(r["price_at"])[:10] == newest] if newest else []
    view = {"sized": sized, "fresh": fresh, "ind": ind, "sector": sector, "own": own, "newest": newest,
            "at_newest": set(at_newest) if len(at_newest) <= 3 else None}
    kept = _SIZED.get(region)
    if kept is not None and kept[3] is sized:
        _VIEWS[region] = (sized, view)
    return view


def _fresh_without(view: dict, symbol: str) -> list[dict] | None:
    """The fresh rows of the market's list but `symbol`'s, as _fresh_rows works them out without it: None when its own close is the only newest
    one (the cut then moves, and the caller works the list out as before)."""
    if view["newest"] and view["at_newest"] is not None and view["at_newest"] <= {symbol}:
        return None
    return [r for r in view["fresh"] if r.get("symbol") != symbol]


LARGE_CAP = {"US": 10_000.0, "IN": 20_000.0}       # $ million, ₹ crore: a large company, whose peers should be of its size
PEER_MIN_SHARE = 0.01                               # a large company's industry peers outside its index group: 1% of its value or more
# an industry named like a catch-all (SIC "...NEC", "Miscellaneous...", business services): its members are not close peers
BROAD_INDUSTRY = re.compile(r"\bnec\b|not elsewhere classified|business services|miscellaneous|blank check|holding", re.I)
PEER_STALE_DAYS = 7                               # a peer whose last price is older than this (before the newest) is left out


def sector_first(region: str, symbol: str, parts: list[str]) -> list[str]:
    """A US company's line under its name with its sector as the page's "Same sector" list names it (the S&P 500's), in
    place of the SEC's broad division before the industry (CX2: Apple read "Manufacturing · Electronic computers" at the
    top and "Information Technology" under Same sector). Any other page's parts as they are."""
    sector = _sp500_sectors().get(symbol) if region == "US" else None
    if not sector or not parts:
        return parts
    rest = parts[1:] if len(parts) > 1 else parts
    return [sector] + [x for x in rest if x.lower() != sector.lower()]


def _sp500_sectors() -> dict[str, str]:
    """{symbol: GICS sector} for the S&P 500 (the committed list), a coarser grouping than the SIC industry."""
    global _SP500_SECTORS
    if _SP500_SECTORS is None:
        try:
            _SP500_SECTORS = {r[0]: r[2] for r in universes.sp500_doc()["rows"] if r[2]}
        except Exception:
            _SP500_SECTORS = {}
    return _SP500_SECTORS


_SP500_SECTORS: dict[str, str] | None = None


def _fresh_rows(rows: list[dict]) -> list[dict]:
    """Rows whose last price is no more than PEER_STALE_DAYS older than the newest in the index (R7V-009: TCS's list
    ranked IDREAM, last price 29 Sep, above KPITTECH, priced 8 Oct). Measured against the index's own newest price, not
    the clock; a row with no price date stays."""
    days = [str(r.get("price_at") or "")[:10] for r in rows if r.get("price_at")]
    if not days:
        return rows
    try:
        cut = (date.fromisoformat(max(days)) - timedelta(days=PEER_STALE_DAYS)).isoformat()
    except ValueError:
        return rows
    return [r for r in rows if not r.get("price_at") or str(r["price_at"])[:10] >= cut]


def peer_sections(region: str, symbol: str, industry: list[str], cap: float | None = None) -> list[dict]:
    """The page's lists of related companies, each {"title", "caption", "rows": [(page symbol, full name)]}, and each
    caption true of its list (R6V-003): the largest companies in the company's own industry by checked market value;
    when that industry has few, the largest in its wider sector; when the index knows none, StratLab's own sector lists,
    said to be unranked.

    A large company (`cap`, its checked market value, else its index row's) whose own industry has fewer than three
    companies at least a tenth its size gets the largest companies of its wider sector first (R7V-009: Apple's
    industry, Electronic Computers, is Dell, Super Micro and four small makers; its sector has Microsoft and NVIDIA): in
    the US the S&P 500's sector for its members, in India its sector. Companies whose last price is more than a week
    older than the index's newest are left out (no price for a week says little about their size today)."""
    cos = companies(region)
    ind = _dedupe(industry)
    view = _sized_view(region)
    sized = view["sized"]
    if cap is None:
        cap = _num((view["own"].get(symbol) or {}).get("market_cap"))
    rows = _fresh_without(view, symbol)
    if rows is None:                     # its own close the only newest: the list worked out without it, as it always was
        rows = _fresh_rows([r for r in sized if r.get("symbol") != symbol])
        group = lambda key, val: [r for r in rows if str(r.get(key) or "").lower() == val]          # noqa: E731
    else:                                # speed175: the market's rows grouped once (_sized_view), this company left out
        group = lambda key, val: [r for r in view["ind" if key == "industry" else "sector"].get(val, []) if r.get("symbol") != symbol]  # noqa: E731
    tidy = proper_name if region == "US" else (lambda n: n)
    say = plain_industry if region == "US" else (lambda t: t)          # the SEC's industry titles, worded for a reader (DK-024)
    name = lambda r: str(tidy(r.get("name") or cos[r["symbol"]]["name"] or r["symbol"]))        # noqa: E731
    out: list[dict] = []
    same_ind = group("industry", ind[-1].lower()) if ind else []
    large = bool(cap and cap >= LARGE_CAP.get(region, float("inf")))
    if large:
        # a large company's industry is its own size's business, not every filer under the same code (R8V-012: Apple's
        # "Same industry" listed Omnicell, Zepp and Socket Mobile; Visa's, under "business services", Uber, Accenture
        # and DoorDash): an S&P 500 company keeps the S&P 500 members of its own sector, and companies outside the
        # S&P 500 of at least PEER_MIN_SHARE of its value; an Indian company keeps those of that size
        # ...and, when the industry is one of the broad catch-all codes (SIC 7389, "Services-Business Services, NEC", holds
        # Visa and also Alibaba, MercadoLibre, RELX, RB Global and Grab: R10V-007), only the S&P 500's members of its
        # sector count, never a company outside the index; and a company outside the S&P 500 must be of the same kind as
        # this one, a US filer beside a US filer, a foreign filer beside a foreign filer
        sp = _sp500_sectors() if region == "US" else {}
        mine = sp.get(symbol)
        broad = bool(ind) and bool(BROAD_INDUSTRY.search(ind[-1]))
        me = view["own"].get(symbol) or {}

        def peer(r):
            if mine and r["symbol"] in sp:
                return sp[r["symbol"]] == mine
            if mine and broad:
                return False
            if r.get("foreign") is not None and me.get("foreign") is not None and bool(r["foreign"]) != bool(me["foreign"]):
                return False
            return (_num(r.get("market_cap")) or 0) >= cap * PEER_MIN_SHARE
        same_ind = [r for r in same_ind if peer(r)]
    same_ind = same_ind[:PEERS]
    big = [r for r in same_ind if cap and (_num(r.get("market_cap")) or 0) >= cap / 10]
    coarse: list[dict] = []
    if large and len(big) < 3:
        # the wider sector's list leaves out the companies already listed under the industry, which is the closer list:
        # a company shows once (R10V-007: Dell was under both "Same sector" and "Same industry" on Apple's page)
        have = {r["symbol"] for r in same_ind}
        if region == "US" and symbol in _sp500_sectors():
            where = _sp500_sectors()[symbol]
            coarse = [r for r in rows if _sp500_sectors().get(r["symbol"]) == where and r["symbol"] not in have][:PEERS]
        elif region == "IN" and ind:
            where = ind[0]
            # conv101 (funnel 27 Nov: Reliance's "Same sector" listed Gulf Oil Lubricants, Veedol and Kotyark above IOC, BPCL and HPCL): the
            # wider sector is there for companies of the large company's own size, so it takes the same PEER_MIN_SHARE rule as its industry
            # peers; a sector whose rest is all small adds no list at all
            coarse = [r for r in group("sector", where.lower()) if r["symbol"] not in have
                      and (_num(r.get("market_cap")) or 0) >= cap * PEER_MIN_SHARE][:PEERS]
        if coarse:
            out.append({"title": "Same sector", "rows": [(r["symbol"], name(r)) for r in coarse],
                        "caption": f"The largest companies in the wider sector ({where}), by market value.", "_top": _num(coarse[0].get("market_cap")) or 0})
    if same_ind:
        out.append({"title": "Same industry", "rows": [(r["symbol"], name(r)) for r in same_ind],
                    "caption": f"The largest companies in the same industry ({say(ind[-1])}), by market value.", "_top": _num(same_ind[0].get("market_cap")) or 0})
        # conv101: the list whose largest company is the larger comes first (Apple: the sector's NVIDIA and Microsoft over Dell; a sector list of
        # smaller companies never stands above an industry list of larger ones)
        out.sort(key=lambda s: -s["_top"])
    for s in out:
        s.pop("_top", None)
    if len(same_ind) < 4 and len(ind) > 1 and not coarse:
        have = {r["symbol"] for r in same_ind}
        sector = [r for r in group("sector", ind[0].lower()) if r["symbol"] not in have]
        sector = sector[:PEERS - len(same_ind)]
        if sector:
            out.append({"title": "Same sector", "rows": [(r["symbol"], name(r)) for r in sector],
                        "caption": f"The largest companies in the wider sector ({ind[0]}), by market value."})
    if not out:
        listed: list[tuple[str, str]] = []
        for group, members in sector_members.BY_MARKET.get(region, {}).items():
            if symbol in members:
                listed += [(s, cos[s]["name"] or s) for s in members if s != symbol and s in cos and s not in dict(listed)]
        if listed:
            out.append({"title": "Same sector", "rows": listed[:PEERS],
                        "caption": "Companies StratLab lists in the same sector, in no particular order."})
    return out


def peers(region: str, symbol: str, industry: list[str]) -> tuple[list[tuple[str, str]], bool]:
    """(page symbol, full name) of related companies, as the page lists them, and whether the first list is ranked by
    market value (see peer_sections)."""
    sections = peer_sections(region, symbol, industry)
    rows = [x for s in sections for x in s["rows"]][:PEERS]
    return rows, bool(sections) and "by market value" in sections[0]["caption"]


def largest(region: str, n: int = 24) -> tuple[list[tuple[str, str]], bool]:
    """The market's largest companies with a stored page, by checked market value, and True; before the index has any,
    StratLab's own sector lists and False (the page then doesn't call them the largest).

    Each one's value is its own stored page's, the figure that page shows (R7V-001: Alphabet, $4.26T on its page, was
    missing from the list the index gave): the index's largest and StratLab's own lists of the biggest companies are the
    candidates, each read from its stored page."""
    cos = companies(region)
    rows = _sized(region)
    names = {r["symbol"]: str(r.get("name") or r["symbol"]) for r in rows}
    cands = list(dict.fromkeys([r["symbol"] for r in rows[:n * 2]]
                               + [s for p in universes.PRESETS.get(region, []) for s in p["symbols"] if s in cos]))
    keys = [f"stocks:page:{region}:{s}" for s in cands]
    try:
        db.prefetch_settings(keys)
    except Exception:                       # only a head start: each page is read on its own then
        pass
    twins = set(nse_twins()) if region == "IN" else set()
    index_cap = {r["symbol"]: _row_cap(region, r) for r in rows}
    sized = []
    for s, key in zip(cands, keys):
        stored = _setting(key)
        f = ((stored or {}).get("facts")) or {}
        # the page's own figure; an index row whose page isn't stored here any more keeps the figure it was built from
        cap = shown_cap(f) if stored is not None else index_cap.get(s)
        if s in twins or cap is None or cap > CAP_CEILING.get(region, float("inf")):
            continue
        sized.append((cap, s, names.get(s) or str(f.get("name") or (cos.get(s) or {}).get("name") or s)))
    out = [(s, name) for _, s, name in sorted(sized, key=lambda x: -x[0])[:n]]
    if out:
        return out, True
    return [(s, cos[s]["name"] or s) for s in sorted(_seeds(region)) if s in cos][:n], False


def search(region: str, q: str, n: int = 30) -> list[tuple[str, str]]:
    """Companies whose symbol or name matches what was typed, best first: the exact symbol, then those whose symbol or
    name starts with it, then those with a word of the name starting with it, then names that contain it; within each
    group the larger company (by checked market value) first, then the rest alphabetically (DK-025: "reli" listed
    RELAXO and RELIABLE before Reliance Industries). A company listed on both exchanges is one result. At most `n` (ask
    for one more to know whether the list was cut)."""
    q = re.sub(r"\s+", " ", (q or "").strip()).upper()[:40]
    if not q:
        return []
    cos = companies(region)
    rows = {r["symbol"]: r for r in _index_rows(region) if r.get("symbol")}
    names = {s: str(r.get("name") or "") for s, r in rows.items()}
    cap = {s: _row_cap(region, r) or 0.0 for s, r in rows.items()}
    name_of = lambda s: (names.get(s) or cos[s].get("name") or "").upper()          # noqa: E731
    hit = find(region, q)
    exact = [hit[0]] if hit else []
    first, word, inside = [], [], []
    for s in cos:
        if s in exact:
            continue
        nm = name_of(s)
        if s.startswith(q) or nm.startswith(q):
            first.append(s)
        elif any(w.startswith(q) for w in re.split(r"[^A-Z0-9&]+", nm) if w):
            word.append(s)
        elif q in nm:
            inside.append(s)
    largest_first = lambda s: (-cap.get(s, 0.0), s)          # noqa: E731
    ordered = exact + sorted(first, key=largest_first) + sorted(word, key=largest_first) + sorted(inside, key=largest_first)
    if not ordered:
        # Release 225: "relaince" found nothing here while the app's own search found Reliance first: the same matching (a slip of the keyboard, a
        # short name people use), over the companies whose name has a word with the same first letter, so it stays quick and keeps nothing
        from . import name_search
        near = [{"symbol": s, "name": name_of(s)} for s in cos if any(w.startswith(q[0]) for w in re.split(r"[^A-Z0-9&]+", f"{s} {name_of(s)}") if w)]
        got = name_search.NameIndex(near, aliases=name_search.ALIASES.get(region, {})).search(q, max(n, 30))
        best = min((t for t, _r in got), default=0)
        ordered = sorted((r["symbol"] for t, r in got if t == best), key=largest_first)
    return [(s, names.get(s) or cos[s]["name"] or s) for s in ordered[:n]]


# ---------- the page ----------
def ratio_text(v, digits: int = 2) -> str:
    """A ratio (debt to equity, times covered) the one way every page writes it (LIVE3-018: HAL's "0.0016" here, "0.00" in the app,
    "0.21" for others): `digits` decimals always, and one too small to show as anything but zero says so ("<0.01"), never more
    decimals and never a zero it isn't."""
    v = _num(v)
    if v is None:
        return "–"
    least = 10 ** -digits
    if v != 0 and abs(v) < least / 2:
        return f"<{least:.{digits}f}" if v > 0 else f"−<{least:.{digits}f}"
    return f"{v:,.{digits}f}".replace("-", "−", 1) if round(v, digits) != 0 else f"{0:.{digits}f}"


def _fmt(v, digits: int = 1, suffix: str = "") -> str:
    """A number with `digits` decimals. One that would round to zero shows two more decimals (a $40,000 loss in a
    $ million column is -0.04, not "-0"), and only a real zero is 0 (R6V-011)."""
    v = _num(v)
    if v is None:
        return "–"
    if v != 0 and round(v, digits) == 0:
        if round(v, digits + 2) == 0:
            v = 0.0                               # nothing to show even with more decimals: zero
        else:
            digits += 2
    if v == 0:
        v = 0.0                                   # never "-0"
    # LIVE2-017, for every figure this writes (tables, tiles, the chart's ticks and tips, the company cards): a negative takes
    # the true minus, as the price changes on the same page do, never a hyphen
    return f"{v:,.{digits}f}{suffix}".replace("-", "−", 1)


def small_digits(*values) -> int:
    """Decimals for a set of reported amounts shown together: none for amounts in the hundreds and up, two when the
    largest is under 100, so a small company's "2, 2, 2, 2, 3" revenue doesn't sit beside a profit of 0.43 (DK-024)."""
    vals = [abs(x) for x in (_num(v) for v in values) if x is not None]
    return 2 if vals and max(vals) < 100 else 0


def _amount(f: dict, v, digits: int = 0) -> str:
    """A reported figure as _fmt writes it, with Indian digit grouping on an Indian page (₹ crore: 2,67,021, as its
    market cap and the app write it, never 267,021: R10C-007)."""
    text = _fmt(v, digits)
    if (f.get("region") or ("US" if f.get("currency") == "USD" else "IN")) != "IN" or text == "–":
        return text
    sign, rest = (text[0], text[1:]) if text[0] in "-−" else ("", text)
    whole, dot, frac = rest.partition(".")
    return sign + _inr_group(float(whole.replace(",", ""))) + dot + frac


def _pct(v, whole: bool = False) -> str:
    """A percentage; with `whole`, figures the source gives in whole percent show none of the ".0" they don't have. One
    beyond ±NOT_MEANINGFUL is "n/m" (not meaningful): revenue near zero, not a margin (DK-024: Rivian's -7,314.5%)."""
    v = _num(v)
    if v is None:
        return "–"
    if abs(v) > NOT_MEANINGFUL:
        return "n/m"
    return f"{v:,.0f}%" if whole and v == round(v) else f"{v:,.1f}%"


def _money(f: dict, v) -> str:
    """A price as the market quotes it: $12.34, and four decimals below 10 cents ($0.0247, not $0.02: R7V-005)."""
    v = _num(v)
    if v is None:
        return "–"
    if f.get("currency") == "USD":
        return f"${v:,.4f}" if 0 < abs(v) < 0.10 else f"${v:,.2f}"
    from .email_kit import inr
    return inr(v, 2)                            # Indian grouping for rupees: Rs1,40,250.00


def _inr_group(v: float) -> str:
    """Indian digit grouping: 77034 -> 77,034; 1905432 -> 19,05,432."""
    s = f"{abs(v):.0f}"
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return ("-" if v < 0 else "") + (head + "," + tail if head else tail)


def usd_text(v: float) -> str:
    """An amount in $ million in the words people use: "$4.87T", "$85.8B", "$950M", "<$1M"."""
    if round(v / 1e3, 1) >= 1e3:                         # the unit is chosen after rounding
        return f"${v / 1e6:,.2f}T"
    if round(v) >= 1e3:                                  # $999.5M is "$1.0B", not "$1,000M" (RC4-009)
        return f"${v / 1e3:,.1f}B"
    # $0.5M rounds to "$0M" (TAOP, R6V-011): anything under a whole million is "<$1M"
    return f"${v:,.0f}M" if round(v) >= 1 else "<$1M"


def inr_text(v: float) -> str:
    """An amount in ₹ crore: "₹7.70 lakh crore", "₹20,345 crore", "<₹1 crore"."""
    if round(v) >= 1e5:
        return f"₹{v / 1e5:,.2f} lakh crore"
    return f"₹{_inr_group(v)} crore" if round(v) >= 1 else "<₹1 crore"


def cap_text(f: dict) -> str:
    """Market value in the words people use: "$4.87T", "$85.8B", "$950M", "<$1M"; "₹7.70 lakh crore", "₹20,345 crore".
    "–" when there is none or it failed its checks (cap_problem)."""
    v = shown_cap(f)
    if v is None:
        return "–"
    return usd_text(v) if f.get("currency") == "USD" else inr_text(v)         # stored in $ million, ₹ crore


def _date(iso: str | None) -> str:
    try:
        d = datetime.fromisoformat(str(iso)[:10])
        return f"{d.day} {d:%b %Y}"
    except (TypeError, ValueError):
        return ""


def behind(f: dict, now: datetime | None = None) -> bool:
    """Whether the page's price is from before its market's latest settled close: then it isn't "the last close", and
    the page says "Last price" with its date instead (R6V-002)."""
    at = str(f.get("price_at") or "")[:10]
    region = f.get("region")
    if not at or region not in REGIONS.values():
        return False
    try:
        return at < last_close(region, now)[0].isoformat()
    except Exception:                     # no calendar: nothing to say against the date shown
        return False


def is_close(f: dict) -> bool:
    """Whether the page's price is a session's close: not a last trade read from a quote (price_basis "last")."""
    return f.get("price_basis") != "last"


def close_day(f: dict | None) -> str | None:
    """The day of the close the page's price is, and None for a last trade (`is_close`): what the screens' index, a theme and every document may
    call "the close of" (ov r43: a share with no daily candles is priced at the source's last trade and dated today, so while the market was open
    one such company made a theme say "prices to the 28 Oct close" before that day had closed)."""
    return (str((f or {}).get("price_at") or "")[:10] or None) if is_close(f or {}) else None


# what a document says of a company priced so, beside no closing day (no period in it: each printed number there names its figure)
LAST_TRADE = "Its share price is the last trade its source gives, not a day's close, so no closing day is named for it."


def price_label(f: dict, now: datetime | None = None) -> str:
    """The price's name on the page, always with the session it is from (R7V-004): "Last close, 7 Oct 2026", or
    "Last price, 5 Oct 2026" for a price older than the market's latest close or one that isn't a close (never called a
    close then)."""
    when = _date(f.get("price_at"))
    if not when:
        return "Last price"
    return ("Last price, " if behind(f, now) or not is_close(f) else "Last close, ") + when


def as_of_text(f: dict, now: datetime | None = None) -> str:
    """The page's one "as of": the close the price is from ("7 Oct 2026 close"), the date of a price older than the
    market's last close ("5 Oct 2026 (last price this page has)"), or, with no price at all, when it was built."""
    if f.get("price_at"):
        if behind(f, now):
            return _date(f["price_at"]) + " (the last price this page has; the market has closed since)"
        return _date(f["price_at"]) + (" close" if is_close(f) else " (last price)")
    return _date(f.get("built_at"))


DESCRIPTION_MAX = 160            # a search result shows about this much of a page's description (R10V-005)


def description(f: dict) -> str:
    """The search result's snippet: what the page holds, in facts, in at most DESCRIPTION_MAX characters. The longest
    closing sentence that fits is used; the price range is dropped before the name is cut."""
    head = f"{f['name']} ({f['symbol']})"
    price = ""
    if _num(f.get("price")) is not None:
        word = "last price" if behind(f) or not is_close(f) else "last close"
        price = f"{word} {_money(f, f['price'])}" + (f" on {_date(f['price_at'])}" if f.get("price_at") else "")
    rng = ((f"range since listing {_money(f, f['low52'])} to {_money(f, f['high52'])}" if f.get("range_since")
            else f"1-year range {_money(f, f['low52'])} to {_money(f, f['high52'])}")
           if _num(f.get("low52")) is not None and _num(f.get("high52")) is not None else "")
    tails = (["Price, 1-year range and recent filings, from reported data.", "Price and recent filings."] if f.get("no_numbers")
             else ["Revenue and profit trend, margins, debt, recent filings and the price trend, from reported data.",
                   "Revenue, profit, margins, debt and filings, from reported data.", "Results and filings, from reported data."])
    for bits in ([head, price, rng], [head, price], [head]):
        lead = ", ".join(b for b in bits if b)
        for tail in tails:
            if len(lead) + 2 + len(tail) <= DESCRIPTION_MAX:
                return f"{lead}. {tail}"
    out = f"{head}. {tails[-1]}"
    return out if len(out) <= DESCRIPTION_MAX else out[:DESCRIPTION_MAX - 1].rstrip() + "…"


# the site's own look (frontend/src/styles.css): paper and ink, one blue, Fraunces headings and IBM Plex text. The fonts
# are the site's own files (the frontend build copies them to /fonts), so a slow or missing font only falls back
STYLE = """
@font-face{font-family:"Fraunces";font-style:normal;font-weight:400;font-display:fallback;src:url(/fonts/fraunces-latin-400-normal.woff2) format("woff2")}
@font-face{font-family:"Fraunces";font-style:normal;font-weight:600;font-display:fallback;src:url(/fonts/fraunces-latin-600-normal.woff2) format("woff2")}
@font-face{font-family:"IBM Plex Sans";font-style:normal;font-weight:400;font-display:optional;src:url(/fonts/ibm-plex-sans-latin-400-normal.woff2) format("woff2")}
@font-face{font-family:"IBM Plex Sans";font-style:normal;font-weight:500;font-display:optional;src:url(/fonts/ibm-plex-sans-latin-500-normal.woff2) format("woff2")}
@font-face{font-family:"IBM Plex Sans";font-style:normal;font-weight:600;font-display:optional;src:url(/fonts/ibm-plex-sans-latin-600-normal.woff2) format("woff2")}
@font-face{font-family:"Montserrat";font-style:normal;font-weight:300;font-display:optional;src:url(/fonts/montserrat-latin-300-normal.woff2) format("woff2")}
@font-face{font-family:"Montserrat";font-style:normal;font-weight:800;font-display:optional;src:url(/fonts/montserrat-latin-800-normal.woff2) format("woff2")}
:root{--paper:#F5F1E8;--card:#FFFDF8;--ink:#1D1B17;--ink-2:#2E2B25;--muted:#5C574D;--line:#E2DAC8;--line-2:#D8CFBA;--chip:#ECE6D8;
--blue:#1F4FB5;--blue-ink:#163A87;--on-ink:#F5F1E8;--orange:#B4500F;--orange-ink:#8A3A0A;--orange-soft:#F8E7D9;--up:#0F7452;--down:#B23B3B;color-scheme:light;
--w-read:800px;--w-wide:1144px;--serif:"Fraunces",Georgia,serif;--sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace}
@media (prefers-color-scheme:dark){:root{--paper:#141311;--card:#1F1D1A;--ink:#EFE9DC;--ink-2:#D8D1C2;--muted:#B3AC9C;--line:#34312A;
--line-2:#413D34;--chip:#2A2823;--blue:#7EA0F0;--blue-ink:#A9C0F6;--on-ink:#141311;--orange:#E88A4C;--orange-ink:#F2A877;--orange-soft:#3A2416;--up:#3CC48F;--down:#EE7B70;color-scheme:dark}}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--paper);color:var(--ink);font:15px/1.55 var(--sans);-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;display:flex;flex-direction:column;min-height:100vh}
a{color:var(--blue)}a:hover{color:var(--blue-ink)}b,strong{font-weight:600}
/* site115 (LIVE20B-007): the app's tokens: the H1 is its 600 face (the one the page loads, so no synthetic bold), and a link in running text is its .link style (bold blue, underlined on hover) */
a.link,main p a:not([class]),main li a:not([class]),.note a:not([class]){font-weight:600;text-decoration:none}a.link:hover,main p a:not([class]):hover,main li a:not([class]):hover,.note a:not([class]):hover{text-decoration:underline}:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
main:focus,[data-ads]:focus{outline:none}
.skip{position:absolute;left:-9999px;padding:12px 16px}.skip:focus{left:16px;top:8px;z-index:2;background:var(--card);border-radius:10px}
.nav{display:flex;align-items:center;padding:18px max(clamp(16px,4vw,48px),calc((100% - var(--w-wide))/2 + clamp(16px,4vw,32px)));border-bottom:1px solid var(--line)}
.brand{display:inline-flex;align-items:center;gap:8px;text-decoration:none;color:var(--ink);min-height:44px;font-size:16.8px}
.brand svg{height:40px;width:auto}.word{font-family:"Montserrat",var(--sans);font-weight:300;letter-spacing:-.035em}.word b{font-weight:800;letter-spacing:-.045em}
.nav nav{display:flex;gap:22px;margin-left:auto;margin-right:16px}.nav nav a{display:inline-flex;align-items:center;min-height:36px;color:var(--ink-2);text-decoration:none;font-weight:500;font-size:14.5px}
.nav nav a:hover{color:var(--ink)}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:10px 18px;border-radius:10px;border:1px solid var(--ink);
background:var(--ink);color:var(--on-ink);text-decoration:none;font-weight:600;font-size:15px}.btn:hover{color:var(--on-ink);filter:brightness(1.12)}
.btn.ghost{background:transparent;color:var(--ink)}.btn.ghost:hover{background:var(--card);color:var(--ink);filter:none}
.btn.sm{min-height:36px;padding:0 12px;font-size:14px}
main{flex:1 0 auto;width:100%;max-width:var(--w-wide);margin:0 auto;padding:36px clamp(16px,4vw,32px) 64px}
h1{font-family:var(--serif);font-weight:600;font-size:clamp(32px,4vw,46px);line-height:1.1;letter-spacing:-.02em;margin:4px 0 8px;text-wrap:balance}
h2{font-family:var(--serif);font-weight:600;font-size:22px;line-height:1.25;letter-spacing:-.01em;margin:40px 0 12px;text-wrap:balance}h3{font-size:16px;font-weight:600;margin:14px 0 4px}
main>p{max-width:72ch}.faq p{margin:0 0 6px;color:var(--ink-2)}.muted{color:var(--muted)}.small{font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:12px 0}
.sub{margin:0 0 14px;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}h1>.muted{font-family:var(--sans);font-size:.5em;font-weight:400;white-space:nowrap}
@media (max-width:600px){h1>.muted{white-space:normal}}   /* ux132 (LIVE23A-012): a long sub-title ("listed companies in the US") wraps onto the next line on a phone instead of pushing the page 16px wider than the screen */
.px{margin:0 0 6px}.px p{margin:0}.px-line{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 14px}.px-line b{font-size:clamp(34px,5vw,44px);line-height:1.1;font-weight:600;letter-spacing:-.01em}
.px-chg{font-size:18px;font-weight:600}.px-chg[data-dir=up]{color:var(--up)}.px-chg[data-dir=down]{color:var(--down)}.px-chg[hidden]{display:none}
/* the key figures: even tiles, four across (three when that leaves fewer empty places, two on a phone); a tile is its label, its value and a small line for its unit or period, and the values of a row
   share one baseline whatever their labels' length (PUB-2: labels wrapping to one, two and three lines left the values at different heights) */
.figs{padding:18px 20px 6px}.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 24px}.tiles.c3{grid-template-columns:repeat(3,minmax(0,1fr))}.tiles.c2{grid-template-columns:repeat(2,minmax(0,1fr))}
.stat{min-width:0;margin:0 0 14px;padding-top:10px;border-top:1px solid var(--line)}.stat span{display:block;font-size:13.5px;line-height:1.35;color:var(--muted)}
.stat b{display:block;font-size:22px;line-height:1.25;font-weight:600;white-space:nowrap}.stat.long b{font-size:18px;line-height:1.5}.stat.fill2{grid-column:span 2}.stat.fill3{grid-column:span 3}.stat small{display:block;font-size:12.5px;line-height:1.35;color:var(--muted)}
@supports (grid-template-rows:subgrid){.stat{display:grid;grid-row:span 3;grid-template-rows:subgrid;gap:0 0;align-content:start}.stat span{align-self:end}}
.range{padding-bottom:14px;margin-bottom:4px}.range-name{margin:0 0 2px;font-size:13.5px;color:var(--muted)}.rbar{display:block;overflow:visible;padding:0 6px;box-sizing:border-box;font-family:var(--sans);max-width:100%}
.rb-track{stroke:var(--line-2);stroke-width:6;stroke-linecap:round}.rb-dot{fill:var(--blue);stroke:var(--card);stroke-width:2}.rb-now{fill:var(--ink-2);font-size:13px;font-weight:600}
.range-ends{display:flex;justify-content:space-between;gap:12px;margin:0;font-size:15px}.range-ends small{font-size:12.5px;color:var(--muted)}.range-ends b{font-weight:600}
.note{border-left:3px solid var(--line-2);padding:4px 0 4px 12px;margin:10px 0;font-size:14px;color:var(--ink-2);max-width:72ch}
.note.warn{border-color:var(--orange-ink);background:var(--orange-soft);padding:8px 12px;border-radius:0 10px 10px 0}
details.how summary{cursor:pointer;min-height:44px;display:flex;align-items:center;gap:10px;font-weight:600;list-style:none}details.how li{margin:6px 0}
details.how summary::-webkit-details-marker{display:none}
details.how summary::before{content:"";flex:none;width:9px;height:9px;border-right:2px solid var(--blue);border-bottom:2px solid var(--blue);transform:rotate(-45deg);transition:transform .15s}
details.how[open] summary::before{transform:rotate(45deg)}
details.how summary::after{content:"Show";margin-left:auto;color:var(--blue);font-weight:400;font-size:14px}
details.how[open] summary::after{content:"Hide"}
details.how summary:hover{color:var(--blue-ink)}details.how summary:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:8px}
.tbl{overflow-x:auto;direction:rtl;scroll-snap-type:x proximity;scroll-padding-left:124px}.tbl table{direction:ltr}
.tbl th:not(:first-child),.tbl td:not(:first-child){scroll-snap-align:end}
/* Release 225: a long row label wraps on a phone, so the pinned column never covers the figures (it took 302 of 324px beside the quarters) */
@media (max-width:640px){.tbl th:first-child,.tbl td:first-child{white-space:normal;max-width:42vw;overflow-wrap:break-word}}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:right;padding:9px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-weight:600;color:var(--ink-2)}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--card);box-sizing:border-box;min-width:124px}
.scroll-cue{display:none;font-size:13px;color:var(--muted);margin:0 0 6px}
/* on a phone the years are cut to whole columns beside the label column: three at a time where the card is wide enough for them, else two,
   whatever the phone's width, so no year is cut by the edge or by the label column laid over it (VR4-009: "24", "35" and "88" showed
   where "Mar 2024" slid under the labels) */
@media (max-width:640px){.tbl.fin{container-type:inline-size;scroll-padding-left:110px}.fin table{font-size:13px}.fin th,.fin td{padding:9px 4px}
.fin th:first-child,.fin td:first-child{min-width:110px;width:110px}
.fin th:not(:first-child),.fin td:not(:first-child){min-width:calc((100cqw - 110px) / 2);width:calc((100cqw - 110px) / 2)}
@container (min-width:340px){.fin th:not(:first-child),.fin td:not(:first-child){min-width:calc((100cqw - 110px) / 3);width:calc((100cqw - 110px) / 3)}}
/* the quarters table (ux128) is laid out like the yearly one, but carries its own class so "the revenue table" (.tbl.fin) is the yearly one alone */
.tbl.qtr{container-type:inline-size;scroll-padding-left:110px}.qtr table{font-size:13px}.qtr th,.qtr td{padding:9px 4px}
.qtr th:first-child,.qtr td:first-child{min-width:110px;width:110px}
.qtr th:not(:first-child),.qtr td:not(:first-child){min-width:calc((100cqw - 110px) / 2);width:calc((100cqw - 110px) / 2)}
@container (min-width:340px){.qtr th:not(:first-child),.qtr td:not(:first-child){min-width:calc((100cqw - 110px) / 3);width:calc((100cqw - 110px) / 3)}}}
.nav details.menu{display:none;position:relative;margin-left:auto;margin-right:12px}
.nav details.menu summary{display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border:1px solid var(--line-2);border-radius:10px;font-weight:600;color:var(--ink);cursor:pointer;list-style:none}
.nav details.menu summary::-webkit-details-marker{display:none}
.nav details.menu nav{display:flex;flex-direction:column;gap:0;margin:0;position:absolute;right:0;top:calc(100% + 8px);z-index:30;min-width:190px;padding:6px;background:var(--card);border:1px solid var(--line-2);border-radius:12px;box-shadow:0 12px 32px rgba(29,27,23,.14)}
.nav details.menu nav a{display:flex;align-items:center;min-height:44px;padding:0 12px;border-radius:8px;color:var(--ink)}.nav details.menu nav a:hover{background:var(--chip)}
@media (max-width:1000px){.nav>nav{display:none}.nav details.menu{display:block}}
@media (max-width:640px){.nav{justify-content:space-between}.nav .btn.sm{min-height:44px}.scroll-cue{display:block}}

.card>h2:first-child{margin-top:0}.surv{margin:2px 0}.surv summary{cursor:pointer;min-height:44px;display:flex;align-items:center;flex-wrap:wrap;gap:2px 10px}.surv p{margin:0 0 8px}
.badge{display:inline-block;border:1px solid var(--orange-ink);color:var(--orange-ink);background:var(--orange-soft);border-radius:999px;padding:2px 10px;font-size:13px;font-weight:600}
/* LIVE9A-011: a public theme layer's companies as a table: names and tickers left, figures right, the name wrapping, sideways scroll on a phone */
.cotbl{overflow-x:auto}.cotbl th.l,.cotbl td.l{text-align:left}.cotbl td:first-child{white-space:normal;min-width:150px;position:static}
.cotbl td[data-label="How checked"]{white-space:normal;min-width:8em}.cotbl td[data-label=Revenue]{white-space:normal}.cotbl td[data-label=Revenue]>span>span{white-space:nowrap}
.cotbl th:first-child{position:static}
@media (max-width:640px){.cotbl[data-stack]{overflow:visible}.cotbl[data-stack] table,.cotbl[data-stack] tbody{display:block;min-width:0;width:100%}.cotbl[data-stack] thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}.cotbl[data-stack] tr{display:block;padding:10px 0;border-bottom:1px solid var(--line)}.cotbl[data-stack] td{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:2px 0;border:0;white-space:normal;text-align:right}.cotbl[data-stack] td:first-child{display:block;min-width:0;font-weight:600;padding:0 0 4px;text-align:left}.cotbl[data-stack] td[data-label]::before{content:attr(data-label);flex:none;color:var(--muted);font-size:13px;font-weight:400;text-align:left}.cotbl[data-stack] td:empty{display:none}.cotbl[data-stack] tr{padding:6px 0}.cotbl[data-stack] td:first-child a{display:inline-block;min-height:32px;line-height:32px}}
ul.plain{list-style:none;padding:0;margin:0}ul.plain li{padding:10px 0;border-bottom:1px solid var(--line)}ul.plain li:last-child{border-bottom:0}
.ctas{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
ul.dir{list-style:none;padding:0;margin:16px 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,290px),1fr));gap:8px}
ul.dir li{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 14px;background:var(--card);border:1px solid var(--line);border-radius:12px}
ul.dir li:has(a+.muted){flex-wrap:wrap;row-gap:0}
ul.dir li:hover{border-color:var(--line-2)}ul.dir a{display:flex;align-items:center;flex:1;min-width:0;min-height:48px;line-height:1.3;color:var(--ink);text-decoration:none}
ul.dir a:hover{color:var(--blue)}ul.dir .muted{flex:none;font-size:13px}ul.dir li:has([data-more]) a{min-height:44px}ul.dir [data-more]{flex:1 0 100%;padding:0 0 11px;margin-top:-4px}nav.links{margin:12px 0 6px}
ul.dir[data-cards] li{padding:0;align-items:stretch}ul.dir[data-cards] a{flex-direction:column;align-items:flex-start;justify-content:center;gap:2px;padding:10px 14px;min-height:64px;overflow-wrap:anywhere}ul.dir[data-cards] .nm{font-weight:600}ul.dir[data-cards] .muted{color:var(--muted)}
.tbl.peers{background:var(--card)}.tbl+.links{margin-top:12px}.links{display:flex;flex-wrap:wrap;gap:8px}.links a{display:inline-flex;align-items:center;min-height:40px;padding:4px 14px;border:1px solid var(--line);border-radius:999px;text-decoration:none;background:var(--card);color:var(--ink-2)}
.links a:hover{border-color:var(--line-2);color:var(--ink)}nav.links[data-az] a{min-width:44px;min-height:44px;justify-content:center;padding:4px 10px}
/* VR6-022: A to Z in two rows of thirteen on a wide screen, not nineteen and an orphan row of seven (44 px taps, A11Y-2) */
@media (min-width:641px){nav.links[data-az]{display:grid;grid-template-columns:repeat(var(--azd,13),44px)}nav.links[data-az] a{white-space:nowrap;padding:4px 6px}}
/* LIVE2-019: with the "0–9" pill the 27 boxes are two rows of 14 and 13 (data-cd), not 13, 13 and one alone; its label stays on one line */
nav.links[data-cd="14"]{--azd:14}nav.links[data-cd="15"]{--azd:15}nav.links[data-cd="16"]{--azd:16}
/* VR7-003: on a phone the same letters fill the row (a 44 px box each, the row as wide as the screen) in as many columns as leave the last row nearly
   full (data-c7 for a screen 400px and wider, data-c6 for a narrower one: inside its card seven columns of 44 px need 394px), not a last row of one or two letters */
nav.links[data-c7="1"]{--az7:1}nav.links[data-c7="2"]{--az7:2}nav.links[data-c7="3"]{--az7:3}nav.links[data-c7="4"]{--az7:4}nav.links[data-c7="5"]{--az7:5}nav.links[data-c7="6"]{--az7:6}nav.links[data-c7="7"]{--az7:7}
nav.links[data-c6="1"]{--az6:1}nav.links[data-c6="2"]{--az6:2}nav.links[data-c6="3"]{--az6:3}nav.links[data-c6="4"]{--az6:4}nav.links[data-c6="5"]{--az6:5}nav.links[data-c6="6"]{--az6:6}
@media (max-width:640px){nav.links[data-az]{display:grid;grid-template-columns:repeat(var(--az7,7),minmax(0,1fr));column-gap:4px}nav.links[data-az] a{min-width:0;padding:4px 0}}
@media (max-width:399px){nav.links[data-az]{grid-template-columns:repeat(var(--az6,6),minmax(0,1fr))}}
.links a[aria-current=page]{background:var(--ink);border-color:var(--ink);color:var(--on-ink)}
[data-crumbs]{margin:0 0 6px}[data-crumbs] a{color:var(--muted);display:inline-block;padding:4px 0}h1+.muted{font-size:16px;max-width:64ch;margin:0 0 14px}
form.find{display:flex;gap:8px;flex-wrap:nowrap;margin:16px 0}form.find select,form.find button{flex:none}form.find input,form.find select{min-height:44px;border:1px solid var(--line-2);border-radius:10px;padding:0 12px;background:var(--card);color:var(--ink);font:inherit}
form.find input{flex:1;min-width:0}form.find button{cursor:pointer;font:inherit}
footer.site{border-top:1px solid var(--line);margin-top:24px}footer.site .in{max-width:var(--w-wide);margin:0 auto;padding:24px clamp(16px,4vw,32px) 40px;font-size:13.5px;color:var(--muted)}
footer.site p{max-width:72ch;margin:0 0 8px}footer.site nav{display:flex;flex-wrap:wrap;gap:4px 18px}footer.site nav a{color:var(--muted);display:inline-block;padding:8px 0}footer.site nav a:hover{color:var(--ink)}
/* VR6-027: the line under the name wraps on a phone. VR6-003: no forced full row for a long tile: the merge of PUB-2 kept the older rule here
   (.grid, .stat.long{grid-column:1/-1}), so a market cap took a row of its own beside tiles that are two to a row, and the last-child rule below
   then stranded the tile before it; the long tile is half a row at 17px, as PUB-2 drew it */
@media (max-width:640px){.sub{white-space:normal;overflow:visible}}
@media (max-width:640px){ul.dir[data-short]{grid-template-columns:repeat(2,minmax(0,1fr))}ul.dir[data-short] li{padding:0 12px}}
/* VR5-008: the two buttons of "Go further" were 246px and 206px wide, left-aligned: one width on a phone */
@media (max-width:640px){.ctas{flex-direction:column}.ctas .btn{justify-content:center;text-align:center}}
@media (max-width:640px){.tiles,.tiles.c3,.tiles.c4{grid-template-columns:repeat(2,minmax(0,1fr));gap:0 16px}.tiles>.stat:last-child:nth-child(odd){grid-column:1/-1}.stat.fill2,.stat.fill3{grid-column:auto}.stat.long b{font-size:17px}.stat b{font-size:20px}.figs{padding:16px 16px 4px}.card{padding:16px}h2{margin-top:32px}}
@media (max-width:640px){footer.site nav a{padding:12px 0;min-height:44px;min-width:44px}.links a{min-height:44px}ul.dir a{min-height:48px}a[href^="mailto:"]{display:inline-block;padding:12px 0;min-height:44px}}
.sr-only{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
.chart-top{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:10px 16px;margin-bottom:6px;min-height:52px}
.chg{margin:0}.chg b{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}.chg b[data-dir=up]{color:var(--up)}.chg b[data-dir=down]{color:var(--down)}.chg .small{display:block;max-width:46ch}
.seg{display:inline-flex;gap:2px;padding:3px;border-radius:12px;background:var(--chip)}.seg[hidden],.seg button[hidden]{display:none}
.seg button{font:inherit;font-weight:600;font-size:14px;min-width:48px;min-height:40px;padding:0 10px;border:0;border-radius:9px;background:transparent;color:var(--ink-2);cursor:pointer}
.seg button:hover:not(:disabled){color:var(--ink)}.seg button[aria-pressed=true]{background:var(--card);color:var(--ink);box-shadow:0 0 0 1px var(--line-2)}
.seg button:disabled{opacity:.4;cursor:default}.seg button:focus-visible{outline:2px solid var(--blue);outline-offset:1px}
.plot{position:relative;height:280px}[data-empty] .plot{height:96px}.plot svg{display:block;overflow:visible;max-width:100%;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;font-family:var(--sans);font-variant-numeric:tabular-nums}
.plot svg:focus{outline:none}.plot svg:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:6px}
.plot-note{position:absolute;inset:0;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;text-align:center;margin:0;padding:0 16px}.plot-note[hidden]{display:none}
.tip{position:absolute;z-index:3;pointer-events:none;display:flex;flex-direction:column;gap:2px;min-width:128px;background:var(--card);border:1px solid var(--line-2);border-radius:8px;padding:7px 10px;font-size:14px;box-shadow:0 8px 24px rgba(29,27,23,.14)}
.tip[hidden]{display:none}.tip span{color:var(--muted);font-size:12.5px;white-space:nowrap}.tip b{font-weight:600}
.chart [data-summary]{margin:10px 0 0;max-width:72ch}.chart .how{margin-top:4px}.tbl2{overflow-x:auto}.tbl2 td:last-child,.tbl2 th:last-child{text-align:right}
@media (max-width:640px){.plot{height:210px}.seg button{min-height:44px;min-width:52px}.chg b{font-size:20px}.chart-top{min-height:112px}[data-empty] .chart-top{min-height:0}}   /* LIVE2-031: the change line and the range buttons take two rows once the prices arrive: their place is kept from the first paint (130px shift) */
.by{margin:0 0 6px}.by-key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;color:var(--ink-2);margin-bottom:26px}
.by-key .sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px}.sw.rev,.by-bar.rev{background:var(--blue)}.sw.pro,.by-bar.pro{background:var(--orange)}
.by-plot{position:relative;height:180px;margin:0 0 30px 56px}.by-line{position:absolute;left:0;right:0;height:0;border-top:1px solid var(--line)}
.by-tick{position:absolute;right:calc(100% + 8px);transform:translateY(50%);font-size:12px;line-height:1;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}
.by-cols{position:absolute;inset:0;display:flex}.by-col{position:relative;flex:1;min-width:0;border-radius:6px;outline-offset:-2px}.by-col:focus-visible{outline:2px solid var(--blue)}
.by-bar{position:absolute;width:min(20px,40%);border-radius:4px 4px 0 0;transition:opacity .12s}.by-bar.neg{border-radius:0 0 4px 4px}
.by-bar.rev{left:calc(50% - min(21px,41%))}.by-bar.pro{left:calc(50% + 1px)}
.by-cols:hover .by-col:not(:hover) .by-bar{opacity:.45}
.by-x{position:absolute;top:calc(100% + 8px);left:0;right:0;text-align:center;font-size:12px;color:var(--muted);white-space:nowrap}
.by-tip{display:none;position:absolute;z-index:3;left:50%;bottom:100%;transform:translateX(-50%);flex-direction:column;gap:2px;min-width:150px;margin-bottom:4px;background:var(--card);border:1px solid var(--line-2);border-radius:8px;padding:7px 10px;font-size:13px;box-shadow:0 8px 24px rgba(29,27,23,.14);pointer-events:none;white-space:nowrap}
.by-col:first-child .by-tip{left:0;transform:none}.by-col:last-child .by-tip{left:auto;right:0;transform:none}
.by-col:hover .by-tip,.by-col:focus .by-tip{display:flex}.by-tip .k{color:var(--muted);font-size:12px;margin-top:2px}
@media (max-width:640px){.by-plot{margin-left:50px;height:160px}}
/* a company's page (approved picture 110): its name and the ways on, then a card each for the price, the figures, the years and quarters, and the same industry; then the boxes that open */
.co{margin:0}.co-head{margin-bottom:4px}.co-head h1{margin:0 0 4px}.co-head p{margin:0 0 4px}
.co-go{display:flex;flex-wrap:wrap;align-items:center;gap:10px 20px;margin-top:14px}.co-go .ctas{margin:0}.co-head .co-go p{flex:1 1 300px;margin:0;font-size:13.5px}
.co-price{display:grid;grid-template-columns:minmax(0,1fr)}.co-price>h2{order:-1}.co-price>.px{margin:0 0 4px}.co-price .chart{margin:0}.co-price .range{margin:14px 0 0;padding:14px 0 0;border-top:1px solid var(--line)}
.co>h2{margin:24px 0 0;font:600 17px/1.4 var(--sans)}.co>.card.figs{padding:0;border:0;background:none;margin:10px 0 16px}.co .co-report{margin:0 0 14px}
.co .tiles{display:grid;grid-template-columns:repeat(60,minmax(0,1fr));gap:12px}.co .s15{grid-column:span 15}.co .s20{grid-column:span 20}.co .s30{grid-column:span 30}.co .s60{grid-column:1/-1}.co .stat{display:grid;grid-template-columns:auto minmax(0,1fr);grid-template-rows:auto auto auto;grid-row:auto;align-content:center;gap:0 12px;margin:0;padding:12px 14px;border:1px solid var(--tile-line);border-radius:12px;background:var(--tile)}
.co .stat .kb-ic{grid-row:1/4;grid-column:1;align-self:center;display:inline-grid}.co .stat>:not(.kb-ic){grid-column:2}.co .stat>span:not(.kb-ic){align-self:auto}.co .stat b{font-size:18px;line-height:1.4;white-space:normal}.co .stat small{font-size:13px}
.co-pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:16px}.co-pair>section{margin:0}.co-pair{margin:16px 0}.co .by-plot{margin-left:66px}
.qb{list-style:none;margin:0;padding:0;display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:8px}.qb li{display:flex;flex-direction:column;align-items:center;gap:6px;font-size:12px;white-space:nowrap}
.qb-t{display:flex;align-items:flex-end;justify-content:center;width:100%;height:180px}.qb-t i{width:min(40px,80%);height:var(--v);background:var(--dash);border-radius:6px 6px 0 0}.qb .now i{background:var(--blue)}
.qb-v{font-weight:600}.qb-x{color:var(--muted)}.qb-say{margin:0 0 12px}
/* the same industry: each company's market value as a bar, its figures beside it, all on one middle line */
.peers table{table-layout:auto}.peers td{height:46px;vertical-align:middle}.peers td.pb{width:42%;padding:0 18px}.peers .self td:first-child{color:var(--ink)}.peers a{font-weight:600;text-decoration:none}.peers a:hover{text-decoration:underline}
.kb-track{position:relative;display:block;height:10px;border-radius:5px;background:var(--chip);overflow:hidden}.kb-track u{position:absolute;inset:0 auto 0 0;min-width:3px;width:var(--v);border-radius:5px;background:var(--muted)}.self .kb-track u{background:var(--blue)}
.co-peers .links{margin:14px 0 0}
/* what stands behind the figures: boxes that open, four to a row */
.bhs-top{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;margin:8px 0}.bhs-top h2{margin:0}.bhs-all{border:1px solid var(--press);border-radius:10px;background:none;color:var(--ink);font:600 14px/1 var(--sans);min-height:44px;padding:0 16px;cursor:pointer}.bhs-all[hidden]{display:none}.bhs-all:hover{background:var(--card)}
.bh-file{float:right;width:44px;height:44px;margin:-8px -8px 0 8px;display:flex;align-items:center;justify-content:center;color:var(--ink-2);border-radius:8px}.bh-file[hidden]{display:none}.bh-file:hover{color:var(--blue)}
@media (max-width:900px){.co .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.co .stat{grid-column:auto}.co .stat:last-child:nth-child(odd){grid-column:1/-1}}
@media (max-width:640px){.co .stat{padding:11px 12px;gap:0 10px}.co .stat .kb-ic{--z:32px!important;grid-row:1}.co .stat>:is(b,small):not(.kb-ic){grid-column:1/-1}.co .stat>span:not(.kb-ic){align-self:center}.co .stat b{font-size:clamp(12px,3.8vw,16px);margin-top:4px}.co .stat.long b{font-size:clamp(12px,3.5vw,16px);margin-top:4px;white-space:nowrap}.co .tiles{gap:10px}.co-go .ctas{width:100%}.co-go .btn{width:100%}
.peers td.pb,.peers th.pb{display:none}
.qb{grid-auto-flow:row;gap:6px}.qb li{display:grid;grid-template-columns:52px minmax(0,1fr) 60px;gap:10px;font-size:13px}.qb-x{order:0}.qb-t{order:1;height:16px;justify-content:flex-start}.qb-t i{width:var(--v);height:100%;border-radius:0 4px 4px 0}.qb-v{order:2;text-align:right}}
/* every tile of a row keeps its name, its figure and its line on the same three lines, whichever has the longer words */
@supports (grid-template-rows:subgrid){.co .tiles{row-gap:0;margin-bottom:-12px}.co .stat{grid-row:span 3;grid-template-rows:subgrid;align-content:start;margin-bottom:12px}}
""" + page_blocks.STYLE + """
@media (max-width:640px){input,select,textarea,form.find input,form.find select{font-size:16px}}
"""

# the StratLab mark (frontend/src/lib/brand.ts), drawn inline so the header needs no extra request
LOGO = ('<svg viewBox="254 174 156 382" aria-hidden="true" focusable="false"><defs><linearGradient id="lg" gradientUnits="userSpaceOnUse" '
        'x1="392" y1="228" x2="300" y2="365"><stop offset="0" stop-color="#16CC8F"/><stop offset=".55" stop-color="#0C8A5C"/>'
        '<stop offset="1" stop-color="#063B28"/></linearGradient><linearGradient id="lr" gradientUnits="userSpaceOnUse" x1="285" '
        'y1="525" x2="345" y2="395"><stop offset="0" stop-color="#FF585E"/><stop offset=".5" stop-color="#E6333C"/><stop offset="1" '
        'stop-color="#930C17"/></linearGradient></defs><path fill="#FFFFFF" d="M266,308C268,322 300,338 330,352C370,372 400,392 404,418'
        'C408,432 394,448 390,460C390,440 360,416 320,396C285,378 262,362 257,343C254,330 258,316 266,308Z"/><rect x="381" y="177" '
        'width="10" height="56" rx="1.5" fill="#12C48A"/><path fill="url(#lg)" d="M345,252C310,268 266,290 266,308C268,322 300,338 330,352'
        'C370,372 400,392 404,418V234Q404,230 400,230H361Q357,230 357,234V348L345,342Z"/><rect x="277" y="455" width="11" height="98" '
        'rx="1.5" fill="#FF444B"/><path fill="url(#lr)" d="M257,343C262,362 285,378 320,396C362,416 391,436 390,460C390,480 350,510 316,530'
        'V405L306,399V453Q306,457 302,457H261Q257,457 257,453Z"/></svg>')


DESC_MAX = 158          # what a search result shows of a description; longer is cut mid-sentence by the engine (LIVE2-010)


def clamp_desc(desc: str, n: int = DESC_MAX) -> str:
    """A description of at most `n` characters, cut at a word, with an ellipsis when it was cut."""
    text = " ".join(str(desc or "").split())
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def _head(title: str, desc: str, canonical: str, extra: str = "", robots: str = "index,follow", og_type: str = "website",
          image: str | None = None) -> str:
    desc = clamp_desc(desc)
    # a page kept out of search results names no canonical address: it would point a search engine at a page it was told
    # not to list (R10V-005: the 404 for a company that doesn't exist said its canonical address was /stocks)
    site = settings.PUBLIC_SITE_URL
    indexed = not robots.startswith("noindex")
    link = f'<link rel="canonical" href="{e(canonical)}">\n' if indexed else ""
    og_url = f'<meta property="og:url" content="{e(canonical)}">' if indexed else ""
    # auto105: a shared link's own preview picture (share_card.py), else the site's
    pic = image or f"{site}/og-image.png"
    size = '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">' if image else ""
    # the heading's and the text's fonts asked for first, so they are in before the first paint where they can be, not
    # swapped in after it, moving the list and the search under a heading that rewraps (R75-002: /stocks' layout shift)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="google-adsense-account" content="ca-pub-8125241692814953">
<link rel="preload" href="/fonts/fraunces-latin-600-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/ibm-plex-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="{robots}">
{link}<link rel="icon" href="{site}/favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#F5F1E8" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#141311" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="{og_type}"><meta property="og:site_name" content="StratLab">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
{og_url}<meta property="og:image" content="{e(pic)}">{size}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{e(pic)}">
{extra}<style>{STYLE}</style></head>"""


def _ld(obj) -> str:
    """JSON-LD for search engines; "<" is written as \\u003c so no value can open or close a tag inside it."""
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c") + "</script>"


def _links(region: str, rows: list[tuple[str, str]]) -> str:
    # US names come from filings in capitals ("COSTCO WHOLESALE CORP /NEW"); Indian ones are kept as listed ("ITC Ltd",
    # whose acronyms title case would spoil)
    tidy = proper_name if region.lower() == "us" else (lambda n: n)
    return "" if not rows else '<div class="links">' + "".join(f'<a href="{e(to)}">{e(n if n == s else f"{tidy(n)} ({s})")}</a>' for s, n in rows if (to := page_path(region, s))) + "</div>"


# NAV3 (LIVE9A-019): the same list as the landing page's header and the app's public frame (PublicFrame.tsx PUBLIC_MENU) and index.html's
# menu; the logo is the way home
# (30 Dec 2026, the approved pictures 61 and 110 to 115: the share-tax page is in it, and About and Contact stand with the other links at the foot)
PUBLIC_MENU = (("/stocks", "Companies"), ("/themes", "Themes"), ("/library", "Library"), ("/tax/advance-tax", "Tax"),
               ("/pricing", "Plans"), ("/blog", "Blog"), ("/help", "Help"))
# the menu's page a kind of page belongs to: underlined there
MENU_AT = {"stock": "/stocks", "directory": "/stocks", "theme": "/themes", "blog": "/blog"}
# the app's own addresses, which ask a signed-out visitor to sign in (frontend vercel.json sends them to the app): a link to one from a
# public page says so and carries rel="nofollow", so neither a reader nor a crawler is led to a sign-in wall unawares (AS1)
APP_PATH = re.compile(r"^(?:https?://[^/\"]+)?/(?:mine|all|trade|invest|money|notebooks|new|n|import|options|paper|upgrade|account|settings|assistant|app|"
                      r"news|holdings|tax-report|alerts|research|chart|scans|watchlist|calendar|login|signup)(?:[/?#]|$)")
_ANCHOR = re.compile(r'<a ([^>]*?)href="([^"]*)"([^>]*)>(.*?)</a>', re.S)
SIGN_IN_NOTE = " (needs sign-in)"


def _with_from(href: str, src: str | None) -> str:
    """conv101 (T1): a link into the app carries where it was followed from (?from=stock|theme|blog|…), which the app keeps until sign-up and
    sends with the "signed up" event, so sign-ups can be told by the page that led to them. An href written for HTML (& as &amp;)."""
    if not src or "from=" in href:
        return href
    base, hash_ = (href.split("#", 1) + [""])[:2]
    return base + ("&amp;" if "?" in base else "?") + "from=" + src + ("#" + hash_ if hash_ else "")


def _mark_app_links(page: str, src: str | None = None) -> str:
    """Every link from a public page into the app (APP_PATH) gets rel="nofollow" and, unless its words already say sign-in,
    " (sign-in)" at the end of its words; with `src`, ?from=<src> too (_with_from)."""
    site = settings.PUBLIC_SITE_URL

    def one(m):
        pre, href, post, words = m.groups()
        if not APP_PATH.match(href) or (href.startswith("http") and not href.startswith(site)):
            return m.group(0)
        attrs = pre + post
        rel = "" if "rel=" in attrs else ' rel="nofollow"'
        if "rel=" in attrs and "nofollow" not in attrs:
            pre, post = re.sub(r'rel="([^"]*)"', r'rel="\1 nofollow"', pre), re.sub(r'rel="([^"]*)"', r'rel="\1 nofollow"', post)
        said = re.search(r"sign[ -]?in|sign[ -]?up", re.sub(r"<[^>]+>", " ", words), re.I)
        return f'<a {pre}href="{_with_from(href, src)}"{post}{rel}>{words}{"" if said else SIGN_IN_NOTE}</a>'
    return _ANCHOR.sub(one, page)


# conv101 (T1): the pageview beacon (app/pv.js) on every page the server draws, addressed by its hash so it is kept long
PV_JS = (Path(__file__).with_name("pv.js")).read_text(encoding="utf-8")
PV_JS_V = hashlib.sha1(PV_JS.encode()).hexdigest()[:8]
POSTHOG_PUBLIC_KEY = re.compile(r"^phc_\w{8,80}$")


def beacon(kind: str) -> str:
    """The pageview beacon's tag, with the public project key and the page's kind; "" while analytics is off (no POSTHOG_KEY)."""
    key = (settings.POSTHOG_KEY or "").strip()
    if not POSTHOG_PUBLIC_KEY.match(key):
        return ""
    return f'<script src="/stocks/pv.js?v={PV_JS_V}" data-k="{e(key)}" data-kind="{e(kind)}" defer></script>'


def _top(sign_in: str | None = None, at: str | None = None) -> str:
    """The site's header: the logo home, the landing page's sections, company search, and Sign in. Sign in opens the
    app's own address for what the visitor is looking at (a company's page in the app), whose "Sign in to see …" screen
    signs in with Google and comes back to it."""
    site = settings.PUBLIC_SITE_URL
    sign_in = sign_in or f"{site}/mine"
    # AS1: the site's public pages, the same on every page the server draws and in the app's public frame (PublicFrame.tsx
    # PUBLIC_MENU): the strategy library beside Companies (DK-008), Themes, Blog, Plans, About and Contact. Nothing in it
    # leads to a page that asks for sign-in; Sign in says so itself
    menu = "".join(f'<a href="{h}"{" aria-current=true" if h == at else ""}>{t}</a>' for h, t in PUBLIC_MENU)
    return (f'<a class="skip" href="#main">Skip to main content</a><header class="nav"><a class="brand" href="{site}/" aria-label="StratLab home">'
            f'{LOGO}<span class="word"><b>Strat</b>Lab</span></a><nav aria-label="Site">{menu}</nav>'
            f'<details class="menu"><summary>Menu</summary><nav aria-label="Site (menu)">{menu}</nav></details>'
            f'<a class="btn ghost sm" href="{e(sign_in)}" rel="nofollow">Sign in</a></header>')


# seo208: India's public data pages, linked from the India hub and the footer of every page the server draws
MARKET_LINKS = (("/market/in", "All market data"), ("/ipo/in", "IPOs"), ("/market/in/fo-ban-list", "F&amp;O ban list"),
                ("/market/in/fii-dii", "FII and DII data"), ("/market/in/india-vix", "India VIX"), ("/market/in/52-week-high", "52-week highs"),
                ("/market/in/results-calendar", "Results calendar"), ("/market/in/ex-dividend", "Ex-dividend dates"),
                ("/market/in/bulk-block-deals", "Bulk and block deals"))
INSTAGRAM = "https://www.instagram.com/stratlab.studio/"      # the same address as the app's footers (content/seo.ts)


def _foot() -> str:
    site = settings.PUBLIC_SITE_URL
    # seo208: and India's IPOs and market data pages, after the site's own (the app's public footer, PublicFrame.tsx SiteLinks, has the same)
    explore = "".join(f'<a href="{site}{p}">{t}</a>' for p, t in (("/about", "About"), ("/library", "Strategy library"), ("/stocks", "Companies"), ("/themes", "Themes"), ("/blog", "Blog"), ("/pricing", "Plans"),
                                                                ("/status", "Data status"), ("/ipo/in", "IPOs"), ("/market/in", "Market data"), ("/streak-alternative", "Streak alternative")))
    policies = "".join(f'<a href="{site}{p}">{t}</a>' for p, t in (("/terms", "Terms of service"), ("/privacy", "Privacy policy"),
                                                                   ("/refunds", "Cancellation and refunds"), ("/contact", "Contact us")))
    policies += f'<a href="{INSTAGRAM}" rel="me noopener">Instagram</a>'
    # Help & feedback from the server's own pages too: the site's Help opens the dialog at #feedback (owner, 4 Nov)
    policies += f'<a href="{site}/help#feedback">Feedback</a>'
    return (f'<footer class="site"><div class="in"><div class="fbox"><nav aria-label="Explore">{explore}</nav><nav aria-label="Policies">{policies}</nav></div>'
            f'<p>Research and paper trading on simulated money. StratLab shows '
            "facts from reported data for research and education; nothing here is investment advice or a recommendation, and "
            # conv101 (P6): the Terms' own words on SEBI, on every page the server draws, with where the data comes from
            "past prices don't predict future returns. StratLab is not a SEBI-registered investment adviser or research analyst. Figures come "
            f"from companies' reported results and filings (NSE, BSE and the SEC) and market prices. © {datetime.now(timezone.utc).year} StratLab.</p></div></footer>")


def _page(head: str, sign_in: str | None, body: str, template: bool = False, src: str = "directory") -> str:
    """A whole page the server draws: the site's header and menu, the page in `main`, the footer. `template`: the page is one
    template filled in with figures (a company page, a market brief), so its words are marked as template wording (data-shared)
    and it never carries an ad (ads.enough_content). Links into the app say they ask for sign-in (_mark_app_links). `src`: the kind of
    page (stock, theme, blog, directory, status…), carried on its links into the app (?from=) and on its pageview (beacon)."""
    main = '<main id="main" data-shared>' if template else '<main id="main">'
    return head + "<body>" + _mark_app_links(_top(sign_in, MENU_AT.get(src)) + f"{main}{page_blocks.boxed(page_blocks.opened(body))}</main>", src) + _foot() + beacon(src) + "</body></html>"


def _find_form(region: str | None, q: str = "") -> str:
    r = (region or "IN").lower()
    opts = "".join(f'<option value="{k}"{" selected" if k == r else ""}>{v}</option>' for k, v in (("in", "India"), ("us", "US")))
    return (f'<form class="find" action="/stocks" method="get" role="search"><label class="skip" for="q">Company name or symbol</label>'
            f'<input id="q" name="q" value="{e(q[:40])}" placeholder="Company or symbol" autocomplete="off">'
            f'<label class="skip" for="m">Market</label><select id="m" name="m">{opts}</select>'
            '<button class="btn" type="submit">Find</button></form>')


# a filing's legal endings as a name in its own case writes them
_ENDINGS = {"INC": "Inc", "CORP": "Corp", "CO": "Co", "LTD": "Ltd", "PLC": "plc", "HOLDINGS": "Holdings", "GROUP": "Group", "COMPANY": "Company",
            "CORPORATION": "Corporation", "INCORPORATED": "Incorporated", "LIMITED": "Limited"}
# three-letter words a company name spells as a word, not as letters
_WORDS3 = {"THE", "AND", "FOR", "OIL", "GAS", "NEW", "ONE", "TWO", "SUN", "AIR", "ALL", "BIG", "BOX", "CAR", "TOP", "WEB", "NET", "ART", "BAY",
           "SEA", "SKY", "RED", "OAK", "ICE", "HUB", "KEY", "LAB", "MAN", "MAX", "PAY", "PET", "POP", "RAY", "RUN", "SEE", "SIX", "TEN", "TEX",
           "TIN", "WAY", "WIN", "ZOO", "AGE", "BIO", "CAN", "CAP", "DOT", "EYE", "FIT", "FOX", "FUN", "GEO", "GOLD", "HOT", "JET", "LAW", "LOW",
           "MED", "MIX", "NOW", "OPT", "OUR", "OWN", "PRO", "SAN", "SOL", "TEA", "TOY", "USE", "VAN", "VET", "WAR", "WET", "YES", "ARM", "ACE",
           "AMP", "ARC", "ASH", "AVE", "BEE", "BET", "BUS", "COM", "DAY", "DEN", "DIG", "DRY", "EGG", "ELF", "END", "ERA", "FAN", "FAR", "FEW",
           "GEM", "GUY", "HAT", "HIT", "INK", "INN", "ION", "JOY", "LEE", "LEG", "LID", "LOT", "MAP", "MET", "NUT", "ODD", "OLD", "ORE", "PAN",
           "PEN", "PIE", "PIN", "RIM", "ROW", "RUB", "SAT", "SET", "SON", "TAP", "TIE", "TIP", "TOW", "TUB", "URN", "VIA", "WAX", "ZEN", "ACT",
           "ADD", "ANT", "ASK", "ILL", "OFF", "SPA", "TRY", "FLY", "FRY", "SHY", "STY", "DRY", "CRY", "SLY", "SPY", "PLY", "GYM", "MRS", "INT",
           "GAP", "PAR", "JOE", "MID", "BAR", "BOW"}
_KEEP_UPPER = {"IBM", "AMD", "AIG", "UPS", "PNC", "PPG", "ICE", "CME", "USA", "US", "UK", "LLC", "LP", "NV", "SA", "AG", "SE", "ETF",
               "REIT", "ADR", "II", "III", "IV", "NVIDIA", "ASML", "HSBC", "UBS", "BHP", "SAP", "TSMC", "KLA", "CSX", "AT&T",
               # fix20 (the live R75 decks: "Gatx Corp", "Caci International", "Veon", "Equinor Asa"): letters, and the legal forms ASA and SAB
               "GATX", "CACI", "VEON", "ASA", "SAB", "AI"}          # ov r1: "SoundHound Ai"
# words title case gets wrong, as the companies write them
_SPELLED = {"JPMORGAN": "JPMorgan", "PAYPAL": "PayPal", "MCDONALDS": "McDonalds", "EBAY": "eBay", "BLACKROCK": "BlackRock",
            "FEDEX": "FedEx", "MASTERCARD": "Mastercard", "SALESFORCE": "Salesforce", "SERVICENOW": "ServiceNow",
            # brands written in mixed case (R80-016: "Conocophillips")
            "CONOCOPHILLIPS": "ConocoPhillips", "PEPSICO": "PepsiCo", "ABBVIE": "AbbVie", "NVIDIA": "NVIDIA", "AUTOZONE": "AutoZone",
            "MCKESSON": "McKesson", "MCCORMICK": "McCormick", "DOORDASH": "DoorDash", "CROWDSTRIKE": "CrowdStrike",
            "MONGODB": "MongoDB", "DUPONT": "DuPont", "GODADDY": "GoDaddy", "HUBSPOT": "HubSpot", "DEXCOM": "DexCom",
            "NETAPP": "NetApp", "ONEOK": "ONEOK", "IDEXX": "IDEXX", "BIOGEN": "Biogen",
            "NACCO": "NACCO", "GLOBALFOUNDRIES": "GlobalFoundries", "REALLOYS": "REalloys",     # ov r1: the names whose own texts never say them
            "BLACKBERRY": "BlackBerry", "CHIPMOS": "ChipMOS", "FIRSTSUN": "FirstSun", "GIGAMEDIA": "GigaMedia", "IAMGOLD": "IAMGOLD", "IPERIONX": "IperionX",
            "LEGALZOOM": "LegalZoom", "LEMAITRE": "LeMaitre", "MACROGENICS": "MacroGenics", "MARKETWISE": "MarketWise", "MAXLINEAR": "MaxLinear",
            "MEDICINOVA": "MediciNova", "NEUROONE": "NeuroOne", "OCEANFIRST": "OceanFirst", "PLAYSTUDIOS": "PLAYSTUDIOS", "POET": "POET", "PROKIDNEY": "ProKidney",
            "QUICKLOGIC": "QuickLogic", "REGENXBIO": "REGENXBIO", "RIO": "Rio", "SCYNEXIS": "SCYNEXIS", "SIGA": "SIGA", "TRUSTCO": "TrustCo", "USCB": "USCB",
            "WESBANCO": "WesBanco", "WIDEPOINT": "WidePoint", "ZIPRECRUITER": "ZipRecruiter",
            "MCMORAN": "McMoRan"}           # fix20 (the live R75 US Steel and metals deck: "Freeport-Mcmoran"): read in each part of a hyphened word


_SPELLINGS: dict | None = None


def _squash(t: str) -> str:
    """A word's letters and digits alone, accents folded, in lower case ("Coca-Cola" and "COCA COLA" are both "cocacola")."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower())


def _forget_us_list() -> None:
    """A newer S&P 500 list is in use: the copies here are made again from it."""
    global _SPELLINGS, _SP500_SECTORS
    _SPELLINGS = _SP500_SECTORS = None
    _us_list.cache_clear()
    known_letters.cache_clear()
    _inner_capitals.cache_clear()


universes.sp500_changed.append(_forget_us_list)


def spellings() -> dict[str, str]:
    """R211 (the live US decks: "Nextera Energy", "Unitedhealth Group", "Coca Cola", "Delta AIR Lines"): {a word's letters: the word as the
    US market list the app keeps (data/sp500.json) writes it}, for the words a filing's capitals lose: capitals inside a word (NextEra,
    UnitedHealth), a hyphen, an apostrophe or an accent (Coca-Cola, Lowe's), letters that are not a word (AES, IDEX), and the short ordinary
    words that are no letters (Air, Eli). Read once from the committed file."""
    global _SPELLINGS
    if _SPELLINGS is None:
        seen: dict[str, set] = {}
        try:
            names = [str(r[1]) for r in universes.sp500_doc()["rows"]]
        except Exception as ex:
            print("company names: the US list was not read:", str(ex)[:100])
            names = []
        for n in names:
            for w in re.sub(r"[()|]", " ", n).split():
                w = w.strip(",.").replace("\u2013", "-").replace("\u2019", "'")
                if len(_squash(w)) >= 3 and "." not in w and w.upper() not in _ENDINGS and w.lower() not in ("the", "and", "of", "for"):
                    seen.setdefault(_squash(w), set()).add(w)
        out = {}
        for key, ways in seen.items():
            w = next(iter(ways))
            letters = re.sub(r"[^A-Za-z]", "", w)
            if len(ways) == 1 and letters and (letters.isupper() or re.search(r"[a-z][A-Z]|[^\w]", w) or not w.isascii()
                                               or len(key) <= 4 and w[1:].islower()):       # a word written two ways says nothing
                out[key] = w
        _SPELLINGS = out
    return _SPELLINGS


@lru_cache(maxsize=1)
def _us_list() -> dict[str, str]:
    """{symbol: name} of the committed US list, once (a directory page asks it for thousands of names)."""
    return universes.sp500_names()


def _own_words(symbol: str | None) -> dict[str, str]:
    """{letters: word} of this company's own name on the US list, a word of two letters too ("GE HealthCare": GE and HealthCare)."""
    if not symbol:
        return {}
    name = _us_list().get(str(symbol).upper())
    if not name:
        return {}
    words = [w.strip(",.") for w in re.sub(r"[()|]", " ", name).replace("\u2013", "-").replace("\u2019", "'").split()]
    return {_squash(w): w for w in words if len(_squash(w)) >= 2 and w.upper() not in _ENDINGS and w.upper() not in _SPELLED and "." not in w
            and w.lower() not in ("the", "and", "of", "for", "plc")}


_NAME_END = re.compile(r"[\s,]+(?:Inc|Incorporated|Corp|Corporation|Co|Company|Ltd|Limited|plc|LLC|N\.?V|S\.?A|S\.?E|A\.?G|S\.?p\.?A|ASA|AB|L\.?P)\.?,?$", re.I)


def name_and_ending(name: str) -> tuple[str, str]:
    """("EOG Resources", ", Inc."): a company's name without its legal ending, and the ending as it stands."""
    core = str(name or "").strip()
    whole = core
    while (m := _NAME_END.search(core)) and m.start() > 0:
        core = core[:m.start()]
    return core, whole[len(core):]


@lru_cache(maxsize=1)
def own_names() -> dict[str, str]:
    """{a name's letters: the name as its company writes it} (data/own_names.json, made by tools/own_names.py from the companies' own words)."""
    try:
        return json.loads((Path(__file__).parent / "data" / "own_names.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        print("company names: the companies' own spellings were not read:", str(ex)[:100])
        return {}


def as_written(name: str | None) -> str | None:
    """ov252 ("Eog Resources", "Crisil", "Nike"): a name as its own company writes it ("EOG Resources", "CRISIL", "NIKE") where the app has read it, its
    legal ending as it stands; any other name as it is. The last step of every maker of a name: `proper_name`, `tidy_in_name` and the decks' short name."""
    if not name:
        return name
    core, end = name_and_ending(name)
    return (own_names().get(_squash(core)) or letters_up(_initials_first(core))) + end          # ov r1: a stored "Horton D R" too


# words of a company's name that have no vowel and are words all the same
_NO_VOWEL_WORDS = {"LTD", "MR", "MRS", "MS", "DR", "ST", "MFG", "PVT", "JR", "SR", "GRP", "HLDG", "HLDGS", "SVCS", "INTL", "BROS", "MKTG", "MGMT", "TRST", "NV", "LP", "PLC", "FT", "MT", "NTH", "RX"}
_WORDS_TOO = {"ICE", "UPS", "SAIL", "HAL", "RITES", "US", "SE", "SA", "AG", "AI", "UK", "SAP", "ASA", "SAB", "VEON"}          # letters in one name, a word or a person's in another


@lru_cache(maxsize=1)
def known_letters() -> frozenset:
    """The words that are letters wherever they stand in a name: a company's and a holder's alike (deals.letters_in_capitals)."""
    return frozenset((_KEEP_UPPER | _IN_ACRONYMS | {w for w in spellings().values() if w.isupper()}) - _WORDS_TOO)


@lru_cache(maxsize=1)
def _inner_capitals() -> dict[str, str]:
    """{a word in capitals: as it is spelled}: built once, not for each of a directory's 13,000 names (the directory took 4.7 s to build beside 1.3)."""
    return {**{k.upper(): v for k, v in spellings().items()}, **_SPELLED}


# two consonants no word or person's name starts with: a short name on them is letters (MBIA)
_NO_START = re.compile(r"(?!SCH|[A-Z]Y)(?:M[BFGHJKLMNPQRSTVWXZ]|N[BCDFHJLMPQRSTVWXZ]|V[BCDFGHJKMNPQSTWXZ]|W[BCDFGJKLMNPQSTVWXZ]|Q[A-TV-Z]|X[BDFGJKLMNPQRSTVWZ]|Y[BCDFGHJKLMNPQRSTVWXZ]"
                       r"|[BCDFGHJKLPRT][BDFGMPX]|S[BDFGX])")


def letters_up(name: str) -> str:
    """ov r1 (the Theme page's "Asml", "Kla", "Icici Bank", "Dsp"): a stored name in title case with its letters in capitals again: what the tables know as
    letters (`_KEEP_UPPER`, `_IN_ACRONYMS`, the US list's), what has no vowel and is no word, a Roman number after the first word, a closing "Ai"."""
    known, inner = known_letters(), _inner_capitals()

    def one(m: re.Match) -> str:
        w, up = m.group(0), m.group(0).upper()
        if up in known or not re.search(r"[AEIOUY]", up) and len(up) <= 5 and up not in _NO_VOWEL_WORDS:
            return up
        if len(up) <= 4 and _NO_START.match(up) and up not in inner and up not in _NO_VOWEL_WORDS:          # ov r1: "Mbia", "Vtex", "Wpil"
            return up
        if re.search(r"[a-z][A-Z]", inner.get(up, "")):          # "Nextera Energy", "Metlife": the capital inside a word, as the US list writes it
            return inner[up]
        return up if m.start() and (re.fullmatch(r"II|III|IV|VI|VII|VIII|IX", up) or up == "AI" and m.end() == len(name)) else w
    name = re.sub(r"(?<=[A-Za-z]{2})- (?=[A-Z][a-z])", "-", name)          # "Unified Data- Tech Solutions": one word, filed with a space in it
    name = re.sub(r"(?<![A-Za-z.])((?:[A-Z]\.)+)(?=[A-Z][a-z]{2})", r"\1 ", name)          # "A.K.Capital Services": a founder's initials, then the word
    # (and the letters beside a number: "L3harris", "1ST Source", "8X8")
    name = re.sub(r"\b([A-Z]\d)([a-z]{4,})\b", lambda m: m.group(1) + m.group(2).capitalize(), re.sub(r"\b(\d+)(ST|ND|RD|TH|X\d+)\b", lambda m: m.group(1) + m.group(2).lower(), name))
    return re.sub(r"(?<![\w'’.&/-])[A-Z][a-z]{1,16}(?![\w'’&/]|-\w)", one, name)


_SURNAME_FIRST = re.compile(r"^([A-Za-z][A-Za-z&'’-]+) ([A-Z]) ([A-Z])\b(?! [A-Z]\b)(.*)$")
_LETTER_FORMS = {"SA", "NV", "AG", "SE", "AS", "AB", "LP", "BV", "PC"}          # a legal form in letters: "Telefonica S A"


def _initials_first(name: str) -> str:
    """ov r1 ("Horton D R Inc", "Hunt J B Transport Services Inc", as the SEC files a founder's name): the initials before the surname ("D.R. Horton Inc")."""
    m = _SURNAME_FIRST.match(name)
    return name if not m or m.group(2) + m.group(3) in _LETTER_FORMS else f"{m.group(2)}.{m.group(3)}. {m.group(1)}{m.group(4)}"


_UNSPONSORED = re.compile(r"[\s,-]+un-?spon(?:sored|s)?\b.*$", re.I)


def proper_name(name: str | None, symbol: str | None = None) -> str | None:
    """A US company's name in one style (`_proper_name`), as the company itself writes it (`as_written`), with the words of an unsponsored depositary
    receipt off it ("Adyen Nv-Unspon ADR" is Adyen NV's)."""
    if name and _UNSPONSORED.search(name):
        name = re.sub(r"\bNv$", "NV", _UNSPONSORED.sub("", name))
    got = _proper_name(name, symbol)
    return as_written(_initials_first(got) if got else got)


def _proper_name(name: str | None, symbol: str | None = None) -> str | None:
    """A company name that arrives in capitals from a filing ("MICROSOFT CORP") in title case ("Microsoft Corp"); acronyms
    (IBM, AT&T, a short run of consonants like CVS) and a name that already has lower case are left as they are; a filing's
    state suffix ("APPLIED MATERIALS INC /DE", "REALTY /MD/") or a re-registration mark ("COSTCO WHOLESALE CORP /NEW") is
    dropped. A capitals name with a mixed-case ending ("ELI LILLY & Co") counts as capitals.
    fix20 (the live R75 decks: "Ati" for ATI Inc, "Nov Inc." for NOV Inc., "Bok Financial", "Southern Copper Corp/"): a lone trailing
    "/" is dropped (strip_registration); a name of three-letter words only with its legal form in its own case ("NOV Inc.", "SES AI
    Corp") is the company's own spelling and kept; with the company's `symbol`, a three-letter word that is the symbol or its start
    ("ATI" of ATI, "BOK" of BOKF: a four-letter symbol's start) and no word (_WORDS3) is its letters.
    R211: a word the US market list the app keeps spells its own way is written that way ("NextEra", "Coca-Cola": spellings)."""
    if name:
        name = strip_registration(name) or name
        # an index list's "Home Depot (The)" is "The Home Depot"
        name = re.sub(r"^(.+?),?\s*\(The\)$", r"The \1", name.strip(), flags=re.I)
    core = re.sub(r"\s+(?:Co|Inc|Corp|Ltd)\.?$", "", name or "")
    caps = re.findall(r"[A-Za-z]+", core)
    if name and re.search(r"[a-z]", name) and core == core.upper() and caps and all(len(w) <= 3 and w not in _WORDS3 for w in caps):
        return name
    sym = re.sub(r"[^A-Z]", "", str(symbol or "").upper())
    if name and core != core.upper() and re.search(r"[a-z]", core):
        # a name in its own case with the filing's legal ending in capitals ("TransDigm Group INC", "TFS Financial CORP") or a joining
        # word in title case ("Bank Of Montreal"): only those words change (rel1, LIVE9A-011)
        words = name.split(" ")
        for i, w in enumerate(words):
            bare = re.sub(r"[^A-Za-z]", "", w)
            if bare in _ENDINGS and (i == len(words) - 1 or i >= len(words) - 2):
                words[i] = w.replace(bare, _ENDINGS[bare])
            elif i and bare in ("Of", "And", "The", "For") and w == bare:
                words[i] = w.lower()
            elif len(bare) > 4 and w == w.capitalize() and re.search(r"[a-z][A-Z]", spellings().get(_squash(w), "")):
                words[i] = w.replace(bare, spellings()[_squash(w)])      # "Nextera Energy", kept from an earlier title case
        return " ".join(words)
    if not name or core != core.upper() or not re.search(r"[A-Z]{2}", core):
        return name

    def word(w: str) -> str:
        core = re.sub(r"[^A-Za-z&]", "", w)
        if core in _SPELLED:
            return w.replace(core, _SPELLED[core])
        if re.fullmatch(r"\d+(?:ST|ND|RD|TH)", w):
            return w.lower()                                    # ov r1: "1st Source"
        if "/" in w.strip("/") and "&" not in w:
            return "/".join(x if len(x) < 2 else word(x) for x in w.split("/"))      # ov r1: "Cullen/Frost", "Genmab A/S"
        if core in ("LTD", "CO", "INC", "CORP"):
            return w[:1] + w[1:].lower()
        if core in ("PLC", "DR"):
            return w.replace("PLC", "plc").replace("DR", "Dr")
        if core == "SPA" and w == name.split(" ")[-1]:          # fix20 (the live R75 US Oil and gas deck: "Eni Spa"): an Italian SpA
            return w.replace("SPA", "SpA")
        if core in _KEEP_UPPER or core in _IN_ACRONYMS or (len(core) <= 4 and not re.search(r"[AEIOUY]", core)) or re.search(r"[A-Za-z]&[A-Za-z]", w):
            return w
        if len(core) == 3 and core.isalpha() and core not in _WORDS3 and (re.search(r"[^AEIOUY]{2}", core) or sym == core or (len(sym) == 4 and sym.startswith(core))):
            return w                                  # three letters with two consonants together that aren't a word are letters: "UFJ", "GSI" (rel1, LIVE9A-011)
        if core in ("OF", "AND", "THE", "FOR") and w != name.split(" ")[0]:
            return w.lower()
        return "-".join(x.replace(p_, _SPELLED[p_]) if p_ in _SPELLED else re.sub(r"(?<=\d)[a-z](?=[a-z]{3})", lambda m: m.group(0).upper(), x[:1] + x[1:].lower())
                        for x in w.split("-") for p_ in [re.sub(r"[^A-Za-z&]", "", x)])
    parts, done, i, own = name.split(" "), [], 0, {**spellings(), **_own_words(symbol)}
    while i < len(parts):
        for n in (3, 2, 1):               # "COCA COLA" and "O REILLY" are one word of the list's
            span = parts[i:i + n]
            hit = own.get(_squash("".join(span))) if len(span) == n and not any(x.endswith(",") for x in span[:-1]) else None
            if hit and (n == 1 or re.search(r"[^\w]", hit)):
                tail = re.search(r"[,.]*$", span[-1]).group(0)
                done.append(hit + tail)
                i += n
                break
        else:
            done.append(word(parts[i]))
            i += 1
    out = re.sub(r"\bAmazon Com\b", "Amazon.com", " ".join(done))
    out = re.sub(r"(?<=[a-z]) Y (?=[A-Z][a-z])", " y ", out)            # ov r1: "Grupo Aval Acciones y Valores"
    return re.sub(r"\b(SAB?) De (CV)\b", r"\1 de \2", out)              # fix20: a Mexican "SAB DE CV" as written, "SAB de CV"


_IN_SMALL = {"of", "and", "the", "for", "in", "to", "on", "at", "by"}
# four- and five-letter names that are letters, not words, though they have a vowel in them
_IN_ACRONYMS = {"ONGC", "BHEL", "SAIL", "GAIL", "NHPC", "NMDC", "NTPC", "IRFC", "RVNL", "SJVN", "IFCI", "IDBI", "HUDCO", "ICICI", "IRCON", "HAL", "ITC", "LIC", "UCO", "IOC", "BPCL", "HPCL",
                "CESC", "MRPL", "KPIT", "NBCC", "RITES", "TVS", "BSE", "NSE", "MCX", "CDSL", "NSDL", "IIFL", "L&T", "ABB", "SKF", "UPL", "DLF", "GMR", "JSW", "NLC", "NALCO", "MOIL", "RBL", "SBI", "UTI", "AIF", "IDFC"}


def tidy_in_name(name: str | None) -> str | None:
    """An Indian company's name as one style: a name the exchange's list gives in capitals ("TATA CONSUMER PRODUCTS LIMITED") in title case, and the
    small joining words in lower case ("National Stock Exchange of India Ltd", not "Of"). Letters that are not words (HDFC, ONGC, TVS) stay as they are."""
    if not name:
        return name
    name = re.sub(r"(?<=\w)- (?=\w)", " - ", name)          # ov r1: "Property Share Investment Trust- Propshare Platina"
    caps = name == name.upper() and bool(re.search(r"[A-Z]{3}", name))
    out = []
    for i, w in enumerate(name.split(" ")):
        core = re.sub(r"[^A-Za-z&]", "", w)
        low = core.lower()
        if i and low in _IN_SMALL and (caps or core[:1].isupper()):
            out.append(w.replace(core, low))
        elif caps and core:
            keep = core in _IN_ACRONYMS or (len(core) <= 5 and not re.search(r"[AEIOUY]", core)) or re.search(r"[A-Za-z]&[A-Za-z]", w)
            out.append(w if keep else "-".join(x[:1] + x[1:].lower() for x in w.split("-")))
        else:
            out.append(w)
    return as_written(" ".join(out))


# ---------- a company's own words: one short paragraph and the questions its page can answer (SEO-1) ----------
# Every company page had the same sentences round different numbers, which Google calls thin. These are sentences built from the
# page's own figures (nothing new is fetched or made up), worded as facts: no buy, sell, hold or target (SEBI's research analyst
# rules), no data vendor's name.
ADVICE_WORDS = re.compile(r"\b(buy|sell|hold|accumulate|avoid|target|undervalued|overvalued|recommend\w*|outperform\w*|upgrade\w*|downgrade\w*)\b", re.I)
FAQ_HOLDERS = 3                  # named holders the shareholders answer lists


def listed_on(f: dict, region: str, symbol: str) -> str:
    """"on NSE and BSE", "on BSE", "in the US": where the company's shares are listed, as far as the app knows."""
    if region == "US":
        return "in the US"
    ex = str(f.get("exchange") or "NSE")
    return "on NSE and BSE" if ex == "NSE" and symbol in set(nse_twins().values()) else f"on {ex}"


_CAL: dict = {}            # speed175: region -> (database client, the stored calendar's text, the calendar as results.load gives it, {symbol: its rows})


def _calendar(region: str, symbol: str) -> tuple[dict, list[dict]]:
    """(the results calendar, `symbol`'s rows of it) for a company page, the calendar parsed and grouped once for each stored text of it
    rather than on every page (3,000 rows parsed and scanned a page). Read only: the rows are shared by every page."""
    from . import results
    raw = db.get_setting(results.KEY + region)
    hit = _CAL.get(region)
    try:
        client = (id(db.sb()), id(results.load))      # a copy read through another database client (a test's world) is never this one's
    except Exception:
        client = None
    if hit is None or hit[0] != client or hit[1] != raw:
        cal = results.load(region)
        by: dict[str, list] = {}
        for r in cal["rows"]:
            by.setdefault(str(r.get("symbol") or ""), []).append(r)
        hit = _CAL[region] = (client, raw, cal, by)
    return hit[2], hit[3].get(symbol.upper(), [])


def faq_extras(region: str, symbol: str) -> dict:
    """What the company's page can say that is stored apart from its facts, read without asking any source: its next results
    date (the results calendar) and the named holders above 1% in its latest shareholding pattern (India). Empty parts when
    nothing is stored."""
    got: dict = {}
    try:
        from . import results
        cal, mine = _calendar(region, symbol)
        nxt = results.lookup(region, symbol, cal={"rows": mine})["next"] if cal["rows"] else None
        if nxt:
            got["results"] = {"date": nxt["date"], "when": nxt.get("when"), "purpose": nxt.get("purpose"), "as_of": str(cal.get("at") or "")[:10]}
    except Exception as ex:                      # the calendar unreadable: no such question
        print("stock pages: results date not read:", symbol, str(ex)[:120])
    try:                                         # seo102: the public theme pages that list the company, for its links to them
        from . import public_themes
        got["themes"] = [] if _without_lists.get() else public_themes.themes_of(region).get(symbol) or []
    except Exception as ex:
        print("stock pages: themes not read:", symbol, str(ex)[:120])
    if region == "IN":
        try:
            from . import shareholders
            view = shareholders.company_view(symbol)
            if view and view.get("holders"):
                top = sorted(view["holders"], key=lambda h: -h["pct"])[:FAQ_HOLDERS]
                got["holders"] = {"quarter": view["quarter"], "holders": [{"name": h["name"], "pct": h["pct"], "group": h["group"]} for h in top]}
        except Exception as ex:
            print("stock pages: holders not read:", symbol, str(ex)[:120])
    return got


def faq_items(f: dict, region: str, symbol: str, name: str, extras: dict | None = None) -> list[tuple[str, str]]:
    """[(question, answer)] the page answers from facts it holds: its market value, its next results date and its largest named
    holders. A question whose answer isn't known is left out, never answered with "not available"."""
    out = []
    cap = cap_text(f)
    if cap != "–":
        pe = shown_pe(f)
        # the price the value rests on is named as the page names it: a close, or the last price when it is older than the market's
        # latest close or isn't a close ("as of 5 Oct 2026 (the last price this page has; …): the last close times…" was neither)
        # (RC4-007)
        close = _num(f.get("price")) is not None and is_close(f) and not behind(f)
        basis = "the last close" if close or _num(f.get("price")) is None else "the last price this page has"
        when = as_of_text(f) if close or not _date(f.get("price_at")) else _date(f["price_at"])
        out.append((f"What is {name}'s market value?",
                    f"{name}'s market value is {cap} as of {when}: {basis} times the shares in issue."
                    + (f" Its P/E is {_fmt(pe)}, {basis} over earnings per share for the {half_years.last_year(half_years.per(f))}." if pe is not None else "")))
    # seo102: two facts each page holds and no other page says the same way: where the company stands by market value in its own
    # industry, and its latest quarter against the same quarter a year before (neither is shown elsewhere on the page)
    rank = industry_rank(region, symbol, f)
    if rank:
        place, n, ind = rank
        out.append((f"How large is {name} in its industry?",
                    f"By market value at the last close, {name} is the {(ordinal(place) + ' ') if place > 1 else ''}largest of the {n:,} companies in {ind} whose market "
                    "value passed StratLab's checks against their reported figures."))
    q = quarter_said(f)
    if q:
        out.append((f"How did {name}'s latest {half_years.word(half_years.per(f))} compare with a year before?", f"{q} As the company reported them."))
    nxt = (extras or {}).get("results")
    if nxt and _date(nxt.get("date")):
        purpose = str(nxt.get("purpose") or "").strip()
        purpose = "" if ADVICE_WORDS.search(purpose) else purpose
        from . import results
        when = results.WHEN.get(nxt.get("when") or "")
        out.append((f"When are {name}'s next results?",
                    f"{name}'s next results are listed for {_date(nxt['date'])}" + (f", {when}" if when else "")
                    + (f" (the exchange's notice: {purpose})" if purpose else "") + "."
                    + (f" Dates are as the company announced them, on the list of {_date(nxt['as_of'])}." if _date(nxt.get("as_of")) else "")))
    hold = (extras or {}).get("holders")
    if hold and hold.get("holders") and _date(hold.get("quarter")):
        # a holder's name as the pattern files it ("DSP SMALLCAP FUND , DSP MIDCAP FUND"): a space before a comma is closed up, and
        # a semicolon in it is a comma, since the answer separates holders with one (RC4-008)
        tidy = lambda n: re.sub(r"\s+", " ", re.sub(r"\s+,", ",", str(n or "").replace(";", ","))).strip()      # noqa: E731
        names = "; ".join(f"{tidy(h['name'])} ({'promoter group' if h['group'] == 'promoter' else 'public'}) {h['pct']:g}%" for h in hold["holders"])
        out.append((f"Who are {name}'s largest named shareholders?",
                    f"In the shareholding pattern for the quarter ended {_date(hold['quarter'])}, the largest named holders above 1% were: {names}. "
                    # Release 225: SEBI's shareholding pattern gives each holder's percent of A+B+C2, so of every share but those behind
                    # depositary receipts (HDFC Bank: an ETF's 7.68% of the pattern is 6.7% of all its shares)
                    "Percentages are as filed: of all shares except any held behind depositary receipts."))
    return out


def ordinal(n: int) -> str:
    """1 → "", 2 → "2nd", 3 → "3rd", 11 → "11th": the largest is "the largest", not "the 1st largest"."""
    if n == 1:
        return ""
    return f"{n:,}" + ("th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


RANK_MIN = 3                     # seo102: an industry of fewer companies with a checked value has no rank question


def industry_rank(region: str, symbol: str, f: dict | None) -> tuple[int, int, str] | None:
    """(place, companies, industry as the page names it) of the company by checked market value among the companies of its own industry
    in the screens' index, the same rows and checks as its "Same industry" list (_sized, _fresh_rows); None when its own value isn't
    among them, the page's figures are a year behind or the industry has fewer than RANK_MIN."""
    f = f or {}
    ind = _dedupe(f.get("industry") or [])
    if not ind or figures_stale(f) or cap_text(f) == "–":
        return None
    try:
        same = _sized_view(region)["ind"].get(ind[-1].lower(), [])        # speed175: the fresh rows by industry, worked out once a list
    except Exception:
        return None
    place = next((i + 1 for i, r in enumerate(same) if r.get("symbol") == symbol), None)
    if place is None or len(same) < RANK_MIN:
        return None
    return place, len(same), (plain_industry if region == "US" else str)(ind[-1])


QUARTER_FRESH_DAYS = 200         # seo102: a latest quarter that ended longer than this before the page's price isn't called the latest


def quarter_said(f: dict | None) -> str | None:
    """"In the quarter to Sep 2026, revenue rose 12.3% and net profit fell 4.0% against the quarter to Sep 2025." from the page's stored
    latest quarter (facts "q", the results calendar's figures); a change beyond ±NOT_MEANINGFUL, or from a loss (the source gives none),
    left out. None without one, or when that quarter ended more than QUARTER_FRESH_DAYS before the price."""
    q = (f or {}).get("q") if isinstance((f or {}).get("q"), dict) else None
    m = re.fullmatch(r"([A-Za-z]{3} \d{4}) vs ([A-Za-z]{3} \d{4})", str((q or {}).get("of") or "").strip())
    if not q or not m:
        return None
    end, at = _month_end(m.group(1)), str((f or {}).get("price_at") or "")[:10]
    if not end or not ISO_DAY.match(at) or not 0 <= (date.fromisoformat(at) - date.fromisoformat(end)).days <= QUARTER_FRESH_DAYS:
        return None
    bits = []
    for what, k in (("revenue", "sales"), ("net profit", "profit")):
        v = _num(q.get(k))
        if v is None or abs(v) > NOT_MEANINGFUL:
            continue
        bits.append(f"{what} was flat" if abs(v) < 0.05 else f"{what} {'rose' if v > 0 else 'fell'} {abs(v):,.1f}%")
    if not bits:
        return None
    per = half_years.word(half_years.per(f))
    return f"In the {per} to {m.group(1)}, {' and '.join(bits)} against the {per} to {m.group(2)}."


def themes_html(themes: list | None) -> str:
    """seo102: the public theme pages that list the company, each a link with the layer it is listed in; "" for none."""
    rows = [t for t in themes or [] if isinstance(t, (list, tuple)) and len(t) == 3]
    if not rows:
        return ""
    return ('<h2>Themes</h2><p class="small muted" data-themes>StratLab\'s public theme pages that list this company, with the layer it is '
            'listed in.</p><nav class="links" aria-label="Themes that list this company">'
            + "".join(f'<a href="{e(href)}">{e(label)}: {e(layer)}</a>' for href, label, layer in rows) + "</nav>")


def faq_html(items: list[tuple[str, str]], name: str) -> str:
    if not items:
        return ""
    # (30 Dec 2026, the approved pictures 112 and 115: each question is a box that opens on its answer, two to a row)
    return (f'<h2>Questions about {e(name)}</h2><div class="card faq" data-faq>'
            + page_blocks.row([page_blocks.box(q, e(a), heading="h3", group="q", pane="p") for q, a in items]) + "</div>")


def faq_ld(items: list[tuple[str, str]]) -> list[dict]:
    """The FAQPage structured data for the questions the page shows, word for word."""
    if not items:
        return []
    return [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in items]}]


def company_crumbs(region: str, symbol: str, name: str) -> tuple[str, list[dict]]:
    """seo102: (the visible breadcrumb line, the BreadcrumbList items) of a company page: StratLab › Companies › India › A to Z: R (the
    directory page that lists it, when it is in the directory) › the company; each a plain link a crawler follows up to the hubs."""
    where = "India" if region == "IN" else "US"
    trail = [("Companies", "/stocks"), (where, f"/stocks/{region.lower()}")]
    try:
        d = {} if _without_lists.get() else directory(region)
        i = d.get("pos", {}).get(symbol)
    except Exception:
        i = None
    if i is not None:
        letter = letter_of(label_of(region, symbol))
        start = d["start"].get(letter)
        if start is not None:
            trail.append((f"A to Z: {'0–9' if letter == OTHER else letter}", letter_path(region, letter, (i - start) // DIR_PAGE + 1)))
    trail.append((name, path(region, symbol)))
    line, _ld_text = _crumbs(trail)
    site = settings.PUBLIC_SITE_URL
    items = [{"@type": "ListItem", "position": k + 1, "name": n, "item": a if a.startswith("http") else site + a}
             for k, (n, a) in enumerate([("StratLab", site + "/")] + trail)]
    return line, items


def render(f: dict | None, region: str, symbol: str, name: str | None, extras: dict | None = None) -> str:
    """The page. `f` is None when the sources had nothing on a listed company: a short page, kept out of the index. `extras` is
    what faq_extras read from the stores (the next results date, the named holders), for the questions it answers."""
    site = settings.PUBLIC_SITE_URL
    canonical = site + path(region, symbol)
    name = (f or {}).get("name") or name or symbol
    if region == "US":                    # filings' capitals; Indian names are kept as listed ("ITC Ltd", not "Itc Ltd")
        name = proper_name(name, symbol)
    else:
        name = tidy_in_name(name)           # (LIVE2-017) "Of" and "TATA CONSUMER PRODUCTS LIMITED" in one style
    market = "US" if region == "US" else "IN"
    app = f"{site}/research/{market}/{quote(symbol, safe='')}"
    deep = app + "/deep"
    test = f"{site}/new?market={market}&symbol={quote(symbol, safe='')}"
    country = "US" if region == "US" else "India"
    title = page_title(f"{name} ({symbol}) share price, financials and filings")
    if not f:
        desc = f"{name} ({symbol}), listed in {country}. Test a trading idea on it or read its numbers on StratLab."
        body = f"""<h1>{e(name)} <span class="muted">({e(symbol)})</span></h1>
<p class="muted">Listed in {country}. Its reported numbers aren't available to show here right now.</p>"""
        return _page(_head(title, desc, canonical, robots="noindex,follow"), app, body + _cta(symbol, test, deep, region), template=True, src="stock")
    if f.get("not_company"):
        return _not_company_page(region, symbol, str(f["not_company"]))
    desc = description({**f, "name": name})          # the tidied name, as in the title and the h1 (a filing's capitals stay out of the snippet)
    as_of = as_of_text(f)
    questions = faq_items(f, region, symbol, name, extras) if has_content(f) else []
    crumbs, trail = company_crumbs(region, symbol, name)
    ld = _ld([{"@context": "https://schema.org", "@type": "Corporation", "name": name, "tickerSymbol": symbol,
               "url": canonical, **({"industry": (plain_industry if region == "US" else str)(f["industry"][-1])} if f.get("industry") else {})},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": trail}, *faq_ld(questions)])
    ind = " · ".join(sector_first(region, symbol, shown_industry(f.get("industry"), plain=region == "US")))
    notes = _notes(f)
    # PUB-2: the name, one quiet line, the price; then the chart; then the key figures; the explanations come last
    # Picture 83 (Release 249): one card holds the name, the price, the chart, the key figures, the two bar pictures and the company beside its peers;
    # every table, filing, question and note waits folded under it, in the page's own HTML, so a search engine reads all of it
    head = (f'''<div class="co-head"><div class="co-id"><h1>{e(name)} <span class="muted">({e(symbol)})</span></h1>
{_sub_line(f.get("exchange") or country, ind)}{_what_line(market, symbol, name)}<p class="small muted" data-advice>Facts from reported results and exchange filings. Not investment advice.</p></div>'''
            + f'<div class="co-go">{_cta_top(symbol, test, deep, region)}</div></div>')
    figs = _figures(f)
    # "Report an error in this figure" (owner, 12 Nov): a visitor signs in to report one; the app's figures carry the flag
    report = (f'<p class="small muted co-report" data-report>A figure looks wrong? <a href="{e(app)}#co-numbers">Sign in to report it</a>, and we reply when it\'s checked.</p>') if figs else ""
    years, quarters = bars_chart_html(f, _years_digits(f)), quarter_bars_html(f)
    pair = (f'<div class="co-pair">{f"<section><h2>Revenue and profit each year</h2>{years}</section>" if years else ""}'
            f'{f"<section><h2>Revenue each {half_years.word(half_years.per(f))}</h2>{quarters}</section>" if quarters else ""}</div>') if years or quarters else ""
    sections, beside = [], ""
    for k, sec in enumerate(peer_sections(region, symbol, f.get("industry") or [], shown_cap(f))):
        table = _peer_table(f, region, symbol, sec) if k == 0 and "by market value" in sec["caption"] else ""
        block = (f'<h2>{e(sec["title"])}</h2><p class="small muted" data-peers>{e(sec["caption"])}</p>' + table
                 + _links(region, [r for r in sec["rows"] if r[0] not in sec.get("in_table", ())]))
        if table:
            beside = f'<section class="card co-peers">{block}</section>'
        else:
            sections.append(block)
    chart = price_chart_html(f, region, symbol)       # PUB-1: the share price, drawn in the browser from the cached closes
    # (30 Dec 2026, the approved picture 110) one card for the price: the close and its day, the line, and the year's lowest and highest under it
    rng = _range_row(f)
    price = f'<div class="card co-price">{_price_block(f, as_of)}{chart}{rng}</div>'
    parts = [crumbs, f'<div class="co" data-company>{head}{price}{figs}{report}{"".join(n for n in notes if not _is_basis(n))}{pair}{beside}</div>']
    how, words = _how(f, [n for n in notes if _is_basis(n)]).split('<p class="small muted" data-words>', 1)       # PUB-2: how each figure is worked out, last and folded
    shown = unique_filings([y for y in (filing_entry(x) for x in unique_filings(f.get("filings"))) if y])
    # each filing by what it is, with the document itself behind it when the exchange or the SEC has one (DK-018)
    filings = ("<h2>Recent filings</h2><div class=\"card\"><ul class=\"plain\">" + "".join(
        f'<li><span class="muted small">{e(_date(x["at"]))}</span><br>'
        + (f'<a href="{e(x["url"])}" rel="noopener nofollow">{e(x["name"])}</a>' if x.get("url") else e(x["name"]))
        + "</li>" for x in shown) + "</ul></div>") if shown else ""
    ys, qs = f.get("years") or [], f.get("quarters") or []
    per = half_years.word(half_years.per(f))
    by = f"{per.capitalize()} by {per}"
    parts.append('<section class="bhs" data-behind><div class="bhs-top"><h2>The figures behind it</h2><button type="button" class="bhs-all" data-open-all hidden>Open every part</button></div>' + page_blocks.row([
                 _behind("trend", "Price trend", "", "its stage and its Supertrend, in words", _trend(f)),
                 _behind("years", "Year by year", len(ys), "revenue, profit" + ("" if f.get("bank") else ", margin, borrowings"), _table(f),
                           _csv_link(f"{symbol}-years.csv", ["Year", "Revenue", "Net profit"] + ([] if f.get("bank") else ["EBITDA margin %", "Borrowings"]) + ["Unit"],
                                     [[y.get("year"), y.get("sales"), y.get("profit")] + ([] if f.get("bank") else [y.get("opm"), y.get("debt")]) + [f.get("unit")] for y in ys], "Year by year")),
                 _behind("quarters", by, len(qs), "revenue, profit, growth on a year before", _quarters(f),
                           _csv_link(f"{symbol}-quarters.csv", [per.capitalize(), "Revenue", "Net profit", "Revenue against a year before %", "Unit"],
                                     [[q.get("quarter"), q.get("sales"), q.get("profit"), q.get("sales_yoy"), f.get("unit")] for q in qs], by)),
                 _closes_row(symbol) if chart else "",
                 _behind("filings", "Filings", len(shown), "the newest, each links to its file" if any(x.get("url") for x in shown) else "the newest", filings,
                           _csv_link(f"{symbol}-filings.csv", ["Date", "Filing", "Link"], [[str(x["at"])[:10], x["name"], x.get("url")] for x in shown], "Filings")),
                 _behind("questions", "Questions and answers", len(questions), "", faq_html(questions, name)), how], 4) + "</section>"
                 + '<p class="small muted" data-words>' + words)
    if region == "IN" and has_content(f):
        # seo208: the company's sub-pages (dividends, shareholding, results, peers, corporate actions), each that has something to show
        from .company_subpages import company_nav_html
        parts.append(company_nav_html(symbol, name, f))
    parts.append(_cta(symbol, test, deep, region))
    # LIVE2-018: no "About" section. It said again, in sentences, the last close, the year's range, the revenue and profit, the market value and the
    # P/E that the tiles, the table and the questions already give (a company's market value and P/E were on the page three times)
    parts += sections
    parts.append(themes_html((extras or {}).get("themes")))     # seo102: the theme pages that list it
    parts.append(browse_block(region, symbol))        # SEO-1: the companies before and after it A to Z, its letter's list and its indexes
    # a company with a price but no reported numbers to show (a filer whose results aren't filed as data) is a short page
    # for a visitor who looks it up, kept out of search results and the sitemap (see has_content)
    # AS1: a company page is one template filled in with the company's figures, so all of its words are template wording (data-shared
    # on its main): it carries no ad (ads.enough_content); one without a recent price is thin and kept out of search results too
    ok = indexable(f, market_newest(region))
    if not ok:
        # seo161 (Search Console, "Submitted URL marked noindex"): a page served noindex from a copy stored before its price went
        # stale is marked here too, not only when it is next built, so the sitemap stops listing it (once a process; see _mark_thin)
        _mark_thin(region, symbol, True)
    return _page(_head(title, desc, canonical, ld, robots="index,follow" if ok else "noindex,follow"), app, "".join(parts), template=True, src="stock")


def _behind(key: str, title: str, count, note: str, inner: str, csv: str = "") -> str:
    """One folded part under the company's card: its name, how many rows, what is in it, and its file. "" when there is nothing in it."""
    if not inner:
        return ""
    return page_blocks.box(title, csv + inner, note=note, count=count, group="behind", attrs=f'data-part="{key}"')


def _csv_link(name: str, head: list[str], rows: list[list], what: str) -> str:
    """The same rows as a file, held in the link itself (no script and no second request). "" for no rows."""
    if not rows:
        return ""
    import csv as _csv
    import io
    out = io.StringIO()
    w = _csv.writer(out)
    w.writerow(head)
    w.writerows([["" if v is None else int(v) if isinstance(v, float) and v.is_integer() else v for v in x] for x in rows])
    return f'<a class="bh-file" download="{e(name)}" href="data:text/csv;charset=utf-8,{quote(out.getvalue(), safe="")}" aria-label="Download as a file: {e(what)}">{FILE_ICON}</a>'


FILE_ICON = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M8 2v8M4.5 7 8 10.5 11.5 7M3 13.5h10" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def _closes_row(symbol: str) -> str:
    """The closes behind the line, filled by the chart's script from the prices it reads, and their file."""
    return page_blocks.box("Every close", f'<a class="bh-file" data-closes-file download="{e(symbol)}-closes.csv" aria-label="Download as a file: Every close" hidden>{FILE_ICON}</a>'
            '<p class="small muted" data-rows>The closes show here once the chart has read them.</p><div class="tbl2"><table><thead><tr><th scope="col">Date</th><th scope="col">Close</th></tr></thead><tbody></tbody></table></div>',
            note="the prices behind the line", group="behind", attrs='data-part="closes" data-table')


def _tryable(symbol: str, region: str) -> bool:
    """Whether a visitor can test an idea on this very company without signing in (guest_try's short list). Every button on a company page says the
    same (Release 236): the top one offered a no-sign-in test of any company, and the lower one, to the same page, said it needs sign-in."""
    from . import guest_try
    return any(m == region and s == symbol for m, s, _ in guest_try.INSTRUMENTS.values())


def _cta_top(symbol: str, test: str, deep: str, region: str = "IN") -> str:
    """conv101 (P3, funnel 27 Nov: the only way in was halfway down the page): the two ways into the app under the price, in the first screen
    on a phone too. Their words say they sign up or sign in, so no "(needs sign-in)" is added to them. grow130: the first one is the no-sign-in
    try-out (/new with the company picked: the rule and the stock, one Run button) and says so; a click on it is counted (pv.js, stock_page_cta)."""
    return (f'<div class="ctas" data-cta-top><a class="btn" href="{e(test)}" data-stock-cta="try">Try it free, no sign-in: {f"test an idea on {e(symbol)}" if _tryable(symbol, region) else "test an idea on a well-known stock"}</a>'
            f'<a class="btn ghost" href="{e(deep)}">Sign in for the full analysis</a></div>'
            # follow211: the company followed by email; its page in the app opens the sheet that says what is mailed, after a free sign-in
            f'<p class="small" data-follow><a href="{e(deep.rsplit("/deep", 1)[0])}?follow=1">Follow {e(symbol)} by email</a>: '
            f'<span class="muted">its results, dividends, and holding and rating changes, one email a morning at most. Free, after you sign in.</span></p>')


def _cta(symbol: str, test: str, deep: str, region: str = "IN") -> str:
    how = ", no sign-in" if _tryable(symbol, region) else ""       # else the page's own rule adds "(needs sign-in)" (_mark_app_links)
    return f"""<div class="card"><h2>Go further with {e(symbol)}</h2>
<p class="muted">Free to start: test a trading idea on {e(symbol)}'s real prices after costs, or open the full analysis with ten years of numbers, red flags and management's record.</p>
<div class="ctas"><a class="btn ghost" href="{e(test)}">Test a strategy on {e(symbol)}{how}</a><a class="btn ghost" href="{e(deep)}">Open the full analysis</a></div></div>"""


def _whole(values) -> bool:
    """Whether a source gives these percentages in whole numbers (the Indian results do): then no ".0" is shown."""
    vals = [v for v in (_num(x) for x in values) if v is not None]
    return bool(vals) and all(v == round(v) for v in vals)


def _true_minus(text: str) -> str:
    """A negative number with the minus sign (−), as the price changes on the same page have it, not a hyphen (LIVE2-017)."""
    return re.sub(r"(?<![\w.,])-(?=[₹$]?\d)", "−", text)


def debt_when(f: dict) -> str:
    """rel225 (ITC's debt to equity of 0.01, the half-year balance sheet's, labelled "year to Mar 2026", whose own is 0.03): the date of the balance
    sheet a page's debt to equity is on (" (Sep 2026)"); "" where it is the newest year's own, or the page was stored before it kept the date and the
    year's borrowings over its equity give the same figure; else " (latest balance sheet)"."""
    at = str(f.get("debt_as_of") or "")
    last = next((y for y in reversed(f.get("years") or []) if isinstance(y, dict) and str(y.get("year") or "").upper() != "TTM"), {})
    if at:
        return "" if at == str(last.get("year") or "") else f" ({at})"
    d, w, de = _num(last.get("debt")), _num(last.get("worth")), _num(f.get("debt_equity"))
    return "" if de is None or d is None or not w or w <= 0 or abs(d / w - de) < 0.005 else " (latest balance sheet)"


def _stats(f: dict) -> list[tuple[str, str]]:
    unit = f.get("unit") or ""
    whole = f.get("region") == "IN" and _whole([f.get("opm")] + [y.get("opm") for y in f.get("years") or []])
    cap = cap_text(f)
    if cap == "–" and (cap_problem(f) or cap_missing_reason(f)):
        cap = "n/a"                               # a value that failed its checks, or that can't be worked out: said, not hidden (see _notes)
    pe, dy = shown_pe(f), shown_yield(f)
    # the key figures that are the newest year's own: n/a when that year ended more than 15 months before the price,
    # the rule P/E has (R10V-002)
    old = figures_stale(f)
    year = lambda text: "n/a" if old else text      # noqa: E731
    # beside the last twelve months' profit (and a P/E on it), the figures that are the newest year's own name that year,
    # so no reader takes a year's margin for the twelve months' (R12-007: Katapult's "Net profit, last 12 months $16M",
    # "P/E 1.4" and "Net margin 0.5%", the last its year to Dec 2025's)
    # ...and on every page alike, whether or not it has a last-12-months profit (DK-024: MSFT's carried no year, KPLT's did)
    end = figures_end(f)
    of_year = f" (year to {_date(end)[-8:]})" if end and _date(end) else ""
    out = [(price_label(f), _money(f, f.get("price"))),
           # the range is the year's highest and lowest trade, not closes (R6V-014)
           (f"Range since listing on {_date(f['range_since'])} (intraday)" if f.get("range_since") and _date(f["range_since"]) else "1-year range (intraday)",
            f"{_money(f, f.get('low52'))} to {_money(f, f.get('high52'))}"
            if _num(f.get("low52")) is not None and _num(f.get("high52")) is not None else "–"),
           ("Market cap", cap), (pe_label(f), _fmt(pe) if pe is not None else "n/a")]
    ttm, owners = f.get("profit_ttm"), owners_profit(f)
    digits = small_digits(ttm, owners)
    if owners is not None:
        # the table's profit includes minority shareholders' share of subsidiaries, which P/E leaves out: both are shown,
        # each named, so the profit line and the P/E agree (DK-021: RELIANCE's 88,167 beside a P/E on 74,727)
        out += [(f"Profit to shareholders, last 12 months ({unit})", _amount(f, owners, digits) if _num(f.get("owners_ttm")) is not None else "about " + _amount(f, about(owners), digits)),
                (f"Net profit incl. minority interests, last 12 months ({unit})", _amount(f, ttm, digits))]
    else:
        out.append((f"Net profit, last 12 months ({unit})", _amount(f, ttm, digits)))
    out.append((f"Return on equity{of_year}", year(_pct(shown_roe(f)))))
    if not f.get("bank"):
        out += [(f"EBITDA margin{of_year}", year(_pct(f.get("opm"), whole))), (f"Debt to equity{debt_when(f)}", year(ratio_text(f.get("debt_equity"))))]
    out += [(f"Net margin{of_year}", year(_pct(f.get("net_margin")))),
            ("Dividend yield", ("n/a" if dy is None else (_fmt(dy, 2, "%") if dy else "none") + (f"; {apart} is apart" if (apart := div_rules.apart_words(f)) else "")
                               + (f". {parted}" if (parted := div_rules.parted_words(f)) else "")))]
    return [(k, _true_minus(v)) for k, v in out if v != "–"]


# ---------- the top of a company's page (PUB-2) ----------
TILE_LABEL_MAX = 24            # a tile's label is one short line (two on a phone), never three: the longer wording is its title and the notes at the foot


def _what_line(market: str, symbol: str, name: str = "") -> str:
    """What the company does, in one line under its name (Release 225): its kept description's, else its encyclopedia entry's; "" without one. The
    entry is credited by a link to it and its licence, not by name: no public page names where a figure or a line comes from (test_stock_pages)."""
    try:
        from . import what_it_does
        got = what_it_does.said(market, symbol, name=name)
    except Exception:
        got = None
    if not got:
        return ""
    credit = f' <a href="{e(got["url"])}" rel="nofollow noopener" target="_blank">Source, CC BY-SA</a>' if got["url"] else ""
    return f'<p class="what" data-what>{e(got["text"])}{"" if got["text"].endswith("…") else "."}{credit}</p>\n'


def _sub_line(exchange: str, industry: str) -> str:
    """One quiet line under the name: where it is listed, its sector and industry, in sentence case; the whole of it is the line's title,
    for when a long industry is cut short by the page's edge."""
    ind = industry[:1] + industry[1:].lower() if industry.isupper() else industry
    text = " · ".join([exchange] + ([ind] if ind else []))
    return f'<p class="sub muted" title="{e(text)}">{e(text)}</p>\n'


def _price_block(f: dict, as_of: str) -> str:
    """The last close, large, what it moved on its day (the chart's script fills that in from the closes it reads, so a page
    with no script has none) and the session it is from, small. With no price, the page says so."""
    price = _num(f.get("price"))
    if price is None:
        return ("<p class=\"small muted\" data-as-of>No recent share price is available for this company."
                f"{' Page built ' + e(as_of) + '.' if as_of else ''}</p>")
    return (f'<div class="px"><p class="px-line"><b data-price>{e(_money(f, price))}</b><span class="px-chg" data-day hidden></span></p>'
            f'<p class="small muted" data-as-of>As of {e(as_of)}.</p></div>')


def _short_amount(unit: str, text: str) -> str:
    """A reported amount with its unit as one short value: "₹29,678 cr", "$128,930M", "INR 16.19M"."""
    sign, text = ("−", text[1:]) if text[:1] in "-−" else ("", text)
    parts = unit.split()
    if unit == "₹ crore":
        return f"{sign}₹{text} cr"
    if unit.startswith("$") and len(parts) == 2 and parts[1] in ("million", "billion"):
        return f"{sign}${text}{parts[1][0].upper()}"
    if len(parts) == 2 and parts[1] in ("million", "billion"):
        return f"{sign}{parts[0]} {text}{parts[1][0].upper()}"
    return f"{sign}{text} {unit}".strip()


def _tiles(f: dict) -> list[dict]:
    """The key figures as tiles: a short label, the value, and a small line under it for its unit or period. Built from _stats
    (the same figures, the same checks), leaving out the price (the header's) and the range (its own row) and any figure that is
    n/a, so a company with fewer figures has fewer tiles and no gaps; why a figure isn't there is in the notes."""
    unit = f.get("unit") or ""
    end = figures_end(f)
    year = f"year to {_date(end)[-8:]}" if end and _date(end) else "latest reported year"
    out = []
    for label, val in _stats(f):
        if val == "n/a" or label.startswith(("Last ", "1-year range", "Range since")):
            continue
        line = ""
        if label == "Market cap":
            short, line = "Market cap", "last close × shares"
        elif label.startswith("P/E"):
            short = "P/E"
            # LIVE1B-076: said as what it is, reported earnings of the last four quarters, not a vague "last 12 months"
            line = "on " + (label[label.index("(") + 1:-1] + " profit" if "(" in label else "reported profit, last four quarters")
            if f.get("basis") == "consolidated":
                line += ", consolidated"           # LIVE2-016: the basis is on the tile, as the sites people compare with differ on it
        elif label.startswith("Profit to shareholders"):
            short, line, val = "Profit, last 12 months", "to shareholders", ("about " if val.startswith("about ") else "") + _short_amount(unit, val.removeprefix("about "))
        elif label.startswith("Net profit incl."):
            short, line, val = "Profit incl. minorities", "last 12 months", _short_amount(unit, val)
        elif label.startswith("Net profit"):
            short, line, val = "Net profit", "last 12 months", _short_amount(unit, val)
        elif label.startswith("Dividend yield"):
            short, line = "Dividend yield", "last 12 months"
            special = re.match(r"^(.*?); (.*) (?:is|are) apart$", val)
            if special:
                val, line = special.group(1), f"regular dividends, last 12 months; {special.group(2)} is not in it"
        elif label.startswith("Debt to equity ("):
            short, line = "Debt to equity", (("as of " if label[16].isupper() else "") + label[16:-1])          # its own balance sheet's date (rel225)
        else:
            short = re.sub(r" \(year to .*\)$", "", label)
            line = year
        out.append({"label": short, "value": val, "line": line, "title": label, "long": len(val) > 12})
    return out


def _range_row(f: dict) -> str:
    """The year's lowest and highest price as a bar with the last close marked on it, the two ends named (intraday: the range is
    the year's highest and lowest trade, not closes). Empty when the page has no range."""
    low, high, price = _num(f.get("low52")), _num(f.get("high52")), _num(f.get("price"))
    if low is None or high is None:
        return ""
    label = f"Range since listing on {_date(f['range_since'])} (intraday)" if f.get("range_since") and _date(f["range_since"]) else "1-year range (intraday)"
    lo, hi = _money(f, low), _money(f, high)
    marker = ""
    said = f"From a low of {lo} to a high of {hi}"
    if price is not None:
        at = 50.0 if high <= low else max(0.0, min(100.0, (price - low) / (high - low) * 100))
        anchor = "start" if at < 22 else "end" if at > 78 else "middle"
        now = _money(f, price)
        said += f", with the last close at {now}"
        marker = (f'<text class="rb-now" x="{at:.1f}%" y="13" text-anchor="{anchor}">Last close {e(now)}</text>'
                  f'<circle class="rb-dot" cx="{at:.1f}%" cy="32" r="6"/>')
    return (f'<div class="range" data-range><p class="range-name">{e(label)}</p>'
            f'<svg class="rbar" width="100%" height="44" role="img" aria-label="{e(said)}"><line class="rb-track" x1="0" x2="100%" y1="32" y2="32"/>{marker}</svg>'
            f'<p class="range-ends"><span><small>Low</small> <b>{e(lo)}</b></span><span><small>High</small> <b>{e(hi)}</b></span></p></div>')


def _trend_tiles(f: dict) -> list[dict]:
    """The stage and the Supertrend as two tiles (picture 83); what each means is in the Price trend part under the card."""
    out = []
    if f.get("stage") in STAGE:
        out.append({"label": "Trend", "value": f"Stage {f['stage']}", "line": f"for {_trading_days(f['stage_days'])}" if f.get("stage_days") else STAGE[f["stage"]].split("(")[-1].rstrip(")"),
                    "title": f"{STAGE[f['stage']]}: {STAGE_WHY[f['stage']]}", "long": False})
    if f.get("st_up") is not None:
        out.append({"label": "Supertrend", "value": "Up" if f["st_up"] else "Down", "line": f"for {_trading_days(f['st_days'])}" if f.get("st_days") else "10 days, 3 times the range",
                    "title": f"Supertrend (10, 3): the price has closed {'above' if f['st_up'] else 'below'} the line", "long": False})
    return out


def _figures(f: dict) -> str:
    """The key figures as tiles, each with its icon, its name, its value and a small line. (30 Dec 2026, the approved picture 110: outlined boxes; the year's
    range moved to the price's card.) Every row is full: five tiles are one row, eleven are four, four and three (spans), so no place is empty; two to a row
    on a phone. "" when there is no figure."""
    tiles = _tiles(f)
    tiles += _trend_tiles(f) if tiles else []
    if not tiles:
        return ""
    cells = ""
    for t, span in zip(tiles, page_blocks.spans(len(tiles), 4, 60)):
        cells += (f'<div class="stat{" long" if t["long"] else ""} s{span}" title="{e(t["title"])}">'
                  f'<span>{e(t["label"])}</span><b>{e(t["value"])}</b><small>{e(t["line"])}</small>{page_blocks.icon(*page_blocks.icon_for(t["label"]), 36)}</div>')
    return f'<h2>Key figures</h2><div class="card figs"><div class="tiles">{cells}</div></div>'


def _is_basis(note: str) -> bool:
    """The two notes that work out a figure (P/E against the profit shown, the last 12 months against the year): they sit at the foot of the page
    with how every figure is worked out, not between the figures and the chart's neighbours."""
    return "data-pe-basis" in note or "data-ttm-basis" in note


def pe_profit_gap(f: dict):
    """(P/E shown, market cap over the table's last-12-months net profit, that profit) for an Indian company whose two
    differ by more than 10%; None otherwise (R16-004: P/E 21.3 beside a market cap and profit that give 18.0)."""
    if f.get("region") != "IN":
        return None
    pe, cap, profit = shown_pe(f), shown_cap(f), _num(f.get("profit_ttm"))
    if pe is None or not cap or not profit or profit <= 0:
        return None
    implied = cap / profit
    return (pe, implied, profit) if abs(implied - pe) > 0.1 * pe else None


def about(v: float | None) -> float | None:
    """A figure worked out from a ratio given to one decimal, to three significant figures: market cap over a P/E of 22.2
    can be a quarter of a percent off the profit itself (CX2: a company's ₹82,011 cr here beside ₹82,228 cr in its deep dive)."""
    if v is None or v == 0:
        return v
    from math import floor, log10
    step = 10 ** (floor(log10(abs(v))) - 2)
    return round(v / step) * step


OWNERS_APART = 0.01           # the shareholders' profit this share away from the group's, or more, is shown beside it


def owners_profit(f: dict):
    """The last 12 months' profit that belongs to the company's shareholders, for an Indian company whose table's net
    profit (which includes the share of minority shareholders) doesn't agree with its P/E (pe_profit_gap): market cap
    over P/E, the profit the P/E is on (DK-021). None otherwise. rel225 (HDFC Bank: market value over the ₹83,685 crore shown is 15.9, beside a
    P/E of 16.5): worked out from the earnings per share where the page keeps it (owners_ttm), and shown when OWNERS_APART or more apart."""
    own, ttm = _num(f.get("owners_ttm")), _num(f.get("profit_ttm"))
    if own is not None and ttm and abs(own / ttm - 1) >= OWNERS_APART:
        return own
    gap = pe_profit_gap(f)
    cap = shown_cap(f)
    return cap / gap[0] if gap and cap else None


def ttm_year_gap(f: dict) -> tuple[float, float, str] | None:
    """(last 12 months' net profit, the newest year's, that year) when they differ by more than 5%, for a page with no
    P/E note to say why: the trailing figure is the four latest quarters (R91-005: AAPL's "last 12 months 128,930"
    beside the table's FY Sep 2025 112,010, with nothing on the page saying how both can be right)."""
    ttm = _num(f.get("profit_ttm"))
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and y.get("year") and _num(y.get("profit")) is not None]
    if ttm is None or not years or pe_profit_gap(f):
        return None
    last = years[-1]
    p = _num(last.get("profit"))
    if not p or abs(ttm - p) <= 0.05 * abs(p):
        return None
    return ttm, p, str(last.get("year"))


def extreme(f: dict) -> bool:
    """Whether a margin on the page is beyond ±100%: revenue tiny next to costs or profit, so the margins are arithmetic,
    not a description of the business."""
    vals = [f.get("opm"), f.get("net_margin")] + [y.get("opm") for y in f.get("years") or []]
    for y in f.get("years") or []:
        s, p = _num(y.get("sales")), _num(y.get("profit"))
        if s and p is not None and s > 0:
            vals.append(p / s * 100)
    return any(abs(v) > EXTREME for v in (_num(x) for x in vals) if v is not None)


def _notes(f: dict) -> list[str]:
    out = []
    unit = f.get("unit") or ""
    if f.get("region") == "US" and unit and not unit.startswith("$"):
        cur = unit.split()[0]
        out.append(f'<p class="note" data-currency-note>The share price and market cap are in US dollars. Reported results are in '
                   f"{e(unit)}, as the company files them; P/E and the dividend yield set them against the dollar price at the "
                   f"exchange rate when the page was built, while the table and the margins stay in {e(cur)}.</p>")
    if cap_problem(f) and f.get("region") == "IN":
        out.append('<p class="note warn" data-cap-check>Market cap unavailable: the value worked out from the share count and '
                   "the price doesn't agree with the company's reported figures, so it isn't shown, nor is P/E, and the "
                   "company is left out of lists ranked by size.</p>")
    elif cap_problem(f) == SHARES_APART:
        out.append('<p class="note warn" data-cap-check>Market cap unavailable: the share count it would be worked out on is more than '
                   "three times apart from every count of the company's own accounts (the year's average shares, the year-end count, "
                   "a later report's), so it isn't shown, nor is P/E, and the company is left out of lists ranked by size.</p>")
    elif cap_problem(f):
        out.append('<p class="note warn" data-cap-check>The market value worked out from the share count and the price '
                   "doesn't agree with the company's own reported figures (it may count ordinary shares against a "
                   "depositary share's price), so it isn't shown, nor is P/E, and the company is left out of lists "
                   "ranked by size.</p>")
    why = cap_missing_reason(f)
    if why == "shares":
        out.append('<p class="note" data-cap-missing>Market cap isn\'t shown: the number of shares in issue couldn\'t be read from '
                   "this company's filings, so the price can't be multiplied by it.</p>")
    elif why == "subsidiary":
        parent = str((f.get("filed_with") or {}).get("name") or "") or "its parent"
        out.append(f'<p class="note" data-cap-missing>Market cap isn\'t shown: the company files its annual report in {e(parent)}\'s combined '
                   f"report, whose cover lists no symbol for its common shares: its symbol trades another of its securities (a preferred share "
                   "or a note), so that price times its common shares is no market value. Its figures here are its own, as that report gives "
                   "them.</p>")
    elif why == "no_numbers":
        out.append(f'<p class="note" data-cap-missing>Market cap and reported figures aren\'t shown: {e(public_text(str(f.get("no_numbers"))))}</p>')
    elif f.get("no_numbers") and shown_cap(f) is not None:
        out.append(f'<p class="note" data-no-numbers>Reported figures aren\'t shown: {e(public_text(str(f["no_numbers"])))}</p>')
    elif why == "unknown":
        out.append('<p class="note" data-cap-missing>Market cap isn\'t shown: this page has no count of the shares in issue to '
                   "multiply the price by.</p>")
    elif why == "again":
        out.append(f'<p class="note" data-cap-missing>Market cap isn\'t shown: {e(refigured.AGAIN)}.</p>')
    if figures_stale(f):
        out.append(f'<p class="note" data-figures-old>Return on equity, margins and debt to equity aren\'t shown: the newest year in '
                   f'the table ended on {e(_date(figures_end(f)))}, more than 15 months before this price, and a newer annual '
                   "report's figures aren't on the page yet.</p>")
    if pe_stale(f) and _num(f.get("pe")) is not None:
        out.append(f'<p class="note" data-pe-old>P/E isn\'t shown: the latest reported earnings on this page are for the '
                   f'year to {e(_date(pe_period(f)[1]))}, more than 15 months before this price, and a newer annual '
                   "report's figures aren't on the page yet.</p>")
    if shown_pe(f) is None and not cap_problem(f) and not pe_stale(f):
        loss = _num(f.get("profit_ttm"))
        if refigured.again(f, "pe") and not (loss is not None and loss < 0):
            out.append(f'<p class="note" data-pe-why>P/E isn\'t shown: {e(refigured.AGAIN)}.</p>')
        elif f.get("pe_why"):
            # LIVE2-025: two ways of working it out disagree and nothing settles which is right: not published until they agree
            out.append(f'<p class="note" data-pe-why>P/E isn\'t shown: {e(str(f["pe_why"])[:1].lower() + str(f["pe_why"])[1:])}.</p>')
        elif loss is not None and loss < 0:
            # LIVE2-017: a loss-maker's missing P/E is said, not left as a tile that isn't there
            out.append('<p class="note" data-pe-loss>P/E isn\'t shown: the company made a loss over the last 12 months, and a loss has no P/E.</p>')
        elif why := pe_missing_why(f):          # Release 227: any other reason said too (Merck: a one-off charge)
            out.append(f'<p class="note" data-pe-why>P/E isn\'t shown: {e(why)}.</p>')
    gap = pe_profit_gap(f)
    if gap:
        pe, implied, profit = gap
        out.append(f'<p class="note" data-pe-basis>P/E {pe:,.1f} is the close over earnings per share, the profit that belongs to the '
                   f'company\'s shareholders (market cap divided by P/E: about {_amount(f, about((shown_cap(f) or 0) / pe))} crore for the last 12 months; '
                   'about, as the P/E it is worked out from is given to one decimal). '
                   f'The net profit including the share owned by minority shareholders of subsidiaries is {_amount(f, profit)} crore; '
                   f'market cap divided by that gives {implied:,.1f}. '
                   f"The last 12 months are the {half_years.last_year(half_years.per(f))}, so their profit can differ from the newest year's in "
                   'the table below.</p>')
    if f.get("pe_oneoff") and shown_pe(f) is not None:
        # a gain booked in one of the four quarters is in the earnings behind the P/E (RC6-012: TMPV's 1.2): said, as a fact
        out.append(f'<p class="note" data-pe-oneoff>P/E {shown_pe(f):,.1f} is on the {half_years.last_year(half_years.per(f))}. {e(str(f["pe_oneoff"]))}, '
                   "so that income is in the earnings behind the figure.</p>")
    if ttm_year_gap(f):
        out.append(f'<p class="note" data-ttm-basis>The net profit for the last 12 months is that of the {half_years.last_year(half_years.per(f))}, so it '
                   "can differ from the newest year's in the table below.</p>")
    if behind(f):
        out.append(f'<p class="note" data-behind>The price shown is from {e(_date(f.get("price_at")))}. The market has '
                   "closed since, and this page hasn't read a newer price yet (or the stock hasn't traded since).</p>")
    if extreme(f):
        out.append('<p class="note warn" data-extreme>Revenue is very small next to this company\'s costs or profit, so its margins '
                   "here are extreme figures (beyond ±100%). They are what the reported numbers give, but they say little about "
                   "how the business earns.</p>")
    return out


# one definition of P/E and of the dividend yield on every page, India and the US, and in the app (R7V-002)
PE_NOTE = ("P/E: the last close divided by earnings per share over the last four reported quarters, the profit that belongs "
           "to the company's shareholders per share, as the company reports it. So P/E can differ from market cap divided "
           "by the net profit shown (a different share count, or the profit before minority interests; where they differ, the page gives both). A company that "
           "reports only once a year, or whose filings don't give four quarters in a row, has its latest year's earnings, and the P/E names that year; when that year ended "
           "more than about 15 months before the close, P/E is n/a. A loss has no P/E. Above 1,000 it is n/a.")
YIELD_NOTE = ("Dividend yield: the regular dividends per share with an ex-date in the 12 months to the last close, as a share of that "
              "close. A special dividend is a one-off, so it is left out and shown apart with its amount and date: the exchange names it "
              "so in India; for a US company it is a payment far larger than its regular ones that doesn't carry on. n/a when the "
              "company's dividends couldn't be read.")


def _how(f: dict, notes: list[str] | None = None) -> str:
    """How each figure is worked out, so a reader can check one against another. Folded at the foot of the page; its text is in the page for
    anyone who reads it all, with the notes that work a figure out against another (`notes`)."""
    india = f.get("region") == "IN"
    items = [
        "Last close: the closing price on the date shown. The page follows the market's close; it doesn't show prices "
        "during the session. A price older than the market's latest close, or a last trade that isn't a close, is labelled "
        "as the last price, with the session it is from.",
        "1-year range: the lowest and highest prices traded during the sessions of the last year (intraday), so they can "
        "lie outside the closing prices.",
        "Market cap: the last close times the shares in issue. It is n/a when it doesn't agree with the company's own "
        "reported figures (for example a depositary share counted as an ordinary share).",
        PE_NOTE.replace("last four reported quarters", half_years.last_year(half_years.per(f))),
        "EBITDA margin: operating profit before depreciation, interest and tax (and before other income), as a share of "
        "revenue in the latest reported year, the table's last column." + (" The results give it in whole percent." if india else ""),
        "Net margin: net profit as a share of revenue in the latest reported period. Return on equity, the margins and debt to "
        "equity each use inputs from that one year; if one input is missing for it, the figure is n/a. When that year ended more "
        "than about 15 months before the close, they are n/a too.",
        "Return on equity: the shareholders' part of the year's net profit, as a share of their average equity over the year (its start and "
        "its end). The app's company page works it out the same way.",
        YIELD_NOTE,
        f"n/m: not meaningful. A margin or return beyond ±{NOT_MEANINGFUL:,.0f}% comes from revenue or equity near zero, so it is "
        "not shown as a number.",
    ]
    return (page_blocks.box("How these figures are worked out", "".join(notes or []) + '<ul class="small">' + "".join(f"<li>{e(t)}</li>" for t in items) + "</ul>",
                            note="each one in words", group="behind", attrs="data-how")
            + '<p class="small muted" data-words>A word here is new to you? <a href="/help#words">The words on this page, in plain English</a>.</p>')


def _trading_days(n) -> str:
    """"1 trading day", "16 trading days" (VR6: the page said "for 1 trading days")."""
    return f"{n} trading {'day' if n == 1 else 'days'}"


def _trend(f: dict) -> str:
    s = f.get("stage")
    if not s and f.get("st_up") is None:
        return ""
    bits = []
    if s in STAGE:
        days = f.get("stage_days")
        bits.append(f"<li><b>{STAGE[s]}</b>: {STAGE_WHY[s]}{', for ' + _trading_days(days) if days else ''}.</li>")
    if f.get("st_up") is not None:
        side = "above" if f["st_up"] else "below"
        d = f.get("st_days")
        bits.append(f"<li><b>Supertrend (10, 3)</b>: the price has closed {side} the line{' for ' + _trading_days(d) if d else ''}.</li>")
    return '<h2>Price trend</h2><div class="card"><ul class="plain">' + "".join(bits) + "</ul></div>"


# ---------- the charts on a company's page (PUB-1) ----------
# The share-price chart is drawn in the visitor's browser by one small script (stock_chart.js, served as /stocks/chart.js)
# from a cached list of daily closes (/stocks/<market>/<symbol>/prices.json): the page's stored facts hold no series, and
# putting five years of closes into 13,000 stored pages was never worth the memory. The page itself says the same facts in
# words (the last close, the 1-year range) so a crawler, or a visitor without the script, loses only the picture.
# Revenue and profit are drawn on the server from the years the page already stores: plain HTML and CSS, no script.
CHART_JS = (Path(__file__).with_name("stock_chart.js")).read_text(encoding="utf-8")
CHART_JS_V = hashlib.sha1(CHART_JS.encode()).hexdigest()[:8]
CHART_READ_DAYS = 1850         # five years of daily candles, and a little over, read for the longest range
CHART_DAILY_DAYS = 372         # the last year (a little over) is kept day by day; before it, the last close of each week
CHART_SERIES_CACHE = "public, max-age=300, s-maxage=3600, stale-while-revalidate=21600"
CHART_MISSING_CACHE = "public, max-age=60, s-maxage=300"      # no series (a new listing, a source down): asked again in minutes, not at every view


def chart_series(bars: list[dict]) -> dict:
    """Daily candles as the chart's list of closes: {"t": [days since 1970-01-01], "c": [closes]}, oldest first. The last
    CHART_DAILY_DAYS days are every session; before them, the last close of each week (some 460 points for five years, about
    6 KB, and a line no different to the eye). Rounded to the cent, to four decimals under 10 cents. {} when there are
    fewer than two closes."""
    rows: dict[str, float] = {}
    for b in bars or []:
        c, d = _num(b.get("c")), str(b.get("t") or "")[:10]
        if c is None or c <= 0 or len(d) != 10:
            continue
        try:
            date.fromisoformat(d)
        except ValueError:
            continue
        rows[d] = c
    if len(rows) < 2:
        return {}
    days = sorted(rows)
    cut = (date.fromisoformat(days[-1]) - timedelta(days=CHART_DAILY_DAYS)).isoformat()
    keep, week = [], None
    for d in days:
        if d >= cut:
            keep.append(d)
            continue
        iso = date.fromisoformat(d).isocalendar()[:2]
        if keep and week == iso:
            keep[-1] = d                                  # a later close of the same week replaces the earlier one
        else:
            keep.append(d)
            week = iso
    epoch = date(1970, 1, 1)
    return {"t": [(date.fromisoformat(d) - epoch).days for d in keep],
            "c": [round(rows[d], 4 if rows[d] < 0.1 else 2) for d in keep]}


CHART_ADJ_MAX = 6              # splits, bonus issues and demergers named under the chart (the newest)


def chart_adjustments(rows, first_day: str, last_day: str, region: str = "IN") -> list[dict]:
    """[{"d": ex-date, "k": "split" | "bonus" | "demerger", "t": the action in words}] for the stored corporate actions whose ex-date
    falls inside the chart's dates, oldest first: what the chart's note says about them. The price sources' earlier closes are
    adjusted for a split or a bonus issue (no jump, but not the prices that traded), and set level over an Indian demerger
    (demergers.py: it was a step by the value that moved to the new company). Nothing is read from a source: `rows` is what the app already keeps (RC4-006)."""
    out = []
    for a in rows or []:
        if not isinstance(a, dict):
            continue
        ex = str(a.get("ex_date") or "")[:10]
        if not (first_day < ex <= last_day):
            continue
        from .corp_actions import adjusts
        if adjusts(a):
            out.append({"d": ex, "k": a["kind"], "t": str(a.get("short") or a["kind"])[:60]})
        elif a.get("kind") == "demerger" and region == "IN" and a.get("label") == "Demerger":
            out.append({"d": ex, "k": "demerger"})
    return sorted(out, key=lambda x: x["d"])[-CHART_ADJ_MAX:]


def _demerger_said(region: str, symbol: str, f: dict) -> str:
    """The sentence after the year's range when a business was split off inside that year; "" otherwise."""
    cut = parted_in_year(region, symbol, f.get("price_at"))
    if not cut:
        return ""
    return f" A business was split off on {_date(cut)}: prices before it are set level with that day's first price, so it isn't counted as a fall."


def price_chart_html(f: dict, region: str, symbol: str) -> str:
    """The share-price card: the change over the chosen range, the 1M / 6M / 1Y / 5Y switch, the chart's place (its height is
    kept, so nothing moves when it is drawn), the same facts as text, and the closes as a table. Only for a page whose price
    is a close (a last trade from a quote has no daily series behind it)."""
    if _num(f.get("price")) is None or not is_close(f) or not f.get("price_at"):
        return ""
    low, high = _num(f.get("low52")), _num(f.get("high52"))
    text = f"Last close {_money(f, f.get('price'))} on {_date(f.get('price_at'))}."
    if low is not None and high is not None:
        since = f" since listing on {_date(f['range_since'])}" if f.get("range_since") and _date(f["range_since"]) else " over the last 12 months"
        text += f" The share price traded between {_money(f, low)} and {_money(f, high)} (intraday){since}."
        text += _demerger_said(region, symbol, f)
    elif f.get("cut_on") and _date(f["cut_on"]):
        text += (f" Prices before {_date(f['cut_on'])} aren't shown: a business was split off that day, and that day's first price couldn't be read, "
                 "so there is no 12-month range.")
    src = f"/stocks/{region.lower()}/{quote(symbol, safe='')}/prices.json"
    buttons = "".join(f'<button type="button" data-r="{k}" aria-pressed="{"true" if k == "1y" else "false"}">{v}</button>'
                      for k, v in (("1m", "1M"), ("6m", "6M"), ("1y", "1Y"), ("5y", "5Y")))
    buttons += '<button type="button" data-r="all" aria-pressed="false" hidden>All</button>'
    return (f'<h2>Share price</h2><div class="card chart" data-chart data-src="{e(src)}" data-currency="{"USD" if region == "US" else "INR"}" data-price="{_num(f.get("price"))}" data-price-at="{e(str(f.get("price_at"))[:10])}">'
            f'<div class="chart-top"><p class="chg"><b data-change></b><span data-change-note class="muted small"></span></p>'
            f'<div class="seg" role="group" aria-label="Chart range" hidden>{buttons}</div></div>'
            '<div class="plot"><p class="plot-note muted small" data-status role="status">Prices load here as you scroll to them.</p>'
            '<div class="tip" hidden></div></div>'
            f'<p class="small muted" data-summary>{e(text)}</p><p class="small muted" data-adjust hidden></p>'
            '<p class="sr-only" aria-live="polite" data-live></p>'
            f'<noscript><p class="small muted">The chart needs JavaScript. The close and the 1-year range are above.</p></noscript></div>'
            f'<script src="/stocks/chart.js?v={CHART_JS_V}" defer></script>')


def nice_ticks(lo: float, hi: float, count: int = 4) -> list[float]:
    """Round axis values reaching from at or below `lo` to at or above `hi`: steps of 1, 2, 2.5 or 5 times a power of ten."""
    span = (hi - lo) or abs(hi) or 1.0
    raw = span / count
    p = 10 ** math.floor(math.log10(raw))
    step = next(m for m in (1, 2, 2.5, 5, 10) if raw / p <= m + 1e-9) * p
    first, last = math.floor(lo / step + 1e-9), math.ceil(hi / step - 1e-9)
    return [round(i * step, 10) for i in range(first, last + 1)]


def tick_digits(ticks: list[float]) -> int:
    """Decimals that write every axis value exactly: none for 0, 250 or 1,000, one for 2.5, two for 0.25. An axis of a small
    company's amounts (₹ crore under 10: ticks of 0.2 or 2.5) was labelled in whole numbers, so 0.6 and 0.8 both read "1" and
    2.5 read "2" (RC4-001)."""
    for d in range(5):
        if all(abs(t - round(t, d)) < 1e-9 for t in ticks):
            return d
    return 4


def _short_year(label: str) -> str:
    """"Mar 2026" as "Mar ’26": a column's label that fits five to a phone's width."""
    return re.sub(r"\s\d\d(\d\d)$", r" ’\1", label)


def bars_chart_html(f: dict, digits: int = 0) -> str:
    """Revenue and net profit by year as columns, from the years the page stores: HTML and CSS only, each year a focusable
    group whose figures show on hover or focus, and the table below says the same in numbers. One scale for both (the same
    unit), a baseline at zero, and a loss below it."""
    ys = [y for y in (f.get("years") or []) if _num(y.get("sales")) is not None or _num(y.get("profit")) is not None]
    if len(ys) < 2:
        return ""
    vals = [v for y in ys for v in (_num(y.get("sales")), _num(y.get("profit"))) if v is not None]
    top, bottom = max(max(vals), 0.0), min(min(vals), 0.0)
    ticks = nice_ticks(bottom, top, 4)
    hi, lo = ticks[-1], ticks[0]
    span = (hi - lo) or 1.0
    pct = lambda v: (v - lo) / span * 100             # noqa: E731  position from the plot's bottom, in percent
    num = lambda x: f"{x:.2f}".rstrip("0").rstrip(".")           # noqa: E731  a style value: "0", "33.33"
    at = lambda v: num(pct(v))                                    # noqa: E731
    td = tick_digits(ticks)
    # a loss's axis below zero reads −2,500 as the page's other negatives do, not -2,500 (LIVE2-017, seen live on RPOWER and BRK-B)
    grid = "".join(f'<i class="by-line" style="bottom:{at(t)}%"></i><span class="by-tick" style="bottom:{at(t)}%">{e(_true_minus(_amount(f, t, td)) if t else "0")}</span>'
                   for t in ticks)
    cols = []
    for y in ys:
        sales, profit = _num(y.get("sales")), _num(y.get("profit"))
        label = str(y.get("year") or "")
        said = ", ".join(x for x in (f"revenue {_amount(f, sales, digits)}" if sales is not None else "",
                                     f"net profit {_amount(f, profit, digits)}" if profit is not None else "") if x)
        bars = ""
        for cls, v in (("rev", sales), ("pro", profit)):
            if v is None:
                continue
            a, b = sorted((pct(0.0), pct(v)))
            bars += f'<i class="by-bar {cls}{" neg" if v < 0 else ""}" style="bottom:{num(a)}%;height:{num(max(b - a, 0.4))}%"></i>'
        cols.append(f'<div class="by-col" tabindex="0" role="img" aria-label="{e(label)}: {e(said)} ({e(f.get("unit") or "")})">{bars}'
                    f'<span class="by-tip"><b>{e(label)}</b>' + (f'<span class="k rev">Revenue</span> {e(_amount(f, sales, digits))}' if sales is not None else "")
                    + (f'<span class="k pro">Net profit</span> {e(_amount(f, profit, digits))}' if profit is not None else "")
                    + f'</span><span class="by-x">{e(_short_year(label))}</span></div>')
    return (f'<figure class="by" aria-label="Revenue and net profit by year, in {e(f.get("unit") or "")}">'
            '<div class="by-key"><span><i class="sw rev"></i>Revenue</span><span><i class="sw pro"></i>Net profit</span>'
            f'<span class="muted">{e(f.get("unit") or "")}</span></div>'
            f'<div class="by-plot">{grid}<div class="by-cols">{"".join(cols)}</div></div></figure>')


BASE_EFFECT_PCT = 50.0          # a three-year rate this steep says the first year was small: the words name that year's figure (RC4-015)


def growth_words(what: str, v, base: str | None = None) -> str | None:
    """"revenue grew 6.4% a year", "revenue fell 14.7% a year", "revenue was flat"; None without a figure. A rate of 50% a year or
    more names where it started ("net profit grew 213.2% a year, from ₹1,105 cr in Mar 2023"), so a small or one-off first year
    reads as the base it is (RC4-015: a merger year, a one-off profit)."""
    v = _num(v)
    if v is None:
        return None
    if abs(v) < 0.05:
        return f"{what} was flat"
    start = f", from {base}" if base and abs(v) >= BASE_EFFECT_PCT else ""
    return f"{what} {'grew' if v > 0 else 'fell'} {abs(v):,.1f}% a year{start}"


def _base_year(f: dict, ys: list[dict], key: str, digits: int) -> str | None:
    """The figure three years before the newest (the start of a three-year rate), "₹1,105 cr in Mar 2023"; None without one."""
    if len(ys) < 4:
        return None
    y = ys[-4]
    v = _num(y.get(key))
    return None if v is None else f"{_amount(f, v, digits)} in {y.get('year')}"


def _years_digits(f: dict) -> int:
    """One precision for the yearly amounts: two decimals when they are all small, so "2, 2, 2" doesn't sit beside 0.43."""
    return small_digits(*[y.get(k) for y in f.get("years") or [] for k in (("sales", "profit") if f.get("bank") else ("sales", "profit", "debt"))])


def quarter_bars_html(f: dict) -> str:
    """Revenue of each reported quarter as a bar with its change on a year before, the newest in blue (picture 83): columns on a computer, rows on
    a phone, HTML and CSS only. The Quarter by quarter part gives the same in figures. "" where that table has nothing."""
    qs = [q for q in (f.get("quarters") or []) if _num(q.get("sales")) is not None]
    if len(qs) < 2 or not _quarters(f):
        return ""
    top = max(max(_num(q["sales"]) for q in qs), 0.0) or 1.0
    digits = small_digits(*[q.get("sales") for q in qs])
    out = ""
    for i, q in enumerate(qs):
        v, yoy = _num(q["sales"]), _num(q.get("sales_yoy"))
        grew = "" if yoy is None else ("+" if yoy > 0 and abs(yoy) <= NOT_MEANINGFUL else "") + _true_minus(_pct(yoy))
        said = f"{q.get('quarter')}: revenue {_amount(f, v, digits)} ({f.get('unit') or ''})" + (f", {grew} on a year before" if grew else "")
        out += (f'<li title="{e(said)}"{" class=now" if i == len(qs) - 1 else ""}><span class="qb-v">{e(grew) or "–"}</span><span class="qb-t"><i style="--v:{max(v, 0) / top * 100:.4g}%"></i></span>'
                f'<span class="qb-x">{e(_short_year(str(q.get("quarter") or "")))}</span><span class="sr-only">{e(said)}</span></li>')
    return f'<p class="small muted qb-say">Each figure is the change on the same {half_years.word(half_years.per(f))} a year before.</p><ol class="qb">{out}</ol>'


def _table(f: dict) -> str:
    ys = f.get("years") or []
    if not ys:
        return ""
    g = f.get("growth") or {}
    whole = f.get("region") == "IN" and _whole([y.get("opm") for y in ys])
    digits = _years_digits(f)
    rows = [("Revenue", "sales", lambda v: _amount(f, v, digits)), ("Net profit", "profit", lambda v: _amount(f, v, digits))]
    if not f.get("bank"):
        rows += [("EBITDA margin", "opm", lambda v: _pct(v, whole)), ("Borrowings", "debt", lambda v: _amount(f, v, digits))]
    head = "".join(f"<th>{e(str(y.get('year') or ''))}</th>" for y in ys)
    body = "".join(f"<tr><td>{label}</td>" + "".join(f"<td>{fmt(y.get(k))}</td>" for y in ys) + "</tr>"
                   for label, k, fmt in rows if any(_num(y.get(k)) is not None for y in ys))
    growth = [w for w in (growth_words("revenue", g.get("sales_cagr_3y"), _base_year(f, ys, "sales", digits)),
                          growth_words("net profit", g.get("profit_cagr_3y"), _base_year(f, ys, "profit", digits))) if w]
    # conv133 (LIVE23C-006): the key figures' net profit is the last 12 months; this table's columns are reported years: said, so two profit numbers read as two periods
    periods = " Each column is a reported year (the year to that month); the key figures' net profit is the last 12 months, so it differs from the newest year here." if f.get("profit_ttm") is not None else ""
    note = f'<p class="small muted">{e(f.get("unit") or "")}{". Over three years, compounded: " + ", ".join(growth) if growth else ""}.{e(periods)}</p>'
    cue = '<p class="scroll-cue" aria-hidden="true">Newest year on the right. Swipe for earlier years →</p>' if len(ys) > 2 else ""
    return (f'<h2>Revenue and profit</h2><div class="card">{cue}<div class="tbl fin" tabindex="0" role="region" aria-label="Revenue and profit by year">'
            f'<table><tr><th scope="col">Year</th>{head}</tr>{body}</table></div>{note}{_why_blank(f)}</div>')


def _why_blank(f: dict) -> str:
    """Release 261: the reason a figure of the yearly or quarterly table is not shown, in the words the page keeps for it; "" for a page with none left out."""
    said = f.get("currency_note") if any(f.get(k) for k in ("sales_below_nil", "sales_in_part", "sales_two_ways", "stated_apart", "years_apart", "scale_left_out", "refigured")) else None
    return f'<p class="small muted" data-why-blank>{e(str(said))}</p>' if said else ""


def _quarters(f: dict) -> str:
    """ux128 (C21-6, the strategist: "a Screener user wants the last quarters and the peers on the page, not only five years"): the last
    reported quarters, newest on the right like the yearly table: revenue, net profit and revenue against the same quarter a year before,
    as stored. Nothing when fewer than two quarters have a figure, or when the newest quarter ended long before the price (an old one is
    not "the last quarters")."""
    qs = [q for q in (f.get("quarters") or []) if _num(q.get("sales")) is not None or _num(q.get("profit")) is not None]
    if len(qs) < 2 or f.get("region") == "US" and not f.get("unit"):
        return ""
    digits = small_digits(*[q.get(k) for q in qs for k in ("sales", "profit")])
    rows = [("Revenue", "sales", lambda v: _amount(f, v, digits)), ("Net profit", "profit", lambda v: _amount(f, v, digits)),
            ("Revenue vs a year before", "sales_yoy", lambda v: "–" if _num(v) is None else _pct(v))]
    head = "".join(f"<th>{e(str(q.get('quarter') or ''))}</th>" for q in qs)
    body = "".join(f"<tr><td>{label}</td>" + "".join(f"<td>{fmt(q.get(k))}</td>" for q in qs) + "</tr>"
                   for label, k, fmt in rows if any(_num(q.get(k)) is not None for q in qs))
    per = half_years.word(half_years.per(f))
    # the row's name is short so a phone shows a quarter beside it; the note says it in full
    yoy = f" Last row: Revenue against the same {per} a year before." if any(_num(q.get("sales_yoy")) is not None for q in qs) else ""
    from .profit_words import quarter_note
    whose = (" " + quarter_note(str(f.get("region") or ""), f.get("basis"))).rstrip()
    return (f'<h2>Last {per}s</h2><div class="card" data-quarters><div class="tbl qtr" tabindex="0" role="region" aria-label="Revenue and profit by {per}">'
            f'<table><tr><th scope="col">{per.capitalize()}</th>{head}</tr>{body}</table></div>'
            f'<p class="small muted">{e(f.get("unit") or "")}, as the company reported each {per}. Newest on the right.{yoy}{e(whose)}</p></div>')


def _peer_table(f: dict, region: str, symbol: str, sec: dict) -> str:
    """ux128 (C21-6): the company and the first peers' list side by side, market value and P/E as each one's own page shows them (the screens'
    index holds those figures), so a reader compares without opening six pages. Only peers the index has a value for; nothing under two."""
    by = {r.get("symbol"): r for r in _sized(region)}
    cur = "USD" if region == "US" else "INR"
    tidy = proper_name if region == "US" else (lambda n: n)

    def cells(cap, pe):
        g = {"region": region, "currency": cur, "market_cap": cap}
        return cap_text(g), ("–" if _num(pe) is None or _num(pe) <= 0 else _fmt(pe, 1))
    own = cells(f.get("market_cap"), shown_pe(f)) if shown_cap(f) is not None else None
    n = 0
    shown: set = set()
    lines: list[tuple[float, str, str, bool]] = []           # (market value, the name's cell, the figures' cells, this company)
    if own:
        lines.append((_num(shown_cap(f)) or 0, f'<strong>{e(str(f.get("name") or symbol))}</strong> <span class="muted small">{e(symbol)}</span>', f"<td>{own[0]}</td><td>{own[1]}</td>", True))
    for sym, nm in sec["rows"]:
        r = by.get(sym)
        if not r:
            continue
        cap, pe = cells(_row_cap(region, r), r.get("pe"))
        if cap == "–":
            continue
        lines.append((_num(_row_cap(region, r)) or 0, f'{linked(region, sym, e(tidy(nm)))} <span class="muted small">{e(sym)}</span>', f"<td>{cap}</td><td>{pe}</td>", False))
        shown.add(sym)
        n += 1
        if n >= 6:
            break
    if n < 2:
        return ""
    sec["in_table"] = shown           # the buttons under it are the others: the same five stood in both (Release 236)
    # (30 Dec 2026, the approved picture 110) each company's market value is a bar in its own row, the largest first; the circles that drew the same figures
    # a second time are gone
    top = max(v for v, *_ in lines) or 1
    trs = "".join(f'<tr{" class=self" if mine else ""}><td>{who}</td><td class="pb" aria-hidden="true"><span class="kb-track"><u style="--v:{max(v, 0) / top * 100:.4g}%"></u></span></td>{cells_}</tr>'
                  for v, who, cells_, mine in sorted(lines, key=lambda x: -x[0]))
    return (f'<div class="tbl peers" tabindex="0" role="region" aria-label="This company beside its peers" data-peer-table><table><tr><th scope="col">Company</th>'
            f'<th class="pb" aria-hidden="true"></th><th scope="col">Market value</th><th scope="col">P/E</th></tr>{trs}</table></div>')


def surveillance_html(flags: list[dict]) -> str:
    """The stock's exchange surveillance flags as small badges, each opening to what the exchange's measure is and
    the date of the list. The badge's colours are the page's theme tokens, so it reads in dark mode too (R8V-009: a
    fixed dark amber on the dark card was 2.37:1). A heading like the page's other sections, and no grey paragraph of its own:
    that the measures are facts about trading rules, not a view, is said inside each flag when it is opened (VR6-002)."""
    if not flags:
        return ""
    items = "".join(
        f'<details class="surv"><summary><span class="badge">{e(f["short"])}</span> {e(f["label"])}</summary>'
        f'<p class="small">{e(f["text"])}'
        f'{" List as of " + e(_date(f["as_of"])) + "." if f.get("as_of") else ""}'
        " From the exchange's published surveillance lists: a measure the exchange applies for a time. It is a fact about trading rules, not a view on the company.</p></details>"
        for f in flags)
    return f'<h2>Exchange surveillance</h2><div class="card" data-surveillance>{items}</div>'


def with_surveillance(page: str, flags: list[dict]) -> str:
    """A stored page with today's surveillance flags added (the lists change daily; the page is kept until the next close).
    They come after the name, the price, the chart and the key figures, before the sections of detail (VR6-002: a heading and a
    grey explanation sat between the price and the chart)."""
    block = surveillance_html(flags)
    if not block:
        return page
    for anchor in ('<section class="bhs"', '<h2>Price trend</h2>', '<h2>Revenue and profit</h2>', '<h2>Recent filings</h2>', '<h2>Questions about', '<div class="card"><h2>Go further',
                   '<h2>About '):
        i = page.find(anchor)
        if i >= 0:
            return page[:i] + f'<section class="kb-card">{block}</section>' + page[i:]
    return page


def with_ref(page: str, code: str) -> str:
    """A page whose links into the app (sign up, test, deep dive) carry an invite code, for someone who arrived from
    a shared card. Links to other company pages and the /stocks list, and the canonical address, stay as they are."""
    site = re.escape(settings.PUBLIC_SITE_URL)

    def add(m):
        return f'{m.group(1)}{m.group(2)}{"&amp;" if "?" in m.group(2) else "?"}ref={code}"'
    return re.sub(rf'(<a [^>]*?href=")({site}/(?!stocks(?:/|"))[^"#]*)"', add, page)


def other_market(region: str | None, symbol: str) -> str | None:
    """A line saying the symbol is a company in the other market, with the link to its page ("AAPL is listed in the US: Apple Inc. (AAPL)"),
    or None (LIVE2-001: /stocks/in/AAPL and /stocks/us/TCS left the visitor to retype)."""
    if region not in ("IN", "US") or not symbol:
        return None
    other = "US" if region == "IN" else "IN"
    try:
        hit = find(other, symbol)
    except Exception:
        return None
    if not hit:
        return None
    sym, co = hit
    name = proper_name(co.get("name")) if other == "US" else co.get("name")
    where = "the US" if other == "US" else "India"
    return (f'<p><b>{e(symbol.upper()[:40])}</b> is listed in {where}: <a href="{e(path(other, sym))}">{e(name or sym)} ({e(sym)})</a></p>')


def not_found(region: str | None, symbol: str) -> str:
    """No company page for this symbol: say what it is when it's plainly a fund or an index (and where it can be
    charted and tested), say where it is a company when it is one in the other market, and offer the company search."""
    s = (symbol or "")[:40]
    kind = not_a_company(region, s)
    if kind:
        return _not_company_page(region, s, kind)
    site = settings.PUBLIC_SITE_URL
    title = page_title("Company not found")
    body = (f"<h1>No company page for {e(s)}</h1>" + (other_market(region, s) or "")
            + '<p class="muted">Check the symbol, or find the company by its name.</p>' + _find_form(region, s))
    return _page(_head(title, "No listed company has that symbol.", site + "/stocks", robots="noindex,follow"), None, body)


def article_gone() -> str:
    """A news link (news_links) whose article can't be found any more."""
    site = settings.PUBLIC_SITE_URL
    body = ("<h1>This article can't be opened</h1>"
            '<p class="muted">Its publisher may have moved it or taken it down. The company\'s page has the newest headlines.</p>' + _find_form(None))
    return _page(_head(page_title("Article not available"), "This news link no longer opens.", site + "/stocks", robots="noindex,follow"), None, body)


BUSY_REFRESH = 30          # seconds before a "being prepared" page asks again by itself


def busy_page(region: str | None, symbol: str, name: str | None = None) -> str:
    """A company page that is still being built: a page a visitor from a search engine can read, which loads itself
    again shortly (R7O-009: a cold page answered with raw JSON). Sent with 503 and Retry-After, and kept out of
    search results."""
    site = settings.PUBLIC_SITE_URL
    s = (symbol or "")[:40].upper()
    who = f"{e(name)} ({e(s)})" if name else e(s)
    path = f"/stocks/{(region or 'IN').lower()}/{quote(s, safe='')}"
    head = _head(page_title(f"{s}: being prepared"), "This company's page is being prepared.", site + path,
                 extra=f'<meta http-equiv="refresh" content="{BUSY_REFRESH}">', robots="noindex,follow")
    body = (f"<h1>{who}: this page is being prepared</h1>"
            f'<p class="muted">StratLab is gathering this company\'s reported numbers and prices. The page loads by itself '
            f'in about {BUSY_REFRESH} seconds; if it doesn\'t, <a href="{e(path)}">open it again</a> in a minute or two.</p>'
            + _find_form(region))
    return _page(head, None, body)


# seo172: sent with list_busy_page, while the list of companies can't be read whole: asked again shortly, never kept by a cache
LIST_BUSY_HEADERS = {"Retry-After": "120", "Cache-Control": "no-store"}


def list_busy_page(region: str | None, symbol: str) -> str:
    """A company's address while the list of companies can't be read whole (seo172): not "no company page", which a search engine takes
    as the page gone, but a page that says so and loads itself again. Sent with 503 and LIST_BUSY_HEADERS, kept out of search results."""
    site = settings.PUBLIC_SITE_URL
    s = (symbol or "")[:40].upper()
    path = f"/stocks/{(region or 'IN').lower()}" + (f"/{quote(s, safe='')}" if s else "")
    head = _head(page_title(f"{s or 'Company pages'}: briefly unavailable"), "Company pages are briefly unavailable.", site + path,
                 extra=f'<meta http-equiv="refresh" content="{BUSY_REFRESH * 2}">', robots="noindex,follow")
    body = (f"<h1>{e(s) + ': this' if s else 'This'} page is briefly unavailable</h1>"
            f'<p class="muted">StratLab can\'t read its list of companies right now. The page loads by itself in about a minute; if it '
            f'doesn\'t, <a href="{e(path)}">open it again</a> in a few minutes.</p>' + _find_form(region))
    return _page(head, None, body)


def _not_company_page(region: str | None, symbol: str, kind: str) -> str:
    """A fund, an exchange-traded note or an index: what it is, and where it can be charted and tested."""
    site = settings.PUBLIC_SITE_URL
    s = symbol.upper()
    market = "US" if region == "US" else "IN"
    app = f"{site}/research/{market}/{quote(s, safe='')}"
    title = page_title(f"{s} is {kind}")
    body = (f"<h1>{e(s)} is {e(kind)}</h1>"
            f'<p>Public pages here cover listed companies, with their reported results. {e(s)} isn\'t a company, so it '
            f"has no page of its own. Inside StratLab you can chart it and test a trading idea on its prices.</p>"
            f'<div class="ctas"><a class="btn" href="{e(app)}">Open {e(s)} in StratLab</a>'
            f'<a class="btn ghost" href="/stocks">Find a company</a></div>')
    return _page(_head(title, "No listed company has that symbol.", site + "/stocks", robots="noindex,follow"), app, body)


SEARCH_SHOWN = 30


def index_page(region: str | None, q: str = "") -> str:
    """/stocks: find a company by name or symbol, and the largest companies in each market."""
    site = settings.PUBLIC_SITE_URL
    q = (q or "").strip()[:40]
    regions = [region] if region else ["IN", "US"]
    # a market's own page says its market: "Companies" with "India and the US" under it, above a list of India only, said two things (VR4-002)
    heading = {"IN": "Companies listed in India", "US": "Companies listed in the US"}.get(region or "", "Companies")
    # site89b (honest coverage counts): "Every company listed in India (NSE and BSE)" while listed companies such as Bodhtree Consulting
    # and Starcom Information Technology, on the IT services theme's list, had no page (404): the number of companies that have a page
    n = {r: len(companies(r)) for r in regions}
    where = (f"{n['IN']:,} companies listed in India (NSE and BSE)" if region == "IN" else f"{n['US']:,} companies listed in the US" if region == "US"
             else f"{n['IN']:,} companies listed in India (NSE and BSE) and {n['US']:,} in the US")
    body = [f'<h1>{heading}</h1><p class="muted">{where}, each with a page: its last close, '
            "reported results, margins, debt and recent filings. Facts, not advice.</p>", _find_form(region, q)]
    crumbs = ld = ""
    if region and not q:
        crumbs, ld = _crumbs([("Companies", "/stocks"), ("India" if region == "IN" else "US", f"/stocks/{region.lower()}")])
        body.insert(0, crumbs)
    elif not q:
        # /stocks itself had no structured data (LIVE1A-066): its place in the site, as the market pages have theirs
        ld = _crumbs([("Companies", "/stocks")])[1]
    if q:
        for r in regions:
            got = search(r, q, SEARCH_SHOWN + 1)
            more, got = len(got) > SEARCH_SHOWN, got[:SEARCH_SHOWN]
            label = "India" if r == "IN" else "US"
            # a list cut at its length says so: "the first 30 matches", never "30 matches" (R6V-015)
            count = f"the first {len(got)} matches" if more else f"{len(got)} {'match' if len(got) == 1 else 'matches'}"
            body.append(f"<h2>{label}: {count} for “{e(q)}”</h2>"
                        + (_links(r.lower(), got) if got else '<p class="muted">None. Try part of the name, or the symbol.</p>')
                        + ('<p class="small muted">More companies match. Type more of the name or the symbol to narrow it down.</p>' if more else ""))
        if region and not re.search(r"\s", q):
            body.insert(2, other_market(region, q) or "")        # one market asked for, the symbol is a company in the other (LIVE2-001)
    else:
        for r in regions:
            big, ranked = largest(r)
            if big:
                # (not `where`: this loop used to overwrite the page's own `where`, so /stocks' description read "listed in US", LIVE1A-065)
                place = "India" if r == "IN" else "US"
                head = (f"{place}: the largest companies" if ranked else f"{place}: some of the companies")
                cap = ('<p class="small muted">By market value, among companies whose value passed StratLab\'s checks against '
                       "their reported figures. Funds and notes are left out.</p>" if ranked else "")
                body.append(f"<h2>{head}</h2>{cap}{_links(r.lower(), big)}")
            body.append(az_nav(r))                    # SEO-1: every company a click or two from here
            if r == "IN":                             # seo208: India's daily market pages and IPOs, from its hub
                body.append('<h2>India: market data today</h2><nav class="links" aria-label="Indian market data" data-market-data>'
                            + "".join(f'<a href="{h}">{t}</a>' for h, t in MARKET_LINKS) + "</nav>")
    canonical = site + (f"/stocks/{region.lower()}" if region else "/stocks")
    return _page(_head({"IN": page_title("Companies: India"), "US": page_title("Companies: US")}.get(region or "", page_title("Companies: India and US")),
                       f"Find a company among the {where.replace(' (NSE and BSE)', '')}: price, results, "
                       "margins, debt and filings, from reported data.", canonical, ld, robots="noindex,follow" if q else "index,follow"),
                 None, "".join(body))


# ---------- company directories: A-Z and by index, so every page is a few links from the home page (SEO-1) ----------
# Google found the sitemaps' addresses and judged 13,131 of them not worth crawling yet, partly because almost nothing linked to
# them. These pages link every company that has a page: /stocks/in/browse/s (companies by the first letter of their name, in
# pages of DIR_PAGE links) and /stocks/in/index/nifty-50 (an index's members), from /stocks, the exchange pages, the home page
# and each company's own page. Built from the list the app already holds (companies) and the stored pages' marks (listable),
# never from the data sources, and kept as lists of symbols: a few hundred KB for both markets.
DIR_PAGE = 400                  # company links on one directory page
# Release 266: an index's list whole on one page. People come to these pages for the whole list, and found names alone, 400 to
# a page: now every member, each with its sector and market value, and the list as a file
INDEX_PAGE = 600
DIR_FRESH = 3600                # a built directory is kept this long (the companies list itself is kept an hour)
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
OTHER = "0-9"                   # names that start with a digit or with nothing a Latin letter can stand for
MIN_INDEX = 10                  # an index list with fewer pages than this is a broken read, not shown
# {region: [(address part, name, where the app keeps its members, key)]}; an index the app holds no members for is not listed
INDEX_LISTS = {
    "IN": [("nifty-50", "NIFTY 50", "preset", "nifty50"), ("nifty-bank", "NIFTY Bank", "preset", "banknifty"),
           ("nifty-500", "NIFTY 500", "breadth", "nifty500"), ("nifty-midcap-150", "NIFTY Midcap 150", "breadth", "midcap150"),
           ("nifty-smallcap-250", "NIFTY Smallcap 250", "breadth", "smallcap250")],
    "US": [("sp-500", "S&P 500", "sp500", "sp500")],
}
_dir: dict[str, tuple[float, object, dict]] = {}          # {region: (built at, the companies list it was built from, directory)}
_dir_index: dict[str, tuple[float, object, dict]] = {}    # {region: (built at, companies list, {address part: (name, [page symbols], as of)})}
_dir_lock = threading.Lock()


def _fold(name) -> str:
    """A name as it sorts in the directory: lower case, accents dropped, without leading punctuation ("3M" and "&Co" aside)."""
    t = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"^[^a-z0-9]+", "", t)


def letter_of(name) -> str:
    """The directory page a name belongs on: its first letter, or OTHER."""
    first = _fold(name)[:1]
    return first.upper() if first.isalpha() else OTHER


def label_of(region: str, symbol: str, co: dict | None = None) -> str:
    """A company's name as the directory lists and sorts it: tidy case for US filings' capitals, the symbol for a company
    with no name."""
    co = co if co is not None else companies(region).get(symbol) or {}
    name = reporting_name(region, symbol) or co.get("name")          # e77: a holding company's listing by its reporting registrant's name
    return str((proper_name(name, symbol) if region == "US" else tidy_in_name(name)) or symbol)


def directory(region: str) -> dict:
    """{"order": every company that is listed, A to Z by name, "pos": {symbol: index in order}, "start": {letter: its first
    index in order}, "count": {letter: companies}}. The companies are those whose page is in the sitemap (listable), so the
    directory never links a page that is kept out of search results."""
    cos = companies(region)
    with _dir_lock:
        hit = _dir.get(region)
        if hit and hit[1] is cos and time.time() - hit[0] < DIR_FRESH:
            return hit[2]
    known = listing(region)
    keyed = sorted((_fold(label_of(region, s, v)), s) for s, v in cos.items() if listable(region, s, known))
    order = [s for _, s in keyed]
    start: dict[str, int] = {}
    count: dict[str, int] = {}
    for i, (key, _s) in enumerate(keyed):
        letter = key[:1].upper() if key[:1].isalpha() else OTHER
        start.setdefault(letter, i)
        count[letter] = count.get(letter, 0) + 1
    out = {"order": order, "pos": {s: i for i, s in enumerate(order)}, "start": start, "count": count}
    with _dir_lock:
        _dir[region] = (time.time(), cos, out)
    return out


def _members(region: str, kind: str, key: str) -> tuple[list[str], str | None]:
    """(member symbols, the day the list is of) of an index list, from what the app already keeps: the ready-made group, the
    breadth run's last good list, or the committed S&P 500 list. Nothing is fetched."""
    if kind == "preset":
        p = universes.current(next(q for q in universes.PRESETS[region] if q["id"] == key))
        return list(p["symbols"]), p.get("as_of")
    if kind == "breadth":
        from . import breadth
        got = db.json_value(db.get_setting(breadth.MEMBERS_KEY + key), [])
        return [s for s in got if isinstance(s, str)], None
    doc = universes.sp500_doc()
    return [r[0] for r in doc["rows"]], doc.get("as_of")


def index_lists(region: str) -> dict[str, tuple[str, list[str], str | None]]:
    """{address part: (name, page symbols A to Z by name, as of)} for each index list of the market with enough listed
    companies (MIN_INDEX)."""
    cos = companies(region)
    with _dir_lock:
        hit = _dir_index.get(region)
        if hit and hit[1] is cos and time.time() - hit[0] < DIR_FRESH:
            return hit[2]
    known = listing(region)
    out = {}
    for slug, name, kind, key in INDEX_LISTS.get(region, []):
        try:
            syms, as_of = _members(region, kind, key)
        except Exception as ex:                  # storage down, or no list yet: the index is left out for now
            print("stock directory: members of", name, str(ex)[:120])
            continue
        pages = {}
        for s in syms:
            hit_ = find(region, str(s))
            if hit_ and listable(region, hit_[0], known):
                pages[hit_[0]] = _fold(label_of(region, hit_[0], hit_[1]))
        if len(pages) >= MIN_INDEX:
            out[slug] = (name, sorted(pages, key=lambda s: (pages[s], s)), as_of)
    with _dir_lock:
        _dir_index[region] = (time.time(), cos, out)
    return out


def letter_path(region: str, letter: str, page: int = 1) -> str:
    return f"/stocks/{region.lower()}/browse/{letter.lower()}" + (f"/{page}" if page > 1 else "")


def index_path(region: str, slug: str, page: int = 1) -> str:
    return f"/stocks/{region.lower()}/index/{slug}" + (f"/{page}" if page > 1 else "")


def pages_of(n: int, size: int = DIR_PAGE) -> int:
    return max(1, -(-n // size))


def _crumbs(trail: list[tuple[str, str]]) -> tuple[str, str]:
    """(the visible breadcrumb line, its BreadcrumbList JSON-LD) for [(name, address)]; the last is the page itself."""
    site = settings.PUBLIC_SITE_URL
    line = " › ".join(f'<a href="{e(a)}">{e(n)}</a>' for n, a in trail[:-1]) + (" › " if len(trail) > 1 else "") + e(trail[-1][0])
    ld = _ld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": a if a.startswith("http") else site + a}
        for i, (n, a) in enumerate([("StratLab", site + "/")] + trail)]})
    return f'<p class="small muted" data-crumbs>{line}</p>', ld


def _pager(base, pages: int, page: int) -> str:
    """Links to the other pages of a long list: `base(n)` is page n's address."""
    if pages <= 1:
        return ""
    items = "".join((f'<a href="{e(base(n))}" aria-current="page">{n}</a>' if n == page
                     else f'<a href="{e(base(n))}">{n}</a>') for n in range(1, pages + 1))
    return f'<nav class="links" aria-label="Pages" data-pager>{items}</nav>'


def index_links(region: str) -> str:
    """The market's index lists as links, or nothing when the app holds no members for any."""
    idx = index_lists(region)
    if not idx:
        return ""
    where = "India" if region == "IN" else "US"
    return (f'<h2>{where} companies by index</h2><nav class="links" aria-label="{where} index lists" data-by-index>'
            + "".join(f'<a href="{index_path(region, slug)}">{e(name)}</a>' for slug, (name, _s, _d) in idx.items()) + "</nav>")


def _az_cols(n: int, widest: int) -> int:
    """How many columns of 44px letter boxes (at most `widest`) leave the last row of `n` letters nearest to full: 26 letters are 7, 7, 7 and 5 in
    seven columns, not 6, 6, 6, 6 and 2 in six (VR7-003). The wider is taken when two fill the same."""
    return max(range(max(2, widest - 2), widest + 1), key=lambda c: ((n % c or c) / c, c)) if n > widest else max(n, 1)


def _az_style(n: int) -> str:
    """The columns as two attributes (the page's body carries no inline style): data-c7 for a screen 375px and wider, data-c6 for a narrower one."""
    return f' data-c7="{_az_cols(n, 7)}" data-c6="{_az_cols(n, 6)}" data-cd="{max(13, -(-n // 2))}"'


def az_nav(region: str) -> str:
    """The market's A-Z letters (those with companies) and its index lists, as links: on /stocks, the exchange pages and the
    letter pages."""
    d = directory(region)
    where = "India" if region == "IN" else "US"
    letters = "".join(f'<a href="{letter_path(region, L)}">{"0–9" if L == OTHER else L}</a>' for L in [*LETTERS, OTHER] if d["count"].get(L))
    n = sum(1 for L in [*LETTERS, OTHER] if d["count"].get(L))
    out = f'<h2>Browse {where} companies A to Z</h2><nav class="links" aria-label="{where} companies by first letter" data-az{_az_style(n)}>{letters}</nav>' if letters else ""
    # seo102: a long letter's later pages linked here too, so every company page is three links from the home page (home, /stocks, its
    # letter page), not four (live: 10 of the 72 directory pages were reached only through page 1's pager)
    more = [(L, k) for L in [*LETTERS, OTHER] for k in range(2, pages_of(d["count"].get(L, 0)) + 1) if d["count"].get(L)]
    if more:
        out += (f'<p class="small muted" data-az-more>Letters with more than one page of {where} companies, page by page:</p>'
                f'<nav class="links" aria-label="Later pages of {where} letters">'
                + "".join(f'<a href="{letter_path(region, L, k)}">{"0–9" if L == OTHER else L}, page {k}</a>' for L, k in more) + "</nav>")
    return out + index_links(region)


def _span_text(region: str, syms: list[str]) -> str:
    """"from Sagar Cements Ltd to Szabo Ltd" for a list of page symbols, or "" for none."""
    if not syms:
        return ""
    first, last = (label_of(region, syms[0]), label_of(region, syms[-1]))
    return f"from {first} to {last}" if first != last else f"({first})"


def letter_page(region: str, letter: str, page: int = 1) -> str | None:
    """/stocks/in/browse/s and its later pages: the companies whose name starts with the letter, A to Z, each linked. None
    for a letter with no companies or a page past the last."""
    letter = letter.upper()
    d = directory(region)
    n = d["count"].get(letter, 0)
    if not n or page < 1 or page > pages_of(n):
        return None
    site = settings.PUBLIC_SITE_URL
    where = "India" if region == "IN" else "US"
    # VR6-021: "listed in US (the US)": the US has no exchange to name in brackets (India's two are named)
    place = "India (NSE and BSE)" if region == "IN" else "the US"
    show = "0–9" if letter == OTHER else letter
    syms = d["order"][d["start"][letter]:d["start"][letter] + n][(page - 1) * DIR_PAGE:page * DIR_PAGE]
    pages = pages_of(n)
    of = f", page {page} of {pages}" if pages > 1 else ""
    what = "starting with a digit or a symbol" if letter == OTHER else f"starting with {letter}"
    title = page_title(f"{where} listed companies {what}{of}")
    desc = (f"{n:,} companies listed in {place} {what}{of}, {_span_text(region, syms)}. Each links to its price, "
            "results and filings.")
    if len(desc) > DESCRIPTION_MAX:
        desc = f"{n:,} companies listed in {where} {what}{of}. Each links to its price, results and filings."
    canonical = site + letter_path(region, letter, page)
    crumbs, ld = _crumbs([("Companies", "/stocks"), (where, f"/stocks/{region.lower()}"), (f"A to Z: {show}", letter_path(region, letter, page))])
    body = (f"{crumbs}<h1>{where} companies {e(what)}</h1>"
            f'<p class="muted">{n:,} companies listed in {place} {e(what)}{e(of)}, A to Z by name. Each links to its price, '
            "reported results and recent filings. Facts, not advice.</p>"
            f'<nav class="links" aria-label="Letters" data-az{_az_style(sum(1 for L in [*LETTERS, OTHER] if d["count"].get(L)))}>' + "".join(
                f'<a href="{letter_path(region, L)}"' + (' aria-current="page"' if L == letter else "") + f'>{"0–9" if L == OTHER else L}</a>'
                for L in [*LETTERS, OTHER] if d["count"].get(L)) + "</nav>"
            + _dir_list(region, syms)
            + _pager(lambda k: letter_path(region, letter, k), pages, page)
            + index_links(region))
    return _page(_head(title, desc, canonical, ld), None, body)


def _dir_list(region: str, syms: list[str], more: dict[str, str] | None = None) -> str:
    """A directory page's companies: name, then the symbol, one link each, in the order given; `more`: a line under a company's name."""
    cos = companies(region)
    tidy = (lambda s: label_of(region, s, cos.get(s)))
    # VR5-009: a list of bare symbols (no company name to show) went one per row on a phone, a 58px box each for "AARTIIND": two across
    short = " data-short" if syms and all(len(tidy(s)) <= 14 for s in syms) else ""
    return f'<ul class="dir" data-companies{short}>' + "".join(
        f'<li><a href="{e(path(region, s))}">{e(tidy(s))}</a>' + ("" if tidy(s) == s else f' <span class="muted small">{e(s)}</span>')
        + (f'<span class="muted small" data-more>{e(more[s])}</span>' if more and more.get(s) else "") + "</li>"
        for s in syms) + "</ul>"


def _index_facts(region: str, syms: list[str]) -> dict[str, dict]:
    """{symbol: {"sector", "cap" (a number), "cap_text"}} of an index's members, from the screens' index: what each one's own page shows. A member the
    index has no row for, or whose value failed its checks, is left without, never guessed."""
    cur, want, out = ("USD" if region == "US" else "INR"), set(syms), {}
    for r in _sized(region) or []:
        s = r.get("symbol")
        if s not in want or s in out:
            continue
        cap = _num(_row_cap(region, r))
        text = cap_text({"region": region, "currency": cur, "market_cap": cap}) if cap else "–"
        out[s] = {"sector": str(r.get("sector") or ""), "cap": cap if text != "–" else None, "cap_text": "" if text == "–" else text}
    return out


def _index_top(region: str, name: str, syms: list[str], facts: dict[str, dict]) -> str:
    """Over an index's list: its ten largest members as bars, and how many of them each sector has. Empty when too few have a value or a sector."""
    cos = companies(region)
    big = sorted((s for s in syms if (facts.get(s) or {}).get("cap")), key=lambda s: -facts[s]["cap"])
    out = ""
    if len(big) >= max(10, len(syms) * 0.8):              # "the largest" only when nearly all of them have a value to rank by
        top = facts[big[0]]["cap"]
        out += (f'<h2>The 10 largest in the {e(name)}</h2><div class="tbl peers" tabindex="0" role="region" aria-label="The 10 largest by market value" data-index-top>'
                '<table><tr><th scope="col">Company</th><th class="pb" aria-hidden="true"></th><th scope="col">Market value</th></tr>'
                + "".join(f'<tr><td>{linked(region, s, e(label_of(region, s, cos.get(s))))} <span class="muted small">{e(s)}</span>'
                          + (f'<br><span class="muted small">{e(facts[s]["sector"])}</span>' if facts[s]["sector"] else "") + "</td>"
                          f'<td class="pb" aria-hidden="true"><span class="kb-track"><u style="--v:{facts[s]["cap"] / top * 100:.4g}%"></u></span></td>'
                          f'<td>{e(facts[s]["cap_text"])}</td></tr>' for s in big[:10]) + "</table></div>")
    n: dict[str, int] = {}
    for s in syms:
        k = (facts.get(s) or {}).get("sector")
        if k:
            n[k] = n.get(k, 0) + 1
    if sum(n.values()) >= len(syms) * 0.8 and len(n) > 1:
        rows = sorted(n.items(), key=lambda x: (-x[1], x[0]))
        out += (f'<h2>Companies by sector</h2><div class="tbl peers" tabindex="0" role="region" aria-label="Companies by sector" data-index-sectors><table>'
                '<tr><th scope="col">Sector</th><th class="pb" aria-hidden="true"></th><th scope="col">Companies</th></tr>'
                + "".join(f'<tr><td>{e(k)}</td><td class="pb" aria-hidden="true"><span class="kb-track"><u style="--v:{v / rows[0][1] * 100:.4g}%"></u></span></td><td>{v}</td></tr>'
                          for k, v in rows) + "</table></div>")
    return out


def index_csv(region: str, slug: str) -> tuple[str, str] | None:
    """(file name, text) of an index's members as a file: name, symbol, sector and the company's page. None when the app holds no list."""
    import csv
    import io
    got = index_lists(region).get(slug)
    if not got:
        return None
    _name, syms, _as_of = got
    facts, cos, f = _index_facts(region, syms), companies(region), io.StringIO()
    w = csv.writer(f)
    w.writerow(["Company", "Symbol", "Sector", "Page"])
    for s in syms:
        w.writerow([label_of(region, s, cos.get(s)), s, (facts.get(s) or {}).get("sector") or "", settings.PUBLIC_SITE_URL + path(region, s)])
    return f"{slug}-companies.csv", f.getvalue()


def index_page_of_list(region: str, slug: str, page: int = 1) -> str | None:
    """/stocks/in/index/nifty-50: the index's members that have a page, A to Z by name. None when the app holds no list for it."""
    got = index_lists(region).get(slug)
    if not got:
        return None
    name, syms, as_of = got
    pages = pages_of(len(syms), INDEX_PAGE)
    if page < 1 or page > pages:
        return None
    site = settings.PUBLIC_SITE_URL
    where = "India" if region == "IN" else "US"
    of = f", page {page} of {pages}" if pages > 1 else ""
    when = f" The list is as of {_date(as_of) or as_of}." if as_of else ""
    shown = syms[(page - 1) * INDEX_PAGE:page * INDEX_PAGE]
    facts = _index_facts(region, syms)
    more = {s: " · ".join(x for x in (v["sector"], v["cap_text"]) if x) for s, v in facts.items()}
    title = page_title(f"{name} companies: all {len(syms):,} members{of}")
    desc = f"The {len(syms):,} companies in the {name} that have a StratLab page{of}, A to Z, each with its sector, market value, results and filings."
    canonical = site + index_path(region, slug, page)
    crumbs, ld = _crumbs([("Companies", "/stocks"), (where, f"/stocks/{region.lower()}"), (name, index_path(region, slug, page))])
    body = (f"{crumbs}<h1>{e(name)} companies</h1>"
            f'<p class="muted">The {len(syms):,} members of the {e(name)} that have a page here, A to Z by name.{e(when)} '
            "An index's members change from time to time. Each links to its price, reported results and recent filings. Facts, not advice.</p>"
            f'<div class="ctas" data-index-go><a class="btn" href="{index_path(region, slug)}/list.csv" download>Download the list (CSV)</a>'
            f'<a class="btn ghost" href="{site}/research/screens?region={region}">Sort and filter companies</a></div>'
            + (_index_top(region, name, syms, facts) if page == 1 else "")
            + f'<h2>All {len(syms):,} companies, A to Z</h2>'
            + _dir_list(region, shown, more) + _pager(lambda k: index_path(region, slug, k), pages, page)
            + az_nav(region))
    return _page(_head(title, desc, canonical, ld), None, body)


def dir_not_found(region: str | None) -> str:
    """A directory address with no list behind it: a letter with no companies, a page past the last, an index the app holds no
    members for. Kept out of search results."""
    site = settings.PUBLIC_SITE_URL
    body = ('<h1>No such list</h1><p class="muted">There is no list of companies at this address. Find the company by its name, '
            f'or <a href="/stocks{"/" + region.lower() if region else ""}">browse the companies</a>.</p>' + _find_form(region))
    return _page(_head(page_title("List not found"), "No such list of companies.", site + "/stocks", robots="noindex,follow"), None, body)


def indexes_of(region: str, symbol: str) -> list[tuple[str, str]]:
    """[(address part, name)] of the index lists a company is in."""
    return [(slug, name) for slug, (name, syms, _d) in index_lists(region).items() if symbol in syms]


def browse_block(region: str, symbol: str) -> str:
    """A company page's way on to the rest of the directory: the companies before and after it A to Z, its letter's list and the
    index lists it is in. Empty for a company that isn't in the directory (a page kept out of search results)."""
    d = {} if _without_lists.get() else directory(region)
    i = d.get("pos", {}).get(symbol)
    if i is None:
        return ""
    order = d["order"]
    letter = letter_of(label_of(region, symbol))
    start = d["start"].get(letter)
    where = "India" if region == "IN" else "US"
    links = []
    if i > 0:
        links.append(f'<a rel="prev" href="{e(path(region, order[i - 1]))}">← {e(label_of(region, order[i - 1]))}</a>')
    if i + 1 < len(order):
        links.append(f'<a rel="next" href="{e(path(region, order[i + 1]))}">{e(label_of(region, order[i + 1]))} →</a>')
    if start is not None:
        links.append(f'<a href="{e(letter_path(region, letter, (i - start) // DIR_PAGE + 1))}">'
                     f'All {where} companies starting with {"a digit or symbol" if letter == OTHER else e(letter)}</a>')
    links += [f'<a href="{e(index_path(region, slug))}">{e(name)} companies</a>' for slug, name in indexes_of(region, symbol)]
    links.append(f'<a href="/stocks/{region.lower()}">All {where} companies</a>')
    return ('<h2>Browse companies</h2><p class="small muted" data-browse>The companies before and after this one, A to Z, '
            "and the lists it is in.</p>" f'<nav class="links" aria-label="Browse companies">{"".join(links)}</nav>')


# ---------- robots and sitemaps ----------
# SEO-tool and scraper crawlers bring no visitors and walk every company page (the hosting's monthly request
# allowance): they're asked to stay out. Search engines are welcome. Kept the same as frontend/public/robots.txt.
SCRAPER_BOTS = ("AhrefsBot", "SemrushBot", "MJ12bot", "DotBot", "DataForSeoBot", "BLEXBot", "serpstatbot", "Barkrowler",
                "PetalBot", "Bytespider")
SCRAPERS = "".join(f"User-agent: {b}\n" for b in SCRAPER_BOTS) + "Disallow: /\n\n"


# seo102: the app's own addresses that every public page links (each company page: "Sign in", "backtest an idea", "the full deep dive";
# each theme page: the theme in the app), about three per page, 40,000 sign-in screens with ?from= variants: rel="nofollow" is only a
# hint, so crawlers are asked not to spend their visits there. Nothing public lives under them (APP_PATH).
APP_DISALLOW = ("/research", "/new", "/mine")


def robots() -> str:
    site = settings.PUBLIC_SITE_URL
    app = "".join(f"Disallow: {p}\n" for p in APP_DISALLOW)
    return SCRAPERS + f"User-agent: *\nAllow: /\nAllow: /blog\nDisallow: /admin\nDisallow: /account\n{app}\nSitemap: {site}/sitemap.xml\n"


def _list_day(R: str) -> str:
    """The day a market's list of listed companies was last refreshed ("" when unknown)."""
    return str(((_setting(f"stocks:list:{R}") or {}).get("at")) or "")[:10]


def _newest(rows) -> str:
    """The newest lastmod among sitemap rows ("" when none has one)."""
    return max((d for r in rows if not isinstance(r, str) and (d := r[1])), default="")


def sitemap_index(dated: bool = True) -> str:
    """The sitemap index. Each file's lastmod is the newest of its own addresses' (seo102: the company files said the companies list's
    refresh day, today, every day, whether or not any page in them changed). seo161: `dated=False` leaves the lastmods out, the quick
    stand-in served while the dated one is first built after a restart (working them out reads every company file's pages)."""
    if dated:
        _whole_lists()
    site = settings.PUBLIC_SITE_URL
    known: dict = {}
    # speed175: the dated index names as many company files as the market's listable pages fill (counted from every listed company, pages
    # that can't be listed included, a market's last files could be empty); the quick stand-in counts the companies, as before (a file
    # within that count answers, an empty one with no address)
    count = (lambda R: len(_stock_known(R, known)[0])) if dated else (lambda R: len(companies(R)))
    names = ["pages", "blog", "directory", "themes", "investors", *SEO208_FILES] + [f"stocks-{r}-{i + 1}" for r, R in REGIONS.items()
                                                                                    for i in range(max(1, -(-count(R) // CHUNK)))]
    def day(n: str) -> str:
        if n == "pages":
            return _newest(_pages_rows(site))
        if n == "blog":                   # the day the newest post changed (BLOG-1); none when the posts can't be read
            try:
                return blog.latest_day()
            except Exception as ex:
                print("sitemap: the blog's day couldn't be read:", str(ex)[:120])
                return ""
        if n == "themes":                 # the public theme pages (public_themes.py): the newest stored map's day
            try:
                from . import public_themes
                return public_themes.latest_day()
            except Exception as ex:
                print("sitemap: the themes' day couldn't be read:", str(ex)[:120])
                return ""
        if n == "investors":              # feat108: the public investor pages, the newest filing that names one of them
            try:
                from . import investors
                return investors.latest_day()
            except Exception as ex:
                print("sitemap: the investors' day couldn't be read:", str(ex)[:120])
                return ""
        if n == "directory":              # the A-Z and index lists: the newest day one of them changed (seo102)
            return _newest(directory_urls())
        if n in SEO208_FILES:             # seo208: the IPO pages, the Indian companies' sub-pages and the daily market pages
            try:
                return _newest(seo208_rows(n, site))
            except Exception as ex:
                print("sitemap: the day of", n, "couldn't be read:", str(ex)[:120])
                return ""
        bits = n.split("-")
        return _newest(_stock_rows(site, bits[1], int(bits[2]) - 1, known) or [])
    # seo208: the companies' sub-pages are listed once the screens' gathering has found some (an empty file is no sitemap); the quick stand-in
    # leaves the file out rather than work its rows out
    names = [n for n in names if n != "stocks-in-more" or (dated and _has_rows(n, site))]
    items = "".join(f"<sitemap><loc>{site}/sitemaps/{n}.xml</loc>" + (f"<lastmod>{d}</lastmod>" if dated and (d := day(n)) else "") + "</sitemap>" for n in names)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</sitemapindex>\n'


def _urlset(rows: list) -> str:
    """A sitemap file. A row is an address, or (address, last-changed day) for a page whose date is known."""
    items = ""
    for r in rows:
        loc, mod = (r, None) if isinstance(r, str) else r
        items += f"<url><loc>{e(loc)}</loc>" + (f"<lastmod>{e(mod)}</lastmod>" if mod else "") + "</url>"
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>\n'


def _pages_rows(site: str) -> list[tuple[str, str]]:
    """The "pages" sitemap's rows: the site's own pages (the day each last changed), /stocks and the market lists (seo102: the newest day
    one of the market's directory pages changed, as the lists they link change with them, else the companies list's day), StratLab's
    library strategies and the market pages."""
    listed = max((_list_day(R) for R in REGIONS.values()), default="")
    fallback = listed or max(d for _, d in site_pages.PAGES)
    dirs = directory_urls()
    by_market = {r: _newest([x for x in dirs if f"/stocks/{r}/" in x[0]]) for r in REGIONS}
    hubs = [(site + "/stocks", max(by_market.values(), default="") or fallback)] + [(site + f"/stocks/{r}", by_market[r] or fallback) for r in REGIONS]
    return ([(site + p, d) for p, d in [*site_pages.PAGES, *site_pages.DRAWN.items()]] + hubs + [(site + p, d) for p, d in site_pages.library_pages()]
            + _market_pages(site, fallback))


def _stock_rows(site: str, r: str, i: int, known: dict | None = None) -> list[tuple[str, str | None]] | None:
    """The rows of "stocks-<r>-<i+1>": that slice of the market's listable companies in sitemap order (sitemap_order), each with the day its
    page's reported content last changed (content_days; seo102). A page the change log hasn't seen yet (only before the screens' first
    gathering of the stored pages, which logs every page it lists) has the companies list's day, as before. None for a file that doesn't
    exist (beyond the market's count of companies); a file past the listable pages is empty. `known` keeps a market's order and change log
    for the next file of the same call."""
    region = REGIONS[r]
    syms, days, listed_day = _stock_known(region, known if known is not None else {})
    if i < 0 or (i * CHUNK >= len(companies(region)) and i > 0):          # a file exists within the market's count of companies, as before
        return None
    return [(site + path(r, s), days.get(s) or listed_day) for s in syms[i * CHUNK:(i + 1) * CHUNK]]


def _stock_known(region: str, known: dict) -> tuple[list[str], dict, str | None]:
    """(the market's listable companies in sitemap order, the change log's days, the companies list's day), kept in `known` for the call."""
    if region not in known:
        known[region] = (sitemap_order(region), content_days(region), _list_day(region) or None)
    return known[region]


def sitemap_order(region: str) -> list[str]:
    """speed175: the market's listable companies (listable: never a noindex or thin page) in the order the company sitemaps list them: first
    the pages with full figures (full_figures, as the screens' last gathering of the stored pages found them), the largest by market value
    first, then every other listable page A to Z. Before a gathering that kept that list, every listable page A to Z, as before."""
    listed = listing(region)
    syms = [s for s in sorted(companies(region)) if listable(region, s, listed)]
    full = ((_setting(BUILT_KEY + region) or {}).get("full") or []) if listed[3] else []
    have = set(syms)
    first = [s for s in dict.fromkeys(str(x) for x in full) if s in have]
    lead = set(first)
    return first + [s for s in syms if s not in lead]


SEO208_FILES = ("ipo", "markets", "stocks-in-more")      # seo208: public IPO pages, daily market pages, Indian companies' sub-pages
SITEMAP_FILES = ("pages", "blog", "directory", "themes", "investors", *SEO208_FILES)


def _has_rows(name: str, site: str) -> bool:
    try:
        return bool(seo208_rows(name, site))
    except Exception as ex:
        print("sitemap: the rows of", name, "couldn't be read:", str(ex)[:120])
        return False


def seo208_rows(name: str, site: str) -> list[tuple[str, str | None]]:
    """The rows of one of seo208's sitemap files (each module lists its own pages)."""
    if name == "ipo":
        from . import ipo_pages
        return ipo_pages.sitemap_rows(site)
    if name == "markets":
        from . import daily_pages
        return daily_pages.sitemap_rows(site)
    from . import company_subpages
    return company_subpages.sitemap_rows(site)
SITEMAP_STOCKS = re.compile(r"stocks-(?:" + "|".join(REGIONS) + r")-[0-9]{1,6}\Z")


def sitemap_name_ok(name: str) -> bool:
    """Whether `name` can be a sitemap file (seo172: anything else is a 404 at once, never a build)."""
    return name in SITEMAP_FILES or bool(SITEMAP_STOCKS.match(name or ""))


def _whole_lists() -> None:
    """seo172: a sitemap that lists companies isn't built from a list read while its storage failed (it would drop most of them, and be
    kept an hour): Busy, so the copy built before stays, or the first ask gets the stand-in."""
    if any(list_partial(R) for R in REGIONS.values()):
        raise Busy()


def sitemap_stand_in(name: str) -> str | None:
    """seo172: what the first ask for a sitemap file after a restart gets while the file is first built and takes longer than a crawler
    should wait: the investors' file as its index page alone (the people's list is the slow part), else None (answered 503, ask again)."""
    if name == "investors":
        from . import investors
        return _urlset([settings.PUBLIC_SITE_URL + investors.path()])
    return None


def sitemap(name: str) -> str | None:
    """One sitemap file: "pages" (the public site pages, with the day each last changed, and StratLab's own library
    strategies), "blog" (the blog's lists and posts) or "stocks-in-1", "stocks-us-2"… (companies whose page has facts to show; the day is
    when the page's reported content last changed); None for any other name."""
    site = settings.PUBLIC_SITE_URL
    if name in ("pages", "directory") or name.startswith("stocks-"):
        _whole_lists()
    if name == "pages":
        return _urlset(_pages_rows(site))
    if name == "blog":                   # the blog's lists and posts (BLOG-1), each with the day it last changed
        return _urlset(blog.sitemap_urls(site))
    if name == "directory":              # the A-Z and index lists that link every company page (SEO-1)
        return _urlset(directory_urls())
    if name == "themes":                 # the theme directory and the theme pages offered to search engines (public_themes.py)
        from . import public_themes
        return _urlset(public_themes.sitemap_rows(site))
    if name == "investors":              # feat108: the investor index and each listed person's page (investors.py)
        from . import investors
        return _urlset(investors.sitemap_rows(site))
    if name in SEO208_FILES:             # seo208: IPOs, the daily market pages, the Indian companies' sub-pages (none: no file)
        rows = seo208_rows(name, site)
        return _urlset(rows) if rows else None
    bits = name.split("-")
    if len(bits) != 3 or bits[0] != "stocks" or bits[1] not in REGIONS or not bits[2].isdigit() or len(bits[2]) > 6:
        return None
    rows = _stock_rows(site, bits[1], int(bits[2]) - 1)
    return None if rows is None else _urlset(rows)


def _market_pages(site: str, day: str) -> list[tuple[str, str]]:
    """The public market pages beside the companies: each market's movers (with the day of their closes, else `day`) and the data status
    page (whose figures change all day: `day`, the companies list's)."""
    from . import movers
    try:
        rows = [(u, d or day) for u, d in movers.sitemap_urls(site)]
    except Exception as ex:              # the stored closes can't be read: the pages are still listed, without a day
        print("sitemap: the movers' day couldn't be read:", str(ex)[:120])
        rows = [(f"{site}/stocks/{r}/movers", day) for r in REGIONS]
    return rows + [(site + "/status", day)]


DIR_MOD_KEY = "stocks:dirmod"        # seo102: {directory address: [hash of the companies it lists, the day that list last changed]}


def directory_urls() -> list[tuple[str, str | None]]:
    """(address, day) of every directory page: each market's letter pages (and their later pages) and index lists. The day is the
    day the page's list of companies last changed (seo102: it was the companies list's refresh day, today, every day), kept in
    DIR_MOD_KEY as the sitemap is read: a list first seen takes the companies list's day."""
    site = settings.PUBLIC_SITE_URL
    pages: list[tuple[str, list[str], str | None]] = []
    for r, R in REGIONS.items():
        day = _list_day(R) or None
        d = directory(R)
        for L in [*LETTERS, OTHER]:
            n = d["count"].get(L, 0)
            if n:
                syms = d["order"][d["start"][L]:d["start"][L] + n]
                pages += [(letter_path(R, L, k), syms[(k - 1) * DIR_PAGE:k * DIR_PAGE], day) for k in range(1, pages_of(n) + 1)]
        for slug, (_name, syms, _as_of) in index_lists(R).items():
            pages += [(index_path(R, slug, k), syms[(k - 1) * INDEX_PAGE:k * INDEX_PAGE], day) for k in range(1, pages_of(len(syms), INDEX_PAGE) + 1)]
    today = datetime.now(timezone.utc).date().isoformat()
    old = _setting(DIR_MOD_KEY)
    old = old if isinstance(old, dict) else {}
    log: dict[str, list] = {}
    for p, syms, day in pages:
        fp = hashlib.sha1(",".join(syms).encode("utf-8")).hexdigest()[:12]
        was = old.get(p)
        if isinstance(was, list) and len(was) == 2 and ISO_DAY.match(str(was[1])):
            log[p] = was if was[0] == fp else [fp, today]
        else:
            log[p] = [fp, day or today]
    if log != old:
        try:
            _put(DIR_MOD_KEY, log)
        except Exception as ex:
            print("sitemap: could not save the directory's change log", str(ex)[:120])
    return [(site + p, log[p][1]) for p, _syms, _day in pages]


def listing(region: str) -> tuple[set, set, set, bool]:
    """(marked as having nothing to show, every stored page, stored pages with something to show, whether the screens
    have gathered the stored pages yet), for listable."""
    built = _setting(BUILT_KEY + region) or {}
    return thin_symbols(region), set(built.get("pages") or []), set(built.get("shown") or []), bool(built)


def listable(region: str, symbol: str, known: tuple | None = None) -> bool:
    """Whether a company's page belongs in the sitemap: by the screens' last gathering of the stored pages, a page
    stored with something to show, and not marked since as having nothing to show (noindex) or as a fund. A page not
    built yet isn't listed until the screens' indexer has built it (it builds the missing ones first): unbuilt, its
    first visit could be a 503 "being prepared" or a fund's 404 (R8V-007: MDXR, a fund, listed; TEAM and STRS 503s
    on a crawler's first hit). Before the first gathering, every page not marked (R7V-007: about one listed page in
    ten was noindex)."""
    thin, pages, shown, gathered = known or listing(region)
    if symbol in thin:
        return False
    if not gathered:                     # before the first gathering: every page not marked
        return True
    return symbol in shown
