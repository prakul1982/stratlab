"""The pages' side of concalls.py (the Calendar's "Earnings calls" tab) and groups.py (Invest's business groups)."""
from fastapi import APIRouter, Depends, Query

from . import concalls, groups, results, scan
from .auth import current_profile
from .plans import FEATURE_PLAN, PLANS, allows, plan_of
from .responses import err, ok

router = APIRouter(tags=["research"])


def _mine(uid: str, region: str) -> set[str]:
    """The person's stocks as the other calendar tabs count them: holdings, watchlist, notebooks and paper sessions."""
    return set(results.my_stocks(uid, region)) | {m["symbol"] for m in scan.watchlist_members(uid, region)}


def _kept(ctx, size: str, sector: str, index: str, fo: bool):
    """Whether a company meets the Calendar's size, sector, index and F&O choices, or None when none is set."""
    if not (size or sector or index or fo):
        return None
    sizes, sector, index = ctx.clean([x for x in size.split(",") if x][:4], sector, index[:20])
    return lambda symbol: ctx.passes(ctx.facts(symbol), sizes, sector, index, fo)


@router.get("/research/earnings-calls")
def earnings_calls(region: str = "IN", scope: str = "all", when: str = "upcoming", kind: str = "all", q: str = "",
                   offset: int = Query(0, ge=0, le=20000), size: str = "", sector: str = "", index: str = "", fo: bool = False,
                   start: str = Query("", max_length=10), end: str = Query("", max_length=10), profile=Depends(current_profile)):
    """Upcoming (or the last three weeks') earnings calls and meetings with analysts or investors, India from the companies'
    filings and the US from the results calendar, for every company or the person's own stocks. Stored; nothing is
    fetched from a source here. This week's calls, with their notice and webcast or dial-in link, on every plan; the full
    calendar (every week ahead, the calls held and what was filed after them, the filters) on earnings_calls' plan.
    `size`, `sector`, `index` and `fo` are the one Calendar's own filters (the same facts its results days are narrowed by); they work on every plan.
    `start` and `end` (web246): two days of the window, on the full calendar's plan."""
    region = "US" if region.upper() == "US" else "IN"
    if when not in ("upcoming", "past"):
        err(400, "bad_when", "Pick coming up or held.")
    if kind not in ("all", "call", "meet"):
        err(400, "bad_kind", "Pick earnings calls, analyst meets or both.")
    full = allows(plan_of(profile), "earnings_calls")
    if not full and (scope == "mine" or when == "past" or kind != "all" or q.strip() or start or end):
        err(402, "upgrade_required", f"The full earnings-call calendar (calls held, transcripts, filters and your stocks) is on the "
                                     f"{PLANS[FEATURE_PLAN['earnings_calls']]['name']} plan.")
    mine, ctx = _mine(profile["id"], region), results.Context(region)
    # site89b: a page of PAGE rows from `offset`; the page asks for the next as the reader nears the end of the list
    return ok({**concalls.view(region, "mine" if scope == "mine" else "all", mine, when, kind, q[:60], full=full, limit=concalls.PAGE, offset=offset,
                               keep=_kept(ctx, size, sector, index, fo), ctx=ctx, start=start, end=end),
               "mine_count": len(mine),
               "plan_needed": None if full else PLANS[FEATURE_PLAN["earnings_calls"]]["name"]})


def _own_days(full: bool, start: str, end: str) -> dict | None:
    """The groups' moves between two days the reader typed (Release 241, "Custom…"), from the stored daily closes; None without both days or the plan."""
    if not (full and start and end):
        return None
    from datetime import date

    from . import closes
    try:
        a, b = date.fromisoformat(start).isoformat(), date.fromisoformat(end).isoformat()
    except ValueError:
        err(400, "bad_days", "Give two days, the first and the last.")
    if a >= b:
        err(400, "bad_days", "The first day has to be before the last one.")
    try:
        return groups.own_period(a, b)
    except closes.Unheld as e:
        err(400, "not_held", str(e))


@router.get("/invest/groups")
def business_groups(start: str = "", end: str = "", profile=Depends(current_profile)):
    """India's business groups that the promoters named in the companies' shareholding filings make out (groups.py),
    each with its listed companies' combined market value and the day's move; the longer moves on group_figures' plan."""
    full = allows(plan_of(profile), "group_figures")
    return ok({**groups.index_view(full, _own_days(full, start, end)), "plan_needed": None if full else PLANS[FEATURE_PLAN["group_figures"]]["name"]})


@router.get("/invest/groups/of/{symbol}")
def group_of(symbol: str, profile=Depends(current_profile)):
    """The business group a company belongs to, for a link on its page; {"group": None} when it is in none."""
    return ok({"group": groups.group_of(symbol.upper()[:20])})


@router.get("/invest/groups/{slug}/line")
def group_line(slug: str, profile=Depends(current_profile)):
    """The group's companies together against the NIFTY 500, day by day (groups.line); group_figures' plan."""
    if not allows(plan_of(profile), "group_figures"):
        err(402, "upgrade_required", f"The group's line against the NIFTY 500 is on the {PLANS[FEATURE_PLAN['group_figures']]['name']} plan.")
    got = groups.line(slug[:60])
    if got is None:
        err(404, "not_found", "That business group isn't one the shareholding filings make out.")
    return ok(got)


@router.get("/invest/groups/{slug}")
def business_group(slug: str, start: str = "", end: str = "", profile=Depends(current_profile)):
    """One business group: its listed companies with their last close, moves, market value and promoter holding, and
    the promoter names that tie them together. The members, their market value and the day's change on every plan; the
    longer changes, the promoter holding and the members' heatmap on group_figures' plan."""
    full = allows(plan_of(profile), "group_figures")
    got = groups.group_view(slug[:60], full, _own_days(full, start, end))
    if got is None:
        err(404, "not_found", "That business group isn't one the shareholding filings make out.")
    return ok({**got, "plan_needed": None if full else PLANS[FEATURE_PLAN["group_figures"]]["name"]})
