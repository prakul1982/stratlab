"""The daily rules watch: the official sources that publish a rate or rule in a form a program can read, fetched once
a day and compared with what StratLab uses (rules.py lists them all). A change is emailed to the admins and shown in
Admin → Checks → Rates and rules until an admin marks it seen. Nothing that would change a tax or money figure is ever applied by itself:
the small savings rates, the EPF rate and the SEC's fee can be taken up with "Use this" (owner_rates.py); any other changed rule is changed
in the code, with a test. Only a new quarter with every small savings rate unchanged moves its dates on alone.

Sources:
- NSE's F&O lot sizes (fo_mktlots.csv): the index lots, against the last copy read (the app reads lots from the
  broker each day, so this is for the record).
- The SEC's fee rate advisories: the latest Section 31 advisory (linked from the list page) against engine/costs.py US_SEC_FEE.
- The PPF rate table on the National Savings Institute's site against money_networth.py PPF_RATE.
- All twelve small savings rates on the National Savings Institute's quarterly table (and with them the RBI floating bond).
- The EPF rate, from the news: the provident fund's own site refuses servers, and the rate is one press release a year.
- FINRA's trading activity fee schedule against engine/costs.py US_FINRA.
- The Income Tax Department's news for anything about due dates; SEBI's circulars and BSE's notices about the rules StratLab types.
- NSE's circulars: any new one about transaction charges, freeze limits, lot sizes, STT, expiry days or trading hours.
  Freeze limits come only this way: NSE stopped publishing its qtyfreeze file in March 2024 (NSE/FAOP/61157), and
  the old address now opens that circular.

Kept in one app_settings row (ruleswatch:state); the day it last ran in ruleswatch:day, so a restart never runs it
twice or sends an alert twice."""
import csv
import hashlib
import html
import json
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from . import alerts, db, job_status, leader, owner_rates
from .http_retry import real_transport

KEY = "ruleswatch:state"
DAY_KEY = "ruleswatch:day"
IST = ZoneInfo("Asia/Kolkata")
RUN_AT = "07:40"                     # India time, every day: before the market opens
TIMEOUT = 20
MAX_SEEN = 400                       # circulars remembered
INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "NIFTYFPI")
CIRCULAR_DAYS = 14
CIRCULAR_WORDS = re.compile(r"transaction charge|quantity freeze|freeze limit|lot size|securities transaction tax|\bSTT\b|"
                            r"expiry day|weekly expiry|trading hours|market timing|contract specification|\bIPFT\b|"
                            r"closing auction|(?:trading|session|market) timings?|turnover fee", re.I)
# a due date moved: the words the Income Tax Department uses for it
DUE_WORDS = re.compile(r"due date|extend(?:s|ed|ing)?\b.{0,80}\b(?:date|return|audit|filing|payment)|extension of", re.I)
MOCK = re.compile(r"\bmock\b", re.I)            # a practice session changes nothing
LIST_MAX = 60                        # entries of one page looked at
SEC_UA = "StratLab research (contact@stratlab.studio)"


# ---------- reading each source ----------
def _cells(line: str) -> list[str]:
    """One line's cells: comma or tab separated, quotes ("1,440") kept together."""
    row = next(csv.reader([line], delimiter="\t" if "\t" in line else ","), [])
    return [c.strip() for c in row]


def read_lots(text: str) -> dict[str, int]:
    """{index: lot size} for the nearest month, from NSE's market lots CSV (UNDERLYING, SYMBOL, then a lot per month)."""
    out = {}
    for line in (text or "").splitlines():
        cells = _cells(line)
        up = [c.upper() for c in cells]
        hit = next((i for i, c in enumerate(up) if c in INDICES), None)
        if hit is None or up[hit] in out:
            continue
        lot = next((int(c) for c in cells[hit + 1:] if re.fullmatch(r"\d+", c)), None)
        if lot:
            out[up[hit]] = lot
    if not out:
        raise ValueError("No index lot sizes found in the file.")
    return out


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page or "")))


