"""Monthly and quarterly business updates, read into numbers.

Many Indian companies file numbers between results: automakers their monthly sales and production, banks and lenders
their quarter's provisional deposits and advances, others store counts, traffic or volumes. They're PDFs in a
different layout each time. This module finds them among a company's exchange filings (intel/filings.py's feed),
has the AI copy the headline figures out of each one, and keeps only the figures whose quote is really in the
document (docs.quote_found) and whose number is in that quote, with the page it's on. The figures become a time
series per measure, with the change on the month (or quarter) and on the year, and a 24-month chart.

Each filing is read once and stored for everyone (bizupd:<SYMBOL>). A daily job reads new updates for the sector
lists and for stocks with a "new business update" alert, and fires those alerts.

Facts and arithmetic only: the company's filed figures with their source, never brokers' estimates, and no "beat" or
"miss" against anything."""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends

from . import db, docs, leader, memguard
from . import ai_providers as AI
from .ai_providers import AIError, complete, extract_json
from .auth import current_profile
from .intel.net import SourceError, TTLCache
from .plans import FEATURE_PLAN, PLANS, allows, plan_of
from .responses import err, ok

KEY = "bizupd:"                 # bizupd:<SYMBOL> = {"reads": {filing id: {"at", "title", "url", "read_at", "period", "span", "figures", "problem"}}}
AI_DAY_KEY = "bizupd-ai:"       # bizupd-ai:<YYYY-MM-DD> = AI reads made that day (all users together)
IST = ZoneInfo("Asia/Kolkata")
LOOKBACK_DAYS = 800             # filings searched for updates: over two years, so each of the last 13 months has its year-ago month and each of the last 24 a chart point
READ_AT_ONCE = 4                # filings one request reads
AI_PER_DAY = 400                # AI reads a day across everyone (each filing is read once and shared)
KEEP_READS = 60                 # filings kept per company (five years of quarterly or over two of monthly ones, with the figures of the other updates a month files); at most about 3.5 KB each (12 figures with their quotes; a sample read of two is 0.6 KB), so a company stores at most about 210 KB, the ~100 on the lists about 21 MB and, with the 150 user stocks, 50 MB at the very most (a typical monthly filer, 1 to 1.5 KB a read, is a quarter of that)
MAX_FIGURES = 12
CHART_MONTHS = 24
BACKFILL_MONTHS = 25            # a company with fewer months stored has its older updates read too, two a day (a monthly filer is read back two years)
USER_STOCKS = 150               # stocks from people's holdings and watchlists the daily job reads, beyond the sector lists
JOB_DAYS = 45                   # the daily job reads updates filed this recently
RUN_AT = "19:30"                # India time: after the day's monthly updates (the 1st of the month, mostly by noon)
# how filings are read now: a read made by an older reader is read again, newest first, as the day's budget allows. 2: the
# period's own column (DF-009), sales over production and the company's own business (DF-010, DF-011), the quarterly
# updates and the press releases that weren't recognised (DF-012). 3: the year-ago figure is the year-ago column's (R17-005).
# 4: a year-to-date column is a column of its own, never the year-ago month (LIVE7B-001)
READER = 4
SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9&\-_.]{0,19}$")
NOTE = ("Figures as the company filed them with the exchange, copied from its own document; each one links to the filing "
        "with the page and the line it's on. Changes are arithmetic on those filed figures. Facts, not advice.")

# the companies the sector view lists, alphabetically: the ones that file monthly or quarterly business updates. A sector's
# "span" is how most of its companies file (month or quarter); each figure carries its own span when it is read.
SECTORS: dict[str, dict] = {
    "autos": {"label": "Automakers' monthly sales", "span": "month", "symbols": [
        ("ASHOKLEY", "Ashok Leyland"), ("ATULAUTO", "Atul Auto"), ("BAJAJ-AUTO", "Bajaj Auto"), ("EICHERMOT", "Eicher Motors"),
        ("ESCORTS", "Escorts Kubota"), ("FORCEMOT", "Force Motors"), ("HEROMOTOCO", "Hero MotoCorp"), ("HYUNDAI", "Hyundai Motor India"),
        ("M&M", "Mahindra & Mahindra"), ("MARUTI", "Maruti Suzuki India"), ("OLAELEC", "Ola Electric Mobility"), ("OLECTRA", "Olectra Greentech"),
        ("SMLISUZU", "SML Isuzu"), ("TMCV", "Tata Motors (commercial vehicles)"), ("TMPV", "Tata Motors Passenger Vehicles"),
        ("TVSMOTOR", "TVS Motor Company"), ("VSTTILLERS", "VST Tillers Tractors")]},
    # DF-013: the cement makers and the telecom companies file no monthly or quarterly volume update (nothing was ever read
    # for them), nor do the airlines (their traffic is the regulator's, not a filing): only the lists that file one are shown
    "airlines": {"label": "Ports and airports: traffic", "span": "month", "symbols": [
        ("ADANIPORTS", "Adani Ports and SEZ"), ("GMRAIRPORT", "GMR Airports"), ("JSWINFRA", "JSW Infrastructure")]},
    # what the power companies file between results is mostly capacity added; the label says that, not "sales"
    "power": {"label": "Power: capacity and generation", "span": "month", "symbols": [
        ("ADANIPOWER", "Adani Power"), ("CESC", "CESC"), ("JSWENERGY", "JSW Energy"), ("NHPC", "NHPC"), ("NTPC", "NTPC"),
        ("POWERGRID", "Power Grid Corporation of India"), ("SJVN", "SJVN"), ("TATAPOWER", "Tata Power Company"), ("TORNTPOWER", "Torrent Power")]},
    "metals": {"label": "Metals and mining: production and sales", "span": "month", "symbols": [
        ("COALINDIA", "Coal India"), ("HINDALCO", "Hindalco Industries"), ("HINDZINC", "Hindustan Zinc"),
        ("HINDCOPPER", "Hindustan Copper"), ("JINDALSTEL", "Jindal Steel"), ("JSWSTEEL", "JSW Steel"), ("MOIL", "MOIL"), ("NATIONALUM", "National Aluminium"),
        ("NMDC", "NMDC"), ("SAIL", "Steel Authority of India"), ("TATASTEEL", "Tata Steel"), ("VEDL", "Vedanta")]},
    "retail": {"label": "Retail: quarterly business updates", "span": "quarter", "symbols": [
        ("ABFRL", "Aditya Birla Fashion and Retail"), ("BATAINDIA", "Bata India"), ("DMART", "Avenue Supermarts"),
        ("JUBLFOOD", "Jubilant FoodWorks"), ("SHOPERSTOP", "Shoppers Stop"), ("TITAN", "Titan Company"),
        ("TRENT", "Trent"), ("VMART", "V-Mart Retail")]},
    # RES-1 follow-up: the real-estate developers file a quarterly business update (sales bookings, pre-sales) between results
    "realty": {"label": "Real estate: quarterly sales bookings", "span": "quarter", "symbols": [
        ("BRIGADE", "Brigade Enterprises"), ("GODREJPROP", "Godrej Properties"), ("LODHA", "Macrotech Developers"), ("MAHLIFE", "Mahindra Lifespace Developers"),
        ("OBEROIRLTY", "Oberoi Realty"), ("PRESTIGE", "Prestige Estates Projects"), ("SOBHA", "Sobha")]},
    "lenders": {"label": "Banks' and lenders' quarterly updates", "span": "quarter", "symbols": [
        ("AUBANK", "AU Small Finance Bank"), ("AXISBANK", "Axis Bank"), ("BAJFINANCE", "Bajaj Finance"), ("BANDHANBNK", "Bandhan Bank"),
        ("BANKBARODA", "Bank of Baroda"), ("CANBK", "Canara Bank"), ("CHOLAFIN", "Cholamandalam Investment and Finance"),
        ("CUB", "City Union Bank"), ("FEDERALBNK", "The Federal Bank"), ("HDFCBANK", "HDFC Bank"),
        ("ICICIBANK", "ICICI Bank"), ("IDFCFIRSTB", "IDFC First Bank"), ("INDUSINDBK", "IndusInd Bank"), ("KARURVYSYA", "Karur Vysya Bank"),
        ("KOTAKBANK", "Kotak Mahindra Bank"), ("MANAPPURAM", "Manappuram Finance"), ("MUTHOOTFIN", "Muthoot Finance"), ("PNB", "Punjab National Bank"),
        ("RBLBANK", "RBL Bank"), ("SBIN", "State Bank of India"), ("SHRIRAMFIN", "Shriram Finance"), ("UNIONBANK", "Union Bank of India"), ("YESBANK", "Yes Bank")]},
}

_cache = TTLCache(max_items=500)
_lock = threading.Lock()
_wire = {"feed": None, "docs": None, "ai": None}


def setup(feed_fn, docs_fn, ai_fn):
    """Where filings, documents and the AI come from: main.py's clients, or a test's fakes."""
    _wire.update(feed=feed_fn, docs=docs_fn, ai=ai_fn)


def forget():
    _cache.clear()


# ---------- which filings are business updates ----------
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
UPDATE = re.compile(
    r"monthly business update|business update|sales (?:update|volumes?|performance|figures|numbers|data)|"
    r"(?:production|sales|despatch|dispatch)(?:es)? (?:and (?:sales|production) )?volumes?|"
    rf"\bsales (?:in|for) (?:the month of )?{MONTHS}\b|\bauto sales\b|"
    r"provisional (?:business|figures|numbers|data|update)|operational (?:update|performance)|traffic (?:figures|update|data)|"
    r"(?:quarterly|q[1-4]) business update|pre-?quarter(?:ly)? update|monthly sales|\bsales (?:in|for) (?:q[1-4]|the quarter)|"
    # DF-012: Titan's "Quarterly Update Q2 FY 2026-27", Avenue Supermarts' "Company Update at the end of Quarter 2 (Q2)"
    r"\bquarterly update\b|\bq[1-4] (?:fy\s?\d{2,4}(?:-\d{2,4})? )?update\b|\bcompany update at the end of (?:the )?(?:quarter|q[1-4])\b|"
    r"\bproduction and delivery volumes\b|"
    r"wholesales? and retail sales|\b(?:production|sales|exports?)\b[^.]{0,30}\bfigures\b|"
    r"(?:power|electricity) (?:generation|sales)(?: (?:figures|data|update|numbers))?\b|\bgeneration (?:figures|data|update)|"
    r"\b(?:cargo|container|passenger|aircraft) (?:volumes?|traffic|movements?|throughput)\b|\bcement (?:sales|volumes?|despatch\w*)|"
    r"\b(?:crude steel|steel|coal|iron ore|aluminium|zinc) (?:production|output|sales|despatch\w*|offtake)\b|"
    r"\bproduction (?:and|&) (?:sales|deliver\w+|despatch\w*)|\boperat(?:ing|ional) (?:statistics|data|metrics|highlights|numbers|report)\b|"
    r"\bkey operating (?:data|metrics)|\bstore (?:count|network|additions?)|\bnew stores\b|\bassets under management\b|"
    r"\bdeposits? and advances\b|\bbusiness (?:highlights|performance|numbers)\b|\bsubscriber (?:base|numbers|additions?)\b|"
    r"\bcapacity utili[sz]ation\b|"
    # LO1-3, the NIFTY 100's own filings (Oct 2026): Hindustan Zinc's and Vedanta Aluminium's "Production Release", Union Bank's
    # "Provisional Financial figures for Qtr", Trent's "Update for Q1 FY27" were not taken for updates
    r"\bproduction release\b|\bprovisional financial (?:figures|numbers|data|results)\b|(?<!earnings )\bupdate for (?:the )?(?:q[1-4]|quarter)\b", re.I)
