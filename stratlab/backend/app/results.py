"""The results calendar: when companies report their quarterly results, in India and the US, and the results-day
messages to the people who track them.

India: board meetings called to consider financial results, from the exchange's board-meeting list. Companies listed
only on BSE (and everyone, when that list is down) are read from the board-meeting notices in their announcements.
US: the companies reporting each day, from the US market calendar (with the session they announced: before the open
or after the close), and the earnings dates in the US company data; once a company has reported, the SEC's filing
search has its earnings release (8-K, item 2.02) for the whole market, and the company data carries the reported EPS
and revenue (DE-025: the company data alone came back empty in the middle of the reporting season).

Each region's calendar is stored as results:cal:<region>, a rolling window from a week back to four weeks ahead,
refreshed in the background. Facts only: a date, the company's own stated purpose and, once results are filed, a
link to the filing and the numbers it states. Never a view on them."""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import alerts, db, job_status, leader, results_react, run_marks
from .intel.net import SourceError

REGIONS = ("IN", "US")
TZ = {"IN": "Asia/Kolkata", "US": "America/New_York"}
KEY = "results:cal:"                 # results:cal:<region> = {"at": ISO time, "rows": [...], "v": CAL_VERSION}
# how the stored list was read: a list stored by an older reader is read again at once, not at the next scheduled slot (RC1-005:
# the US list stored empty by the first reader stayed empty for the day after the market calendar was added, DE-025). 2: the US
# list from the market calendar and the SEC's earnings releases
CAL_VERSION = 2
ALERT_KEY = "resultsalert:"          # resultsalert:<uid> = "off" when someone turned the messages off
# How far ahead each refresh asks for. India's exchange gives every board meeting of any stretch of dates in one answer, so a longer look costs
# no more reads (invest236: with 21 days, a meeting of 16 January announced on 21 December stayed unseen until the 26th); the US calendar
# is read a day at a time, so it stays at three weeks.
AHEAD_DAYS = {"IN": 75, "US": 21}
LATER_ROWS = 60                      # companies listed under "Announced for later" on the results page
BEHIND_DAYS = 3                      # ...and how far back (so a refresh also sees what was just reported)
KEEP_DAYS = 7                        # past results stay listed this long
MAX_ROWS = 3000
MAX_LOOKUPS = 80                     # per-company lookups in one refresh (BSE-only companies, or a feed that's down)
OUT_DAYS = 2                         # how many days after the results day we keep looking for the filing
NOTE = "Dates as the companies announced them. Not investment advice."
_lock = threading.Lock()

MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATES = [  # (pattern, order of day/month/year groups)
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*(?:day of\s+)?" + _MON + r"[\s\-/.,]*(\d{4})\b", re.I), "dmy"),
    (re.compile(r"\b" + _MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})\b", re.I), "mdy"),
    (re.compile(r"\b(\d{1,2})[\-/.](\d{1,2})[\-/.](\d{4})\b"), "dmy"),
]
RESULTS = re.compile(r"financial results|\bresults\b", re.I)
PAST = re.compile(r"outcome|approved the|were approved|has approved", re.I)          # a meeting already held
NOTICE = re.compile(r"intimation|to consider|will be held|is scheduled|scheduled to|prior intimation|proposes to", re.I)
WHEN = results_react.WHEN


def local_today(region: str) -> date:
    return datetime.now(ZoneInfo(TZ[region])).date()


def parse_day(s) -> date | None:
    """A date in any of the ways the feeds write one: 2026-10-15, 15-Oct-2026, 15-10-2026, 15/10/2026."""
    s = str(s or "").strip()[:20]
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d-%B-%Y"):
        for cand in (s, s[:10], s[:11]):            # a time may follow the date
            try:
                return datetime.strptime(cand, fmt).date()
            except ValueError:
                continue
    return None


def dates_in(text: str) -> list[date]:
    """Every date written out in a notice, in the order they appear."""
    found = []
    for rx, order in _DATES:
        for m in rx.finditer(text or ""):
            g = m.groups()
            try:
                if order == "mdy":
                    d = date(int(g[2]), MONTHS[g[0][:3].lower()], int(g[1]))
                elif g[1].isdigit():
                    d = date(int(g[2]), int(g[1]), int(g[0]))
                else:
                    d = date(int(g[2]), MONTHS[g[1][:3].lower()], int(g[0]))
            except (ValueError, KeyError):
                continue
            found.append((m.start(), d))
    return [d for _, d in sorted(found)]


# ---------- the feeds' rows as calendar rows ----------
def row(region: str, symbol: str, day: date, purpose: str, *, name=None, when=None, url=None, src="exchange", period=None) -> dict:
    return {"region": region, "symbol": symbol.upper(), "name": name, "date": day.isoformat(), "when": when,
            "purpose": purpose[:160], "url": url if str(url or "").startswith("https://") else None, "src": src, "period": period}


# ui100: "Other business matters" says nothing either: a meeting listed under it whose notice is about the results is named from the notice
# (NDR InvIT Trust's 28 Nov meeting was on the Calendar as a results day reading "Other business matters")
GENERIC = re.compile(r"^(?:board meeting(?: intimation)?|intimation|prior intimation|other business matters?)?$", re.I)


def purpose_of(purpose: str, desc: str) -> str:
    """The meeting's purpose as the exchange's list names it ("Financial Results/Dividend"). A notice filed under the
    bare "Board Meeting Intimation" heading says what the meeting is for in its text: it is named from that (DE-027:
    71 results meetings, NTPC's among them, read "Board Meeting Intimation")."""
    if purpose and not GENERIC.match(purpose.strip()):
        return purpose
    parts = ["Financial Results"] + [w for w, rx in (("Dividend", r"dividend"), ("Fund Raising", r"fund rais|raising of funds"),
                                                      ("Bonus", r"\bbonus\b"), ("Stock Split", r"split|sub-?division"))
                                     if re.search(rx, desc, re.I)]
    return "/".join(parts)


def india_rows(raw: list) -> list[dict]:
    """The exchange's board meetings that are about financial results, one per company and day: a company that filed
    both the bare intimation and the itemised notice for the same meeting is listed once, under the itemised one."""
    out: dict = {}
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        sym = str(r.get("bm_symbol") or r.get("symbol") or "").strip().upper()
        purpose = str(r.get("bm_purpose") or r.get("purpose") or "").strip()
        desc = re.sub(r"\s+", " ", str(r.get("bm_desc") or r.get("desc") or "")).strip()
        day = parse_day(r.get("bm_date") or r.get("date"))
        if not sym or not day or not RESULTS.search(f"{purpose} {desc}"):
            continue
        x = row("IN", sym, day, purpose_of(purpose, desc), name=str(r.get("sm_name") or r.get("company") or "").strip() or None,
                url=r.get("attachment") or r.get("bm_attachment"))
        have = out.get((sym, x["date"]))
        if have is None or (GENERIC.match(have.get("_said") or "") and not GENERIC.match(purpose)):
            out[(sym, x["date"])] = {**x, "_said": purpose}
    return [{k: v for k, v in x.items() if k != "_said"} for x in out.values()]


def from_announcements(symbol: str, items: list[dict], today: date) -> list[dict]:
    """Upcoming results meetings read from a company's own notices: a board-meeting notice that mentions financial
    results and names a date on or after the day it was filed (and within two months of it)."""
    out = []
    for i in items or []:
        hay = f"{i.get('subject') or ''}. {i.get('text') or ''}"
        if not (re.search(r"board meeting", hay, re.I) and RESULTS.search(hay)) or PAST.search(hay):
            continue
        filed = parse_day(str(i.get("at") or "")[:10])
        if not filed or (today - filed).days > 45:
            continue
        # a date after the filing day first: the letter's own date ("Date: October 28") is the filing day, not the meeting's;
        # the filing day itself only when the notice names no later one (a meeting held the same day)
        found = [d for d in dates_in(hay) if filed <= d <= filed + timedelta(days=60)]
        day = next((d for d in found if d > filed), found[0] if found else None)
        if day and day >= today - timedelta(days=KEEP_DAYS):
            out.append(row("IN", symbol, day, "Board meeting to consider financial results", url=i.get("url"), src="announcement"))
    return out[:1]                      # the newest notice wins (items come newest first)


def us_rows(raw: list) -> list[dict]:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        sym, day = str(r.get("symbol") or "").strip().upper(), parse_day(r.get("date"))
        if not sym or not day or not re.fullmatch(r"[A-Z0-9.\-]{1,12}", sym):
            continue
        q, y = r.get("quarter"), r.get("year")
        period = f"Q{q} {y}" if q and y else None
        # the company's own fiscal quarter, said as one (LIVE10A-020: "(Q3 2027)" beside the calendar's "(quarter ended Sep 2026)" for the same
        # season read as a typo)
        x = row("US", sym, day, "Quarterly results" + (f" (fiscal {period})" if period else ""), when=WHEN.get(str(r.get("hour") or "")),
                src="company data", period=period)
        rep = reported(r)
        if rep:
            x["reported"] = rep
        out.append(x)
    return out


def _quarter(p: str | None) -> str | None:
    """"Sep/2026" (a fiscal quarter's last month) as "Sep 2026"."""
    m = re.fullmatch(r"([A-Za-z]{3})/(\d{4})", str(p or "").strip())
    return f"{m.group(1).title()} {m.group(2)}" if m else None


def us_name(name: str | None) -> str | None:
    """A US company's name for the list: the SEC's filing name in capitals ("INTERNATIONAL BUSINESS MACHINES CORP") in
    title case, and a listing's share-class tail ("Common Stock") left out."""
    from .stock_pages import proper_name
    name = re.sub(r"\s+(?:Class [A-Z] )?(?:Common Stock|Common Shares|Ordinary Shares|American Depositary Shares)\b.*$", "", str(name or "").strip())
    return proper_name(name) or None


def display_name(region: str, name: str | None) -> str | None:
    """A company's name in one style whatever list it came from: a US filing's capitals, "/CAN/" or "INC" and an index list's
    "Home Depot (The)" tidied (LIVE9A-014: "WILLIAMS SONOMA INC", "Home Depot (The)"); an Indian list's capitals in title case."""
    from .stock_pages import proper_name, tidy_in_name
    if not name:
        return name
    out = (proper_name(name) if region == "US" else tidy_in_name(name)) or name
    # LIVE11A-023: one punctuation of the legal ending ("Apple Inc." / "Amazon.com Inc" / "Meta Platforms, Inc." side by side): no comma
    # before it, no full stop after it
    return _ENDING_MARKS.sub(r" \1", out) if region == "US" else out


_ENDING_MARKS = re.compile(r",?\s+(Inc|Corp|Co|Ltd|Plc|Corporation|Company|Incorporated)\.?$")


def calendar_rows(raw: list, names: dict | None = None) -> list[dict]:
    """The companies reporting each day as the US market calendar lists them, with the session they announced (DE-025).
    Names: the S&P 500 list's where it has one."""
    names = names or {}
    out = []
    for r in raw if isinstance(raw, list) else []:
        sym, day = str((r or {}).get("symbol") or "").upper(), parse_day((r or {}).get("date"))
        if not sym or not day:
            continue
        q = _quarter(r.get("period"))
        out.append(row("US", sym, day, "Quarterly results" + (f" (quarter ended {q})" if q else ""), when=WHEN.get(str(r.get("hour") or "")),
                       name=names.get(sym) or us_name(r.get("name")), src="market calendar", period=q))
    return out


