"""/research API: company profiles, charts, quotes, market pulse, sector maps, comparisons,
AI reads and the watchlist. Every third-party call happens here on the server."""
import contextlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import db, usage_slots
from ..branding import public_research
from ..responses import err, safe
from ..ai_providers import AIBusy, AIError, ask_again
from ..auth import current_profile
from ..kite_service import IST
from ..plans import has_indicators
from . import ai as A
from . import grounding, key_facts
from . import mood as mood_mod
from .company import INDICES, Research, with_dividend_yield
from ..kite_service import ist_date
from .net import SourceError, answered, with_rate_wait

router = APIRouter(prefix="/research", tags=["research"])
hub: Research | None = None
_ai = (None, None)     # (gemini, anthropic) callables, set by setup()


def setup(research: Research, gemini, anthropic):
    global hub, _ai
    hub, _ai = research, (gemini, anthropic)


_mood: mood_mod.Mood | None = None


def mood_hub() -> mood_mod.Mood:
    """The Market pulse's tables and mood for the hub in use (one per process; see mood.py for what it keeps and costs)."""
    global _mood
    if _mood is None or _mood.hub is not hub:
        _mood = mood_mod.Mood(hub)
    return _mood


def ok(data) -> JSONResponse:
    return JSONResponse(content=safe(public_research(data)))


def region_of(region: str) -> str:
    r = region.upper()
    if r not in ("IN", "US"):
        err(400, "bad_region", "Research covers India (IN) and the US (US).")
    return r


def symbol_of(symbol: str, region: str | None = None) -> str:
    """A ticker checked, and as the app keeps it: with `region` "US", a share class with a dash (BRK.B -> BRK-B), so every
    source is asked for the one listing the canonical page shows (R13-001)."""
    s = symbol.strip().upper()
    if (region or "").upper() == "IN":
        from ..us_ticker import canon_in
        s = canon_in(s)                 # NSE:TCS, TCS.NS and TCS-EQ are TCS (RC5-010); the exchange's prefix has a colon the check below refuses
    # a letter or digit first (or ^ for an index): "..", "-x" and the like never reach a data source's address
    if not s or len(s) > 20 or not (s[0].isalnum() or s[0] == "^") or not all(ch.isalnum() or ch in "&-._^/" for ch in s):
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    from ..us_ticker import canon
    s = canon(region, s) if region else s
    if "/" in s:
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    if (region or "").upper() in ("US", "IN") and s[0] != "^":
        # an old ticker is its company as listed now (31 Dec 2026: PSKY's own page showed $8.9bn beside Skydance's $41bn), in India too (Release 266: ZOMATO's
        # page was Eternal's, and its parts asked the sources for ZOMATO, which has nothing any more)
        from .. import stock_pages
        s = stock_pages.current_symbol(region.upper(), s)
    return s


def source_call(fn):
    try:
        return fn()
    except SourceError as e:
        err(*answered(e), str(e))


def ai_cap(profile) -> int | None:
    """A person's daily cap on fresh AI reads (the Plans page and Account say it): none for the site's admins and for
    a Pro plan they pay for; RESEARCH_AI_PER_DAY a day (India's day) for Basic, Free's own (5: FREE-TIER) for Free, 60 for a Free
    account in its grace (plans.free_grace_until). The plan paid for, never the launch offer's Pro or a "View as" plan (R8O-002: a
    hidden 60 a day stopped the owner's market mood and company reads while Plans said Pro was unlimited)."""
    from .. import admin
    if admin.is_admin(profile):
        return None
    return paid_limit(profile, "ai")


def paid_limit(profile, which: str) -> int | None:
    """A daily AI cap ("ai": fresh reads, "search": the search box's answers) of the plan the person pays for, with Free's grace."""
    from ..plans import ai_reads_per_day, effective_plan, search_ai_per_day
    paid = profile.get("_paid_plan") or effective_plan(profile)
    who = {**profile, "_plan": paid} if paid in ("free", "basic", "pro") else paid
    return ai_reads_per_day(who) if which == "ai" else search_ai_per_day(who)


def search_cap(profile) -> int | None:
    """The search box's AI answers (ideas, ask) a day: Free 10 (40 in the grace), Basic and Pro 40 (plans.PLANS search_ai_per_day)."""
    return paid_limit(profile, "search")


def ai_auto_counts(profile) -> bool:
    """Whether a company read written as a company page opens counts against the person's cap: only for an account
    that pays for no plan (the abuse guard); a read already written for that company today never counts for anyone."""
    from ..plans import effective_plan
    return ai_cap(profile) is not None and (profile.get("_paid_plan") or effective_plan(profile)) == "free"


def ai_day_start() -> str:
    """The start of today in India: the cap is "a day" as the message says, and comes back at midnight IST."""
    return datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def ai_reads_today(profile) -> int:
    return db.count_usage(profile["id"], "research_ai", ai_day_start())


LIMIT_CODE = "research_ai_limit"


SEARCH_KIND = "search_ai"


def read_slot(profile, limit: int | None, kind: str = "research_ai"):
    """Holds one of the person's fresh AI reads while it's written, so parallel requests can't all pass the cap before
    any is counted. Record the usage inside the block; a read that fails leaves the cap untouched. No cap, no hold."""
    if limit is None:
        return contextlib.nullcontext()
    def check(held):
        if db.count_usage(profile["id"], kind, ai_day_start()) + held >= limit:
            if kind == SEARCH_KIND:
                err(429, "search_ai_limit", f"You've used today's {limit} AI answers in the search box. "
                    "The count starts again at midnight India time." + more_words(profile, "search"))
            err(429, LIMIT_CODE, limit_words(limit) + more_words(profile, "ai"))
    return usage_slots.hold(profile["id"], kind, check)


def more_words(profile, which: str) -> str:
    """FREE-TIER: what the next plan gives, after a daily AI cap's words, for a Free account (" Basic gives 60 a day."); "" otherwise."""
    from ..plans import effective_plan
    try:
        if (profile.get("_paid_plan") or effective_plan(profile)) != "free":
            return ""
        cap = paid_limit({**profile, "_paid_plan": "basic", "_plan": "basic"}, which)
    except Exception:
        return ""
    return f" Basic gives {cap} a day." if cap else ""


def limit_words(limit: int) -> str:
    return (f"You've used today's {limit} fresh AI reads on your plan. Reads already written for a company or the market "
            "still open, and the count starts again at midnight India time.")


_building: dict[str, threading.Lock] = {}
_building_lock = threading.Lock()


def _drop_finished_builds() -> None:
    """Forget the builds that are over; one still running keeps its lock, so a second request waits for it instead of
    starting its own. Called with `_building_lock` held."""
    for k in [k for k, one in _building.items() if not one.locked()]:
        del _building[k]


def ai_call(profile, kind: str, key: tuple, ttl: float, refresh: bool, build, counted: bool = True, min_age: float = 0,
            kind_used: str = "research_ai", cap: int | None = None, gated: bool = False, wait_for_other: bool = True):
    """Serve an AI read from the shared cache (every user's, one read per company or market per key), or build it.
    `counted`: a fresh build counts against the person's daily cap and is refused past it; False for reads shared by
    everyone (the market mood) and a company read written as its page opens on a paid plan, which neither count nor are
    refused. `min_age`: a refresh of a shared read younger than this is the read already written (one person's "Ask
    again" can't make everyone's read be written over and over). `kind_used`, `cap`: count under another usage kind with
    its own daily cap (the search box's), instead of the company reads' ones.

    R19: a read is kept in the shared store and served to everyone until someone presses Refresh. A Refresh of a read written within the
    guard window (min_age, else computed.DEFAULT_GUARD) or past the person's refreshes for the day gives the stored read with
    "refresh_state" "fresh" or "capped"; one that fails gives the stored read with "failed" (never an error while there is a read);
    one that is written replaces the read for everyone ("done"). `gated`: the caller already passed computed.refresh_gate.
    `wait_for_other` False: while someone else's request is writing the same read, answer at once with ai_busy ("being written") instead of
    holding this request until it is done (LIVE9A-008: Mood's headlines card said "Still loading…" for 20 minutes behind another read)."""
    from .. import computed
    if not refresh and A.peek(kind, key):
        return A.cached(kind, key, ttl, False, build)[0]
    old = A.get(kind, key) if refresh else None
    if old is not None and not gated:
        # the guard window only: a counted read's cap is held where it is written (read_slot), so a Refresh is one fresh AI read (LIVE7B-002)
        state = computed.refresh_gate(profile, "ai:" + kind, float(old.get("generated_at") or 0) or None, guard=min_age or None, capped=False,
                                     plan_held=counted and kind_used == "research_ai")    # FREE-TIER: no Refresh on Free
        if state != "go":
            return {**old, "refresh_state": state}
    by = computed.plan_word(profile) if refresh else None
    k = repr((kind, key))
    with _building_lock:
        one = _building.setdefault(k, threading.Lock())
    try:
        with read_slot(profile, (cap if kind_used != "research_ai" else ai_cap(profile)) if counted else None, kind_used):
            try:
                if not wait_for_other and one.locked() and not A.peek(kind, key):
                    raise AIBusy("The read is being written now. It fills in here in a moment.")
                with one:                     # two people opening the same company at once: one read, written once
                    if not refresh and A.peek(kind, key):
                        return A.cached(kind, key, ttl, False, build)[0]
                    with ask_again() if refresh else contextlib.nullcontext():
                        out, fresh = A.cached(kind, key, ttl, refresh, build, by=by)
            except AIBusy as e:
                if old is not None:
                    return {**old, "refresh_state": "failed"}
                err(503, "ai_busy", str(e))
            except AIError as e:          # there's no idea to rephrase on a research page: the reader can only try again
                if old is not None:
                    return {**old, "refresh_state": "failed"}
                err(422, "ai_failed", str(e).replace("Try rephrasing the idea.", "Press Refresh to try again."))
            finally:
                with _building_lock:
                    if len(_building) > 2000:
                        _drop_finished_builds()
            if fresh and counted:
                db.add_usage(profile["id"], kind_used)
    except HTTPException:
        if old is not None:                # past the day's AI cap: the stored read stays, with its date
            return {**old, "refresh_state": "capped"}
        raise
    return {**out, "refresh_state": "done"} if refresh and fresh else out


