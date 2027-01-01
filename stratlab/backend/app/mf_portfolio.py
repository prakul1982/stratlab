"""The stocks inside mutual funds (feat207mf): each fund's monthly portfolio as its fund house publishes it, what changed
since the month before, and, on a company's page, which funds added to it or cut it.

Every fund house must publish each scheme's portfolio within ten days of a month's end, in the SEBI format (instrument,
ISIN, industry or rating, quantity, market value in ₹ lakh, % to net assets), on its own site: there is no one public file
for the industry, and each house lays its files out its own way. StratLab reads the houses in SOURCES, whose files are
plain .xlsx at addresses their portfolio page (or the list that page loads: "listing") links to, and says on every page which
houses those are. Adding a house is an entry in SOURCES (its page, the pattern of its monthly file's link and, for a zip, which
file inside it). A house is added only when its robots.txt leaves the files open to readers like this one: SBI's, Nippon's and
Kotak's don't (looked at 23 Dec 2026), and HDFC's and ICICI Prudential's sites refuse or show no plain file.

Reading a workbook is by rules, the same for every house: in each sheet, the scheme's name (the first line naming a fund),
the date it is "as on", and the line of column names with ISIN, quantity and % to net assets; every line under it whose ISIN
is a listed Indian company's equity share (INE, then the issuer, then 01) with a positive quantity is a holding. A sheet is
used only when it reads cleanly: its date is the month's end being read, and each holding's market value over its % gives
the same net assets (within NA_TOLERANCE) for every holding of 0.5% or more, so a column read in the wrong place or a
scaled % can't slip through. A sheet that fails is listed, with why, in Admin -> Data -> Jobs, and its fund shows no
holdings rather than wrong ones. The % column is a fraction at some houses (0.0859) and a percentage at others (8.59): the
workbook's "Grand Total" line says which (1 or 100), else its largest holding does.

A month's change is by quantity, not %, since a % moves with the price: a fund that held the same shares is "same" however
the price moved. A company is its issuer (the ISIN's first seven characters), so the new ISIN a split gives the same company
is the same holding; and when every fund holding a company shows the same ratio of quantities (a bonus or a split), the
change is measured on the restated quantity.

Reads happen when a page asks and the copy is older than MAX_AGE, in a background thread, one house after another with a
pause between requests: the portfolio page each time, a workbook only for a month not yet stored. MONTHS months are kept.
Facts as filed; no buy or sell words: a fund "added" or "cut" shares, it didn't "buy into" or "dump" a stock."""
from __future__ import annotations

import io
import json
import re
import statistics
import threading
import time
import zipfile
from datetime import date, timedelta
from urllib.parse import quote, unquote
from xml.parsers import expat

import httpx

from . import db
from . import holdings_file as xl
from . import mf_book
from . import mf_schemes as schemes

UA = schemes.UA
KEY = "mfport:"                    # mfport:<source> = {"months": {"YYYY-MM-DD": {"read", "url", "schemes": {fund key: {...}}, "skipped": [...]}}, "names": {isin: [name, industry]}}
BOOK_KEY = "mfbook:"               # mfbook:<source>:<fund key> = {month: everything else the file gives about the fund (mf_book.py)}, read when its page is opened
BOOK_TRIES = 3                     # a stored month without it is read again at most this many times
FILES_KEY = "mfport:files:"          # mfport:files:<source> = {month: [the address of each file the house lists for it]}, every month-end its page lists
FILES_MONTHS = 36                  # month-ends of file addresses kept a house
STATUS_KEY = "mfport:status"       # {source: {"try", "ok", "error", "listing"}}
MAX_AGE = 12 * 3600                # the portfolio page is looked at again after this long
RETRY = 3600
REFUSED_WAIT = 7 * 86400           # a house whose site turns programs away (401 or 403) is asked again a week later, not every 12 hours
PAUSE = 2.0
TIMEOUT = 90.0
MAX_FILE = 40 * 1024 * 1024        # a month's workbook or zip
MAX_FILES = 90                     # files of one month: Mirae Asset and Invesco publish one a scheme
MONTHS = 3                         # month-ends kept per house (the latest, the one before for the change, one spare)
NEW_MONTHS = 2                     # month-ends looked for on each read
MAX_SHEET_ROWS = 4000
MAX_SHEETS = 160
NA_TOLERANCE = 0.03                # value/% may differ this much between holdings (the % is rounded to 2 places)
MAX_SUM = 110.0                    # shares can add up to a little over 100% (see clean)
NA_MIN_PCT = 0.5                   # ...for holdings of at least this % (a smaller % rounds too coarsely to check)
BACKGROUND = True
EQUITY_ISIN = re.compile(r"^INE[A-Z0-9]{4}01[A-Z0-9]{2}[0-9]$")
FUND_WORD = re.compile(r"\b(fund|etf|fof)\b", re.I)
HOUSE_NAME = re.compile(r"(?:name of the )?[a-z ]*\bmutual fund\.?(?: name)?", re.I)     # "INVESCO MUTUAL FUND" heads each sheet: the house, not a scheme
CUT = "\x00cut"                      # the last line of a sheet read only in part
MONTH_NAMES = {m.lower(): i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _month(word: str) -> int | None:
    return MONTH_NAMES.get((word or "").lower()[:3])


def _month_end(y: int, m: int) -> date:
    return (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))


# ---------- where each house's files are ----------
def _links_dsp(html: str, page: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"""(https://www\.dspim\.com/media/pages/mandatory-disclosures/portfolio-disclosures/[^"'\s<>]*?"""
                         r"""dsp-monthend-portfolio-as-on-(\d{1,2})-([a-z]+)-(\d{4})\.zip)""", html, re.I):
        mo = _month(m.group(3))
        if mo:
            out.setdefault(_month_end(int(m.group(4)), mo).isoformat(), []).append(m.group(1))
    return out


def _links_tata(html: str, page: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"""(https://www\.tatamutualfund\.com/system/files/\d{4}-\d{2}/Monthly%20Portfolio%20as%20on%20"""
                         r"""(\d{1,2})(?:st|nd|rd|th)?%20([A-Za-z]+)%20(\d{4})[^"'\s<>]*?\.xlsx)""", html, re.I):
        mo = _month(m.group(3))
        if mo:
            out.setdefault(_month_end(int(m.group(4)), mo).isoformat(), []).append(m.group(1))
    return out


def _links_ppfas(html: str, page: str) -> dict[str, list[str]]:
    """One workbook per scheme, all for the same month-end ("PPFCF_PPFAS_Monthly_Portfolio_Report_November_30_2026.xlsx")."""
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"""(/downloads/portfolio-disclosure/\d{4}/[A-Z]+_PPFAS_Monthly_Portfolio_Report_([A-Za-z]+)_(\d{1,2})_(\d{4})\.xlsx)""",
                         html):
        mo = _month(m.group(2))
        if mo:
            url = "https://amc.ppfas.com" + m.group(1)
            lst = out.setdefault(_month_end(int(m.group(4)), mo).isoformat(), [])
            if url not in lst:
                lst.append(url)
    return out


