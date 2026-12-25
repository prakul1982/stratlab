"""Official rates taken up without a release (Release 242): what the daily rules watch read on an official page, proposed to the owner by
email and in Admin → Quality → Rates and rules, and used only once the owner presses "Use this".

A value that would change anybody's tax or money figures is never applied by itself. The one thing done alone is the ordinary quarter: the
government publishes the next quarter's small savings rates unchanged, no figure changes, and only the quarter's dates move on (`same`).

The typed values stay where they are, next to the code that uses them (rules.py lists them); this module replaces them in memory, at start
and at the press of the button, from one stored setting. Each stored value remembers the typed one it replaced: once a release types a
newer value, that one wins and the stored one is dropped. "Go back" puts the typed value back at once."""
from __future__ import annotations

import copy
import json
import re
import threading
from datetime import date, datetime, timedelta, timezone

from . import db

KEY = "ownerrates"
IST = timezone(timedelta(hours=5, minutes=30))
SCHEMES = ("posb", "td1", "td2", "td3", "td5", "rd5", "mis", "scss", "nsc", "kvp", "ppf", "ssy")
QUARTERS = {1: ("January to March", 1, 3, 31), 2: ("April to June", 4, 6, 30), 3: ("July to September", 7, 9, 30), 4: ("October to December", 10, 12, 31)}
SMALL_SOURCE = "National Savings Institute, Ministry of Finance: interest rates on National Savings Schemes"
_lock = threading.RLock()
_typed: dict[str, dict] = {}              # each item's typed value, as the code had it before anything was applied


# ---------- each item: how it reads now, what a sane new value is, how it is put in place ----------
def quarter_of(day: str) -> tuple[int, int]:
    return int(day[:4]), (int(day[5:7]) - 1) // 3 + 1


def quarter_dates(y: int, q: int) -> tuple[str, str, str]:
    name, a, b, last = QUARTERS[q]
    return f"{name} {y}", f"{y}-{a:02d}-01", f"{y}-{b:02d}-{last}"


def _small_now() -> dict:
    from . import fixed_income as F
    y, q = quarter_of(F.SMALL_SAVINGS["from"])
    rows = F.SMALL_SAVINGS["rows"]
    months = next((int(m.group(1)) for r in rows if r[0] == "kvp" and (m := re.search(r"(\d+) months", r[1]))), None)
    return {"year": y, "quarter": q, "rates": {r[0]: r[2] for r in rows}, "kvp_months": months, "frb_nsc": F.FRB_NSC, "frb": list(F.FRB_PERIOD)}


def _small_ok(v: dict) -> bool:
    now = _small_now()
    r = v.get("rates") or {}
    return (set(r) == set(SCHEMES) and all(isinstance(x, (int, float)) and 2 <= x <= 15 for x in r.values())
            and (v["year"], v["quarter"]) >= (now["year"], now["quarter"]) and v["quarter"] in QUARTERS
            and all(abs(r[k] - now["rates"][k]) <= 2 for k in r) and (v.get("kvp_months") is None or 60 <= v["kvp_months"] <= 200))


def _small_put(v: dict) -> None:
    from . import fixed_income as F, money_networth as N
    label, frm, to = quarter_dates(v["year"], v["quarter"])
    rows = []
    for key, name, _rate, how, tax, c80 in F.SMALL_SAVINGS["rows"]:
        if key == "kvp" and v.get("kvp_months"):
            name = re.sub(r"\d+ months", f"{v['kvp_months']} months", name)
        rows.append((key, name, float(v["rates"][key]), how, tax, c80))
    typed = _typed.get("small_savings") or {}
    if (typed.get("year"), typed.get("quarter")) == (v["year"], v["quarter"]) and typed.get("doc"):
        F.SMALL_SAVINGS = copy.deepcopy(typed["doc"])
    else:
        F.SMALL_SAVINGS = {"quarter": label, "from": frm, "to": to, "notified": None, "source": SMALL_SOURCE, "rows": rows}
    F.FRB_NSC, F.FRB_PERIOD = float(v["frb_nsc"]), tuple(v["frb"])
    N.PPF_RATE = float(v["rates"]["ppf"])
    N.PPF_RATE_NOTE = f"{N.PPF_RATE:g}%, the PPF rate notified for {label.replace(' to ', '-')}"


def _small_show(v: dict) -> str:
    return f"{quarter_dates(v['year'], v['quarter'])[0]}: " + ", ".join(f"{SHORT[k]} {v['rates'][k]:g}" for k in SCHEMES)


