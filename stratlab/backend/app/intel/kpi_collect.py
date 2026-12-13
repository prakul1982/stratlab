"""Sector figures from the companies' own filings, for the theme engine's lens pages (data lane, 13 Dec 2026).

The lens pages read each family's own measures (banks' CASA and NIM, cement's volume, capacity and EBITDA a tonne, hospitals' beds,
occupancy, ARPOB and length of stay, insurers' VNB margin and APE, telecom's ARPU and subscribers) from what the app stores: business
updates (biz_updates), the exchange's results XBRL (sector_metrics: banks' GNPA and credit cost, insurers' ratios) and the quote-checked
document read (deepdive). Production stored almost none of the presentation measures: the document read is made only when a person asks
for it. This collector makes that read, for the companies the engine's themes count, one company at a time, and keeps what it finds where the
engine's readers already look (figures/readers.documents_reader merges it into the company's document read).

What is read, in order of trust:
1. Nothing that a structured filing already gives: autos' monthly units are the business updates' (biz_updates' own daily job), banks' GNPA
   and credit cost and insurers' solvency, claims and persistency are the results XBRL's (sector_metrics). Those families' measures are
   not asked for here.
2. The company's latest investor presentation (or the quarterly report it files as one): from the filings index first (doc_store: the text
   the nightly worker already keeps, no network read at all); only when the index holds none from the last FRESH_DAYS, the exchange's own
   list of the company's filings and the document itself (deepdive.documents / deepdive.readable, the deep dive's readers), never in the
   QUIET hours when the exchanges turn readers away, at most LOOKUPS_PER_DAY lists a day.
3. One AI read of that document (ai_providers.complete, a background job: bulk), asked only for the family's measures and, for a counted
   conglomerate with no stored segments, its reported segment revenue.

Every figure is kept only when all of these hold (`check_figure`), else it is held with why (never shown, never guessed):
- its quote is in the document word for word (case, spacing and the rupee glyph aside) and holds the number as written;
- its period is named: in its quote, by the column headings of its table (the figure must sit in its period's column), or it is the
  document's own quarter (the latest quarter end before it was filed, at most LAG_DAYS before);
- its unit is the measure's and is written beside it (the quote, or the table's heading within WINDOW characters);
- it is no plan, target or guidance, and within its measure's plausible range (F7: kpi_catalog's, or sector_ops.RULES' for a profile
  measure); a change on a year earlier is kept only when its own number is in the quote.
Cement's EBITDA a tonne is never taken as stated: the readers work it out from the EBITDA and the sales volume of the same period in the same
document (sector_reads._cement_matched); a stated figure is only a check: when the two disagree by more than EBITDA_T_GAP, the EBITDA is held.
A segment split is kept whole or not at all: every segment of one period and unit, each quote-checked, eliminations and unallocated lines
left out, a segment that is the sum of others (a parent) dropped, shares of the listed segments.

Bounded (Railway's $20 a month, the AI budget): no thread of its own. The theme re-check job's idle turn (theme_recheck.Job.tick, every
IDLE seconds while no theme waits, leader only, in the memory guard's turn) calls `tick`, which reads at most PER_TICK companies, at most
PER_DAY document reads a day (KPI_READS_PER_DAY; 0 turns it off). Only companies of themes people open on the engine are read: an engine
build (serve.dive_for / serve.shadow) notes its counted members (`note_theme`), the largest PER_THEME of each theme, the largest first. A
company's read is kept per document (KEY): read again only when a newer document is filed, or when what is wanted of it grew. One document's
text at a time (MAX_CHARS at most), dropped when its read is done."""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

IST = timezone(timedelta(hours=5, minutes=30))
VERSION = 1
KEY = "kpiread:v1:"             # kpiread:v1:<SYMBOL>: the company's read (its document, figures, segments, held figures, tries)
WANT_KEY = "kpiread:want"       # {"<SYMBOL>": {"fam", "rev", "rank", "seg", "themes", "day"}}: the companies the opened themes count
DAY_KEY = "kpiread:day:"        # kpiread:day:<YYYY-MM-DD (IST)>: {"reads", "lookups"}
STATUS_KEY = "kpiread:status"   # the last read, for Admin
LOOKED_KEY = "kpiread:looked"   # {"<SYMBOL>": when its latest document was last looked for}: one read a turn, not one a company
PER_DAY = 20                    # document reads (AI) a day; KPI_READS_PER_DAY overrides, 0 is off
LOOKUPS_PER_DAY = 40            # exchange filing lists looked up a day (only for a company the index holds no recent document of)
PER_TICK = 1                    # companies read in one idle turn
SCAN = 40                       # companies of the list looked at in one idle turn
PER_THEME = 10                  # largest counted members a theme notes
MAX_WANT = 300
WANT_DAYS = 30                  # a company no opened theme has noted for this long leaves the list
DOC_DAYS = 200                  # documents filed this recently are read
FRESH_DAYS = 100                # an indexed document this recent is the latest quarter's: no exchange lookup
LAG_DAYS = 100                  # a document's own quarter ends at most this long before it was filed (sector_ops.LAG_DAYS)
CHECK_HOURS = 20                # a company's latest document looked for at most this often
LOOKUP_DAYS = 3                 # ...and the exchange's list of its filings at most this often
RETRY_HOURS = 24                # a read that failed is tried again after this long...
MAX_TRIES = 2                   # ...at most this many times a document
MAX_CHARS = 160_000             # a document's text read at most
EXCERPT = 14_000                # the excerpts the AI reads
WINDOW = 1500                   # characters before a quote where its table's period headings and unit are looked for
AFTER = 300                     # ...and after it, for the unit (a chart's title under its figures)
NAMED = 400                     # characters before a quote where a table row's column heading may name its measure
EBITDA_T_GAP = 0.10             # a worked-out EBITDA a tonne this far from the one the document states: the EBITDA is held
QUIET = ("22:00", "07:00")      # IST: no exchange or company-site read (the sources turn readers away at night): the index only
KINDS = ("presentation",)


class Item(NamedTuple):
    key: str                    # kpi_catalog key, metric_registry id (a sector_ops profile measure) or "ebitda_q" / "ebitda_t_stated"
    name: str                   # the measure name written, which the readers' names say (kpi_catalog.names, sector_reads._EBITDA ...)
    kind: str                   # pct | money (₹ crore) | rate (₹ a unit) | count | million | mtonnes | days | gb
    ask: str                    # what the AI is asked for
    words: str                  # where in the document to look (regex for the excerpts)
    lo: float                   # plausible range (F7), in the stored unit
    hi: float
    change: bool = False        # its change on a year earlier is asked too (a growth KPI reads it: ape_growth, subscriber_growth)
    keep: bool = True           # False: a check only (cement's stated EBITDA a tonne), never kept as a figure