# a scheme that holds no company's shares: its file is not asked for (Mirae Asset lists every scheme's)
NO_SHARES = re.compile(r"\b(liquid|overnight|bond|gilt|g-?sec|sdl|money market|duration|debt|credit|floater|crisil|target maturity|gold|silver|fofs?|fund of funds?)\b",
                       re.I)


def _links_motilal(text: str, page: str) -> dict[str, list[str]]:
    """The house's list of files: its month's end workbook of every scheme ("Scheme Portfolio Details November 2026.xlsx"), not
    the fortnightly debt reports beside it. The newest of two for one month is listed first."""
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"""(/content/dam/motilal-mf/[^"<>]*?/(?:copy of )?scheme portfolio details? ([a-z]+) (\d{4})[^"/<>]*?\.xlsx)""", text, re.I):
        mo = _month(m.group(2))
        if mo:
            lst = out.setdefault(_month_end(int(m.group(3)), mo).isoformat(), [])
            if not lst:
                lst.append("https://www.motilaloswalmf.com" + quote(m.group(1)))
    return out


def _links_mirae(text: str, page: str) -> dict[str, list[str]]:
    """One workbook a scheme, named by its title ("Portfolio Details as on 30th November 2026 for Mirae Asset ...")."""
    out: dict[str, list[str]] = {}
    for part in text.split(LISTING_BREAK):
        try:
            rows = json.loads(part).get("Data") or []
        except (ValueError, AttributeError):
            continue
        for r in rows:
            t, u = str(r.get("Title") or ""), str(r.get("URL") or "")
            m = re.search(r"as on (\d{1,2})(?:st|nd|rd|th)? ([a-z]+),? (\d{4}) for (.+)", t, re.I)
            mo = _month(m.group(2)) if m else None
            if mo and u.startswith("/docs/") and u.lower().endswith(".xlsx") and not NO_SHARES.search(m.group(4)):
                lst = out.setdefault(_month_end(int(m.group(3)), mo).isoformat(), [])
                if "https://www.miraeassetmf.co.in" + u not in lst:
                    lst.append("https://www.miraeassetmf.co.in" + u)
    return out


def _links_invesco(text: str, page: str) -> dict[str, list[str]]:
    """One workbook a scheme and a month, in the list the house's page loads: {"NovUrl": ..., "NovName": "11/26"}."""
    out: dict[str, list[str]] = {}
    for part in text.split(LISTING_BREAK):
        try:
            rows = json.loads(part)
        except ValueError:
            continue
        for r in rows if isinstance(rows, list) else []:
            for k, u in r.items():
                m = re.fullmatch(r"(\d{1,2})/(\d{2})", str(r.get(k[:-3] + "Name") or "")) if k.endswith("Url") else None
                u = str(u or "")
                u = "https://www.invescomutualfund.com" + u if u.startswith("/docs/") else u
                if m and u.startswith("https://www.invescomutualfund.com/") and 1 <= int(m.group(1)) <= 12:
                    out.setdefault(_month_end(2000 + int(m.group(2)), int(m.group(1))).isoformat(), []).append(u)
    return out


def _list_invesco() -> list[tuple[str, dict | None]]:
    """This year's lists; in January, last year's too (December's files)."""
    t = date.today()
    years = [t.year] + ([t.year - 1] if t.month <= 2 else [])
    return [(f"https://www.invescomutualfund.com/api/CompleteMonthlyHoldings?year={y}&classification={c}", None)
            for y in years for c in ("equity", "hybrid")]


LISTING_BREAK = "\n\x00\n"            # between the parts of a listing of more than one request
SOURCES = {
    "dsp": {"name": "DSP", "amc": "DSP Mutual Fund", "page": "https://www.dspim.com/mandatory-disclosures/portfolio-disclosures",
            "links": _links_dsp, "member": re.compile(r"equity.*\.xlsx$", re.I)},
    "tata": {"name": "Tata", "amc": "Tata Mutual Fund", "page": "https://www.tatamutualfund.com/schemes-related/portfolio", "links": _links_tata},
    "ppfas": {"name": "PPFAS", "amc": "PPFAS Mutual Fund", "page": "https://amc.ppfas.com/downloads/portfolio-disclosure/", "links": _links_ppfas},
    "motilal": {"name": "Motilal Oswal", "amc": "Motilal Oswal Mutual Fund", "page": "https://www.motilaloswalmf.com/downloads/scheme-portfolio-details",
                "listing": lambda: [("https://www.motilaloswalmf.com/content/aem-cloud-dept-backend-motilal-oswal/api/search-documents.json"
                                     "?year=&category=month%20end%20portfolio&month=&type=mf", None)], "links": _links_motilal},
    "mirae": {"name": "Mirae Asset", "amc": "Mirae Asset Mutual Fund", "page": "https://www.miraeassetmf.co.in/downloads/portfolio",
              "listing": lambda: [("https://www.miraeassetmf.co.in/AjaxService/GetDownloadsData",
                                   {"request": {"modulename": "portfolio_tab1", "pgno": 1, "pgsize": 200}})], "links": _links_mirae},
    "invesco": {"name": "Invesco", "amc": "Invesco Mutual Fund", "page": "https://www.invescomutualfund.com/literature-forms/monthly-holdings",
                "listing": _list_invesco, "links": _links_invesco},
}