SHORT = {"posb": "savings", "td1": "1-year deposit", "td2": "2-year", "td3": "3-year", "td5": "5-year", "rd5": "recurring", "mis": "MIS", "scss": "SCSS",
         "nsc": "NSC", "kvp": "KVP", "ppf": "PPF", "ssy": "SSY"}


def next_small(read: dict) -> dict:
    """The page's newest quarter as a full value: the Reserve Bank's floating bond is reset on 1 January and 1 July to that day's NSC rate,
    and keeps it for the half-year whatever NSC does in between."""
    now = _small_now()
    y, q = read["year"], read["quarter"]
    half = [f"{y}-01-01", f"{y}-06-30"] if q <= 2 else [f"{y}-07-01", f"{y}-12-31"]
    nsc = read["rates"]["nsc"] if half != now["frb"] else now["frb_nsc"]
    if half != now["frb"] and q in (2, 4) and (read.get("before") or {}).get("nsc"):
        nsc = read["before"]["nsc"]                       # the half-year began a quarter ago, at that quarter's rate
    return {"year": y, "quarter": q, "rates": dict(read["rates"]), "kvp_months": read.get("kvp_months"), "frb_nsc": nsc, "frb": half}


def _epf_now() -> dict:
    from . import money_networth as N
    m = re.search(r"FY (\d{4})-\d\d", N.EPF_RATE_NOTE)
    return {"rate": N.EPF_RATE, "fy": int(m.group(1)) if m else 0}


def _epf_put(v: dict) -> None:
    from . import money_networth as N
    N.EPF_RATE = float(v["rate"])
    N.EPF_RATE_NOTE = f"{N.EPF_RATE:g}%, the EPF rate declared for FY {fy_label(v['fy'])}"


def fy_label(fy: int) -> str:
    return f"{fy}-{str(fy + 1)[2:]}"


def _sec_now() -> dict:
    from .engine import costs as C
    return {"rate": round(C.US_SEC_FEE * 1e6, 2)}


def _sec_put(v: dict) -> None:
    from .engine import costs as C
    C.US_SEC_FEE = float(v["rate"]) / 1e6


ITEMS: dict[str, dict] = {
    # source id in rules_watch -> how the value is read from the code, checked, put in place and shown
    "small_savings": {"now": _small_now, "ok": _small_ok, "put": _small_put, "show": _small_show, "tell": "small savings rates, the PPF rate in Net worth and the RBI floating bond's rate"},
    "epf": {"now": _epf_now, "ok": lambda v: 5 <= float(v["rate"]) <= 12 and v["fy"] >= _epf_now()["fy"], "put": _epf_put,
            "show": lambda v: f"{v['rate']:g}% for FY {fy_label(v['fy'])}", "tell": "EPF growth in Net worth"},
    "sec_fee": {"now": _sec_now, "ok": lambda v: 0 <= float(v["rate"]) <= 100, "put": _sec_put, "show": lambda v: f"{v['rate']:g}",
                "tell": "US trading costs in backtests and paper trading"},
}


# ---------- stored ----------
def _stored() -> dict:
    got = db.json_value(db.get_setting(KEY), {})
    return got if isinstance(got, dict) else {}


def _remember() -> None:
    """The typed values, once, before anything replaces them."""
    if _typed:
        return
    from . import fixed_income as F, money_networth as N
    for k, item in ITEMS.items():
        _typed[k] = item["now"]()
    _typed["small_savings"]["doc"] = copy.deepcopy(F.SMALL_SAVINGS)
    _typed["epf"]["note"], _typed["small_savings"]["note"] = N.EPF_RATE_NOTE, N.PPF_RATE_NOTE


def _plain(v: dict) -> dict:
    return {k: x for k, x in v.items() if k not in ("doc", "note")}


def _back(k: str) -> None:
    """The typed value in place again."""
    from . import money_networth as N
    ITEMS[k]["put"](_plain(_typed[k]))
    if k == "small_savings":
        N.PPF_RATE_NOTE = _typed[k]["note"]
    if k == "epf":
        N.EPF_RATE_NOTE = _typed[k]["note"]


def apply_stored(day: date | None = None) -> list[str]:
    """Put every stored value in place (at start, each day, and after a change). One whose typed value has been changed by a release since
    is dropped: the code's newer one wins. One with a first day (`from`) still ahead waits for it. Returns the ids in use."""
    day = (day or datetime.now(IST).date()).isoformat()
    used = []
    with _lock:
        _remember()
        st = _stored()
        for k in list(st):
            e = st[k]
            if k not in ITEMS or not isinstance(e, dict) or json.dumps(e.get("typed"), sort_keys=True) != json.dumps(_plain(_typed[k]), sort_keys=True):
                st.pop(k)
                db.set_setting(KEY, json.dumps(st))
                continue
            if (e.get("from") or "") > day:
                continue
            try:
                ITEMS[k]["put"](e["value"])
                used.append(k)
            except Exception as err:                      # a stored value that can't be used leaves the typed one
                print("owner rates:", k, "couldn't be applied:", str(err)[:120])
                _back(k)
    return used