# ---------- data ----------
@router.get("/search")
def search(q: str = "", region: str = "IN", profile=Depends(current_profile)):
    r = region_of(region)
    from ..us_ticker import CLASS, canon
    q = q[:40]
    if r == "US" and CLASS.match(q.strip().upper()):       # "BRK.B" finds BRK-B (R13-001)
        q = canon(r, q)
    return ok(source_call(lambda: hub.search(q, r)))


def prices_as_of(c: dict, region: str | None = None, now: datetime | None = None) -> str | None:
    """When a company page's price is from: the time of the quote's last trade (the exchange's own stamp), never the
    moment of asking. A quote without one has no "as of": the page says its time is unknown (review 5c: a price from
    the fundamentals page, hours or days old, was dated "now").

    With the `region`, once the session has closed a last trade in its final half hour (or the close's own stamp a few
    minutes after) is the close, so every page of a closed session says the same time (DD-023: "15:28 IST" on most
    stocks, "15:30" on the day's IPOs)."""
    now = now or datetime.now(timezone.utc)
    at = (c.get("quote") or {}).get("at")
    try:
        t = datetime.fromisoformat(at.replace("Z", "+00:00")) if isinstance(at, str) else None
    except ValueError:
        t = None
    if t is None:
        return None
    t = t if t.tzinfo else t.replace(tzinfo=IST)
    if region:
        from zoneinfo import ZoneInfo
        from ..data.markets import BY_ID
        from ..stock_pages import close_of
        tz = ZoneInfo((BY_ID.get(region) or {}).get("tz") or "UTC")
        day = t.astimezone(tz).date()
        hm = close_of(region, day)
        if hm:
            close = datetime.combine(day, datetime.strptime(hm, "%H:%M").time(), tz)
            if close <= now and not market_open(region, now) and close - timedelta(minutes=30) <= t <= close + timedelta(minutes=5):
                t = close
    return min(t, now).isoformat(timespec="minutes")


def quote_day(region: str, c: dict) -> str | None:
    """The trading day (in the market's zone) of the page's price, from its last trade's time; None when the quote has no
    time. With it the page says "today" only of today's price, never of an earlier session's while the market trades."""
    from .company import session_day
    return session_day((c.get("quote") or {}).get("at"), region)


def market_open(region: str, now: datetime | None = None) -> bool:
    """Whether the company's market is trading now (its hours, on one of its trading days): out of hours the price is
    the last close and the page says so, instead of calling a standing price "today's"."""
    from .company import market_open as is_open
    return is_open(region, now)


def price_phase(region: str, c: dict, now: datetime | None = None) -> str | None:
    """"pre_open" when an Indian page's price is today's pre-open price, read between 09:00 and 09:15 IST, before the
    session's first trade: an indicative price, never the last close (R7T-004: "Last close ₹1,179.00 +1.00 on the day"
    at 09:13 IST beside an 8 Oct close of ₹1,178.00); None otherwise."""
    from .company import market_today, session_day
    from ..data.calendar import is_trading_day
    if region != "IN":
        # a US price read between the 16:00 close and its settle point is the day's last prints, not yet its close: the
        # header says "Latest, closing prints still settling" until then, never "Last close" (R13-005)
        from .. import stock_pages
        day = stock_pages.settling(region, now)
        at = (c.get("quote") or {}).get("at")
        return "settling" if day and (not at or session_day(at, region) == day) else None
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not is_trading_day("IN", local.date()) or not ("09:00" <= local.strftime("%H:%M") < "09:15"):
        return None
    at = (c.get("quote") or {}).get("at")
    return "pre_open" if session_day(at, "IN") == market_today("IN", now) else None


@router.get("/company/{region}/{symbol}")
def company(region: str, symbol: str, lean: bool = False, profile=Depends(current_profile)):
    """One company's page. `as_of` is when its prices were read, for the page's "as of" line; `market_open` whether
    its market is trading now (else the price is the last close). `lean`: without the news, the encyclopedia entry and
    the peers (marked `lazy`; /more brings them), so the price, header and tables don't wait on slow sources (R10O-009)."""
    r = region_of(region)
    s = symbol_of(symbol, r)
    c = page_figures(r, source_call(lambda: hub.company(r, s, lean=True) if lean else hub.company(r, s)))
    return ok({**c, "as_of": prices_as_of(c, r), "market_open": market_open(r), "phase": price_phase(r, c), "quote_day": quote_day(r, c),
               **what_line(r, s, c)})


def what_line(r: str, s: str, c: dict) -> dict:
    """{"what", "what_url"}: the company's line, and the encyclopedia entry's address when it is that entry's sentence."""
    from .. import what_it_does
    about = c.get("about") or {}
    got = what_it_does.said(r, c.get("symbol") or s, about.get("profile"), about.get("wiki"), c.get("name") or "")
    return {"what": got["text"] if got else None, "what_url": got["url"] if got else None}


@router.get("/company/{region}/{symbol}/more")
def company_more(region: str, symbol: str, profile=Depends(current_profile)):
    """What a lean company page left out: the company's news, its encyclopedia entry and its peers."""
    r = region_of(region)
    s = symbol_of(symbol, r)
    m = source_call(lambda: hub.company_more(r, s))
    return ok({**m, **what_line(r, s, {"about": {"wiki": m.get("wiki")}})})


def page_figures(region: str, c: dict) -> dict:
    """The company page's own figures, as the page and its AI read both use them: the dividend yield from the
    dividends listed on the page (R6O-008: Eni's 6.1% beside $1.87 of listed payments, TCS's AI read on another
    yield than the page's); a US company's market value, P/E and EPS on its public page's definitions (R7T-008); the
    52-week range checked against the price and taking in today's high and low (R7T-001, R7T-007)."""
    from .company import with_today_range
    # the public EPS first: the payout ratio is the dividends over the EPS TTM the page shows, not the source's (R29B-013: $8.72 vs $8.71)
    out = with_dividend_yield(with_filed_results(region, with_public_pe_in(region, with_filed_ratios(region, with_public_eps(region, with_page_close(region, c))))), stored_dividends(region, c["symbol"]), datetime.now(IST).date().isoformat(),
                              listed=_list_read(region, c["symbol"]))
    from .company import with_sector_panel, without_thin_ratios
    return without_other_accounts(region, without_thin_ratios(with_sector_panel(with_today_range(yoy_confirmed(region, per_share_checked(out))))))


def anothers_years(region: str, symbol: str) -> str:
    """Why a US company's filed years are not shown when they are another business's (sec.ANOTHERS_YEARS), by its stored public page; "" for any other."""
    if region != "US" or not callable(public_facts):
        return ""
    from .sec import ANOTHERS_YEARS
    try:
        why = str((public_facts("US", symbol) or {}).get("no_numbers") or "")
    except Exception:
        return ""
    return why if why.endswith(ANOTHERS_YEARS) else ""


PRICE_ITEMS = ("Beta", "1Y return", "Div yield")          # the key figures that come from the price and the payments, not from the accounts


def without_other_accounts(region: str, c: dict) -> dict:
    """Release 264 (HOS, KPLT, ALOY, RTB, OPNW): a US company whose filed years are another business's, by its public page (sec.ANOTHERS_YEARS), shows no
    margin, ratio, growth, result or trend of them here either: the quote source works those out from the same old years."""
    why = anothers_years(region, c["symbol"])
    if not why:
        return c
    groups = [{**g, "items": [i for i in g["items"] if i["label"] in PRICE_ITEMS]} for g in c.get("metrics") or []]
    return {**c, "market_cap": None, "margins": dict.fromkeys(c.get("margins") or {}), "metrics": [g for g in groups if g["items"]], "trend": None, "earnings": [], "no_figures": why}


CLOSE_DAYS = 6               # a public page's close stands in for a quote that couldn't be read for at most this many days


def with_page_close(region: str, c: dict) -> dict:
    """Release 228 (NVIDIA, 25 Dec 2026, a minute after a restart: "there is no current price for this share", one quote read that failed): a US page
    whose quote gave no price shows its public page's own last close, with its day. Never for a share that hardly trades (WBHC: a print is no price)."""
    from datetime import date
    from zoneinfo import ZoneInfo

    from .net import num
    if region != "US" or num((c.get("quote") or {}).get("price")) or not callable(public_facts):
        return c
    try:
        f = public_facts("US", c["symbol"]) or {}
        day = date.fromisoformat(str(f.get("price_at"))[:10])
    except Exception:
        return c
    p = num(f.get("price"))
    if not p or p <= 0 or f.get("price_basis") != "close" or f.get("thin_trading") or f.get("price_flat") or not 0 <= (datetime.now(IST).date() - day).days <= CLOSE_DAYS:
        return c
    at = datetime(day.year, day.month, day.day, 16, tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc).isoformat()
    return {**c, "quote": {"price": p, "prev_close": None, "change": None, "change_pct": None, "high": None, "low": None, "at": at}}


LARGE_CAP_USD = 10e9          # acc113 (LIVE20-006): a company this large (in dollars) doesn't double its revenue in a year without an annual report saying so
LARGE_CAP_INR = 80_000e7      # ...₹ 80,000 crore, the same size in rupees
YOY_BIG = 50.0                # a last-twelve-months revenue growth beyond this (%) in a large company needs the annual figures to confirm it