def fetch(url: str, payload: dict | None = None) -> bytes:
    """One page, list or file (with a payload, a list asked for by POST). Tests replace this."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": UA}) as c:
        with c.stream("POST" if payload is not None else "GET", url, **({"json": payload} if payload is not None else {})) as r:
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > MAX_FILE:
                    raise ValueError("file too large")
            return bytes(buf)


# ---------- reading a workbook ----------
def _sheet_paths(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    names, rels = [], {}

    def sheet(tag, attrs):
        if tag == "sheet" and len(names) < MAX_SHEETS:
            names.append((attrs.get("name") or "", attrs.get("id")))

    def rel(tag, attrs):
        if tag == "Relationship" and len(rels) < 1000:
            rels[attrs.get("Id")] = attrs.get("Target", "")
    xl._stream(zf, "xl/workbook.xml", start=sheet)
    xl._stream(zf, "xl/_rels/workbook.xml.rels", start=rel)
    have = set(zf.namelist())
    out = []
    for name, rid in names:
        t = rels.get(rid) or ""
        path = t.lstrip("/") if t.startswith("/") else "xl/" + t
        if t and path in have:
            out.append((name[:80], path))
    return out


def _sheet_rows(zf: zipfile.ZipFile, path: str, shared: list[str]) -> list[list[str]]:
    """A sheet's rows as cell texts by column (the workbook's shared strings looked up), at most MAX_SHEET_ROWS."""
    rows: list[list[str]] = []
    st: dict = {"cells": None, "n": 0, "cell": None, "in": None}
    # a sheet can carry a million formatted empty lines under the portfolio (DSP's Arbitrage Fund: 75 MB): reading stops at
    # MAX_SHEET_ROWS lines, and a sheet whose line there still has text is marked cut, so it is never used in part

    def start(tag, attrs):
        if tag == "row":
            st.update(cells={}, n=0)
        elif tag == "c" and st["cells"] is not None:
            ref = attrs.get("r")
            st["cell"] = {"col": xl._col(ref) if ref else st["n"], "kind": attrs.get("t"), "v": [], "t": []}
            st["n"] += 1
        elif tag in ("v", "t") and st["cell"] is not None:
            st["in"] = tag

    def end(tag):
        c = st["cell"]
        if tag in ("v", "t"):
            st["in"] = None
        elif tag == "c" and c is not None:
            st["cell"] = None
            if c["col"] >= xl.MAX_COLS:
                return
            value = "".join(c["t"]) if c["kind"] == "inlineStr" else "".join(c["v"])
            if c["kind"] == "s":
                try:
                    value = shared[int(value)]
                except (ValueError, IndexError):
                    value = ""
            st["cells"][c["col"]] = value
        elif tag == "row" and st["cells"] is not None:
            cells, st["cells"] = st["cells"], None
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
            if len(rows) >= MAX_SHEET_ROWS:
                if any(str(v).strip() for v in cells.values()):
                    rows.append([CUT])
                raise xl._Stop

    def text(data):
        if st["in"] and st["cell"] is not None:
            st["cell"][st["in"]].append(data)
    xl._stream(zf, path, start, end, text, nodes=MAX_SHEET_ROWS * xl.NODES_A_ROW)
    return rows


def workbook_sheets(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """(sheet name, rows) of every sheet of an .xlsx file."""
    zf = zipfile.ZipFile(io.BytesIO(data))
    shared = xl._shared(zf, MAX_SHEET_ROWS * 4)
    out = []
    for name, path in _sheet_paths(zf):
        try:
            out.append((name, _sheet_rows(zf, path, shared)))
        except xl.FileError:                   # a sheet past the size caps: listed as not read, the others still are
            out.append((name, [["(sheet too large to read)"]]))
    return out


def _float(s) -> float | None:
    t = str(s or "").strip().replace(",", "")
    t = re.sub(r"^\$|%$", "", t)
    try:
        v = float(t)
    except ValueError:
        return None
    return v if v == v and abs(v) < 1e15 else None


_DATE_TEXT = [
    (re.compile(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"), ("mon", "d", "y")),
    (re.compile(r"(\d{1,2})(?:st|nd|rd|th)?[\s\-/.]+([A-Za-z]{3,9})[\s\-/.,]+(\d{2,4})"), ("d", "mon", "y")),
    (re.compile(r"(\d{1,2})[\-/.](\d{1,2})[\-/.](\d{2,4})"), ("d", "m", "y")),
]


def date_in(text: str) -> str | None:
    """The date a line says a portfolio is as on: "as on November 30, 2026", "as on 30-11-26", "as on 30 Nov 2026"."""
    m = re.search(r"\bas\s+(?:on|at|of)\b[:\s]*(.+)$", text or "", re.I)
    if not m:
        return None
    rest = m.group(1)
    for rx, order in _DATE_TEXT:
        g = rx.search(rest)
        if not g:
            continue
        v = dict(zip(order, g.groups()))
        mo = _month(v["mon"]) if "mon" in v else int(v["m"])
        y = int(v["y"]) + (2000 if len(v["y"]) == 2 else 0)
        try:
            return date(y, mo, int(v["d"])).isoformat() if mo else None
        except ValueError:
            continue
    return None


def _excel_day(v) -> str | None:
    x = _float(v)
    if x is None or not 40000 < x < 60000:
        return None
    return (date(1899, 12, 30) + timedelta(days=int(x))).isoformat()


def _title(rows: list[list[str]]) -> str:
    """The scheme's name: the first line near the top that names a fund (a description in brackets dropped)."""
    for r in rows[:15]:
        for c in r:
            t = " ".join(str(c or "").split())
            if len(t) < 6 or not FUND_WORD.search(t) or HOUSE_NAME.fullmatch(t) or re.search(r"portfolio (statement|as on|as at)|as on|suitable|riskometer|investors should|investment manager|asset management",
                                                                  t, re.I):
                continue
            t = re.sub(r"\s*\((?:an?\s+open|an?\s+close|an?\s+interval).*$", "", t, flags=re.I).strip()
            t = re.sub(r"^(?:name of the )?scheme(?: name)?\s*[:\-]\s*", "", t, flags=re.I)
            return t[:160]
    return ""


def _as_of(rows: list[list[str]]) -> str | None:
    for r in rows[:20]:
        line = " ".join(str(c or "") for c in r)
        d = date_in(line)
        if d:
            return d
        if re.search(r"\bas\s+(?:on|at|of)\b", line, re.I):
            for c in r:
                d = _excel_day(c)
                if d:
                    return d
    return None


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    """The line of column names and where each column is: name, isin, industry, qty, value, pct (and the value's unit)."""
    for i, r in enumerate(rows[:40]):
        low = [re.sub(r"\s+", " ", str(c or "").lower()) for c in r]
        if not any("isin" in c for c in low):
            continue
        col: dict[str, int] = {}
        for j, c in enumerate(low):
            if "isin" in c and "isin" not in col:
                col["isin"] = j
            elif ("quantity" in c or c.strip() in ("qty", "qty.")) and "qty" not in col:
                col["qty"] = j
            elif "%" in c and ("net asset" in c or "nav" in c or "aum" in c) and "pct" not in col:
                col["pct"] = j
            elif re.search(r"market|\bmkt\b|fair value|value|\bval\b", c) and "%" not in c and "value" not in col:
                col["value"] = j
                col["unit"] = 100 if "crore" in c or " cr" in c else 1 if ("lakh" in c or "lac" in c) else 0
            elif ("industry" in c or "rating" in c or "sector" in c) and "industry" not in col:
                col["industry"] = j
            elif ("name" in c or "instrument" in c or "issuer" in c or "security" in c) and "name" not in col:
                col["name"] = j
        if {"isin", "qty", "pct"} <= col.keys():
            return i, col
    return None