# the file name says it when the subject is a generic "General Updates"
UPDATE_FILE = re.compile(r"operat(?:ing|ional)update|businessupdate|generationupdate|trafficupdate|productionupdate|salesupdate|(?:" + MONTHS + r")salesrelease|salesdata|salesvolume|sales(?:" + MONTHS + r")|productionvolume|prod(?:uction)?(?:" + MONTHS +
                         r")|businessupdate|financialupdate|financialdisclosure|initial(?:financial|final)disclosure|provisionalfina|productionrelease", re.I)
NOT_UPDATE = re.compile(r"\bsale of\b|slump sale|offer for sale|sales tax|record date|trading window|newspaper|"
                        r"transcript|recording|schedule of (?:analyst|investor|meet)|"
                        # a Regulation 30 "update to disclosures", and news of a tie-up or a franchise, are filings but not business figures
                        # (LIVE1A-064: Reliance's list held three of them as "business updates")
                        r"\bupdate to (?:the )?disclosures?\b|\b(?:partnership|franchise|tie-?up)\b", re.I)
GENERIC = re.compile(r"^(?:general updates?|updates?|press release|other|-)$", re.I)


def is_update(item: dict) -> bool:
    """A filing that carries a monthly or quarterly business update, from its subject, summary or file name."""
    subject, text, url = str(item.get("subject") or ""), str(item.get("text") or ""), str(item.get("url") or "")
    # the subject and the start of the description: an update word deep in a long description of something else does not make it one
    hay = f"{subject} {text[:400]}"
    if NOT_UPDATE.search(hay) or not url:
        return False
    if UPDATE.search(hay):
        return True
    name = re.sub(r"[^a-z0-9]", "", url.rsplit("/", 1)[-1].lower())
    return bool(GENERIC.match(subject.strip()) and UPDATE_FILE.search(name))


def maybe_update(item: dict) -> bool:
    """A plain "Press Release" or "General Updates" filed in the first days of a month, the way some automakers file
    their monthly sales: it's opened to check before it counts as an update."""
    subject, at = str(item.get("subject") or "").strip(), str(item.get("at") or "")
    return (bool(GENERIC.match(subject)) and at[8:10] in ("01", "02", "03", "04") and bool(item.get("url"))
            and not NOT_UPDATE.search(f"{subject} {item.get('text') or ''}") and not is_update(item))


# what a sales update says on its first pages, to confirm a "maybe"
SALES_TEXT = re.compile(r"\b(?:sales|sold|despatch\w*|dispatch\w*|production)\b[^\n]{0,200}\bunits\b|"
                        r"\bunits\b[^\n]{0,200}\b(?:sales|sold)\b|"
                        # a quarter's update in money or stores, as retailers and lenders file it (DF-012: Avenue Supermarts'
                        # "revenue from operations ... crore" and "total number of stores" was taken for something else)
                        r"\b(?:revenue|deposits?|advances|disbursements?|gross loans?|assets under management)\b[^\n]{0,200}\b(?:crores?|cr\b|billion|lakhs?)|"
                        r"\b(?:number of stores|store count|stores? (?:added|opened))\b", re.I)


def _row(i: dict, maybe: bool = False) -> dict:
    return {"id": str(i.get("id")), "at": i["at"], "title": (i.get("text") or i.get("subject") or "")[:200], "url": i["url"],
            "maybe": maybe, "exchange": "BSE" if i.get("exchange") == "BSE" or "bseindia.com" in str(i.get("url")) else "NSE"}


def once_a_day(rows: list[dict]) -> list[dict]:
    """The same update filed on NSE and on BSE counts once, as NSE's. On a day, BSE rows are kept only beyond as many as
    NSE has (a company filing two different updates on a day on BSE alone still shows both)."""
    nse_on: dict[str, int] = {}
    for r in rows:
        if r["exchange"] == "NSE":
            nse_on[r["at"][:10]] = nse_on.get(r["at"][:10], 0) + 1
    out, bse_seen = [], {}
    for r in rows:
        if r["exchange"] == "BSE":
            d = r["at"][:10]
            bse_seen[d] = bse_seen.get(d, 0) + 1
            if bse_seen[d] <= nse_on.get(d, 0):
                continue
        out.append(r)
    return out


def updates(items: list[dict]) -> list[dict]:
    """The business-update filings among a company's filings (NSE's and BSE's), newest first, with a PDF on an
    exchange's archive."""
    return once_a_day([_row(i) for i in items if i.get("at") and docs.allowed(i.get("url")) and is_update(i)])


def candidates(items: list[dict]) -> list[dict]:
    """The updates, and the filings that may be one (opened to check before they count), newest first."""
    out = [_row(i, maybe=not is_update(i)) for i in items
           if i.get("at") and docs.allowed(i.get("url")) and (is_update(i) or maybe_update(i))]
    return once_a_day(sorted(out, key=lambda r: r["at"], reverse=True))


# ---------- reading one filing ----------
EXTRACT = """You copy the headline figures out of an Indian listed company's monthly or quarterly business update filed with
the stock exchange: sales or production volumes, deposits, advances or loans, CASA, assets under management, store
counts, passenger traffic, cement or power volumes, and the like.
Return {"period": "YYYY-MM: the month the figures are for (for a quarter, its last month)", "span": "month" or "quarter",
 "figures": [{"metric": "short name, e.g. Total sales, Domestic two-wheelers, Exports, Period-end deposits, CASA ratio",
   "segment": "the part of the business, or null", "value": number exactly as filed (no commas),
   "unit": "units, Rs crore, Rs billion, %, tonnes, MW, stores, passengers...", "basis": "month", "quarter" or "period end",
   "prior": the same figure for the same period a year earlier, as filed, or null,
   "headline": true for the one company-wide total, else false,
   "own": false when the figure is of a joint venture, an associate or a separately named subsidiary the document reports
          (e.g. VE Commercial Vehicles for Eicher Motors), true for the listed company's own business and brands,
   "quote": "the exact line or sentence holding the number, copied word for word", "page": page number}]}
Rules:
- Only figures the document states for that one period. Leave out year-to-date and cumulative totals, targets,
  guidance and anything that isn't the company's own reported figure.
- A table often has a column for this period and one for the same period a year earlier, in either order ("Sep-25
  Sep-26", or "Sep-26 Sep-25"): read the column headings. "value" is always this period's column, "prior" the year-ago one.
- When the document gives both sales (or despatches) and production, the headline is total sales, never production.
  Name a production figure as production ("Total production"), so it never shares a name with a sales figure.
- The headline is the listed company's own total, never a joint venture's or a subsidiary's reported on its own.
- Use the names under KNOWN MEASURES when the same figure appears, so months line up.
- Every "quote" is copied word for word from the document; a figure whose quote or number isn't there is thrown away.
- At most 12 figures, the company-wide totals first. No opinion, no comparison with estimates.
- Reply with ONLY one JSON object in exactly that shape."""

_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|crores?|cr\b|million|mn\b|billion|bn\b|thousand|k\b)?", re.I)
_MULT = {"lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7, "million": 1e6, "mn": 1e6, "billion": 1e9,
         "bn": 1e9, "thousand": 1e3, "k": 1e3}


def number_in(value: float, quote: str) -> bool:
    """The figure is written in its quote: as is ("236,013"), or with a scale word ("1.9 million" for 1,900,000)."""
    for m in _NUM.finditer(quote or ""):
        raw = m.group(1).replace(",", "")
        try:
            x = float(raw)
        except ValueError:
            continue
        step = 0.5 * 10 ** -len(raw.partition(".")[2])        # what rounding to the digits shown can hide
        if abs(x - value) <= step + 1e-9:
            return True
        mult = _MULT.get((m.group(2) or "").lower().strip())
        if mult and abs(x * mult - value) <= step * mult + 1e-9:
            return True
    return False


# a column heading for a month: "Sep-26", "Sept'26", "Sep -25", "September 2026"
_LABEL = re.compile(rf"\b({MONTHS})\s*['’\-]?\s*(\d{{4}}|\d{{2}})\b(?!\s*[-–]\s*\d)", re.I)
_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def header_periods(page: str, period: str) -> list[str]:
    """The month columns of the first line on the page that heads columns for `period` and the same month a year
    earlier, in their order ("Sep-25 Sep-26 Sep-25 Sep-26" → ["2025-09", "2026-09", "2025-09", "2026-09"]); [] when no
    line does."""
    want = {period, shift(period, -12)}
    for line in (page or "").splitlines():
        got = []
        for m in _LABEL.finditer(line):
            y = int(m.group(2))
            y = y + 2000 if y < 100 else y
            got.append(f"{y:04d}-{_MON[m.group(1)[:3].lower()]:02d}")
        if len(got) >= 2 and set(got) <= want and len(set(got)) == 2:
            return got
    return []


# a year-to-date or cumulative column heading: "Year to Date", "YTD", "Cumulative", "Apr-Oct 26", "April to October 2026"
_TO_DATE = re.compile(rf"\byear[\s-]*to[\s-]*date\b|\bytd\b|\bcumulative\b|\bprogressive\b|"
                      rf"\b{MONTHS}\s*['’]?\s*(?:\d{{2,4}})?\s*(?:[-–]|\bto\b)\s*{MONTHS}(?:\s*['’\-]?\s*(?:\d{{4}}|\d{{2}})\b)?", re.I)
_HEADING = re.compile(rf"(?P<todate>{_TO_DATE.pattern})|{_LABEL.pattern}", re.I)
TO_DATE = "to date"


def column_periods(page: str, period: str) -> list[str]:
    """The columns of the first line on the page that heads columns for `period` and at least one other month, in their order
    ("Oct-26 Sep-26" → ["2026-10", "2026-09"]; "Sep-25 Sep-26 Sep-25 Sep-26" → ["2025-09", "2026-09", "2025-09", "2026-09"]); [] when
    no line does. Wider than header_periods: a table whose other column is the month before, not the year before, is read too (R17-005).
    A year-to-date column is a column too ("October -26 Year to Date October - 25 Year to Date" → ["2026-10", "to date", "2025-10",
    "to date"]): LIVE7B-001, a row "3519 33103 4664 32069" had its year-to-date 33,103 read as October 2025's."""
    for line in (page or "").splitlines():
        got = []
        for m in _HEADING.finditer(line):
            if m.group("todate"):
                got.append(TO_DATE)
                continue
            y = int(m.group(3))              # the month heading's groups follow the year-to-date one
            y = y + 2000 if y < 100 else y
            got.append(f"{y:04d}-{_MON[m.group(2)[:3].lower()]:02d}")
        months = {g for g in got if g != TO_DATE}
        if len(got) >= 2 and period in months and len(months) >= 2:
            return got
    return []