def sec_advisory_link(page: str) -> str | None:
    """The newest Section 31 advisory's address from the SEC's list page: the list names filing-fee (Section 6(b))
    advisories too, and holds no rate itself (R84-007: unread for 20 days after the page moved the rates out)."""
    for m in re.finditer(r'<a\b[^>]*href="([^"]*fee-rate-advisories/\d{4}-\d+)"[^>]*>(.*?)</a>', page or "", re.I | re.S):
        if re.search(r"Section\s*31", _text(m.group(2)), re.I):
            return m.group(1) if m.group(1).startswith("http") else "https://www.sec.gov" + m.group(1)
    return None


def read_sec_fee(page: str) -> float:
    """The latest Section 31 rate, in dollars a million, from the SEC's fee rate advisories page (the first one
    named on it is the newest)."""
    m = re.search(r"\$\s?(\d{1,3}\.\d{2})\s*per\s*million", _text(page), re.I)
    if not m:
        raise ValueError("No fee rate ($ per million) found on the page.")
    return float(m.group(1))


def read_ppf(page: str) -> float:
    """The PPF rate, % a year: the newest row of the National Savings Institute's rate table ("01.04.2020 TO
    30.09.2026 7.1"), else the first rate named after PPF on a rates page."""
    t = _text(page)
    rows = re.findall(r"(\d{2})\.(\d{2})\.(\d{4})\s*TO\s*\d{2}\.\d{2}\.\d{4}\s*(\d{1,2}\.\d{1,2})(?![\d.])", t, re.I)
    if rows and re.search(r"Public\s+Provident\s+Fund|\bPPF\b", t, re.I):
        d, m, y, rate = max(rows, key=lambda r: (r[2], r[1], r[0]))
        if 3 <= float(rate) <= 15:
            return float(rate)
    for m in re.finditer(r"(?:Public\s+Provident\s+Fund|\bPPF\b)(.{0,240})", _text(page), re.I):
        for n in re.finditer(r"(?<![\d.])(\d{1,2}\.\d{1,2})(?![\d.])", m.group(1)):
            v = float(n.group(1))
            if 3 <= v <= 15:
                return v
    raise ValueError("No PPF rate found on the page.")


def read_circulars(data, words: re.Pattern | None = None) -> list[dict]:
    """[{id, date, subject, url}] from NSE's circulars answer, read loosely (whatever the fields are called), keeping
    only those about the rules StratLab hard-codes (or those whose subject matches `words`)."""
    words = words or CIRCULAR_WORDS
    rows: list[dict] = []

    def walk(x, depth=0):
        if depth > 5:
            return
        if isinstance(x, list):
            for r in x:
                if isinstance(r, dict):
                    rows.append(r)
                walk(r, depth + 1)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v, depth + 1)
    walk(data)
    out = []
    for r in rows:
        subject = next((str(v) for k, v in r.items() if "sub" in str(k).lower() and isinstance(v, str)), "")
        if not subject or not words.search(subject):
            continue
        day = next((str(v) for k, v in r.items() if "date" in str(k).lower() and v), "")
        link = next((str(v) for k, v in r.items() if any(w in str(k).lower() for w in ("link", "file")) and isinstance(v, str)
                     and v.startswith("http")), "")
        no = next((str(v) for k, v in r.items() if re.search(r"no$|number", str(k), re.I) and isinstance(v, (str, int))), "")
        # the department that wrote it ("FAOP" for equity F&O), when the answer says
        low = {str(k).lower(): v for k, v in r.items()}
        dept = next((str(low[k]) for k in ("filedept", "dept", "circdepartment", "department")
                     if isinstance(low.get(k), str) and low[k]), "")
        cid = hashlib.sha1(f"{day}|{subject}".encode()).hexdigest()[:16]
        # NSE sends both "cirDate": "20261001" and "cirDisplayDate": "October 01, 2026": the id keeps the first (so a
        # circular seen before stays seen), the message shows the one people read
        shown = next((str(v) for k, v in r.items() if "display" in str(k).lower() and "date" in str(k).lower() and v), day)
        out.append({"id": cid, "date": shown[:30], "subject": subject[:300], "url": link[:300], "no": no[:60], "dept": dept[:60]})
    return out