def read_sheet(rows: list[list[str]]) -> dict:
    """One sheet as {"title", "as_of", "rows": {isin: [qty, pct as written, value ₹ lakh or None]}, "names": {isin: [name,
    industry]}, "total"} or {"why": ...} when it isn't a portfolio or can't be read cleanly."""
    title = _title(rows)
    if rows and rows[-1] == [CUT]:
        return {"title": title, "why": f"more than {MAX_SHEET_ROWS} lines"}
    head = _header(rows)
    if not head:
        return {"title": title, "why": "no line of column names with ISIN, quantity and % to net assets"}
    hi, col = head
    as_of = _as_of(rows[:hi + 1])
    get = lambda r, k: r[col[k]] if k in col and col[k] < len(r) else ""     # noqa: E731
    holds: dict[str, list] = {}
    names: dict[str, list] = {}
    total = None
    for r in rows[hi + 1:]:
        first = " ".join(str(c or "") for c in r[:max(col.values()) + 1]).lower()
        if total is None and re.search(r"grand total|net assets", first):
            total = _float(get(r, "pct"))
        isin = str(get(r, "isin")).strip().upper()
        if not EQUITY_ISIN.match(isin):
            continue
        qty, pct = _float(get(r, "qty")), _float(get(r, "pct"))
        if qty is None or qty <= 0:
            continue                                   # a derivative's short leg or a blank line: not a holding
        if pct is None and re.fullmatch(r"\s*[*$#^~@]+\s*", str(get(r, "pct"))):
            pct = 0.0                                  # a footnote mark in place of a %: less than 0.01%, or a share valued at nil
        if pct is None or pct < 0:
            return {"title": title, "why": f"a holding ({isin}) has no readable % to net assets"}
        value = _float(get(r, "value"))
        value = value * col["unit"] if value is not None and col.get("unit") else None
        h = holds.setdefault(isin, [0.0, 0.0, 0.0 if value is not None else None])
        h[0] += qty
        h[1] += pct
        if h[2] is not None and value is not None:
            h[2] += value
        names.setdefault(isin, [" ".join(str(get(r, "name")).split())[:120], " ".join(str(get(r, "industry")).split())[:80]])
    return {"title": title, "as_of": as_of, "rows": holds, "names": names, "total": total}


def scale_of(sheets: list[dict]) -> float | None:
    """100 when the workbook's % column is a fraction (0.0859), 1 when it is already a percentage: a Grand Total line of
    about 1 or 100 says so; else the largest holding (above 1 means percentages). None when there is nothing to tell by."""
    for s in sheets:
        t = s.get("total")
        if t is not None and 0.98 <= t <= 1.02:
            return 100.0
        if t is not None and 98 <= t <= 102:
            return 1.0
    top = max((h[1] for s in sheets for h in (s.get("rows") or {}).values()), default=None)
    return None if top is None else 1.0 if top > 1.0 else 100.0


def clean(s: dict, scale: float, month_end: str) -> str | None:
    """Why a read sheet can't be used, or None: its date must be the month's end; every holding of NA_MIN_PCT or more must
    give the same net assets (value over %) within NA_TOLERANCE; the holdings can't add up to more than MAX_SUM % (a little
    over 100 is real: shares bought but not yet paid for sit against negative net receivables, DSP's Nifty 500 Index Fund
    held 102.28% in shares at 30 Nov 2026 with -2.42% receivables)."""
    if not s.get("as_of"):
        return "no 'as on' date"
    if s["as_of"][:7] != month_end[:7]:
        return f"dated {s['as_of']}, not the month read"
    rows = s["rows"]
    if sum(h[1] for h in rows.values()) * scale > MAX_SUM:
        return f"holdings add up to more than {MAX_SUM:g}%"
    implied = [h[2] / (h[1] * scale / 100) for h in rows.values() if h[2] and h[1] * scale >= NA_MIN_PCT]
    if implied:
        mid = statistics.median(implied)
        if any(abs(x / mid - 1) > NA_TOLERANCE for x in implied):
            return "market values and % to net assets don't agree"
    return None


def read_workbook(data: bytes, month_end: str, member: re.Pattern | None = None) -> dict:
    """A month's file (an .xlsx, or a .zip holding one) as {"schemes": [{"title", "as_of", "rows": {isin: [qty, pct %, value]},
    "names"}], "skipped": [[sheet or title, why]], "books": [[title, everything the sheet gives (mf_book.finish)]]}. In a zip the other
    workbooks (a house's debt funds) give books only."""
    if data[:2] != b"PK":
        raise ValueError("not an .xlsx or .zip file")
    zf = zipfile.ZipFile(io.BytesIO(data))
    if "xl/workbook.xml" not in zf.namelist():
        inner = [i for i in zf.infolist() if i.filename.lower().endswith(".xlsx") and (member is None or member.search(i.filename))]
        if not inner:
            raise ValueError("no workbook in the zip")
        if sum(i.file_size for i in inner) > MAX_FILE:
            raise ValueError("zip too large unpacked")
        out = {"schemes": [], "skipped": [], "books": []}
        for i in inner:
            got = read_workbook(zf.read(i), month_end)
            out["schemes"] += got["schemes"]
            out["skipped"] += got["skipped"]
            out["books"] += got["books"]
        for i in zf.infolist():
            if i in inner or not i.filename.lower().endswith(".xlsx") or i.file_size > MAX_FILE:
                continue
            try:
                out["books"] += read_workbook(zf.read(i), month_end)["books"]
            except (Exception, expat.ExpatError) as e:
                print("fund portfolio workbook unreadable:", i.filename[:80], type(e).__name__)
        return out
    read = []
    skipped = []
    raw: dict[str, list] = {}
    for name, rows in workbook_sheets(data):
        s = read_sheet(rows)
        s["sheet"] = name
        if s.get("why"):
            if s.get("title"):                  # a scheme's sheet that couldn't be read; an index or notes sheet isn't listed
                skipped.append([s["title"] or name, s["why"]])
            continue
        read.append(s)
        raw[name] = rows
    scale = scale_of(read)
    out = []
    names_read = {schemes.fund_key(s["title"]) for s in read if s["rows"]}
    # an index or notes sheet that lists the schemes by name isn't a scheme that failed: only names not read elsewhere stay
    skipped = [x for x in skipped if schemes.fund_key(x[0]) not in names_read]
    for s in read:
        if not s["rows"]:
            continue                            # a debt or cash fund: no listed shares
        why = clean(s, scale or 1.0, month_end) if scale else "no way to tell whether % is a fraction"
        if why:
            skipped.append([s["title"] or s["sheet"], why])
            continue
        rows = {i: [h[0], round(h[1] * scale, 4), round(h[2], 2) if h[2] is not None else None] for i, h in s["rows"].items()}
        out.append({"title": s["title"] or s["sheet"], "sheet": s["sheet"], "as_of": s["as_of"], "rows": rows, "names": s["names"]})
    return {"schemes": out, "skipped": skipped, "books": _books(read, raw, scale, month_end)}