FAMILIES: dict[str, tuple[Item, ...]] = {
    "banks": (
        Item("casa", "CASA ratio", "pct", "CASA ratio: current and savings deposits over total deposits at the period's end (not an average)",
             r"\bCASA\b", 5, 80),
        Item("nim", "Net interest margin", "pct", "net interest margin (NIM) of the period, as stated (not a core or excluding figure)",
             r"net interest margin|\bNIM\b", 1, 12),
    ),
    "cement": (
        Item("ebitda_q", "EBITDA", "money", "EBITDA of the period for the company as a whole (consolidated if stated), in rupees",
             r"\bEBITDA\b", -50_000, 200_000),
        Item("cem_volume", "Cement sales volume", "mtonnes", "cement sales volume of the same period (tonnes sold, not production), "
             "for the company as a whole", r"volume|despatch|dispatch|\bMnT\b|\bmtpa\b", 0.05, 80),
        Item("cem_capacity", "Installed cement capacity", "mtonnes", "installed cement (grinding) capacity at the period's end, in million "
             "tonnes a year; never a planned or target capacity", r"capacity|\bmtpa\b", 0.3, 600),
        Item("cem_util", "Capacity utilisation", "pct", "cement capacity utilisation of the period", r"utili[sz]ation", 20, 130),
        Item("cem_realisation", "Cement realisation per tonne", "rate", "cement realisation (revenue) per tonne of the period, in rupees",
             r"reali[sz]ation", 1500, 20_000),
        Item("ebitda_t_stated", "EBITDA per tonne (stated)", "rate", "EBITDA per tonne of the period as the document states it, in rupees",
             r"EBITDA\s*(?:₹|rs\.?)?\s*(?:/|per)\s*(?:t\b|mt\b|tonne)", 100, 6000, keep=False),
    ),
    "hospitals": (
        Item("beds_op", "Operational beds", "count", "operational (operating) beds at the period's end, for the company as a whole",
             r"\bbeds?\b", 10, 500_000),
        Item("occupancy", "Bed occupancy", "pct", "bed occupancy of the period, for the company as a whole", r"occupan", 10, 100),
        Item("arpob", "ARPOB", "rate", "average revenue per occupied bed (ARPOB) a day, in rupees", r"\bARPOB\b|revenue per occupied bed",
             3000, 1_000_000),
        Item("alos", "Average length of stay", "days", "average length of stay (ALOS), in days", r"\bALOS\b|length of stay", 1, 15),
    ),
    "insurance": (
        Item("vnb_margin", "VNB margin", "pct", "VNB margin (new business margin) of the period", r"\bVNB\b|new business margin", 5, 50),
        Item("vnb", "Value of new business", "money", "value of new business (VNB) of the period, in rupees", r"\bVNB\b|value of new business",
             1, 1_000_000),
        Item("ape", "APE", "money", "total annualised premium equivalent (APE) of the period, in rupees, with its change on a year earlier",
             r"\bAPE\b|annuali[sz]ed premium", 1, 10_000_000, change=True),
    ),
    "telecom": (
        Item("arpu", "ARPU", "rate", "mobile ARPU (average revenue per user a month) in India, in rupees", r"\bARPU\b|revenue per user", 50, 1000),
        Item("subscribers", "Mobile subscribers", "million", "mobile customers (subscribers) in India at the period's end, with their change "
             "on a year earlier", r"customer base|subscriber|\bcustomers\b", 0.1, 2000, change=True),
        Item("churn", "Monthly churn", "pct", "monthly churn of mobile customers", r"\bchurn\b", 0, 20),
        Item("data_per_user", "Data usage per user", "gb", "mobile data usage per customer a month, in GB", r"data usage|\bGBs?\b", 0.5, 200),
    ),
}
# what a family's lens needs that a structured filing gives, so nothing is asked here (the report and Admin say it)
FROM_FILINGS = {"autos": "monthly units from the business updates filed with the exchange (biz_updates)",
                "banks": "GNPA, NNPA, credit cost, ROA and CET1 from the results XBRL filed with the exchange (sector_metrics)",
                "insurance": "solvency, claims, combined ratio and persistency from the results XBRL (sector_metrics)"}
SEGMENT_WORDS = r"segment|revenue from operations|segment revenue"
_NOT_SEGMENT = re.compile(r"inter-?\s?segment|eliminat|unallocat|reconcil|\btotal\b|less:|corporate|others? \(net\)|grand", re.I)
_PLAN = re.compile(r"\b(?:target|targets|guidance|guided|planned|plans? to|expected to|expects?|aims?|by FY\s?'?\d|will be|will reach|"
                   r"pipeline|under construction|upcoming|proposed)\b", re.I)

SYSTEM = """You copy a listed company's own operating figures out of excerpts of its latest investor presentation (or results report).
Return {"figures": [{"key": "one of the keys listed", "value": "the number exactly as the excerpt writes it, digits and separators only",
  "unit": "its unit as the excerpt writes it (%, Rs crore, Mnt, MTPA, beds, days, Rs, GBs, 000's...)",
  "period": "the period it is for, as the excerpt names it (Q2 FY27, Sep-26, 9M FY26, H1 FY27, FY26)",
  "change": "its change on the same period a year earlier as the excerpt states it (e.g. 11% YoY), else null",
  "quote": "the shortest run of the excerpt's words that holds the figure, copied character for character (a table row as it stands)"}],
 "segments": [{"name": "the segment as reported", "value": "its revenue as written", "unit": "...", "period": "...", "quote": "..."}]}
Rules:
- Only the keys asked for, at most one figure each, for the company as a whole and for the latest period the excerpts report.
- Never a target, guidance, plan, an industry's or a peer's figure, and never a figure you worked out: copy what is written.
- In a table, take the figure in the latest period's column; the quote is the row as it is written.
- Leave a key out when you are not sure. An empty list is a good answer.
- "segments" only when asked: each reported business segment's revenue for the latest period, in one unit; no eliminations, no total.
- Reply with ONLY one JSON object."""

_wire: dict = {"ask": None, "feed": None, "docs": None}


def setup(ask=None, feed=None, docs=None) -> None:
    """Where the AI, the exchange's filings and the documents come from: main.py's (each a callable giving it), or a test's fakes."""
    _wire.update(ask=ask, feed=feed, docs=docs)


def _get(fn):
    try:
        return fn() if callable(fn) else None
    except Exception:
        return None


