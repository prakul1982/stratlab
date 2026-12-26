"""Mutual fund schemes, one fund at a time (feat207mf): every open-ended fund's category, size (AUM), expense ratio (TER),
returns against its benchmark and its category, and its plans' NAVs; and the stocks inside a fund (mf_portfolio.py).

Where each figure comes from, all public and free:
- The NAV of every plan and option, its fund house and SEBI category: the industry body's daily NAV file (money_mf_nav.py,
  already read for Money). Since late 2026 the file names the fund alone ("Parag Parikh Flexi Cap Fund") with the plan and the
  option in columns of their own, so a fund's plans are the rows that share its name.
- Returns over 1, 3, 5 and 10 years and since launch for the regular and the direct plan and the benchmark (the scheme's own,
  as the fund house reports it), the benchmark's name, both riskometers and the day's AUM in ₹ crore: AMFI's "Fund
  performance" table (amfiindia.com, Research -> Other data -> Fund performance), which answers one SEBI sub-category at a
  time (about 47 requests for every open-ended sub-category, a pause between them). Returns over a year are yearly
  (compounded) rates, as the table gives them; shorter periods are left out because the table mixes simple and annualised
  figures there.
- The category average beside each return: the plain average of the same column over the funds of the same sub-category in
  that table with a figure, with how many there were. Worked out here; never a rank or a rating.
- The expense ratio of each plan: the TER disclosure money_mf_ter.py already reads, matched by the fund's name.
- Each plan's launch date and minimum investment: AMFI's scheme list (DownloadSchemeData), read once a week.

Reads happen when a page asks and the stored copy is old (the performance table after PERF_MAX_AGE, the scheme list after
MASTER_MAX_AGE), in a background thread, never more often than RETRY after a failure: no job runs on a clock. A failed read
keeps the last good copy. Nothing here is per user. Facts only: no buy, sell or hold words, no stars, no "best fund"."""
from __future__ import annotations

import csv
import io
import json
import re
import threading
import time
from datetime import date, datetime

import httpx

from . import db
from . import money_mf_nav as navs

GATEWAY = "https://www.amfiindia.com/gateway/pollingsebi/api/amfi/"     # the Fund performance page's own data service
MASTER_URL = "https://portal.amfiindia.com/DownloadSchemeData_Po.aspx?mf=0"
SOURCE_PAGE = "https://www.amfiindia.com/otherdata/fund-performance"
PERF_KEY = "mfsch:perf"            # {"at", "report", "subs": [[category, sub-category]], "rows": [compact rows, ROW below]}
MASTER_KEY = "mfsch:master"        # {"at", "rows": {amfi code: [launch YYYY-MM-DD, minimum amount, "O"|"C"|"I"]}}
STATUS_KEY = "mfsch:status"        # how the last reads went, for Admin -> Data -> Jobs
PERF_MAX_AGE = 20 * 3600           # the table changes each business day
MASTER_MAX_AGE = 7 * 86400         # launch dates don't change
RETRY = 3600                       # after a failed read, wait this long before the next
PAUSE = 1.0                        # seconds between requests in one read
TIMEOUT = 60.0
MAX_BYTES = 12 * 1024 * 1024
MIN_ROWS = 500                     # fewer funds in a whole read means it went wrong: the stored copy stays
MATURITY_OPEN = 1                  # the table's "Open Ended"
BACKGROUND = True                  # reads in a thread (tests turn it off)
FRESH_DAYS = 45                    # a plan whose last NAV is older than this before the file's newest is closed or wound up
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"

PERIODS = ("1y", "3y", "5y", "10y")
_FIELD = {"1y": "1Year", "3y": "3Year", "5y": "5Year", "10y": "10Year"}
# a compact row: [name, benchmark, risk of the scheme, risk of the benchmark, NAV date, regular NAV, direct NAV, AUM ₹ crore,
#   index into subs, [1y reg, 1y dir, 1y bench, 3y..., 5y..., 10y..., since launch reg, since launch dir, bench since the regular
#   plan's launch, bench since the direct plan's launch]]
RET_LEN = len(PERIODS) * 3 + 4
DISCLAIMER = ("Facts from public filings: AMFI's fund performance table, NAV file and scheme list, and each fund's TER disclosure. "
              "Past returns are what happened, not what will. Not investment advice, and not a recommendation of any fund.")