# depth210: a day of the month ("31 December 2024", "30th June 2026"), never a figure
_DAY_OF = re.compile(rf"\s*(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTHS}\b", re.I)


def _is_day(quote: str, m: re.Match) -> bool:
    return bool(re.fullmatch(r"\d{1,2}", m.group(1)) and _DAY_OF.match(quote, m.end(1)))


def day_read(f: dict) -> dict:
    """depth210 (Bajaj Finance's "Customer franchise as of 31 December 2024 stood at 97.12 MM", kept as 31.0): a stored figure whose value is
    only a day of a date in its own quote, put right from the quote: its first number that is no date's, the year-ago figure its second when
    it holds exactly two; no value at all when the quote holds no other."""
    q, v = str(f.get("quote") or ""), f.get("value")
    if not isinstance(v, (int, float)) or not 1 <= v <= 31 or v != int(v):
        return f
    hits = [m for m in _NUM.finditer(q) if m.group(1).replace(",", "") == str(int(v))]
    if not hits or not all(_is_day(q, m) for m in hits):
        return f
    years = [(m.start(2), m.end(2)) for m in _LABEL.finditer(q)]
    rest = [float(m.group(1).replace(",", "")) for m in _NUM.finditer(q)
            if not _is_day(q, m) and not any(a <= m.start(1) < b for a, b in years)]
    return {**f, "value": rest[0] if rest else None, "prior": rest[1] if len(rest) == 2 else None}


def _plain_numbers(quote: str) -> list[tuple[float, int, int]]:
    """The plain numbers in a line (no scale word, no percentage, not the year of a month's name nor a date's day), with where each is."""
    out = []
    years = [(m.start(2), m.end(2)) for m in _LABEL.finditer(quote or "")]
    for m in _NUM.finditer(quote or ""):
        if m.group(2) or (quote or "")[m.end():m.end() + 2].lstrip().startswith("%") or any(a <= m.start() < b for a, b in years) \
                or _is_day(quote, m):
            continue
        try:
            out.append((float(m.group(1).replace(",", "")), m.start(), m.end()))
        except ValueError:
            continue
    return out