def use(k: str, value: dict, by: str = "", frm: str | None = None) -> dict:
    """Take up a value the owner approved. ValueError when it isn't one this item can use."""
    if k not in ITEMS or not isinstance(value, dict):
        raise ValueError("That value can't be used from here; it is changed in the code.")
    with _lock:
        _remember()
        try:
            good = ITEMS[k]["ok"](value)
        except (KeyError, TypeError, ValueError):
            good = False
        if not good:
            raise ValueError("That value doesn't look right, so it wasn't used.")
        st = _stored()
        st[k] = {"value": value, "typed": _plain(_typed[k]), "was": ITEMS[k]["show"](ITEMS[k]["now"]()), "from": frm,
                 "at": datetime.now(timezone.utc).isoformat(timespec="minutes"), "by": by[:80]}
        db.set_setting(KEY, json.dumps(st))
        apply_stored()
        return st[k]


def go_back(k: str) -> bool:
    """Drop a stored value: the typed one is used again."""
    with _lock:
        _remember()
        st = _stored()
        if st.pop(k, None) is None:
            return False
        db.set_setting(KEY, json.dumps(st))
        _back(k)
        return True


def in_use() -> dict[str, dict]:
    """{source id: {"shown", "was", "at", "auto", "from"}} for Admin."""
    out = {}
    for k, e in _stored().items():
        if k in ITEMS and isinstance(e, dict):
            try:
                out[k] = {"shown": ITEMS[k]["show"](e["value"]), "was": e.get("was"), "at": e.get("at"), "auto": e.get("by") == AUTO, "from": e.get("from")}
            except (KeyError, TypeError):
                continue
    return out


AUTO = "auto"


def same_rates(value: dict) -> bool:
    """The next quarter with every rate as it is, the bond's too: nothing anyone sees changes but the dates."""
    now = _small_now()
    return (value["rates"] == now["rates"] and value["frb_nsc"] == now["frb_nsc"] and value.get("kvp_months") == now["kvp_months"]
            and (value["year"], value["quarter"]) > (now["year"], now["quarter"]))


def fees() -> dict:
    """What a backtest worker needs (its own process reads the typed values): {} when nothing is replaced."""
    from .engine import costs as C
    return {"US_SEC_FEE": C.US_SEC_FEE} if "sec_fee" in _typed and round(C.US_SEC_FEE * 1e6, 2) != _typed["sec_fee"]["rate"] else {}


def put_fees(values: dict | None) -> None:
    """In a worker: the server's fee rates in place of the typed ones."""
    from .engine import costs as C
    if values and isinstance(values.get("US_SEC_FEE"), float):
        C.US_SEC_FEE = values["US_SEC_FEE"]


def reset() -> None:
    """The typed values back and nothing remembered (tests)."""
    with _lock:
        for k in list(_typed):
            _back(k)
        _typed.clear()


# ---------- reading the official pages ----------
_ROWS = {"posb": r"Savings\s+Account", "td1": r"1\s*Year\s+Time\s+Deposit", "td2": r"2\s*Year\s+Time\s+Deposit", "td3": r"3\s*Year\s+Time\s+Deposit",
         "td5": r"5\s*Year\s+Time\s+Deposit", "rd5": r"5\s*Year\s+Recurring\s+Deposit", "scss": r"Senior\s+Citizens?'?\s+Savings\s+Scheme",
         "mis": r"Monthly\s+Income\s+Account", "nsc": r"5\s*Year\s+National\s+Savings\s+Certificate", "ppf": r"Public\s+Provident\s+Fund",
         "ssy": r"Sukanya\s+Samriddhi\s+Account(?:\s+Scheme)?", "kvp": r"Kisan\s+Vikas\s+Patra"}