def yoy_confirmed(region: str, c: dict) -> dict:
    """(acc113, LIVE20-006: JPM's "Revenue YoY +109%", the source's last twelve months' gross interest income against the twelve before's net
    revenue) a large company's last-twelve-months revenue growth beyond YOY_BIG % is shown only when its latest full year's revenue growth, from
    its stored filings, points the same way and is at least half as large; with no such confirmation it is left out of the page and the AI read."""
    from .net import num
    item = _metric(c, "Revenue YoY")
    v = num((item or {}).get("value"))
    cap = num(c.get("market_cap"))
    if v is None or abs(v) <= YOY_BIG or not cap or cap < (LARGE_CAP_INR if region == "IN" else LARGE_CAP_USD):
        return c
    try:
        f = public_facts(region, c["symbol"]) if callable(public_facts) else None
    except Exception:
        f = None
    yrs = [y for y in (f or {}).get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").upper() != "TTM"]
    a, b = (num(yrs[-1].get("sales")), num(yrs[-2].get("sales"))) if len(yrs) >= 2 else (None, None)
    annual = (a / b - 1) * 100 if a is not None and b and b > 0 else None
    if annual is not None and annual * v > 0 and abs(annual) >= abs(v) / 2:
        return c
    return _drop_metric(c, "Revenue YoY")


corp_sources = None      # the corporate actions job's sources (set by main), for a US company's dividends
public_facts = None      # (region, symbol) -> the stored public page's facts or None (set by main), never building one
build_page = None       # r58: (region, symbol) -> the company's page facts, built within the pages' per-minute ration (set by main), for a theme's data gaps
filed_numbers = None     # symbol -> the company's numbers read from its filings (set by main; kept six hours), for a page stored before they were kept


def _metric(c: dict, label: str):
    return next((i for g in c.get("metrics") or [] for i in g["items"] if i["label"] == label), None)


def _drop_metric(c: dict, label: str) -> dict:
    groups = [{**g, "items": [i for i in g["items"] if i["label"] != label]} for g in c.get("metrics") or []]
    return {**c, "metrics": [g for g in groups if g["items"]]}


def _put_metric(c: dict, label: str, value, note: str | None, group: str = "Valuation", unit: str = "x") -> dict:
    """The page with a Key numbers item set (added to its group when the page had none)."""
    from .company import _set_metric
    if _metric(c, label):
        return _set_metric(c, label, value, note)
    groups = [dict(g) for g in c.get("metrics") or []]
    item = {"label": label, "value": value, "unit": unit, **({"note": note} if note else {})}
    for g in groups:
        if g["title"] == group:
            g["items"] = [item, *g["items"]]
            break
    else:
        groups.insert(0, {"title": group, "items": [item]})
    return {**c, "metrics": groups}


YEARLY = "from its filings, as in its full analysis"


def with_filed_ratios(region: str, c: dict) -> dict:
    """rel225 (the analyst's F4 to F6 and F18): a US page's ratios from the company's own filed figures, the ones its full analysis, peers and public page
    print, in place of the market data's, which are worked out on other lines: Microsoft's interest cover 892 against 55.4 from its filings, JPMorgan's
    revenue growth 3.4% a year against 12.3% (its revenue net of interest paid), its price to sales 2.9 against 4.1, NVIDIA's cover 75.7 against
    547. Each says its period. The market data's own interest cover, return on equity and (for a lender) revenue figures are never shown beside
    filings that give none. Unchanged without a stored public page."""
    if region != "US" or not callable(public_facts):
        return c
    try:
        f = public_facts("US", c["symbol"]) or {}
    except Exception:
        return c
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"]
    if not years:
        return c
    from .net import num
    from .. import stock_pages
    out, year = c, f"Year to {years[-1].get('year')}"
    stale = stock_pages.figures_stale(f)

    def put(label: str, value, note: str, group: str, unit: str = "x", keep: bool = False, period: str | None = None):
        nonlocal out
        if value is not None and not stale:
            out = _put_metric(out, label, value, note, group, unit)
            if period:                         # the figure's own: a year's return on equity was still marked "Last 12 months", the market data's
                out = {**out, "metrics": [{**g, "items": [{**i, "period": period} if i["label"] == label else i for i in g["items"]]} for g in out["metrics"]]}
        elif not keep:
            out = _drop_metric(out, label)
    if not f.get("no_interest"):               # (with none in its latest annual report the page says so: with_filed_results)
        cover = num(f.get("interest_cover"))
        put("Interest coverage", round(cover, 1) if cover else None, f"{year}: profit before tax and interest over the interest, {YEARLY}", "Financial health", period=year)
    put("ROE", stock_pages.shown_roe(f), f"{year}: net profit over the average of the two year-ends' equity, {YEARLY}", "Profitability", "%", period=year)
    g = f.get("growth") or {}
    lender = bool(f.get("bank") or c.get("bank"))
    what = "revenue net of interest paid" if lender else "revenue"
    for label, k, n in (("Revenue 3Y", "sales_cagr_3y", 3), ("Revenue 5Y", "sales_cagr_5y", 5)):
        v = num(g.get(k))
        put(label, round(v, 1) if v is not None else None, f"A year over {n} years to {years[-1].get('year')}: {what}, {YEARLY}", "Growth", "%±", keep=not lender)
    qs = [num(q.get("sales")) for q in f.get("quarters") or [] if isinstance(q, dict)]
    names = [str(q.get("quarter") or "") for q in f.get("quarters") or [] if isinstance(q, dict)]
    whole = len(qs) >= 4 and all(v is not None for v in qs[-4:]) and _a_year(names[-4:])
    now = sum(qs[-4:]) if whole else None
    before = sum(qs[-8:-4]) if whole and len(qs) >= 8 and all(v is not None for v in qs[-8:-4]) and _a_year(names[-8:]) else None
    cap = num(out.get("market_cap"))
    dollars = str(f.get("unit") or "") == "$ million"
    put("P/S", round(cap / 1e6 / now, 1) if now and now > 0 and cap and dollars else None, f"The market value over the last four quarters' {what}, {YEARLY}",
        "Valuation", keep=not lender)
    put("Revenue YoY", round((now / before - 1) * 100, 1) if now is not None and before and before > 0 else None,
        f"The last four quarters' {what} against the four before, {YEARLY}", "Growth", "%±", keep=not lender)
    p0, live, pb = num(f.get("price")), num((c.get("quote") or {}).get("price")), num(f.get("pb"))
    pb = pb if f.get("book_as_of") else None          # a page stored before its book value was the latest quarter's keeps the market data's
    put("P/B", round(pb * live / p0, 2) if pb and p0 and live else None, "The price over the book value a share of the latest quarter filed, as in its full analysis",
        "Valuation", keep=pb is None and not (num(f.get("book_value")) or 0) < 0)      # below zero: the market data's 358.7 for AbbVie is no price to book
    return out


def _a_year(names: list[str]) -> bool:
    """Whether quarters ("Dec 2025", ...) follow one another with none missing."""
    from datetime import datetime
    try:
        ms = [(d.year * 12 + d.month) for d in (datetime.strptime(x, "%b %Y") for x in names)]
    except ValueError:
        return False
    return all(b - a == 3 for a, b in zip(ms, ms[1:]))


def with_public_pe_in(region: str, c: dict) -> dict:
    """acc131 (LIVE23A-011: SBIN's page P/E 11.5 beside "–" in its peers row and in the deck, the peers' median one bank's): an Indian company's
    page shows the P/E its public page's rules leave in (stock_pages.shown_pe: the same checks the peers table, the screener and the deck apply),
    one basis for the figure everywhere. Where those rules refuse it, the page says so and why, as it does for a gain-driven P/E. Unchanged
    without a stored public page, or one that holds no P/E."""
    if region != "IN" or not callable(public_facts):
        return c
    try:
        f = public_facts("IN", c["symbol"]) or {}
    except Exception:
        return c
    from .net import num
    from .. import stock_pages
    pe = _metric(c, "P/E")
    if not f or not pe or num(pe.get("value")) is None or num(f.get("pe")) is None or stock_pages.shown_pe(f) is not None:
        return c
    why = (stock_pages.cap_problem(f) or stock_pages.pe_problem(f, num(f.get("pe"))) or ("earnings too old" if stock_pages.pe_stale(f) else None)
           or "the figures behind it do not settle")
    groups = [{**g, "items": [{**i, "value": None, "text": "n/a", "note": f"Not shown: its public page leaves the P/E out ({why})"} if i["label"] == "P/E" else i
                              for i in g["items"]]} for g in c.get("metrics") or []]
    return {**c, "metrics": groups}


def with_public_eps(region: str, c: dict) -> dict:
    """A US company's market value, P/E and EPS on the same definitions and reported figures as its public page, set
    against this page's price (R7O-004, R7V-002): earnings per share over the last four reported quarters from the
    company's filings (or the latest year's, said so, for a company that reports yearly), and the market value of every
    class of its shares in the listed share's terms (R7T-001: BRK-B's P/E was 0.01 on Class A's $59,668 of EPS; R7T-008:
    Eni's $79.6B and P/E 13.42 against $87.5B and 29.9 on its public page). A public page that shows no P/E (a loss, a
    market value that failed its checks, earnings too old) gives none here either. Unchanged without a stored public page."""
    if region != "US" or not callable(public_facts):
        return c
    try:
        f = public_facts("US", c["symbol"]) or {}
    except Exception:
        return c
    from .net import num
    from .. import stock_pages
    p0, live = num(f.get("price")), num((c.get("quote") or {}).get("price"))
    # rev140 (LIVE24 A, Sunday 6 Dec: WBHC's app page and AI read gave $2.48 bn, the source's value, while its public page left the market
    # value out as failing its checks): with no live price (a weekend, a closed market) the public page's own close is the price, so the app
    # shows its value, P/E and EPS, or leaves them out, exactly as the public page does
    if not f or not p0 or p0 <= 0:
        return c
    live = live or p0
    k = live / p0
    out = c
    cap0 = num(f.get("market_cap"))
    if cap0 is not None:
        shown = stock_pages.shown_cap(f)
        out = {**out, "market_cap": shown * 1e6 * k if shown else None}
    pe0 = stock_pages.shown_pe(f)
    if num(f.get("pe")) is None and "pe" not in f:
        return out
    if not pe0:
        # the public page's P/E is n/a: so is the app's, with why (Release 227), and an EPS from another class of shares goes with it
        out, why = _drop_metric(out, "P/E"), stock_pages.pe_missing_why(f)
        if why:
            out = _put_metric(out, "P/E", None, f"Not shown: {why}.")
            out = {**out, "metrics": [{**g, "items": [{**i, "text": "n/a"} if i["label"] == "P/E" else i for i in g["items"]]} for g in out["metrics"]]}
        eps = _metric(out, "EPS TTM")
        if eps and num(eps.get("value")) and num(eps["value"]) > live:
            out = _drop_metric(out, "EPS TTM")
        return out
    eps = num(f.get("eps")) or p0 / pe0
    year = f.get("pe_basis") == "year" and f.get("pe_end")
    basis = (f"Earnings per share for the {stock_pages.pe_label(f)[5:-1]}, from the company's filings ({stock_pages.year_basis_why(f)}), as on its public page"
             if year else "Earnings per share over the last four reported quarters, from the company's filings (as on its public page)")
    if _metric(out, "EPS TTM"):
        out = _put_metric(out, "EPS TTM", round(eps, 2), basis, "Per share and returns", "money")
    return _put_metric(out, "P/E", round(live / eps, 2), ("The price over earnings per share for the " + stock_pages.pe_label(f)[5:-1]
                                                          + f" ({stock_pages.year_basis_why(f)})") if year else "The price over EPS TTM")


from .estimates import against_filings as filed_results, fiscal_quarter      # noqa: E402  (results against estimates: one rule)


def with_filed_results(region: str, c: dict) -> dict:
    """A US company page with its results-versus-estimates rows checked and dated by its filings (filed_results), and its
    interest coverage said to be not meaningful when its latest annual report gives no interest expense (DD-035: Apple's
    "Interest coverage 623" on an interest cost it stopped disclosing after FY23). Unchanged without a stored public page."""
    if region != "US":
        return c
    try:
        f = (public_facts("US", c["symbol"]) or {}) if callable(public_facts) else {}
    except Exception:
        f = {}
    # a public page stored before the filings' quarterly EPS was kept on it has none (RC1: AAPL's quarter to 27 Jun 2026
    # stayed 1.91 against a filed 2.02 until that page was rebuilt): the company's filings, read once and kept six
    # hours, give the same figures
    from .. import stock_pages
    if (f.get("v") or 1) < stock_pages.FACTS_VERSION and callable(filed_numbers) and (c.get("earnings") or _metric(c, "Interest coverage")):
        try:
            n = filed_numbers(c["symbol"]) or {}
        except Exception:
            n = {}
        f = {**f, **({"eps_q": n["eps_q"]} if n.get("eps_q") and not f.get("eps_q") else {}),
             **({"no_interest": True} if n.get("interest_shown") is False else {}),
             **({"fye": int(str(n["fiscal_year_end"])[:2])} if str(n.get("fiscal_year_end") or "")[:2].isdigit() else {})}
    out = c
    if f.get("no_interest") and _metric(out, "Interest coverage"):
        groups = [{**g, "items": [{**i, "value": None, "text": "n/m", "note": "No interest expense in the latest annual report"}
                                  if i["label"] == "Interest coverage" else i for i in g["items"]]} for g in out.get("metrics") or []]
        out = {**out, "metrics": groups}
    if out.get("earnings") and not f.get("eps_q"):
        out = {**out, "earnings": filed_results(out["earnings"], None)[0]}       # nothing filed to check against: no beat or miss is said
    if f.get("eps_q") and out.get("earnings"):
        import re as _re
        last = ((f.get("years") or [{}])[-1] or {}).get("year") or ""
        m = _re.match(r"([A-Za-z]{3})", str(last))
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        fye = months.index(m.group(1)) + 1 if m and m.group(1) in months else f.get("fye")
        rows, basis = filed_results(out["earnings"], f["eps_q"], fye)
        out = {**out, "earnings": rows, **({"earnings_basis": basis} if basis else {})}
        # Release 227 (NVIDIA's table stopped at Jul 2026 a month after it filed Oct 2026): the newest quarter filed after the last one the estimates
        # source has, its GAAP EPS alone; never put among the rows, which are results against estimates
        end, seen = max(f["eps_q"]), max((str(r.get("period") or "")[:10] for r in rows if r.get("gaap") is not None), default="")
        if seen and end > seen and f["eps_q"][end] is not None:
            out["earnings_filed"] = {"period": end, "gaap": f["eps_q"][end], **({"fiscal": fq} if fye and (fq := fiscal_quarter(end, fye)) else {})}
    return out


PRICE_PE_APART = 2.0      # acc131: the page's price against P/E x EPS TTM: more than this many times apart, either way, is no price to show ratios on


def per_share_checked(c: dict) -> dict:
    """Per-share figures that can't be this share's are left out (R7T-001: BRK-B's page showed Class A's EPS of $59,668
    and a P/E of 0.01 beside a $511 Class B price): an EPS above the price, a P/E under 1, and quarterly earnings per share
    above the price, with the next quarter's estimate."""
    from .net import num
    px = num((c.get("quote") or {}).get("price"))
    if not px:
        # wbhc152 (7 Dec, WBHC with the US market open: no quote at all, yet the source's P/B 4.1 and beta 5.3 shown, made on the prints of
        # a share that hardly trades): a US page with no current price shows no ratio made on one (the reported figures stay)
        if c.get("region") == "US" and any(_metric(c, k) and num(_metric(c, k).get("value")) is not None for k in ("P/E", "P/B", "Beta")):
            return {**c, "thin_trading": True, "thin_kind": "no_price",
                    "thin_why": "Not shown: there is no current price for this share, so no ratio is made on one"}
        return c
    out = c
    eps, pe = _metric(c, "EPS TTM"), _metric(c, "P/E")
    # acc131 (LIVE23A-003: WBHC, a flat $550.00 print beside P/E 28.3 and EPS $7.12, which fit a price near $200): a price more than
    # PRICE_PE_APART times off the one the page's own P/E and EPS TTM imply is no price to show ratios on: the page treats the share as
    # thinly traded (P/E, P/B, beta, year's return left out with the reason; the read says nothing of its price)
    if c.get("region") == "US" and eps and pe and num(eps.get("value")) and num(pe.get("value")) and num(eps["value"]) > 0 and num(pe["value"]) > 0:
        implied = num(eps["value"]) * num(pe["value"])
        if not (1 / PRICE_PE_APART <= px / implied <= PRICE_PE_APART):
            out = {**out, "thin_trading": True, "thin_why": (f"Not shown: the price (${px:,.2f}) is not the one this page's P/E and EPS fit "
                                                             f"(about ${implied:,.0f}), so its price says little")}
    if eps and num(eps.get("value")) is not None and abs(num(eps["value"])) > px:
        out = _drop_metric(_drop_metric(out, "EPS TTM"), "P/E")
    elif pe and num(pe.get("value")) is not None and 0 < num(pe["value"]) < 1:
        out = _drop_metric(out, "P/E")
    rows = out.get("earnings") or []
    if any(abs(num(e.get("actual")) or 0) > px or abs(num(e.get("estimate")) or 0) > px for e in rows):
        out = {**out, "earnings": []}
        if out.get("next_earnings"):
            out = {**out, "next_earnings": {**out["next_earnings"], "eps_estimate": None}}
    return out


def _list_read(region: str, symbol: str) -> bool:
    """Whether an Indian company's corporate actions list was ever read and stored: then no dividend in it for the year is a real
    0%, not a missing list (RC7-006)."""
    if region != "IN":
        return False
    try:
        from .. import corp_actions
        return bool(corp_actions.hist_load("IN", symbol)["at"])
    except Exception:
        return False


def stored_dividends(region: str, symbol: str) -> list[dict]:
    """A company's corporate actions as its page's Corporate actions card lists them (India: stored, no new read; the
    US: the card's own read, kept for a day), or none."""
    try:
        from .. import corp_actions
        if region == "IN":
            return corp_actions.actions_for("IN", symbol, None, fetch=False)
        src = corp_sources() if callable(corp_sources) else None
        if src is not None and corp_actions.hist_load("US", symbol)["at"]:
            # a stored history, however old, as it is (the corporate actions job keeps them fresh): one older than a day
            # is read again in the background, never on the page's request (R11E: 1 to 3 s on a day's first visit)
            _refresh_history("US", symbol, src)
            got = corp_actions.company("US", symbol, src, fetch=True, fetch_history=False)
        else:                            # never stored: read now, as before
            got = corp_actions.company("US", symbol, src, fetch=src is not None)
        return (got.get("past") or []) + (got.get("ahead") or [])
    except Exception as e:
        print("dividends for the page:", region, symbol, str(e)[:120])
        return []


_hist_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="corp-history")
_hist_reading: set = set()           # (region, symbol) with a background read under way
_hist_lock = threading.Lock()