def with_filings(rows: list[dict], filed: list[dict], today: date, names: dict | None = None) -> list[dict]:
    """The earnings releases filed with the SEC (8-K, item 2.02) put on the calendar (DE-025): on the company's row for
    that results day (or the three days before it, for a release filed the day after a late call), else as a row of
    its own on the filing day. A release filed in the last OUT_DAYS days is marked for its people to be told."""
    names = names or {}
    by_sym: dict = {}
    for r in rows:
        if r["region"] == "US":
            by_sym.setdefault(r["symbol"], []).append(r)
    for f in filed:
        day = parse_day(f.get("at"))
        if not day or not f.get("symbol"):
            continue
        out = {"at": day.isoformat(), "title": "Earnings release (8-K)", "url": f.get("url") if str(f.get("url") or "").startswith("https://") else None,
               "numbers": []}
        told = {"told": False} if day >= today - timedelta(days=OUT_DAYS) else {}
        near = [r for r in by_sym.get(f["symbol"], []) if (day - timedelta(days=3)).isoformat() <= r["date"] <= day.isoformat()]
        if near:
            r = max(near, key=lambda r: r["date"])
            if not r.get("out"):
                r.update(out=out, **told)
            continue
        x = row("US", f["symbol"], day, "Quarterly results", name=names.get(f["symbol"]) or us_name(f.get("name")), src="filing")
        x.update(out=out, **told)
        rows.append(x)
        by_sym.setdefault(f["symbol"], []).append(x)
    return rows


def weekdays(frm: date, to: date) -> list[date]:
    return [frm + timedelta(days=i) for i in range((to - frm).days + 1) if (frm + timedelta(days=i)).weekday() < 5]


# invest236 (Costco's $6.60 beside the $6.75 it filed): the feed's EPS is the one analysts' estimates count, which can leave one-offs out
EPS_LABEL = "EPS as analysts count it"


def said_by(region: str) -> str:
    """Whose words a filed result's numbers are: India's are read from the filing itself, a US company's come from the results feed."""
    return "as stated in the filing" if region == "IN" else "as the results feed gives it"


def reported(r: dict) -> list[dict]:
    """The numbers a US company reported, as the results feed carries them: EPS (named for what it is, EPS_LABEL) and revenue (never the estimates)."""
    out = []
    if isinstance(r.get("epsActual"), (int, float)):
        eps = round(r["epsActual"], 2) + 0.0         # -0.001 is $0.00, never -$0.00
        out.append({"label": EPS_LABEL, "value": f"-${-eps:.2f}" if eps < 0 else f"${eps:.2f}"})
    rev = r.get("revenueActual")
    if isinstance(rev, (int, float)) and rev > 0:
        out.append({"label": "Revenue", "value": f"${rev / 1e9:,.2f} billion" if rev >= 1e9 else f"${rev / 1e6:,.1f} million"})
    return out


_AMOUNT = re.compile(r"^(-?)\$([\d,]+(?:\.\d+)?)( billion| million)?$")
_SCALE = {" billion": 1e9, " million": 1e6, "": 1.0}


def _dollars(v: float) -> str:
    return f"${v / 1e9:,.2f} billion" if v >= 1e9 else f"${v / 1e6:,.1f} million" if v >= 1e6 else f"${v:,.2f}"


def in_currency(nums: list[dict] | None, cur: str | None, usd_rate: float | None) -> list[dict]:
    """LIVE16A-005: a foreign filer's reported numbers in the currency it reports in, with their dollar figure at today's rate beside them.
    The results feed gives a company's EPS and revenue in its own reporting currency, and they were printed as dollars (Alibaba "Revenue
    $270.00 billion", RMB; Futu "$6.69 billion", HK$). `cur`: that currency (None or USD: as they are); `usd_rate`: dollars for one unit
    of it (None: no dollar figure). A value already in another form is left as it is."""
    if not cur or cur == "USD":
        return list(nums or [])
    out = []
    for n in nums or []:
        m = _AMOUNT.match(str((n or {}).get("value") or ""))
        if not m:
            out.append(n)
            continue
        sign, figure, unit = m.group(1), m.group(2), m.group(3) or ""
        value = f"{sign}{cur} {figure}{unit}"
        if usd_rate:
            value += f" (about {sign}{_dollars(float(figure.replace(',', '')) * _SCALE[unit] * usd_rate)})"
        out.append({**n, "value": value, "currency": cur})
    return out


def _report_currency(symbol: str, snaps: dict | None = None) -> tuple[str | None, float | None]:
    """(the currency a US-listed company reports in, dollars for one unit of it) from the screener's stored row; (None, None) for the dollar."""
    s = (snaps if snaps is not None else _snap("US")).get(symbol) or {}
    return s.get("report_currency"), s.get("fx_usd")


# ---------- storage ----------
_BARE_Q = re.compile(r"^Quarterly results \(Q(\d) (\d{4})\)$")


def fiscal_purpose(row: dict) -> dict:
    """LIVE11A-019: a US row stored before LIVE10A-020 says "(Q3 2027)", the company's own fiscal quarter, without saying fiscal (All dates
    kept "Williams Sonoma Inc … (Q3 2027)" while Results said "fiscal Q3 2027"): said as one wherever it is shown."""
    m = _BARE_Q.match(str(row.get("purpose") or "")) if row.get("region") == "US" else None
    return {**row, "purpose": f"Quarterly results (fiscal Q{m.group(1)} {m.group(2)})"} if m else row


EVENT_DAYS = 10                      # two sources' dates for one US company this close together are the same results (site89b)
_SRC_RANK = {"market calendar": 0, "company data": 1, "filing": 2}


def _same_event(a: dict, b: dict) -> bool:
    """Whether two US rows of one company are the same results: the same quarter said the same way (the calendar's "Oct 2026" twice, or
    the company data's fiscal "Q3 2026" twice), or, when the two can't be set side by side (the calendar's quarter-end month against the
    company's fiscal quarter, or a filing's row with none), dates within EVENT_DAYS of each other (a company reports once a quarter)."""
    pa, pb = a.get("period"), b.get("period")
    if pa and pb and bool(_FISCAL_P.match(pa)) == bool(_FISCAL_P.match(pb)):
        return pa == pb
    try:
        return abs((date.fromisoformat(a["date"][:10]) - date.fromisoformat(b["date"][:10])).days) <= EVENT_DAYS
    except (KeyError, TypeError, ValueError):
        return False


_FISCAL_P = re.compile(r"^Q\d \d{4}$")


def one_per_event(rows: list[dict]) -> list[dict]:
    """site89b (US calendar duplicates): one row per US company per results. The market calendar and the company data can date the same
    results a day or more apart (Burlington: the company data's Mon 23 Nov "fiscal Q3 2027" beside the calendar's Tue 24 Nov "quarter
    ended Oct 2026, before the open"; Chagee and Nordic American on Thanksgiving and again on Fri 27 Nov), and the calendar itself can keep
    a company on two days for one quarter (CrowdStrike, Oct 2026, on 23 Nov and 1 Dec); each was listed twice. The row kept: one whose
    results are out (they came on that day; a later date for the same quarter is the date given before), then the market calendar's (it
    names the session), then the company data's, then a filing's own; the latest date among equals (a date moved is usually put back).
    What the others learnt (the filing, the reported numbers, the session, who was already told) carries over. India's rows are as they are
    (the exchange lists one meeting a day per company, india_rows)."""
    by_sym: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("region") == "US" and r.get("symbol") and r.get("date"):
            by_sym.setdefault(r["symbol"], []).append(r)
    put: dict[int, dict | None] = {}             # id(row) -> the row in its place (the merged one), or None: left out
    for group in by_sym.values():
        if len(group) < 2:
            continue
        events: list[list[dict]] = []
        for r in sorted(group, key=lambda r: r["date"]):
            hit = next((e for e in events if any(_same_event(r, x) for x in e)), None)
            if hit is None:
                events.append([r])
            else:
                hit.append(r)
        for e in events:
            if len(e) == 1:
                continue
            keep = min(e, key=lambda r: (not (r.get("out") or r.get("reported")), _SRC_RANK.get(r.get("src"), 3), _neg_day(r["date"])))
            merged = dict(keep)
            for r in e:
                if r is keep:
                    continue
                put[id(r)] = None
                for f in ("out", "reported", "when", "name"):
                    if not merged.get(f) and r.get(f):
                        merged[f] = r[f]
                if r.get("out") and r.get("told") is not False and merged.get("told") is False:
                    merged["told"] = True          # already told for this results under the other date: never twice
                if r.get("told_to"):
                    merged["told_to"] = sorted(set(merged.get("told_to") or []) | set(r["told_to"]))
            if merged.get("told") is True:
                merged.pop("told_to", None)
            put[id(keep)] = merged
    if not put:
        return rows
    return [put.get(id(r), r) for r in rows if put.get(id(r), r) is not None]


def _neg_day(iso: str) -> int:
    try:
        return -date.fromisoformat(iso[:10]).toordinal()
    except ValueError:
        return 0


def load(region: str) -> dict:
    cal = db.json_value(db.get_setting(KEY + region), {})
    rows = [fiscal_purpose(r) for r in cal.get("rows") or [] if isinstance(r, dict) and r.get("date")]
    return {"at": cal.get("at"), "v": cal.get("v") or 1, "rows": one_per_event(rows) if region == "US" else rows}


def save(region: str, rows: list[dict]):
    rows = sorted(rows, key=lambda r: (r["date"], r["symbol"]))[:MAX_ROWS]
    db.set_setting(KEY + region, json.dumps({"at": datetime.now(ZoneInfo(TZ[region])).isoformat(timespec="minutes"), "v": CAL_VERSION, "rows": rows}))


def merge(old: list[dict], new: list[dict], frm: date, today: date) -> list[dict]:
    """The stored rows from before the window just fetched, plus the fresh ones. Inside the window the fresh list
    wins, so a meeting the company moved shows only on its new date. What we learnt after a results day (the
    filing, the numbers) carries over. Rows older than a week drop off."""
    keep_from = (today - timedelta(days=KEEP_DAYS)).isoformat()
    learnt = {(r["symbol"], r["date"]): r for r in old if r.get("out")}
    out = {(r["symbol"], r["date"]): r for r in old if keep_from <= r["date"] < frm.isoformat()}
    exchange = {r["symbol"] for r in new if r.get("src") != "announcement"}
    for r in new:
        if r.get("src") == "announcement" and r["symbol"] in exchange:
            continue                     # the exchange's own list is the better source for that company
        k = (r["symbol"], r["date"])
        prior = learnt.get(k)
        out[k] = {**r, "out": prior["out"], **{f: prior[f] for f in ("told", "told_to") if f in prior}} if prior else r
    return list(out.values())


