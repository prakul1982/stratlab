"""Mutual fund NAVs: the latest NAV of every scheme from the industry body's public daily file, and every scheme's NAV
on 31 Jan 2018 (for grandfathering long-term gains on equity-oriented funds). Both are public, free files.

The daily file is read at most every few hours and kept in memory, with the last good copy saved so a restart or an
outage still has prices. The 31 Jan 2018 NAVs never change, so they are saved once. Nothing here is per user."""
import json
import re
import threading
import time
from datetime import datetime, timezone

import httpx

from . import db, job_status, leader

DAILY_URL = "https://www.amfiindia.com/spages/NAVAll.txt"
# the NAV history report for one day, every scheme. DG-020: since October 2026 it answers "Object moved" to the site's
# nav-download page (seen 25 Oct 2026), so it is no longer read; a list saved from it before is still used
GF_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt=31-Jan-2018&todt=31-Jan-2018"
# ...and each scheme's 31 Jan 2018 NAV comes from the industry body's NAV history service, one scheme at a time (UTI Nifty
# 50 Index Fund Direct Growth, code 120716: 71.3422 on 31 Jan 2018), kept in the same saved list
HIST_URL = "https://www.amfiindia.com/api/nav-history"
GF_DAY = "2018-01-31"
GF_FROM = "2018-01-24"             # a scheme with no NAV that day (none was published) takes its last one before it
GF_LOOKUPS = 6                     # schemes looked up on one page; the rest on the next visit
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
DAILY_KEY = "mfnav:daily"          # the last good daily file, compact: {"at", "cats", "amcs", "rows"}
GF_KEY = "mfnav:2018-01-31"        # {"code": {amfi code: nav}, "isin": {isin: nav}}
MAX_AGE = 6 * 3600                 # the daily file is published each evening; re-read it after this long
RETRY = 1800                       # after a failed read, wait this long before trying again
TIMEOUT = 30.0
COLD_WAIT = 12.0                   # with no copy at all, how long a page waits for the first read (it carries on after)
MAX_BYTES = 20 * 1024 * 1024
MIN_SCHEMES = 50                   # fewer in a file means it came back cut short or as an error page

_lock = threading.Lock()
_restore_lock = threading.Lock()
_daily: dict = {"at": 0.0, "data": None, "tried": 0.0, "thread": None, "error": None}
_gf: dict = {"data": None, "tried": 0.0, "one": {}}       # one: code -> when its lookup last failed

CATEGORY_RX = re.compile(r"^\s*(Open Ended|Close Ended|Interval Fund)\s+Schemes?\s*\(\s*(.+?)\s*\)\s*$", re.I)


def fetch_text(url: str) -> str:
    """One public file, as text. Tests replace this."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (StratLab)"}) as c:
        r = c.get(url)
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise ValueError("file too large")
        return r.text


def forget():
    """Drop the copies in memory (between tests)."""
    with _lock:
        t = _daily.get("thread")
    if t is not None:
        t.join(5)                                   # a read still running would write into the next test's copy
    with _lock:
        _daily.update(at=0.0, data=None, tried=0.0, thread=None, error=None)
        _gf.update(data=None, tried=0.0, one={})


def _num(s: str) -> float | None:
    try:
        v = float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return v if v > 0 and v < 1e9 else None


def _isin(s: str) -> str:
    s = (s or "").strip().upper()
    return s if re.fullmatch(r"IN[A-Z0-9]{10}", s) else ""


def _day(s: str) -> str | None:
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except (ValueError, AttributeError):
            continue
    return None


def _columns(header: str) -> dict[str, int] | None:
    """Where each field sits, from the file's header line (the daily file and the history report order them
    differently)."""
    cols = [c.strip().lower() for c in header.split(";")]
    if not any("scheme code" in c for c in cols):
        return None
    out = {}
    for i, c in enumerate(cols):
        if "scheme code" in c:
            out["code"] = i
        elif "scheme name" in c:
            out["name"] = i
        elif "isin" in c and "reinvest" in c:
            out["isin2"] = i
        elif "isin" in c:
            out["isin"] = i
        elif "net asset value" in c:
            out["nav"] = i
        elif c == "plan":                   # since late 2026 the daily file names the plan and the option in columns of their own
            out["plan"] = i
        elif c == "option":
            out["option"] = i
        elif c == "date":
            out["date"] = i
    return out if {"code", "nav"} <= out.keys() else None


def said_right(category: str) -> str:
    """The official category with its file's own slip put right (Release 227: AMFI's "Hybrid Scheme - Conservative Hyrbid Fund")."""
    return re.sub(r"\bHyrbid\b", "Hybrid", category, flags=re.I)


def parse(text: str) -> dict:
    """The daily NAV file (or the NAV history report) as {"schemes": {code: {code, isin, isin2, name, nav, date,
    category, amc, plan, option}}, "isin": {isin: code}}. Section lines carry the scheme category ("Open Ended Schemes(Equity Scheme
    - Large Cap Fund)") and the fund house; a scheme without a NAV is left out. feat207mf: since late 2026 the file has
    "Plan" and "Option" columns and the name is the fund's alone ("Parag Parikh Flexi Cap Fund"; it was "... - Direct Plan -
    Growth"): `name` stays as filed, `plan` and `option` carry the rest ("" in a file without those columns)."""
    cols, category, amc = None, "", ""
    schemes: dict[str, dict] = {}
    by_isin: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if ";" not in line:
            m = CATEGORY_RX.match(line)
            if m:
                category, amc = said_right(m.group(2).strip()), ""
            elif len(line) < 120:
                amc = line
            continue
        if cols is None:
            cols = _columns(line)
            continue
        f = line.split(";")
        get = lambda k: f[cols[k]].strip() if k in cols and cols[k] < len(f) else ""     # noqa: E731
        code = get("code")
        nav = _num(get("nav"))
        if not code.isdigit() or nav is None:
            continue
        row = {"code": code, "isin": _isin(get("isin")), "isin2": _isin(get("isin2")), "name": " ".join(get("name").split())[:200],
               "nav": nav, "date": _day(get("date")), "category": category[:120], "amc": amc[:120],
               "plan": " ".join(get("plan").split())[:60], "option": " ".join(get("option").split())[:80]}
        schemes[code] = row
        for i in (row["isin"], row["isin2"]):
            if i:
                by_isin[i] = code
    return {"schemes": schemes, "isin": by_isin}