METHOD = ("Returns over a year are yearly compounded rates, as AMFI's fund performance table gives them, for each plan and for the "
          "benchmark the fund house reports. The category average is the plain average of the same column over the funds of the "
          "same SEBI sub-category with a figure that day; it isn't weighted by size.")

_lock = threading.Lock()
_mem: dict = {"perf": None, "master": None, "status": None, "running": False, "tried": 0.0, "mtried": 0.0, "funds": None, "fkey": None}


# ---------- reading the sources ----------
def post_json(path: str, body) -> dict:
    """One answer of the fund performance data service. Tests replace this."""
    content = body if isinstance(body, str) else json.dumps(body)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True,
                      headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"}) as c:
        r = c.post(GATEWAY + path, content=content)
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise ValueError("answer too large")
        return r.json()


def fetch_text(url: str) -> str:
    """One public file as text. Tests replace this."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": UA}) as c:
        r = c.get(url)
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise ValueError("file too large")
        return r.text


def _data(got) -> list | dict:
    """The data of an answer, or an error when the service said it failed."""
    if not isinstance(got, dict) or str(got.get("validationMsg") or got.get("validationStatus") or "").upper() != "SUCCESS":
        raise ValueError("the fund performance service didn't answer SUCCESS")
    return got.get("data") if got.get("data") is not None else []


def _num(v, lo: float = -1000.0, hi: float = 1e9) -> float | None:
    """A finite number inside a sane range, rounded to 4 places; else None (a figure that can't be read is left out)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 4) if lo < x < hi and x == x else None


def _day(s) -> str | None:
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(s).strip(), fmt).date().isoformat()
        except (ValueError, TypeError):
            continue
    return None


def _text(v, n: int = 160) -> str:
    return " ".join(str(v or "").split())[:n]


def perf_row(r: dict, sub: int) -> list | None:
    """One fund of the performance table as a compact row; None when it has no name. Each figure that isn't a sane number
    is left empty rather than guessed."""
    name = _text(r.get("schemeName"), 200)
    if not name:
        return None
    rets = []
    for p in PERIODS:
        f = _FIELD[p]
        rets += [_num(r.get(f"return{f}Regular")), _num(r.get(f"return{f}Direct")), _num(r.get(f"return{f}Benchmark"))]
    rets += [_num(r.get("returnSinceLaunchRegular")), _num(r.get("returnSinceLaunchDirect")),
             _num(r.get("returnSinceLaunchBenchmarkRegular")), _num(r.get("returnSinceLaunchBenchmarkDirect"))]
    return [name, _text(r.get("benchmark")), _text(r.get("riskometerScheme"), 40), _text(r.get("riskometerBenchmark"), 40),
            _day(r.get("navDate")), _num(r.get("navRegular"), 0), _num(r.get("navDirect"), 0), _num(r.get("dailyAUM"), 0, 1e8), sub, rets]


def read_perf() -> dict:
    """The whole performance table for open-ended funds: {"report", "subs", "rows"}. Raises when it can't be read well."""
    f = _data(post_json("fundperformancefilters", '""'))
    report = _text(f.get("reportDate"), 20) if isinstance(f, dict) else ""
    if not _day(report):
        raise ValueError("the fund performance table named no report date")
    cats = [c for c in (f.get("investmentTypeList") or []) if isinstance(c, dict) and isinstance(c.get("id"), int)]
    if not cats:
        raise ValueError("the fund performance table listed no categories")
    subs, rows, failed = [], [], 0
    for c in cats:
        time.sleep(PAUSE)
        got = _data(post_json("getsubcategory", {"category": c["id"]}))
        for s in got if isinstance(got, list) else []:
            if not isinstance(s, dict) or not isinstance(s.get("id"), int):
                continue
            time.sleep(PAUSE)
            try:
                data = _data(post_json("fundperformance", {"maturityType": MATURITY_OPEN, "category": c["id"], "subCategory": s["id"],
                                                           "mfid": 0, "reportDate": report}))
            except Exception as e:          # one sub-category not read: the others still are, and the read says so
                print("fund performance sub-category unavailable:", c.get("name"), s.get("name"), type(e).__name__)
                failed += 1
                continue
            i = len(subs)
            subs.append([_text(c.get("name"), 60), _text(s.get("name"), 80)])
            rows += [x for x in (perf_row(r, i) for r in data if isinstance(r, dict)) if x]
    if len(rows) < MIN_ROWS:
        raise ValueError(f"only {len(rows)} funds in the fund performance table")
    return {"report": _day(report), "subs": subs, "rows": rows, "failed": failed}