def _refresh_history(region: str, symbol: str, sources: dict) -> None:
    """Read one company's corporate-actions history again in the background when the stored one is older than a day,
    one read per company at a time."""
    from .. import corp_actions
    k = (region, symbol.upper())
    with _hist_lock:
        if k in _hist_reading or not corp_actions._stale(corp_actions.hist_load(region, symbol)["at"]):
            return
        _hist_reading.add(k)

    def run():
        try:
            corp_actions.history(region, symbol, sources, fetch=True, keep_empty=False)
        except Exception as e:
            print("corporate actions history (background):", region, symbol, str(e)[:120])
        finally:
            with _hist_lock:
                _hist_reading.discard(k)
    _hist_pool.submit(run)


MINUTE_READS = 45          # reads of 1-minute and 3-minute candles per person per minute (a scroll back is one a second or so)


CHART_WAIT = 4.0                 # seconds a chart read may wait for the price source's rate limit (net.REQUEST_WAIT is 1)


@router.get("/chart/{region}/{symbol}")
def chart(region: str, symbol: str, range: str = "1y", tf: str = "1d", before: str | None = None,
          profile=Depends(current_profile)):
    """A company's candles. `tf` is any size from 1m to 1mo (chart_data.TFS); `before` (an ISO time) asks for the page of
    older candles when the chart is scrolled back, and `more` says whether still older ones exist. `live` and `delayed` say
    how current the newest candle is (MW-1)."""
    from .. import chart_data
    if tf not in chart_data.TFS:
        err(400, "bad_tf", "Pick a candle size from 1 minute to 1 month.")
    if tf in ("1m", "3m"):
        # a page of minute candles can be a request to the broker, whose feed every page of the app shares at about three a second:
        # one person scrolling back as fast as the network allows (or a script) must not queue everyone else behind them (MWR1-020)
        from .. import main
        main.throttle(profile, "chart_minutes", MINUTE_READS, 60, "That's a lot of minute-chart reads in a minute. Wait a moment and try again.")
    r = region_of(region)
    s = symbol_of(symbol, r)
    # the chart is the page's main content: it waits a few seconds for the price source's rate limit rather than the
    # second other reads get (R9 smoke: in the minutes after a deploy the start-up jobs emptied the bucket and the older
    # page of AAPL's candles answered 503)
    return ok(source_call(with_rate_wait(CHART_WAIT, lambda: hub.chart(r, s, range[:5], tf, (before or "")[:40]))))


RETURN_PERIODS = (("1M", 1), ("3M", 3), ("6M", 6), ("1Y", 12), ("3Y", 36), ("5Y", 60))