def own_column(value: float, prior: float | None, quote: str, page: str, period: str) -> tuple[float, float | None]:
    """The value of the period's own column and the year-ago figure of the column beside it. DF-009: the AI copied the year-ago column
    (Mahindra's "102092 121722 ..." under "Sep-25 Sep-26 ...", read as Sep 2026's 1,02,092 when Sep 2026 was 1,21,722). R17-005: the
    year-ago figure must be the year-ago column's: a table whose other column is the month before gives no year-ago figure (Mahindra's
    38,563 against 1,14,737), and a line holding two companies' rows (a group's filing, Tata Motors PV's and CV's volumes) gives each
    company its own (both had read 37,530). The row's numbers are matched to the page's column headings, repeated when the line holds
    several rows; with no headings to go on, a year-ago figure is kept only when it follows the value, or precedes it with nothing but
    separators between (the row before's figure is not this one's)."""
    seq = column_periods(page, period)
    found = _plain_numbers(quote)
    nums = [n for n, _, _ in found]
    if seq and nums and len(nums) % len(seq) == 0:
        cols = seq * (len(nums) // len(seq))
        ago = shift(period, -12)
        at = next((i for i, x in enumerate(nums) if abs(x - value) < 1e-9 and cols[i] == period), None)
        if at is None:
            hit = next((i for i, x in enumerate(nums) if abs(x - value) < 1e-9), None)
            if hit is None:
                return value, prior
            at = next((j for j in (hit + 1, hit - 1) if 0 <= j < len(cols) and cols[j] == period and j // len(seq) == hit // len(seq)), None)
            if at is None:
                return value, prior
        row = at // len(seq)
        # the year-ago column paired with this one: on the side the headings put the year-ago column first or last
        first = next((c for c in seq if c in (period, ago)), period)
        side = -1 if first == ago else 1
        near = sorted((j for j in range(row * len(seq), (row + 1) * len(seq)) if cols[j] == ago),
                      key=lambda j: (abs(j - at), 0 if (j - at) * side > 0 else 1))
        pj = near[0] if near else None
        return nums[at], (nums[pj] if pj is not None else None)
    if prior is None:
        return value, prior
    vs = [i for i, (x, _, _) in enumerate(found) if abs(x - value) < 1e-9]
    ps = [i for i, (x, _, _) in enumerate(found) if abs(x - prior) < 1e-9]
    for i in vs:
        for k in ps:
            if k == i + 1 or (k == i - 1 and not re.search(r"[A-Za-z]", quote[found[k][2]:found[i][1]])):
                return value, prior
    return value, (prior if not vs or not ps else None)


# a filing about a subsidiary's or joint venture's own volumes, as its cover letter says (DF-011: "sales volume of VE
# Commercial Vehicles Limited, an unlisted subsidiary of Eicher Motors")
NOT_OWN = re.compile(r"\b(?:sales|production|despatch\w*|dispatch\w*|volumes?)\s+(?:volumes?\s+)?of\s+[^.]{2,90}?,?\s+an?\s+"
                     r"(?:unlisted\s+|material\s+|wholly[- ]owned\s+|step[- ]down\s+)*(?:subsidiary|joint venture|associate)\b", re.I)
PRODUCTION = re.compile(r"\bproduc", re.I)
# an arm that isn't the listed company (Eicher's trucks joint venture), named in a figure's own words: for a filing an older
# reader kept without its cover-letter check (DF-011)
UNLISTED_ARM = re.compile(r"\bVECV\b|\bVE Commercial", re.I)
SALES = re.compile(r"\b(?:sales?|sold|despatch\w*|dispatch\w*|wholesales?|deliver\w*|off-?take)\b", re.I)


def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) < 1e15 else None


def _period(v, filed: str) -> str | None:
    """"2026-09" for a month no later than the filing's and no more than 30 months before it."""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", str(v or "").strip())
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    p = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    f = filed[:7]
    lo = shift(f, -30)
    return p if lo <= p <= f else None


def shift(period: str, months: int) -> str:
    y, m = int(period[:4]), int(period[5:7])
    n = y * 12 + (m - 1) + months
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def settled(period: str | None, filed: str, span: str | None = "month") -> str | None:
    """The period as a figure filed on `filed` can be for: a month that was over by then, and for a quarter its last month
    (RC2B-008: Tata Motors Passenger Vehicles' Q2 FY27 update, filed on 1 Oct 2026, was labelled "Oct 2026" with an empty
    "Oct 2026" row in the month-by-month table: a month can't have a figure before it ends). A month that has not ended
    by the filing day, or a quarter named by a month that is not a quarter's end, goes back to the last that had."""
    if not period or not re.fullmatch(r"\d{4}-\d{2}", str(period)):
        return period
    try:
        day = date.fromisoformat(str(filed)[:10])
    except ValueError:
        return period
    nxt = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
    over = f"{day.year:04d}-{day.month:02d}" if (nxt - day).days == 1 else shift(f"{day.year:04d}-{day.month:02d}", -1)
    if period > over:
        period = over
    if span == "quarter":
        while int(period[5:7]) % 3:
            period = shift(period, -1)
    return period


def pdf_pages(data: bytes, max_pages: int = 12) -> list[str]:
    """Each page's text (the rupee sign put back), for finding the page a quote is on. A large deck is read in a
    short-lived process (pdf_proc, SECMEM item 2)."""
    from . import pdf_proc
    return [docs.fix_rupee(re.sub(r"[ \t]+", " ", t or "").strip()) for t in pdf_proc.page_texts(data, max_pages)[0]]


def pages_of(docs_api, url: str) -> list[str]:
    """The filing's pages as text. Scanned pages (no text) are read by the documents' OCR as one page."""
    if not docs.allowed(url):
        raise SourceError("the exchange", "That document isn't on the exchange's site.")
    hit = _cache.get(("pages", url))
    if hit is not None:
        return hit
    data = docs_api._download(url, (), docs.MAX_BYTES)
    if not bytes(data[:5]).startswith(b"%PDF"):
        raise SourceError("the exchange", "The link didn't return a PDF.")
    try:
        pages = pdf_pages(bytes(data))
    except Exception as e:
        raise SourceError("the exchange", f"The PDF couldn't be read ({e.__class__.__name__}).") from None
    if docs.scanned("\n".join(pages), len(pages)):
        text = docs_api.text(url)                 # the OCR path, cached by the documents client
        pages = [text] if text.strip() else pages
    _cache.set(("pages", url), pages, 3600)
    return pages


def clean_figures(d: dict, pages: list[str], filed: str, own: bool = True, production: bool = False) -> tuple[str | None, str, list[dict]]:
    """(period, span, figures) kept from the AI's reply: each figure's quote must be on one of the pages and its number
    in the quote; the year-ago figure is kept only when it's in the quote too. Year-to-date figures are dropped. A value
    copied from the year-ago column is put right from the page's column headings (own_column). `own` false: the filing
    is a subsidiary's or a joint venture's, so none of its figures is the company's own; `production`: a production
    filing, whose figures are named as production so they never stand for sales (DF-010)."""
    span = "quarter" if str(d.get("span") or "").lower().startswith("q") else "month"
    period = settled(_period(d.get("period"), filed), filed, span)
    out, seen, headline = [], set(), False
    for f in (d.get("figures") or [])[:MAX_FIGURES * 2] if isinstance(d.get("figures"), list) else []:
        if not isinstance(f, dict):
            continue
        name = " ".join(str(f.get("metric") or "").split())[:80]
        value, quote = _num(f.get("value")), " ".join(str(f.get("quote") or "").split())[:300]
        basis = str(f.get("basis") or span).lower().strip()
        basis = "period end" if basis.startswith("period") or "end" in basis else "quarter" if basis.startswith("q") else \
            "month" if basis.startswith("m") else None
        if not name or value is None or not quote or basis is None or re.search(r"year[- ]to[- ]date|\bytd\b|cumulative", name, re.I) \
                or ONE_OFF.search(name):
            continue
        page = next((n for n, t in enumerate(pages, 1) if docs.quote_found(quote, t)), None)
        if page is None or not number_in(value, quote):
            continue
        prior = _num(f.get("prior"))
        if prior is not None and not number_in(prior, quote):
            prior = None
        if period:
            value, prior = own_column(value, prior, quote, pages[page - 1], period)
        if production and not PRODUCTION.search(name):
            name = f"Production: {name}"[:80]
        unit = unit_word(" ".join(str(f.get("unit") or "").split())[:30])
        unit = re.sub(r"^(?:rs\.?|inr|₹)\s*", "₹ ", unit, flags=re.I)
        segment = own_segment(name, " ".join(str(f.get("segment") or "").split())[:60] or None)
        k = metric_key(name, segment, unit, basis)
        if k in seen:
            continue
        seen.add(k)
        head = bool(f.get("headline")) and not headline
        headline = headline or head
        out.append({"metric": name, "segment": segment, "value": value, "unit": unit, "basis": basis, "prior": prior,
                    "headline": head, "quote": quote, "page": page, "own": bool(own and f.get("own") is not False)})
        if len(out) >= MAX_FIGURES:
            break
    return period, span, out


def known_measures(reads: dict) -> list[str]:
    names = []
    for r in sorted(reads.values(), key=lambda r: r.get("at") or "", reverse=True):
        for f in r.get("figures") or []:
            n = f"{f['metric']} ({f['unit']}, {f['basis']})"
            if n not in names:
                names.append(n)
    return names[:20]


def read_one(symbol: str, item: dict, docs_api, ai, known: list[str]) -> dict:
    """One filing read into figures: {"at", "title", "url", "read_at", "period", "span", "figures", "problem"}."""
    out = {"at": item["at"], "title": item["title"], "url": item["url"], "exchange": item.get("exchange") or "NSE",
           "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "period": None, "span": None, "figures": [], "problem": None,
           "reader": READER}
    try:
        pages = pages_of(docs_api, item["url"])
    except SourceError as e:
        out["problem"] = str(e)[:160]
        return out
    if item.get("maybe") and not SALES_TEXT.search("\n".join(pages[:3])):
        out.update(skip=True, problem="Not a business update.")
        return out
    body = "\n\n".join(f"[page {n}]\n{t[:6000]}" for n, t in enumerate(pages, 1) if t.strip())[:24000]
    if len(body.strip()) < 40:
        out["problem"] = "The filing holds no readable text."
        return out
    head = (f"COMPANY: {symbol} ({out['exchange']})\nFILED: {item['at'][:10]}\nFILING: {item['title'][:160]}\n"
            f"KNOWN MEASURES: {'; '.join(known) or '(none yet)'}\n\nDOCUMENT:\n")
    raw = complete(EXTRACT, head + body, gemini=ai[0] if ai else None, anthropic=ai[1] if ai else None, max_tokens=2000, kind="long")
    try:
        parsed = extract_json(raw)
    except AIError:
        out["problem"] = "The AI's reply couldn't be read."
        return out
    cover = " ".join(" ".join(pages[:2]).split())
    own = not NOT_OWN.search(cover)
    production = bool(PRODUCTION.search(item["title"]) and not SALES.search(item["title"]))
    period, span, figures = clean_figures(parsed if isinstance(parsed, dict) else {}, pages, item["at"], own, production)
    out.update(period=period, span=span, figures=figures if period else [])
    if not period or not figures:
        out["problem"] = "No figure could be checked against the document."
    return out


# ---------- what's stored ----------
def stored(symbol: str) -> dict:
    hit = _cache.get(("reads", symbol))
    if hit is not None:
        return hit
    got = db.json_value(db.get_setting(KEY + symbol), {})
    reads = got.get("reads") if isinstance(got.get("reads"), dict) else {}
    _cache.set(("reads", symbol), reads, 600)
    return reads


def prime(symbols) -> None:
    """Read the companies' stored figures in one database call for the rest of the request, instead of one round trip
    per company (a sector page made 40 of them, twice over: R5O-025's 19 s)."""
    want = [KEY + s for s in symbols if _cache.get(("reads", s)) is None]
    if want:
        db.prefetch_settings(want)


def save(symbol: str, fid: str, read: dict):
    with _lock:
        got = db.json_value(db.get_setting(KEY + symbol), {})
        reads = got.get("reads") if isinstance(got.get("reads"), dict) else {}
        reads[fid] = read
        keep = sorted(reads, key=lambda k: reads[k].get("at") or "")[-KEEP_READS:]
        doc = {"reads": {k: reads[k] for k in keep}}
        if isinstance(got.get("checked"), dict):
            doc["checked"] = got["checked"]
        db.set_setting(KEY + symbol, json.dumps(doc, separators=(",", ":"), ensure_ascii=False))
        _cache.clear()


def checked(symbol: str) -> dict | None:
    """When the company's exchange filings were last looked through for updates, and how many were found: {"at", "found"}."""
    got = db.json_value(db.get_setting(KEY + symbol), {})
    c = got.get("checked") if isinstance(got, dict) else None
    return c if isinstance(c, dict) and c.get("at") else None


def mark_checked(symbol: str, found: int, now: datetime | None = None, newest: str | None = None) -> None:
    """Note that the company's filings were looked through just now and `found` of them were business updates (so a company that
    files none is told apart from one not looked at yet), and the day the newest of them was filed (LO1-3: the coverage line tells
    "none filed lately" from "filed, not read yet")."""
    with _lock:
        got = db.json_value(db.get_setting(KEY + symbol), {})
        got = got if isinstance(got, dict) else {}
        got["checked"] = {"at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"), "found": int(found), **({"newest": newest[:10]} if newest else {})}
        got.setdefault("reads", {})
        db.set_setting(KEY + symbol, json.dumps(got, separators=(",", ":"), ensure_ascii=False))
        _cache.clear()


def _ai_budget() -> bool:
    """One more AI read fits today's cap (shared by everyone); counts it when it does."""
    day = datetime.now(IST).date().isoformat()
    n = int(db.get_setting(AI_DAY_KEY + day) or 0)
    if n >= AI_PER_DAY:
        return False
    db.set_setting(AI_DAY_KEY + day, str(n + 1))
    return True


def read_new(symbol: str, items: list[dict], docs_api, ai, limit: int = READ_AT_ONCE, since: str | None = None) -> dict:
    """Read the newest unread updates (up to `limit`; filed on or after `since` when given). Returns {"read", "problems"}."""
    reads = stored(symbol)
    every = candidates(items)
    # the unread filed since `since` first, then any an older reader read, however old: their figures may be the year-ago
    # column or production (DF-009), and the year-ago months are what each change is worked out on
    # (RC1 DF-010/011: a company still short of its year of months read its older unread filings first, two a day, so the
    # newest figures an older reader got wrong waited weeks for a new read: they come before the older backfill)
    # LIVE6-009: a company still short of its months (no `since`) read its re-reads and backfill first, two a day, so Maruti's,
    # M&M's, Eicher's and Escorts' October updates waited behind them with the month's cells empty: whatever was filed in the
    # last JOB_DAYS (unread, or read by an older reader) comes first, newest first, then the older re-reads, then the backfill
    cut = since or (datetime.now(IST).date() - timedelta(days=JOB_DAYS)).isoformat()
    unread = [i for i in every if i["id"] not in reads]
    again = [i for i in every if i["id"] in reads and int(reads[i["id"]].get("reader") or 1) < READER]
    recent = [i for i in every if i["at"] >= cut and (i in unread or i in again)]
    todo = (recent + [i for i in again if i not in recent] + ([] if since else [i for i in unread if i not in recent]))[:limit]
    done, problems = 0, []
    for item in todo:
        if not _ai_budget():
            problems.append("Today's reading limit is reached; the rest are read tomorrow.")
            break
        try:
            r = read_one(symbol, item, docs_api, ai, known_measures(reads))
        except AIError as e:
            problems.append(str(e)[:120])
            break
        save(symbol, item["id"], r)
        reads = stored(symbol)
        if r.get("skip"):
            continue                          # a press release that turned out not to be an update
        done += 1
        if r.get("problem"):
            problems.append(f"{item['at'][:10]}: {r['problem']}")
    return {"read": done, "problems": problems}


# ---------- the series ----------
def _squeeze(s: str | None) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", str(s or "").lower()).strip()


# a count's unit as filings write it: "Nos.", "in Nos", "numbers", "units": all one unit (LIVE7B-001: "nos" and "units" rows of one figure)
_COUNT_UNIT = re.compile(r"^(?:in\s+)?(?:nos?\.?|numbers?|units?|unit\(s\))$", re.I)


def unit_word(unit: str | None) -> str:
    u = " ".join(str(unit or "").split())
    return "units" if not u or _COUNT_UNIT.match(u) else u


def own_segment(name: str, segment: str | None) -> str | None:
    """The segment, unless it only repeats the measure's name (LIVE7B-001: "Power tiller (Power Tiller)", "Tractor (Tractor)")."""
    seg = _squeeze(segment)
    return None if not seg or seg == _squeeze(name) or f" {seg} " in f" {_squeeze(name)} " else segment


def metric_key(name: str, segment: str | None, unit: str, basis: str) -> str:
    return "|".join((_squeeze(name), _squeeze(own_segment(name, segment)), _squeeze(unit_word(unit)), basis))


def change(now: float | None, before: float | None, unit: str) -> float | None:
    """Percent change, or the change in percentage points for a figure that is itself a percent."""
    if now is None or before is None:
        return None
    if "%" in unit:
        return round(now - before, 2)
    if before <= 0:
        return None
    return round((now / before - 1) * 100, 1)


def as_read_now(r: dict, f: dict) -> dict:
    """A stored figure as today's reader would have kept it, for a filing an older reader read and the daily job hasn't
    read again yet: a production filing's figures named as production, never standing for sales (DF-010: Maruti's
    "Grand Total (PV+LCV) 2,42,011" was production), and a subsidiary's or joint venture's volumes not the company's
    own (DF-011: Eicher's VECV trucks). Decided from the filing's title and file name and the figure's own words."""
    if int(r.get("reader") or 1) >= READER:
        return f
    title = str(r.get("title") or "")
    name = str(r.get("url") or "").rsplit("/", 1)[-1]
    hay = f"{title} {name}"
    if PRODUCTION.search(hay) and not SALES.search(hay) and not PRODUCTION.search(f["metric"]):
        f = {**f, "metric": f"Production: {f['metric']}"[:80]}
    own = f"{title} {f['metric']} {f.get('segment') or ''} {f.get('quote') or ''}"
    if f.get("own") is not False and (NOT_OWN.search(own) or UNLISTED_ARM.search(own)):
        f = {**f, "own": False}
    return f


# a filing's own wording for a measure: "Total Sales (units, month)", "Total Vehicles", "Units" (RC2B-028)
_NOTE_IN_NAME = re.compile(r"\s*\(\s*(?:(?:units?|nos\.?|numbers?|vehicles?|month(?:ly)?|quarter(?:ly)?|in|for|the)\b[\s,/&-]*)+\)", re.I)


def tidy_figure(f: dict) -> dict:
    """A figure as the pages show it: no "(units, month)" tail on the name (the unit and the period are shown beside it),
    a name in Title Case read as a sentence ("Total sales"), and a unit written with a capital ("Units") in lower case like
    every other. Names with an abbreviation or a bracket of their own are left as filed."""
    name = _NOTE_IN_NAME.sub("", f["metric"]).strip() or f["metric"]
    if re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)+", name):
        name = name[0] + name[1:].lower()
    unit = unit_word(f["unit"])
    head, _, rest = unit.partition(" ") if unit.startswith("₹") else ("", "", unit)
    if re.fullmatch(r"[A-Z][a-z]{2,}(?: [a-z]+)*", rest):
        unit = (f"{head} " if head else "") + rest.lower()
    segment = own_segment(name, f.get("segment"))
    return f if (name, unit, segment) == (f["metric"], f["unit"], f.get("segment")) else {**f, "metric": name, "unit": unit, "segment": segment}