def parse_master(text: str) -> dict[str, list]:
    """AMFI's scheme list as {amfi code: [launch date, minimum amount or None, "O" open-ended | "C" close-ended | "I" interval]}."""
    out: dict[str, list] = {}
    reader = csv.reader(io.StringIO(text or ""))
    head = next(reader, None)
    if not head:
        return out
    low = [h.strip().lower() for h in head]
    col = lambda *w: next((i for i, h in enumerate(low) if all(x in h for x in w)), None)     # noqa: E731
    ci, ti, mi, li = col("code"), col("scheme type"), col("minimum"), col("launch")
    if ci is None or li is None:
        raise ValueError("the scheme list's columns weren't recognised")
    for r in reader:
        if len(r) <= max(x for x in (ci, ti, mi, li) if x is not None):
            continue
        code = r[ci].strip()
        if not code.isdigit():
            continue
        t = (r[ti].strip().lower() if ti is not None else "")
        kind = "O" if t.startswith("open") else "C" if t.startswith("close") else "I" if t.startswith("interval") else ""
        m = r[mi].strip().replace(",", "") if mi is not None else ""
        out[code] = [_day(r[li]), int(float(m)) if re.fullmatch(r"\d{1,9}(\.\d+)?", m) else None, kind]
    return out


# ---------- the stored copies ----------
def forget():
    """Drop the copies in memory (between tests)."""
    with _lock:
        _mem.update(perf=None, master=None, status=None, running=False, tried=0.0, mtried=0.0, funds=None, fkey=None)


def _load():
    with _lock:
        if _mem["perf"] is not None:
            return
    perf = db.json_value(db.get_setting(PERF_KEY), {})
    master = db.json_value(db.get_setting(MASTER_KEY), {})
    status = db.json_value(db.get_setting(STATUS_KEY), {})
    with _lock:
        if _mem["perf"] is None:
            _mem["perf"] = perf if isinstance(perf.get("rows"), list) else {"at": 0, "report": None, "subs": [], "rows": []}
            _mem["master"] = master if isinstance(master.get("rows"), dict) else {"at": 0, "rows": {}}
            _mem["status"] = status


def _note(**kw):
    with _lock:
        st = _mem["status"] = {**(_mem["status"] or {}), **kw}
        raw = json.dumps(st, separators=(",", ":"))
    try:
        db.set_setting(STATUS_KEY, raw)
    except Exception as e:
        print("fund status not saved:", type(e).__name__)