def read_small_savings(text: str) -> dict:
    """{"year", "quarter", "rates", "kvp_months", "before"} of the newest quarter in the National Savings Institute's table: financial years
    across ("2025- 2026 2026- 2027"), a rate for each quarter so far under them, a row for each scheme. The newest table is the first.
    `text`: the page without its tags. ValueError unless every scheme has the same number of quarters: a half-filled table is no answer."""
    m = re.search(r"((?:20\d\d\s*-\s*20\d\d\s+){1,4})(?:(?:April\s*-\s*June|July\s*-\s*Sep\w*|Oct\w*\s*-\s*Dec\w*|Jan\w*\s*-\s*Mar\w*)\s+){4,16}", text, re.I)
    if not m:
        raise ValueError("No table of quarterly rates found on the page.")
    first = int(re.match(r"20\d\d", m.group(1)).group(0))
    years = len(re.findall(r"20\d\d\s*-\s*20\d\d", m.group(1)))
    end = re.search(r"w\.\s*e\.\s*f\.", text[m.end():], re.I)
    body = text[m.end():m.end() + end.start()] if end else text[m.end():m.end() + 4000]
    got: dict[str, list[float]] = {}
    months = None
    num = r"\s*(\d{1,2}(?:\.\d{1,2})?)(?![\d.])(?!\s*Year)"
    for key, rx in _ROWS.items():
        at = re.search(rx, body, re.I)
        if not at:
            raise ValueError(f"The page's table has no row for {SHORT[key]}.")
        rest = body[at.end():]
        vals = []
        one = re.compile(num + (r"\s*(?:\([^()]*?(\d{2,3})\s*months?\s*\))?" if key == "kvp" else ""), re.I)
        while (hit := one.match(rest)):
            vals.append(float(hit.group(1)))
            if key == "kvp" and hit.group(2):
                months = int(hit.group(2))
            rest = rest[hit.end():]
        got[key] = vals
    n = {len(v) for v in got.values()}
    if len(n) != 1 or not 0 < (count := n.pop()) <= years * 4:
        raise ValueError("The page's table isn't filled the same way for every scheme.")
    fy, i = first + (count - 1) // 4, (count - 1) % 4
    year, quarter = (fy, i + 2) if i < 3 else (fy + 1, 1)
    out = {"year": year, "quarter": quarter, "rates": {k: got[k][-1] for k in SCHEMES}, "kvp_months": months,
           "before": {k: got[k][-2] for k in SCHEMES} if count > 1 else None}
    if not all(2 <= v <= 15 for v in out["rates"].values()):
        raise ValueError("A rate on the page is outside anything a scheme has paid.")
    return out


EPF_OUTLETS = 3                     # this many different outlets must name the same rate for the same year


def read_epf(items: list[dict]) -> dict:
    """{"rate", "fy"} from recent headlines about the EPF rate: the provident fund's own site turns a server away and its rate comes in a
    press release once a year, so the newest year for which EPF_OUTLETS different outlets name one and the same rate. ValueError without."""
    if not items:
        raise ValueError("No news about the EPF rate could be read.")
    seen: dict[tuple[int, float], set] = {}
    for x in items:
        h = str(x.get("headline") or "")
        if not re.search(r"\b(EPF|EPFO|provident fund|PF)\b", h, re.I) or re.search(r"\b(may|likely|expected|could|seeks?|demand|proposes?|hike\?)\b|\?", h, re.I):
            continue
        fy, rate = re.search(r"\b(20\d\d)\s*[-–]\s*(?:20)?(\d\d)\b", h), re.findall(r"(?<![\d.])(\d{1,2}\.\d{1,2})\s*(?:%|per\s?cent)", h, re.I)
        if not fy or (int(fy.group(1)) + 1) % 100 != int(fy.group(2)) or len(set(rate)) != 1 or not 5 <= float(rate[0]) <= 12:
            continue
        seen.setdefault((int(fy.group(1)), float(rate[0])), set()).add(str(x.get("source") or "").lower())
    sure = [k for k, who in seen.items() if len(who) >= EPF_OUTLETS]
    if not sure:
        return {}                                       # nothing declared in the news of the month: as most of the year
    fy = max(k[0] for k in sure)
    top = [k for k in sure if k[0] == fy]
    if len(top) != 1:
        raise ValueError(f"The news names more than one EPF rate for FY {fy_label(fy)}.")
    return {"rate": top[0][1], "fy": fy}


def read_finra(text: str) -> dict[str, list[float]]:
    """{year: [dollars a share, most a trade]} for shares, from FINRA's own fee schedule."""
    m = re.search(r"Trading Activity Fee\s+Security Type\s+((?:20\d\d\s+){2,8})Covered Equity Security\s+(.*?)\s+Options\b", text, re.I | re.S)
    if not m:
        raise ValueError("No trading activity fee table found on the page.")
    years = m.group(1).split()
    vals = re.findall(r"\$(0\.\d+)\s+per share\s+\(up to \$(\d+(?:\.\d+)?)\s+max", m.group(2), re.I)
    if len(vals) != len(years):
        raise ValueError("FINRA's table isn't filled for every year.")
    return {y: [float(a), float(b)] for y, (a, b) in zip(years, vals)}