def _pack(data: dict, at: float) -> str:
    """Compact: categories, fund houses and the plan and option words as lists, each row pointing into them."""
    cats, amcs, words, rows = [], [], [], []
    ci, ai, wi = {}, {}, {}

    def idx(v, seen, out):
        i = seen.setdefault(v, len(seen))
        if i == len(out):
            out.append(v)
        return i
    for r in data["schemes"].values():
        rows.append([r["code"], r["isin"], r["isin2"], r["name"], r["nav"], r["date"], idx(r["category"], ci, cats), idx(r["amc"], ai, amcs),
                     idx(r.get("plan") or "", wi, words), idx(r.get("option") or "", wi, words)])
    return json.dumps({"at": at, "cats": cats, "amcs": amcs, "words": words, "rows": rows}, separators=(",", ":"))


def _unpack(raw) -> tuple[dict, float] | None:
    got = db.json_value(raw, {})
    if not isinstance(got, dict) or not isinstance(got.get("rows"), list):
        return None
    cats, amcs, words = [said_right(str(c)) for c in got.get("cats") or []], got.get("amcs") or [], got.get("words") or []
    word = lambda i: words[i] if isinstance(i, int) and 0 <= i < len(words) else ""     # noqa: E731
    schemes, by_isin = {}, {}
    for r in got["rows"]:
        try:
            code, isin, isin2, name, nav, day, c, a = r[:8]          # a copy saved before feat207mf has no plan and option
            p, o = (r[8], r[9]) if len(r) >= 10 else (None, None)
            schemes[code] = {"code": code, "isin": isin, "isin2": isin2, "name": name, "nav": float(nav), "date": day,
                             "category": cats[c] if 0 <= c < len(cats) else "", "amc": amcs[a] if 0 <= a < len(amcs) else "",
                             "plan": word(p), "option": word(o)}
        except (TypeError, ValueError, IndexError):
            continue
        for i in (isin, isin2):
            if i:
                by_isin[i] = code
    return ({"schemes": schemes, "isin": by_isin}, float(got.get("at") or 0)) if schemes else None


def _empty() -> dict:
    return {"schemes": {}, "isin": {}, "read_at": None}


def _restore() -> None:
    """The saved copy into memory (after a restart). Only one reader asks the database; the others wait for it."""
    with _restore_lock:
        with _lock:
            if _daily["data"] is not None:
                return
        try:
            got = _unpack(db.get_setting(DAILY_KEY))
        except Exception:
            got = None
        if got:
            with _lock:
                if _daily["data"] is None:
                    _daily["data"], _daily["at"] = {**got[0], "read_at": got[1]}, got[1]