def refresh(force: bool = False) -> dict:
    """Read what is old (or everything, with `force`): the performance table, then the scheme list. Returns what was read."""
    _load()
    now = time.time()
    done = {"perf": False, "master": False}
    with _lock:
        perf_old = force or now - float(_mem["perf"].get("at") or 0) >= PERF_MAX_AGE
        master_old = force or now - float(_mem["master"].get("at") or 0) >= MASTER_MAX_AGE
    if perf_old:
        try:
            got = read_perf()
            stored = {"at": time.time(), "report": got["report"], "subs": got["subs"], "rows": got["rows"]}
            with _lock:
                _mem["perf"], _mem["funds"] = stored, None
            db.set_setting(PERF_KEY, json.dumps(stored, separators=(",", ":")))
            _note(perf_ok=stored["at"], perf_error=None, perf_rows=len(got["rows"]), perf_report=got["report"], perf_failed=got["failed"])
            done["perf"] = True
        except Exception as e:
            print("fund performance table unavailable:", type(e).__name__)
            _note(perf_try=now, perf_error=f"{type(e).__name__}: {str(e)[:200]}")
    if master_old:
        try:
            rows = parse_master(fetch_text(MASTER_URL))
            if len(rows) < MIN_ROWS:
                raise ValueError(f"only {len(rows)} schemes in the scheme list")
            stored = {"at": time.time(), "rows": rows}
            with _lock:
                _mem["master"], _mem["funds"] = stored, None
            db.set_setting(MASTER_KEY, json.dumps(stored, separators=(",", ":")))
            _note(master_ok=stored["at"], master_error=None, master_rows=len(rows))
            done["master"] = True
        except Exception as e:
            print("AMFI scheme list unavailable:", type(e).__name__)
            _note(master_try=now, master_error=f"{type(e).__name__}: {str(e)[:200]}")
    return done


def _run(force: bool):
    try:
        refresh(force)
    finally:
        with _lock:
            _mem["running"] = False


def start(force: bool = False) -> bool:
    """Start a read when a copy is old and none failed in the last RETRY seconds (with `force`: now). True when started."""
    _load()
    now = time.time()
    with _lock:
        old = (now - float(_mem["perf"].get("at") or 0) >= PERF_MAX_AGE or now - float(_mem["master"].get("at") or 0) >= MASTER_MAX_AGE)
        if _mem["running"] or not force and (not old or now - _mem["tried"] < RETRY):
            return False
        _mem["tried"], _mem["running"] = now, True
    if BACKGROUND:
        threading.Thread(target=_run, args=(force,), daemon=True, name="mf-schemes").start()
    else:
        _run(force)
    return True


def status() -> dict:
    _load()
    with _lock:
        return {**(_mem["status"] or {}), "running": _mem["running"], "perf_at": _mem["perf"].get("at") or None,
                "report": _mem["perf"].get("report"), "funds_in_table": len(_mem["perf"].get("rows") or []),
                "master_at": _mem["master"].get("at") or None, "schemes_in_list": len(_mem["master"].get("rows") or {})}


# ---------- one fund ----------
_STOP = {"the", "fund", "scheme", "plan", "mf", "formerly", "erstwhile"}


def fund_key(name: str) -> str:
    """The words that name a fund, joined: "Parag Parikh Flexi Cap Fund" -> "paragparikhflexicap". Spacing, "&" and "and",
    a note in brackets ("(erstwhile Bluechip Fund)") and the word "fund" don't tell funds apart, so they are dropped
    (AMFI's own lists write "Multicap" and "Multi Cap" for the same fund)."""
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"\([^)]*\)?", " ", s)
    s = re.sub(r"[’'`]", "", s)
    return "".join(w for w in re.findall(r"[a-z0-9]+", s) if w not in _STOP)


def slug(name: str) -> str:
    s = re.sub(r"\([^)]*\)?", " ", (name or "").lower().replace("&", " and "))
    s = re.sub(r"[’'`]", "", s)
    return "-".join(re.findall(r"[a-z0-9]+", s))[:90] or "fund"


def plan_word(row: dict) -> str:
    """"direct" or "regular" for a NAV row, from its plan column (or its name, in a file without one)."""
    t = " ".join((row.get("plan") or "", row.get("name") or "")).lower()
    return "direct" if re.search(r"\bdirect\b", t) else "regular" if re.search(r"\bregular\b", t) else ""


