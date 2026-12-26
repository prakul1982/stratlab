"""The routes of mutual fund schemes (feat207mf): the funds list, one fund's page, a company's "funds that added or cut it"
block and Admin's view of the reads.

Plans (plans.py "mf_portfolios"): every plan sees the funds list, each fund's facts (category, AUM, TER, returns against the
benchmark and the category average, its plans' NAVs), the largest FREE_ROWS holdings of a fund and, on a company page, how
many funds read held it and changed it, with the FREE_ROWS largest. Basic and Pro see every holding with its change since
the month before and the funds that left it, and every fund on a company's block. The same split as Named holders: each
company's facts for everyone, the full lists for paid plans."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Query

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
def fund_page(fid: str, profile=Depends(current_profile)):
    """One fund: its facts and plans (everyone), and the stocks it holds from its house's monthly portfolio: the largest
    FREE_ROWS on every plan, every holding with the month's change on Basic and Pro."""
    if not FUND_ID.match(fid or ""):
        err(400, "bad_fund", "That isn't a fund's address.")
    v = schemes.view(fid)
    if v is None:
        if schemes.reading():
            err(503, "funds_reading", "The fund lists are being read for the first time. Try again in a minute.")
        err(404, "no_fund", "No open-ended fund by that name in AMFI's lists.")
    port.start()
    full = _full(profile)
    f = schemes.funds()["by_id"][fid]
    h = port.fund_holdings(f["key"])
    symbol_of = _isin_of["symbol_of"]
    if h:
        for r in h["rows"] + h["exited"]:
            r["symbol"] = symbol_of(r["isin"])
        h["total_rows"] = len(h["rows"])
        if not full:
            h["rows"] = [{k: r[k] for k in ("isin", "name", "industry", "pct", "symbol")} for r in h["rows"][:FREE_ROWS]]
            h["exited"], h["counts"] = [], None
    return ok({**v, "holdings": h, "coverage": port.coverage(), "full": full, "plan_name": _plan_name(), "free_rows": FREE_ROWS,
               "usd_inr": _rate()})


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