def _entry(day: str, subject: str, url: str = "") -> dict:
    subject = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", subject)).split())[:300]
    return {"id": hashlib.sha1(f"{day}|{subject}".encode()).hexdigest()[:16], "date": day, "subject": subject, "url": url[:300], "no": "", "dept": ""}


def _kept(entries: list[dict], words: re.Pattern) -> list[dict]:
    if not entries:
        raise ValueError("The page has no entries: it may have changed.")
    return [e for e in entries[:LIST_MAX] if words.search(e["subject"]) and not MOCK.search(e["subject"])]


def read_tax_news(page: str) -> list[dict]:
    """The Income Tax Department's latest news about due dates: [{id, date, subject, url}]."""
    out = []
    for part in re.split(r'<div class="up-date">', page or "")[1:]:
        day = re.match(r"\s*(\d{1,2}-[A-Za-z]{3}-\d{4})", part)
        words = re.search(r"</div>(.*)", part, re.S)
        if not day or not words:
            continue
        link = re.search(r'href="(https?://[^"#]+)', part)
        out.append(_entry(day.group(1), re.sub(r"\bClick here\b.*", "", words.group(1), flags=re.S | re.I), link.group(1) if link else ""))
    return _kept(out, DUE_WORDS)


def read_sebi(page: str) -> list[dict]:
    """SEBI's newest circulars about the rules StratLab types."""
    rows = re.findall(r"<td>\s*([A-Z][a-z]{2} \d{2}, \d{4})\s*</td>\s*<td>\s*<a\s+href=\"([^\"]+)\"[^>]*>(.*?)</a>", page or "", re.S)
    return _kept([_entry(d, t, u) for d, u, t in rows], CIRCULAR_WORDS)


def read_bse(text: str) -> list[dict]:
    """BSE's notices (its own feed) about the rules StratLab types: its freeze limits, charges, lots and hours."""
    out = []
    for item in re.findall(r"<item>(.*?)</item>", text or "", re.S):
        title, link, day = (re.search(rf"<{t}>(.*?)</{t}>", item, re.S) for t in ("title", "link", "pubDate"))
        d = re.search(r"\d{1,2} [A-Z][a-z]{2} \d{4}", day.group(1)) if day else None
        if title and d:
            out.append(_entry(d.group(0), title.group(1), link.group(1).strip() if link else ""))
    return _kept(out, CIRCULAR_WORDS)


def read_small(page: str) -> dict:
    return owner_rates.next_small(owner_rates.read_small_savings(_text(page)))


# ---------- the sources ----------
def _expected_sec(today: date):
    from .engine.costs import US_SEC_FEE
    return round(US_SEC_FEE * 1e6, 2)


def _expected_small(today: date):
    return owner_rates.ITEMS["small_savings"]["now"]()


def _small_differs(value: dict, now: dict) -> bool:
    """Whether the page has rates StratLab doesn't: of a later quarter, or other rates for the same one. An older quarter is a page not
    updated yet."""
    a, b = (value["year"], value["quarter"]), (now["year"], now["quarter"])
    return a > b or (a == b and (value["rates"] != now["rates"] or value["frb_nsc"] != now["frb_nsc"]))


def _epf_differs(value: dict, now: dict) -> bool:
    return bool(value) and (value["fy"] > now["fy"] or (value["fy"] == now["fy"] and value["rate"] != now["rate"]))


def _expected_epf(today: date):
    return owner_rates.ITEMS["epf"]["now"]()


def _expected_finra(today: date):
    from .engine.costs import US_FINRA, us_finra
    return {str(y): list(us_finra(date(y, 6, 30))) for y in range(today.year, max(US_FINRA) + 1)}