@router.get("/returns/{region}/{symbol}")
def returns(region: str, symbol: str, profile=Depends(current_profile)):
    """The closes a company's returns are counted from (Release 241): for each period, the last close on or before the same day that many
    calendar months before the newest candle (theme_prices.base, the one rule the theme pages use too). The page works out the change from
    its own price, so the returns move with it; a period older than the share's candles is null."""
    from . import theme_prices
    r = region_of(region)
    s = symbol_of(symbol, r)
    got = source_call(with_rate_wait(CHART_WAIT, lambda: hub.chart(r, s, "5y", "1d", "")))
    pairs = theme_prices._pairs(got.get("candles") or [])
    if not pairs:
        return ok({"as_of": None, "base": {}, "from": None})
    out = {}
    for k, n in RETURN_PERIODS:
        b = theme_prices.base(pairs, n)
        out[k] = {"day": b[0].isoformat(), "close": b[1]} if b else None
    return ok({"as_of": pairs[-1][0].isoformat(), "last": pairs[-1][1], "base": out, "from": pairs[0][0].isoformat()})


@router.get("/quotes")
def quotes(region: str = "IN", symbols: str = "", pending: bool = False, profile=Depends(current_profile)):
    """{symbol: quote} for up to 24 stocks. With `pending`, {"quotes": {...}, "pending": [...]}: the stocks whose price source
    was busy for this call, which the page asks for again in a moment (LIVE5-001: a long results page's rows past the source's
    budget were answered "no price" and kept the day before's close)."""
    r = region_of(region)
    asked = [s.strip().upper() for s in symbols.split(",") if s.strip()][:24]
    syms = [symbol_of(s, r) for s in asked]
    read = getattr(hub, "page_quotes_pending", None) or getattr(hub, "quotes_pending", None)
    if read:
        got, busy = source_call(lambda: read(r, syms))
    else:
        got, busy = source_call(lambda: hub.quotes(r, syms)), []
    back = {s: a for a, s in zip(asked, syms)}
    # answered under the ticker asked for too, so a page holding "BRK.B" finds its quote (R13-001)
    if isinstance(got, dict):
        for a, s in zip(asked, syms):
            if a != s and s in got:
                got.setdefault(a, got[s])
    if pending:
        return ok({"quotes": got, "pending": [back.get(s, s) for s in busy]})
    return ok(got)