def per_day(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(0, int(str(env.get("KPI_READS_PER_DAY", PER_DAY)).strip()))
    except ValueError:
        return PER_DAY


def items_for(family: str) -> tuple[Item, ...]:
    return FAMILIES.get(str(family or "").strip().lower(), ())


# ---------- the text: exact quotes, periods, numbers ----------
_SPACE = re.compile(r"\s+")


def _norm_char(c: str) -> str:
    return {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "`": "₹", " ": " "}.get(c, c)


def compact(text: str) -> tuple[str, list[int]]:
    """The text lower-cased with every space left out and its quote marks, dashes and rupee glyphs made one ("`" is how some PDFs
    write "₹"), with each kept character's place in the text."""
    out, where = [], []
    for i, c in enumerate(text or ""):
        if c.isspace():
            continue
        out.append(_norm_char(c).lower())
        where.append(i)
    return "".join(out), where


def locate(quote: str, text: str, packed: tuple[str, list[int]] | None = None) -> tuple[int, int] | None:
    """Where the quote stands in the text, word for word (spacing, case, quote marks and the rupee glyph aside): (start, end) in the
    text, or None. "Rs." and "₹" are not made one: the quote is the document's own writing."""
    q, _ = compact(quote)
    if len(q) < 6:
        return None
    t, where = packed or compact(text)
    i = t.find(q)
    if i < 0:
        return None
    return where[i], where[i + len(q) - 1] + 1


_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTHS = (r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|"
           r"sep|oct|nov|dec)(?![a-z])\.?")
LABEL = re.compile(
    r"\b(?P<fy>[QH][1-4]|9M)\s?['’]?\s?FY\s?['’]?(?P<fyy>\d{2}(?:\d{2})?)\b"
    r"|\b(?P<qn>[1-4])Q\s?['’]?\s?FY\s?['’]?(?P<qny>\d{2}(?:\d{2})?)\b"
    r"|\b(?P<eword>quarter|three months|six months|nine months|year) ended\s+(?:on\s+)?" + _MONTHS.replace("(", "(?P<emon>", 1)
    + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?P<ey>20\d{2})\b"
    r"|\b" + _MONTHS.replace("(", "(?P<dmon>", 1) + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?P<dy>20\d{2})\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTHS.replace("(", "(?P<dmon2>", 1) + r",?\s+(?P<dy2>20\d{2})\b"
    r"|\b(?P<dd>[0-3]\d)[./-](?P<dm>[01]\d)[./-](?P<dyy>20\d{2})\b"
    r"|\b(?P<fyonly>FY)\s?['’]?(?P<fyo>\d{2}(?:\d{2})?)\b"
    r"|\b" + _MONTHS.replace("(", "(?P<mon>", 1) + r"(?:\s?['’\-]\s?(?P<my>\d{2})|\s?(?P<my4>20\d{2})|(?P<my2>\d{2}))\b(?!\s?,?\s?\d)", re.I)
SPANS = {"quarter": 3, "half": 6, "nine_months": 9, "year": 12, "point": None}


def _month_end(y: int, m: int) -> date:
    from calendar import monthrange
    return date(y, m, monthrange(y, m)[1])


def _label_of(m: re.Match) -> tuple[date, str] | None:
    """A period heading as (its last day, its span)."""
    g = m.groupdict()
    try:
        if g.get("fy"):
            y = int(g["fyy"][-2:]) + 2000
            k = g["fy"].upper()
            if k in ("Q1", "Q2", "Q3", "Q4"):
                return _month_end(y if k == "Q4" else y - 1, {"Q1": 6, "Q2": 9, "Q3": 12, "Q4": 3}[k]), "quarter"
            if k in ("H1", "H2"):
                return _month_end(y if k == "H2" else y - 1, 9 if k == "H1" else 3), "half"
            return _month_end(y - 1, 12), "nine_months"
        if g.get("qn"):
            k, y = int(g["qn"]), int(g["qny"][-2:]) + 2000
            return _month_end(y if k == 4 else y - 1, {1: 6, 2: 9, 3: 12, 4: 3}[k]), "quarter"
        if g.get("emon"):
            word = g["eword"].split()[0].lower()
            span = {"quarter": "quarter", "three": "quarter", "six": "half", "nine": "nine_months", "year": "year"}[word]
            return _month_end(int(g["ey"]), _MON[g["emon"][:3].lower()]), span
        if g.get("dmon") or g.get("dmon2"):
            return _month_end(int(g.get("dy") or g["dy2"]), _MON[(g.get("dmon") or g["dmon2"])[:3].lower()]), "point"
        if g.get("dm"):
            return _month_end(int(g["dyy"]), int(g["dm"])), "point"
        if g.get("fyonly"):
            return _month_end(int(g["fyo"][-2:]) + 2000, 3), "year"
        if g.get("mon"):
            y = int(g.get("my") or g.get("my4") or g["my2"])
            return _month_end(y if y > 100 else 2000 + y, _MON[g["mon"][:3].lower()]), "point"
    except (ValueError, KeyError):
        return None
    return None


def labels(text: str) -> list[tuple[date, str, int, int]]:
    """The period headings in a text, in order: (last day, span, start, end)."""
    out = []
    for m in LABEL.finditer(text or ""):
        got = _label_of(m)
        if got:
            out.append((got[0], got[1], m.start(), m.end()))
    return out


def period_of(text: str) -> tuple[date, str] | None:
    """The period the AI names (its first heading), or None when it names none."""
    got = labels(str(text or ""))
    return (got[0][0], got[0][1]) if got else None


def canonical(end: date, span: str) -> str:
    """A period said one way, which measures._doc_period reads back to the same end and span ("Q2 FY27", "H1 FY27", "9M FY27", "FY26",
    "Sep 2026")."""
    fy = end.year + (1 if end.month > 3 else 0)
    if span == "quarter":
        q = {6: 1, 9: 2, 12: 3, 3: 4}.get(end.month)
        return f"Q{q} FY{fy % 100:02d}" if q else end.strftime("%b %Y")
    if span == "half":
        return f"H{1 if end.month == 9 else 2} FY{fy % 100:02d}"
    if span == "nine_months":
        return f"9M FY{fy % 100:02d}"
    if span == "year":
        return f"FY{fy % 100:02d}"
    return end.strftime("%b %Y")


def label_words(end: date, span: str) -> str:
    """The period as the registry's figures say it ("Quarter to Sep 2026"), for a profile measure (sector_kpis.kpi_value)."""
    mon = end.strftime("%b %Y")
    return {"quarter": f"Quarter to {mon}", "half": f"Six months to {mon}", "nine_months": f"Nine months to {mon}",
            "year": f"Year to {mon}"}.get(span, mon)