def quarter_end_before(day: date) -> date:
    """The last calendar quarter's end (31 Mar, 30 Jun, 30 Sep, 31 Dec) before a day."""
    for y in (day.year, day.year - 1):
        for m, d in ((12, 31), (9, 30), (6, 30), (3, 31)):
            q = date(y, m, d)
            if q < day:
                return q
    return date(day.year - 1, 12, 31)


MAX_CONFIRM = 20                     # companies whose results filing one refresh looks up, to drop a date already reported


def filed_since(feed):
    """(symbol, ISO day) -> whether the company filed financial results on or after that day (its exchange notices); False when they
    can't be read. Asked at most MAX_CONFIRM times a refresh."""
    asked = {"n": 0}

    def check(symbol: str, day: str) -> bool:
        if feed is None or asked["n"] >= MAX_CONFIRM:
            return False
        asked["n"] += 1
        try:
            return india_out(feed, {"symbol": symbol, "date": day}) is not None
        except (SourceError, AttributeError) as e:
            print("results check:", symbol, str(e)[:120])
            return False
    return check


def without_reported(rows: list[dict], past: dict[str, list[str]], today: date, filed=None) -> list[dict]:
    """The calendar without an upcoming results meeting for a quarter the company has already reported: an Indian company that held
    its results meeting after the quarter ended (its row before today, or a day on its list of earlier results days) has filed that
    quarter's results, so a later date for the same quarter on the exchange's list is not a results day to show (rel1, CX1 problem 9:
    Muthoot Microfin listed for Thu 19 Nov after it filed its September-quarter results on 5 Nov). Filed results supersede an announced
    date; a meeting that was put off (no results filed since) and the next quarter's meeting (after that quarter ends) stay.
    `filed(symbol, day)`: whether the company filed results on or after `day`; without it nothing is dropped."""
    held: dict[str, set[str]] = {}
    for r in rows:
        if r.get("date") and r["date"] < today.isoformat():
            held.setdefault(r["symbol"], set()).add(r["date"])
    for sym, days in (past or {}).items():
        held.setdefault(sym, set()).update(d for d in days or [] if isinstance(d, str) and d < today.isoformat())
    out = []
    for r in rows:
        if r.get("date") and r["date"] >= today.isoformat():
            try:
                q = quarter_end_before(date.fromisoformat(r["date"])).isoformat()
            except ValueError:
                q = None
            after = sorted(d for d in held.get(r["symbol"], ()) if q and q < d < today.isoformat())
            # a meeting held after the quarter ended, and its results filed since (not a meeting that was put off): reported
            if after and filed is not None and filed(r["symbol"], after[0]):
                continue
        out.append(r)
    return out


def lookup(region: str, symbol: str, today: date | None = None, cal: dict | None = None) -> dict:
    """One company's next results date, and its latest past one in the window (with the filing, once it's out). `cal`: the calendar as
    load() just gave it (mem100: a company page read and parsed the whole calendar twice for one date)."""
    today = today or local_today(region)
    rows = [r for r in (cal if cal is not None else load(region))["rows"] if r["symbol"] == symbol.upper()]
    ahead = sorted((r for r in rows if r["date"] >= today.isoformat()), key=lambda r: r["date"])
    past = sorted((r for r in rows if r["date"] < today.isoformat()), key=lambda r: r["date"], reverse=True)
    return {"next": ahead[0] if ahead else None, "last": past[0] if past else None}


def between(region: str, frm: date, to: date, symbols: set[str] | None = None) -> list[dict]:
    return [r for r in load(region)["rows"] if frm.isoformat() <= r["date"] <= to.isoformat()
            and (symbols is None or r["symbol"] in symbols)]