@router.get("/pulse")
def pulse(region: str = "IN", focus: str = "", profile=Depends(current_profile)):
    """The index levels and headlines from memory, read again behind the page (R24-001: the request read them itself and
    took 13 to 40 s at India's open). `pending`: the first read since the server started isn't back yet; ask again."""
    r = region_of(region)
    if not focus.strip() and hasattr(hub, "headlines_now"):
        hub.headlines_now(r, wait=0)             # the headlines' read starts now, beside the levels', not after them
    indices, at = source_call(lambda: _levels_now(r, 6.0))
    news = _news_now(r, 1.0) if not focus.strip() else _focused_news(r, focus[:60])
    if not focus.strip():
        # today's headlines only, the same list the main story is counted over, so "3 of 8" can be counted on the page (MOOD-1)
        news = grounding.session_headlines(news, grounding.session_day(indices or [], ist_date()))[:14]
    if indices is None:
        return ok({"indices": [], "headlines": news, "missing": [], "pending": True})
    got = {i["name"] for i in indices}
    return ok({"indices": indices, "headlines": news, "missing": [n for n, _ in INDICES.get(r, []) if n not in got],
               "read_at": datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds") if at else None})


@router.get("/pulse/mood")
def pulse_mood(region: str = "IN", profile=Depends(current_profile)):
    """The market's mood as tables and a headline with a few lines, every figure from one place and one rounding (MOOD-1):
    breadth, sectors, the stocks that moved the index, flows, volatility and currencies, other markets, today's calendar.
    From memory, read again behind the page (see mood.py); `pending` until the first read of a process is back."""
    r = region_of(region)
    got, at = source_call(lambda: mood_hub().get(r, 20.0))
    if got is None:
        return ok({"pending": True})
    return ok({**got, "read_at": datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds") if at else None})


@router.get("/pulse/sectors")
def pulse_sectors(region: str = "IN", start: str = "", end: str = "", profile=Depends(current_profile)):
    """Every sector index's move between two days the reader typed (Release 241, "Custom…" on Market mood's sectors), from the daily closes the
    page's week and month are worked out from."""
    r = region_of(region)
    try:
        a, b = date.fromisoformat(start).isoformat(), date.fromisoformat(end).isoformat()
    except ValueError:
        err(400, "bad_days", "Give two days, the first and the last.")
    if a >= b:
        err(400, "bad_days", "The first day has to be before the last one.")
    try:
        return ok(source_call(lambda: mood_hub().sectors_over(r, a, b)))
    except ValueError as e:
        err(400, "not_held", str(e))


def _levels_now(r: str, wait: float):
    """The hub's levels from memory (Research.indices_now); a hub without that reads them now."""
    now = getattr(hub, "indices_now", None)
    return now(r, wait=wait) if now else (hub.indices(r), None)


def _news_now(r: str, wait: float) -> list[dict]:
    now = getattr(hub, "headlines_now", None)
    return now(r, wait=wait) if now else _focused_news(r, "")


def _focused_news(r: str, focus: str) -> list[dict]:
    try:
        return hub.headlines(r, focus)
    except SourceError:
        return []


# ---------- AI reads ----------
_writing: dict[tuple, dict] = {}         # company reads being written behind the page: {key: {"at", "done", "error"}}
_writing_lock = threading.Lock()
_writers = None
WRITE_FOR = 120                          # a read still being written after this long is given up on (the page says so)


def _writer_pool():
    global _writers
    if _writers is None:
        from concurrent.futures import ThreadPoolExecutor
        _writers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="company-ai")
    return _writers


def behind_the_page(key: tuple, run) -> dict | None:
    """A company read written behind the page (R8O-007: the page waited 8 to 30 s on its read): started once per company
    whoever asks, and polled. None while it is being written; {"error": detail} once, when it failed."""
    now = time.time()
    with _writing_lock:
        job = _writing.get(key)
        if job and job.get("done"):
            _writing.pop(key, None)
            return {"error": job.get("error")} if job.get("error") else None
        if job and now - job["at"] < WRITE_FOR:
            return None
        job = _writing[key] = {"at": now, "done": False, "error": None}
        if len(_writing) > 500:
            for k in [k for k, v in _writing.items() if now - v["at"] > WRITE_FOR]:
                _writing.pop(k, None)

    def work():
        try:
            run()
        except HTTPException as e:
            job["error"] = e.detail if isinstance(e.detail, dict) else {"code": "ai_failed", "message": str(e.detail)}
        except Exception as e:                       # noqa: BLE001 - said to the page, never raised in a worker
            job["error"] = {"code": "ai_failed", "message": f"The AI read couldn't be written ({str(e)[:80]}). Press Refresh to try again."}
        finally:
            job["done"] = True
    _writer_pool().submit(work)
    return None


@router.get("/company/{region}/{symbol}/ai")
def company_ai(region: str, symbol: str, refresh: bool = False, background: bool = False, profile=Depends(current_profile)):
    """A company's AI read. `background`: the page asks without waiting; a read not written yet is written behind the
    page and the answer is {"pending": true} until it is there (the page asks again every few seconds)."""
    r = region_of(region)
    s = symbol_of(symbol, r)
    pro = has_indicators(profile["_plan"])       # which indicators the read may mention; the facts are the same
    key = company_read_key(r, s, pro)
    pro = key[2]
    # ai117 (020): a read written before the latest results were filed is written again on this request (or the old one is served when
    # that can't be done now); never a timer
    kept = A.get("company", key)
    try:
        from .. import results as results_calendar
        A.need_after("company", key, A.after_results_ts(results_calendar.lookup(r, s), ist_date()))
    except Exception:
        A.need_after("company", key, None)

    def build():
        return build_company_read(r, s, pro)
    # R19: one read per company, kept for everyone until someone presses Refresh (owner, 7 Nov: no automatic re-reads)
    counted = refresh or ai_auto_counts(profile)
    if background and not refresh and not A.peek("company", key):
        # within the cap the read is written behind the page; past it, the page hears so now, not after a wait
        limit = ai_cap(profile) if counted else None
        if limit is None or ai_reads_today(profile) < limit:
            failed = behind_the_page(("company",) + key, lambda: ai_call(profile, "company", key, 12 * 3600, False, build, counted=counted))
            if failed is None and not A.peek("company", key):
                return ok({"pending": True})
            if failed and kept is not None:
                A.need_after("company", key, None)           # the earlier read is served (ai117, 020)
            elif failed:
                d = failed["error"]
                return ok({"unavailable": True, "code": d.get("code") or "ai_failed", "message": d.get("message") or "No AI read right now."})
    try:
        # one read per company a day, shared by everyone: opening a page that already has one costs nobody anything, and
        # on a paid plan a read written as the page opens doesn't count either; "Refresh" (asked for) does (R8O-002)
        read = read_now(ai_call(profile, "company", key, 12 * 3600, refresh, build, counted=counted), r, s)
    except HTTPException as e:
        # the read is a nice-to-have on a page that has loaded: no AI answer today is an answer ("unavailable", and why),
        # not a failed request on every company page opened
        d = e.detail if isinstance(e.detail, dict) else {}
        if d.get("code") in ("ai_failed", "ai_busy", "research_ai_limit") and kept is not None:
            A.need_after("company", key, None)
            return ok(A.clean_company(read_now(kept, r, s)))      # the earlier read, held to the page of now like any other
        if d.get("code") in ("ai_failed", "ai_busy", "research_ai_limit"):
            return ok({"unavailable": True, "code": d["code"], "message": d.get("message") or "No AI read right now."})
        raise
    return ok(A.clean_company(read))


def read_now(read: dict, r: str, s: str) -> dict:
    """A kept company read as it is served: the one place (Release 236). Its results line is the calendar's, its figure rows are the page's of now,
    its sentences are held to them (LIVE8B-009), its price facts are live (ai117)."""
    try:
        from .. import results as results_calendar
        cal, day = results_calendar.lookup(r, s), ist_date()
        read = A.filed_watch(read, cal, day)       # a read kept from before the filing (LIVE7B-003)
    except Exception:
        cal, day = None, ist_date()
    now = page_now(r, s)
    try:
        bars = hub.chart(r, s, "1y").get("candles") if now else None
    except Exception:
        bars = None
    if now:
        try:
            read = A.with_rows_now(read, company_key_facts(r, now))
        except Exception as e:
            print("company read: figure rows", str(e)[:120])
    read = A.dated_watch(A.regrounded(read, now, bars=bars), cal, day)          # deck143: and its trades
    return A.with_live_price(read, now, bars)          # the year's change and the 52-week range of now, never frozen in text


def build_company_read(r: str, s: str, pro: bool) -> dict:
    """A company's AI read, written now: the same figures as the page (its dividend yield) and the results calendar, so the read can tell
    a filed quarter from one still to come (R6O-001). The page's own read and the owner's "Fill the site" run (fill107) both write it here."""
    c = page_figures(r, source_call(lambda: hub.company(r, s)))
    try:
        from .. import results as results_calendar
        c = {**c, "results_calendar": results_calendar.lookup(r, c["symbol"])}
    except Exception:
        pass
    return A.company(c, _ai, pro, company_key_facts(r, c))


def write_company_read(r: str, s: str) -> dict:
    """fill107: write a company's shared read (the one Basic and Pro readers get, and Free readers too: company_read_key) and keep it for
    everyone, as a Refresh would, without counting against anyone's day. Two writes of the same company at once (a visitor's page and the
    run) wait for each other: one read, written once."""
    key = (r, s, True)
    k = repr(("company", key))
    with _building_lock:
        one = _building.setdefault(k, threading.Lock())
    with one:
        out, _ = A.cached("company", key, 12 * 3600, True, lambda: build_company_read(r, s, True))
    return out


def page_now(r: str, s: str) -> dict | None:
    """The company page's own figures now, for holding a stored read to them (LIVE8B-009); None when they can't be read (the read is
    then served as stored)."""
    try:
        return page_figures(r, source_call(lambda: hub.company(r, s)))
    except Exception:
        return None


def company_read_key(r: str, s: str, pro: bool) -> tuple:
    """The stored company read a reader gets (FREE-TIER): Basic and Pro readers the (r, s, True) read; a Free reader the same read when
    it is written, else a Free read written before the change (reads already written stay open), else a new read written as the shared
    (r, s, True) one: no separate Free copy is written any more, so a Free reader's fresh read is one Basic and Pro readers get too."""
    shared = (r, s, True)
    if pro:
        return shared
    old = (r, s, False)
    return old if not A.peek("company", shared) and A.peek("company", old) else shared


def company_key_facts(region: str, c: dict) -> list[dict]:
    """The plain-number rows next to the AI read, from the reported results (India) or the page's own numbers (US)
    and a year of daily prices. A source that's down only leaves its lines out."""
    reported = bars = None
    if region == "IN":
        try:
            reported = hub.screener.company(c.get("bse_code") or c["symbol"])
        except Exception:
            reported = None
    try:
        bars = hub.chart(region, c["symbol"], "1y").get("candles")
    except Exception:
        bars = None
    return key_facts.build(c, reported, bars)


@router.get("/pulse/ai")
def pulse_ai(region: str = "IN", focus: str = "", refresh: bool = False, profile=Depends(current_profile)):
    """The AI's read of the market's mood, from the index levels and headlines. It is written for the levels as they are:
    kept only while they stay in the same session and about the same moves (a read from before the open is written again
    after it, R7T-003), and never written while an index it would cite is still a previous session's level."""
    r, f = region_of(region), focus.strip()
    if f:                          # the page sends none; free text would make a new uncached read for every wording
        err(400, "bad_focus", "The market read has no focus option.")
    indices, _ = source_call(lambda: _levels_now(r, 12.0))          # the pulse page's own levels, from memory (R24-001)
    if indices is None:
        return ok({"unavailable": True, "code": "ai_busy", "message": "The index levels are still being read. Ask again in a moment."})
    stale = [i["name"] for i in indices if i.get("stale")]
    if stale:
        return ok({"unavailable": True, "code": "stale", "message": stale_words(stale)})
    is_open = market_open(r)
    # while the market trades, a read an hour; once it has closed, one read per close, whoever asks and whenever (R13-011:
    # two views 12 minutes apart after the US close got two different texts, the hour having turned in India)
    hour = datetime.now(IST).strftime("%Y-%m-%d %H") if is_open else "close"
    # between the US close and its settle point the levels are the day's last prints, not yet its close: that read is kept
    # apart and only until they settle, so the evening's read is written on the final closes, never "closed at" a
    # provisional level (R89-007: "The S&P 500 closed at 7,623.68" under "closing prints still settling")
    from .. import stock_pages
    settling = None if is_open else stock_pages.settling(r)
    settle_ttl = None
    if settling:
        hour = "settling"
        until = stock_pages.next_settle(r)
        settle_ttl = max(60.0, (until - datetime.now(timezone.utc)).total_seconds()) if until else 900.0
    cash = flows_today() if r == "IN" else None            # the day's FII and DII figures, as Positioning has them (R10O-004)
    cash_day = cash.get("as_of") if cash and cash.get("status") == "ok" else None

    def build():
        news = _news_now(r, 8.0)
        # the sector table's own count and rows (mood.py), the one the page shows: the read is held to it (MOOD-1)
        sectors = mood_hub().sector_moves(r)
        early = before_close_at(r, indices)
        read = A.pulse(r, f, indices, news, _ai, closed=not market_open(r) and not early and not settling, sectors=sectors, cash=cash,
                       before_close=early, settling=bool(settling) and not early)
        # the time of the levels the text quotes, so a read kept while the tiles move on says what its numbers are of (R16B-002)
        return {**read, "levels_at": max((i["at"] for i in indices if i.get("at")), default=None)}
    try:
        # the market's mood is one read per market, shared by everyone: it never counts against anyone's daily cap and is
        # never refused for it (R8O-002: India's mood blocked by the cap in market hours); "Ask again" on a read under five
        # minutes old gives that read
        # "mood": reads kept from before the mood line and main story were added are written again (DD-001)
        key = (r, f.lower(), hour, mood_key(indices, is_open), cash_day, "mood2")
        ttl = 3600 if is_open else settle_ttl or CLOSED_MOOD_TTL

        def write(again: bool = False):
            return ai_call(profile, "pulse", key, ttl, refresh and not again, build, counted=False,
                           min_age=300 if is_open else settle_ttl or CLOSED_MOOD_TTL, wait_for_other=False)
        # fix12 (LIVE10A-010): while the market trades a read is written for each hour and each half-percent turn, and the
        # first visit after either waited for the AI ("Reading the headlines…" for as long as the writing took, an hour when
        # it was held up). The session's latest read is shown at once, marked as being brought up to date, while the new one
        # is written in the background; only a session's very first read is waited for.
        session = pulse_session(indices) if is_open else None
        latest_key = (r, f.lower(), PULSE_LATEST)

        def keep_latest(out: dict) -> None:
            last = A.get("pulse", latest_key)
            if last is None or (last.get("generated_at") or 0) < out["generated_at"]:
                A.keep("pulse", latest_key, {**{k: v for k, v in out.items() if k not in ("refresh_state", "updating")}, "session": session},
                       CLOSED_MOOD_TTL)

        def write_behind():
            # LIVE17A-006: the newer read, once written, is the session's latest straight away (it was kept only when a later visit
            # asked for the same key, so a key that moved on meanwhile left the 09:38 ET read up for hours)
            out = write(True)
            if isinstance(out, dict) and out.get("generated_at") and not out.get("unavailable"):
                keep_latest(out)
            return out
        if session is not None and not refresh and not A.peek("pulse", key):
            last = A.get("pulse", latest_key)
            if last is not None and last.get("session") == session:
                # LIVE17A-006: "being written" only while a write is under way; after a failed one the read shown is said plainly, with its
                # time, and the next try waits PULSE_RETRY_AFTER (at 13:32 ET the 09:38 ET read still said a newer one was being written)
                writing = pulse_behind(repr(key), write_behind) or pulse_writing(repr(key))
                return ok({**last, "updating": True} if writing else {k: v for k, v in last.items() if k != "session"})
        out = write()
        if session is not None and out.get("generated_at"):
            last = A.get("pulse", latest_key)
            if last is None or (last.get("generated_at") or 0) < out["generated_at"]:
                keep_latest(out)
            elif not refresh and last.get("session") == session and (last.get("generated_at") or 0) > out["generated_at"]:
                # LIVE13A-028: the moves came back to a band an earlier read was written for: the session's newer read is shown, so the
                # stamp never goes back ("14:34 IST" at 14:36, then "14:12 IST" at 14:50 over the same words)
                return ok({k: v for k, v in last.items() if k != "session"})
        return ok(out)
    except HTTPException as e:
        # like a company's AI read: no read right now is an answer ("unavailable", and why), not a failed request on
        # every opening of the page; the levels and headlines don't depend on it
        d = e.detail if isinstance(e.detail, dict) else {}
        if d.get("code") in ("ai_failed", "ai_busy", "research_ai_limit"):
            return ok({"unavailable": True, "code": d["code"], "message": d.get("message") or "No AI read right now."})
        raise


PULSE_LATEST = "latest-open"     # the store's key for each market's latest read written during a session (fix12)
_pulse_running: set[str] = set()
_pulse_running_lock = threading.Lock()


def pulse_session(indices: list[dict]) -> list:
    """The session a read during market hours is of: each index's name and trading day, as JSON keeps it (lists, not
    tuples), so a read kept in the store compares equal to the one asked for."""
    return [[i.get("name"), i.get("day")] for i in indices]


PULSE_RETRY_AFTER = 600          # seconds: a background read that failed is not tried again for the same key before this (LIVE17A-006)
PULSE_WRITE_MAX = 300            # seconds: a background read still going after this is no longer said to be "being written"
_pulse_started: dict[str, float] = {}
_pulse_failed: dict[str, float] = {}


def pulse_behind(key: str, write) -> bool:
    """Write the market's newer read in a background thread, once per key at a time (a second visit while it is being
    written starts nothing). False when it is already being written, or when its last try failed under PULSE_RETRY_AFTER ago."""
    with _pulse_running_lock:
        if key in _pulse_running or len(_pulse_running) >= 8 or time.time() - _pulse_failed.get(key, 0) < PULSE_RETRY_AFTER:
            return False
        _pulse_running.add(key)
        _pulse_started[key] = time.time()

    def run():
        failed = True
        try:
            got = write()
            failed = not (isinstance(got, dict) and got.get("generated_at"))
        except Exception as e:  # noqa: BLE001  (a failed background read leaves the shown one; the next visit asks again)
            print("pulse read: background write failed:", str(e)[:160])
        finally:
            with _pulse_running_lock:
                _pulse_running.discard(key)
                _pulse_started.pop(key, None)
                if failed:
                    _pulse_failed[key] = time.time()
                    if len(_pulse_failed) > 200:
                        _pulse_failed.clear()
                else:
                    _pulse_failed.pop(key, None)
    threading.Thread(target=run, daemon=True, name="pulse-read").start()
    return True


def pulse_writing(key: str) -> bool:
    """Whether a background read for `key` is under way now (and not stuck past PULSE_WRITE_MAX)."""
    with _pulse_running_lock:
        return key in _pulse_running and time.time() - _pulse_started.get(key, 0) < PULSE_WRITE_MAX


def before_close_at(region: str, indices: list[dict]) -> str | None:
    """The time ("15:32 ET") of the earliest level when the market has closed but a level is still from before the close,
    else None: the read then says "at", never "closed at" (R30-002)."""
    early = sorted(i["at"] for i in indices if i.get("pre_close") and i.get("at"))
    if not early:
        return None
    from zoneinfo import ZoneInfo
    from ..data.markets import BY_ID
    t = datetime.fromisoformat(str(early[0]).replace("Z", "+00:00")).astimezone(ZoneInfo((BY_ID.get(region) or {}).get("tz") or "UTC"))
    return t.strftime("%H:%M") + {"US": " ET", "IN": " IST"}.get(region, "")


CLOSED_MOOD_TTL = 20 * 3600      # a closed session's mood read: kept until the next session, never written again on "Ask again"


def flows_today() -> dict | None:
    """Positioning's FII and DII cash-market figures for the newest day, or None when they can't be read."""
    try:
        from .. import positioning
        return positioning.cash_today()
    except Exception:
        return None


def stale_words(names: list[str]) -> str:
    """Why there is no mood read: an index is still at a previous session's level while the market trades."""
    verb = "hasn't" if len(names) == 1 else "haven't"
    return (f"{', '.join(names)} {verb} updated for today's session yet, so no mood is written on a previous session's "
            "numbers. Ask again in a minute.")


def mood_key(indices: list[dict], is_open: bool) -> tuple:
    """What a mood read is written for: whether the market is open, whether the close is still settling, and each index's
    session and its move to the nearest half percent. A read is kept while these stay the same and written again when they
    change (the open, a turn, the settled close: R16B-002 kept 7,719.51 beside tiles of 7,718.94)."""
    import math
    return (is_open, any(i.get("settling") for i in indices), any(i.get("pre_close") for i in indices), tuple((i.get("name"), i.get("day"), math.floor((i.get("change_pct") or 0.0) * 2) / 2) for i in indices))


def sector_map(profile, region: str, q: str, refresh: bool = False):
    """(market, theme, the grounded map, the screener's index rows): the map every theme page and dive starts from."""
    r, theme = region_of(region), " ".join(q.split())[:80]
    if len(theme) < 2:
        err(400, "bad_theme", "Type a sector or theme, like \"India defence\" or \"AI data centers\".")
    rows = index_rows(r)
    # DE-015: letters that spell nothing ("asdkjh qwe zzz") are asked about before an AI read is spent on them
    if not grounding.looks_like_theme(theme, grounding.vocabulary(rows)):
        err(400, "bad_theme", f"\"{theme}\" doesn't read as a sector or theme. Try words like \"India defence\" or \"AI data centers\".")
    # every ticker the AI wrote is checked against the market's list before the map is kept (R5O-008)
    key = (r, theme.lower())
    build = lambda: grounding.drop_unrelated(grounding.ground_sector(A.sector(theme, r, _ai), r, hub.search), industry_lookup(r))  # noqa: E731
    if not refresh and A.peek("sector", key):
        got = ai_call(profile, "sector", key, 24 * 3600, False, build)
        if A.map_due(got):            # R21: a map from the older prompt with under 4 layers is written again once, in the background
            theme_routes.later(("map",) + key, lambda: ai_call(profile, "sector", key, 24 * 3600, True, build, gated=True))
    else:
        if not refresh and A.get("sector", key) is None:
            use_theme(profile, r, theme, key)      # FREE-TIER: a NEW theme counts against the plan's month (Free 1, Basic 10)
        # LIVE3-001: the AI's map is written in the background, never while the request waits; until it is in, the page has the theme's
        # official-industry base (theme_routes.quick) and the map kept from before, if any
        # a Refresh here has passed computed.refresh_gate already (GET /sector)
        theme_routes.later(("map",) + key, lambda: ai_call(profile, "sector", key, 24 * 3600, refresh, build, gated=True))
        got = A.get("sector", key) or blank_map(theme)
    # no unsourced market size or growth rate, even on a map kept from before (R7O-012); no figure in the text and no
    # company that isn't listed, and the exchange's own list of the theme's industries beside the map (DE-013)
    return r, theme, grounding.listed_only(A.theme_served(got)), rows


def blank_map(theme: str) -> dict:
    """A theme map with nothing from the AI yet (LIVE3-001): the page lists the official-industry base under it."""
    return {"sector": theme[:1].upper() + theme[1:], "summary": "", "core": "", "market_size": "", "cagr": None, "cagr_note": "", "etfs": [],
            "sub_themes": [], "clusters": [], "screen": [], "value_chain": [], "tailwinds": [], "risks": [], "generated_at": 0}


THEME_LIMIT_CODE = "theme_limit"


def use_theme(profile, r: str, theme: str, key: tuple) -> None:
    """Count a NEW theme (no stored map, not in the theme library) against the plan's month (plans.themes: Free 1, Basic 10, Pro and the
    site's admins none) when its map is started, and stop with the one lock wording past it. The same theme again this month, however
    it's written, and a map someone else's search is already writing never count; every theme already stored opens on every plan."""
    from .. import admin
    from ..plans import limit_message, plan_of, themes
    from . import theme_library
    if not profile or not profile.get("id") or admin.is_admin(profile):
        return
    limit = themes(profile)
    if limit is None:
        return
    j = theme_routes.job_of(("map",) + key)
    if j and j.get("state") == "running":
        return
    from ..main import month_start_iso, upgrade
    since = month_start_iso()
    mark = f"theme:{r}:{theme_library.normalise(theme, r) or theme.lower()}"
    try:
        if db.count_usage(profile["id"], mark, since):
            return
        used = db.count_usage(profile["id"], "theme", since)
    except Exception as ex:          # the count couldn't be read: the theme opens, never an error on its page (as computed.refresh_gate)
        print("themes: new theme not counted:", type(ex).__name__, str(ex)[:100])
        return
    if used >= limit:
        plan = plan_of(profile)
        upgrade(limit_message(plan, "themes_per_month", f"You've had {limit} new theme{'' if limit == 1 else 's'} mapped this month",
                              "new themes", monthly=True, after="Every theme already in the library still opens."), THEME_LIMIT_CODE)
    try:
        db.add_usage(profile["id"], "theme")
        db.add_usage(profile["id"], mark)
    except Exception as ex:
        print("themes: new theme not counted:", type(ex).__name__, str(ex)[:100])


def theme_map(profile, region: str, q: str):
    """sector_map for the theme page's other parts (the dive, prices, news, listings, business, the deck, a blog draft): the theme
    library's stored read when there is one (theme_library.py: already checked and described, marked "_library" so it isn't checked
    again), else the map as sector_map gives it."""
    from . import theme_library
    from .theme_market import refuse_foreign
    r = region_of(region)
    refuse_foreign(q, r)              # site87: one market's country-named theme is never mapped in the other
    hit = theme_library.stored(r, q)
    if hit is not None:
        return r, " ".join(q.split())[:80], {**hit["payload"], "_library": hit["name"]}, index_rows(r)
    # r66e (LIVE12A-002): a theme stored only under older rules is served from that read at once ("_older": never kept again from it) while
    # the re-check job checks it again, this theme first (theme_recheck.ask)
    old = theme_library.older(r, q)
    if old is not None:
        from . import theme_recheck
        theme_recheck.ask(r, old["name"])
        return r, " ".join(q.split())[:80], {**old["payload"], "_library": old["name"], "_older": True}, index_rows(r)
    return sector_map(profile, region, q, False)


def sector_payload(profile, region: str, q: str, refresh: bool = False, wait: bool = False) -> dict:
    """What GET /sector answers, worked out (not from the library). `wait`: the checks are worked out here (Admin's Refresh now)."""
    r, theme, got, rows = sector_map(profile, region, q, refresh)
    # THEME-1: a company sits in an AI layer or sub-theme only when its own description shows it does that work, and a tailwind or
    # risk is shown beside the dated headline that supports it (theme_routes.checked); THEMES: every company of the theme's official
    # industries is in it, each with its own one-line description where it is known
    got = theme_routes.with_descriptions(r, theme_routes.checked(r, theme, got, wait=wait))
    return {**got, "market_size": "", "cagr": None, "cagr_note": "", "exchange": grounding.exchange_list(got, rows) or None,
            "ai": theme_routes.ai_state(r, theme, got)}


def sector_served(r: str, payload: dict) -> dict:
    """A stored theme read as the page gets it: today's market values from the stored index (no AI, no outside call)."""
    out = theme_routes.own_whats(r, theme_routes.with_caps(payload, index_rows(r)))      # e82: one source of own words
    # deck162 (the owner, 10 Dec: the Fans theme listed a consumption ETF, a manufacturing ETF and a small-cap 250 ETF as its funds): the page
    # shows only the funds whose own name says the theme's work, as the deck does (deck.theme_funds), stored reads included
    from ..deckkit.figures import theme_funds
    out = {**out, "etfs": theme_funds(out.get("etfs") or [], str(out.get("sector") or ""))}
    from .theme_kinds import plain_map
    out = plain_map(out, {x.get("symbol"): x.get("industry") for x in index_rows(r) or [] if isinstance(x, dict)}.get)      # rel236: no part named only by how its companies earn
    return {**{k: v for k, v in out.items() if k != "_library"}, "ai": None}


def listed_once(r: str, out: dict, name: str) -> dict:
    """e80 (LIVE16A-007: Empire State Realty Trust and Empire State Realty OP, L.P. both on the members table): a company its stored dive found
    listed under two symbols (theme_data.same_company) listed once, under the symbol the dive keeps."""
    twice = theme_routes.dive_duplicates(r, name, str(out.get("sector") or "")) if name else set()
    if not twice:
        return out
    return {**out, "value_chain": [{**v, "companies": [c for c in v.get("companies") or [] if c.get("ticker") not in twice]}
                                   for v in out.get("value_chain") or []]}


def theme_intro_of(r: str, name: str | None, payload: dict) -> dict:
    """fill107: {"intro": the theme's checked plain-English intro} when one is kept for its map as it is; {} otherwise (the page shows
    the map's own summary)."""
    from .. import theme_intro
    text = theme_intro.current(r, name or "", payload)
    return {"intro": text} if text else {}


@router.get("/sector")
def sector(q: str, region: str = "IN", refresh: bool = False, profile=Depends(current_profile)):
    """A theme's read. R19: from the theme library when it holds this theme (however it's written), at once and for everyone; worked
    out and kept there otherwise. Refresh works it out again for everyone, past the guard window and within the person's day
    (computed.refresh_gate); until the new read is in, the page is given the live work. The answer's shape is unchanged; a Refresh adds
    "refresh_state" ("fresh", "capped", "started", "done")."""
    from .. import computed
    from . import theme_library
    from .theme_market import refuse_foreign
    r = region_of(region)
    refuse_foreign(q, r)              # site87 (owner: "India defence" mapped in the US): never across markets
    hit = theme_library.stored(r, q)
    state = None
    if hit is None and not refresh:
        # r66e (LIVE12A-002: Semiconductors' first visit after a rules bump waited on "Checking each company against its own description…"
        # for 90 s): the read stored under older rules is served at once, saying so, and the re-check job checks it again, this theme first
        old = theme_library.older(r, q)
        if old is not None:
            from . import theme_recheck
            return ok({**sector_served(r, old["payload"]), **theme_intro_of(r, old.get("name"), old["payload"]),
                       "older": {"at": computed._iso(old["at"]) if old.get("at") else None, "rechecking": theme_recheck.ask(r, old["name"])}})
    if hit is not None:
        # r69e (LIVE13A-003: "Last updated 7 Nov" beside "checked on 18 Nov"): the read says when it was checked, beside when its map was made
        checked_at = {"checked_at": computed._iso(hit["at"]) if hit.get("at") else None}
        if not refresh:
            return ok({**listed_once(r, sector_served(r, hit["payload"]), hit["name"]), **checked_at, **theme_intro_of(r, hit["name"], hit["payload"])})
        state = computed.refresh_gate(profile, "theme", hit["at"])
        if state != "go":
            return ok({**listed_once(r, sector_served(r, hit["payload"]), hit["name"]), **checked_at, "refresh_state": state})
        theme_library.mark_refreshing(r, hit["name"], by=computed.plan_word(profile))
    elif refresh:
        state = computed.refresh_gate(profile, "theme", A.stored_at("sector", (r, " ".join(q.split())[:80].lower())))
        if state != "go":
            refresh = False
    out = sector_payload(profile, region, q, refresh)
    kept = theme_library.keep(r, q, out)
    if state == "go":                   # "started": the new read is still being written; the page asks again until it's in
        out = {**out, "refresh_state": "done" if kept else "started"}
    elif state:
        out = {**out, "refresh_state": state}
    return ok(out)


def index_rows(region: str) -> list[dict]:
    """The screener's stored index of listed companies ({symbol, name, sector, industry}), or none when it can't be read."""
    try:
        from .. import screens
        return screens.close_rows(region)
    except Exception:
        return []


def industry_lookup(region: str):
    """{symbol: "sector industry"} from the screener's stored index, for the theme map's relevance check (R6O-017)."""
    try:
        from .. import screens
        rows = screens.load_index(region).get("rows") or []
    except Exception:
        return None
    got = {r["symbol"]: " ".join(x for x in (r.get("sector"), r.get("industry")) if x) for r in rows if r.get("symbol")}
    return got.get if got else None


@router.get("/compare")
def compare(a: str, b: str, region: str = "IN", refresh: bool = False, profile=Depends(current_profile)):
    r = region_of(region)
    sa, sb = symbol_of(a, r), symbol_of(b, r)
    # the same company twice is a slip, said kindly: by symbol, or once both pages are read (a BSE code and its NSE
    # symbol) (DD-061: "The two couldn't be compared")
    if sa == sb:
        err(400, "same_symbol", f"{sa} is in both boxes. Pick a different company in one of them.")
    # each side's figures as its own page shows them (market value, P/E, range)
    ca = page_figures(r, source_call(lambda: hub.company(r, sa)))
    cb = page_figures(r, source_call(lambda: hub.company(r, sb)))
    if ca.get("symbol") and ca.get("symbol") == cb.get("symbol"):
        err(400, "same_symbol", f"{sa} and {sb} are the same company ({ca['symbol']}). Pick a different company in one of the boxes.")
    try:
        verdict = ai_call(profile, "compare", (r, sa, sb), 12 * 3600, refresh,      # kept for everyone until Refresh (R19)
                          lambda: A.compare(ca, cb, _ai))
    except HTTPException as e:
        verdict = {"error": (e.detail or {}).get("message") if isinstance(e.detail, dict) else str(e.detail)}
    is_open = market_open(r)
    return ok({"a": {**ca, "market_open": is_open, "phase": price_phase(r, ca), "quote_day": quote_day(r, ca)},
               "b": {**cb, "market_open": is_open, "phase": price_phase(r, cb), "quote_day": quote_day(r, cb)},
               "ai": verdict})


# ---------- watchlist (one row per user in app_settings) ----------
class WatchItem(BaseModel):
    region: str = Field(pattern="^(IN|US)$")
    symbol: str = Field(min_length=1, max_length=20)
    name: str | None = Field(None, max_length=120)


class WatchReq(BaseModel):
    items: list[WatchItem] = Field(default_factory=list, max_length=100)


def _watch_key(profile) -> str:
    return f"watchlist:{profile['id']}"


known_symbol = None      # (region, symbol) -> True, False (no such listed instrument) or None (can't tell); set by main


@router.get("/watchlist/facts")
def watchlist_facts(region: str = "IN", symbols: str = "", profile=Depends(current_profile)):
    """What the watchlist page draws and lists beside each price (watch_facts.py): the screener's stored figures (DD-072 had the P/E and the
    distance below the 52-week high alone), a year of stored closes and the dates ahead. A symbol the stores don't have is left out. Nothing is
    read from a market-data source here."""
    from .. import watch_facts
    from ..results import local_today
    r = region_of(region)
    asked = list(dict.fromkeys(s.strip().upper() for s in symbols.split(",") if s.strip()))[:100]
    return ok(watch_facts.facts(r, asked, local_today(r)))


@router.get("/watchlist")
def get_watchlist(profile=Depends(current_profile)):
    raw = db.get_setting(_watch_key(profile))
    try:
        items = json.loads(raw)["items"] if raw else []
    except (ValueError, KeyError, TypeError):
        return {"items": []}
    return {"items": current_items(items)}


def current_items(items) -> list:
    """data100 (fix98's replay: PSKY is SKYD now, TCBI is TXCP): each US watchlist item as its company's page has it now: a renamed ticker
    (stock_pages.current_symbol) is given as the new one, the old kept as "was", so the list shows the company and its prices, not a row
    for a ticker no one quotes; the list keeps the new ticker at its next save. Anything else as it was."""
    from .. import stock_pages
    out = []
    for i in items if isinstance(items, list) else []:
        if isinstance(i, dict) and i.get("region") == "US" and i.get("symbol"):
            now = stock_pages.current_symbol("US", str(i["symbol"]))
            if now and now.upper() != str(i["symbol"]).upper():
                i = {**i, "symbol": now, "was": i["symbol"], "name": (stock_pages.companies("US").get(now) or {}).get("name") or i.get("name")}
        out.append(i)
    return out


@router.put("/watchlist")
def put_watchlist(req: WatchReq, profile=Depends(current_profile)):
    seen, items = set(), []
    for i in req.items:
        sym = symbol_of(i.symbol, i.region)            # BRK.B is kept as BRK-B, once (R13-001)
        k = (i.region, sym)
        if k not in seen:
            seen.add(k)
            items.append({"region": i.region, "symbol": sym, "name": i.name})
    before = get_watchlist(profile)["items"]
    before = before if isinstance(before, list) else []
    had = {(i.get("region"), str(i.get("symbol") or "").upper()) for i in before if isinstance(i, dict)}
    # Market Watch's limit on the first list (MW-1): a list may shrink or stay, and grows only to what the plan keeps
    from ..plans import PLANS, bigger_plan
    cap = PLANS[profile["_plan"]]["watchlist_symbols"]
    if cap is not None and len(items) > max(cap, len(before)) and any((i["region"], i["symbol"].upper()) not in had for i in items):
        nxt = bigger_plan(profile["_plan"], "watchlist_symbols")
        err(402, "plan_limit", f"The {PLANS[profile['_plan']]['name']} plan keeps {cap} symbols in a list."
            + (f" {nxt} {'keeps ' + str(PLANS[nxt.lower()]['watchlist_symbols']) if PLANS[nxt.lower()]['watchlist_symbols'] else 'has no limit'}." if nxt else ""))
    # a symbol added must be a listed company or fund: one typed and saved as it was ("ZZZZQQ") showed a row of dashes, was
    # counted on At a glance and offered a deep dive (DD-070). One already on the list stays; a list that can't be read to
    # tell (None) doesn't stop the save
    for i in items:
        if (i["region"], i["symbol"].upper()) not in had and callable(known_symbol) and known_symbol(i["region"], i["symbol"]) is False:
            err(400, "unknown_symbol", f"{i['symbol']} isn't a listed company or fund StratLab knows, so it wasn't added. "
                "Pick one from the suggestions, or check the symbol.")
    db.set_setting(_watch_key(profile), json.dumps({"items": items}))
    if any((i["region"], i["symbol"].upper()) not in had for i in items):     # a stock added, not only removed
        from .. import invite_rewards
        invite_rewards.safe_touch(profile, "watchlist")
    return {"items": items}


from . import theme_routes  # noqa: E402  (the theme deep dive's routes; they use the helpers above)
router.include_router(theme_routes.router)