def _show_finra(v: dict) -> str:
    return ", ".join(f"{y} ${a:.6f} to ${b:.2f}" for y, (a, b) in v.items())


def _expected_ppf(today: date):
    from .money_networth import PPF_RATE
    return PPF_RATE


SOURCES = [
    {"id": "nse_lots", "name": "NSE index lot sizes", "area": "market_rules", "how": "nse_file",
     "url": "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv", "read": read_lots, "expected": None,
     "where": "read from the broker each day; for the record",
     # plain words for Admin (DJ-029: code paths and bare numbers in the owner's page)
     "used": "Read from the broker each day; kept here for the record", "unit": "",
     "note": "Index names as NSE's contract file writes them: NIFTYNXT50 is the Nifty Next 50, MIDCPNIFTY the Nifty Midcap Select."},
    {"id": "sec_fee", "name": "SEC fee rate", "area": "trading_costs", "how": "sec",
     "url": "https://www.sec.gov/rules-regulations/fee-rate-advisories", "read": read_sec_fee, "expected": _expected_sec,
     "where": "engine/costs.py US_SEC_FEE ($ a million)",
     "used": "US trading costs in backtests and paper trading", "unit": " dollars a million on sells", "note": None},
    {"id": "ppf", "name": "PPF rate", "area": "interest_rates", "how": "web",
     # the table page, over http: the https site sends a certificate chain that can't be checked (R84-007), and Id_Pk=79
     # was the scheme's rules, whose first rate is 1968's 4.8%
     "url": "http://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=178", "read": read_ppf, "expected": _expected_ppf,
     "where": "money_networth.py PPF_RATE (% a year)",
     "used": "PPF growth in Net worth", "unit": "% a year", "note": None},
    {"id": "nse_circulars", "name": "NSE circulars on charges and contract rules", "area": "market_rules", "how": "nse_circulars",
     "url": "https://www.nseindia.com/resources/exchange-communication-circulars", "read": read_circulars, "expected": None,
     "where": "engine/costs.py, options/data.py",
     "used": "Indian trading costs and options contract rules", "unit": "", "note": None, "list": "NSE circular"},
    {"id": "small_savings", "name": "Small savings rates", "area": "interest_rates", "how": "web",
     "url": "http://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=132", "read": read_small, "expected": _expected_small, "differs": _small_differs,
     "show": lambda v: owner_rates.ITEMS["small_savings"]["show"](v), "where": "fixed_income.py SMALL_SAVINGS",
     "used": "Fixed-income rates, PPF growth and the RBI floating bond", "unit": "",
     "note": "A new quarter with every rate unchanged moves its dates on by itself; changed rates wait for you."},
    {"id": "epf", "name": "EPF rate", "area": "interest_rates", "how": "news", "query": "EPF interest rate declared CBT when:30d",
     "url": "https://www.epfindia.gov.in", "read": owner_rates.read_epf, "expected": _expected_epf, "differs": _epf_differs,
     "show": lambda v: owner_rates.ITEMS["epf"]["show"](v) if v else "none declared in the last month's news", "where": "money_networth.py EPF_RATE",
     "used": "EPF growth in Net worth", "unit": "",
     "note": "Read from news headlines (three outlets naming the same rate): check the labour ministry's release before using it."},
    {"id": "finra_taf", "name": "FINRA trading activity fee", "area": "trading_costs", "how": "web",
     "url": "https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule",
     "read": lambda page: owner_rates.read_finra(_text(page)), "expected": _expected_finra, "show": _show_finra, "where": "engine/costs.py US_FINRA",
     "used": "US trading costs in backtests and paper trading", "unit": "", "note": None},
    {"id": "tax_news", "name": "Income Tax Department's news on due dates", "area": "tax", "how": "web",
     "url": "https://www.incometax.gov.in/iec/foportal/latest-news", "read": read_tax_news, "expected": None, "where": "tax_due.py",
     "used": "Return and payment due dates in the tax pages and reminders", "unit": "", "note": None, "list": "Income Tax Department"},
    {"id": "sebi_circulars", "name": "SEBI circulars on charges and contract rules", "area": "market_rules", "how": "web",
     "url": "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=1&ssid=7&smid=0", "read": read_sebi, "expected": None,
     "where": "engine/costs.py, options/data.py, data/sessions.py", "used": "Indian trading costs, contract rules and market hours", "unit": "", "note": None, "list": "SEBI circular"},
    {"id": "bse_notices", "name": "BSE notices on charges and contract rules", "area": "market_rules", "how": "web",
     "url": "https://www.bseindia.com/data/xml/notices.xml", "read": read_bse, "expected": None, "where": "engine/costs.py, options/data.py FREEZES",
     "used": "SENSEX and BANKEX costs, freeze limits and lots", "unit": "", "note": None, "list": "BSE notice"},
]