def _refresh() -> None:
    """Read the public file and keep it, in memory and saved. A failed read keeps the last good copy."""
    try:
        data = parse(fetch_text(DAILY_URL))
        if len(data["schemes"]) < MIN_SCHEMES:
            raise ValueError("too few schemes")
    except Exception as e:
        print("daily NAV file unavailable:", type(e).__name__)
        with _lock:
            _daily["error"] = f"The day's NAV file couldn't be read ({type(e).__name__}); the last good one is used."
        return
    now = time.time()
    with _lock:
        _daily.update(data={**data, "read_at": now}, at=now, error=None)
    try:
        db.set_setting(DAILY_KEY, _pack(data, now))
    except Exception as e:
        print("daily NAV file not saved:", type(e).__name__)


def _refresh_thread() -> threading.Thread | None:
    """The thread reading the file now, starting one when it is time (None: one failed lately, so not before RETRY)."""
    with _lock:
        t = _daily.get("thread")
        if t is not None and t.is_alive():
            return t
        if time.time() - _daily["tried"] < RETRY:
            return None
        _daily["tried"] = time.time()
        t = threading.Thread(target=_refresh, daemon=True, name="mf-nav-refresh")
        _daily["thread"] = t
    t.start()
    return t


def daily() -> dict:
    """Every scheme's latest NAV. A page never waits on the public file (R9P-008: when it was a few hours old, or the last
    read failed, the first visitor of each half hour waited 16 to 21 seconds on Net worth and Mutual funds): a copy in
    memory or the saved one is used as it is, and a copy older than MAX_AGE is read again in the background for the next
    visitor. Only with no copy at all does a reader wait, up to COLD_WAIT seconds, for the first read; after that, or when
    the file can't be read, an empty list. Adds "read_at" (unix time)."""
    with _lock:
        have, at = _daily["data"], _daily["at"]
    if have is None:
        _restore()
        with _lock:
            have, at = _daily["data"], _daily["at"]
    if have is not None and time.time() - at < MAX_AGE:
        return have
    t = _refresh_thread()
    if have is None and t is not None:
        t.join(COLD_WAIT)
    with _lock:
        return _daily["data"] or _empty()


def keep_fresh(every: float = 900.0, also=None) -> None:
    """For a thread started with the server: the saved copy in memory right away, and the file read again whenever it is
    older than MAX_AGE, so no visitor is the one to trigger it. `also` (now): the day's other light reads (daily_reads), after it."""
    while True:
        if leader.leading():          # another container leads: it runs this pass
            job_status.one_pass("fund-nav", daily, None, "NAV keep-fresh", private=True)
            if also:
                job_status.one_pass("tick:daily_reads", lambda: also(datetime.now(timezone.utc)), None, "daily reads", private=True)
        time.sleep(every)


def status() -> dict:
    """For Admin's row: when the NAV file was last read, how many schemes it gave, its newest day, and why the last read failed."""
    with _lock:
        have, at, err = _daily["data"], _daily["at"], _daily.get("error")
    days = [d for d in ((s or {}).get("date") for s in ((have or {}).get("schemes") or {}).values()) if d]
    return {"last_run": datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds") if at else None, "last_error": err,
            "schemes": len((have or {}).get("schemes") or {}), "newest": max(days, default=None)}


def read_now() -> None:
    """Read the file now, whatever its age (Admin's Run now, the self-fixer)."""
    with _lock:
        _daily["tried"] = 0.0
    t = _refresh_thread()
    if t is not None:
        t.join(120)


def gf_navs() -> dict:
    """Every scheme's NAV on 31 Jan 2018 known so far, as {"code": {code: nav}, "isin": {isin: nav}}: the saved list,
    else the day's whole report read once (tried again after a while: it now answers "Object moved", DG-020); gf_one adds
    to it one scheme at a time. {} parts when there is nothing yet."""
    with _lock:
        if _gf["data"] is not None:
            return _gf["data"]
    got = db.json_value(db.get_setting(GF_KEY), {})
    if isinstance(got, dict) and isinstance(got.get("code"), dict) and got["code"]:
        got.setdefault("isin", {})
        with _lock:
            _gf["data"] = got
        return got
    now = time.time()
    with _lock:
        if now - _gf["tried"] < RETRY:
            return {"code": {}, "isin": {}}
        _gf["tried"] = now
    try:
        data = parse(fetch_text(GF_URL))
        if len(data["schemes"]) < MIN_SCHEMES:
            raise ValueError("too few schemes")
    except Exception as e:
        print("31 Jan 2018 NAV report unavailable:", type(e).__name__)
        return {"code": {}, "isin": {}}
    out = {"code": {c: r["nav"] for c, r in data["schemes"].items()}, "isin": {}}
    for c, r in data["schemes"].items():
        for i in (r["isin"], r["isin2"]):
            if i:
                out["isin"][i] = r["nav"]
    try:
        db.set_setting(GF_KEY, json.dumps(out, separators=(",", ":")))
    except Exception as e:
        print("31 Jan 2018 NAVs not saved:", type(e).__name__)
    with _lock:
        _gf["data"] = out
    return out