def _same(a: tuple[date, str], b: tuple[date, str]) -> bool:
    """Two periods are one: the same last month, and the same span unless one is a date (a month's column heading)."""
    return (a[0].year, a[0].month) == (b[0].year, b[0].month) and (a[1] == b[1] or "point" in (a[1], b[1]))


_NUMBER = re.compile(r"(?<![A-Za-z0-9.])\(?([-+]?\d[\d,]*(?:\.\d+)?)\)?(\s?%)?")
_THOUSANDS = re.compile(r"\b000['’]s\b|['’]000\b|\(000s?\)|\b000s\b", re.I)


def numbers(quote: str, pct: bool) -> list[tuple[str, float]]:
    """The numbers of one kind in a quote (percentages, or plain numbers), in order, each as written and as a value: the period headings'
    digits, a "000's" unit and a digit joined to a word ("4G", "Q2") are not numbers."""
    q = _THOUSANDS.sub(lambda m: " " * len(m.group(0)), quote or "")
    spans = [(a, b) for _, _, a, b in labels(q)]
    out = []
    for m in _NUMBER.finditer(q):
        if any(a <= m.start(1) < b for a, b in spans):
            continue
        nxt = q[m.end(1):m.end(1) + 1]
        if nxt.isalpha() and not m.group(2) and not re.match(r"(?:mn|bn|cr|k\b|mt|gb|x\b)", q[m.end(1):m.end(1) + 3], re.I):
            continue                                              # "4G", "2W": part of a word
        if bool(m.group(2)) != pct:
            continue
        raw = m.group(1).replace(",", "")
        try:
            out.append((m.group(1), abs(float(raw))))
        except ValueError:
            continue
    return out


def written(value) -> tuple[str, float] | None:
    """The AI's "value" as written and as a number ("3,77,652" -> 377652.0); None when it is no number."""
    s = str(value if value is not None else "").strip().replace("−", "-")
    m = re.fullmatch(r"([(+-]?)\s*(\d[\d,]*(?:\.\d+)?)\s*\)?\s*%?", s)
    if not m:
        return None
    try:
        v = float(m.group(2).replace(",", ""))
    except ValueError:
        return None
    return m.group(2), (-v if m.group(1) in ("-", "(") else v)


def _equal(a: float, b: float, shown: str) -> bool:
    step = 0.5 * 10 ** -len(shown.partition(".")[2])
    return abs(a - b) <= step + 1e-9


def heading(before: str) -> list[tuple[date, str]]:
    """The period headings of the table a quote is in: the last run of two or more headings in the text before it, each within 40
    characters of the next (a row of column headings); [] when there is none."""
    got = labels(before)
    if len(got) < 2:
        return []
    run = [got[-1]]
    for lab in reversed(got[:-1]):
        if run[0][2] - lab[3] <= 40:
            run.insert(0, lab)
        else:
            break
    heads = [(d, s) for d, s, _, _ in run]
    return heads if len(heads) >= 2 and len(set(heads)) == len(heads) else []      # a page's title beside its heading is no column row


def own_period(filed: date) -> date | None:
    """The document's own quarter: the latest quarter end before it was filed, at most LAG_DAYS before (sector_ops' rule)."""
    y, m = filed.year, filed.month
    while True:
        if m in (3, 6, 9, 12) and _month_end(y, m) < filed:
            end = _month_end(y, m)
            return end if (filed - end).days <= LAG_DAYS else None
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def column(value: tuple[str, float], period: tuple[date, str], quote: str, before: str, pct: bool, filed: date) -> str | None:
    """None when the figure is its period's in its quote, else why not (see the module's rule)."""
    toks = numbers(quote, pct)
    hits = [i for i, (shown, v) in enumerate(toks) if _equal(v, abs(value[1]), shown) or _equal(abs(value[1]), v, value[0])]
    if not hits:
        return "the figure is not in its quote"
    in_quote = [(d, s) for d, s, _, _ in labels(_THOUSANDS.sub(" ", quote))]
    heads = in_quote if len(in_quote) >= 2 else heading(before)
    if len(in_quote) == 1 and not _same(in_quote[0], period):
        return f"its quote names {canonical(*in_quote[0])}, not {canonical(*period)}"
    if len(heads) >= 2:
        cols = [i for i, h in enumerate(heads) if _same(h, period)]
        if len(cols) != 1:
            return f"its table's headings name {canonical(*period)} {'more than once' if cols else 'nowhere'}"
        if len(toks) != len(heads):
            return f"its table row holds {len(toks)} figures under {len(heads)} period headings: its column can't be told"
        return None if cols[0] in hits else f"the figure is not in {canonical(*period)}'s column"
    if len(in_quote) == 1:
        return None if len(hits) == 1 else "its quote holds the figure more than once"
    own = own_period(filed)
    if own is None or (period[0].year, period[0].month) != (own.year, own.month):
        return f"no heading beside it names {canonical(*period)}, and it is not the document's own quarter"
    return None if len(hits) == 1 else "its quote holds the figure more than once"


# ---------- units ----------
_RUPEE = re.compile(r"₹|\brs\b\.?|\brs\.|\binr\b|`", re.I)
_SCALES = (("lakh crore", r"lakh\s*crores?|\blcr\b", 1e12), ("crore", r"crores?|\bcrs?\b|\bcr\.", 1e7), ("billion", r"billions?|\bbn\b", 1e9),
           ("million", r"millions?|\bmn\b|\bmio\b|\bmln\b", 1e6), ("lakh", r"lakhs?|\blacs?\b", 1e5),
           ("thousand", r"thousands?|\b000['’]?s\b|['’]000\b|\(000s?\)|\bk\b", 1e3))


def _scale(unit: str) -> tuple[str, str, float] | None:
    for name, rx, k in _SCALES:
        if re.search(rx, unit or "", re.I):
            return name, rx, k
    return None