def _fresh_codes(daily: dict) -> dict[str, list[dict]]:
    """The NAV file's plans grouped by fund (fund_key of the fund's name), leaving out plans whose last NAV is FRESH_DAYS older
    than the file's newest (closed or wound-up schemes)."""
    rows = list((daily.get("schemes") or {}).values())
    newest = max((r["date"] for r in rows if r.get("date")), default=None)
    if not newest:
        return {}
    cut = date.fromisoformat(newest).toordinal() - FRESH_DAYS
    out: dict[str, list[dict]] = {}
    for r in rows:
        if not r.get("date") or date.fromisoformat(r["date"]).toordinal() < cut:
            continue
        # a file without plan columns names the plan and option in the name ("X Fund - Direct Plan - Growth"): the fund is the part
        # before the plan, the option the part after it
        name, option = r["name"], r.get("option") or ""
        if not r.get("plan"):
            parts = re.split(r"\s+-\s+((?:direct|regular)\b[^-]*)", r["name"], maxsplit=1, flags=re.I)
            name = parts[0]
            option = option or (parts[2].strip(" -") if len(parts) > 2 else "")
        out.setdefault(fund_key(name), []).append({**r, "fund": name, "option": option})
    return out


def funds() -> dict:
    """Every open-ended fund known, as {"by_id": {id: fund}, "by_key": {fund_key: id}, "subs": [...], "report", "nav_read"}.
    A fund is the performance table's row (when it has one) and the NAV file's plans that share its name. Built once per
    change of the stored copies."""
    _load()
    daily = navs.daily()
    with _lock:
        perf, master = _mem["perf"], _mem["master"]
        fkey = (perf.get("at"), master.get("at"), daily.get("read_at"), len(daily.get("schemes") or {}))
        if _mem["funds"] is not None and _mem["fkey"] == fkey:
            return _mem["funds"]
    groups = _fresh_codes(daily)
    mrows = master.get("rows") or {}
    by_id: dict[str, dict] = {}
    by_key: dict[str, str] = {}

    def add(key: str, name: str) -> dict:
        if key in by_key:
            return by_id[by_key[key]]
        base = slug(name)
        fid, n = base, 2
        while fid in by_id:
            fid, n = f"{base}-{n}", n + 1
        f = by_id[fid] = {"id": fid, "key": key, "name": name, "amc": "", "category": "", "plans": [], "perf": None, "sub": None}
        by_key[key] = fid
        return f
    for row in perf.get("rows") or []:
        if len(row) != 10 or not isinstance(row[9], list) or len(row[9]) != RET_LEN:
            continue
        f = add(fund_key(row[0]), row[0])
        if f["perf"] is None:               # a fund in two sub-categories (Sectoral / Thematic and Thematic): the first one
            f["perf"], f["sub"] = row, row[8]
    for key, plans in groups.items():
        kinds = {mrows.get(p["code"], [None, None, ""])[2] for p in plans}
        if key not in by_key and kinds and kinds <= {"C", "I"}:
            continue                        # a close-ended or interval scheme with no performance row: not a fund page
        f = add(key, plans[0]["fund"])
        f["amc"] = f["amc"] or plans[0].get("amc") or ""
        f["category"] = f["category"] or plans[0].get("category") or ""
        for p in sorted(plans, key=lambda p: (plan_word(p) != "direct", p.get("option") or "", p["code"])):
            m = mrows.get(p["code"]) or [None, None, ""]
            f["plans"].append({"code": p["code"], "plan": plan_word(p), "option": p.get("option") or "", "name": p["name"],
                               "nav": p["nav"], "date": p["date"], "isin": p.get("isin") or p.get("isin2") or "",
                               "isins": [i for i in (p.get("isin"), p.get("isin2")) if i], "launch": m[0], "min": m[1]})
    out = {"by_id": by_id, "by_key": by_key, "subs": [[navs.said_right(str(x)) for x in s] for s in perf.get("subs") or []], "report": perf.get("report"),
           "perf_at": perf.get("at"), "nav_read": navs.as_of(daily.get("read_at"))}
    with _lock:
        _mem["funds"], _mem["fkey"] = out, fkey
    return out


def find_by_isin(isin: str) -> dict | None:
    """The fund one of whose plans has this ISIN."""
    if not isin:
        return None
    for f in funds()["by_id"].values():
        if any(isin in p["isins"] for p in f["plans"]):
            return f
    return None


