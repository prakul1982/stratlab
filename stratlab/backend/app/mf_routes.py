"""The routes of mutual fund schemes (feat207mf): the funds list, one fund's page, a company's "funds that added or cut it"
block and Admin's view of the reads.

Plans (plans.py "mf_portfolios"): every plan sees the funds list, each fund's facts (category, AUM, TER, returns against the
benchmark and the category average, its plans' NAVs), the largest FREE_ROWS holdings of a fund, how
its money is split between shares, bonds, cash and the rest, and, on a company page, how
many funds read held it and changed it, with the FREE_ROWS largest. Basic and Pro see every holding with its change since
the month before and the funds that left it, and every fund on a company's block. The same split as Named holders: each
company's facts for everyone, the full lists for paid plans."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Depends, Query

from . import mf_nav_range as navs
from . import mf_portfolio as port
from . import mf_schemes as schemes
from . import pricing
from .admin import admin_profile
from .auth import current_profile
from .plans import FEATURE_PLAN, PLANS, allows, plan_of
from .responses import err, ok

FREE_ROWS = 5
FEATURE = "mf_portfolios"
SYMBOL = re.compile(r"^[A-Z0-9&\-]{1,20}$")
FUND_ID = re.compile(r"^[a-z0-9-]{1,100}$")

_isin_of = {"fn": lambda symbol: None, "symbol_of": lambda isin: None}


def setup(isin_of, symbol_of):
    """main.py hands in the exchange's ISIN list: NSE symbol -> ISIN, and ISIN -> NSE symbol."""
    _isin_of["fn"], _isin_of["symbol_of"] = isin_of, symbol_of


def _full(profile: dict) -> bool:
    return allows(plan_of(profile), FEATURE)


def _rate() -> dict | None:
    """Rupees a dollar, for the "about $" beside each rupee figure."""
    try:
        return pricing.usd_inr()
    except Exception:
        return None


def _plan_name() -> str:
    return PLANS[FEATURE_PLAN[FEATURE]]["name"]


router = APIRouter(tags=["invest"])


@router.get("/invest/funds")
def funds_list(q: str = Query("", max_length=80), sub: str = Query("", max_length=80), house: str = Query("", max_length=80), risk: str = Query("", max_length=40),
               size: str = Query("", max_length=8), against: str = Query("", max_length=8), years: str = Query("5", max_length=2), sort: str = Query("aum", max_length=8),
               desc: bool | None = None, offset: int = Query(0, ge=0, le=20000), aum_min: float | None = None, aum_max: float | None = None,
               gap_min: float | None = None, gap_max: float | None = None, ret_min: float | None = None, ret_max: float | None = None, profile=Depends(current_profile)):
    """Mutual funds by SEBI sub-category or name, fund house, riskometer, size, return and place against the benchmark (each between any two figures), largest first or sorted by a figure:
    category, AUM, returns against the benchmark (everyone)."""
    got = schemes.search(q, sub, house=house, risk=risk, size=size, against=against, years=years, sort=sort, desc=desc, offset=offset,
                         aum=(aum_min, aum_max), gap=(gap_min, gap_max), ret=(ret_min, ret_max))
    port.start()
    return ok({**got, "coverage": port.coverage(), "usd_inr": _rate()})


@router.get("/invest/funds/{fid}")
def fund_page(fid: str, month: str = Query("", max_length=10), profile=Depends(current_profile)):
    """One fund: its facts and plans (everyone), and the stocks it holds from its house's monthly portfolio: the largest
    FREE_ROWS on every plan, every holding with the month's change on Basic and Pro. "book" is everything else that file gives:
    each instrument group's share and the scheme's own facts for everyone, the lines and positions on Basic and Pro. `month` is an
    earlier month-end that is stored ("months" lists them); one that isn't gives the latest."""
    if not FUND_ID.match(fid or ""):
        err(400, "bad_fund", "That isn't a fund's address.")
    if month and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", month):
        err(400, "bad_month", "That isn't a month's end.")
    v = schemes.view(fid)
    if v is None:
        if schemes.reading():
            err(503, "funds_reading", "The fund lists are being read for the first time. Try again in a minute.")
        err(404, "no_fund", "No open-ended fund by that name in AMFI's lists.")
    port.start()
    full = _full(profile)
    f = schemes.funds()["by_id"][fid]
    h = port.fund_holdings(f["key"], month or None) or port.fund_holdings(f["key"])
    b = port.fund_book(f["key"], h["month"] if h else month or None) or (None if h else port.fund_book(f["key"]))
    months = port.months_with(f["key"], b)
    symbol_of = _isin_of["symbol_of"]
    src = (h or b or {}).get("source")
    if h and b and b.get("url") and b["month"] == h["month"]:
        h["url"] = b["url"]                    # a house with one file a scheme: this fund's own
    files = port.fund_files(src, f["key"], (h or b or {}).get("url")) if src else []
    if h:
        for r in h["rows"] + h["exited"]:
            r["symbol"] = symbol_of(r["isin"])
        h["total_rows"] = len(h["rows"])
        if not full:
            h["rows"] = [{k: r[k] for k in ("isin", "name", "industry", "pct", "symbol")} for r in h["rows"][:FREE_ROWS]]
            h["exited"], h["counts"] = [], None
    if b:
        b["total_lines"], b["total_positions"] = len(b["lines"]), len(b["positions"])
        if not full:
            b["lines"], b["positions"] = [], []
    return ok({**v, "holdings": h, "book": b, "months": months, "files": files, "page": port.SOURCES[src]["page"] if src else None, "coverage": port.coverage(), "full": full, "plan_name": _plan_name(), "free_rows": FREE_ROWS,
               "usd_inr": _rate()})