def _same(value, expected) -> bool:
    """Whether what the source says matches what the code uses: every index both name for a table, else the number."""
    if isinstance(value, dict) and isinstance(expected, dict):
        return all(expected[k] == v for k, v in value.items() if k in expected)
    try:
        return abs(float(value) - float(expected)) < 1e-6
    except (TypeError, ValueError):
        return value == expected


def _moved(was, value) -> bool:
    """Whether a source's value changed: for a table, a row it had that now reads differently or is gone. A row read for
    the first time (NIFTYFPI's lot, once the file listed it) is kept without an alert (R85-003)."""
    if isinstance(was, dict) and isinstance(value, dict):
        return any(k not in value or value[k] != v for k, v in was.items())
    return json.dumps(was, sort_keys=True) != json.dumps(value, sort_keys=True)


def _diff_keys(was, value) -> set | None:
    """A table's rows that moved, for the alert to name; None for a single value."""
    if isinstance(was, dict) and isinstance(value, dict):
        return {k for k in set(was) | set(value) if was.get(k) != value.get(k)}
    return None


def _only(value, keys):
    return {k: v for k, v in value.items() if k in keys} if keys and isinstance(value, dict) else value


def _show(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k} {v:,}" if isinstance(v, (int, float)) else f"{k} {v}" for k, v in value.items())
    return f"{value:g}" if isinstance(value, float) else str(value)


# circulars whose change the code already carries: none of them waits for a look (Release 266: one stood in Admin as the owner's to read)
DONE = {"NSE/FAOP/78316": "the index freeze limits from 1 Jan 2027 (options/data.py FREEZES)"}


def _not_done(pending):
    """A list's new circulars without the ones in DONE; None when every one is."""
    if not isinstance(pending, dict) or not isinstance(pending.get("items"), list):
        return pending
    items = [c for c in pending["items"] if str(c.get("no") or "") not in DONE]
    return {**pending, "items": items} if items else None


# ---------- the stored state ----------
def state() -> dict:
    """{"sources": [...], "last_run"}: each source with its last value, what the code uses, the change waiting for an
    admin (pending) and the last error."""
    got = db.json_value(db.get_setting(KEY), {})
    got = got if isinstance(got, dict) else {}
    have = {s.get("id"): s for s in got.get("sources") or [] if isinstance(s, dict)}
    used = owner_rates.in_use()
    out = []
    for src in SOURCES:
        s = have.get(src["id"]) or {}
        out.append({"id": src["id"], "name": src["name"], "area": src["area"], "url": src["url"], "where": src["where"],
                    "used": src.get("used"), "unit": src.get("unit") or "", "note": src.get("note"),
                    "checked": s.get("checked"), "value": s.get("value"), "shown": s.get("shown"),
                    "expected": s.get("expected"), "error": _plain_error(s.get("error")), "fails": int(s.get("fails") or 0),
                    "pending": _not_done(_added_only(_once(s.get("pending")))), "in_use": used.get(src["id"]), "alerted": s.get("alerted"), "seen": s.get("seen") or []})
    return {"sources": out, "last_run": got.get("last_run")}