def in_unit(kind: str, v: float, unit: str, near: str) -> tuple[float | None, str]:
    """The figure in its measure's stored unit, and why not when it can't be: the unit the AI names must be the measure's kind and be
    written beside the figure (`near`: its quote and the text about it)."""
    u = str(unit or "").strip()
    sc = _scale(u)
    if kind == "pct":
        return (v, "") if "%" in u or re.search(r"per ?cent", u, re.I) else (None, f"a share's unit is %, not {u or 'none'}")
    if kind in ("money", "rate"):
        if re.search(r"\$|\busd\b|us\$|€|£", u, re.I):
            return None, f"not in rupees: {u}"
        if kind == "money":
            if sc is None or sc[0] == "thousand":
                return None, f"an amount needs its scale (crore, million...): {u or 'none'}"
            if not re.search(sc[1], near, re.I):
                return None, f"its unit ({sc[0]}) is not written beside it"
            if not (_RUPEE.search(u) or sc[0] in ("crore", "lakh crore")) or not (_RUPEE.search(near) or re.search(r"crore", near, re.I)):
                return None, "not said to be in rupees beside it"
            return v * sc[2] / 1e7, ""
        if not _RUPEE.search(near):
            return None, "the rupee is not written beside it"
        if sc is not None:
            if sc[0] not in ("thousand", "lakh") or not re.search(sc[1], near, re.I):
                return None, f"a rate's scale ({sc[0]}) is not written beside it"
            return v * sc[2], ""
        return v, ""
    if kind in ("count", "million"):
        k = 1.0
        if sc is not None:
            if not re.search(sc[1], near, re.I):
                return None, f"its unit ({sc[0]}) is not written beside it"
            k = sc[2]
        n = v * k
        return (n / 1e6 if kind == "million" else n), ""
    if kind == "mtonnes":
        if re.search(r"million\s*(?:metric\s*)?(?:tonnes?|tons?|t)\b|\bmn\s*t\b|\bmnt\b|\bmmt\b|\bmtpa\b|\bmt\b", u, re.I):
            ok = re.search(r"million\s*(?:metric\s*)?tonnes?|\bmn\s*t|\bmnt\b|\bmmt\b|\bmtpa\b|\bmt\b|million tons", near, re.I)
            if not ok:
                return None, "million tonnes are not written beside it"
            if re.fullmatch(r"(?i)\s*mt\s*", u) and v >= 1000:
                return None, "\"MT\" with a figure this large is tonnes, not million tonnes"
            return v, ""
        if re.search(r"lakh\s*(?:tonnes?|t)\b", u, re.I) and re.search(r"lakh\s*(?:tonnes?|t)\b", near, re.I):
            return v / 10, ""
        return None, f"a volume's unit is million tonnes, not {u or 'none'}"
    if kind == "days":
        return (v, "") if re.search(r"\bdays?\b", u + " " + near, re.I) or re.search(r"\bALOS\b|length of stay", near, re.I) else \
            (None, "days are not written beside it")
    if kind == "gb":
        return (v, "") if re.search(r"\bGBs?\b", u, re.I) and re.search(r"\bGBs?\b", near, re.I) else (None, "GB is not written beside it")
    return None, f"unknown kind {kind}"


def value_text(kind: str, v: float) -> str:
    """The figure written in its stored unit, as the readers parse it (measures.parse_value / in_unit)."""
    x = f"{round(v, 4):g}"
    return {"pct": f"{x}%", "money": f"₹ {x} crore", "rate": f"₹ {x}", "count": f"{x} beds", "million": f"{x} million",
            "mtonnes": f"{x} million tonnes", "days": f"{x} days", "gb": f"{x} GB"}.get(kind, x)


def change_of(change, quote: str) -> float | None:
    """A stated change on a year earlier, in %, kept only when its number is a percentage in the quote (never points or a quarter's)."""
    t = " ".join(str(change or "").replace("−", "-").split())
    m = re.search(r"([+-]?)\s*(\d+(?:\.\d+)?)\s*%", t)
    if not m or re.search(r"bps|basis points|\bpp\b|q-?o-?q|qoq|sequential", t, re.I):
        return None
    v = float(m.group(2))
    if not any(_equal(x, v, s) for s, x in numbers(quote, True)):
        return None
    neg = m.group(1) == "-" or re.search(r"\b(?:down|declin\w*|fell|lower)\b", t, re.I) or re.search(rf"-\s*{re.escape(m.group(2))}\s*%|\(\s*{re.escape(m.group(2))}\s*%?\s*\)", quote)
    return -v if neg else v


# ---------- checking one figure ----------
def check_figure(it: Item, f: dict, text: str, packed, filed: date) -> tuple[dict | None, str]:
    """The figure as kept ({"key", "name", "value", "v", "period", "label", "change", "quote", "stated"}), or None and why it is held."""
    quote = " ".join(str(f.get("quote") or "").split())[:400]
    if not quote or len(re.findall(r"[A-Za-z]", quote)) < 3:
        return None, "no quote with words"
    w = written(f.get("value"))
    if w is None:
        return None, f"its value is no number: {str(f.get('value'))[:40]}"
    at = locate(quote, text, packed)
    if at is None:
        return None, "its quote is not in the document word for word"
    if _PLAN.search(quote):
        return None, "a plan, target or guidance, not a figure of a period"
    if it.words and not re.search(it.words, quote, re.I) and not re.search(it.words, text[max(0, at[0] - NAMED):at[0]], re.I):
        return None, f"neither its quote nor its table's heading names it ({it.name})"
    per = period_of(f.get("period"))
    if per is None:
        return None, f"no period is named: {str(f.get('period'))[:30]}"
    if per[0] > filed or (filed - per[0]).days > 400:
        return None, f"{canonical(*per)} is not a period this document, filed {filed.isoformat()}, reports"
    before = text[max(0, at[0] - WINDOW):at[0]]
    why = column(w, per, quote, before, it.kind == "pct", filed)
    if why:
        return None, why
    near = before + " " + quote + " " + text[at[1]:at[1] + AFTER]
    v, why = in_unit(it.kind, w[1], str(f.get("unit") or ""), near)
    if v is None:
        return None, why
    if not (it.lo <= v <= it.hi):
        return None, f"F7: {v:g} is outside the range {it.lo:g} to {it.hi:g}"
    out = {"key": it.key, "name": it.name, "value": value_text(it.kind, v), "v": round(v, 4), "period": canonical(*per),
           "label": label_words(*per), "end": per[0].isoformat(), "span": per[1], "quote": quote,
           "stated": f"{w[0]} {str(f.get('unit') or '').strip()}".strip()[:60]}
    if it.change:
        ch = change_of(f.get("change"), quote)
        if ch is not None:
            out["change"] = f"{ch:+g}% YoY"
    return out, ""