def _books(read: list[dict], raw: dict[str, list], scale: float | None, month_end: str) -> list[list]:
    """[[scheme's name, its book]] of a workbook's sheets for this month. A sheet the rules trip over gives none: the listed shares never
    wait on it."""
    out = []
    for s in read:
        if not scale or not s.get("title") or (s.get("as_of") or "")[:7] != month_end[:7]:
            continue
        rows = raw[s["sheet"]]
        try:
            b = mf_book.read_book(rows, _header(rows)[0], s["as_of"])
            if b.get("why") or not b["lines"]:
                continue
            out.append([s["title"], {"title": s["title"], "as_of": s["as_of"], **mf_book.finish(b, scale)}])
        except Exception as e:
            print("fund portfolio lines not read:", s["title"][:80], type(e).__name__)
    return out


# ---------- stored copies ----------
_lock = threading.Lock()
_mem: dict = {"data": {}, "files": {}, "status": None, "running": False, "tried": 0.0, "index": None, "ikey": None}


def forget():
    with _lock:
        _mem.update(data={}, files={}, status=None, running=False, tried=0.0, index=None, ikey=None)


def _load(src: str) -> dict:
    with _lock:
        if src in _mem["data"]:
            return _mem["data"][src]
    got = db.json_value(db.get_setting(KEY + src), {})
    if not isinstance(got.get("months"), dict):
        got = {"months": {}, "names": {}}
    with _lock:
        return _mem["data"].setdefault(src, got)


def _save(src: str):
    with _lock:
        raw = json.dumps(_mem["data"][src], separators=(",", ":"))
        _mem["index"] = None
    try:
        db.set_setting(KEY + src, raw)
    except Exception as e:
        print("fund portfolios not saved:", src, type(e).__name__)


def status() -> dict:
    if _mem["status"] is None:
        st = db.json_value(db.get_setting(STATUS_KEY), {})
        with _lock:
            _mem["status"] = st
    out = {}
    for src, cfg in SOURCES.items():
        d = _load(src)
        st = (_mem["status"] or {}).get(src) or {}
        months = sorted(d["months"])
        out[src] = {"name": cfg["name"], "page": cfg["page"], **st, "months": months,
                    "schemes": {m: len(d["months"][m].get("schemes") or {}) for m in months},
                    "skipped": {m: d["months"][m].get("skipped") or [] for m in months}}
    return {"sources": out, "running": _mem["running"]}


def _note(src: str, **kw):
    with _lock:
        st = dict(_mem["status"] or {})
        st[src] = {**(st.get(src) or {}), **kw}
        _mem["status"] = st
        raw = json.dumps(st, separators=(",", ":"))
    try:
        db.set_setting(STATUS_KEY, raw)
    except Exception as e:
        print("fund portfolio status not saved:", type(e).__name__)


def match_titles(src: str, titles: list[str]) -> dict[str, str | None]:
    """Each sheet's scheme name -> the fund's key, among the house's funds in the NAV file and the performance table; None
    when no fund of that house has the same name words."""
    amc = SOURCES[src]["amc"].lower()
    fs = schemes.funds()
    keys = {f["key"] for f in fs["by_id"].values() if (f["amc"] or "").lower() == amc}
    out = {}
    for t in titles:
        k = schemes.fund_key(t)
        out[t] = k if k in keys else None
    return out


def ingest(src: str, month_end: str, url: str, got: dict, files: int = 1) -> int:
    """Store one month of a house: the schemes matched to a fund, with the names of the companies; the rest listed. Returns
    how many funds were stored; with none (AMFI's lists not read yet, so no name could be matched) nothing is stored, and the
    month is read again on the next run rather than kept empty for good."""
    titles = [s["title"] for s in got["schemes"]]
    keys = match_titles(src, titles)
    if not any(keys.values()):
        return 0
    d = _load(src)
    with _lock:
        names = d.setdefault("names", {})
        month = {"read": time.time(), "url": url, "files": files, "schemes": {}, "skipped": list(got["skipped"])}
        for s in got["schemes"]:
            k = keys.get(s["title"])
            if not k:
                month["skipped"].append([s["title"], "no fund of this house by that name in AMFI's lists"])
                continue
            have = month["schemes"].get(k)
            if have:                            # the same fund twice (one file per scheme and a combined one): the first stays
                continue
            month["schemes"][k] = {"title": s["title"], "as_of": s["as_of"],
                                   "rows": [[i, *h] for i, h in sorted(s["rows"].items(), key=lambda x: -x[1][1])]}
            for i, nm in s["names"].items():
                names[i] = nm
        d["months"][month_end] = month
        for m in sorted(d["months"])[:-MONTHS]:
            d["months"].pop(m, None)
        held = {r[0] for m in d["months"].values() for s in m["schemes"].values() for r in s["rows"]}
        d["names"] = {i: v for i, v in names.items() if i in held}
    return len(month["schemes"])


def store_books(src: str, month_end: str, url: str, books: list[list], complete: bool = True) -> int:
    """Keep each matched fund's book for the month in a row of its own, MONTHS months of it, and mark the month as read. The listed shares'
    own rows are never touched here. `complete` is False when one of the month's files wouldn't open. Returns how many were stored."""
    keys = match_titles(src, [t for t, _ in books])
    mine: dict[str, dict] = {}
    for t, b in books:
        if keys.get(t):
            mine.setdefault(keys[t], b)
    ids = {k: f"{BOOK_KEY}{src}:{k}" for k in mine}
    have: dict[str, str] = {}
    every = list(ids.values())
    done = 0
    try:
        for i in range(0, len(every), 100):
            have.update(db.get_settings(every[i:i + 100]))
        for k, b in mine.items():
            old = db.json_value(have.pop(ids[k], None), {})
            old[month_end] = {"url": url, **b}          # its own file, where a house publishes one a scheme
            db.set_setting(ids[k], json.dumps({m: old[m] for m in sorted(old)[-MONTHS:]}, separators=(",", ":")))
            done += 1
    except Exception as e:
        print("fund books not saved:", src, type(e).__name__)
    month = _load(src)["months"].get(month_end)
    if month is not None:
        with _lock:
            whole = complete and bool(mine) and done == len(mine)
            month["book"] = mf_book.VERSION if whole else 0
            month["book_tries"] = 0 if whole else int(month.get("book_tries") or 0) + 1
    return done


def _needs_books(have: dict) -> bool:
    return have.get("book") != mf_book.VERSION and int(have.get("book_tries") or 0) < BOOK_TRIES