def _plain_error(e) -> str | None:
    """A source's failure in words: "[SSL: CERTIFICATE_VERIFY_FAILED] …" says the site's certificate couldn't be checked
    (R57-014); anything else as it came. Takes the exception, or an error already stored (R58-002: one saved before this
    showed raw until the next morning's read)."""
    if e is None:
        return None
    text = e if isinstance(e, str) else (str(getattr(e, "message", None) or e) or e.__class__.__name__)
    if "CERTIFICATE_VERIFY_FAILED" in text or "SSLCertVerificationError" in text:
        return "The site's security certificate couldn't be checked, so the page wasn't read."
    return text[:200]


def _rows(text) -> dict | None:
    """A table as _show writes it ("NIFTY 65, BANKNIFTY 30, NIFTYFPI 1,100") back into its rows; None for one value."""
    if not isinstance(text, str) or not text:
        return None
    out = {}
    for part in re.split(r",\s+(?=[A-Za-z])", text):
        name, _, val = part.strip().rpartition(" ")
        if not name:
            return None
        out[name] = val
    return out


def _added_only(pending):
    """None for a "changed at the source" table whose rows all read as they did, with rows only added: stored before a
    first-time row stopped counting as a change (R90-003: "NSE index lot sizes" waiting for a look, NIFTYFPI newly listed
    and every other lot the same), it no longer waits for one."""
    if not isinstance(pending, dict) or pending.get("why") != "changed at the source":
        return pending
    was, now = _rows(pending.get("was")), _rows(pending.get("now"))
    if was and now and all(now.get(k) == v for k, v in was.items()):
        return None
    return pending


def _once(pending):
    """A change waiting for a look with each circular in it once: a list stored before the exchange's repeats were
    dropped named one circular four times (R56-007)."""
    if not isinstance(pending, dict) or not isinstance(pending.get("items"), list):
        return pending
    seen, items = set(), []
    for c in pending["items"]:
        # by day and subject: the four copies may carry ids made from different date fields
        key = (str(c.get("date")), " ".join(str(c.get("subject")).lower().split())) if isinstance(c, dict) else repr(c)
        if key not in seen:
            seen.add(key)
            items.append(c)
    return {**pending, "items": items}


def _save(st: dict):
    db.set_setting(KEY, json.dumps(st, separators=(",", ":"), default=str))


def mark_seen(source_id: str) -> bool:
    """An admin has looked at a source's change: it stops showing (the same value never alerts again)."""
    st = state()
    hit = next((s for s in st["sources"] if s["id"] == source_id), None)
    if not hit or not hit["pending"]:
        return False
    hit["pending"] = None
    _save(st)
    return True


def use(source_id: str, by: str = "") -> dict:
    """Take up the value waiting at a source (Admin's "Use this"). LookupError when nothing waits, ValueError when it can't be used."""
    st = state()
    hit = next((s for s in st["sources"] if s["id"] == source_id), None)
    value = ((hit or {}).get("pending") or {}).get("use")
    if not value:
        raise LookupError(source_id)
    out = owner_rates.use(source_id, value, by=by)
    hit["pending"] = None
    _save(st)
    return out


def _usable(source_id: str, value):
    """The waiting value as "Use this" would take it, or None when this source's rule is only changed in the code."""
    if source_id not in owner_rates.ITEMS:
        return None
    v = value if isinstance(value, dict) else {"rate": value}
    try:
        return v if owner_rates.ITEMS[source_id]["ok"](v) else None
    except (KeyError, TypeError, ValueError):
        return None