def week_of(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


# ---------- who tracks what ----------
def users() -> set[str]:
    """Everyone with something to track: a watchlist, a newsletter choice or a running paper session."""
    from . import newsletter_prefs
    uids = {k.split(":", 1)[1] for k, _ in db.all_settings_with_prefix("watchlist:") if ":" in k}
    uids |= {db.json_value(raw, {}).get("uid") for _, raw in db.all_settings_with_prefix(newsletter_prefs.KEY)}
    try:
        uids |= {r.get("user_id") for r in db.running_index()}
    except Exception:
        pass
    return {u for u in uids if isinstance(u, str) and u}


def my_stocks(uid: str, region: str | None = None) -> list[str]:
    """The user's stocks as the My Stocks newsletter sees them (watchlist, notebooks, paper sessions)."""
    from .newsletter import content
    return [s for r, s in content.my_stocks(uid) if region is None or r == region]


_trackers: dict = {}               # hour -> {(region, symbol): users}: one read of every user's stocks an hour, for both jobs
_trackers_lock = threading.Lock()


def forget_trackers() -> None:
    with _trackers_lock:
        _trackers.clear()


def trackers(region: str | None = None, now: datetime | None = None) -> dict[tuple[str, str], list[str]]:
    """(region, symbol) -> the users tracking it, for one region or both. Built from every user's stocks, so it is
    kept for the hour (by region too: both regions' jobs, and this job and the corporate actions job, share it)."""
    from .newsletter import content
    hour = (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H")
    with _trackers_lock:
        have = _trackers.get(hour)
    if have is None:
        have = {}
        for uid in sorted(users()):
            try:
                stocks = content.my_stocks(uid)
            except Exception:
                continue
            for k in stocks:
                have.setdefault(k, []).append(uid)
        with _trackers_lock:
            _trackers.clear()
            _trackers[hour] = have
    return have if region is None else {k: v for k, v in have.items() if k[0] == region}


def _get(who):
    """The trackers map, from the map itself or from the function that builds it when first needed."""
    return who() if callable(who) else who


def alerts_on(uid: str) -> bool:
    return db.get_setting(ALERT_KEY + uid) != "off"


def set_alerts(uid: str, on: bool):
    db.set_setting(ALERT_KEY + uid, "on" if on else "off")


# ---------- refreshing ----------
def refresh(region: str, sources: dict, tracked: set[str] | None = None, today: date | None = None) -> dict:
    """Ask the feeds for the days ahead (AHEAD_DAYS, and the last few days) and store the merged calendar.
    {"rows": n, "problems": [...]}; the stored calendar is left alone when every source failed."""
    today = today or local_today(region)
    frm, to = today - timedelta(days=BEHIND_DAYS), today + timedelta(days=AHEAD_DAYS[region])
    tracked, rows, problems, whole, unread = set(tracked or ()), [], [], False, set()
    if region == "IN":
        feed = sources.get("in")
        try:
            rows += india_rows(feed.board_meetings(datetime.combine(frm, datetime.min.time()), datetime.combine(to, datetime.min.time())))
            whole = True
        except (SourceError, AttributeError) as e:
            problems.append(str(e)[:160])
        code_of = getattr(feed, "code_of", lambda s: None)
        need = sorted(s for s in tracked if not whole or code_of(s))
        for sym in need[:MAX_LOOKUPS]:
            try:
                rows += from_announcements(sym, feed.announcements(sym, 60), today)
            except SourceError as e:
                problems.append(f"{sym}: {str(e)[:120]}")
    else:
        rows, whole, unread = us_refresh(sources, tracked, frm, to, today, problems)
    if not whole and not rows:
        return {"rows": None, "problems": problems}
    with _lock:
        old = load(region)["rows"]
        if not whole:                    # only some companies were asked: keep everyone else's dates as they were
            asked = {r["symbol"] for r in rows} | tracked
            rows += [r for r in old if r["symbol"] not in asked and r["date"] >= frm.isoformat()]
        elif unread:                     # a day of the calendar that didn't answer keeps the dates it had
            have = {r["symbol"] for r in rows}
            rows += [r for r in old if r["date"] in unread and r["symbol"] not in have]
        merged = merge(old, rows, frm, today)
        if region == "IN":
            merged = without_reported(merged, load_past(region)["rows"], today, filed_since(feed))
        else:
            merged = one_per_event(merged)       # site89b: the two US lists' dates for one company's results are one row
        save(region, merged)
    add_past(region, merged, today)          # the days gone by stay on a company's list of earlier results days (the table's usual move)
    return {"rows": len(merged), "problems": problems}


def us_refresh(sources: dict, tracked: set[str], frm: date, to: date, today: date, problems: list) -> tuple[list[dict], bool, set[str]]:
    """The US window's rows: (rows, whether they cover every company, the days whose calendar didn't answer).

    The market calendar for each weekday of the window, the company data's whole-market list on top, and the SEC's
    earnings releases of the days gone by (DE-025: the company data answered an empty list for the whole window in the
    middle of the reporting season, and an empty answer was stored as "no company reports"; an empty list now counts
    as not answering). Only when neither list answered are the tracked companies asked one by one."""
    from . import universes
    names = universes.sp500_names()
    fh, cal, sec = sources.get("us"), sources.get("cal"), sources.get("sec")
    rows, whole, unread = [], False, set()
    try:
        got = us_rows(fh.earnings_between(frm, to))
        if got:
            rows, whole = got, True
        else:
            problems.append("The US company data's results calendar came back empty.")
    except (SourceError, AttributeError) as e:
        problems.append(str(e)[:160])
    if cal is not None:
        listed, answered = [], 0
        for d in weekdays(frm, to):
            try:
                listed += calendar_rows(cal.earnings(d), names)
                answered += 1
            except (SourceError, AttributeError) as e:
                unread.add(d.isoformat())
                problems.append(f"{d.isoformat()}: {str(e)[:120]}")
        if listed:
            # the calendar names the session; the company data's row for the same company and day keeps its numbers
            mine = {(r["symbol"], r["date"]): r for r in rows}
            for r in listed:
                k = (r["symbol"], r["date"])
                mine[k] = {**r, **({"reported": mine[k]["reported"]} if mine.get(k, {}).get("reported") else {})}
            rows = list(mine.values())
            whole = whole or answered > 0
        if not whole:
            unread = set()
    if sec is not None:
        filed = []
        for d in weekdays(frm, min(to, today)):
            try:
                filed += sec.earnings_filed(d)
            except (SourceError, AttributeError) as e:
                problems.append(f"filings {d.isoformat()}: {str(e)[:120]}")
        rows = with_filings(rows, filed, today, names)
    if not whole:
        fh_ok = fh is not None and getattr(fh, "ready", lambda: True)()
        for sym in sorted(tracked)[:MAX_LOOKUPS] if fh_ok else []:
            try:
                rows += us_rows(fh.earnings_calendar(sym))
            except (SourceError, AttributeError) as e:
                problems.append(f"{sym}: {str(e)[:120]}")
    return rows, whole, (unread if whole else set())


# ---------- results are out ----------
_NUM = re.compile(r"(revenue from operations|total income|total revenue|revenue|net profit|profit after tax|\bpat\b)"
                  r"[^.\d₹]{0,40}?(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d+)?)\s*(crores?|cr\b\.?|lakhs?|million|billion)", re.I)
LABELS = {"revenue from operations": "Revenue from operations", "total income": "Total income", "total revenue": "Total revenue",
          "revenue": "Revenue", "net profit": "Net profit", "profit after tax": "Profit after tax", "pat": "Profit after tax"}


def india_numbers(text: str) -> list[dict]:
    """Headline numbers a results filing states in its summary (revenue, profit), worded as the filing has them."""
    out, seen = [], set()
    for m in _NUM.finditer(text or ""):
        label = LABELS[m.group(1).lower()]
        if label in seen:
            continue
        seen.add(label)
        unit = "crore" if m.group(3).lower().startswith("cr") else m.group(3).lower().rstrip("s")
        out.append({"label": label, "value": f"₹{m.group(2)} {unit}"})
    return out[:3]


def india_out(feed, r: dict) -> dict | None:
    """The results filing a company made on or after its board meeting, if it's in yet."""
    found = []
    for i in feed.announcements(r["symbol"], 30):
        hay = f"{i.get('subject') or ''}. {i.get('text') or ''}"
        if str(i.get("at") or "")[:10] < r["date"] or not RESULTS.search(hay) or NOTICE.search(hay):
            continue
        if i.get("category") in ("results", "board") or re.search(r"financial results", hay, re.I):
            found.append(i)
    if not found:
        return None
    i = min(found, key=lambda x: x["at"])
    return {"at": i["at"], "title": i.get("subject") or "Financial results", "url": i.get("url"),
            "numbers": india_numbers(f"{i.get('subject') or ''}. {i.get('text') or ''}")}


def us_out(fh, sec, r: dict) -> dict | None:
    """The earnings release (8-K, item 2.02) filed on or after the results day, and the reported EPS and revenue."""
    from .intel.sec import documents
    rel, nums = None, []
    if sec is not None:
        try:
            subs = sec.submissions(sec.cik(r["symbol"]), fresh=True)
            back = max(14, (local_today("US") - date.fromisoformat(r["date"])).days + 1)     # back to the results day
            rel = next((d for d in sorted(documents(subs, days=back), key=lambda d: d["at"])
                        if d["kind"] == "earnings_release" and d["at"] >= r["date"]), None)
        except SourceError:
            rel = None
    if fh is not None:
        try:
            day = date.fromisoformat(r["date"])
            hit = next((x for x in fh.earnings_between(day, day + timedelta(days=1)) if str(x.get("symbol") or "").upper() == r["symbol"]), None)
            nums = reported(hit) if hit else []
        except (SourceError, AttributeError, ValueError):
            nums = []
    if not rel and not nums:
        return None
    if nums:
        nums = in_currency(nums, *_report_currency(r["symbol"]))       # LIVE16A-005: a foreign filer's figures in its own currency
    return {"at": rel["at"] if rel else r["date"], "title": rel["title"] if rel else "Results reported",
            "url": rel["url"] if rel else None, "numbers": nums}


# LIVE15A-010: a row's growth figures are shown only when their quarter is the one this results day reports or the one before it (a
# quarter's results come within REPORTED_WITHIN days of its end, as the page's own "previous quarter" label counts): PDD's 19 Nov row said
# "Rev +146.0% · previous quarter, to Dec 2020", Frontline's "to Jun 2014"
REPORTED_WITHIN = 95
GROWTH_WITHIN = REPORTED_WITHIN + 92
_MONTH = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def too_old(of, day: str) -> bool:
    """Whether a stored quarter ("Dec 2020 vs Dec 2019") ended over GROWTH_WITHIN days before a results day: older than the quarter being
    reported and the one before it. False when either can't be read."""
    m = re.match(r"([A-Z][a-z]{2}) (\d{4})", str(of or "").strip())
    try:
        d = date.fromisoformat(str(day)[:10])
        y, mo = int(m.group(2)), _MONTH[m.group(1)]
    except (AttributeError, KeyError, ValueError):
        return False
    end = date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)
    return (d - end).days > GROWTH_WITHIN


LARGEST_LOOKED = 40          # the largest companies of the window whose release is looked for too, tracked or not (LIVE14A-009)


def largest_due(region: str, rows: list[dict], frm: str, to: str, n: int = LARGEST_LOOKED) -> set[str]:
    """The `n` largest companies (by the stored market value) with a results day from `frm` to `to` and no filing seen yet: the rows a
    person looks at first on the results page. LIVE14A-009: LOW's release, filed before the open on 18 Nov, was not on its row 8 h later
    (only the companies someone tracks were looked up), so the row said "Rev – Profit –" all day."""
    caps = {s: (r.get("market_cap") or 0) for s, r in _snap(region).items()}
    due = {r["symbol"] for r in rows if frm <= r["date"] <= to and not r.get("out")}
    return set(sorted(due, key=lambda s: -(caps.get(s) or 0))[:n])


def check_out(region: str, sources: dict, symbols: set[str], today: date | None = None, tracked: set[str] | None = None) -> list[dict]:
    """For tracked companies whose results day was today or the last two days and whose filing we haven't seen:
    look for it. Each one found is stored on its calendar row and returned (once). `tracked`: the companies someone follows, when
    `symbols` holds others too (the largest of the day): a filing found for one nobody follows has nobody to tell."""
    today = today or local_today(region)
    frm = (today - timedelta(days=OUT_DAYS)).isoformat()
    waiting = [r for r in load(region)["rows"] if frm <= r["date"] <= today.isoformat() and not r.get("out") and r["symbol"] in symbols]
    found = []
    for r in waiting[:MAX_LOOKUPS]:
        try:
            out = india_out(sources.get("in"), r) if region == "IN" else us_out(sources.get("us"), sources.get("sec"), r)
        except (SourceError, AttributeError) as e:
            print("results check:", r["symbol"], str(e)[:120])
            continue
        if out:
            found.append({**r, "out": out})
    if found:
        with _lock:
            done = {(r["symbol"], r["date"]): r["out"] for r in found}
            rows = load(region)["rows"]
            for r in rows:
                if (r["symbol"], r["date"]) in done:
                    # told once its people have it; nobody to tell for a company nobody tracks
                    r["out"], r["told"] = done[(r["symbol"], r["date"])], (tracked is not None and r["symbol"] not in tracked)
            save(region, rows)
    return found


# ---------- the messages ----------
def _day(iso: str) -> str:
    """A day in the app's format: Mon 5 Oct."""
    from .email_kit import fmt_date
    return fmt_date(str(iso), year=False, weekday=True)


def describe(r: dict) -> str:
    return r["purpose"] + (f", {r['when']}" if r.get("when") else "")


def morning_text(rows: list[dict]) -> str:
    parts = [f"{r['symbol']}: {describe(r)}" for r in rows[:10]]
    more = f" and {len(rows) - 10} more" if len(rows) > 10 else ""
    return "Results today for your stocks. " + "; ".join(parts) + more + ". " + NOTE


def out_text(r: dict) -> str:
    """The message, one fact a line: what was filed and when, the numbers as the filing states them (a row each), the
    filing's address, and the small print. A phone shows the lines; an email turns the rows into figures and the
    address into a link."""
    o = r["out"]
    nums = [f"- {n['label']}: {n['value']}" for n in o.get("numbers") or []]
    return "\n".join([
        f"{r['symbol']} results are out: {o.get('title') or 'Results'} ({_day(o.get('at') or r['date'])}).",
        *(["As stated in the filing:", *nums] if nums else []),
        *([f"Read the filing: {o['url']}"] if o.get("url") else []),
        "From the company's filing. Not investment advice."])


def quiet(profile: dict) -> dict:
    """The profile with email left out: these go by phone notification or Telegram (email readers get the newsletter)."""
    return {**profile, "alert_email": None, "email": None}


def can_alert(profile: dict) -> bool:
    return bool(profile.get("id")) and alerts_on(profile["id"]) and bool(alerts.jobs_for(quiet(profile), "", ""))


def send(profile: dict, subject: str, text: str, url: str):
    alerts.notify(quiet(profile), subject, text, url=url)


# ---------- the schedule ----------
REFRESH_AT = {"IN": ("07:15", "18:30"), "US": ("06:00",)}
MORNING_AT = {"IN": "08:00", "US": "07:30"}
CHECK_FROM = {"IN": "10:00", "US": "07:00"}          # hourly from then until midnight, local time
RETRY_MINUTES = 30                                   # a refresh that read nothing is asked again after this long


class Job:
    """Refreshes each region's calendar twice a day (India) or once (US), sends the morning results-day messages and,
    every hour after that, looks for the filings. Every run is marked in the database (the sending ones per recipient),
    so it happens once and a run a crash cut short resumes."""

    def __init__(self, sources, send=send, can_alert=can_alert):
        self.sources, self.send, self.can_alert = sources, send, can_alert
        self.last: dict[str, str] = {}
        self.status = {"last_run": None, "sent": 0, "last_error": None, "problems": []}
        self.down: dict[str, str] = {}               # region -> why its last refresh read nothing (shown until one does)
        self.retry: dict[str, datetime] = {}         # refresh slot -> not asked again before this time

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="results-calendar").start()

    def _loop(self):
        while True:
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("results", lambda: self.tick(datetime.now(ZoneInfo("UTC"))), self.status, "results calendar")
            time.sleep(300)

    def due(self, name: str, now: datetime, region: str, at: str, stamp: str = "%Y-%m-%d", commit: bool = True) -> date | None:
        """The local day when `name` is due (at or after `at`) and its marker (the day, or the hour) isn't set yet.
        `commit=False` leaves the marker for the caller to set (`mark`) once the run has finished."""
        local = now.astimezone(ZoneInfo(TZ[region]))
        mark = local.strftime(stamp)
        if local.strftime("%H:%M") < at or self.last.get(name) == mark:
            return None
        if db.get_setting(f"resultsjob:{name}") == mark:          # already ran (before a restart)
            self.last[name] = mark
            return None
        if commit:
            self.mark(name, mark)
        return local.date()

    def mark(self, name: str, mark: str) -> None:
        self.last[name] = mark
        db.set_setting(f"resultsjob:{name}", mark)

    def claim(self, name: str, now: datetime, region: str, at: str, stamp: str = "%Y-%m-%d"):
        """Like due(), for a run that sends: (local day, run marker), or (None, None) when it isn't due, is done or is
        being worked on. The marker records each recipient, so a run a crash cut short resumes without doubling."""
        local = now.astimezone(ZoneInfo(TZ[region]))
        mark = local.strftime(stamp)
        if local.strftime("%H:%M") < at or self.last.get(name) == mark:
            return None, None
        st = run_marks.status(f"resultsjob:{name}", mark)
        if st == "done":                                    # already ran (before a restart)
            self.last[name] = mark
        run = run_marks.claim(f"resultsjob:{name}", mark) if st is None else None
        return (local.date(), run) if run else (None, None)

    def tick(self, now: datetime) -> int:
        sent, ran = 0, False
        who = lambda: trackers(now=now)           # read when a run needs it, and then once an hour
        for region in REGIONS:
            for at in REFRESH_AT[region]:
                name = f"refresh-{region}-{at}"
                if now < self.retry.get(name, now):
                    continue
                day = self.due(name, now, region, at, commit=False)      # marked once the refresh has finished
                if day:
                    try:
                        out = self.refresh(region, who(), day)
                    except Exception as e:       # this region's failure stops neither the other region nor the sends below
                        print("results refresh failed:", region, str(e)[:160])
                        self.down[region] = f"{region}: {type(e).__name__}: {str(e)[:120]}"
                        self.status["last_error"] = self.down[region]
                        self.retry[name] = now + timedelta(minutes=RETRY_MINUTES)
                        ran = True
                        continue
                    if out["rows"] is None:      # every feed failed: the slot isn't used up, it is asked again in half an hour
                        self.retry[name] = now + timedelta(minutes=RETRY_MINUTES)
                    else:
                        self.mark(name, day.strftime("%Y-%m-%d"))
                    ran = True
            name = f"history-{region}"            # once a week: the results days of the last sixteen months, for each company's usual move
            week = now.astimezone(ZoneInfo(TZ[region])).strftime("%G-W%V")
            if now >= self.retry.get(name, now) and self.due(name, now, region, REFRESH_AT[region][0], stamp="%G-W%V", commit=False):
                try:
                    backfill(region, self.sources(), now.astimezone(ZoneInfo(TZ[region])).date())
                    self.mark(name, week)
                except Exception as e:
                    print("results history failed:", region, str(e)[:160])
                    self.retry[name] = now + timedelta(minutes=RETRY_MINUTES)
                ran = True
            name = f"reread-{region}"
            if load(region)["v"] < CAL_VERSION and now >= self.retry.get(name, now):
                # the stored list is from an older reader: read again now, again in half an hour if no feed answered
                try:
                    out = self.refresh(region, who(), now.astimezone(ZoneInfo(TZ[region])).date())
                    if out["rows"] is None:
                        self.retry[name] = now + timedelta(minutes=RETRY_MINUTES)
                except Exception as e:
                    print("results re-read failed:", region, str(e)[:160])
                    self.retry[name] = now + timedelta(minutes=RETRY_MINUTES)
                ran = True
            for step, at, stamp, work in (("morning", MORNING_AT[region], "%Y-%m-%d", self.morning),
                                          ("check", CHECK_FROM[region], "%Y-%m-%dT%H", self.follow_up)):
                day, run = self.claim(f"{step}-{region}", now, region, at, stamp=stamp)
                if not day:
                    continue
                ran = True
                try:
                    sent += work(region, day, who, run)
                except Exception as e:           # this region's failure stops neither the other region nor the next step
                    print(f"results {step} failed:", region, str(e)[:160])
                    self.down[region] = f"{region}: {type(e).__name__}: {str(e)[:120]}"
                    self.status["last_error"] = self.down[region]
                    continue                     # the run isn't marked done: it resumes at a later pass
                run.done()
        if ran:
            self.status.update(last_run=now.isoformat(), sent=sent, last_error=next(iter(self.down.values()), None))
            from . import job_status
            job_status.keep("results", self)       # Admin shows this run after a restart too
        return sent

    def refresh(self, region: str, who: dict | None = None, day: date | None = None) -> dict:
        who = who if who is not None else trackers()
        out = refresh(region, self.sources(), {s for (r, s) in who if r == region}, day)
        self.status["problems"] = out["problems"][:10]
        if out["rows"] is None:                      # no feed answered: Admin says so, not "OK"
            self.down[region] = f"{region}: {(out['problems'] or ['no feed answered'])[0]}"[:200]
        else:
            self.down.pop(region, None)
        self.status["last_error"] = next(iter(self.down.values()), None)
        return out

    def morning(self, region: str, day: date, who, run) -> int:
        """One message per person listing their stocks with results today. `who`: the trackers map, or a function that
        gives it (read only when there is something to tell)."""
        if not load(region)["at"]:
            self.refresh(region, _get(who), day)
        today = between(region, day, day)
        if not today:
            return 0
        who = _get(who)
        per_user: dict[str, list[dict]] = {}
        for r in today:
            for uid in who.get((region, r["symbol"]), []):
                per_user.setdefault(uid, []).append(r)
        sent = 0
        for uid, rows in per_user.items():
            if run.seen(uid):
                continue
            run.beat()
            try:
                profile = db.get_profile(uid)
                if not self.can_alert(profile):
                    continue
                run.record(uid)                # before the send: a kill in between drops one, never doubles
                self.send(profile, "StratLab: results today", morning_text(rows), f"/research/results?region={region}")
                sent += 1
            except Exception as e:             # one person's failure doesn't stop the rest
                print("results message failed:", uid, str(e)[:160])
        return sent

    def follow_up(self, region: str, day: date, who, run) -> int:
        """Look for the filings of results days just gone, and tell the people tracking each company. Each person told
        is written on the row (told_to), so a run cut short and resumed in a later hour doesn't tell them again."""
        frm = (day - timedelta(days=OUT_DAYS)).isoformat()
        if not any(frm <= r["date"] <= day.isoformat() and (not r.get("out") or r.get("told") is False) for r in load(region)["rows"]):
            return 0                       # no results day in the window is waiting for a filing or for its people: nobody to look up
        who = _get(who)
        symbols = {s for (r, s) in who if r == region}
        sent = 0
        # the day's largest companies too, so the page's first rows carry their release within the hour (LIVE14A-009)
        look = symbols | largest_due(region, load(region)["rows"], frm, day.isoformat())
        check_out(region, self.sources(), look, day, tracked=symbols)
        told = [r for r in load(region)["rows"] if frm <= r["date"] <= day.isoformat() and r.get("out")
                and r.get("told") is False and r["symbol"] in symbols]  # filed but not (fully) told: a cut-short run resumes
        # (a row filed before "told" was kept has no flag: it was told then)
        for r in told:
            for uid in who.get((region, r["symbol"]), []):
                if run.seen(f"{uid}:{r['symbol']}") or uid in (r.get("told_to") or []):
                    continue
                run.beat()
                try:
                    profile = db.get_profile(uid)
                    if not self.can_alert(profile):
                        continue
                    run.record(f"{uid}:{r['symbol']}")       # before the send: a kill in between drops one, never doubles
                    self._told(region, r, uid)
                    self.send(profile, f"StratLab: {r['symbol']} results are out", out_text(r), f"/research/{region}/{r['symbol']}")
                    sent += 1
                except Exception as e:         # one person's failure doesn't stop the rest
                    print("results message failed:", uid, str(e)[:160])
        if told:
            with _lock:
                done = {(r["symbol"], r["date"]) for r in told}
                rows = load(region)["rows"]
                for r in rows:
                    if (r["symbol"], r["date"]) in done:
                        r["told"] = True
                        r.pop("told_to", None)          # everyone is told: the flag is enough
                save(region, rows)
        return sent

    def _told(self, region: str, row: dict, uid: str):
        """Write on the calendar row that this person is being told (before the send, like the run marker)."""
        with _lock:
            rows = load(region)["rows"]
            for r in rows:
                if (r["symbol"], r["date"]) == (row["symbol"], row["date"]) and uid not in (r.get("told_to") or []):
                    r["told_to"] = (r.get("told_to") or []) + [uid]
            save(region, rows)
        row["told_to"] = (row.get("told_to") or []) + [uid]