def listing_of(cfg: dict) -> str:
    """The text a house's file addresses are in: its page, or each list that page loads."""
    if not cfg.get("listing"):
        return fetch(cfg["page"]).decode("utf-8", "replace")
    parts = []
    for i, (url, payload) in enumerate(cfg["listing"]()):
        if i:
            time.sleep(PAUSE)
        parts.append((fetch(url) if payload is None else fetch(url, payload)).decode("utf-8", "replace"))
    return LISTING_BREAK.join(parts)


def keep_files(src: str, links: dict[str, list[str]]) -> None:
    """Keep the address of every monthly file the house's page lists, as the page just read gave them (no request of its own)."""
    new = {m: links[m][:MAX_FILES] for m in sorted(links)[-FILES_MONTHS:]}
    if new == files_of(src):
        return
    with _lock:
        _mem["files"][src] = new
    try:
        db.set_setting(FILES_KEY + src, json.dumps(new, separators=(",", ":")))
    except Exception as e:
        print("fund file list not saved:", src, type(e).__name__)


def files_of(src: str) -> dict[str, list[str]]:
    with _lock:
        if src in _mem["files"]:
            return _mem["files"][src]
    got = db.json_value(db.get_setting(FILES_KEY + src), {})
    with _lock:
        return _mem["files"].setdefault(src, got if isinstance(got, dict) else {})


_WHEN = re.compile(r"jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t|tember)?|oct(ober)?|nov(ember)?|dec(ember)?|st|nd|rd|th", re.I)


def file_words(url: str) -> str:
    """A file's name with its dates taken out ("PPFCF_PPFAS_..._November_30_2026.xlsx" -> "ppfcf ppfas monthly portfolio report"): the
    same for one scheme's file in every month."""
    words = re.split(r"[^a-z]+", unquote(url.rsplit("/", 1)[-1]).lower().removesuffix(".xlsx"))
    return " ".join(w for w in words if w and not _WHEN.fullmatch(w))


def fund_files(src: str, key: str, url: str | None) -> list[dict]:
    """Every month-end the house's page lists a file for, newest first: that month's file, and whether its holdings are stored here. A
    house with one file a scheme: the one named as this fund's own file (`url`) is, and none where no name or more than one fits."""
    held = {m for m, x in _load(src)["months"].items() if key in x["schemes"]}
    mine = file_words(url) if url else ""
    out = []
    for m, urls in sorted(files_of(src).items(), reverse=True):
        own = urls if len(urls) == 1 else [u for u in urls if u == url] or [u for u in urls if mine and file_words(u) == mine]
        out.append({"month": m, "url": own[0] if len(own) == 1 else None, "files": len(urls), "held": m in held})
    return out


def refresh_source(src: str, force: bool = False) -> int:
    """Look at a house's portfolio page and read the newest NEW_MONTHS month-ends not yet stored. Returns months read."""
    cfg = SOURCES[src]
    d = _load(src)
    now = time.time()
    off = float(((status().get("sources") or {}).get(src) or {}).get("refused") or 0)
    if off and not force and now - off < REFUSED_WAIT:
        _note(src, **{"try": now})
        return 0
    try:
        links = cfg["links"](listing_of(cfg), cfg["page"])
        if not links:
            raise ValueError("no monthly portfolio link found on the page")
    except Exception as e:
        print("fund portfolio page unavailable:", src, type(e).__name__)
        no = isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (401, 403)
        _note(src, **{"try": now, "refused": now if no else None,
                      "error": "Its site doesn't let programs read its files now. The months already read stay, and it is asked again in a week." if no
                               else f"{type(e).__name__}: {str(e)[:200]}"})
        return 0
    keep_files(src, links)
    newest = sorted(links)[-NEW_MONTHS:]
    read = 0
    errors = []
    for m in newest:
        have = d["months"].get(m)
        # a month is read once; again only when its page now lists more files than were read (a house publishing scheme by scheme)
        stored = bool(have) and not force and len(links[m][:MAX_FILES]) <= int(have.get("files") or 1)
        if stored and not _needs_books(have):
            continue
        merged = {"schemes": [], "skipped": [], "books": []}
        failed = False
        for url in links[m][:MAX_FILES]:
            time.sleep(PAUSE)
            try:
                got = read_workbook(fetch(url), m, cfg.get("member"))
            except (Exception, expat.ExpatError) as e:
                print("fund portfolio file unreadable:", src, m, type(e).__name__)
                failed = True
                errors.append(f"{m}: {type(e).__name__}: {str(e)[:120]}")
                merged["skipped"].append([url.rsplit("/", 1)[-1][:120], f"file not read ({type(e).__name__})"])
                continue
            merged["schemes"] += got["schemes"]
            merged["skipped"] += got["skipped"]
            merged["books"] += [[t, {**b, "url": url}] for t, b in got["books"]]
        if stored:                              # the month's listed shares stay exactly as they were read: only the rest is filled in
            store_books(src, m, links[m][0], merged["books"], not failed)
            _save(src)
            continue
        if not merged["schemes"]:
            continue
        if not ingest(src, m, links[m][0], merged, files=len(links[m][:MAX_FILES])):
            errors.append(f"{m}: no scheme matched a fund in AMFI's lists (not read yet?)")
            continue
        store_books(src, m, links[m][0], merged["books"], not failed)
        _save(src)
        read += 1
    _note(src, **{"try": now, "ok": time.time(), "error": "; ".join(errors) or None, "refused": None, "listing": newest})
    return read


def refresh(force: bool = False) -> dict:
    out = {}
    for src in SOURCES:
        out[src] = refresh_source(src, force)
    return out


def _run(force: bool):
    try:
        refresh(force)
    finally:
        with _lock:
            _mem["running"] = False


def _age() -> float:
    st = (_mem["status"] or {})
    tries = [float((st.get(s) or {}).get("try") or 0) for s in SOURCES]
    return time.time() - min(tries) if tries else 1e12


def start(force: bool = False) -> bool:
    """A read in the background when the houses' pages were last looked at more than MAX_AGE ago (with `force`, now)."""
    status()
    now = time.time()
    with _lock:
        if _mem["running"] or not force and (_age() < MAX_AGE or now - _mem["tried"] < RETRY):
            return False
        _mem["tried"], _mem["running"] = now, True
    if BACKGROUND:
        threading.Thread(target=_run, args=(force,), daemon=True, name="mf-portfolio").start()
    else:
        _run(force)
    return True


# ---------- reading what is stored ----------
def _issuer(isin: str) -> str:
    return isin[:7]


def _months_of(src: str, upto: str | None = None) -> tuple[str | None, str | None]:
    """A house's latest month and the one before; with `upto`, that month and the one before it."""
    ms = [m for m in sorted(_load(src)["months"]) if not upto or m <= upto]
    return (ms[-1] if ms else None), (ms[-2] if len(ms) > 1 else None)