# ---------- one run ----------
class Fetcher:
    """How each kind of source is read: NSE's files and API through the exchange feed (it holds the cookies NSE asks
    for), anything else with a plain request."""

    def __init__(self, feed=None, http: httpx.Client | None = None, news=None):
        self.feed = feed
        self.news = news                 # () -> the news source, for a rate that comes only as a press release
        self.http = http

    def _client(self) -> httpx.Client:
        if self.http is None:
            self.http = httpx.Client(timeout=TIMEOUT, follow_redirects=True, transport=real_transport(), headers={"User-Agent": SEC_UA})
        return self.http

    def get(self, src: dict, today: date):
        if src["how"] == "nse_file":
            return self.feed().nse._surv_text(src["url"])
        if src["how"] == "nse_circulars":
            frm = (today - timedelta(days=CIRCULAR_DAYS)).strftime("%d-%m-%Y")
            return self.feed().nse._get("/api/circulars", {"fromDate": frm, "toDate": today.strftime("%d-%m-%Y")},
                                        referer=src["url"], circuit="rules")
        if src["how"] == "news":
            return self.news().search(src["query"], "IN", limit=60)
        r = self._client().get(src["url"])
        r.raise_for_status()
        if src["how"] == "sec" and (link := sec_advisory_link(r.text)):
            r = self._client().get(link)
            r.raise_for_status()
        return r.text


def run(fetch: Fetcher, today: date, now: datetime | None = None) -> list[str]:
    """Read every source once, keep what came back, and return the lines to alert the admins with (none when nothing
    changed). A source that can't be read keeps its last value and counts the failure."""
    now = now or datetime.now(timezone.utc)
    st = state()
    by = {s["id"]: s for s in st["sources"]}
    lines: list[str] = []
    for src in SOURCES:
        s = by[src["id"]]
        s["checked"] = now.isoformat(timespec="minutes")
        try:
            value = src["read"](fetch.get(src, today))
        except Exception as e:
            s["error"] = _plain_error(e)
            s["fails"] += 1
            continue
        s["error"], s["fails"] = None, 0
        if src.get("list"):
            value = value or []
            first = not s["seen"]            # the first run only learns what is there
            # once each: the exchange's list can carry one circular twice (R52-009: "5 changes", 3 circulars)
            # by id and by day and subject: copies of one circular can carry ids made from different date fields, and
            # the alert listed one circular four times under "5 rate or rule changes" (R59-002)
            seen_now: set = set()
            key = lambda c: (str(c.get("date")), " ".join(str(c.get("subject")).lower().split()))
            # and by its file: one circular's zip listed under two subjects (R69-005: "5 changes", CMTR76963.zip twice)
            new = [c for c in value if c["id"] not in set(s["seen"])
                   and not (c["id"] in seen_now or key(c) in seen_now or (c.get("url") and c["url"] in seen_now)
                            or seen_now.update(x for x in (c["id"], key(c), c.get("url")) if x))]
            if new and not first:
                s["pending"] = _once({"at": now.isoformat(timespec="minutes"), "why": "new circular",
                                      "items": (((s["pending"] or {}).get("items") or []) + new)[-20:]})
                # the address after a dash, not in brackets: the email turns it into a link, which left a stray "(" (R52-009)
                lines += [f"- {src['list']} {c['date']}: {_whole(c['subject'])}" + (f" — {c['url']}" if c["url"] else "") for c in new[:10]]
            s["seen"] = (s["seen"] + [c["id"] for c in new])[-MAX_SEEN:] or ["-"]
            # each circular once: the exchange's list repeats some, and "5 matching" sat over a list of 2 (R57-014)
            n = len({(c.get("date"), " ".join(str(c.get("subject")).lower().split())) for c in value})
            s["value"], s["shown"] = n, (f"{n} matching circular{'' if n == 1 else 's'} in the last {CIRCULAR_DAYS} days" if src["how"] == "nse_circulars"
                                         else f"{n} matching on the page now")
            continue
        expected = src["expected"](today) if src["expected"] else None
        fp = hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]
        was = s["value"]
        changed = was is not None and _moved(was, value)
        show = src.get("show") or _show
        if src["id"] == "small_savings" and owner_rates.same_rates(value) and _usable(src["id"], value):
            owner_rates.use(src["id"], value, by=owner_rates.AUTO)       # the next quarter, no rate changed: only its dates move on
            expected, s["pending"] = src["expected"](today), None
        if src.get("differs"):                 # a table with a period of its own: the source rereads it each day, so only a difference counts
            changed, differs = False, src["differs"](value, expected)
        else:
            differs = expected is not None and not _same(value, expected)
        if (changed or differs) and fp != s["alerted"]:
            why = "differs from what StratLab uses" if differs else "changed at the source"
            # a table names only what moved: "now NIFTY 65, BANKNIFTY 30, … was NIFTY 65, BANKNIFTY 30, …" read as no change (R85-003)
            keys = _diff_keys(was, value) if changed and not differs else None
            can = _usable(src["id"], value) if differs else None
            s["pending"] = {"at": now.isoformat(timespec="minutes"), "why": why, "was": show(_only(was, keys)) if was is not None else None,
                            "now": show(_only(value, keys)), "uses": show(expected) if expected is not None else None, "use": can}
            s["alerted"] = fp
            lines.append(f"- {src['name']}: {why}. Source now says {show(_only(value, keys))}"
                         + (f"; StratLab uses {show(expected)} ({src['where']})" if expected is not None else
                            f"; it said {show(_only(was, keys))} before" if was is not None else "")
                         + (". To take it up, press Use this in Admin → Checks → Rates and rules" if can else "") + f". {src['url']}")
        elif expected is not None and not differs and s["pending"] and s["pending"].get("why") == "differs from what StratLab uses":
            s["pending"] = None        # the code was updated to match
        s["value"], s["shown"] = value, show(value)
        s["expected"] = show(expected) if expected is not None else None
    st["last_run"] = now.isoformat(timespec="minutes")
    _save(st)
    return lines