_FY = re.compile(r"\b(?:(Q[1-4]|H[12])\s*)?FY\s*'?(\d{2}|\d{4})(?:\s*[-/]\s*(\d{2}|\d{4}))?\b", re.I)


def fy_period(f: dict, period: str) -> str:
    """The month a figure is for when its own name says its Indian fiscal year (April to March): "Consolidated revenue (FY 2024)"
    is the year to March 2024, "Q2 FY27" the quarter to September 2026, "FY2023-24" the year to March 2024 (LIVE6-009: RELIANCE's
    FY 2024 revenue sat at Mar 2025, the month of the filing that restated it). A period after the filing's own month is never
    taken; with no fiscal year named, the filing's period."""
    m = _FY.search(f"{f.get('metric') or ''} {f.get('segment') or ''}")
    if not m:
        return period
    y = m.group(3) or m.group(2)
    year = int(y) + (2000 if len(y) == 2 else 0)
    part = (m.group(1) or "").upper()
    end = {"Q1": f"{year - 1:04d}-06", "Q2": f"{year - 1:04d}-09", "Q3": f"{year - 1:04d}-12", "H1": f"{year - 1:04d}-09"}.get(part, f"{year:04d}-03")
    return end if shift(period, -36) <= end <= period else period


OTHER_COLUMN = 3.0                  # a stated year-ago figure this many times every own reading of the measure is another column's
YOY_UP, YOY_DOWN = 75.0, -50.0      # a year-on-year change beyond these is shown only once the filing itself confirms the year-ago figure


# a one-off disclosure, not a figure of the business month by month: an investment in, or a stake bought in, another company (LIVE9B-007:
# APARINDS's "Total investment in Clean Max Rudra Private Limited ₹11.38 crore" as its latest business figure)
ONE_OFF = re.compile(r"\binvestment\s+in\b|\binvested\s+in\b|\bstake\s+in\b|\bacquisition\s+of\b|\bshares?\s+(?:acquired|allotted)\b"
                     r"|\b(?:private|pvt\.?)\s+(?:limited|ltd)\b", re.I)


def to_date_prior(f: dict) -> float | None:
    """The year-ago figure of a row laid out month, year to date, the month a year ago, year to date a year ago ("Power weeder 1004 6076
    1001 4970"): the third number, when the reader kept the second (the year to date) or none (LIVE9B-004: VST's "On the year" was "–" on
    every row, the year-to-date figure read as the year-ago month and then set aside as another column's). Rows of any other shape keep
    the figure the reader kept."""
    prior = f.get("prior")
    nums = [n for n, _, _ in _plain_numbers(str(f.get("quote") or ""))]
    if len(nums) != 4 or not isinstance(f.get("value"), (int, float)) or abs(nums[0] - f["value"]) > 1e-9:
        return prior
    month, to_date, ago, ago_to_date = nums
    cumulative = to_date >= 1.5 * month > 0 and ago_to_date >= 1.5 * ago > 0
    if cumulative and (prior is None or abs(prior - to_date) < 1e-9):
        return ago
    return prior


def year_confirmed(value: float, prior: float | None, year_value: float) -> bool:
    """Whether the year-ago figure a change is worked on is the one the newest filing itself states for that period (within 1%)."""
    return prior is not None and year_value not in (None, 0) and abs(prior - year_value) <= abs(year_value) * 0.01


def series(reads: dict) -> list[dict]:
    """Every measure across the stored reads: its points by period (a later filing's figure wins; a year-ago figure a
    filing states fills that month when nothing else does), the latest value, the change on the previous point and on
    the same period a year earlier. Measures in the newest filing come first, its headline figure at the top."""
    metrics: dict[str, dict] = {}
    order: list[str] = []
    for fid, r in sorted(reads.items(), key=lambda kv: kv[1].get("at") or ""):
        p = settled(r.get("period"), r.get("at") or "", r.get("span"))     # also for reads stored with a month not yet over (RC2B-008)
        if not p:
            continue
        for f in r.get("figures") or []:
            if ONE_OFF.search(str(f.get("metric") or "")):
                continue
            f = tidy_figure(as_read_now(r, day_read(f)))
            if f.get("value") is None:
                continue
            k = metric_key(f["metric"], f.get("segment"), f["unit"], f["basis"])
            m = metrics.setdefault(k, {"key": k, "metric": f["metric"], "segment": f.get("segment"), "unit": f["unit"],
                                       "basis": f["basis"], "span": r.get("span") or "month", "headline": False, "own": True, "points": {}})
            m["metric"], m["headline"] = f["metric"], m["headline"] or bool(f.get("headline"))
            m["own"] = f.get("own") is not False
            src = {"at": r["at"], "url": r["url"], "page": f.get("page"), "quote": f.get("quote"), "exchange": r.get("exchange") or "NSE"}
            fp = fy_period(f, p)
            prior = to_date_prior(f)
            m["points"][fp] = {"period": fp, "value": f["value"], "filed_later": False, "source": src, "prior": prior}
            if prior is not None:
                py = shift(fp, -12)
                if py not in m["points"] or m["points"][py]["filed_later"]:
                    m["points"][py] = {"period": py, "value": prior, "filed_later": True, "source": src}
    newest = max((r for r in reads.values() if r.get("period") and r.get("figures")), key=lambda r: r.get("at") or "", default=None)
    if newest:
        order = [metric_key(g["metric"], g.get("segment"), g["unit"], g["basis"]) for g in (tidy_figure(as_read_now(newest, f)) for f in newest.get("figures") or [])]
    # LIVE10B-040: a company that files month by month (two of its filings a month apart, whatever they hold) has no "previous
    # quarter" for a figure some months leave out: VST's power weeder, read in Jun and Sep, was "+0.3% vs Jun 2026"
    filed = sorted({r["period"] for r in reads.values() if r.get("period") and (r.get("span") or "month") == "month"})
    monthly_filer = any(shift(a, 1) == b for a, b in zip(filed, filed[1:]))
    out = []
    for k, m in metrics.items():
        pts = sorted(m["points"].values(), key=lambda x: x["period"])
        # a year-ago figure a filing states that is several times every reading of the measure's own is another column's (a
        # year-to-date or cumulative figure copied as the year-ago month, LIVE8B-002: VST's "3519 33103 4664 32069" read 33,103
        # as Oct 2025's and said "down 89.4%"; reads made before the reader knew the column wait for the job to read them again):
        # it is neither drawn nor used for a change
        own_values = [x["value"] for x in pts if not x["filed_later"] and isinstance(x["value"], (int, float)) and x["value"] > 0]
        if own_values and "%" not in m["unit"]:
            top = max(own_values)
            pts = [x for x in pts if not (x["filed_later"] and isinstance(x["value"], (int, float)) and x["value"] > OTHER_COLUMN * top)]
            m["points"] = {x["period"]: x for x in pts}
        last = [x for x in pts if not x["filed_later"]] or pts
        latest = last[-1]
        before = [x for x in pts if x["period"] < latest["period"]]
        prev = before[-1] if before else None
        year = m["points"].get(shift(latest["period"], -12))
        # a figure filed month by month (two of its own points a month apart) has no "previous quarter": a three-month gap there is months
        # not read, not a quarter (LIVE7B-001: a monthly count's "+0.3% vs Jun 2026" on the previous)
        own_months = [x["period"] for x in pts if not x["filed_later"]]
        monthly = monthly_filer or any(shift(a, 1) == b for a, b in zip(own_months, own_months[1:]))
        step = "quarter" if m["span"] == "quarter" or (prev and shift(prev["period"], 3) == latest["period"] and not monthly) else "month"
        # "the previous" is the period just before (last month, or last quarter for a quarterly figure). A point further back, such as
        # the year-ago figure a filing states, is not it: with no previous period there is no change on it
        if prev and shift(prev["period"], 1) != latest["period"] and not (step == "quarter" and shift(prev["period"], 3) == latest["period"]):
            prev = None
        lo = shift(latest["period"], -(CHART_MONTHS - 1))
        yoy = change(latest["value"], year["value"], m["unit"]) if year else None
        # LIVE6-009: Tata Motors PV "+101.0% on the year" and VST Tillers "-89.4%" set this month's figure against a year-ago one of
        # another definition; a move that large stands only when the newest filing states that same year-ago figure itself
        held = yoy is not None and "%" not in m["unit"] and (yoy > YOY_UP or yoy < YOY_DOWN) \
            and not year_confirmed(latest["value"], latest.get("prior"), year["value"])
        out.append({**{x: m[x] for x in ("key", "metric", "segment", "unit", "basis", "span", "headline", "own")},
                    "latest": {k: v for k, v in latest.items() if k != "prior"}, "prev": prev and {k: v for k, v in prev.items() if k != "prior"},
                    "year_ago": year and {k: v for k, v in year.items() if k != "prior"}, "step": step,
                    "change_prev": change(latest["value"], prev["value"], m["unit"]) if prev else None,
                    "change_year": None if held else yoy, "year_unconfirmed": held or None,
                    "points": [{k: v for k, v in x.items() if k != "prior"} for x in pts if x["period"] >= lo]})
    rank = {k: i for i, k in enumerate(order)}
    n = newest or {}
    newest_period = settled(n.get("period"), n.get("at") or "", n.get("span")) or ""
    out.sort(key=lambda m: (not m["headline"] or m["key"] not in rank, rank.get(m["key"], 999), m["latest"]["period"] < newest_period,
                            m["metric"].lower()))
    for m in out:                 # a figure the newest filing doesn't hold: its month is said as an earlier one (LIVE10B-040)
        if newest_period and m["latest"]["period"] < newest_period:
            m["older"] = True
    return out[:MAX_FIGURES * 2]


def headline(metrics: list[dict]) -> dict | None:
    """The company-wide total. Among the measures of the newest period (DF-012: Atul Auto's headline stayed at May 2026
    once its June to September filings named the total another way, JSW Steel's at March), the company's own business
    first (DF-011: Eicher's VECV trucks, an unlisted subsidiary, stood for Eicher over Royal Enfield's 1,33,958), sales
    before production (DF-009, DF-010: Maruti's production filing, read last, put 2,42,011 produced in a table of
    sales), then the one a filing marked, then a total; else the first measure."""
    if not metrics:
        return None
    newest = max(m["latest"]["period"] for m in metrics)

    def rank(m: dict) -> tuple:
        name = f"{m['metric']} {m.get('segment') or ''}"
        made = bool(PRODUCTION.search(name)) and not SALES.search(name)
        return (m["latest"]["period"] != newest, m.get("own") is False, made, not m["headline"], "total" not in name.lower())
    return min(metrics, key=rank)