def ratios(upto: str | None = None) -> dict[str, float]:
    """Issuer -> the ratio of quantities every fund holding it in both months shows (a bonus or a split), where at least three
    funds hold it and at least 80% of them show the same ratio, and that ratio isn't about 1."""
    seen: dict[str, list[float]] = {}
    for src in SOURCES:
        d = _load(src)
        cur, prev = _months_of(src, upto)
        if not cur or not prev:
            continue
        a, b = d["months"][cur]["schemes"], d["months"][prev]["schemes"]
        for k, s in a.items():
            if k not in b:
                continue
            now_q, was_q = {}, {}
            for r in s["rows"]:
                now_q[_issuer(r[0])] = now_q.get(_issuer(r[0]), 0) + r[1]
            for r in b[k]["rows"]:
                was_q[_issuer(r[0])] = was_q.get(_issuer(r[0]), 0) + r[1]
            for iss, q in now_q.items():
                if was_q.get(iss):
                    seen.setdefault(iss, []).append(q / was_q[iss])
    out = {}
    for iss, rs in seen.items():
        if len(rs) < 3:
            continue
        mid = statistics.median(rs)
        if 0.8 <= mid <= 1.25:
            continue
        if sum(1 for r in rs if abs(r / mid - 1) <= 0.01) >= 0.8 * len(rs):
            out[iss] = mid
    return out


def change_of(now_q: float | None, was_q: float | None, prev_known: bool, ratio: float = 1.0) -> str:
    if not prev_known:
        return "no_prev"
    if not was_q:
        return "new" if now_q else "none"
    if not now_q:
        return "exited"
    was = was_q * ratio
    if abs(now_q / was - 1) <= 0.0005:
        return "same"
    return "added" if now_q > was else "cut"


def fund_holdings(key: str, month: str | None = None) -> dict | None:
    """A fund's stored portfolio (by fund key): its house, month, holdings with the change since the month before and the
    names of the companies. None when no house read has it. `month` is an earlier stored month-end."""
    for src in SOURCES:
        d = _load(src)
        cur, prev = _months_of(src, month)
        if month and cur != month:
            continue
        if not cur or key not in d["months"][cur]["schemes"]:
            continue
        s = d["months"][cur]["schemes"][key]
        p = d["months"][prev]["schemes"].get(key) if prev else None
        r_of = ratios(month)
        was: dict[str, float] = {}
        was_pct: dict[str, float] = {}
        for r in (p or {}).get("rows") or []:
            was[_issuer(r[0])] = was.get(_issuer(r[0]), 0) + r[1]
            was_pct[_issuer(r[0])] = was_pct.get(_issuer(r[0]), 0) + r[2]
        rows, now_iss = [], set()
        for isin, qty, pct, value in s["rows"]:
            iss = _issuer(isin)
            now_iss.add(iss)
            nm = d["names"].get(isin) or ["", ""]
            ch = change_of(qty, was.get(iss), p is not None, r_of.get(iss, 1.0))
            rows.append({"isin": isin, "name": nm[0], "industry": nm[1], "qty": qty, "pct": pct, "value_lakh": value,
                         "change": ch, "prev_qty": was.get(iss), "prev_pct": round(was_pct[iss], 4) if iss in was_pct else None,
                         "qty_change": round(qty - was[iss] * r_of.get(iss, 1.0)) if iss in was else None,
                         "restated": iss in r_of})
        exited = []
        for r in (p or {}).get("rows") or []:
            if _issuer(r[0]) not in now_iss:
                nm = d["names"].get(r[0]) or ["", ""]
                exited.append({"isin": r[0], "name": nm[0], "industry": nm[1], "prev_qty": r[1], "prev_pct": r[2]})
        total = round(sum(r["pct"] for r in rows), 2)
        return {"source": src, "house": SOURCES[src]["name"], "month": cur, "as_of": s["as_of"], "prev_month": prev if p else None,
                "title": s["title"], "url": d["months"][cur].get("url"), "rows": rows, "exited": exited, "equity_pct": total,
                "counts": {k: sum(1 for r in rows if r["change"] == k) for k in ("new", "added", "cut", "same")} | {"exited": len(exited)}}
    return None


def fund_books(key: str) -> tuple[str | None, dict]:
    """(the house, {month: book}) of a fund: one stored row, read when its page is opened and kept nowhere."""
    for src in SOURCES:
        got = db.json_value(db.get_setting(f"{BOOK_KEY}{src}:{key}"), {}) if _load(src)["months"] else {}
        if isinstance(got, dict) and got:
            return src, {m: b for m, b in got.items() if isinstance(b, dict) and b.get("v") == mf_book.VERSION}
    return None, {}


def fund_book(key: str, month: str | None = None) -> dict | None:
    """Everything else the house's file gives about a fund at a month's end, as the page shows it, each line beside the month before
    (mf_book.view). None when the file hasn't been read for it yet."""
    src, books = fund_books(key)
    ms = sorted(books)
    cur = month or (ms[-1] if ms else None)
    if not src or cur not in books:
        return None
    before = [m for m in ms if m < cur]
    want = [m for m in sorted(_load(src)["months"]) if m < cur]
    prev = before[-1] if before and want and before[-1] == want[-1] else None
    return {"source": src, "house": SOURCES[src]["name"], "month": cur, "prev_month": prev, "months": ms,
            **mf_book.view(books[cur], books[prev] if prev else None)}


def months_with(key: str, book: dict | None) -> list[str]:
    """The stored month-ends a fund's page can show, newest first."""
    out = set((book or {}).get("months") or [])
    for src in SOURCES:
        out |= {m for m, x in _load(src)["months"].items() if key in x["schemes"]}
    return sorted(out, reverse=True)