def fetch_history(code: str, start: str, end: str, timeout: float = TIMEOUT) -> dict:
    """One scheme's NAV history for a range (under five years), as the industry body's service sends it. It answers about 7 KB a
    second, so five years take half a minute: the ETF back-fill asks with a longer `timeout`. Tests replace this."""
    with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": UA, "Accept": "application/json"}) as c:
        r = c.get(HIST_URL, params={"query_type": "historical_period", "from_date": start, "to_date": end, "sd_id": code})
        if r.status_code == 200 and "No records" in r.text[:200]:
            return {}
        r.raise_for_status()
        return r.json()


def nav_on(got: dict, day: str) -> float | None:
    """The NAV on `day` from a NAV history answer, else the last one before it; None when it has none by then."""
    groups = ((got or {}).get("data") or {}).get("nav_groups") if isinstance(got, dict) else None
    best = None
    for rec in ((groups or [{}])[0] or {}).get("historical_records") or []:
        d, n = str(rec.get("date") or "")[:10], _num(rec.get("nav"))
        if n and d and d <= day and (best is None or d > best[0]):
            best = (d, n)
    return best[1] if best else None


def gf_one(code: str) -> float | None:
    """One scheme's NAV on 31 Jan 2018 (by AMFI code): the saved one, else read from the NAV history service and saved
    for everyone (past NAVs don't change). None when it has none, or the service can't be read (asked again later)."""
    code = str(code or "").strip()
    if not code.isdigit():
        return None
    have = gf_navs()
    if code in have["code"]:
        return have["code"][code] or None           # 0: asked, and the scheme had no NAV by then
    with _lock:
        if time.time() - _gf["one"].get(code, 0.0) < RETRY:
            return None
        _gf["one"][code] = time.time()
    try:
        nav = nav_on(fetch_history(code, GF_FROM, GF_DAY), GF_DAY)
    except Exception as e:
        print("31 Jan 2018 NAV unavailable:", code, type(e).__name__)
        return None
    with _lock:
        _gf["one"].pop(code, None)
        data = _gf["data"] if _gf["data"] and _gf["data"].get("code") is not None else {"code": {}, "isin": {}}
        data = {"code": {**data["code"], code: nav or 0}, "isin": data.get("isin") or {}}
        _gf["data"] = data
        snap = json.dumps(data, separators=(",", ":"))
    try:
        db.set_setting(GF_KEY, snap)
    except Exception as e:
        print("31 Jan 2018 NAVs not saved:", type(e).__name__)
    return nav


# ---------- finding a scheme ----------
_STOP = {"fund", "plan", "option", "the", "scheme", "mf", "mutual", "of", "and", "&", "a", "an", "formerly", "erstwhile", "series"}
_SYN = {"dividend": "idcw", "div": "idcw", "payout": "idcw", "reinvestment": "idcw", "reinvest": "idcw", "gr": "growth",
        "dir": "direct", "reg": "regular", "cap": "cap"}


def tokens(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    return {_SYN.get(w, w) for w in words if w not in _STOP}


def _flags(t: set[str]) -> tuple:
    return ("direct" in t, "idcw" in t, "bonus" in t)


def find(data: dict, isin: str = "", code: str = "", name: str = "") -> dict | None:
    """A scheme in the daily file: by AMFI code, else ISIN, else by name (same plan and option, most words in common,
    and clearly ahead of the next best). None when nothing fits well enough."""
    schemes = data.get("schemes") or {}
    if code and code in schemes:
        return schemes[code]
    if isin and isin in (data.get("isin") or {}):
        return schemes.get(data["isin"][isin])
    want = tokens(name)
    if len(want) < 2:
        return None
    best, second, hit = 0.0, 0.0, None
    for r in schemes.values():
        # feat207mf: the plan and option are columns of their own in the file since late 2026; without them every plan of a
        # fund had the same words and a "Direct Growth" name never matched (its "direct" was in no row's name)
        have = tokens(" ".join((r["name"], r.get("plan") or "", r.get("option") or "")))
        if _flags(have) != _flags(want):
            continue
        score = len(want & have) / len(want | have)
        if score > best:
            best, second, hit = score, best, r
        elif score > second:
            second = score
    return hit if best >= 0.6 and best - second >= 0.05 else None


def as_of(read_at: float | None) -> str | None:
    return datetime.fromtimestamp(read_at, timezone.utc).isoformat(timespec="minutes") if read_at else None