def check_segments(segs: list, text: str, packed, filed: date) -> tuple[list[dict], str]:
    """The segment split as kept (whole, or [] and why): each segment's revenue quote-checked in its period's column, one period, in ₹
    crore, no eliminations or totals, a parent that is the sum of others dropped, shares of the listed segments."""
    it = Item("segment", "", "money", "", "", 0.01, 10_000_000)
    got, period = [], None
    for s in segs or []:
        if not isinstance(s, dict) or not str(s.get("name") or "").strip():
            continue
        name = " ".join(str(s["name"]).split())[:80]
        if _NOT_SEGMENT.search(name):
            continue
        fig, why = check_figure(it, s, text, packed, filed)
        if fig is None:
            return [], f"{name}: {why}"
        if period is not None and fig["period"] != period:
            return [], f"{name}: of {fig['period']}, the others of {period}"
        period = fig["period"]
        got.append({"name": name, "revenue": fig["v"], "period": fig["period"], "end": fig["end"], "quote": fig["quote"]})
    if len(got) < 2:
        return [], "fewer than two segments with their revenue"
    from itertools import combinations
    parents = set()
    for i, p in enumerate(got):
        others = [j for j in range(len(got)) if j != i]
        for n in range(2, len(others) + 1):
            if any(abs(sum(got[j]["revenue"] for j in c) - p["revenue"]) <= 0.005 * p["revenue"] for c in combinations(others, n)):
                parents.add(i)
                break
    got = [g for i, g in enumerate(got) if i not in parents]
    total = sum(g["revenue"] for g in got)
    if len(got) < 2 or total <= 0:
        return [], "fewer than two segments once a parent was dropped"
    return [{**g, "share_pct": round(g["revenue"] / total * 100, 1), "share_of": "listed segments", "what": ""} for g in got], ""


# ---------- one company's read ----------
def excerpts(text: str, its: tuple[Item, ...], segments: bool) -> str:
    from ..docs import windows
    words = [it.words for it in its] + ([SEGMENT_WORDS] if segments else [])
    return windows(text, words, width=500, limit=EXCERPT)


def ask_text(name: str, symbol: str, family: str, its: tuple[Item, ...], segments: bool, doc: dict, text: str) -> str:
    keys = "\n".join(f"- {it.key}: {it.ask}" for it in its)
    seg = "\nAlso return \"segments\": the reported business segments' revenue for the latest period." if segments else \
        "\nReturn \"segments\": []."
    return (f"COMPANY: {name} ({symbol}, NSE); industry: {family}\nDOCUMENT: {doc.get('title') or 'Investor presentation'}, filed "
            f"{str(doc.get('filed_at') or '')[:10]}\nKEYS:\n{keys or '(none)'}{seg}\n\nEXCERPTS:\n{excerpts(text, its, segments)}")


def read(symbol: str, family: str, doc: dict, text: str, ask, segments: bool = False, name: str = "") -> dict:
    """One document read: the AI asked once, every figure checked (check_figure); cement's worked-out EBITDA a tonne checked against a
    stated one. {"measures", "segments", "held", "asked"}."""
    from ..ai_providers import extract_json
    its = items_for(family)
    filed = date.fromisoformat(str(doc.get("filed_at"))[:10])
    raw = ask(SYSTEM, ask_text(name or symbol, symbol, family, its, segments, doc, text))
    got = extract_json(raw) if isinstance(raw, str) else (raw or {})
    packed = compact(text)
    src = {"title": str(doc.get("title") or "Investor presentation")[:120], "at": str(doc.get("filed_at") or "")[:10],
           "url": str(doc.get("link") or doc.get("url") or ""), "kind": str(doc.get("kind") or "presentation")}
    by_key = {it.key: it for it in its}
    measures, held, seen = [], [], set()
    for f in (got.get("figures") or [])[:20] if isinstance(got, dict) else []:
        it = by_key.get(str((f or {}).get("key") or "")) if isinstance(f, dict) else None
        if it is None or it.key in seen:
            continue
        fig, why = check_figure(it, f, text, packed, filed)
        if fig is None:
            held.append({"key": it.key, "value": str(f.get("value"))[:30], "why": why})
            continue
        seen.add(it.key)
        measures.append({**fig, "source": src})
    stated = next((m for m in measures if m["key"] == "ebitda_t_stated"), None)
    e = next((m for m in measures if m["key"] == "ebitda_q"), None)
    vol = next((m for m in measures if m["key"] == "cem_volume"), None)
    if stated and e and vol and e["end"] == vol["end"] and e["span"] == vol["span"] and vol["v"] > 0:
        worked = e["v"] * 1e7 / (vol["v"] * 1e6)
        if abs(worked - stated["v"]) > EBITDA_T_GAP * stated["v"]:
            measures = [m for m in measures if m["key"] != "ebitda_q"]
            held.append({"key": "ebitda_q", "value": e["stated"], "why": f"EBITDA over volume is ₹{worked:,.0f} a tonne, the document states "
                                                                         f"₹{stated['v']:,.0f}: not one scope"})
    measures = [m for m in measures if by_key[m["key"]].keep]
    segs, seg_why = ([], "")
    if segments:
        segs, seg_why = check_segments((got.get("segments") or []) if isinstance(got, dict) else [], text, packed, filed)
        segs = [{**s, "source": src} for s in segs]
        if seg_why:
            held.append({"key": "segments", "value": "", "why": seg_why})
    return {"measures": measures, "segments": segs, "held": held[:20], "asked": sorted(by_key) + (["segments"] if segments else [])}


# ---------- what is kept ----------
def _db():
    from .. import db
    return db


def stored(symbol: str) -> dict | None:
    try:
        v = json.loads(_db().get_setting(KEY + symbol) or "null")
    except (ValueError, TypeError):
        return None
    return v if isinstance(v, dict) else None


def keys_of(symbols) -> list[str]:
    return [KEY + s for s in symbols]


def save(symbol: str, rec: dict) -> None:
    _db().set_setting(KEY + symbol, json.dumps(rec, ensure_ascii=False, separators=(",", ":")))


def with_collected(business: dict | None, rec: dict | None) -> dict | None:
    """The company's document read (deepdive.stored(...)["business"]) with this collector's figures beside its own measures, and the
    collected segment split where the read has none: the shape figures/readers.documents_reader hands the engine's readers."""
    if not isinstance(rec, dict) or not (rec.get("measures") or rec.get("segments")):
        return business
    out = dict(business or {})
    out["measures"] = [m for m in out.get("measures") or [] if isinstance(m, dict)] + [m for m in rec.get("measures") or [] if isinstance(m, dict)]
    if not out.get("segments") and rec.get("segments"):
        out["segments"] = rec["segments"]
    doc = (rec.get("doc") or {})
    if doc.get("url"):
        out["sources"] = list(out.get("sources") or []) + [{"title": doc.get("title"), "at": doc.get("filed_at"), "url": doc.get("url"),
                                                            "kind": doc.get("kind") or "presentation"}]
    return out