def category_average(fs: dict, sub: int | None) -> dict:
    """Per period and plan, the plain average of the funds of a sub-category with a figure, and how many had one."""
    if sub is None:
        return {}
    cols: dict[str, list[float]] = {}
    for f in fs["by_id"].values():
        if f["sub"] != sub or not f["perf"]:
            continue
        rets = f["perf"][9]
        for i, p in enumerate(PERIODS):
            for j, side in enumerate(("regular", "direct")):
                v = rets[i * 3 + j]
                if v is not None:
                    cols.setdefault(f"{p}:{side}", []).append(v)
    return {k: {"avg": round(sum(v) / len(v), 2), "n": len(v)} for k, v in cols.items()}


def returns_table(f: dict, avg: dict) -> list[dict]:
    """The fund's returns by period: each plan's, the benchmark's, the category average and the gaps to both, in points."""
    if not f["perf"]:
        return []
    rets = f["perf"][9]
    out = []
    for i, p in enumerate(PERIODS):
        reg, dir_, bm = rets[i * 3], rets[i * 3 + 1], rets[i * 3 + 2]
        row = {"period": p, "regular": reg, "direct": dir_, "benchmark": bm}
        for side, v in (("regular", reg), ("direct", dir_)):
            a = avg.get(f"{p}:{side}") or {}
            row[f"cat_{side}"] = a.get("avg")
            row[f"cat_{side}_n"] = a.get("n")
            row[f"vs_bench_{side}"] = round(v - bm, 2) if v is not None and bm is not None else None
            row[f"vs_cat_{side}"] = round(v - a["avg"], 2) if v is not None and a.get("avg") is not None else None
        out.append(row)
    s = rets[len(PERIODS) * 3:]
    out.append({"period": "since", "regular": s[0], "direct": s[1], "benchmark_regular": s[2], "benchmark_direct": s[3]})
    return out


def ter_of(name: str) -> dict | None:
    """Each plan's TER from the TER disclosure, matched by the fund's name: {"regular", "direct", "date", "matched", "history"}."""
    from . import money_mf_ter as ter
    try:
        latest = ter.ensure() or {}
        hit = ter.match(name)
    except Exception as e:
        print("fund TER not read:", type(e).__name__)
        return None
    rec = (latest.get("s") or {}).get(hit) if hit else None
    if not rec:
        return None
    parts = latest.get("parts") or []
    tot = lambda side: dict(zip(parts, side or [])).get("total") if side else None     # noqa: E731
    with ter._lock:
        h = ((ter._mem.get("hist") or {}).get(hit) or {}).get("t") or []
    return {"regular": tot(rec[3]), "direct": tot(rec[4]), "date": rec[0], "matched": hit,
            "history": [{"date": p[0], "regular": p[1], "direct": p[2] if len(p) > 2 else None} for p in h[-24:]]}


def one_plan(f: dict) -> bool:
    """True for a fund with no direct plan (every ETF): AMFI's table has its one plan's figures under "regular". Its returns are those, never
    a blank in the direct plan's place (26 Dec: every ETF had no return in the list, and its page opened on "No figure")."""
    if not f["perf"] or any(p["plan"] == "direct" for p in f["plans"]):
        return False
    rets, n = f["perf"][9], len(PERIODS) * 3
    direct = [*rets[1:n:3], rets[n + 1]]
    return all(v is None for v in direct) and any(v is not None for v in [*rets[0:n:3], rets[n]])


def row_view(f: dict, fs: dict, with_ter: dict | None = None) -> dict:
    """One fund as a line of the funds list."""
    p = f["perf"]
    rets = p[9] if p else [None] * RET_LEN
    only = one_plan(f)
    own = 0 if only else 1                     # the plan the list goes by: the direct one, or a fund's only plan
    sub = fs["subs"][f["sub"]] if p and f["sub"] is not None and f["sub"] < len(fs["subs"]) else None
    return {"id": f["id"], "name": f["name"], "amc": f["amc"], "category": f["category"] or (" – ".join(sub) if sub else ""),
            "sub": sub[1] if sub else None, "aum_cr": p[7] if p else None, "benchmark": p[1] if p else None,
            "risk": p[2] if p else None, "nav_date": p[4] if p else None,
            "r1y": rets[own], "r3y": rets[3 + own], "r5y": rets[6 + own], "r1y_bm": rets[2], "r3y_bm": rets[5], "r5y_bm": rets[8],
            "plans": len(f["plans"]), **({"one_plan": True} if only else {}),
            **({"ter_direct": with_ter.get("direct"), "ter_regular": with_ter.get("regular")} if with_ter else {})}