# ---------- the page ----------
DAY_ROWS = 10          # rows a day shows at first on "All companies"; more of that day open on request (DE-026; owner, 5 Nov: 25 a day
                       # made the page slow to open)
DAY_MAX = 400          # the most rows one opened day sends
INDEX_SETS = {         # the indices a table can be narrowed to: id -> name, per market (the members are read from what the app keeps)
    "IN": (("nifty50", "NIFTY 50"), ("banknifty", "NIFTY Bank"), ("nifty500", "NIFTY 500"), ("midcap150", "NIFTY Midcap 150"),
           ("smallcap250", "NIFTY Smallcap 250")),
    "US": (("sp500", "S&P 500"),)}
SIZES = ("large", "mid", "small", "micro")
SORTS = ("cap", "name", "move", "sales", "profit")      # market value (largest first), name, the usual results-day move, revenue and profit growth
PLAIN_RESULTS = re.compile(r"^(?:board meeting to consider )?(?:financial|quarterly) results(?: \(.*\))?$", re.I)
_sets = None


def _members(region: str, pid: str) -> set[str]:
    """One index's stocks as the app keeps them (the exchange's last list, or the app's own for the NIFTY 50 and Bank)."""
    from . import breadth, universes
    try:
        if pid == "sp500":
            return set(universes.sp500_symbols())
        if pid in ("nifty50", "banknifty"):
            return set(universes.symbols("IN", pid))
        key = {"nifty500": "nifty500", "midcap150": "midcap150", "smallcap250": "smallcap250"}[pid]
        return {x for x in db.json_value(db.get_setting(breadth.MEMBERS_KEY + key), []) if isinstance(x, str)}
    except Exception:                          # a list that can't be read narrows to nothing, it never breaks the page
        return set()


def index_sets(region: str) -> dict[str, tuple[str, set[str]]]:
    """{id: (name, members)} for a market's indices, kept for ten minutes."""
    from .intel.net import TTLCache
    global _sets
    if _sets is None:
        _sets = TTLCache(max_items=4, max_bytes=2 * 1024 * 1024)
    hit = _sets.get(region)
    if hit is None:
        hit = {pid: (name, _members(region, pid)) for pid, name in INDEX_SETS.get(region, ())}
        _sets.set(region, hit, 600)
    return hit


def fo_symbols() -> set[str]:
    """The stocks that have futures and options, from the exchange's lot-size file the F&O changes page keeps."""
    from . import fo_changes
    try:
        rows = (fo_changes.load_state().get("lots") or {}).get("rows") or {}
        return {s for s, r in rows.items() if isinstance(r, dict) and not r.get("index")}
    except Exception:
        return set()


def band_of(region: str, r: dict | None) -> str | None:
    """A company's size, by the definitions the screener uses: India by rank in market value, the US by amount."""
    from . import screens
    if not r or screens._num(r.get("market_cap")) is None:
        return None
    for b in SIZES:
        if screens._in_band(region, r, [b]):
            return b
    return None


def _snap(region: str) -> dict[str, dict]:
    """{symbol: the screener's stored row}: market value, sector, last close, the latest quarter against its year-ago quarter."""
    from . import screens
    try:
        return {r["symbol"]: r for r in screens.load_index(region).get("rows") or []}
    except Exception as e:
        print("results: the screener's rows could not be read:", str(e)[:120])
        return {}