def segments(symbol: str) -> list | None:
    """The collected segment split (deepdive's segment shape: name, share_pct, share_of), or None."""
    rec = stored(symbol)
    return (rec or {}).get("segments") or None


# ---------- the companies the opened themes count ----------
def note_theme(region: str, theme: str, built) -> int:
    """An engine build of a theme someone opened (serve.dive_for / serve.shadow): its counted members whose family this collector reads,
    or a conglomerate counted by a segment that is not stored, the largest PER_THEME first, onto the list `tick` works through. Written only
    when the list changes (at most once a day a company). How many it holds of this theme."""
    if region != "IN":
        return 0
    from ..theme_engine.lens import library
    mem, figures, comps = built.membership, built.figures, built.companies
    fam_of = {}
    for x in mem.layers:
        try:
            fam_of[x.id] = library.family_for(x, mem.name)[0] or x.family
        except Exception:
            fam_of[x.id] = x.family
    rows = []
    for d in mem.decisions:
        if d.role not in ("core", "conglomerate_segment") or d.symbol not in figures:
            continue
        fam = str(fam_of.get(d.layer_id or "", "") or "")
        seg = d.role == "conglomerate_segment" and not (comps.get(d.symbol) and comps[d.symbol].segments)
        if not items_for(fam) and not seg:
            continue
        rv = figures[d.symbol].figures.get("revenue")
        rows.append((float(rv.value) if rv is not None and isinstance(rv.value, (int, float)) else 0.0, d.symbol, fam, seg))
    rows.sort(key=lambda r: (-r[0], r[1]))
    rows = rows[:PER_THEME]
    if not rows:
        return 0
    day = datetime.now(IST).date().isoformat()
    want = load_want()
    before = json.dumps(want, sort_keys=True)
    for rank, (rev, sym, fam, seg) in enumerate(rows):
        w = want.get(sym) or {}
        themes = sorted(set(w.get("themes") or []) | {theme})[:5]
        want[sym] = {"fam": fam or w.get("fam") or "", "rev": round(rev, 1), "rank": min(rank, int(w.get("rank", rank))) if w.get("day") == day
                     else rank, "seg": bool(seg or (w.get("seg") and w.get("day") == day)), "themes": themes, "day": day}
    want = trim(want, day)
    if json.dumps(want, sort_keys=True) != before:
        _db().set_setting(WANT_KEY, json.dumps(want, separators=(",", ":")))
    return len(rows)


def load_want() -> dict:
    try:
        v = json.loads(_db().get_setting(WANT_KEY) or "{}")
    except (ValueError, TypeError):
        return {}
    return {k: x for k, x in v.items() if isinstance(x, dict)} if isinstance(v, dict) else {}


def trim(want: dict, day: str) -> dict:
    """The list without companies no opened theme noted for WANT_DAYS, at most MAX_WANT, the most wanted kept."""
    cut = (date.fromisoformat(day) - timedelta(days=WANT_DAYS)).isoformat()
    keep = {k: v for k, v in want.items() if str(v.get("day") or "") >= cut}
    return dict(sorted(keep.items(), key=lambda kv: order_key(kv[0], kv[1]))[:MAX_WANT])


def order_key(sym: str, w: dict) -> tuple:
    """The largest of each theme first, then the next largest of each (so no theme waits behind another's whole list)."""
    return (int(w.get("rank") or 0), -float(w.get("rev") or 0), sym)