def row_of(ms: list[dict]) -> dict | None:
    """A company's row for the engines' readers (theme_routes.business_reader) from its measures (`series`): the headline figure with its
    points, the first MAX_FIGURES measures' latest figures (`measures`, as the dive reads them) and, depth210, every measure with its own
    change on the year and its points (`series`: Maruti's exports and total sales came thirteenth and fourteenth behind its production
    filing's lines, so the engine's industry page never saw them). None when no measure is read."""
    h = headline(ms)
    if not h:
        return None
    src = h["latest"]["source"]

    def one(x: dict) -> dict:
        s = x["latest"].get("source") or {}
        return {"metric": x["metric"], "segment": x.get("segment"), "unit": x["unit"], "span": x.get("span"), "own": x.get("own"),
                "period": x["latest"]["period"], "value": x["latest"]["value"], "filed": s.get("at", "")[:10], "quote": s.get("quote"),
                "page": s.get("page"), "url": s.get("url")}
    return {"metric": h["metric"], "unit": h["unit"], "span": h["span"], "step": h["step"], "period": h["latest"]["period"], "value": h["latest"]["value"],
            "prev": h["prev"]["value"] if h.get("prev") else None, "year_ago": h["year_ago"]["value"] if h.get("year_ago") else None,
            "change_prev": h["change_prev"], "change_year": h["change_year"], "filed": src["at"][:10], "url": src["url"], "page": src.get("page"),
            "exchange": src.get("exchange"), "points": [{"period": p["period"], "value": p["value"]} for p in h["points"]],
            # m53: every measure's latest figure as read (the deck's sector operating measures: sector_ops.from_business)
            "measures": [one(x) for x in ms[:MAX_FIGURES]],
            "series": [{**one(x), "change_year": x.get("change_year"), "step": x.get("step"),
                        "points": [{"period": p["period"], "value": p["value"]} for p in x.get("points") or []]} for x in ms]}


def words(m: dict | None) -> str | None:
    """"Total sales 2,36,013 units in Sep 2026: up 24.4% on Sep 2025", for the alert and the My Stocks line."""
    if not m:
        return None
    v = m["latest"]
    when = _month(v["period"], m["span"])
    bits = [f"{m['metric']} {fmt_value(v['value'], m['unit'])} in {when}"]
    if m["change_year"] is not None:
        sign = "up" if m["change_year"] > 0 else "down" if m["change_year"] < 0 else "level"
        amt = f"{abs(m['change_year']):.1f}{' points' if '%' in m['unit'] else '%'}"
        bits.append(f"{sign} {amt} on {_month(shift(v['period'], -12), m['span'])}" if sign != "level" else f"level with {_month(shift(v['period'], -12), m['span'])}")
    return ": ".join(bits)


def _month(p: str, span: str = "month") -> str:
    try:
        d = date(int(p[:4]), int(p[5:7]), 1)
    except ValueError:
        return p
    if span == "quarter":
        fy = d.year + (1 if d.month >= 4 else 0)
        q = {6: 1, 9: 2, 12: 3, 3: 4}.get(d.month)
        return f"Q{q} FY{fy % 100:02d}" if q else d.strftime("%b %Y")
    return d.strftime("%b %Y")


def _group_in(whole: str) -> str:
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts) + "," + tail


def fmt_value(v: float, unit: str) -> str:
    """2,36,013 units, ₹31,872 billion, 34.2%: Indian digit grouping, the unit as filed."""
    neg = v < 0
    v = abs(v)
    s = f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    whole, _, frac = s.partition(".")
    s = _group_in(whole) + ("." + frac if frac else "")
    s = ("-" if neg else "") + s
    u = unit.strip()
    if u == "%":
        return s + "%"
    if u.startswith("₹"):
        return f"₹{s} {u[1:].strip()}".strip()
    return f"{s} {u}"


# ---------- what the pages show ----------
def view(symbol: str, items: list[dict] | None, allowed: bool, problems: list[str] | None = None) -> dict:
    """The company page's panel: the business-update filings (for everyone) and, on Basic and up, their figures as
    series with the changes and the chart's points."""
    reads = stored(symbol)
    found = updates(items or [])
    known = {f["id"] for f in found}
    for fid, r in reads.items():                       # read earlier (or a press release found to be one)
        if fid not in known and not r.get("skip"):
            found.append({"id": fid, "at": r["at"], "title": r["title"], "url": r["url"], "maybe": False,
                          "exchange": r.get("exchange") or "NSE"})
    found.sort(key=lambda f: f["at"], reverse=True)
    filings = [{**f, "read": f["id"] in reads, "period": settled(reads.get(f["id"], {}).get("period"), f["at"], reads.get(f["id"], {}).get("span")),
                "problem": reads.get(f["id"], {}).get("problem")} for f in found[:30]]
    to_check = sum(1 for c in candidates(items or []) if c["maybe"] and c["id"] not in reads)
    metrics = series(reads) if allowed else []
    return {"symbol": symbol, "filings": filings, "unread": sum(1 for f in filings if not f["read"]) + to_check, "allowed": allowed,
            "metrics": metrics, "headline": words(headline(metrics)) if metrics else None, "problems": problems or [], "note": NOTE}


def status_of(sym: str, reads: dict) -> str:
    """Where a company stands: "read" (a figure from at least one filing), "none_filed" (its filings were looked through and none is a
    business update), "reading" (updates found, none read into a figure yet) or "unchecked" (not looked through yet)."""
    if any(r.get("figures") and r.get("period") for r in reads.values()):
        return "read"
    c = checked(sym)
    if reads or (c and c.get("found")):
        return "reading"
    return "none_filed" if c else "unchecked"


def _headline_row(sym: str, name: str, reads: dict, span: str | None = None) -> dict:
    """One company's line: its latest headline figure with the changes, the filing it came from and how many filings
    were read into figures."""
    ms = series(reads)
    h = headline(ms)
    src = h["latest"]["source"] if h else None
    return {"symbol": sym, "name": name, "metric": h["metric"] if h else None, "unit": h["unit"] if h else None,
            "span": h["span"] if h else span, "period": h["latest"]["period"] if h else None,
            "value": h["latest"]["value"] if h else None, "change_prev": h["change_prev"] if h else None,
            "change_year": h["change_year"] if h else None, "step": h["step"] if h else None,
            "filed": src["at"] if src else None, "url": src["url"] if src else None,
            "page": src.get("page") if src else None, "exchange": src.get("exchange") if src else None,
            "points": [{"period": p["period"], "value": p["value"]} for p in h["points"]] if h else [],
            "reads": sum(1 for r in reads.values() if not r.get("skip")),
            "read_ok": sum(1 for r in reads.values() if r.get("figures") and r.get("period")),
            "status": status_of(sym, reads)}


def sector_view(sector: str) -> dict:
    """Every company in a sector list, alphabetical: its latest headline figure, the change on the previous period and
    on the year, and when it was filed. No ranking."""
    s = SECTORS[sector]
    prime(sym for sym, _ in s["symbols"])
    rows = [_headline_row(sym, name, stored(sym), s["span"]) for sym, name in s["symbols"]]
    rows.sort(key=lambda r: r["name"].upper())
    return {"sector": sector, "label": s["label"], "rows": rows, "sectors": [{"id": k, "label": v["label"]} for k, v in SECTORS.items()],
            "total": category_total(rows), "months": CHART_MONTHS,
            "note": NOTE + " Companies are listed alphabetically; each total is the company's own, so their definitions differ."}


def category_total(rows: list[dict]) -> dict | None:
    """The category's total for its newest period, where the companies' figures add up: at least three companies with a headline
    figure in the same unit for the same period (a count of units, a tonnage, a sum of money; never a percent or an average).
    {"period", "unit", "value", "companies", "of", "year_ago", "change_year"}: `year_ago` and `change_year` only when every one of
    those companies has its figure for the same period a year before (else the change would compare different companies)."""
    have = [r for r in rows if r.get("value") is not None and r.get("unit") and "%" not in r["unit"] and r.get("period")]
    best = None
    for key in {(r["unit"], r["period"]) for r in have}:
        group = [r for r in have if (r["unit"], r["period"]) == key]
        if len(group) >= 3 and (best is None or (key[1], len(group)) > (best[0][1], len(best[1]))):
            best = (key, group)
    if not best:
        return None
    (unit, period), group = best
    out = {"period": period, "unit": unit, "value": round(sum(r["value"] for r in group), 2), "companies": len(group), "of": len(have),
           "names": [r["name"] for r in group], "year_ago": None, "change_year": None}
    ago = [shift_points(r, shift(period, -12)) for r in group]
    if all(x is not None for x in ago):
        out["year_ago"] = round(sum(ago), 2)
        out["change_year"] = change(out["value"], out["year_ago"], unit)
    return out


def shift_points(row: dict, period: str) -> float | None:
    """A company's headline figure for a period, from its row's chart points."""
    return next((p["value"] for p in row.get("points") or [] if p["period"] == period), None)


COMPARE_MONTHS = 13


def compare_view(sector: str, months: int = COMPARE_MONTHS) -> dict:
    """The sector's companies side by side, month by month: each company's headline figure for each of the last
    `months` months with the change on the same month a year earlier, and a link to the filing it came from. A quarterly
    company has a figure in its quarter's last month only. Columns are alphabetical; nothing is ranked."""
    s = SECTORS[sector]
    cols, newest = [], ""
    for sym, name in s["symbols"]:
        h = headline(series(stored(sym)))
        if not h:
            cols.append({"symbol": sym, "name": name, "metric": None, "unit": None, "step": None, "points": {}})
            continue
        byp = {p["period"]: p for p in h["points"]}
        pts = {}
        for per, p in byp.items():
            ago = byp.get(shift(per, -12))
            src = p["source"]
            pts[per] = {"value": p["value"], "year_change": change(p["value"], ago["value"], h["unit"]) if ago else None,
                        "url": src["url"], "page": src.get("page"), "exchange": src.get("exchange"), "filed": src["at"][:10],
                        "year_ago": ago["value"] if ago else None}
        newest = max(newest, max(pts))
        cols.append({"symbol": sym, "name": name, "metric": h["metric"], "unit": h["unit"], "step": h["step"], "points": pts})
    cols.sort(key=lambda c: c["name"].upper())
    periods = [shift(newest, -i) for i in range(months)] if newest else []
    shown = [c for c in cols if any(p in c["points"] for p in periods)]
    for c in shown:
        c["points"] = {p: v for p, v in c["points"].items() if p in periods}
    return {"sector": sector, "label": s["label"], "periods": periods, "companies": shown,
            "without": [c["name"] for c in cols if c not in shown], "sectors": [{"id": k, "label": v["label"]} for k, v in SECTORS.items()],
            "note": NOTE + " Each column is one company's own headline figure in its own unit; changes are on the same month a "
                           "year earlier. Quarterly filers show a figure in the last month of each quarter."}


def my_symbols(uid: str) -> list[tuple[str, str]]:
    """[(symbol, "holding" or "watchlist")] for the user's Indian stocks, holdings first, each once."""
    from . import holdings
    from .intel import filings
    out, seen = [], set()
    for kind, got in (("holding", lambda: holdings.symbols(uid)), ("watchlist", lambda: filings.watchlist_symbols(uid))):
        try:
            syms = got()
        except Exception:
            syms = []
        for sym in syms:
            sym = str(sym).upper()
            if sym and sym not in seen and SYMBOL.match(sym):
                seen.add(sym)
                out.append((sym, kind))
    return out