class Context:
    """What the app keeps about the companies of a market, read once for a page: the screener's stored rows (market value, sector, last
    close, the latest quarter against a year before), the indices' members and the stocks with futures and options. `facts(symbol)` is
    what a calendar row says about its company; `facets(...)` what the filters offer."""

    def __init__(self, region: str):
        self.region = region
        self.snaps = _snap(region)
        self.sets = index_sets(region)
        self.fos = fo_symbols() if region == "IN" else set()

    def official(self, symbol: str) -> tuple[float | None, str | None]:
        """(close, day) of a listing the screener has no row for, from the exchange's own closes of the latest session (a REIT's or an
        InvIT's units: LIVE9B-025, "–" for their price and yield though they trade). (None, None) when that day isn't stored."""
        if self.region != "IN":
            return None, None
        if not hasattr(self, "_closes"):
            self._closes: tuple[dict, str | None] = ({}, None)
            try:
                from . import last_session, official_close
                day = last_session.latest_day("IN")
                self._closes = (official_close.stored(day) or {}, day)
            except Exception:
                pass
        rows, day = self._closes
        v = rows.get(symbol)
        return (v, day) if v else (None, None)

    def facts(self, symbol: str) -> dict:
        s = self.snaps.get(symbol) or {}
        last, last_at = (s.get("price"), s.get("price_at")) if s.get("price") is not None else self.official(symbol)
        return {"cap": s.get("market_cap"), "band": band_of(self.region, s), "sector": s.get("sector"), "last": last,
                "last_at": last_at, "last_live": bool(s.get("price_last")), "fo": symbol in self.fos, "indices": [name for pid, (name, mem) in self.sets.items() if symbol in mem],
                "q": ({"sales": s.get("q_sales"), "profit": s.get("q_profit"), "of": s.get("q_of")} if s.get("q_sales") is not None or s.get("q_profit") is not None else None)}

    def passes(self, r: dict, size=(), sector: str = "", index: str = "", fo: bool = False) -> bool:
        """Whether a row (with its company's facts) meets the size, sector, index and F&O choices."""
        return ((not size or r["band"] in size) and (not sector or r["sector"] == sector) and (not index or self.sets[index][0] in r["indices"])
                and (not fo or r["fo"]))

    def clean(self, size=(), sector: str = "", index: str = "") -> tuple[list[str], str, str]:
        """The choices as they can be used: sizes that exist, a sector as text, an index of this market (else none)."""
        return [b for b in (size or ()) if b in SIZES], str(sector or "")[:80], index if index in self.sets else ""

    def facets(self, rows: list[dict]) -> dict:
        return facets(self.region, rows, self.sets, bool(self.fos))


def _plain(r: dict) -> bool:
    """A meeting about the results alone, not "Financial Results/Dividend" or "...Fund Raising"."""
    return bool(PLAIN_RESULTS.match(str(r.get("purpose") or "").strip()))


RESULTS_GAP = 30                     # results days of one company this close together are one results (a meeting put off, two sources' dates)
MIN_USUAL = 2                        # earlier results days a "usual move" needs: one day's move is that day's, not a usual one


def one_per_results(days) -> list[str]:
    """site89b: a company's results days, newest first, one per results: days within RESULTS_GAP of a later kept one are the same results
    (SETCO's 29 and 31 Aug, Simbhaoli's 12 and 26 Aug, a US company's results dated a day apart by two sources) and counted once, under
    the later day (a meeting put off is held on its new date)."""
    out: list[str] = []
    for d in sorted({x for x in days or [] if isinstance(x, str) and len(x) >= 10}, reverse=True):
        try:
            if out and (date.fromisoformat(out[-1][:10]) - date.fromisoformat(d[:10])).days <= RESULTS_GAP:
                continue
        except ValueError:
            continue
        out.append(d)
    return out


def _near(d: str, anchors) -> bool:
    try:
        x = date.fromisoformat(d[:10])
        return any(abs((x - date.fromisoformat(a[:10])).days) <= RESULTS_GAP for a in anchors or [])
    except ValueError:
        return False


def _moves_of(region: str, symbol: str, store: dict, own=()) -> dict | None:
    """The company's usual move on a results day: the average size of its moves over its earlier results days (one per results), with
    the days it stands on. site89b ("Usual move" checked): `own` are the dates of the results the row itself is for, left out (BURL's
    row for 24 Nov said "±0.4%", its own results' move under the company data's date of 23 Nov, and NVDA's "±3.3%" was its 17 Nov move
    alone: a US company had only its latest results day kept); fewer than MIN_USUAL earlier days is no usual move."""
    got = (store.get("rows") or {}).get(symbol)
    if not got or not got.get("moves"):
        return None
    kept = {m[0]: m[1] for m in got["moves"] if isinstance(m, list) and len(m) >= 2 and plausible_move(m[1]) and isinstance(m[0], str)}
    days = [d for d in one_per_results(kept) if not _near(d, own)][:PAST_KEEP]
    if len(days) < MIN_USUAL:
        return None
    pcts = [kept[d] for d in days]
    return {"avg": round(sum(abs(x) for x in pcts) / len(pcts), 1), "n": len(pcts), "last": pcts[:4], "dates": days,
            "basis": results_react.BASIS}


def _today_dates(day: str | None, today: date) -> str | None:
    """The `on` choice as an ISO date: "today", "tomorrow" or a date; None for every day."""
    if day in ("today", "tomorrow"):
        return (today + timedelta(days=1 if day == "tomorrow" else 0)).isoformat()
    return day if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day or "")) else None


def view(region: str, uid: str, scope: str = "mine", q: str = "", today: date | None = None, limit: int = DAY_ROWS,
         day: str | None = None, *, size=(), sector: str = "", index: str = "", fo: bool = False, purpose: str = "", on: str = "",
         sort: str = "cap", desc: bool | None = None, day_rows: int | None = None, later_rows: int = LATER_ROWS) -> dict:
    """This week and next, Monday to Sunday: the user's own stocks, or every company in the calendar, day by day, narrowed by
    company size, sector, index, F&O and the meeting's purpose, and sorted. Every day is listed with how many companies it has;
    on "All companies" a day shows its first `limit` rows (the user's own first) and says how many more it has, and `day` (ISO)
    asks for more of one day: its first `day_rows` (all of it, up to DAY_MAX, when not given). DE-026: a cut at the 400th row of the week dropped all of Saturday 31 Oct (NTPC among them) under
    "And 66 more". Each row carries what the app already keeps about the company (its market value, sector, last close, the
    latest quarter against a year before and its usual move on a results day) and whether it has futures and options."""
    today = today or local_today(region)
    cal = load(region)
    mine = set(my_stocks(uid, region))
    q = re.sub(r"[^A-Z0-9&.\- ]", "", (q or "").upper()).strip()[:30]
    day = day if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day or "")) else None
    ctx = Context(region)
    size, sector, index = ctx.clean(size, sector, index)
    only = _today_dates(on, today)
    sort = sort if sort in SORTS else "cap"
    desc = (sort != "name") if desc is None else bool(desc)
    mv = load_moves(region)
    try:
        past = load_past(region)["rows"]
    except Exception:
        past = None                              # not known: the rows say nothing, and the page asks for each as before
    first, last = week_of(today)[0], week_of(today)[0] + timedelta(days=13)

    def rich(r: dict) -> dict:
        out = {**r, "mine": r["symbol"] in mine, **ctx.facts(r["symbol"]), "moves": _moves_of(region, r["symbol"], mv, (r["date"],)),
               # LIVE20A-006: how many earlier results days are kept for the company: with none it can have no usual move, and the page knows
               # that from the first frame (the US column stood 10 s with "–" on every row while each was asked for). site89b: one per
               # results, the row's own left out
               **({"mv_days": len([d for d in one_per_results(past.get(r["symbol"])) if not _near(d, (r["date"],))])} if past is not None else {})}
        if region == "US" and (r.get("out") or {}).get("numbers"):
            # LIVE16A-005: a foreign filer's stored figures (stored as dollars before) in the currency it reports in, the dollars beside them
            out["out"] = {**r["out"], "numbers": in_currency([{**n, "label": EPS_LABEL} if n.get("label") == "EPS" else n for n in r["out"]["numbers"]], *_report_currency(r["symbol"], ctx.snaps))}
        if out.get("q") and too_old(out["q"].get("of"), r["date"]):
            out["q"] = {"sales": None, "profit": None, "of": out["q"].get("of"), "unreported": True}
        if not r.get("name") and (ctx.snaps.get(r["symbol"]) or {}).get("name"):
            out["name"] = ctx.snaps[r["symbol"]]["name"]
        out["name"] = display_name(region, out.get("name"))
        return out

    window = [rich(r) for r in cal["rows"] if first.isoformat() <= r["date"] <= last.isoformat()
              and (scope == "all" or r["symbol"] in mine) and (not q or q in r["symbol"] or q in str(r.get("name") or "").upper())]

    def keep(r: dict) -> bool:
        return (ctx.passes(r, size, sector, index, fo) and (purpose != "results" or _plain(r)) and (purpose != "more" or not _plain(r))
                and (not only or r["date"] == only))

    narrowed = [r for r in window if keep(r)]
    val = {"cap": lambda r: r["cap"], "name": lambda r: str(r.get("name") or r["symbol"]).lower(), "move": lambda r: (r["moves"] or {}).get("avg"),
           "sales": lambda r: (r["q"] or {}).get("sales"), "profit": lambda r: (r["q"] or {}).get("profit")}[sort]

    def ordered(rows: list[dict]) -> list[dict]:
        """By the figure chosen (a company without it after the rest), then by day, the user's own stocks first within each."""
        rows = sorted(rows, key=lambda r: r["symbol"])
        have = sorted((r for r in rows if val(r) is not None), key=val, reverse=desc)
        rows = have + [r for r in rows if val(r) is None]
        return sorted(rows, key=lambda r: (r["date"], r["symbol"] not in mine))

    weeks, more = [], 0
    for label, start in (("This week", first), ("Next week", first + timedelta(days=7))):
        end = start + timedelta(days=6)
        rows = ordered([r for r in narrowed if start.isoformat() <= r["date"] <= end.isoformat()])
        days, shown = [], []
        for d in sorted({r["date"] for r in rows}):
            on_day = [r for r in rows if r["date"] == d]
            if scope != "all":
                cap = len(on_day)
            elif d == day:
                cap = min(len(on_day), max(limit, min(DAY_MAX, day_rows or DAY_MAX)))
            else:
                cap = max(1, limit)
            shown += on_day[:cap]
            # LIVE10A-020: a US company dated on a Sunday or an exchange holiday (Thu 26 Nov, Thanksgiving) is a date the source estimates,
            # not a session: the page gives such a day no chip (India's boards do meet and file on a Saturday: every day keeps its chip)
            days.append({"date": d, "count": len(on_day), "shown": min(cap, len(on_day)), "session": _session_day(region, d)})
            more += max(0, len(on_day) - cap)
        weeks.append({"label": label, "from": start.isoformat(), "to": end.isoformat(), "days": days, "rows": shown})
    # what is announced past next week: the nearest days first, the largest companies first in each (every filter applies)
    after = [r for r in (rich(r) for r in cal["rows"] if r["date"] > last.isoformat() and (scope == "all" or r["symbol"] in mine)
                         and (not q or q in r["symbol"] or q in str(r.get("name") or "").upper())) if keep(r)]
    after.sort(key=lambda r: (r["date"], -(r["cap"] or 0), r["symbol"]))
    # the page's own short list carries what a row of the two weeks does (the redesign, 30 Dec 2026: one look for every row); the Calendar's long one stays small
    keys = ("symbol", "name", "date", "when", "purpose", "url", "mine", *(("region", "cap", "last", "last_at", "last_live", "band", "sector", "fo", "q", "moves", "mv_days") if later_rows <= LATER_ROWS else ()))
    later = {"total": len(after), "rows": [{k: r.get(k) for k in keys} for r in after[:max(0, min(later_rows, MAX_ROWS))]]}
    unknown = sum(1 for r in window if r["band"] is None)       # said whatever the filters (CX2: sizes adding to 9 under "10 companies")
    return {"region": region, "scope": scope, "today": today.isoformat(), "updated_at": cal["at"], "weeks": weeks, "later": later,
            "more": more, "day_rows": limit, "mine_count": len(mine), "alerts": alerts_on(uid), "note": NOTE, "groups": groups_of(cal["rows"], mine, first, today),
            "total": len(window), "matching": len(narrowed), "unknown_size": unknown,
            "filters": {"size": size, "sector": sector, "index": index, "fo": bool(fo), "purpose": purpose if purpose in ("results", "more") else "", "on": on if only else "", "sort": sort},
            "facets": ctx.facets(window)}