def _whole(subject) -> str:
    """A circular's subject without a bracket the exchange's list cut off ("… Corporate Bonds (" read as a broken line,
    R69-005)."""
    t = " ".join(str(subject or "").split())
    while t.count("(") > t.count(")") and "(" in t:
        t = t[:t.rfind("(")].rstrip(" -–:,")
    return t


def alert_text(lines: list[str]) -> tuple[str, str]:
    n = len(lines)
    return (f"StratLab: {n} rate or rule change{'s' if n > 1 else ''} at the source",
            "Today's rules watch found:\n" + "\n".join(lines) + "\n\nNothing in StratLab changes by itself. Check the source, "
            "then in Admin → Checks → Rates and rules press Use this where it is offered; any other change is made in the code (with a test). "
            "Mark it seen when it needs nothing.")


class Job:
    """Once a day at RUN_AT (India time); the day is marked before it runs, so it runs and alerts once."""

    def __init__(self, feed=None, tell=None, fetcher: Fetcher | None = None, news=None):
        self.fetcher = fetcher or Fetcher(feed, news=news)
        self.tell = tell or alerts.tell_admins
        self.status = {"last_run": None, "alerted": 0, "last_error": None}

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="rules-watch").start()

    def _loop(self):
        while True:
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("rules-watch", lambda: self.tick(datetime.now(timezone.utc)), self.status, "rules watch")
            time.sleep(600)

    def tick(self, now: datetime) -> int:
        local = now.astimezone(IST)
        day = local.date().isoformat()
        if local.strftime("%H:%M") < RUN_AT or db.get_setting(DAY_KEY) == day:
            return 0
        db.set_setting(DAY_KEY, day)
        return self.run_now(now)

    def run_now(self, now: datetime | None = None) -> int:
        now = now or datetime.now(timezone.utc)
        owner_rates.apply_stored(now.astimezone(IST).date())
        lines = run(self.fetcher, now.astimezone(IST).date(), now)
        if lines:
            self.tell(*alert_text(lines))
        self.status.update(last_run=now.isoformat(), alerted=len(lines), last_error=None)
        return len(lines)