def my_view(uid: str) -> dict:
    """"My stocks": the user's holdings and then watchlist stocks that have business updates read into figures, each as
    the sector view's line. Stocks with none read yet are named, not hidden."""
    names = {sym: name for v in SECTORS.values() for sym, name in v["symbols"]}
    rows, without = [], []
    mine = my_symbols(uid)
    # a stock outside the sector lists is named as the stock screens name it, never by its symbol beside named rows (LIVE9B-007: "Bank of
    # Baroda" above "BHARATCOAL")
    if any(sym not in names for sym, _ in mine):
        try:
            from . import screens
            listed = {r["symbol"]: r.get("name") for r in screens.load_index("IN").get("rows") or [] if r.get("name")}
        except Exception:
            listed = {}
        names = {**{sym: listed[sym] for sym, _ in mine if listed.get(sym)}, **names}
    prime(sym for sym, _ in mine)
    for sym, kind in mine:
        reads = stored(sym)
        row = _headline_row(sym, names.get(sym, sym), reads)
        if row["value"] is None:
            without.append({"symbol": sym, "name": row["name"], "kind": kind, "status": row["status"]})
            continue
        rows.append({**row, "kind": kind})
    return {"rows": rows, "without": without, "sectors": [{"id": k, "label": v["label"]} for k, v in SECTORS.items()],
            "note": NOTE + " Your holdings are listed first, then your watchlist; each stock's total is its own company's."}


def reliability() -> dict:
    """How well each company's filings read into checked figures, from what is stored: for each company the filings read,
    those that gave at least one figure confirmed against the document, and a plain verdict; the same per sector."""
    sectors, companies = [], []
    for sid, sec in SECTORS.items():
        rows = []
        for sym, name in sec["symbols"]:
            reads = [r for r in stored(sym).values() if not r.get("skip")]
            ok = sum(1 for r in reads if r.get("figures") and r.get("period"))
            problems = sorted({r["problem"] for r in reads if r.get("problem")})[:3]
            share = ok / len(reads) if reads else None
            verdict = ("not read yet" if not reads else "reads reliably" if len(reads) >= 3 and share >= 0.8
                       else "reads partly" if ok else "does not read")
            rows.append({"symbol": sym, "name": name, "sector": sid, "filings_read": len(reads), "with_figures": ok,
                         "share": None if share is None else round(share * 100), "verdict": verdict, "problems": problems})
        got = [r for r in rows if r["filings_read"]]
        total, good = sum(r["filings_read"] for r in got), sum(r["with_figures"] for r in got)
        sectors.append({"sector": sid, "label": sec["label"], "companies": len(rows), "companies_read": len(got),
                        "reliable": sum(1 for r in rows if r["verdict"] == "reads reliably"), "filings_read": total,
                        "with_figures": good, "share": round(good / total * 100) if total else None})
        companies += rows
    return {"sectors": sectors, "companies": companies,
            "rule": "Reads reliably: at least 3 filings read and at least 80% of them gave a figure confirmed against the document."}


FRESH_DAYS = {"month": 50, "quarter": 130}      # a company is current when its newest figure was filed this recently (a monthly update comes within ~40 days of its month, a quarterly one by ~100)


def coverage(today: date | None = None) -> dict:
    """The audit behind the business updates page, per category and company, from what is stored: which companies are on the list, which
    were looked through and how many filings were read into figures, how many months back the headline figure goes (13 gives each
    month its year-ago month, 25 two years of chart), the newest period and when it was filed, and where each stands:
    current, behind (the newest figure is older than a filer's usual gap), reading (updates found, not all read), none filed (looked
    through, no update among the filings) or not looked through. Nothing here reads a filing or calls a source."""
    today = today or datetime.now(IST).date()
    cats = []
    for cid, sec in SECTORS.items():
        prime(sym for sym, _ in sec["symbols"])
        rows = []
        for sym, name in sec["symbols"]:
            reads = stored(sym)
            ms = series(reads)
            h = headline(ms)
            periods = sorted({p["period"] for p in h["points"]} | {r.get("period") for r in reads.values() if r.get("period") and r.get("figures")}) if h else []
            filings = sum(1 for r in reads.values() if not r.get("skip"))
            ok = sum(1 for r in reads.values() if r.get("figures") and r.get("period"))
            newest_filed = h["latest"]["source"]["at"][:10] if h else None
            span = h["span"] if h else sec["span"]
            age = (today - date.fromisoformat(newest_filed)).days if newest_filed else None
            c = checked(sym)
            st = status_of(sym, reads)
            if st == "read":
                st = "current" if age is not None and age <= FRESH_DAYS[span] else "behind"
            back = None
            if periods:
                back = (int(periods[-1][:4]) - int(periods[0][:4])) * 12 + int(periods[-1][5:7]) - int(periods[0][5:7]) + 1
            rows.append({"symbol": sym, "name": name, "status": st, "filings_found": (c or {}).get("found"), "checked_at": (c or {}).get("at"),
                         "filings_read": filings, "with_figures": ok, "periods": len(periods), "first_period": periods[0] if periods else None,
                         "last_period": periods[-1] if periods else None, "months_back": back,
                         "year_ago_filled": bool(h and h["change_year"] is not None), "newest_filed": newest_filed, "days_since_filed": age,
                         "metric": h["metric"] if h else None})
        count = lambda k: sum(1 for r in rows if r["status"] == k)        # noqa: E731
        cats.append({"category": cid, "label": sec["label"], "span": sec["span"], "companies": len(rows), "current": count("current"),
                     "behind": count("behind"), "reading": count("reading"), "none_filed": count("none_filed"), "unchecked": count("unchecked"),
                     "with_year_ago": sum(1 for r in rows if r["year_ago_filled"]), "filings_read": sum(r["filings_read"] for r in rows), "rows": rows})
    return {"categories": cats, "as_of": today.isoformat(), "history": {"look_back_days": LOOKBACK_DAYS, "backfill_months": BACKFILL_MONTHS, "keep_reads": KEEP_READS},
            "rule": f"Current: the newest figure was filed within {FRESH_DAYS['month']} days (monthly) or {FRESH_DAYS['quarter']} days (quarterly). "
                    "Reading: update filings found, not all read yet. None filed: the company's filings were looked through and none is a business update."}


INDEX = "NIFTY 100"
INDEX_KEY = "bizupd:index"         # the NIFTY 100's stocks, the last good list from the exchange (LO1-3)
COVER_DAYS = 120                   # "has a business update": one read into figures from a filing of the last 120 days (a quarter and its filing month)
WHY = {"unreadable": "Filing unreadable", "not_fetched": "Not fetched yet", "none_found": "No filing found"}


def index_symbols() -> list[str]:
    """The NIFTY 100's stocks: the exchange's list (the feed keeps it a day), kept as the last good one; the kept list when the
    exchange doesn't answer, else none."""
    kept = [x for x in db.json_value(db.get_setting(INDEX_KEY), []) if isinstance(x, str)]
    try:
        feed = _wire["feed"]() if _wire.get("feed") else None
        got = [x for x in dict.fromkeys(str(x).upper() for x in feed.index_members(INDEX)) if SYMBOL.match(x)] if feed else []
    except Exception:
        got = []
    if len(got) >= 90:
        if got != kept:
            db.set_setting(INDEX_KEY, json.dumps(got))
        return got
    return kept


def index_coverage(today: date | None = None, symbols: list[str] | None = None) -> dict:
    """Admin's coverage line for the NIFTY 100, from what is stored (nothing is read): how many have a business update read into
    figures from a filing of the last COVER_DAYS days, and for each that hasn't, why: its newest update in that window was read
    but gave no figure ("unreadable"), it files updates but the newest isn't read yet or it was never looked through ("not_fetched"),
    or it was looked through and filed none in that window ("none_found")."""
    today = today or datetime.now(IST).date()
    cutoff = (today - timedelta(days=COVER_DAYS)).isoformat()
    syms = index_symbols() if symbols is None else symbols
    prime(syms)
    rows = []
    for sym in syms:
        reads = [r for r in stored(sym).values() if not r.get("skip")]
        recent = sorted((r for r in reads if (r.get("at") or "")[:10] >= cutoff), key=lambda r: r.get("at") or "", reverse=True)
        c = checked(sym)
        newest = max([str((c or {}).get("newest") or "")] + [(r.get("at") or "")[:10] for r in reads]) or None
        if any(r.get("figures") and r.get("period") for r in recent):
            why = None
        elif recent:
            why = "unreadable"
        elif c is None or (newest and newest >= cutoff):
            why = "not_fetched"
        else:
            why = "none_found"
        rows.append({"symbol": sym, "why": why, "why_text": WHY.get(why or ""), "newest_filed": newest, "checked_at": (c or {}).get("at"),
                     "problem": recent[0].get("problem") if why == "unreadable" else None})
    counts = {k: sum(1 for r in rows if r["why"] == k) for k in WHY}
    return {"index": INDEX, "days": COVER_DAYS, "as_of": today.isoformat(), "companies": len(rows), "covered": sum(1 for r in rows if r["why"] is None),
            "counts": counts, "without": [r for r in rows if r["why"]],
            "rule": f"Covered: a business update filed in the last {COVER_DAYS} days was read into figures checked against the filing."}


def series_of(category: str, symbol: str | None = None, months: int = CHART_MONTHS, every: bool = False) -> dict:
    """The stored figures as a read API for other pages (themes, company pages): category -> company -> series. Each company's headline
    measure with its points ({"period", "value", "year_change", "url", "page", "exchange", "filed"}), the change on the previous
    period and on the year; with `every`, all its measures' latest values too. Reads only what is stored."""
    sec = SECTORS[category]
    pick = [(sym, name) for sym, name in sec["symbols"] if not symbol or sym == symbol]
    prime(sym for sym, _ in pick)
    companies = []
    for sym, name in pick:
        ms = series(stored(sym))
        h = headline(ms)
        if not h:
            companies.append({"symbol": sym, "name": name, "status": status_of(sym, stored(sym)), "metric": None, "unit": None, "step": None, "points": []})
            continue
        byp = {p["period"]: p for p in h["points"]}
        newest = max(byp)
        pts = []
        for per in sorted(byp):
            if per < shift(newest, -(months - 1)):
                continue
            p, ago = byp[per], byp.get(shift(per, -12))
            src = p["source"]
            pts.append({"period": per, "value": p["value"], "year_change": change(p["value"], ago["value"], h["unit"]) if ago else None,
                        "url": src["url"], "page": src.get("page"), "exchange": src.get("exchange"), "filed": src["at"][:10]})
        row = {"symbol": sym, "name": name, "status": "read", "metric": h["metric"], "unit": h["unit"], "step": h["step"], "span": h["span"],
               "change_prev": h["change_prev"], "change_year": h["change_year"], "points": pts}
        if every:
            row["measures"] = [{"metric": m["metric"], "segment": m.get("segment"), "unit": m["unit"], "period": m["latest"]["period"], "value": m["latest"]["value"],
                                "change_prev": m["change_prev"], "change_year": m["change_year"]} for m in ms[:MAX_FIGURES]]
        companies.append(row)
    rows = [_headline_row(c["symbol"], c["name"], stored(c["symbol"]), sec["span"]) for c in companies]
    return {"category": category, "label": sec["label"], "span": sec["span"], "months": months, "companies": companies,
            "total": category_total(rows) if not symbol else None, "note": NOTE,
            "categories": [{"id": k, "label": v["label"]} for k, v in SECTORS.items()]}