SIZES = {"10000": (10000, None), "1000": (1000, 10000), "100": (100, 1000), "0": (0, 100)}       # a fund's assets, ₹ crore: from, and under
YEARS = {"1": ("r1y", "r1y_bm"), "3": ("r3y", "r3y_bm"), "5": ("r5y", "r5y_bm")}
SORTS = ("aum", "name", "r1", "r3", "r5", "d1", "d3", "d5")


def ahead_by(r: dict, years: str) -> float | None:
    """The points a year a fund's direct plan (or its only plan) is ahead of its own benchmark over 1, 3 or 5 years; None without both figures."""
    a, b = (r[k] for k in YEARS[years])
    return round(a - b, 4) if a is not None and b is not None else None


def _reach(values) -> list[float] | None:
    """The lowest and the highest of the figures there are; None for none."""
    v = [x for x in values if x is not None]
    return [min(v), max(v)] if v else None


def _tally(values) -> list[dict]:
    n = {}
    for v in values:
        if v:
            n[v] = n.get(v, 0) + 1
    return [{"name": k, "funds": n[k]} for k in sorted(n, key=str.lower)]


def search(q: str = "", sub: str = "", limit: int = 300, *, house: str = "", risk: str = "", size: str = "", against: str = "", years: str = "5",
           sort: str = "aum", desc: bool | None = None, offset: int = 0, aum: tuple = (None, None), gap: tuple = (None, None), ret: tuple = (None, None)) -> dict:
    """The funds list: by sub-category (its name) and/or words of the name, largest AUM first; `limit` lines from `offset`. Release 241: by fund house,
    riskometer, size of assets and whether the direct plan is ahead of its benchmark over `years`, sorted by any figure over the whole list (a fund without
    the figure last). `against` in the answer counts, for each period, the funds ahead among those with both figures.
    What a person types under "Custom": `aum` (₹ crore), `gap` (points against its benchmark) and `ret` (the direct plan's return) are each a lowest and a
    highest, both counted, over `years` where it matters; `holds` says how far each reaches in the funds it would act on."""
    start()
    fs = funds()
    words = [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if w not in _STOP]
    sub_i = next((i for i, s in enumerate(fs["subs"]) if s[1].lower() == navs.said_right(sub or "").strip().lower()), None) if sub else None
    hits = []
    if sub and sub_i is None:
        fs = {**fs, "by_id": {}}               # a sub-category the table doesn't have: no fund, not the funds without one
    for f in fs["by_id"].values():
        if sub and f["sub"] != sub_i:
            continue
        if words:
            hay = fund_key(f["name"]) + " " + f["name"].lower() + " " + (f["amc"] or "").lower()
            if not all(w in hay for w in words):
                continue
        hits.append(f)
    rows = [row_view(f, fs) for f in hits]
    houses, risks = _tally(r["amc"] for r in rows), _tally(r["risk"] for r in rows)       # the choices, before a house or a risk is picked
    years = years if years in YEARS else "5"
    lo, hi = SIZES.get(size, (None, None))
    rows = [r for r in rows if (not house or r["amc"] == house) and (not risk or r["risk"] == risk)
            and (lo is None or (r["aum_cr"] is not None and r["aum_cr"] >= lo and (hi is None or r["aum_cr"] < hi)))]
    holds = {"aum": _reach(r["aum_cr"] for r in rows), "gap": {y: _reach(ahead_by(r, y) for r in rows) for y in YEARS}, "ret": {y: _reach(r[k[0]] for r in rows) for y, k in YEARS.items()}}
    for (least, most), of in ((aum, lambda r: r["aum_cr"]), (gap, lambda r: ahead_by(r, years)), (ret, lambda r: r[YEARS[years][0]])):
        if least is not None or most is not None:
            rows = [r for r in rows if (v := of(r)) is not None and (least is None or v >= least) and (most is None or v <= most)]
    if against in ("ahead", "behind"):
        rows = [r for r in rows if (d := ahead_by(r, years)) is not None and (d > 0) == (against == "ahead")]
    sort = sort if sort in SORTS else "aum"
    desc = sort != "name" if desc is None else bool(desc)
    figure = {"aum": lambda r: r["aum_cr"] or None, "name": lambda r: r["name"].lower(), **{f"r{y}": lambda r, k=k: r[k[0]] for y, k in YEARS.items()},
              **{f"d{y}": lambda r, y=y: ahead_by(r, y) for y in YEARS}}[sort]
    rows.sort(key=lambda r: r["name"])
    rows = sorted((r for r in rows if figure(r) is not None), key=figure, reverse=desc) + [r for r in rows if figure(r) is None]
    total, offset = len(rows), max(0, int(offset or 0))
    both = {y: [d for r in rows if (d := ahead_by(r, y)) is not None] for y in YEARS}
    subs = {}
    for f in fs["by_id"].values():
        if f["sub"] is not None:
            subs[f["sub"]] = subs.get(f["sub"], 0) + 1
    return {"rows": rows[offset:offset + limit], "total": total, "shown": min(max(0, total - offset), limit), "offset": offset, "houses": houses, "risks": risks,
            "holds": holds, "against": {y: {"ahead": sum(d > 0 for d in v), "of": len(v)} for y, v in both.items()},
            "subs": [{"category": s[0], "name": s[1], "funds": subs.get(i, 0)} for i, s in enumerate(fs["subs"]) if subs.get(i)],
            "report": fs["report"], "nav_read": fs["nav_read"], "reading": reading(), "source": SOURCE_PAGE,
            "disclaimer": DISCLAIMER}