def _index() -> dict[str, list]:
    """Issuer -> [(source, fund key, qty, pct, value, change, prev qty, prev pct)] over every house's latest month."""
    stamp = tuple((src, tuple(sorted(_load(src)["months"])), _load(src)["months"].get(_months_of(src)[0] or "", {}).get("read"))
                  for src in SOURCES)
    with _lock:
        if _mem["index"] is not None and _mem["ikey"] == stamp:
            return _mem["index"]
    r_of = ratios()
    idx: dict[str, list] = {}
    for src in SOURCES:
        d = _load(src)
        cur, prev = _months_of(src)
        if not cur:
            continue
        a = d["months"][cur]["schemes"]
        b = d["months"][prev]["schemes"] if prev else {}
        for k in set(a) | set(b):
            now_q, now_p, now_v, was_q, was_p = {}, {}, {}, {}, {}
            for r in (a.get(k) or {}).get("rows") or []:
                i = _issuer(r[0])
                now_q[i] = now_q.get(i, 0) + r[1]
                now_p[i] = now_p.get(i, 0) + r[2]
                if r[3] is not None:
                    now_v[i] = now_v.get(i, 0) + r[3]
            for r in (b.get(k) or {}).get("rows") or []:
                i = _issuer(r[0])
                was_q[i] = was_q.get(i, 0) + r[1]
                was_p[i] = was_p.get(i, 0) + r[2]
            if k not in a:
                continue                        # the fund's portfolio wasn't read this month: nothing said about it
            for i in set(now_q) | set(was_q):
                ch = change_of(now_q.get(i), was_q.get(i), k in b, r_of.get(i, 1.0))
                idx.setdefault(i, []).append((src, k, now_q.get(i), round(now_p.get(i, 0), 4) if i in now_p else None,
                                              round(now_v[i], 2) if i in now_v else None, ch, was_q.get(i),
                                              round(was_p[i], 4) if i in was_p else None))
    with _lock:
        _mem["index"], _mem["ikey"] = idx, stamp
    return idx


def coverage() -> dict:
    """Which houses are read, their latest month and how many funds."""
    out = []
    for src, cfg in SOURCES.items():
        cur, prev = _months_of(src)
        n = len(_load(src)["months"][cur]["schemes"]) if cur else 0
        out.append({"source": src, "name": cfg["name"], "month": cur, "prev_month": prev, "funds": n})
    return {"houses": out, "funds": sum(h["funds"] for h in out),
            "note": ("Monthly portfolios are read from " + ", ".join(h["name"] for h in out) +
                     " mutual funds only: each fund house publishes its own, in its own layout, and these are the ones StratLab "
                     "reads so far. Funds of other houses aren't in these counts.")}


def same_shares(key: str) -> dict | None:
    """How much of a fund's listed shares every other fund read also holds, at each one's latest month-end: of each company both hold, the smaller of
    the two shares of the fund, added up ("in_common", in points of the fund's assets), with how many companies that is. Largest first; a fund with
    no company in common is left out. None when the fund's own portfolio isn't read."""
    mine: dict[str, float] = {}
    where = None
    for src in SOURCES:
        cur, _ = _months_of(src)
        s = _load(src)["months"][cur]["schemes"].get(key) if cur else None
        if s:
            where = {"house": SOURCES[src]["name"], "month": cur}
            for r in s["rows"]:
                mine[_issuer(r[0])] = mine.get(_issuer(r[0]), 0) + r[2]
            break
    if where is None:
        return None
    fs = schemes.funds()
    got: dict[tuple[str, str], list] = {}
    held: dict[tuple[str, str], int] = {}
    for iss, funds in _index().items():
        for src, k, qty, pct, *_ in funds:
            if k == key or not qty:
                continue
            held[(src, k)] = held.get((src, k), 0) + 1
            if pct and mine.get(iss):
                x = got.setdefault((src, k), [0.0, 0])
                x[0] += min(pct, mine[iss])
                x[1] += 1
    rows = []
    for (src, k), (pct, n) in got.items():
        fid = fs["by_key"].get(k)
        f = fs["by_id"].get(fid) if fid else None
        rows.append({"fund": f["name"] if f else k, "id": fid, "house": SOURCES[src]["name"], "month": _months_of(src)[0], "category": (f or {}).get("category") or "",
                     "in_common": round(pct, 2), "companies": n, "its_companies": held[(src, k)]})
    rows.sort(key=lambda r: (-r["in_common"], r["fund"]))
    return {**where, "companies": len(mine), "equity_pct": round(sum(mine.values()), 2), "rows": rows, "read": len(held)}


# a fund that holds a share because its index does, or against a future: its shares move with the money in the fund, not with a view of
# the company, so a company's page counts it apart ("12 funds added shares" would mostly be index funds taking in deposits)
BY_RULE = re.compile(r"\b(index funds?|etfs?|exchange traded|arbitrage)\b", re.I)


def by_rule(name: str, category: str) -> bool:
    return bool(BY_RULE.search(name or "") or BY_RULE.search(category or ""))


def stock_view(isin: str) -> dict:
    """The funds read that held a company at their latest month-end, and those that held it the month before and no longer do:
    each with its quantity, its % of the fund, the change in shares and whether it added, cut, is new or exited. "counts" and
    "held" are of the funds a manager picks shares for; index and arbitrage funds (by_rule) are counted apart, and listed last."""
    fs = schemes.funds()
    by_key = fs["by_key"]
    ratio = ratios().get(_issuer(isin), 1.0)
    rows = []
    for src, k, q, p, v, ch, wq, wp in _index().get(_issuer(isin), []):
        if ch == "none":
            continue
        fid = by_key.get(k)
        f = fs["by_id"].get(fid) if fid else None
        cur, prev = _months_of(src)
        rows.append({"by_rule": by_rule(f["name"] if f else k, (f or {}).get("category") or ""), "fund": f["name"] if f else k, "id": fid, "house": SOURCES[src]["name"], "month": cur, "prev_month": prev,
                     "category": (f or {}).get("category") or "", "qty": q, "pct": p, "value_lakh": v, "change": ch,
                     "prev_qty": wq, "prev_pct": wp, "restated": ratio != 1.0,
                     "qty_change": round((q or 0) - wq * ratio) if wq is not None and ch != "no_prev" else None})
    order = {"new": 0, "added": 1, "cut": 2, "exited": 3, "same": 4, "no_prev": 5}
    rows.sort(key=lambda r: (r["by_rule"], -(r["pct"] or 0), r["fund"]))
    picked = [r for r in rows if not r["by_rule"]]
    counts = {k: sum(1 for r in picked if r["change"] == k) for k in order}
    return {"rows": rows, "counts": counts, "held": sum(1 for r in picked if r["qty"]),
            "by_rule_held": sum(1 for r in rows if r["by_rule"] and r["qty"]), "coverage": coverage()}


def disclosures(isins: list[str], symbol_of) -> dict[str, dict]:
    """For the Portfolio X-ray's look-through (xray.py): {a fund plan's ISIN: {"as_of", "holdings": [{key, name, pct}]}} for each
    of the user's funds whose portfolio is stored; a company's key is its NSE symbol (so it adds to the same stock held
    directly), else its ISIN. Funds of houses not read are left out, and the X-ray shows them as single lines."""
    out: dict[str, dict] = {}
    for isin in {i for i in isins if i}:
        f = schemes.find_by_isin(isin)
        h = fund_holdings(f["key"]) if f else None
        if not h:
            continue
        out[isin] = {"as_of": h["as_of"], "house": h["house"],
                     "holdings": [{"key": symbol_of(r["isin"]) or r["isin"], "name": r["name"], "pct": r["pct"]} for r in h["rows"]]}
    return out