def latest_line(symbol: str, since: str | None = None) -> str | None:
    """The newest update's headline in words, when it was filed on or after `since` (for My Stocks and alerts)."""
    reads = stored(symbol)
    if not reads:
        return None
    newest = max(reads.values(), key=lambda r: r.get("at") or "")
    if since and (newest.get("at") or "") < since:
        return None
    return words(headline(series(reads)))


# ---------- the job and the alert ----------
def alert_symbols() -> list[str]:
    """Indian stocks with an active "new business update" alert, from everyone's alerts."""
    from .stock_alerts import KEY as ALERTS
    out = set()
    for _, raw in db.all_settings_with_prefix(ALERTS):
        for a in db.json_value(raw, {}).get("items") or []:
            if isinstance(a, dict) and a.get("kind") == "bizupdate" and a.get("status") == "active" and a.get("region") == "IN":
                out.add(str(a.get("symbol") or "").upper())
    return sorted(s for s in out if SYMBOL.match(s))[:300]


def alert_rows(symbol: str, items: list[dict], since: str) -> list[dict]:
    """Business updates filed since `since`, as events for the stock alerts (kind "bizupdate")."""
    line = latest_line(symbol)
    return [{"kind": "bizupdate", "symbol": symbol, "id": f"bu:{u['id']}", "filed": u["at"][:10], "title": u["title"],
             "text": line} for u in updates(items) if u["at"] >= since]


def user_symbols() -> list[str]:
    """Indian stocks in the most holdings and watchlists, beyond the sector lists (up to USER_STOCKS), so "My stocks"
    has figures to show."""
    from .holdings import KEY as HOLD
    listed = {s for v in SECTORS.values() for s, _ in v["symbols"]}
    count: dict[str, int] = {}
    try:
        for prefix in (HOLD, "watchlist:"):
            for _, raw in db.all_settings_with_prefix(prefix):
                for i in (db.json_value(raw, {}).get("items") or []):
                    sym = str(i.get("symbol") or "").upper() if isinstance(i, dict) else ""
                    if sym and sym not in listed and SYMBOL.match(sym) and i.get("region", "IN") == "IN" and not sym.isdigit():
                        count[sym] = count.get(sym, 0) + 1
    except Exception:
        return []
    return [s for s, _ in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:USER_STOCKS]]


def rotated(symbols: list[str], day: date) -> list[str]:
    """The day's order of the companies: the alphabetical list started at a different place each day, so when the day's AI
    budget runs out part-way (a new reader re-reading every stored filing), the same end of the alphabet doesn't wait every
    day (LIVE8B-002: VSTTILLERS' filings kept the old reader's year-ago figures while the budget went on A to T)."""
    if not symbols:
        return symbols
    k = int(day.toordinal() * 0.618034 * len(symbols)) % len(symbols)     # a golden-ratio step: the starts spread over the list
    return symbols[k:] + symbols[:k]


class Job:
    """Once a day in the evening: for every company on the sector lists and every stock with a business-update alert,
    read the updates filed in the last few weeks that aren't read yet, then fire the alerts on the new ones."""

    def __init__(self, fire, alert_symbols, name="biz-updates"):
        self.fire, self.alert_symbols, self.name = fire, alert_symbols, name
        self.status = {"last_run": None, "read": 0, "fired": 0, "last_error": None}
        self.last_day = None

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name=self.name).start()

    def _loop(self):
        while True:
            try:
                if leader.leading():      # another container leads: it runs this pass
                    self.tick(datetime.now(timezone.utc))
            except Exception as e:
                self.status["last_error"] = str(e)[:200]
                print("business updates:", e)
            time.sleep(300)

    def due(self, now: datetime) -> date | None:
        local = now.astimezone(IST)
        day = local.date()
        if local.strftime("%H:%M") < RUN_AT or self.last_day == day:
            return None
        if db.get_setting("newsjob:bizupd") == day.isoformat():
            self.last_day = day
            return None
        return day

    def run(self, now: datetime) -> dict:
        feed, docs_api, ai = _wire["feed"](), _wire["docs"](), _wire["ai"]() if _wire["ai"] else None
        since = (now.astimezone(IST) - timedelta(days=JOB_DAYS)).date().isoformat()
        symbols = sorted({s for v in SECTORS.values() for s, _ in v["symbols"]} | set(self.alert_symbols())
                         | set(user_symbols()) | set(index_symbols()))      # and the NIFTY 100, so none of it stays "not looked at" (LO1-3)
        symbols = rotated(symbols, now.astimezone(IST).date())
        rows, read, problems = [], 0, []
        for sym in symbols:
            try:
                items = feed_items(feed, sym)
            except SourceError as e:
                problems.append(f"{sym}: {e}")
                continue
            try:
                ups = updates(items)
                mark_checked(sym, len(ups), now, max((u["at"] for u in ups), default=None))
            except Exception as e:                           # a store that can't be written leaves the company "not looked at", nothing else
                problems.append(f"{sym}: {str(e)[:80]}")
            try:
                short = len({r.get("period") for r in stored(sym).values() if r.get("period")}) < BACKFILL_MONTHS
                with memguard.heavy("biz-updates"):          # a company's new filings read (PDFs, then the AI) in their turn (MEM-001)
                    with AI.bulk():                  # the daily job: Claude Haiku only, Sonnet is kept for people's own reads
                        got = read_new(sym, items, docs_api, ai, limit=2 if short else 3, since=None if short else since)
            except Exception as e:                          # the AI being down mustn't stop the alerts on filings
                got = {"read": 0, "problems": [str(e)[:120]]}
            read += got["read"]
            rows += alert_rows(sym, items, (now.astimezone(IST) - timedelta(days=3)).date().isoformat())
        fired = self.fire(rows, now) if rows else 0
        self.status.update(last_run=now.isoformat(timespec="minutes"), read=read, fired=fired,
                           last_error="; ".join(problems[:3]) or None)
        return {"read": read, "fired": fired, "problems": problems}

    def tick(self, now: datetime):
        day = self.due(now)
        if not day:
            return None
        self.last_day = day
        db.set_setting("newsjob:bizupd", day.isoformat())
        return self.run(now)


# ---------- the routes ----------
router = APIRouter(tags=["invest"])


def _allowed(profile: dict) -> bool:
    return allows(plan_of(profile), "biz_updates")


def _symbol(symbol: str) -> str:
    sym = str(symbol or "").strip().upper()
    if not SYMBOL.match(sym):
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    return sym


def feed_items(feed, sym: str, days: int = LOOKBACK_DAYS) -> list[dict]:
    """A company's filings from every exchange it files on (NSE and BSE) when the feed can say, else the feed's own."""
    both = getattr(feed, "announcements_both", None)
    return both(sym, days) if both else feed.announcements(sym, days)


FIRST_READ_WAIT = 1.5                # seconds a page waits for a company's first list read; then "pending" and it asks again (LIVE4-022; perf142: 6 s held the company page 7.2 s)


def _items(sym: str, wait: float | None = None) -> tuple[list[dict], list[str]]:
    from . import swr
    try:
        # the last list at once, read again behind it after an hour (R46-004: 3 to 9 s each time the cache ran out)
        return swr.get(("biz", sym), lambda: feed_items(_wire["feed"](), sym), wait=wait), []
    except SourceError as e:
        return [], [str(e)]


@router.get("/research/business-updates/{symbol}")
def business_updates(symbol: str, profile=Depends(current_profile)):
    """One Indian company's monthly or quarterly business updates: the filings for everyone; the figures read from them,
    with the changes and the chart, on Basic and up. `pending`: the company's first list read is still going on (the page asks again
    in a moment), so a slow exchange never holds the request until the host gives up on it."""
    from . import swr
    sym = _symbol(symbol)
    try:
        items, problems = _items(sym, wait=FIRST_READ_WAIT)
    except swr.Pending:
        return ok({**view(sym, [], _allowed(profile), []), "pending": True})
    return ok(view(sym, items, _allowed(profile), problems))


@router.post("/research/business-updates/{symbol}/read")
def business_updates_read(symbol: str, profile=Depends(current_profile)):
    """Read the newest business updates not read yet (a few at a time; each is read once for everyone)."""
    sym = _symbol(symbol)
    if not _allowed(profile):
        err(402, "upgrade_required", f"Business updates read into numbers are on the {PLANS[FEATURE_PLAN['biz_updates']]['name']} plan.")
    items, problems = _items(sym)
    if problems and not items:
        err(503, "filings_unavailable", problems[0])
    try:
        got = read_new(sym, items, _wire["docs"](), _wire["ai"]() if _wire["ai"] else None)
    except AIError as e:
        err(503, "ai_unavailable", str(e))
    return ok({**view(sym, items, True, got["problems"]), "just_read": got["read"]})


@router.get("/invest/business-updates")
def business_updates_sector(sector: str = "autos", profile=Depends(current_profile)):
    """A sector's latest figures side by side, alphabetical, and the month-by-month comparison. Basic and up."""
    if sector not in SECTORS:
        err(404, "no_sector", "That sector isn't on the list.")
    if not _allowed(profile):
        err(402, "upgrade_required", f"The sector view of business updates is on the {PLANS[FEATURE_PLAN['biz_updates']]['name']} plan.")
    return ok({**sector_view(sector), "compare": compare_view(sector)})


@router.get("/invest/business-updates/series/{category}")
def business_updates_series(category: str, symbol: str = "", months: int = CHART_MONTHS, every: bool = False, profile=Depends(current_profile)):
    """The figures of a category as data for other pages: each company's headline measure by period (up to 24 months), the changes on
    the previous period and on the year, the source of each point and the category total where the figures add up. `symbol` narrows it
    to one company; `every` adds each company's other measures. Basic and up."""
    if category not in SECTORS:
        err(404, "no_sector", "That category isn't on the list.")
    sym = _symbol(symbol) if symbol else None
    if sym and sym not in {s for s, _ in SECTORS[category]["symbols"]}:
        err(404, "no_company", "That company isn't on this category's list.")
    if not _allowed(profile):
        err(402, "upgrade_required", f"Business updates read into numbers are on the {PLANS[FEATURE_PLAN['biz_updates']]['name']} plan.")
    return ok(series_of(category, sym, max(1, min(CHART_MONTHS, months)), every))


@router.get("/invest/business-updates/mine")
def business_updates_mine(profile=Depends(current_profile)):
    """The business updates of the user's own stocks: holdings first, then watchlist. Basic and up."""
    if not _allowed(profile):
        err(402, "upgrade_required", f"Business updates for your stocks are on the {PLANS[FEATURE_PLAN['biz_updates']]['name']} plan.")
    return ok(my_view(profile["id"]))