def reading() -> bool:
    """True while the first read runs (nothing stored yet)."""
    with _lock:
        return bool(_mem["running"]) and not (_mem["perf"] or {}).get("rows")


def view(fid: str) -> dict | None:
    """One fund's page: its facts, its plans with their NAVs, returns against the benchmark and the category average, each
    plan's TER and launch date. None for an unknown fund."""
    start()
    fs = funds()
    f = fs["by_id"].get(fid)
    if f is None:
        return None
    p = f["perf"]
    sub = fs["subs"][f["sub"]] if p and f["sub"] is not None and f["sub"] < len(fs["subs"]) else None
    ter = ter_of(f["name"])
    avg = category_average(fs, f["sub"])
    peers = sum(1 for g in fs["by_id"].values() if g["sub"] == f["sub"] and g["perf"]) if p else 0
    return {"id": f["id"], "name": f["name"], "amc": f["amc"], "category": f["category"],
            "sub": {"category": sub[0], "name": sub[1], "funds": peers} if sub else None,
            "benchmark": p[1] if p else None, "risk": p[2] if p else None, "risk_benchmark": p[3] if p else None,
            "aum_cr": p[7] if p else None, "perf_date": p[4] if p else None,
            "nav_table": {"regular": p[5], "direct": p[6]} if p else None,
            "plans": f["plans"], "one_plan": one_plan(f), "returns": returns_table(f, avg), "ter": ter,
            "report": fs["report"], "nav_read": fs["nav_read"], "in_table": p is not None, "reading": reading(),
            "source": SOURCE_PAGE, "method": METHOD, "disclaimer": DISCLAIMER}


def check() -> dict:
    """For the admin table: whether the copies are recent and whole."""
    st = status()
    now = time.time()
    age = (now - st["perf_at"]) / 86400 if st.get("perf_at") else None
    good = age is not None and age < 4 and st["funds_in_table"] >= MIN_ROWS
    return {"ok": good, "age_days": round(age, 1) if age is not None else None, "funds": st["funds_in_table"],
            "error": st.get("perf_error")}