def groups_of(rows: list[dict], mine: set[str], first: date, today: date) -> dict[str, int]:
    """How many companies stand in each of the page's boxes, whatever is chosen or filtered: this week, next week, later, the reader's own stocks, and those
    of these two weeks whose day has gone by or whose results are filed."""
    a, b, c, now = first.isoformat(), (first + timedelta(days=7)).isoformat(), (first + timedelta(days=14)).isoformat(), today.isoformat()
    rows = [r for r in rows if r["date"] >= a]
    two = [r for r in rows if r["date"] < c]
    return {"this": sum(r["date"] < b for r in two), "next": sum(r["date"] >= b for r in two), "later": len(rows) - len(two),
            "mine": sum(r["symbol"] in mine for r in rows), "held": sum(r["date"] < now or bool(r.get("out")) for r in two)}


def _session_day(region: str, iso: str) -> bool:
    """LIVE10A-020: whether `iso` is a trading day of the market (True when the calendar can't say)."""
    try:
        from .data.calendar import is_trading_day
        return bool(is_trading_day(region, date.fromisoformat(iso)))
    except Exception:
        return True


def facets(region: str, rows: list[dict], sets: dict, has_fo: bool) -> dict:
    """What the filters offer for these companies, each with how many it holds: the sizes, the sectors, the indices, F&O stocks."""
    sectors: dict[str, int] = {}
    sizes: dict[str, int] = {}
    for r in rows:
        if r.get("sector"):
            sectors[r["sector"]] = sectors.get(r["sector"], 0) + 1
        if r.get("band"):
            sizes[r["band"]] = sizes.get(r["band"], 0) + 1
    from . import screens
    return {"sizes": [{"id": b, "label": screens.CAP_BANDS[region][b][0], "count": sizes.get(b, 0)} for b in SIZES],
            "sectors": [{"name": n, "count": c} for n, c in sorted(sectors.items(), key=lambda kv: (-kv[1], kv[0]))],
            "indices": [{"id": pid, "name": name, "count": sum(1 for r in rows if name in r["indices"])} for pid, (name, _) in sets.items()],
            "fo": sum(1 for r in rows if r.get("fo")) if has_fo else None}


# ---------- what the app keeps about a company's earlier results days ----------
PAST_KEY = "results:past:"           # results:past:<region> = {"at", "rows": {symbol: [ISO dates, newest first, at most PAST_KEEP]}}
MOVES_KEY = "results:mv:"            # results:mv:<region> = {"rows": {symbol: {"at", "moves": [[date, % move], ...]}}}
PAST_KEEP = 6                        # results days kept for each company
PAST_BACK_DAYS = 480                 # how far back the weekly read of the calendar goes
PAST_CHUNK = 92                      # days asked for in one read
MOVES_PER_ASK = 6                    # companies' price histories read for one request: the rest wait for the next
MOVES_BUDGET = 2.0                   # seconds one request spends reading price histories; the rest are answered "pending" (asked again; perf142: 8 s held the results page 3.9 s)
IMPLIED_BUDGET = 8.0                 # the same for the option chains of one request
MAX_PAST = 4000                      # companies in either store
HISTORY_DAYS = 500                   # days of daily prices read for a company's moves
_hist = {"fn": None, "options": None, "options_many": None, "filed": None, "times": None}
FILED_PER_ASK = 6                    # US companies whose earnings releases (the SEC's filing list) one request reads for their results days
_filed_asked: dict = {}              # symbol -> the day its filing list was last read for its results days (once a day each)


def setup(history=None, options=None, options_many=None, filed=None, times=None):
    """Where the daily prices (region, symbol, days) and a stock's option chain (symbol, expiry) come from: main.py's readers, or a test's.
    `options_many` (symbols, day) -> {symbol: implied move or None} reads several stocks at once, where given. `filed` (symbol) -> the
    ISO days a US company filed its earnings releases (8-K, item 2.02) with the SEC: its earlier results days (site89b). `times`
    (region, symbol) -> {day: "bmo", "dmh" or "amc"} by the company's own filings (rel225)."""
    _hist["fn"], _hist["options"], _hist["options_many"], _hist["filed"], _hist["times"] = history, options, options_many, filed, times
    _filed_asked.clear()
    if _implied is not None:
        _implied.clear()                     # the implied moves kept were read from the sources set before


def load_past(region: str) -> dict:
    got = db.json_value(db.get_setting(PAST_KEY + region), {})
    return {"at": got.get("at"), "rows": got.get("rows") if isinstance(got.get("rows"), dict) else {}, "when": got.get("when") if isinstance(got.get("when"), dict) else {}}


def _when_of(region: str, r: dict) -> str | None:
    """rel225: whether a calendar row's results came before the open, while the market traded or after the close: the calendar's own word, else
    the time of the results filing, when it was made that day."""
    at = str((r.get("out") or {}).get("at") or "")
    return results_react.code_of(r.get("when")) or (results_react.session_at(region, at) if at[:10] == r.get("date") else None)


def add_past(region: str, rows: list[dict], today: date) -> int:
    """Put results days (calendar rows with a date before `today`) in the company's list of earlier ones. Returns how many were new."""
    new = 0
    with _lock:
        st = load_past(region)
        have, whens, told = st["rows"], st["when"], False
        for r in rows:
            if not r.get("date") or r["date"] >= today.isoformat() or not r.get("symbol"):
                continue
            ds = have.get(r["symbol"]) or []
            if (w := _when_of(region, r)) and (whens.get(r["symbol"]) or {}).get(r["date"]) != w:
                whens[r["symbol"]] = {**(whens.get(r["symbol"]) or {}), r["date"]: w}
                told = True
            if r["date"] not in ds:
                got = one_per_results(set(ds) | {r["date"]})[:PAST_KEEP]       # site89b: one day per results
                if got != ds:
                    have[r["symbol"]] = got
                    new += 1
        if new or told:
            if len(have) > MAX_PAST:
                for s in sorted(have, key=lambda s: have[s][0])[: len(have) - MAX_PAST]:
                    have.pop(s)
            db.set_setting(PAST_KEY + region, json.dumps({"at": datetime.now(ZoneInfo(TZ[region])).isoformat(timespec="minutes"), "rows": have,
                                                               "when": {s: k for s, w in whens.items() if (k := {d: v for d, v in w.items() if d in (have.get(s) or [])})}},
                                                              separators=(",", ":")))
    return new


def backfill(region: str, sources: dict, today: date | None = None) -> int:
    """The results days of the last sixteen months, read from the same feeds as the calendar (India's board meetings, the US results
    list) a quarter at a time: what a company's earlier moves are worked out from. Returns how many days were new."""
    today = today or local_today(region)
    new = 0
    for k in range(0, PAST_BACK_DAYS, PAST_CHUNK):
        to = today - timedelta(days=k + 1)
        frm = max(today - timedelta(days=PAST_BACK_DAYS), to - timedelta(days=PAST_CHUNK - 1))
        try:
            if region == "IN":
                got = india_rows(sources["in"].board_meetings(datetime.combine(frm, datetime.min.time()), datetime.combine(to, datetime.min.time())))
            else:
                got = us_rows(sources["us"].earnings_between(frm, to))
        except (SourceError, AttributeError, KeyError) as e:
            print("results history:", region, str(e)[:120])
            continue
        new += add_past(region, [r for r in got if frm.isoformat() <= r["date"] <= to.isoformat()], today)
    return new


def load_moves(region: str) -> dict:
    try:
        got = db.json_value(db.get_setting(MOVES_KEY + region), {})
    except Exception:
        return {"rows": {}}
    return {"rows": got.get("rows") if isinstance(got.get("rows"), dict) else {}}


def reaction(bars: list[dict], day: date, when: str | None = None) -> float | None:
    """The share's move on one results day by the app's one rule (results_react.react): `when` says whether the results came before the open,
    while the market traded or after the close. None without the closes it needs, or for a move that is a split."""
    got = results_react.react([(str(b["t"])[:10], b["c"]) for b in bars if b.get("c")], day.isoformat(), when)
    return got["pct"] if got and plausible_move(got["pct"]) else None


def plausible_move(pct) -> bool:
    """site89b: a change over a results day of half or less, or double or more, is a change of the price's basis (a split or a reverse split
    in the daily prices: Vicarious Surgical's "usual move" read ±900.0% from a 1-for-10 reverse split), not what the results did."""
    return isinstance(pct, (int, float)) and -50 < pct < 100


SINCE_DAYS = 7                       # a results day this recent has "since the results" beside it
_since = None


def recent_event(region: str, symbol: str, today: date) -> str | None:
    """The date of this company's newest results day in the last SINCE_DAYS days that has come (a day before today, or today's once
    its results are filed), from the stored calendar."""
    frm = (today - timedelta(days=SINCE_DAYS)).isoformat()
    days = [r["date"] for r in load(region)["rows"] if r["symbol"] == symbol and frm <= r["date"] <= today.isoformat()
            and (r["date"] < today.isoformat() or r.get("out"))]
    return max(days) if days else None


def since_move(bars: list[dict], day: date) -> float | None:
    """The change from the close before a results day to the latest close, once a session on or after the day has traded."""
    seen = sorted(((str(b["t"])[:10], float(b["c"])) for b in bars if b.get("c")), key=lambda x: x[0])
    before = [c for d, c in seen if d < day.isoformat()]
    if not before or not seen or seen[-1][0] < day.isoformat() or before[-1] <= 0:
        return None
    return round((seen[-1][1] / before[-1] - 1) * 100, 2)


def _busy(e: Exception) -> bool:
    """A read that met a busy source (the broker's request turns booked ahead, a rate limit): worth asking again in a moment, never kept."""
    return bool(getattr(e, "busy", False)) or "busy" in type(e).__name__.lower() or isinstance(e, TimeoutError)


def _whens(timed: dict | None, days: list[str]) -> dict[str, str]:
    return {d: timed[d] for d in days if (timed or {}).get(d)}


def _release_times(region: str, symbol: str) -> dict[str, str]:
    """rel225: {results day: "bmo", "dmh" or "amc"} by the times of the company's own filings, from what the server holds (main's reader:
    `times`); {} when none is held."""
    read = _hist.get("times")
    if read is None:
        return {}
    try:
        return dict(read(region, symbol) or {})
    except Exception as e:
        print("results times:", region, symbol, str(e)[:100])
        return {}