@router.get("/invest/funds/{fid}/same-shares")
def fund_same_shares(fid: str, profile=Depends(current_profile)):
    """The funds that hold the same companies as this one, by how much of the two is the same: the FREE_ROWS closest for everyone, all on Basic and Pro."""
    f = schemes.funds()["by_id"].get(fid) if FUND_ID.match(fid or "") else None
    if f is None:
        err(404, "no_fund", "No open-ended fund by that name in AMFI's lists.")
    port.start()
    got, full = port.same_shares(f["key"]), _full(profile)
    out = {"available": got is not None, **(got or {"rows": []}), "total_rows": len(got["rows"]) if got else 0, "full": full, "plan_name": _plan_name(), "free_rows": FREE_ROWS, "coverage": port.coverage()}
    if not full:
        out["rows"] = out["rows"][:FREE_ROWS]
    return ok(out)


@router.get("/invest/funds/{fid}/nav")
def fund_nav(fid: str, code: str = Query("", max_length=12), start: str = Query("", max_length=10), end: str = Query("", max_length=10), _=Depends(current_profile)):
    """One plan's daily NAVs between two days, for the return line (everyone): read from AMFI's public history the first time any page asks
    for those days, in the background ("reading" until then), and kept."""
    f = schemes.funds()["by_id"].get(fid) if FUND_ID.match(fid or "") else None
    if f is None:
        err(404, "no_fund", "No open-ended fund by that name in AMFI's lists.")
    plan = next((p for p in f["plans"] if str(p["code"]) == code), None)
    if plan is None:
        err(400, "bad_plan", "That isn't one of this fund's plans.")
    try:
        a, b = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        err(400, "bad_days", "Give both days as year-month-day.")
    if a >= b:
        err(400, "bad_days", "The first day has to be before the last one.")
    return ok(navs.between(code, a.isoformat(), b.isoformat(), plan.get("launch"), plan.get("date")))


@router.get("/research/fund-moves/{symbol}")
def fund_moves(symbol: str, profile=Depends(current_profile)):
    """A company on the funds read: which held it at their latest month-end, and which added, cut, are new or left it since
    the month before. The counts and the FREE_ROWS largest for everyone; every fund on Basic and Pro."""
    sym = str(symbol or "").strip().upper()
    if not SYMBOL.match(sym):
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    isin = _isin_of["fn"](sym)
    port.start()
    if not isin:
        return ok({"symbol": sym, "available": False, "rows": [], "coverage": port.coverage()})
    got = port.stock_view(isin)
    full = _full(profile)
    total = len(got["rows"])
    if not full:
        got["rows"] = [r for r in got["rows"] if r["qty"]][:FREE_ROWS]
    return ok({"symbol": sym, "isin": isin, "available": bool(total), **got, "total_rows": total, "full": full,
               "plan_name": _plan_name(), "free_rows": FREE_ROWS, "usd_inr": _rate()})


# ---------- admin ----------
admin_router = APIRouter(prefix="/admin/funds", tags=["admin"])


@admin_router.get("")
def admin_funds(_=Depends(admin_profile)):
    """How the fund reads went: AMFI's performance table and scheme list, and each house's monthly portfolios (months stored,
    schemes read, sheets not used and why)."""
    return {"schemes": schemes.status(), "check": schemes.check(), "portfolios": port.status()}


@admin_router.post("/read")
def admin_funds_read(_=Depends(admin_profile)):
    """Read AMFI's tables and every house's portfolio page now, in the background, whatever the age of what is stored."""
    a = schemes.start(force=True)
    b = port.start(force=True)
    if not a and not b:
        err(409, "busy", "A read is already running.")
    return {"started": True}