# ---------- the day's budget ----------
def _today(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(IST).date().isoformat()


def used(now: datetime | None = None) -> dict:
    try:
        v = json.loads(_db().get_setting(DAY_KEY + _today(now)) or "{}")
    except (ValueError, TypeError):
        v = {}
    return {"reads": int((v or {}).get("reads") or 0), "lookups": int((v or {}).get("lookups") or 0)}


def take(what: str, cap: int, now: datetime | None = None) -> bool:
    """One more of today's reads (or exchange lookups), counted when it fits under `cap`."""
    u = used(now)
    if u[what] >= cap:
        return False
    u[what] += 1
    _db().set_setting(DAY_KEY + _today(now), json.dumps(u))
    return True


def quiet(now: datetime | None = None) -> bool:
    t = (now or datetime.now(timezone.utc)).astimezone(IST).strftime("%H:%M")
    a, b = QUIET
    return t >= a or t < b


# ---------- finding the latest document ----------
def _iso_day(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def indexed(symbol: str, today: date, store=None):
    """The company's newest presentation in the filings index of the last DOC_DAYS ({id, url, link, title, filed_at, kind}), or None."""
    from .. import doc_store
    st = store if store is not None else doc_store.store()
    if st is None or not hasattr(st, "latest"):
        return None, st
    try:
        return st.latest("IN", symbol, list(KINDS), (today - timedelta(days=DOC_DAYS)).isoformat()), st
    except Exception as e:
        print("sector figures: index not read:", symbol, type(e).__name__, str(e)[:100])
        return None, st


def from_exchange(symbol: str, today: date, problems: list[str]):
    """The company's newest presentation from the exchange's list of its filings, read with the deep dive's reader (which follows a cover
    letter to the document): ({url, title, filed_at, kind}, text), or (None, "")."""
    from .. import deepdive
    feed, docs_api = _get(_wire.get("feed")), _get(_wire.get("docs"))
    if feed is None or docs_api is None:
        return None, ""
    try:
        items = feed.announcements(symbol, DOC_DAYS)
    except Exception as e:
        problems.append(f"the exchange's filings were not read: {str(e)[:80]}")
        return None, ""
    pres = [d for d in deepdive.documents(items) if d.get("kind") == "presentation"][:2]
    got = deepdive.readable(docs_api, pres, 1, problems)
    if not got:
        return None, ""
    d, text = got[0]
    return {"url": d["url"], "link": d["url"], "title": d.get("title"), "filed_at": str(d.get("at") or "")[:10], "kind": "presentation"}, text


def _due(rec: dict | None, doc_url: str, want: set, now: float) -> bool:
    """Whether a company's document is to be read: a newer document than the one read, or more wanted of the one read; a document whose
    read failed waits RETRY_HOURS, MAX_TRIES times."""
    rec = rec or {}
    tried = rec.get("tried") or {}
    if tried.get("url") == doc_url and (int(tried.get("n") or 0) >= MAX_TRIES or now - float(tried.get("at") or 0) < RETRY_HOURS * 3600):
        return False
    if (rec.get("doc") or {}).get("url") != doc_url:
        return True
    return not want <= set(rec.get("asked") or [])


# ---------- the idle turn ----------
def due(env: dict | None = None) -> bool:
    """Whether the idle turn has anything to do: a day's budget, and companies on the list."""
    try:
        return per_day(env) > 0 and bool(load_want()) and used()["reads"] < per_day(env)
    except Exception:
        return False


def tick(now: datetime | None = None, store=None, ask=None, env: dict | None = None) -> dict | None:
    """One idle turn: the list's companies in order, the first whose latest document is unread read (at most PER_TICK); each company's
    document looked for at most every CHECK_HOURS. What was read, or None."""
    cap = per_day(env)
    if cap <= 0:
        return None
    now = now or datetime.now(timezone.utc)
    ts, today = now.timestamp(), now.astimezone(IST).date()
    want = load_want()
    if used(now)["reads"] >= cap or not want:
        return None
    ask = ask or _get(_wire.get("ask")) or _default_ask
    try:
        seen = json.loads(_db().get_setting(LOOKED_KEY) or "{}") or {}
    except (ValueError, TypeError):
        seen = {}
    done, looked = [], 0
    for sym, w in sorted(want.items(), key=lambda kv: order_key(kv[0], kv[1])):
        if len(done) >= PER_TICK or looked >= SCAN:
            break
        if ts - float(seen.get(sym) or 0) < CHECK_HOURS * 3600:
            continue
        looked += 1
        seen[sym] = ts
        wanted = {it.key for it in items_for(w.get("fam"))} | ({"segments"} if w.get("seg") else set())
        if not wanted:
            continue
        rec = stored(sym) or {}
        before = json.dumps(rec, sort_keys=True)
        doc, st = indexed(sym, today, store)
        text, problems = "", []
        fresh = doc is not None and (_iso_day(doc.get("filed_at")) or today) >= today - timedelta(days=FRESH_DAYS)
        if not fresh and not quiet(now) and ts - float(rec.get("exchange_at") or 0) >= LOOKUP_DAYS * 86400 \
                and _get(_wire.get("feed")) is not None and take("lookups", LOOKUPS_PER_DAY, now):
            rec["exchange_at"] = ts
            got, t = from_exchange(sym, today, problems)
            if got is not None and (doc is None or str(got["filed_at"]) > str(doc.get("filed_at") or "")):
                doc, text = got, t
        url = str((doc or {}).get("link") or (doc or {}).get("url") or "")
        if doc is None:
            rec["none"] = "no investor presentation in the filings index" + (f" ({problems[0]})" if problems else "")
        elif str((rec.get("doc") or {}).get("filed_at") or "") > str(doc.get("filed_at") or "")[:10]:
            pass                        # the read kept is of a newer document (the exchange's) than the index holds: never read backwards
        elif _due(rec, url, wanted, ts):
            if not text:
                try:
                    text = st.text(doc["id"], MAX_CHARS) if st is not None and doc.get("id") is not None else ""
                except Exception as e:
                    print("sector figures: document text not read:", sym, type(e).__name__, str(e)[:100])
            if text and take("reads", cap, now):
                rec.pop("none", None)
                done.append(_read_one(sym, w, doc, url, text[:MAX_CHARS], ask, wanted, rec, now))
            text = ""
        if json.dumps(rec, sort_keys=True) != before:
            save(sym, rec)
    if looked:
        _db().set_setting(LOOKED_KEY, json.dumps({k: v for k, v in seen.items() if k in want}, separators=(",", ":")))
    if done:
        try:
            _db().set_setting(STATUS_KEY, json.dumps({"at": now.isoformat(timespec="seconds"), "last": done, "want": len(want)}))
        except Exception as e:
            print("sector figures: status not kept:", type(e).__name__, str(e)[:100])
    return {"done": done} if done else None


def _read_one(sym: str, w: dict, doc: dict, url: str, text: str, ask, wanted: set, rec: dict, now: datetime) -> dict:
    """One company's document read into its record (`rec`, changed in place): its figures and split on success; on a failure (the AI's
    or the reply's) the try counted and the earlier figures kept."""
    ts = now.timestamp()
    try:
        got = read(sym, w.get("fam") or "", doc, text, ask, segments="segments" in wanted)
    except Exception as e:                    # an AI or a parse failure: tried again later, the earlier figures kept
        n = int((rec.get("tried") or {}).get("n") or 0) + 1 if (rec.get("tried") or {}).get("url") == url else 1
        rec["tried"] = {"url": url, "n": n, "at": ts, "why": f"{type(e).__name__}: {str(e)[:120]}"}
        return {"symbol": sym, "outcome": "failed", "why": rec["tried"]["why"]}
    rec.update({"v": VERSION, "family": w.get("fam") or "", "doc": {"url": url, "title": doc.get("title"), "filed_at": str(doc.get("filed_at"))[:10],
                                                                   "kind": doc.get("kind") or "presentation"},
                "read_at": now.isoformat(timespec="seconds"), **got})
    rec.pop("tried", None)
    return {"symbol": sym, "outcome": "read", "kept": len(got["measures"]), "segments": len(got["segments"]), "held": len(got["held"])}


def _default_ask(system: str, text: str) -> str:
    from .. import ai_providers
    return ai_providers.complete(system, text, max_tokens=1500, kind="long", bulk=True)


# ---------- Admin ----------
def admin_row() -> dict:
    from ..admin_jobs import _row
    try:
        st = json.loads(_db().get_setting(STATUS_KEY) or "{}") or {}
    except (ValueError, TypeError):
        st = {}
    cap = per_day()
    u = used()
    want = load_want()
    log = [f"Today: {u['reads']} of {cap} document reads, {u['lookups']} of {LOOKUPS_PER_DAY} exchange lookups",
           f"{len(want)} companies of the themes opened on the new engine on the list"]
    log += [f"{x.get('symbol')}: {x.get('outcome')}" + (f", {x.get('kept')} figures kept, {x.get('held')} held" if x.get("outcome") == "read"
                                                        else f" ({x.get('why')})") for x in (st.get("last") or [])]
    schedule = (f"In the theme re-check's idle turn: one company at a time, at most {cap} document reads a day, the largest companies of "
                f"the themes opened on the new engine first" if cap else "Off")
    note = None if cap else "Off: KPI_READS_PER_DAY is 0."
    return _row("sector-figures", "Sector figures from filings", schedule, st.get("at"), None, log, [], note=note)


__all__ = ["FAMILIES", "Item", "admin_row", "check_figure", "check_segments", "note_theme", "read", "segments", "setup", "stored", "tick",
           "with_collected"]