def moves_for(region: str, symbols: list[str], today: date | None = None, pending: list[str] | None = None,
              budget: float | None = None) -> dict[str, dict | None]:
    """For each company: {"moves": ..., "since": ...}. `moves`: what its price did over its earlier results days (see reaction),
    worked out from its daily prices, read once and kept (a company's list changes only when it has a new results day); `since`:
    the change from the close before its newest results day (the last week's) to the latest close, kept ten minutes. At most
    MOVES_PER_ASK companies' price histories are read in one call, for at most MOVES_BUDGET seconds; a company with neither is None.
    `pending` (a list) is given the companies still to be read: not reached in this call, or their source was busy. A busy read is
    never kept as "nothing" (owner, 5 Nov: the page's "Past results-day moves" sat on "Reading…" behind the broker's queue, and a busy
    read had been kept as no moves until the company's next results day); a read that failed otherwise is kept for the day."""
    from .intel.net import TTLCache
    global _since
    if _since is None:
        _since = TTLCache(max_items=500, max_bytes=1024 * 1024)
    today = today or local_today(region)
    uniq = list(dict.fromkeys(symbols))
    start = time.monotonic()
    budget = MOVES_BUDGET if budget is None else budget
    if region == "US":
        _filed_days(uniq, today, start, budget)
    kept_past = load_past(region)
    past, whens = kept_past["rows"], kept_past["when"]
    store = load_moves(region)
    rows = store["rows"]
    events = {s: recent_event(region, s, today) for s in uniq}
    # site89b: the dates of each company's results on the calendar now are its own results, never part of its usual move
    own: dict[str, list[str]] = {}
    for r in load(region)["rows"]:
        if r.get("symbol") in events:
            own.setdefault(r["symbol"], []).append(r["date"])
    stale = lambda s: not rows.get(s) or rows[s].get("dates") != past[s] or rows[s].get("rule") != results_react.RULE or any((rows[s].get("when") or {}).get(d) != w for d, w in _whens(whens.get(s), past[s]).items()) or (rows[s].get("failed") and rows[s].get("at") != today.isoformat())  # noqa: E731
    todo = [s for s in uniq if (past.get(s) and stale(s)) or (events[s] and _since.get((region, s, events[s])) is None)]
    read = _hist.get("fn")
    done, changed = 0, False
    for i, s in enumerate(todo):
        if read is None:
            break
        if done >= MOVES_PER_ASK or (done and time.monotonic() - start > budget):         # at least one a call
            if pending is not None:
                pending.extend(todo[i:])
            break
        done += 1
        w = _whens({**_release_times(region, s), **(whens.get(s) or {})}, past[s]) if past.get(s) else {}          # rel225: the calendar's own word first
        try:
            bars = read(region, s, HISTORY_DAYS)
        except Exception as e:
            print("results moves:", region, s, str(e)[:100])
            if _busy(e):
                if pending is not None:
                    pending.append(s)
                continue
            if past.get(s):
                rows[s] = {"at": today.isoformat(), "dates": past[s], "moves": [], "failed": True, "rule": results_react.RULE, "when": w}
                changed = True
            if events[s]:
                _since.set((region, s, events[s]), {"pct": None}, 600)
            continue
        if past.get(s) and stale(s):
            mv = [[d, reaction(bars, date.fromisoformat(d), w.get(d)), w.get(d) or ""] for d in past[s][:PAST_KEEP]]
            rows[s] = {"at": today.isoformat(), "dates": past[s], "moves": [m for m in mv if m[1] is not None], "rule": results_react.RULE, "when": w}
            changed = True
        if events[s]:
            _since.set((region, s, events[s]), {"pct": since_move(bars, date.fromisoformat(events[s]))}, 600)
    if changed:
        with _lock:
            fresh = load_moves(region)["rows"]
            fresh.update({s: rows[s] for s in uniq if s in rows})
            if len(fresh) > MAX_PAST:
                for s in sorted(fresh, key=lambda s: fresh[s].get("at") or "")[: len(fresh) - MAX_PAST]:
                    fresh.pop(s)
            db.set_setting(MOVES_KEY + region, json.dumps({"rows": fresh}, separators=(",", ":")))
        rows = fresh
    out: dict[str, dict | None] = {}
    for s in uniq:
        got = (_since.get((region, s, events[s])) or {}).get("pct") if events[s] else None
        # a move worked out by an earlier rule (the results day's own close for a company that reports after it) waits for its new reading
        mv = None if (rows.get(s) or {}).get("rule") != results_react.RULE else _moves_of(region, s, {"rows": rows}, [*own.get(s, []), *([events[s]] if events[s] else [])])
        out[s] = {"moves": mv, "since": {"date": events[s], "pct": got} if got is not None else None} if (mv or got is not None) else None
    return out


def _filed_days(symbols: list[str], today: date, start: float, budget: float) -> None:
    """site89b: a US company's earlier results days from its earnings releases on the SEC's filing list (8-K, item 2.02, the day the
    results came out), for one with fewer than PAST_KEEP kept: the US company data's past calendar came back empty, so a US company had
    only its latest results day and its "usual move" was that one day's move. At most FILED_PER_ASK companies a request, each once a day."""
    read = _hist.get("filed")
    if read is None:
        return
    past = load_past("US")["rows"]
    asked = 0
    for s in symbols:
        if asked >= FILED_PER_ASK or (asked and time.monotonic() - start > budget / 2):
            break
        if _filed_asked.get(s) == today.isoformat() or len(one_per_results(past.get(s))) >= PAST_KEEP:
            continue
        asked += 1
        _filed_asked[s] = today.isoformat()
        if len(_filed_asked) > MAX_PAST:
            _filed_asked.pop(next(iter(_filed_asked)))
        try:
            days = [d for d in read(s) or [] if isinstance(d, str) and d[:10] < today.isoformat()
                    and d[:10] >= (today - timedelta(days=PAST_BACK_DAYS)).isoformat()]
        except Exception as e:                   # a company the SEC doesn't have (a foreign filer) or a busy source: its calendar days stay
            print("results days from filings:", s, str(e)[:100])
            continue
        if days:
            add_past("US", [{"symbol": s, "date": d[:10]} for d in days], today)


IMPLIED_FRESH = 300.0                # seconds an implied move is served as it is; older, it is served at once and read again behind it
IMPLIED_KEEP = 12 * 3600.0           # seconds one is kept at all (the next session's options price it afresh)
_implied = None                      # (symbol, day) -> the last read (a dict, or None for "no option prices"), bounded
_implied_busy: set = set()           # keys being read again behind the page
_implied_lock = threading.Lock()
_implied_pool = None


def _implied_store():
    global _implied
    if _implied is None:
        from .intel.net import TTLCache
        _implied = TTLCache(max_items=1500, max_bytes=1024 * 1024)
    return _implied


def _implied_again(keys: list[tuple], day: str | None) -> None:
    """Read these stocks' implied moves again behind the page, one batch at a time, each key once while it is being read."""
    global _implied_pool
    with _implied_lock:
        keys = [k for k in keys if k not in _implied_busy]
        if not keys:
            return
        _implied_busy.update(keys)
        if _implied_pool is None:
            from concurrent.futures import ThreadPoolExecutor
            _implied_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="results-implied")

    def go():
        try:
            _implied_read([k[0] for k in keys], day, None, None)
        except Exception as e:
            print("results implied: read behind the page:", str(e)[:100])
        finally:
            with _implied_lock:
                _implied_busy.difference_update(keys)
    _implied_pool.submit(go)


def implied_for(symbols: list[str], day: str | None = None, pending: list[str] | None = None, budget: float | None = None) -> dict[str, dict | None]:
    """For stocks with futures and options: the at-the-money straddle of the first expiry on or after the results day, as a share
    of the price (the move the options price in to that expiry). From the option prices the app already reads; None for a stock
    without them now (the broker is not connected, no quote for the strike, no expiry that late). At most 8 stocks, read for at most
    IMPLIED_BUDGET seconds: `pending` (a list) is given the ones not reached or whose source was busy, to be asked again.
    LIVE6-015 (the column took 4.5 to 22.5 s to fill): the last read of each stock is served at once, read again behind the page once it
    is IMPLIED_FRESH seconds old; only a stock never read waits for its read."""
    store = _implied_store()
    asked = list(dict.fromkeys(symbols))[:8]
    out: dict[str, dict | None] = {}
    old: list[tuple] = []
    todo: list[str] = []
    for s in asked:
        key = (s, day)
        at = store.stored_at(key)
        hit = store.get(key) if at is not None else None
        if hit is None:
            todo.append(s)
            continue
        out[s] = hit.get("v")
        if time.time() - at >= IMPLIED_FRESH:
            old.append(key)
    if old:
        _implied_again(old, day)
    if todo:
        out.update(_implied_read(todo, day, pending, budget))
    return {s: out.get(s) for s in asked}


def _implied_read(symbols: list[str], day: str | None, pending: list[str] | None, budget: float | None) -> dict[str, dict | None]:
    """The implied moves read now, each kept (a busy read is never kept, so it is asked again)."""
    mine: list[str] = []
    got = _implied_now(symbols, day, mine, budget)
    if pending is not None:
        pending.extend(mine)
    store = _implied_store()
    for s, v in got.items():
        if s not in mine:
            store.set((s, day), {"v": v}, IMPLIED_KEEP)
    return got


def _implied_now(symbols: list[str], day: str | None = None, pending: list[str] | None = None, budget: float | None = None) -> dict[str, dict | None]:
    fn, many = _hist.get("options"), _hist.get("options_many")
    out: dict[str, dict | None] = {}
    fos = fo_symbols()
    if many is not None:                     # every stock in one go: two quote calls in all
        asked = list(dict.fromkeys(symbols))[:8]
        out = {s: None for s in asked}
        want = [s for s in asked if s in fos]
        if not want:
            return out
        try:
            got = many(want, day) or {}
        except Exception as e:
            print("results implied:", ",".join(want)[:80], str(e)[:100])
            if _busy(e) and pending is not None:
                pending.extend(want)
            return out
        out.update({s: got.get(s) for s in want})
        return out
    start = time.monotonic()
    budget = IMPLIED_BUDGET if budget is None else budget
    done = 0
    for s in list(dict.fromkeys(symbols))[:8]:
        out[s] = None
        if fn is None or s not in fos:
            continue
        if done and time.monotonic() - start > budget:                                    # at least one a call
            if pending is not None:
                pending.append(s)
            continue
        done += 1
        try:
            got = fn(s, day)
        except Exception as e:
            print("results implied:", s, str(e)[:100])
            if _busy(e) and pending is not None:
                pending.append(s)
            continue
        out[s] = got
    return out


def straddle_move(chain: dict) -> dict | None:
    """The implied move from an option chain read around the money: ({"spot", "atm", "expiry", "rows": [{"strike", "ce", "pe"}]})."""
    spot, rows = chain.get("spot"), chain.get("rows") or []
    if not spot or not rows or not chain.get("expiry"):
        return None
    near = min(rows, key=lambda r: abs(r["strike"] - spot))
    px = lambda q: (q or {}).get("ltp") if (q or {}).get("ltp") else None          # noqa: E731
    ce, pe = px(near.get("ce")), px(near.get("pe"))
    if ce is None or pe is None:
        return None
    return {"pct": round((ce + pe) / spot * 100, 1), "strike": near["strike"], "expiry": chain["expiry"], "straddle": round(ce + pe, 2)}
