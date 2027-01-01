"""One research hub over all the sources: search, company profiles, charts, quotes,
index levels and headlines, in the same shape for India and the US.

Every call is made in parallel and every source can fail on its own: the profile
carries a `sources` list saying which ones answered, so the page can show what's
missing instead of breaking."""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime

from .. import name_search, quote_share
from ..data_rules import stale_quarter
from ..kite_service import KiteService
from .finnhub import Finnhub
from .net import NotFound, SourceError, num, rate_wait, with_rate_wait
from .news import GoogleNews, Wikipedia, company_headline, mentions, plain_headline
from .. import half_years, holding_moves
from ..profit_words import quarter_note
from .screener import Screener, clean_profile, minority_part, own_site, summary as scr_summary
from .yahoo import Yahoo, _levelled
from ..kite_service import ist_date

US_EXCHANGES = {"NMS", "NYQ", "NGM", "NCM", "ASE", "PCX", "BTS", "NASDAQ", "NYSE", "NYSEArca"}
INDICES = {
    "IN": [("NIFTY 50", "^NSEI"), ("SENSEX", "^BSESN"), ("NIFTY BANK", "^NSEBANK")],
    "US": [("S&P 500", "^GSPC"), ("NASDAQ", "^IXIC"), ("DOW JONES", "^DJI")],
}
# India's indices on the broker's feed, as its quotes name them: the live level and the day's candle come from there, the
# way the option chains read NIFTY's spot (R7T-003: the other source's SENSEX stayed at the 8 Oct close after 9 Oct's open)
# ...and so does every other Indian index a tile can show: on 31 Dec the other source still had India VIX at its opening 13.3875 after a close of 13.37
KITE_INDEX = {"^NSEI": "NSE:NIFTY 50", "^BSESN": "BSE:SENSEX", "^NSEBANK": "NSE:NIFTY BANK", "^CRSLDX": "NSE:NIFTY 500", "^CNXIT": "NSE:NIFTY IT",
              "^INDIAVIX": "NSE:INDIA VIX"}
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="intel")
# the index levels' reads have their own: with company pages filling the pool above, an index missed LEVELS_WITHIN (R11E)
_index_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="indices")


BUSY_TEXT = "The company's figures are busy right now. Try again in a minute."


NO_US_COMPANY = "No US company found for {sym}. Use the exact ticker, like NVDA or AAPL."


def busy_error(e: BaseException) -> bool:
    """An error that means a source can't be asked right now (its rate limit, a broker turn not reached in time, a call out of time),
    never that the thing asked for doesn't exist."""
    return bool(getattr(e, "busy", False)) or "busy" in type(e).__name__.lower() or isinstance(e, TimeoutError)


def kept_summary(kept: dict | None) -> dict:
    """The fundamentals summary's figures from a company's stored public-page facts (see Research.kept_facts): what a page shows while
    the fundamentals source is busy. Empty without them."""
    if not kept:
        return {}
    pick = {"market_cap_cr": "market_cap", "pe": "pe", "roe": "roe", "roce": "roce", "div_yield": "div_yield", "net_margin": "net_margin",
            "opm": "opm", "debt_cr": "debt", "debt_equity": "debt_equity", "low52": "low52", "high52": "high52"}
    from ..stock_pages import shown_roe
    kept = {**kept, "roe": shown_roe(kept)}
    return {k: kept.get(v) for k, v in pick.items() if kept.get(v) is not None}


def _long_day(v):
    """An ISO date as the page writes dates ("12 Dec 1980"), else as given (R54-010: "Listed since 1980-12-12")."""
    try:
        d = date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return v
    return f"{d.day} {d:%b %Y}"


def market_open(region: str, now: datetime | None = None) -> bool:
    """Whether a market is trading now (its hours, on one of its trading days)."""
    from zoneinfo import ZoneInfo
    from ..data.calendar import is_trading_day
    from ..data.markets import BY_ID
    m = BY_ID.get(region)
    if not m or not m.get("hours"):
        return False
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(m["tz"]))
    from ..stock_pages import close_of
    return is_trading_day(region, local.date()) and m["hours"]["open"] <= local.strftime("%H:%M") < close_of(region, local.date())


def market_today(region: str, now: datetime | None = None) -> str:
    """The market's own calendar day now (India's or New York's), as an ISO date."""
    from zoneinfo import ZoneInfo
    from ..data.markets import BY_ID
    tz = (BY_ID.get(region) or {}).get("tz") or "UTC"
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(tz)).date().isoformat()


def session_on(region: str, day: str) -> bool:
    """Whether the market has a session on that day (its holidays and special sessions counted)."""
    from ..data.calendar import had_session
    try:
        return had_session(region, date.fromisoformat(day))
    except Exception:
        return True


def session_between(region: str, after: str, upto: str) -> bool:
    """Whether the market had a session after one day, up to and with another."""
    try:
        a, b = date.fromisoformat(after), date.fromisoformat(upto)
    except ValueError:
        return True
    return (b - a).days > 14 or any(session_on(region, (a + timedelta(days=n)).isoformat()) for n in range(1, (b - a).days + 1))


def session_day(at, region: str) -> str | None:
    """The trading day (in the market's own zone) a quote's time falls on; None without a readable time."""
    from zoneinfo import ZoneInfo
    from ..data.markets import BY_ID
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00")) if at else None
    except ValueError:
        return None
    if t is None:
        return None
    tz = ZoneInfo((BY_ID.get(region) or {}).get("tz") or "UTC")
    return (t if t.tzinfo else t.replace(tzinfo=tz)).astimezone(tz).date().isoformat()


def change_2dp(price, prev, given=None) -> float | None:
    """A day change in percent to two places, rounded half up from its decimal value: the level against the previous
    close when both are known, else the change as given. The tile and the market read quote this one figure (R24-006:
    the NIFTY tile showed +0.47% for a move of +0.476% while the read said +0.48%)."""
    from decimal import ROUND_HALF_UP, Decimal
    try:
        v = (float(price) / float(prev) - 1) * 100 if price is not None and prev else (float(given) if given is not None else None)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if v is None or v != v or v in (float("inf"), float("-inf")):
        return None
    return float(Decimal(repr(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


CLOSED_KEEP = 10 * 60             # seconds a quote read after the market closed is reused by every page (LIVE5-001)
CLOSED_LONG = 12 * 3600           # ...and up to this long while the market's latest settled session is still the one it was read in (rel1)
_closed_quotes: dict[tuple[str, str], tuple[float, dict, str | None]] = {}
_closed_lock = threading.Lock()


def _settled_day(region: str) -> str | None:
    """The market's latest completed, settled session (its close doesn't change until the next one), or None when it can't be said."""
    try:
        from ..last_session import latest_day
        return latest_day(region)
    except Exception:
        return None


def _closed_quote(region: str, symbol: str, now: float | None = None) -> dict | None:
    """A quote read since the market closed: within CLOSED_KEEP, or within CLOSED_LONG while the latest settled session is still the
    one it was read in (rel1, LIVE9B-010: before the next open every page read 24 quotes, each with its daily candles, from the broker
    again, and the home page's India tiles and watchlist stayed grey for 8-17 s). None otherwise."""
    hit = _closed_quotes.get((region, symbol))
    if not hit:
        return None
    age = (now if now is not None else time.time()) - hit[0]
    if age < CLOSED_KEEP or (age < CLOSED_LONG and hit[2] and hit[2] == _settled_day(region)):
        return dict(hit[1])
    return None


def _keep_closed_quote(region: str, symbol: str, q: dict, now: float | None = None) -> None:
    day = _settled_day(region)
    with _closed_lock:
        if len(_closed_quotes) > 4000:
            _closed_quotes.clear()
        _closed_quotes[(region, symbol)] = (now if now is not None else time.time(), dict(q), day)


def forget_closed_quotes() -> None:
    with _closed_lock:
        _closed_quotes.clear()


def last_session_move(q: dict | None, bars: list[dict] | None, region: str = "IN", now: datetime | None = None) -> dict | None:
    """An Indian quote with the last completed session's close and change when the market hasn't traded today (before the
    open, a weekend, a holiday): the broker's previous close has already rolled over to that session's close, so its own
    change reads 0 (R34-001: "0 (0.00%) on the day" at 08:30 IST beside +3.44%). The move is the latest completed
    session's close against the one before it (see last_session.move): from the stored daily candles, with the quote's
    close appended when the candles end before the quote's session, so the price, the change, the percent and `change_day`
    are always of one pair of closes (R41A: a candle copy that ended on 15 Oct gave 16 Oct's price 15 Oct's change). While
    the market trades, or once today's session has its quote, the quote is returned as it is."""
    if not q or q.get("price") is None or region != "IN" or market_open(region, now):
        return q
    today = market_today(region, now)
    if session_day(q.get("at"), region) == today:
        return q
    from .. import last_session
    m = last_session.move(bars, q, region, now)
    if m is None:
        return q
    return {**q, "price": m["close"], "prev_close": m["prev_close"], "change": m["change"], "change_pct": m["change_pct"],
            "change_day": m["day"]}


LEVEL_DELAYED = 5 * 60    # seconds after which today's index level, read while the market trades, is "as of" its time, not live


def index_level(name: str, q: dict, region: str, now: datetime | None = None) -> dict:
    """One index's tile: its level and change with the session they are of. `stale`: the market is open today and this
    quote is still a previous session's, so its change is that session's and is never shown as today's (R7T-003: SENSEX
    "−1.44% today" after 9 Oct's open was 8 Oct's move); `live`: the quote is today's while the market trades;
    `settling`: the level is of the session whose closing prints are still settling, as a stock page says it (R16B-002)."""
    day = session_day(q.get("at"), region)
    is_open = market_open(region, now)
    today = market_today(region, now)
    hi = q.get("high52")
    price = q["price"]
    if hi and q.get("high") and q["high"] > hi:
        hi = q["high"]                          # today's high above the year's: the year's high is today's
    from .. import stock_pages
    settling = stock_pages.settling(region, now)
    at, pre_close = q.get("at"), False
    close_at = _close_time(day, region)
    if close_at is not None:
        try:
            t = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
            t = t if t.tzinfo else t.replace(tzinfo=close_at.tzinfo)
            if t > close_at:
                at = close_at.isoformat()          # a level is never stamped later than its session's close (R30-002)
            elif not is_open and t < close_at - timedelta(minutes=5) and (now or datetime.now(timezone.utc)) >= close_at:
                pre_close = True                   # the session has closed but this level is from before the close
        except (TypeError, ValueError):
            pass
    # LIVE14A-001: today's level read over LEVEL_DELAYED ago while the market trades is not live: it is "as of" its time (a source
    # that stopped sending newer ones kept 10:52 ET under "Live index levels" and "today" for 3.7 h)
    delayed = False
    if is_open and day == today and q.get("at"):
        try:
            t0 = datetime.fromisoformat(str(q["at"]).replace("Z", "+00:00"))
            t0 = t0 if t0.tzinfo else t0.replace(tzinfo=timezone.utc)
            delayed = ((now or datetime.now(timezone.utc)) - t0).total_seconds() > LEVEL_DELAYED
        except (TypeError, ValueError):
            pass
    return {"name": name, "price": price, "change_pct": change_2dp(price, q.get("prev_close"), q.get("change_pct")),
            "prev_close": q.get("prev_close"), "high52": hi, "low52": q.get("low52"),
            "from_high_pct": ((price / hi - 1) * 100) if hi else None, "at": at, "day": day,
            "live": bool(is_open and day == today and not delayed), "delayed": delayed,
            "stale": bool(is_open and (day is None or day < today)),
            "settling": bool(settling and (day is None or day == settling)), "pre_close": pre_close}


def _close_time(day: str | None, region: str) -> datetime | None:
    """When the market closed on a day (ISO), in its own zone; None on a day without a close."""
    from datetime import date as _date
    from zoneinfo import ZoneInfo
    from ..data.markets import BY_ID
    from ..stock_pages import close_of
    try:
        d = _date.fromisoformat(day)
        hh, mm = (close_of(region, d) or "").split(":")
        return datetime.combine(d, dtime(int(hh), int(mm)), ZoneInfo((BY_ID.get(region) or {}).get("tz") or "UTC"))
    except (TypeError, ValueError):
        return None


def _fy(label: str) -> str:
    m = re.search(r"(\d{4})", str(label))
    return f"FY{m.group(1)[2:]}" if m else str(label)


def _series(cols: list, vals: list, n: int = 8) -> list[dict]:
    out = [{"y": _fy(c), "v": v} for c, v in zip(cols, vals) if v is not None and "TTM" not in str(c)]
    return out[-n:]


def inr(v: float) -> str:
    """Indian digit grouping: 1905432 -> 19,05,432."""
    s = f"{abs(v):.0f}"
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return ("-" if v < 0 else "") + (head + "," + tail if head else tail)


def _item(label, value, unit="x", note=None):
    """One Key numbers figure. A percentage the source gives in whole numbers ("-12%": its compounded growth rates
    and price returns) says so with `dp` 0, so it is never shown as a precise "-12.0%"."""
    out = {"label": label, "value": num(value), "unit": unit}
    if note:
        out["note"] = note
    if unit in ("%", "%±") and isinstance(value, str) and re.fullmatch(r"\s*[-+−]?\d+\s*%?\s*", value):
        out["dp"] = 0
    return out


TTM_YOY = "Last 12 months vs the 12 before"
TTM = "Last 12 months"
NOT_MEANINGFUL = 1000.0          # as stock_pages.NOT_MEANINGFUL: a change beyond ±1,000% is arithmetic on next to nothing


def _latest_yoy(s: dict, what: str) -> dict:
    """ "Latest YoY": the latest reported quarter against the same quarter a year before when there are quarterly
    results, else the latest year against the one before, with the periods it compares (R38-002)."""
    ly = s.get("latest_yoy") or {"sales": s.get("sales_yoy"), "profit": s.get("profit_yoy")}
    of = f"Half-year to {ly['of']}" if ly.get("basis") == "half" and ly.get("of") else ly.get("of")          # a small company that files twice a year (ov r32)
    out = _item("Latest YoY", ly.get(what), "%±", of)
    if of:
        out["period"] = of
    if out["value"] is not None and abs(out["value"]) > NOT_MEANINGFUL:          # ov r35, as the public page and the decks say it (Avidbank: +60,640.0%)
        out |= {"value": None, "text": "n/m", "note": "Not meaningful: the same period a year before is next to nothing"}
    return out


def _groups(*groups) -> list[dict]:
    out = []
    for title, items in groups:
        items = same_rounding([i for i in items if i["value"] is not None or i.get("text")])
        if items:
            out.append({"title": title, "items": items})
    return out


def same_rounding(items: list[dict]) -> list[dict]:
    """One rounding for one kind of figure in a row: the compounded growth rates (3Y, 5Y, 10Y CAGR, the price's 1Y to 10Y) of a group
    are all whole numbers when the source gave any of them in whole numbers (LIVE4-013 partial: "3Y CAGR +7.1% · 5Y +7.8% · 10Y CAGR
    +7%"), never a precise-looking "+7.0%" beside them. The latest year-on-year figure is another kind and keeps its decimal, and so
    is the price's last year, worked out here from the daily closes (Release 225: the source's "+8%" was drawn "+8.0%" beside it, a decimal nobody
    worked out)."""
    rates = [i for i in items if i.get("unit") == "%±" and i.get("label") not in ("Latest YoY", "1Y") and i.get("value") is not None]
    if any(i.get("dp") == 0 for i in rates):
        ids = {id(i) for i in rates}
        items = [{**i, "dp": 0} if id(i) in ids else i for i in items]
    return items


def _of(item: dict, period: str | None, more: str | None = None) -> dict:
    """A Key numbers item with the period it is of, said under its label and to the AI read (DD-015: a P/E on the last
    12 months sat beside margins of the last reported year, none of them saying so). A note it has already stays; `more` is
    a fact added to it (RC6-012: the quarter whose other income is in the earnings behind a P/E)."""
    if not period or item.get("value") is None:
        return item
    return {**item, "period": period, "note": item.get("note") or (f"{period}. {more}" if more else period)}


def _pe_item(item: dict, why: str | None) -> dict:
    """A P/E the figures don't settle (screener.checked_pe) shows no number and says why in a line, as the public page does (LIVE2-025)."""
    return {**item, "note": f"Not shown: {why[:1].lower() + why[1:]}."} if why and item.get("value") is None else item


from .estimates import surprise_shown      # noqa: E402  (the surprise from the two printed figures)


def _gain(item: dict, why: str | None) -> dict:
    """acc131 (LIVE23A-004): a margin or growth rate on profit that is mostly a one-off gain shows "n/m (gain-driven)" with the reason, as the P/E does."""
    if not why:
        return item
    # (Release 266: Lasa's four losing quarters read "gain-driven")
    return {**item, "value": None, "text": "n/m (a loss)" if why.endswith("are a loss") else "n/m (gain-driven)", "note": f"Not meaningful: {why}"}


def _nm(item: dict, nm: dict | None, unit_word: str = "₹") -> dict:
    """A growth rate off a tiny base as "n/m", with the base it starts from (DD-018), else the item as it is."""
    if not nm:
        return item
    base = nm.get("from")
    amount = f"{unit_word}{base:,.0f} cr" if isinstance(base, (int, float)) and unit_word == "₹" else str(base)
    return {**item, "value": None, "text": "n/m", "note": f"Not meaningful: from a base of {amount} in {nm.get('year')}"}


def _month_of(label) -> "datetime | None":
    from datetime import datetime
    for f in ("%b %Y", "%B %Y"):
        try:
            return datetime.strptime(str(label).strip(), f)
        except ValueError:
            continue
    return None


def filed_npa(symbol: str, region: str = "IN") -> dict:
    """deck127 (LIVE22 A, SBIN: the page's "stale · Sep 2024" beside the deck's Sep 2026 filed 1.4% / 0.4%): a lender's gross and net NPA as
    filed for the latest quarter (the stored sector figures, sector_metrics: the figure the theme decks print), {"gnpa": (value, period label),
    "nnpa": ...}; {} with none stored. Stored reads only, nothing is fetched."""
    try:
        from . import sector_metrics
        got = ((sector_metrics.stored(region, symbol) or {}).get("metrics")) or {}
    except Exception:
        return {}
    out = {}
    for k in ("gnpa", "nnpa"):
        fig = got.get(f"{k}_f")
        if isinstance(fig, dict) and isinstance(fig.get("v"), (int, float)) and fig.get("period"):
            out[k] = (float(fig["v"]), str(fig["period"]))
    return out


def bank_metrics(scr: dict | None, filed: dict | None = None) -> list[dict]:
    """A bank's own measures, where its reported tables have them (DD-013: ROCE and "Sales" for HDFC Bank, and none of its
    asset quality): gross and net NPA from the latest quarter that gives them, net interest income (interest earned less
    interest paid) over average total assets for the latest year, and deposits. CASA and capital adequacy aren't in the
    tables, so they aren't shown."""
    from .screener import _row
    out = []
    qt = (scr or {}).get("quarters") or {}
    for label, key in (("Gross NPA", "Gross NPA"), ("Net NPA", "Net NPA")):
        vals = _row(qt, key)
        at = next((i for i in range(len(vals) - 1, -1, -1) if vals[i] is not None), None)
        # deck127: the figure as filed for a later quarter than the page's table has is the one shown (one number per metric, the deck's)
        fig = (filed or {}).get("gnpa" if key == "Gross NPA" else "nnpa")
        if fig:
            page_end = _month_of(qt["cols"][at]) if at is not None and at < len(qt.get("cols") or []) else None
            fig_end = _month_of(fig[1])
            if fig_end and (page_end is None or fig_end > page_end or (fig_end == page_end and stale_quarter(qt["cols"], at))):
                out.append({**_item(label, fig[0], "%"), "period": f"Quarter to {fig[1]}",
                            "note": f"Quarter to {fig[1]}, as filed by the bank (the figure its theme decks print)"})
                continue
        if at is not None and at < len(qt.get("cols") or []):
            item = {**_item(label, vals[at], "%"), "period": f"Quarter to {qt['cols'][at]}", "note": f"Quarter to {qt['cols'][at]}"}
            if stale_quarter(qt["cols"], at):
                # (acc113, LIVE20-008) older than two reported quarters: kept with a red "stale" mark and its date, never as today's figure
                item = {**item, "stale": str(qt["cols"][at]), "note": f"Stale: last reported in the {half_years.word(half_years.per(qt))} to {qt['cols'][at]}"}
            out.append(item)
    pl, bal = (scr or {}).get("pl") or {}, (scr or {}).get("balance") or {}
    years = [i for i, c in enumerate(pl.get("cols") or []) if str(c).strip().upper() != "TTM"]
    rev, paid = _row(pl, "Revenue", "Sales"), _row(pl, "Interest")
    if years:
        i = years[-1]
        fy = str(pl["cols"][i]).strip()
        bcols = [str(c).strip() for c in bal.get("cols") or []]
        assets = dict(zip(bcols, _row(bal, "Total Assets")))
        prev = str(pl["cols"][years[-2]]).strip() if len(years) > 1 else None
        avg = [v for v in (assets.get(fy), assets.get(prev)) if v]
        nii = rev[i] - paid[i] if i < len(rev) and i < len(paid) and rev[i] is not None and paid[i] is not None else None
        if nii is not None and avg:
            out.append({**_item("Net interest income / assets", nii / (sum(avg) / len(avg)) * 100, "%"), "period": f"Year to {fy}",
                        "note": f"Year to {fy}: interest earned less interest paid, over average total assets (not the bank's own NIM)"})
        dep = assets and dict(zip(bcols, _row(bal, "Deposits")))
        if dep and bcols and dep.get(bcols[-1]):
            out.append({**_item("Deposits", dep[bcols[-1]], "cr"), "period": f"as of {bcols[-1]}", "note": f"as of {bcols[-1]}"})
    return out


SHARE_JUMP, ASSET_JUMP = 0.25, 0.40      # a year whose share count and total assets rose by this much: a merger or acquisition


def merger_year(scr: dict | None, sym: str = "") -> dict | None:
    """The latest year in the last five whose share count (share capital over the face value, which a bonus issue also
    raises) rose by SHARE_JUMP or more while its total assets rose by ASSET_JUMP or more: shares issued to take over
    another business, so growth across that year isn't like-for-like (DD-013: HDFC Bank's FY24, HDFC Ltd merged in;
    sales FY22 to FY24 went from ₹1,35,936 cr to ₹2,83,649 cr). {"year", "shares", "assets", "with"}, or None. A bonus
    issue raises the share count without the assets, and is no merger."""
    from .screener import _row
    bal = (scr or {}).get("balance") or {}
    cols = [str(c).strip() for c in bal.get("cols") or []]
    eq, assets = _row(bal, "Equity Capital"), _row(bal, "Total Assets")
    found = None
    for i in range(max(1, len(cols) - 5), len(cols)):
        if i == len(cols) - 1 and cols[i][:3] != cols[i - 1][:3]:
            continue                                   # a half-year column after the last year ("Sep 2026"): not a year of its own
        e0, e1 = (eq[i - 1], eq[i]) if i < len(eq) else (None, None)
        a0, a1 = (assets[i - 1], assets[i]) if i < len(assets) else (None, None)
        if e0 and e1 and a0 and a1 and e1 / e0 - 1 >= SHARE_JUMP and a1 / a0 - 1 >= ASSET_JUMP:
            found = {"year": cols[i], "shares": round((e1 / e0 - 1) * 100), "assets": round((a1 / a0 - 1) * 100)}
    if found:
        into = next((v.get("name") or k for k, v in MERGED.items() if v.get("into_symbol") == sym.upper()), None)
        if into:
            found["with"] = f"{into} merged into it"
    return found


def merger_note(m: dict | None, window_years: list[str], fy_end: str | None = None) -> str | None:
    """The caveat for a growth rate whose years include a merger year (see merger_year), else None."""
    if not m or m["year"] not in window_years[1:]:
        return None
    why = f"{m['with']}: " if m.get("with") else ""
    return (f"Includes {m['year']}: {why}the share count rose {m['shares']}% and total assets {m['assets']}% that year, so this "
            "isn't like-for-like growth")


def base_effects(scr: dict | None) -> list[dict]:
    """Quarters lifted (or held down) by one-off items, from the quarterly table: other income at least twice the median
    of the other quarters shown and a sizeable part of the profit before tax, or a tax rate 8 points or more from the
    median. [{"quarter", "text"}]: plain facts the AI read and the page's "Latest YoY" note give beside a change measured
    against such a quarter (DD-016: RELIANCE's -24.6% profit YoY against Jun 2025, whose ₹15,119 cr of other income was
    about four times the usual and whose tax rate was 17%)."""
    from statistics import median
    from .screener import _row
    qt = (scr or {}).get("quarters") or {}
    cols, per = [str(c).strip() for c in qt.get("cols") or []], half_years.word(half_years.per(qt))
    oi, pbt, tax = _row(qt, "Other Income"), _row(qt, "Profit before tax"), _row(qt, "Tax %")
    out = []
    for i, col in enumerate(cols):
        bits = []
        others = [v for j, v in enumerate(oi) if j != i and v is not None]
        o, p = (oi[i] if i < len(oi) else None), (pbt[i] if i < len(pbt) else None)
        if o is not None and len(others) >= 3 and (m := median(others)) > 0 and o >= 2 * m and p and p > 0 and (o - m) >= 0.15 * p:
            bits.append(f"other income of ₹{inr(o)} crore against a median of ₹{inr(m)} crore in the other {per}s shown")
        rates = [v for j, v in enumerate(tax) if j != i and v is not None]
        t = tax[i] if i < len(tax) else None
        if t is not None and len(rates) >= 3 and abs(t - (mt := median(rates))) >= 8:
            bits.append(f"a tax rate of {t:.0f}% against a median of {mt:.0f}%")
        if bits:
            out.append({"quarter": col, "text": f"{col} had {' and '.join(bits)}: a change measured against {col} is against a {per} moved by them.",
                        **({"other_income": bits[0]} if bits[0].startswith("other income") else {})})
    return out


def pe_one_off_note(effects: list[dict], scr: dict | None) -> str | None:
    """What the P/E on the last four reported quarters has in it, when one of those quarters had other income at least twice
    the usual and a sizeable part of the profit before tax (base_effects): "Sep 2025 had other income of ₹81,507 crore against a
    median of ₹2,360 crore in the other quarters shown". The P/E is the close over those quarters' earnings per share, a gain
    booked in one of them included, so a company that booked a demerger's gain shows a P/E of 1.2 (RC6-012: TMPV). A plain
    fact beside the figure, no judgement. None when none of the four had such a lift."""
    cols = [str(c).strip() for c in ((scr or {}).get("quarters") or {}).get("cols") or []]
    last4 = set(cols[-(12 // half_years.per(scr)):])
    hit = next((e for e in effects if e.get("other_income") and e["quarter"] in last4), None)
    return f"{hit['quarter']} had {hit['other_income']}" if hit else None


def one_cap(symbol: str, cap_cr: float | None, price: float | None) -> float | None:
    """A company's market value in crore on the share count the peers table and the screens use (the stored page's value over its price),
    at this page's price, so the page says one figure (LIVE9B-016: TCS ₹8.69 lakh cr in its header, ₹8.70 lakh cr in Peers and Screens).
    The page's own when the index has no row for it, or its count is far off the page's own (a split or a bad read)."""
    if not cap_cr or not price or price <= 0:
        return cap_cr
    try:
        from .. import screens
        r = next((x for x in screens.load_index("IN").get("rows") or [] if x.get("symbol") == symbol), None)
        icap, iprice = num((r or {}).get("market_cap")), num((r or {}).get("price"))
    except Exception:
        return cap_cr
    if not icap or not iprice or icap <= 0 or iprice <= 0:
        return cap_cr
    shares = icap / iprice
    mine = shares * price
    return mine if abs(mine / cap_cr - 1) <= 0.02 else cap_cr


def at_live_price(s: dict, live: float | None, symbol: str | None = None, since=None) -> dict:
    """The fundamentals summary re-priced at the live price, so the market value, P/E, P/B and dividend yield on a
    company's page agree with the price at the top of it. The fundamentals source prices its ratios once a day; the
    reported numbers behind them (earnings, book value, dividend) don't move with the price, so each ratio scales with it.
    Across a split or bonus (`symbol`, with an ex-date after `since`) or a move too large for a day's the ratios can't
    follow the price: the price is still the close shown, the market value and P/E (a split changes neither) stay as
    read, and what rests on the old per-share price (P/B, dividend yield) is left out, as is the book value per share
    and the face value (both on the old share count, beside a price on the new one); past a move too large for a day's nothing read at the old
    price is kept."""
    from ..stock_pages import MOVE_BOUNDS, can_reprice
    old = s.get("price")
    if not live or live <= 0 or not old or old <= 0:
        return s
    if not can_reprice(old, live, "IN", symbol, since):
        out = dict(s, price=live, pb=None, div_yield=None, book_value=None, face_value=None)   # per share, on the old count
        if not MOVE_BOUNDS[0] <= live / old <= MOVE_BOUNDS[1]:
            out.update(pe=None, market_cap_cr=None)
        return out
    k = live / old
    out = dict(s, price=live)
    if s.get("pe") is not None:
        out["pe"] = live / s["pe_eps"] if s.get("pe_eps") else s["pe"] * k          # (rel225: never a rounded P/E scaled on)
    if s.get("book_value") and s["book_value"] > 0:
        out["pb"] = live / s["book_value"]
    if s.get("div_yield") is not None:
        out["div_yield"] = s["div_yield"] / k
    if s.get("market_cap_cr") is not None:
        out["market_cap_cr"] = s["market_cap_cr"] * k
    return out


def _no_yield(c: dict, why: str) -> dict:
    """The page without a dividend yield, and why."""
    out = {**c, "metrics": [{**g, "items": [{**i, "value": None, "note": why} if i["label"] == "Div yield" else i for i in g["items"]]} for g in c.get("metrics") or []]}
    return {**out, "summary": {**out["summary"], "div_yield": None}} if isinstance(out.get("summary"), dict) else out


def with_dividend_yield(c: dict, divs: list[dict], today: str, listed: bool = False) -> dict:
    """The page's dividend yield: the regular dividends a share with an ex-date in the last twelve months (the corporate actions on the same page)
    over the price, by the one rule (app/dividends.py); a special dividend is left out and shown apart, with its amount and day, and the payout
    ratio says which dividends it is of (invest236: Costco's 3.40% and 172% were mostly a $30 one-off). Without those dividends the source's
    figure stays, labelled as its own, unless the company's dividends list was read (`listed`, India) and holds none in the year: that is a real
    0%, as its public page and its deep dive say (RC7-006: the page kept the source's 1.0% beside their 0.00%)."""
    from .. import dividends as rules
    from ..stock_pages import dividend_list
    price = num(((c.get("quote") or {}).get("price")))
    india = c.get("region", "IN") == "IN"
    # India's amounts are as declared: per share after a later split or bonus (the US history is adjusted already)
    year = rules.year(dividend_list(divs, restate=india), today)
    if year is None:
        return c
    parted = rules.parted_words(None, year)
    if not year["count"] and parted:             # every payment of the year was the whole company's: no yield of today's company to show
        return _no_yield(c, parted)
    has = lambda label: any(i["label"] == label for g in c.get("metrics") or [] for i in g["items"])       # noqa: E731
    if not year["count"] and listed and price and india:
        out = _set_metric(c, "Div yield", 0.0, "No dividend with an ex-date in the last 12 months")
        if isinstance(out.get("summary"), dict):
            out["summary"] = {**out["summary"], "div_yield": 0.0}
        return out
    if not year["count"] or not price:
        what = "From the last reported year's dividends, special ones included" if india else "From the company's stated yearly dividend"
        note = what if has("Div yield") else None
        from .. import demergers
        left = [a["ex_date"] for a in demergers.since("IN", str(c.get("symbol") or ""), (date.fromisoformat(today[:10]) - timedelta(days=365)).isoformat(), today[:10])
                if demergers.named(a)] if india and note else None
        if left:                                 # the source's figure is of the whole company's dividends
            return _no_yield(c, f"Not shown: a business was split off on {rules.day_words(left[-1])}, and the source's figure counts the whole company's dividends")
        if note and not india:
            # acc126 (LIVE22 A N-16: WBHC "0.00%, the company's stated yearly dividend" beside "$1.35 a share in the last 12 months" in its Corporate
            # actions card): a stated 0 with no dividend list behind it is not a fact; a yield is only shown from the payments listed
            zero = any(i["label"] == "Div yield" and i.get("value") in (0, 0.0) for g in c.get("metrics") or [] for i in g["items"])
            if zero:
                return {**c, "metrics": [{**g, "items": [{**i, "value": None, "note": "Not shown: the page's dividend list wasn't read, so a stated 0% isn't taken as the yield"}
                                                         if i["label"] == "Div yield" else i for i in g["items"]]} for g in c.get("metrics") or []]}
        return _set_metric(c, "Div yield", None, note) if note else c
    cur = "₹" if india else "$"
    regular = year["regular"]
    y = round(regular / price * 100, 2)
    amount = f"{regular:,.2f}" if india else f"{regular:,.3f}".rstrip("0").rstrip(".") if regular < 10 else f"{regular:,.2f}"
    amount = amount.removesuffix(".00")
    apart = [f"{rules.money(s['amount'], cur)} ({rules.day_words(s['date'])})" for s in year["specials"]]
    note = f"{cur}{amount} a share in the last 12 months" if regular else "No regular dividend in the last 12 months"
    if apart:
        note = (f"Regular dividends: {note}" if regular else note) + f". Apart from it: {'a special dividend' if len(apart) == 1 else 'special dividends'} of {' and '.join(apart)} a share"
    year_ago = (date.fromisoformat(today[:10]) - timedelta(days=365)).isoformat()
    if any(d.get("converted") for d in divs or [] if d.get("kind") == "dividend" and year_ago < str(d.get("ex_date")) <= today):
        note += "; payments missing from the US listing's history are converted from the home listing's at that day's rate"
    if parted:
        note += f". {parted}"
    out = _set_metric(c, "Div yield", y, note)
    eps = num(next((i.get("value") for g in c.get("metrics") or [] for i in g["items"] if i["label"] == "EPS TTM"), None))
    if has("Payout ratio"):
        if not india and eps and eps > 0:
            # the dividends of the last twelve months over the earnings of the same twelve months (NVDA: the source's 3.5%
            # beside $0.52 of dividends and $7.91 of earnings a share, 6.6%)
            said = f"{cur}{regular:,.2f} of {'regular ' if apart else ''}dividends a share in the last 12 months over {cur}{eps:,.2f} of earnings a share"
            if apart:
                said += f"; with the special {'dividend' if len(apart) == 1 else 'dividends'} {round(year['total'] / eps * 100, 1):g}%"
            out = _set_metric(out, "Payout ratio", round(regular / eps * 100, 1), said)
        elif apart:
            blank = {"value": None, "note": "Not shown: the source's ratio may count the special dividend"}
            out = {**out, "metrics": [{**g, "items": [{**i, **blank} if i["label"] == "Payout ratio" else i for i in g["items"]]} for g in out["metrics"]]}
    if isinstance(out.get("summary"), dict):
        out["summary"] = {**out["summary"], "div_yield": y}
    return out


def with_sector_panel(c: dict) -> dict:
    """acc126 (LIVE22 A 014 / 008: a bank's page with no CET1 or NIM and a gross NPA of Sep 2024 beside the Banks deck's Sep 2026; a REIT's page with no
    FFO or P/FFO): the page reads the company's filed sector figures (sector_metrics, the same stored piece the deck reads). A bank's gross and net NPA
    are the filing's when it has them (one number per metric, as the deck says), with CET1 and the net interest margin as filed; a property owner
    gets its price over FFO (market value over the FFO the company reports or the filing gives, said which). Nothing is worked out without a piece."""
    try:
        from . import sector_metrics as SM
        piece = SM.stored(c.get("region") or "IN", c.get("symbol") or "")
    except Exception:
        return c
    got = (piece or {}).get("metrics") or {}
    if not got:
        return c
    groups = [dict(g, items=list(g["items"])) for g in c.get("metrics") or []]
    fig = lambda k: got[k] if isinstance(got.get(k), dict) and got[k].get("v") is not None else None     # noqa: E731
    if c.get("region", "IN") == "IN":
        bank = next((g for g in groups if g.get("title") == "Banking"), None)
        if bank is None:
            if not any(fig(k) for k in ("gnpa_f", "nnpa_f", "cet1", "nim")):
                return c
            bank = {"title": "Banking", "items": []}
            groups.append(bank)
        def put(label, f):
            item = {**_item(label, f["v"], "%"), "period": f["period"], "note": f"{f['period']}, as filed"}
            for n, i in enumerate(bank["items"]):
                if i["label"] == label:
                    bank["items"][n] = item
                    return
            bank["items"].append(item)
        for label, key in (("Gross NPA", "gnpa_f"), ("Net NPA", "nnpa_f"), ("CET1 ratio", "cet1"), ("NIM", "nim")):
            if fig(key):
                put(label, fig(key))
    elif fig("ffo") and (cap := num(c.get("market_cap"))) and cap > 0:
        ffo = fig("ffo")
        basis = "the company's own reported FFO" if ffo.get("basis") == "reported" or (got.get("ffo") or {}).get("basis") == "reported" else "FFO derived from the filing (net income plus depreciation less property gains)"
        pffo = round(cap / 1e6 / ffo["v"], 1) if ffo["v"] > 0 else None
        items = [{**_item("P/FFO", pffo, "x"), "period": ffo.get("period"), "note": f"Market value over {basis}, {ffo.get('period')}: FFO ${ffo['v']:,.0f} million"}] if pffo else []
        if fig("ffo_share"):
            items.append({**_item("FFO / revenue", fig("ffo_share")["v"], "%"), "period": fig("ffo_share").get("period"), "note": fig("ffo_share").get("period")})
        # rev144 (LIVE25 A, Realty Income: its AI read's risk was "the payout ratio is 222.9% of EPS", a REIT's dividends over earnings after
        # depreciation): a property owner pays from its FFO, so the page gives its dividends over FFO (the yield times P/FFO) and says why
        y = num(next((i.get("value") for g in groups for i in g["items"] if i["label"] == "Div yield"), None))
        if pffo and y is not None and y > 0:
            items.append({**_item("Dividends / FFO", round(y * pffo, 1), "%"), "period": ffo.get("period"),
                          "note": f"The last 12 months' regular dividends over {basis}, {ffo.get('period')}: a REIT pays from FFO, not from earnings after depreciation"})
            for g in groups:
                g["items"] = [dict(i, note=(str(i.get("note") or "") + "; a REIT pays from FFO, so see Dividends / FFO").lstrip("; "))
                              if i["label"] == "Payout ratio" else i for i in g["items"]]
        if items:
            groups.append({"title": "Property owner", "items": items})
    return {**c, "metrics": groups}


THIN_BLANK = ("P/E", "P/B", "Beta", "1Y return", "Stock price CAGR", "Dividend yield", "Div yield")


def without_thin_ratios(c: dict) -> dict:
    """acc126 (LIVE22 A N-15/N-09: WBHC, one price of $550.00 with no trade in weeks: P/E 28.3 beside an EPS of $7.12, beta 5.32, +214% in a year):
    a share that trades on under 10 days in 30 has no price a ratio can be made on. Its P/E, P/B, beta and year's return are left out, with the
    reason, on the page and in the read's facts; the reported figures (EPS, book value, margins) stay."""
    if not c.get("thin_trading"):
        return c
    note = c.get("thin_why") or "Not shown: this share has hardly traded in recent weeks, so its price says little"
    groups = []
    for g in c.get("metrics") or []:
        groups.append({**g, "items": [{**i, "value": None, "note": note} if i.get("label") in THIN_BLANK and i.get("value") is not None else i for i in g["items"]]})
    return {**c, "metrics": groups}


def _set_metric(c: dict, label: str, value: float | None, note: str | None) -> dict:
    """A copy of the page with one Key numbers item given a new value (None keeps it) and a note."""
    groups = []
    for g in c.get("metrics") or []:
        items = [{**i, **({"value": value} if value is not None else {}), **({"note": note} if note else {})} if i["label"] == label else i
                 for i in g["items"]]
        groups.append({**g, "items": items})
    return {**c, "metrics": groups}


def own_year_change(bars: list[dict] | None) -> float | None:
    """The share price's change over a year, in percent, from daily closes: the last one against the last on or before the same date a year
    earlier. The one rule for both markets, the public page's chart included (Release 236: a US page gave its source's own figure, Apple
    +26.0% against +26.9% on the public page)."""
    from .key_facts import _year_ago
    then, last = (_year_ago(bars), num(bars[-1].get("c"))) if bars else (None, None)
    return (last / then - 1) * 100 if then and last else None


def reported_growth(scr: dict | None, bars: list[dict] | None) -> dict:
    """Sales and profit compounded over the last 3, 5 and 10 reported years (the deep dive's and the AI read facts' own
    sums), and the price's change over a year of daily candles. Empty for what can't be worked out."""
    out: dict = {}
    if scr:
        try:
            from ..deepdive import numbers
            nums = numbers(scr)
            out.update({k: v for k, v in (nums.get("growth") or {}).items() if v is not None})
            if nums.get("growth_nm"):
                out["nm"] = nums["growth_nm"]      # rates off a tiny base, said n/m (DD-018)
        except Exception:                 # a page that can't be read this way keeps the source's own figures
            pass
    if bars:
        year = own_year_change(bars)
        if year is not None:
            out["price_1y"] = year
    return out


US_VENUE = re.compile(r"NASDAQ|NYSE|NEW YORK|AMEX|ARCA|BATS|CBOE|OTC|\bUS\b", re.I)
_VENUES = ((re.compile(r"NASDAQ|^NMS$|^NGM$|^NCM$", re.I), "Nasdaq"), (re.compile(r"ARCA|^PCX$", re.I), "NYSE Arca"),
           (re.compile(r"AMEX|NYSE AMERICAN|^ASE$", re.I), "NYSE American"), (re.compile(r"BATS|CBOE|^BTS$", re.I), "Cboe"),
           (re.compile(r"NYSE|NEW YORK|^NYQ$", re.I), "NYSE"), (re.compile(r"OTC", re.I), "OTC"))


def one_a_company(rows: list[dict]) -> list[dict]:
    """The broker's stocks as the company search gives them: each under its own symbol, never the series it trades in (SALASAR-BE), and once, as its NSE listing where it has
    one (the search gave SALASAR on BSE and SALASAR-BE on NSE as two companies)."""
    from ..us_ticker import canon_in
    out: dict[str, dict] = {}
    for r in rows:
        sym = canon_in(r["symbol"])
        had = out.get(sym)
        if had is None or had["exchange"] != "NSE" and r["exchange"] == "NSE":
            out[sym] = {"symbol": sym, "name": re.sub(r"\s*-\s*$", "", str(r["name"] or "")) or sym, "exchange": r["exchange"], "region": "IN"}          # ("HMT -": the broker's name, cut)
    return list(out.values())


def venue_name(ex: str | None) -> str | None:
    """A US exchange in its everyday name: the profile's "NASDAQ NMS - GLOBAL MARKET" reads "Nasdaq" (R76-008)."""
    for pat, name in _VENUES:
        if ex and pat.search(ex):
            return name
    return ex


FOREIGN_TICKER = re.compile(r"\.(MI|L|PA|DE|F|AS|BR|SW|TO|V|AX|HK|T|KS|SS|SZ|NS|BO|MC|LS|VI|ST|OL|CO|HE|IR|SA|MX|JO|TA|SI|KL|BK|JK|NZ|TW)$")   # a home-market ticker (ENI.MI)


def _fx(frm: str, to: str) -> float | None:
    """Units of `to` per unit of `frm`, from the day's stored rates (rupees per unit of each); None when either is
    missing."""
    if frm == to:
        return 1.0
    try:
        from ..pricing import rates
        got = rates()
        a, b = got.get(frm) if frm != "INR" else 1.0, got.get(to) if to != "INR" else 1.0
        return float(a) / float(b) if a and b else None
    except Exception:
        return None


def us_listing(profile: dict, listing: dict | None, metrics: dict, fx=_fx) -> dict:
    """One listing per US symbol: the US one the page's price, chart and dividends are of. A foreign company's US
    ticker (an ADR: Eni's E) has a profile of its home listing (AIM Italia, in euros), so its exchange, currency and
    52-week range come from the US listing instead, its market value is converted at the day's rate (left out without
    one), and `foreign` says the results are in another currency (Eni, 8 Oct 2026: "Last close EUR53.96", the ADR's
    dollars, with a 52-week range of EUR14.54 to EUR25.02 from Milan)."""
    lst = listing or {}
    home = (profile.get("currency") or "USD").upper()
    cur = (lst.get("currency") or "USD").upper()
    foreign = home != cur
    ex = profile.get("exchange")
    if lst.get("exchange") and (foreign or not US_VENUE.search(ex or "")):
        ex = lst["exchange"]
    lo, hi = num(metrics.get("52WeekLow")), num(metrics.get("52WeekHigh"))
    # the listed symbol's own range when the fundamentals' range is another listing's: an ADR's home market, or another
    # class of the same company (R7T-001: BRK-B's page showed Class A's $698,000-$806,102 beside a $511 price)
    own_lo, own_hi, px = num(lst.get("low52")), num(lst.get("high52")), num(lst.get("price"))
    if foreign or lo is None or hi is None or (px and not plausible_range(px, lo, hi) and plausible_range(px, own_lo, own_hi)):
        lo, hi = own_lo, own_hi
    cap = profile.get("marketCapitalization")
    rate = fx(home, cur) if cap else None
    return {"exchange": venue_name(ex), "currency": cur, "reporting_currency": home, "foreign": foreign,
            "range52": {"low": lo, "high": hi}, "market_cap": cap * 1e6 * rate if cap and rate else None}


def plausible_range(price, low, high) -> bool:
    """Whether a 52-week range can be this share's: the price within a third below its low or half above its high (a
    range from another class of shares, or another listing, is off by far more)."""
    p, lo, hi = num(price), num(low), num(high)
    if not p or p <= 0 or lo is None or hi is None or lo <= 0 or hi < lo:
        return False
    return lo * 0.67 <= p <= hi * 1.5


def with_today_range(c: dict) -> dict:
    """The page's 52-week range checked against its price and taking in today's high and low: a range that can't be this
    share's is left out (R7T-001), and one the day has already traded beyond is widened to the day's high or low, so the
    price never sits below the year's low (R7T-007: RELIANCE "52-wk low ₹1,160.80" with the day's low at ₹1,160.20)."""
    rng, q = c.get("range52") or {}, c.get("quote") or {}
    px, lo, hi = num(q.get("price")), num(rng.get("low")), num(rng.get("high"))
    if lo is None and hi is None:
        return c
    if px and not plausible_range(px, lo, hi):
        return {**c, "range52": {"low": None, "high": None}}
    d_lo, d_hi = num(q.get("low")), num(q.get("high"))
    for v in (d_lo, d_hi, px):
        if v and v > 0:
            lo = v if lo is None else min(lo, v)
            hi = v if hi is None else max(hi, v)
    return {**c, "range52": {**rng, "low": lo, "high": hi}}


def us_year_range(given: dict, candles: list[dict] | None, price=None) -> dict:
    """A US company's 52-week range on the one rule every page uses: the lowest low and highest high of the closed sessions
    of exactly the last 365 days (stock_pages.year_low_high), as its public page works it out. R13-008: the app gave KO's
    low as 65.87, the fundamentals source's range reaching 367 days back to 7 Oct 2025, against the public page's 66.00.
    The given range stands when there are no candles, or theirs can't be this share's."""
    from .. import stock_pages
    try:
        bars = stock_pages.closed_bars(list(candles or []), "US")
    except Exception:
        bars = list(candles or [])
    lo, hi = stock_pages.year_low_high(bars) if bars else (None, None)
    px = num(price) or (num(bars[-1].get("c")) if bars else None)
    if lo is None or hi is None or (px and not plausible_range(px, lo, hi)):
        return given
    return {"low": lo, "high": hi}


US_LENDERS = ("bank","banking", "financial services", "insurance", "capital markets", "thrift", "credit", "mortgage", "lending")


def is_lender(scr: dict | None = None, industry: str | None = None) -> bool:
    """A bank, lender or insurer: its reported tables have "Financing Profit" or "Financing Margin" lines (India), or
    its industry says so (the US). EBITDA and debt-to-equity don't describe such a business (R7O-001)."""
    if scr:
        if scr.get("bank"):
            return True
        for table in ("pl", "quarters"):
            if any(str(k).lower().startswith("financing") for k in ((scr.get(table) or {}).get("rows") or {})):
                return True
    low = str(industry or "").lower()
    return bool(low) and any(w in low for w in US_LENDERS)


_OLD_STAKE = re.compile(r"\bas of (?:\w+ )?(\d{4})\b[^.!?]*\b(?:owned|owns|held|holds)\b[^.!?]*\d+(?:\.\d+)?\s?%", re.I)


def without_old_stake(about, holding: dict | None):
    """A company's About text (a string, or an encyclopedia entry with an "extract") without a sentence that quotes who owned
    what "as of" a year older than the shareholding the page itself shows ("As of 2024, Tata Sons owned 71.74%" beside a
    2026 table): the page's own, newer figure stands, and a year-old one beside it reads as a contradiction (round 39)."""
    year = re.search(r"\b(\d{4})\b", str((holding or {}).get("as_of") or ""))
    if not year or not about:
        return about

    def clean(text):
        if not isinstance(text, str):
            return text
        kept = [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
                if not ((m := _OLD_STAKE.search(x)) and int(m.group(1)) < int(year.group(1)))]
        return " ".join(kept)
    if isinstance(about, dict):
        return {**about, "extract": clean(about.get("extract"))} if "extract" in about else about
    return clean(about)


JUMP_SHARE = 0.6              # a class move is one quarter's filing: that quarter holds this much of both groups' change over the year


def _one_jump(a: list | None, b: list | None) -> bool:
    """Whether two groups' stakes changed places in a single quarter of the last year, not little by little."""
    if not a or not b or len(a) != len(b) or any(v is None for v in (*a, *b)):
        return True                                    # no quarters to look at: the year's change speaks alone, as before
    da, db_ = a[-1] - a[0], b[-1] - b[0]
    return any(da and db_ and (x1 - x0) / da >= JUMP_SHARE and (y1 - y0) / db_ >= JUMP_SHARE for x0, x1, y0, y1 in zip(a, a[1:], b, b[1:]))


def class_move_note(rows: list[dict], quarters: dict | None = None) -> str | None:
    """A note when two holder classes moved by about the same amount in opposite directions over the year (ICICIBANK,
    Jun 2026: FIIs -13.0 and Public +14.6 points while a depositary bank, 16.03%, appeared among the named holders):
    that is how a holder reclassified from one class to another shows, not buying or selling of that size (R7O-012).
    `quarters`: each group's stake at the last five quarter ends. Release 225: HDFC Bank's foreign holders fell every quarter (48.4, 47.7, 44.1,
    41.8, 39.4) while funds bought, and the note called it a move between classes: that happens in one quarter's filing or not at all."""
    moved = [r for r in rows or [] if isinstance(r.get("change"), (int, float)) and abs(r["change"]) >= 5]
    for i, a in enumerate(moved):
        for b in moved[i + 1:]:
            if (a["change"] > 0) != (b["change"] > 0) and _one_jump((quarters or {}).get(a["label"]), (quarters or {}).get(b["label"])) and abs(a["change"] + b["change"]) <= max(2.5, 0.2 * abs(a["change"])):
                down, up = (a, b) if a["change"] < 0 else (b, a)
                return (f"{down['label']} {down['change']:+.1f} and {up['label']} {up['change']:+.1f} points almost offset each other. "
                        "That is how a holder moved from one class to the other in the company's filings shows (for example a "
                        "depositary bank holding the shares behind its depositary receipts), not buying or selling of that size. "
                        "The named holders list shows who.").replace("-", "−")
    return None


def us_pe(price, eps_ttm, source_pe):
    """A US company's P/E as the page's price over the page's own EPS TTM, so the two figures on the page agree
    (R6O-008: AAPL "P/E 37.98" beside "EPS TTM $8.72" at $339.37, which is 38.9). Within 1% of each other the
    source's figure stands (the same EPS, a price a few cents apart); without both, the source's P/E."""
    p, e, src = num(price), num(eps_ttm), num(source_pe)
    if p and e and e > 0:
        mine = round(p / e, 2)
        return src if src and abs(src / mine - 1) <= 0.01 else mine
    return source_pe


def insider_view(ins: list[dict], n: int = 8) -> dict | None:
    """The latest insider trades and their net: the net is the sum of exactly the rows shown, so the header and the
    table agree (AAPL, 8 Oct 2026: "Net +2,08,772 shares" over 40 filings above 8 rows that all sold, -1,39,005)."""
    # Release 225: each row says what it was (the filing's own code), its price and the day it was done, and the net is of open-market
    # purchases and sales only: share units turning into shares, tax withheld in shares and gifts are no one's trade (AAPL read "Net -18,853"
    # when 2,512 shares were sold in the market)
    rows = [{"name": t.get("name"), "change": num(t.get("change")), "date": t.get("transactionDate") or t.get("filingDate"), "filed": t.get("filingDate"),
             "what": INSIDER_CODES.get(str(t.get("transactionCode") or "").strip().upper()[:1]), "code": (str(t.get("transactionCode") or "").strip().upper() or None),
             "price": num(t.get("transactionPrice")) or None}
            for t in ins if num(t.get("change"))][:n]
    if not rows:
        return None
    coded = any(r["code"] for r in rows)
    trades = [r for r in rows if r["code"] in ("P", "S")] if coded else rows
    return {"net": sum(r["change"] for r in trades), "count": len(rows), "trades": len(trades) if coded else None, "rows": rows}


# the SEC's Form 4 transaction codes, in plain words
INSIDER_CODES = {"P": "Bought in the market", "S": "Sold in the market", "M": "Options or share units turned into shares", "X": "Options exercised",
                 "C": "Converted into shares", "F": "Shares kept back for tax", "A": "Granted by the company", "G": "Gift", "D": "Returned to the company",
                 "J": "Other change", "I": "Trade by a plan", "W": "Inherited or willed"}


def _public(row: dict) -> dict:
    return {k: v for k, v in row.items() if k != "_t"}


def _stored_dividends_in(sym: str) -> list[dict]:
    """An Indian company's dividends as its Corporate actions card has them stored (no read of any source), or none."""
    try:
        from .. import corp_actions
        return corp_actions.actions_for("IN", sym, None, fetch=False)
    except Exception:
        return []


def _yahoo_in(sym: str) -> str:
    """Yahoo's ticker for an Indian stock: NSE symbol.NS, or a BSE code.BO."""
    return f"{sym}.BO" if sym.isdigit() else f"{sym}.NS"


def us_peers(sym: str, listed: list) -> list[str]:
    """Similar US companies: for one of the largest US companies, the others of that size in its sector first (Apple:
    Microsoft, NVIDIA, Broadcom); then the data source's peers in its narrow industry that are in the S&P 500 (a stray
    or delisted ticker is left out); at most 8 (R5O-020: Apple's were only storage and server makers)."""
    from .. import universes
    try:
        rows = {r[0]: r[2] for r in universes.sp500_doc()["rows"]}
    except Exception:
        rows = {}
    big = next((p["symbols"] for p in universes.PRESETS.get("US", []) if p["id"] == "us_mega"), [])
    same_size = [s for s in big if s != sym and sym in big and rows.get(s) and rows.get(s) == rows.get(sym)]
    narrow = [x for x in listed if isinstance(x, str) and x and x != sym and (not rows or x in rows)]
    return list(dict.fromkeys(same_size + narrow))[:8]



# companies that no longer trade, with what became of them (known facts: the exchanges' notices). A page opened for one
# says so instead of showing it as live (DD-012: HDFC Ltd opened with "Market value ₹5.04 lakh cr" and "Test a strategy")
MERGED = {"HDFC": {"name": "HDFC Ltd", "into": "HDFC Bank", "into_symbol": "HDFCBANK", "on": "2023-07-13"}}
_GONE = re.compile(r"\s*\((merged|delisted|amalgamated|suspended)\)\s*$", re.I)


def tidy_name(name: str) -> str:
    """A company name as the fundamentals source can run it together ("Housing Development Finance CorporationLtd(Merged)"):
    a space before "Ltd" or "Limited" glued to the word before it, and before a bracket (DD-012)."""
    out = re.sub(r"(?<=[a-z])(Ltd|Limited)\b", r" \1", str(name or ""))
    return re.sub(r"(?<=\S)\(", " (", out).strip()


def delisted_of(sym: str, name: str | None) -> dict | None:
    """{"on", "into", "into_symbol"} (each when known) for a company that no longer trades: one of MERGED, or one whose
    name the fundamentals source marks "(Merged)" or "(Delisted)"; None for a listed company."""
    known = MERGED.get(sym.upper())
    m = _GONE.search(tidy_name(name or ""))
    if not known and not m:
        return None
    return {"how": "merged" if known or m.group(1).lower() in ("merged", "amalgamated") else m.group(1).lower(),
            **{k: v for k, v in (known or {}).items() if k != "name"}}


NEW_LISTING_DAYS = 340         # a share whose first daily candle is this recent has traded for under a year (the page asks 370 days)


def listing_day(bars: list[dict] | None, today: date | None = None) -> str | None:
    """The first trading day of a share listed within the last year, from a year's daily candles (they start well after
    the year began); None for an older share or without candles. Its "52-week" range is the range since listing (DD-011)."""
    first = str((bars or [{}])[0].get("t") or "")[:10]
    try:
        d = date.fromisoformat(first)
    except ValueError:
        return None
    return first if ((today or ist_date()) - d).days <= NEW_LISTING_DAYS else None


def first_session(q: dict | None, bars: list[dict] | None, region: str = "IN") -> bool:
    """Whether a quote is of a share's first session: daily candles, and none of them before the quote's day. That session's
    "previous close" is the listing auction's price (the day's open), not a close (DD-010)."""
    day = session_day((q or {}).get("at"), region)
    return bool(day and bars) and not any(str(b.get("t") or "")[:10] < day for b in bars)


def against_issue(q: dict, issue) -> dict:
    """A first session's quote changed against the issue price (`ref` "issue"), as the exchange's IPO pages count it
    (DD-010: TONBO "-2.26%" against the ₹1,160 open, +62% on its ₹700 issue price); without an issue price, no change
    is given, rather than one against the open."""
    px, base = num(q.get("price")), num(issue)
    if not px or not base or base <= 0:
        return {**q, "prev_close": None, "change": None, "change_pct": None}
    return {**q, "prev_close": base, "change": round(px - base, 2), "change_pct": change_2dp(px, base), "ref": "issue", "change_day": None}


def balance_before(scr: dict | None, day: str) -> bool:
    """Whether the latest balance sheet column ("Mar 2026") ends before `day`: its share capital then predates a listing
    on that day, and the shares issued in the IPO aren't in it (DD-011)."""
    from .screener import balance_ends_before
    return balance_ends_before(scr, day)


def reported_quarters(rows: list[dict], today: str, n: int = 4) -> list[dict]:
    """The last `n` reported quarters, oldest first: one row per quarter (R84-001: NVDA's list repeated "Jun 2026" with the
    same figures, so "4 of 4 quarters beat" counted three), none dated after today, each with both figures."""
    seen, out = set(), []
    for e in rows:                                      # newest first, as the source sends them
        p = str(e.get("period") or "")
        if e.get("actual") is None or e.get("estimate") is None or not p or p[:10] > today or p in seen:
            continue
        seen.add(p)
        out.append(e)
        if len(out) == n:
            break
    return out[::-1]

_CUT_WORDS = ("lakh", "crore", "billion", "million", "trillion", "percent", "market", "markets", "investors", "shares", "stocks",
              "points", "sensex", "nifty", "rupee", "dollar", "session", "trade", "trading", "record", "wealth")
_HEAD_STOP = {"the", "a", "an", "to", "of", "in", "on", "as", "for", "and", "amid", "after", "at", "by", "with", "is", "are", "its", "today"}


def whole_words(title: str) -> str:
    """A headline that the feed cut off in the middle of a word ("...wipes out Rs 3 lak") ends at its last whole word,
    with "…" (DE-017)."""
    t = str(title or "").rstrip()
    m = re.search(r"\s([A-Za-z]{2,})$", t)
    if m and m.group(1).lower() not in _CUT_WORDS and any(w.startswith(m.group(1).lower()) for w in _CUT_WORDS):
        return t[:m.start()].rstrip(" ,;:-–") + "…"
    return t


def _head_words(h: str) -> set[str]:
    return {w[:4] for w in re.findall(r"[a-z0-9]+", str(h or "").lower()) if w not in _HEAD_STOP and len(w) > 1}


_NO_SOURCE = {"", "null", "none", "undefined", "nan", "n/a", "-", "unknown"}


def news_source(v) -> str | None:
    """A headline's source as the feed gives it, or None for an empty one or a stand-in ("null": LIVE7B-005's "5 Nov · null")."""
    s = " ".join(str(v or "").split())
    return None if s.lower() in _NO_SOURCE else s


def grouped(items: list[dict], alike: float = 0.6) -> list[dict]:
    """Headlines with near-repeats folded into the first (newest) one, which carries `similar` (how many it stands for):
    DE-017: five or six "Sensex falls…" stories one under another. Two headlines are alike when `alike` of the shorter
    one's words (the small ones left out, each by its first four letters, so "falls" and "falling" agree) are in the other."""
    out: list[tuple[set, dict]] = []
    for h in sorted(items, key=lambda x: str(x.get("at") or ""), reverse=True):
        h = {**h, "headline": whole_words(h.get("headline") or ""), "source": news_source(h.get("source"))}
        w = _head_words(h["headline"])
        hit = next((kept for words, kept in out if w and words and len(w & words) / min(len(w), len(words)) >= alike), None)
        if hit is not None:
            hit["similar"] = hit.get("similar", 0) + 1
            continue
        out.append((w, h))
    return [h for _, h in out]


class Research:
    def __init__(self, kite: KiteService | None, finnhub=None, yahoo=None, screener=None, news=None, wiki=None):
        self.kite = kite
        self.finnhub = finnhub or Finnhub()
        self.yahoo = yahoo or Yahoo()
        self.screener = screener or Screener()
        self.news = news or GoogleNews()
        self.wiki = wiki or Wikipedia()

    # ---------- helpers ----------
    def _kite(self) -> bool:
        return bool(self.kite and self.kite.ready())

    # what a task is for, said without a provider's name: a source that fails tells the page "prices" or "news" is missing
    WHAT = {"q": "prices", "kq": "prices", "k1y": "prices", "y": "prices", "listing": "prices",
            "m": "financials", "fin": "financials", "earn": "financials", "scr": "financials",
            "news": "news", "wiki": "the company profile", "peers": "similar companies", "rec": "analyst ratings",
            "ins": "insider trades", "cal": "earnings dates"}

    @staticmethod
    def _run(tasks: dict) -> tuple[dict, list[dict]]:
        """Run {name: (source_name, fn)} in parallel; returns results and a per-source status list. A failed source also
        carries `what`: what its tasks were for ("prices", "news"), so a page can say what is missing without the source's name."""
        return Research._collect(Research._start(tasks))

    @staticmethod
    def _start(tasks: dict) -> dict:
        """Start {name: (source_name, fn)} on the pool; _collect waits for them."""
        wait = rate_wait()          # a request's short rate-limit wait goes with its tasks onto the pool's threads
        return {k: (src, _pool.submit(with_rate_wait(wait, fn))) for k, (src, fn) in tasks.items()}

    @staticmethod
    def _collect(futures: dict) -> tuple[dict, list[dict]]:
        results, status, lost = {}, {}, {}
        for k, (src, f) in futures.items():
            try:
                results[k] = f.result(timeout=25)
                status.setdefault(src, {"source": src, "ok": True, "error": None})
            except SourceError as e:
                results[k] = None
                status[src] = {"source": src, "ok": False, "error": str(e), "busy": bool(e.busy)}
                lost.setdefault(src, []).append(k)
            except Exception as e:  # a parsing surprise in one source mustn't sink the page
                results[k] = None
                # a broker turn not reached in time or a call that ran out of time is a busy source, not a missing company (LIVE4-004)
                status[src] = {"source": src, "ok": False, "error": f"Unexpected error ({e.__class__.__name__}).", "busy": busy_error(e)}
                lost.setdefault(src, []).append(k)
        for src, keys in lost.items():
            status[src]["what"] = list(dict.fromkeys(Research.WHAT[k] for k in keys if k in Research.WHAT))
        return results, list(status.values())

    # ---------- search ----------
    # the app's own lists of companies: (q, region) -> [{symbol, name, exchange, match}], best first. Set by main.
    local_search = None
    # a BSE scrip code -> the NSE symbol of the same company, when it is listed on both (500325 -> RELIANCE). Set by main.
    nse_twin = None
    renamed_in = None         # (old NSE symbol) -> the company's symbol now (stock_pages.renamed_to), set by main
    # (region, symbol) -> the company's last stored figures (the public page's facts, however old) or None. Set by main. A page whose
    # fundamentals source is busy shows these meanwhile, never a page cut down to the name in capitals (LIVE4-004)
    kept_facts = None

    def _name_in(self, sym: str, *said: dict | None) -> str:
        """An Indian company's name: the first source that gives one (its symbol again is no name), else the one its public page is under, so a
        busy source never leaves a page titled "BIGBLOC"."""
        got = next((n for x in said if (n := str((x or {}).get("name") or "").strip()) and n.upper() != sym), None)
        if got:
            return got
        try:
            from .. import stock_pages
            hit = stock_pages.find("IN", sym)
        except Exception:
            hit = None
        return (hit[1].get("name") if hit else None) or (self._kept("IN", sym) or {}).get("name") or sym

    def _industry_in(self, sym: str, scr: dict | None, kept: dict | None) -> str | None:
        """An Indian company's industry, the narrowest name of the exchange's own classification: from the figures just read, else its stored
        page, else its row in the market's stored list. The page always answered None, though all three hold it (30 Dec 2026)."""
        path = (scr or {}).get("industry_path") or (kept or {}).get("industry") or (self._kept("IN", sym) or {}).get("industry")
        if path:
            return str(path[-1])
        try:
            from .. import stock_pages
            row = stock_pages._sized_view("IN")["own"].get(sym) or {}
        except Exception:                 # no list kept yet
            row = {}
        return row.get("industry") or row.get("sector") or None

    def _kept(self, region: str, sym: str) -> dict | None:
        try:
            return self.kept_facts(region, sym) if callable(self.kept_facts) else None
        except Exception:
            return None

    def search(self, q: str, region: str) -> list[dict]:
        """Up to 10 companies for what's typed: a symbol, a name or a short name ("HDFC Bank", "Infy", "Apple"). India
        from the exchanges' lists (the broker's, else the companies stored); the US from the list of US companies,
        topped up by the search sources and ranked the same way (name_search)."""
        q = q.strip()
        if len(q) < 1:
            return []
        if region == "IN":
            if self._kite():
                rows = [r for r in self.kite.search(q, allow_fno=False, limit=15) if r["type"] == "EQ"]
                return one_a_company(rows)[:10]
            local = self._local(q, "IN")
            if local:
                return [_public(r) for r in local]
            rows = [x for x in self.yahoo.search(q) if str(x["symbol"]).endswith((".NS", ".BO"))
                    and x.get("quoteType") == "EQUITY"]
            return [{"symbol": x["symbol"].rsplit(".", 1)[0], "name": x.get("longname") or x.get("shortname"),
                     "exchange": "NSE" if x["symbol"].endswith(".NS") else "BSE", "region": "IN"} for x in rows[:10]]
        local = self._local(q, "US")
        if local and local[0]["_t"] <= name_search.NAME:      # the name or symbol itself: no need to ask anyone else
            return [_public(r) for r in local]
        found = []
        if self.finnhub.ready():
            try:
                rows = [x for x in self.finnhub.search(q) if "." not in x.get("symbol", "")
                        and x.get("type") in ("Common Stock", "ETP", "ADR", "")]
                found = [{"symbol": x["symbol"], "name": x.get("description") or x["symbol"], "exchange": "US",
                          "region": "US"} for x in rows]
            except SourceError:
                pass
        if not found:
            try:
                rows = [x for x in self.yahoo.search(q) if x.get("exchange") in US_EXCHANGES
                        and x.get("quoteType") in ("EQUITY", "ETF")]
            except SourceError:
                if not local:
                    raise
                rows = []
            found = [{"symbol": x["symbol"], "name": x.get("longname") or x.get("shortname") or x["symbol"],
                      "exchange": x.get("exchDisp") or "US", "region": "US"} for x in rows]
        mine = {r["symbol"] for r in local}
        found = [{**r, "_t": name_search.tier_of(q, r["symbol"], r["name"], "US")} for r in found if r["symbol"] not in mine]
        both = sorted(local + found, key=lambda r: r["_t"])        # stable: each source's own order among equals
        return [_public(r) for r in both[:10]]

    def _local(self, q: str, region: str) -> list[dict]:
        """The app's own list's answers, each with its group in `_t`; none when the list isn't available."""
        if not self.local_search:
            return []
        try:
            got = self.local_search(q, region) or []
        except Exception as e:                  # the list is down: the search sources still answer
            print("research search: own list unavailable,", region, e)
            return []
        return [{"symbol": r["symbol"], "name": r.get("name") or r["symbol"], "exchange": r.get("exchange") or region,
                 "region": region, "_t": r.get("match", name_search.WORDS)} for r in got[:10]]

    # ---------- quotes ----------
    def page_quotes(self, region: str, symbols: list[str]) -> dict[str, dict]:
        """`quotes` for a page that is read: see page_quotes_pending."""
        return self._with_kept(region, symbols, self.quotes(region, symbols))

    def page_quotes_pending(self, region: str, symbols: list[str]) -> tuple[dict[str, dict], list[str]]:
        """quotes_pending for a page that is read (Release 242): a stock none of the sources answered for carries the last price we read
        ourselves, with its own time and marked `kept` (last_prices.py), instead of a blank. Never for an alert, an order or a paper trade:
        those ask `quotes`, and get none."""
        got, pending = self.quotes_pending(region, symbols)
        return self._with_kept(region, symbols, got), pending

    @staticmethod
    def _with_kept(region: str, symbols: list[str], got: dict | None) -> dict:
        from .. import last_prices
        from ..us_ticker import canon
        got = dict(got or {})
        for s in dict.fromkeys(canon(region, x) for x in symbols if x.strip()):
            if (got.get(s) or {}).get("price") is None and s in got:
                old = last_prices.last(region, s)
                if old:
                    got[s] = old
        return got

    def _keep_prices(self, region: str, got: dict) -> None:
        from .. import last_prices
        for s, q in got.items():
            last_prices.keep(region, s, q)

    def quotes(self, region: str, symbols: list[str]) -> dict[str, dict]:
        return self.quotes_pending(region, symbols)[0]

    def quotes_pending(self, region: str, symbols: list[str]) -> tuple[dict[str, dict], list[str]]:
        """({symbol: quote or None}, the symbols whose source was busy: asked again in a moment, not "no price"). LIVE5-001: a
        results page priced 240 rows 24 a call, each stock one read of a source allowed 90 a minute, on the pool's threads
        with a job's 8 s wait for each; the reads past the source's budget came back None, so 28 rows and every row "Show 50
        more" added kept the day before's close for good. Now a page's reads wait only the request's second for the source,
        a stock whose read was refused for the budget is said to be pending (the page asks for it again), and once the
        market has closed each stock's quote of the session is kept CLOSED_KEEP for every page (the close doesn't change)."""
        from ..us_ticker import canon
        symbols = [canon(region, s) for s in symbols if s.strip()][:24]
        if not symbols:
            return {}, []
        if region == "IN" and self._kite():
            closed = not market_open(region)
            # the market closed: each stock's quote of the last session, once worked out, serves every page until the next session (rel1)
            kept = {s: q for s in symbols if closed and (q := _closed_quote(region, s)) is not None}
            ask = [s for s in symbols if s not in kept]
            if not ask:
                return kept, []
            try:
                # one read of the broker's feed shared by everyone for a few seconds, not one for each page open (LIVE-1: the pages
                # read their prices again each minute)
                got = quote_share.read(self.kite, ask)
            except Exception:
                got = None
            if got is not None:
                self._keep_prices(region, got)
                if not closed:
                    return got, []
                # perf142 (LIVE24 B: the corporate actions page's 24 small companies took 6.9 s after the close, each one's daily candles read
                # from the broker in turn): the last session's change is worked out within PAGE_BUDGET; the rest are said to be pending (the
                # page asks for them again in a moment) and worked out behind the request, kept for every page as before
                out, late, began = dict(kept), [], time.monotonic()
                for s, q in got.items():
                    if time.monotonic() - began > self.PAGE_BUDGET:
                        late.append((s, q))
                        continue
                    out[s] = self._last_session(s, q)
                    if out[s] and out[s].get("price") is not None:
                        _keep_closed_quote(region, s, out[s])
                if late:
                    self._close_behind(region, late)
                return out, [s for s, _ in late]
        out: dict[str, dict | None] = {}
        pending: list[str] = []
        closed = not market_open(region)
        todo = []
        for s in symbols:
            kept = _closed_quote(region, s) if closed else None
            if kept is not None:
                out[s] = kept
            else:
                todo.append(s)

        def one(sym):
            # Yahoo first: peers and watchlists would use up Finnhub's 60 calls a minute
            try:
                q = self.yahoo.meta(_yahoo_in(sym) if region == "IN" else sym)
                return {**q, "delayed": True} if region == "IN" and q else q       # the broker's feed isn't answering: said on the page
            except SourceError:
                if region == "US" and self.finnhub.ready():
                    q = self.finnhub.quote(sym)
                    if q.get("c"):
                        return {"price": q.get("c"), "change": q.get("d"), "change_pct": q.get("dp"),
                                "prev_close": q.get("pc"), "high": q.get("h"), "low": q.get("l"), "open": q.get("o")}
                raise
        wait = rate_wait()            # a page's short wait for the source goes with each read onto the pool's threads
        futures = {s: _pool.submit(with_rate_wait(wait, lambda s=s: one(s))) for s in todo}
        for s, f in futures.items():
            try:
                q = f.result(timeout=20)
            except SourceError as e:
                if e.busy:
                    pending.append(s)
                out[s] = None
                continue
            except Exception:
                out[s] = None
                continue
            out[s] = q
            if closed and q and q.get("price") is not None and not q.get("edge_stale"):     # a kept mid-session copy is read again (LIVE16A-001)
                _keep_closed_quote(region, s, q)
        self._keep_prices(region, out)
        return out, pending

    # ---------- charts ----------
    def chart(self, region: str, symbol: str, rng: str = "1y", tf: str = "1d", before: str = "") -> dict:
        """Candles for the price chart: a range of daily ones, a recent window of intraday ones, or (with
        `before`) the page of older candles before a time. `more` says whether older candles exist. `live` and `delayed`
        say how current the newest candle is: the broker's are live; the other source's are delayed (MW-1)."""
        got = self._chart(region, symbol, rng, tf, before)
        kite_on = region == "IN" and got.get("source") == "Kite"
        note = None
        if got.get("candles") and tf != "1m":
            from .. import demergers
            note = demergers.said(region, symbol, got["candles"][0]["t"], got["candles"][-1]["t"])
        return {**got, "live": kite_on, "delayed": not kite_on, **({"demerger": note} if note else {})}

    def _chart(self, region: str, symbol: str, rng: str, tf: str, before: str) -> dict:
        """The candles of one timeframe: the broker's for an Indian stock or index while its login is on, else the other
        source's. 3m, 10m, 30m, 2h, 4h, 1W and 1M are built from smaller candles on the exchange's session clock; 1m comes
        in blocks the broker's reads share (KiteService.history_range)."""
        from .. import bar_agg, chart_feed
        from ..chart_data import parse_before
        from ..us_ticker import canon
        base = bar_agg.base_of(tf)
        if tf == "1m" or base == "1m":
            return self._chart_minutes(region, canon(region, symbol), tf, parse_before(before))
        if base != tf:
            got = self._chart_native(region, symbol, rng, base, before)
            return {**got, "tf": tf, "candles": chart_feed.build(got["candles"], region, tf, None, bool(got.get("more")))}
        return self._chart_native(region, symbol, rng, tf, before)

    def _chart_minutes(self, region: str, symbol: str, tf: str, until) -> dict:
        """1-minute (and 3-minute) candles of a company or index: the broker's blocks for an Indian one while its login is
        on, else a week of them from the other source (delayed)."""
        from .. import chart_feed
        inst = None
        if region == "IN" and self._kite():
            inst = self._kite_index(symbol) if symbol in KITE_INDEX else self.kite.equity(symbol) or self.kite.by_symbol(symbol)
        kind = "kite" if inst else "delayed"
        start, end, more = chart_feed.minute_window(tf, kind, until)
        if inst:
            try:
                raw = self.kite.history_range(inst["token"], "1m", start, end)
                return {"currency": "INR", "source": "Kite", "tf": tf, "more": more,
                        "candles": chart_feed.build(raw, region, tf, until, more)}
            except Exception:
                kind = "delayed"
                start, end, more = chart_feed.minute_window(tf, kind, until)
        ysym = _yahoo_in(symbol) if region == "IN" and not symbol.startswith("^") else symbol
        c = _levelled(ysym, self.yahoo._chart(ysym, "1m", chart_feed.MINUTE_REACH["delayed"], "1m", 60))
        raw = chart_feed.between(c["candles"], start, end)
        return {"currency": c["meta"].get("currency") or ("INR" if region == "IN" else "USD"), "source": "Yahoo Finance",
                "tf": tf, "more": more, "candles": chart_feed.build(raw, region, tf, until, more)}

    def _chart_native(self, region: str, symbol: str, rng: str, tf: str, before: str) -> dict:
        from ..chart_data import older, parse_before, window
        from ..us_ticker import canon
        symbol = canon(region, symbol)                   # BRK.B's candles are BRK-B's (R13-001)
        until = parse_before(before)
        # while the market trades, today's daily candle is still forming: read again within a minute, not a copy kept
        # for hours (R7T-006: the 1Y chart had no 9 Oct candle 17 minutes after the open, while 1M and 6M did)
        forming = tf == "1d" and until is None and market_open(region)
        if region == "IN" and self._kite():
            inst = self._kite_index(symbol) if symbol in KITE_INDEX else self.kite.equity(symbol) or self.kite.by_symbol(symbol)
            if inst:
                from ..data import KITE_MAX_DAYS
                days, more = window(tf, rng, until, KITE_MAX_DAYS.get(tf))
                try:
                    bars = self.kite.history(inst["token"], tf, days, ttl=60 if forming else None)
                    if symbol not in KITE_INDEX:
                        # Release 225: as they traded, as the public page's chart is: the broker scales every candle before a dividend above 2%
                        # of the price (ITC's 23 Dec 2025 close drew 388.40 against 407.35), and the chart says it isn't adjusted for dividends
                        from ..stock_pages import broker_as_traded
                        bars = broker_as_traded(bars, symbol)
                    bars = older(bars, until)
                    return {"currency": "INR", "source": "Kite", "tf": tf, "more": more,
                            "candles": self._day_candles(region, symbol, bars, forming, tf, until)}
                except Exception:
                    pass
        from .yahoo import INTERVAL
        days, more = window(tf, rng, until, INTERVAL[tf][1])
        ysym = _yahoo_in(symbol) if region == "IN" and not symbol.startswith("^") else symbol
        c = self.yahoo.chart(ysym, tf, days, ttl=60 if forming else None)
        bars = older(c["candles"], until)
        return {"currency": c["meta"].get("currency") or ("INR" if region == "IN" else "USD"),
                "source": "Yahoo Finance", "tf": tf, "more": more, "candles": self._day_candles(region, symbol, bars, forming, tf, until)}

    def _day_candles(self, region: str, symbol: str, bars: list[dict], forming: bool, tf: str, until) -> list[dict]:
        """The daily candles a chart answers with: a market index's today candle ends on the level the market pulse and Mood
        show, open or closed (LIVE6-004: My space's SENSEX tile said 81,504 +0.49% at 16:01 IST from a candle stored during the
        session, while Mood had the 81,879.40 +0.95% close); any other symbol gets today's candle while the market trades."""
        if tf != "1d" or until is not None:
            return bars
        if any(s == symbol for _, s in INDICES.get(region, [])) or (region == "IN" and symbol in KITE_INDEX):
            return self._with_today(region, symbol, bars, level=True)
        return self._with_today(region, symbol, bars) if forming else bars

    def _kite_index(self, symbol: str) -> dict | None:
        """An Indian index on the broker's feed ({"token"}), by the chart symbol the pages use (^NSEI, ^BSESN)."""
        key = KITE_INDEX.get(symbol)
        if not key:
            return None
        ex, name = key.split(":", 1)
        try:
            row = self.kite.by_symbol(name, ex)
            if row:
                return row
            tok = self.kite.index_token(key)
        except Exception:
            return None
        return {"token": tok} if tok else None

    PAGE_BUDGET = 1.5          # perf142: seconds a page's quotes call spends on last-session changes before the rest go behind it
    _behind_closing: set = set()

    def _close_behind(self, region: str, late: list) -> None:
        """perf142: the last session's change of the quotes a page's call had no time for, worked out on one thread and kept for every
        page (_keep_closed_quote); a symbol already being worked out is not asked twice."""
        with _closed_lock:
            todo = [(s, q) for s, q in late if (region, s) not in self._behind_closing]
            self._behind_closing.update((region, s) for s, _ in todo)
        if not todo:
            return

        def run():
            for s, q in todo:
                try:
                    got = self._last_session(s, q)
                    if got and got.get("price") is not None:
                        _keep_closed_quote(region, s, got)
                except Exception:
                    pass
                finally:
                    with _closed_lock:
                        self._behind_closing.discard((region, s))
        threading.Thread(target=run, daemon=True, name="closed-quotes").start()

    def _last_session(self, sym: str, q: dict | None, bars: list[dict] | None = None) -> dict | None:
        """The quote with the last session's change while India's market hasn't traded today (see last_session_move)."""
        if not q or market_open("IN"):
            return q
        if session_day(q.get("at"), "IN") == market_today("IN"):
            return q                  # today's session's quote: no candles to read (24 broker reads a call after the close, LIVE5-001)
        try:
            if bars is None:
                inst = self.kite.equity(sym) or self.kite.by_symbol(sym)
                bars = self.kite.history(inst["token"], "1d", 15) if inst else None
            return last_session_move(q, bars)
        except Exception:
            return q

    def _live_quote(self, region: str, symbol: str) -> dict | None:
        """The quote of a symbol now: an Indian index from the broker's feed, else the page's own quotes."""
        try:
            if region == "IN" and symbol in KITE_INDEX and self._kite():
                try:
                    return self.kite.index_quotes([KITE_INDEX[symbol]]).get(KITE_INDEX[symbol])
                except Exception:           # the broker's feed refused or down: the delayed level, with its own time (Release 242)
                    pass
            if symbol.startswith("^"):
                return self.yahoo.meta(symbol)
            return (self.quotes(region, [symbol]) or {}).get(symbol)
        except Exception:
            return None

    INDEX_LEVEL_KEEP = 60.0   # seconds an index's level for its chart's today candle is reused (the pulse's own copy first)

    def _index_level(self, region: str, symbol: str) -> dict | None:
        """An index's level now as {"price", "at", ...}: the market pulse's kept reading (the one Mood shows) while it is under
        a minute old and not from before the close, else the live quote, kept INDEX_LEVEL_KEEP seconds (a handful of
        indices, so the store stays small)."""
        name = next((n for n, s in INDICES.get(region, []) if s == symbol), None)
        snap = self._levels_snap
        kept = snap.kept(region) if snap is not None else None
        if name and kept and kept[1] and time.time() - kept[0] < self.INDEX_LEVEL_KEEP:
            row = next((i for i in kept[1] if i.get("name") == name), None)
            if row and row.get("price") and not row.get("pre_close"):
                return {"price": row["price"], "at": row.get("at")}
        store = self.__dict__.setdefault("_index_levels", {})
        hit = store.get((region, symbol))
        if hit and time.time() - hit[0] < self.INDEX_LEVEL_KEEP:
            return hit[1]
        q = self._live_quote(region, symbol)
        if len(store) > 32:
            store.clear()
        store[(region, symbol)] = (time.time(), q)
        return q

    def _with_today(self, region: str, symbol: str, bars: list[dict], level: bool = False) -> list[dict]:
        """Daily candles with today's, from the quote, when the source's last one is a previous session's while the market
        trades (R7T-003: SENSEX's chart had no 9 Oct candle at 09:39 IST). `level`: a market index's, whose today candle also
        closes on the index's level now, the session still trading or closed (LIVE6-004).
        Release 225: that holds past midnight, at the weekend and on a holiday too: the candle of the level's own session ends on the level,
        whatever today is (at 00:06 IST on 25 Dec My space gave NIFTY's 24 Dec close as 25,264, the last trade; Mood had the 25,280.40 close)."""
        today = market_today(region)
        if level and bars and str(bars[-1].get("t", ""))[:10] < today:
            q = self._index_level(region, symbol)
            day, last = session_day((q or {}).get("at"), region), str(bars[-1].get("t", ""))[:10]
            if num((q or {}).get("price")) and day and (day != today or not session_on(region, today)):
                # a reading taken on a shut day carries that day's stamp: it is still the last session's level
                return self._on_level(bars, num(q["price"])) if last == day or (day > last and not session_between(region, last, day)) else bars
        has_today = bool(bars) and str(bars[-1].get("t", ""))[:10] >= today
        if has_today and not level:
            return bars
        q = self._index_level(region, symbol) if level else self._live_quote(region, symbol)
        px = num((q or {}).get("price"))
        if not px or session_day((q or {}).get("at"), region) != today:
            return bars
        if has_today:
            return self._on_level(bars, px) if str(bars[-1].get("t", ""))[:10] == today else bars
        from zoneinfo import ZoneInfo
        from ..data.markets import BY_ID
        t = datetime.fromisoformat(today).replace(tzinfo=ZoneInfo(BY_ID[region]["tz"])).isoformat()
        o = num(q.get("open")) or px
        hi, lo = max(x for x in (num(q.get("high")), o, px) if x), min(x for x in (num(q.get("low")), o, px) if x)
        return [*bars, {"t": t, "o": o, "h": hi, "l": lo, "c": px, "v": num(q.get("volume")) or 0.0}]

    @staticmethod
    def _on_level(bars: list[dict], px: float) -> list[dict]:
        """The candles with the last one ending on the level `px`."""
        b = bars[-1]
        if num(b.get("c")) == px:
            return bars
        hi, lo = num(b.get("h")), num(b.get("l"))
        return [*bars[:-1], {**b, "c": px, "h": max(hi, px) if hi else px, "l": min(lo, px) if lo else px}]

    # ---------- market pulse ----------
    LEVELS_WITHIN = 8.0       # seconds the index levels' reads may take together (R24-001: 20 s each, one after the other)

    def indices(self, region: str, now: datetime | None = None, kite_wait: float | None = None) -> list[dict]:
        """The market's index levels, each with the session it is of (see index_level). India's levels and day moves are
        the broker's live ones, the way NIFTY's spot is read for the option chains; the other source gives the 52-week
        range, and the level itself when the broker is offline. Every read is bounded: LEVELS_WITHIN for all of them, and
        an index whose range hasn't come back by then keeps the broker's level without it. `kite_wait`: the broker's
        request turn is waited for that long at most, else KiteBusy is raised (the pulse then keeps its last levels)."""
        import time as _time
        from .. import last_prices
        from ..kite_service import KiteBusy
        out = []
        deadline = _time.monotonic() + self.LEVELS_WITHIN
        futures = [(name, sym, _index_pool.submit(self.yahoo.meta, sym)) for name, sym in INDICES.get(region, [])]
        live: dict = {}
        if region == "IN" and self._kite():
            keys = [KITE_INDEX[s] for _, s in INDICES["IN"]]
            try:
                live = self.kite.index_quotes(keys) if kite_wait is None else self.kite.index_quotes(keys, max_wait=kite_wait)
            except KiteBusy:
                if kite_wait is not None:
                    raise
                print("index levels: broker quotes unavailable, busy")
            except Exception as e:
                print("index levels: broker quotes unavailable,", str(e)[:120])
        for name, sym, f in futures:
            try:
                m = f.result(timeout=max(0.1, deadline - _time.monotonic()))
            except Exception:
                m = {}
            k = live.get(KITE_INDEX.get(sym, "")) or {}
            if k.get("price") is not None:
                # the level, its previous close and its change all from one reading, so the change is the level's (R24-006)
                m = {**m, **{x: k.get(x) for x in ("price", "prev_close", "change_pct", "high", "low", "at")}}
            if m.get("price") is None:
                m = last_prices.last(region, sym) or {}         # no source answers: the last level we read, with its own day (Release 242)
                if m.get("price") is None:
                    continue
            else:
                last_prices.keep(region, sym, m)
            out.append(self._pinned(region, index_level(name, m, region, now)))
        return out

    PIN_NOISE = 0.0001        # a closed session's level read again within this share of the first reading is that reading (LIVE12A-014)
    PIN_KEEP = 120            # closed sessions' levels kept, the oldest dropped first

    def _pinned(self, region: str, lvl: dict) -> dict:
        """LIVE12A-014: one figure for a closed session's level. The quote source answered the same 17 Nov close as 50,759.42 on one load
        and 50,759.40 on the next; once the session is over and settled, the first reading stands for every later read that differs from
        it by rounding noise only (a real correction, larger, replaces it). A live, settling or pre-close level is never pinned."""
        day = lvl.get("day")
        if lvl.get("live") or lvl.get("settling") or lvl.get("pre_close") or not day or lvl.get("price") is None:
            return lvl
        pins = self.__dict__.setdefault("_level_pins", {})
        key, price = (region, lvl["name"], day), float(lvl["price"])
        was = pins.get(key)
        if was is None or abs(price - was) > abs(was) * self.PIN_NOISE:
            pins[key] = price
            while len(pins) > self.PIN_KEEP:
                pins.pop(next(iter(pins)))
            return lvl
        hi = lvl.get("high52")
        return {**lvl, "price": was, "change_pct": change_2dp(was, lvl.get("prev_close"), lvl.get("change_pct")),
                "from_high_pct": ((was / hi - 1) * 100) if hi else lvl.get("from_high_pct")}

    # ---------- served from memory (R24-001) ----------
    PULSE_FRESH = 15          # seconds the index levels are served from memory before a read behind the page
    PULSE_STALE_WAIT = 60     # seconds after which a page waits for the fresh read instead of answering with the kept levels
    NEWS_FRESH = 300          # ...and the headlines
    _levels_snap = None
    _news_snap = None

    def _snaps(self):
        from .snapshot import Snapshot
        if self._levels_snap is None:
            # levels a minute or more old wait for the fresh read: the first look after a quiet spell (the open) gets
            # this minute's levels, not the ones from the last visit an hour earlier (R32-001: 08:00 levels at 09:20)
            self._levels_snap = Snapshot(self.PULSE_FRESH, give_up=30, wait_after=self.PULSE_STALE_WAIT)
            self._news_snap = Snapshot(self.NEWS_FRESH, give_up=45)
        return self._levels_snap, self._news_snap

    def forget_snapshots(self):
        self._levels_snap = self._news_snap = None

    def indices_now(self, region: str, wait: float = 6.0, now: datetime | None = None) -> tuple[list[dict] | None, float | None]:
        """(the index levels, when they were read): the last read at once, a fresh one started behind it when that is over
        PULSE_FRESH seconds old. Only the first request of a process waits, up to `wait` seconds: None while that read is
        still going. Each level's live and stale marks are worked out now, not when it was read (the open passes)."""
        levels, _ = self._snaps()
        got, at = levels.get(region, lambda: self._levels_read(region), wait)
        if got is None:
            return None, None
        return [index_level(i["name"], i, region, now) for i in got], at

    PULSE_KITE_WAIT = 2.0     # seconds a refresh of levels already kept waits for the broker's turn (as a page's quote)

    def _levels_read(self, region: str) -> list[dict]:
        """A fresh read of the levels for the pulse. Once some are kept: the broker's turn is waited for PULSE_KITE_WAIT
        seconds at most (busy: the kept levels stay, the next request tries again), and an index this read missed keeps
        its last row (with that row's own time, so it's marked stale as it should be) instead of dropping off the page."""
        levels, _ = self._snaps()
        kept = levels.kept(region)
        if not kept or not kept[1]:
            return self.indices(region)
        got = self.indices(region, kite_wait=self.PULSE_KITE_WAIT)
        new, old = {i["name"]: i for i in got}, {i["name"]: i for i in kept[1]}
        return [new.get(n) or old[n] for n, _ in INDICES.get(region, []) if n in new or n in old]

    def headlines_now(self, region: str, wait: float = 3.0) -> list[dict]:
        """The market's headlines from memory, read again behind the page every NEWS_FRESH seconds; none while the first
        read is still going (the page shows the levels without waiting for the news)."""
        _, news = self._snaps()
        try:
            got, _ = news.get(region, lambda: self.headlines(region), wait)
        except SourceError:
            return []
        return got or []

    def sector_moves(self, region: str) -> dict | None:
        """How the market's main sector indices (India: the NSE sector indices the rotation page shows first; the US: the
        S&P 500 sector funds) moved on the day, counted from StratLab's own quotes: {"up", "down", "unchanged", "of",
        "rows"}. None when they can't be read. The market mood may say how many sectors rose or fell only from this
        (R8B-004: "as all sectoral indices turned green" while NIFTY OIL & GAS closed lower)."""
        from ..rotation import CORE_IN, SECTORS, US_NAMES
        rows = []
        try:
            if region == "IN":
                if not self._kite():
                    return None
                names = sorted(CORE_IN | {"NIFTY OIL AND GAS", "NIFTY HEALTHCARE", "NIFTY CONSR DURBL", "NIFTY PVT BANK"})
                got = self.kite.index_quotes([f"NSE:{n}" for n in names])
                rows = [{"name": n, "change_pct": (got.get(f"NSE:{n}") or {}).get("change_pct")} for n in names]
            elif region == "US":
                syms = SECTORS["US"]["members"]
                got = self.quotes("US", syms)
                rows = [{"name": US_NAMES.get(s, s), "change_pct": (got.get(s) or {}).get("change_pct")} for s in syms]
        except Exception as e:
            print("sector moves unavailable:", region, str(e)[:120])
            return None
        rows = [{**r, "change_pct": round(float(r["change_pct"]), 2)} for r in rows if r.get("change_pct") is not None]
        if len(rows) < 5:
            return None
        return {"up": sum(1 for r in rows if r["change_pct"] > 0), "down": sum(1 for r in rows if r["change_pct"] < 0),
                "unchanged": sum(1 for r in rows if r["change_pct"] == 0), "of": len(rows), "rows": rows}

    def headlines(self, region: str, focus: str = "") -> list[dict]:
        """The market's headlines for Pulse and the briefs: stories only, never a site's own title or a third party's
        buying worded as advice ("We're buying the dip in a stock…", R7O-005)."""
        from ..newsletter.content import BUSINESS_WORDS, MARKET_WORDS, OFF_TOPIC

        def ok(title, market_words: bool) -> bool:
            # stories about markets and business only (R43A-006: "NBA tightens betting rules", "Norwegian teen jailed"
            # under Market headlines): none of the briefs' off-topic words; a general web search's result must also name
            # the market (the financial wire's own stories, a company's news among them, don't have to); a focus
            # search keeps what its own words found
            if not title or not plain_headline(title) or (not focus and OFF_TOPIC.search(title)):
                return False
            if focus:
                return True
            if bool(MARKET_WORDS.get(region, MARKET_WORDS["US"]).search(title)):
                return True
            return not market_words and bool(BUSINESS_WORDS.search(title))      # LIVE9A-008: a wire story is still about business
        if region == "US" and self.finnhub.ready() and not focus:
            try:
                return grouped([{"headline": n.get("headline"), "url": n.get("url"), "source": news_source(n.get("source")),
                                 "at": datetime.fromtimestamp(n["datetime"], timezone.utc).isoformat() if n.get("datetime") else None}
                                for n in self.finnhub.market_news()[:60] if ok(n.get("headline"), False)])[:14]
            except SourceError:
                pass
        q = (focus + " " if focus else "") + ("Nifty Sensex India stock market" if region == "IN" else "US stock market")
        return grouped([h for h in self.news.search(q, region, limit=40) if ok(h.get("headline"), True)])[:14]

    # ---------- company profiles ----------
    LAZY = ("news", "about")       # what a lean company page leaves for its second request (see company_more)

    def company(self, region: str, symbol: str, lean: bool = False) -> dict:
        """One company's page figures. `lean`: without the news and the encyclopedia entry, which come from slow
        sources of their own (a news search and an encyclopedia lookup took a company page 9 to 30 s, R10O-009): the
        price, the header and the tables come at once, marked `lazy`, and `company_more` brings the rest."""
        from ..us_ticker import canon
        symbol = canon(region, symbol)                   # one share basis for BRK.B and BRK-B (R13-001)
        out = self._company_in(symbol, lean) if region == "IN" else self._company_us(symbol, lean)
        return {**out, "lazy": list(self.LAZY)} if lean else out

    def company_more(self, region: str, symbol: str) -> dict:
        """What `company(lean=True)` left out: {"news", "wiki", "peers", "sources"} (the peers are in both, as the page has them)."""
        c = self.company(region, symbol)
        return {"news": c.get("news") or [], "wiki": (c.get("about") or {}).get("wiki"), "peers": c.get("peers") or [],
                "sources": c.get("sources") or []}

    def _fundamentals(self, sym: str, bse_code: str | None = None) -> dict:
        """The company's numbers by its symbol; a page opened by a BSE code and shown as its NSE listing falls back to the code
        the source may know it by only (DATA, 4 Nov: 532621 opened as MORARJEE-BZ, an NSE trade-to-trade listing, with no
        financials, though the audit read them under 532621)."""
        try:
            return self.screener.company(sym)
        except SourceError:
            if not bse_code:
                raise
            return self.screener.company(bse_code)

    def _listing_or_none(self, sym: str) -> dict | None:
        try:
            return self.yahoo.meta(sym)
        except Exception:
            return None

    def _us_listing(self, sym: str) -> dict | None:
        """The quote site's listing of `sym` when it is a US one (a name, and not another currency or another market's
        clock), for a US page standing on the listing alone. A bare Indian code (HDFCBANK) or any other market's listing is
        no US company (R2 integration: a two-company link with no market opened HDFC Bank as a US company instead of
        trying India, LIVE2-021)."""
        try:
            lst = self.yahoo.meta(sym)
        except Exception as e:
            if busy_error(e):            # the listing source busy: "busy", never "No US company found" (LIVE4-004)
                raise SourceError("Research", BUSY_TEXT, busy=True) from None
            lst = None
        tz = lst.get("tz") if lst else None
        if not (lst and lst.get("name")) or lst.get("currency") not in (None, "USD") or (tz and not str(tz).startswith("America/")):
            return None
        return lst

    def _quiet_candles(self, sym: str) -> list[dict]:
        try:
            return self.yahoo.chart(sym, "1d", 400)["candles"]
        except Exception:
            return []

    @staticmethod
    def _us_page_quote(sym: str, q: dict, listing: dict | None) -> dict | None:
        """A US company page's price: the quote read for it, else the listing's (read beside it), else the last one we kept, with its day
        (Release 242: the page had no price at all when the first didn't answer)."""
        from .. import last_prices
        if q.get("c"):
            # the time of the last trade (the close, out of hours), for the page's "as of", never the moment of asking
            at = datetime.fromtimestamp(q["t"], timezone.utc).isoformat(timespec="seconds") if isinstance(q.get("t"), (int, float)) and q["t"] > 0 else None
            out = {"price": q.get("c"), "change": q.get("d"), "change_pct": q.get("dp"), "open": q.get("o"), "high": q.get("h"), "low": q.get("l"),
                   "prev_close": q.get("pc"), "at": at}
        elif (listing or {}).get("price") is not None:
            out = {k: listing.get(k) for k in ("price", "change", "change_pct", "open", "high", "low", "prev_close", "at")}
        else:
            return last_prices.last("US", sym)
        last_prices.keep("US", sym, out)
        return out

    def _company_us(self, sym: str, lean: bool = False) -> dict:
        fh = self.finnhub
        tasks = {
            "listing": ("Yahoo Finance", lambda: self.yahoo.meta(sym)),
            "q": ("Finnhub", lambda: fh.quote(sym)), "m": ("Finnhub", lambda: fh.metrics(sym)),
            "news": ("Finnhub", lambda: fh.news(sym)), "peers": ("Finnhub", lambda: fh.peers(sym)),
            "rec": ("Finnhub", lambda: fh.recommendation(sym)), "earn": ("Finnhub", lambda: fh.earnings(sym)),
            "fin": ("Finnhub", lambda: fh.financials(sym)), "ins": ("Finnhub", lambda: fh.insider(sym)),
            "cal": ("Finnhub", lambda: fh.earnings_calendar(sym)),
            # the year's daily candles, for the 52-week range on the public page's rule (R13-008); the chart reads the same
            # (never a missing-data line of its own: without them the fundamentals' range stands)
            "k1y": ("Yahoo Finance", lambda: self._quiet_candles(sym)),
        }
        if lean:
            tasks.pop("news")
        # the profile is read here while the others run (R11E: it went first and alone); only the encyclopedia entry
        # needs its name, so that one starts once it's in
        started = self._start(tasks)
        try:
            p = fh.profile(sym)
        except SourceError as e:
            # the profile source busy or down for a minute: the page stands on the listing's name, exchange and currency,
            # each other part saying what couldn't be read, instead of "Couldn't open AAPL" (R88-001: 2 of 3 loads failed)
            # Release 236 (/research/US/ZZZZQX: "rejected a server key"): the source refuses a ticker it doesn't know as it refuses a plan's
            # limit, so the listing decides: none there means a wrong ticker, said as India's page says it
            lst = self._us_listing(sym)
            if not lst:
                if e.busy:
                    raise
                raise NotFound("Finnhub", NO_US_COMPANY.format(sym=sym)) from None
            p = {"name": lst["name"], "currency": lst.get("currency"), "exchange": lst.get("exchange"), "from_listing": True}
        if not p.get("name"):
            # a new listing the profile source doesn't know yet (audit, 1 Nov: APXC, CHWM, DAVI, VNYR had no page, though the
            # market quotes each under its name): the page stands on the listing, as it does when that source is busy
            lst = self._us_listing(sym)
            if not lst:
                raise NotFound("Finnhub", NO_US_COMPANY.format(sym=sym))
            p = {"name": lst["name"], "currency": lst.get("currency"), "exchange": lst.get("exchange"), "from_listing": True}
        if not lean:
            k1y = started.pop("k1y")             # kept last, the order the tasks always had (the sources list follows it)
            started.update(self._start({"wiki": ("Wikipedia", lambda: self.wiki.company(p["name"]))}))
            started["k1y"] = k1y
        r, sources = self._collect(started)
        q, M = r["q"] or {}, r["m"] or {}
        # the yearly results are in the currency the company reports in (Eni: euros), not the US listing's dollars
        trend = self._us_trend(r["fin"], (p.get("currency") or "USD").upper())
        today = ist_date().isoformat()
        earn = reported_quarters(r["earn"] or [], today)
        ins = (r["ins"] or {}).get("data") or []
        nxt = sorted([e for e in (r["cal"] or []) if e.get("date", "") >= today], key=lambda e: e["date"])
        rec = (r["rec"] or [None])[0]
        one = us_listing(p, r.get("listing"), M)
        one = {**one, "range52": us_year_range(one["range52"], r.get("k1y"), q.get("c") or (r.get("listing") or {}).get("price"))}
        lender = is_lender(None, p.get("finnhubIndustry"))
        from .. import stock_pages
        year = own_year_change(stock_pages.closed_bars(list(r.get("k1y") or []), "US"))
        quote = self._us_page_quote(sym, q, r.get("listing"))
        return {
            "region": "US", "symbol": sym, "name": p.get("name"), "exchange": one["exchange"],
            "currency": one["currency"], "reporting_currency": one["reporting_currency"],
            "logo": p.get("logo") or None, "website": own_site(p.get("weburl")),
            "facts": [{"label": k, "value": v} for k, v in (("Industry", p.get("finnhubIndustry")), ("Country", p.get("country")),
                                                            ("Listed since", _long_day(p.get("ipo"))), ("Exchange", one["exchange"]),
                                                            ("Results reported in", one["reporting_currency"] if one["foreign"] else None)) if v],
            "industry": p.get("finnhubIndustry"), "bank": lender,
            "market_cap": one["market_cap"],
            "quote": quote,
            "range52": one["range52"],
            # a bank's or lender's gross margin, EV/FCF, current ratio and asset turnover describe a deposit book, not the
            # business: left out with its EV/EBITDA (R10C)
            "margins": {"gross": None if lender else num(M.get("grossMarginTTM")), "operating": num(M.get("operatingMarginTTM")),
                        "net": num(M.get("netProfitMarginTTM"))},
            "metrics": _groups(
                # each ratio says the period it is of (DD-015): the last twelve months, the latest quarter's balance sheet,
                # or analysts' estimates
                ("Valuation", [_item("P/E", us_pe(q.get("c"), None if one["foreign"] else M.get("epsTTM"), M.get("peTTM"))), _of(_item("Fwd P/E", M.get("forwardPE")), "On analysts' estimates"),
                               _of(_item("P/S", M.get("psTTM")), TTM), _of(_item("P/B", M.get("pb")), "Latest quarter"),
                               _of(_item("EV/EBITDA", None if lender else M.get("evEbitdaTTM")), TTM), _of(_item("EV/FCF", None if lender else M.get("currentEv/freeCashFlowTTM")), TTM),
                               _of(_item("PEG (fwd)", M.get("forwardPEG")), "On analysts' estimates")]),
                ("Profitability", [_of(_item("Gross margin", None if lender else M.get("grossMarginTTM"), "%"), TTM),
                                   _of(_item("Operating margin", M.get("operatingMarginTTM"), "%"), TTM),
                                   _of(_item("Net margin", M.get("netProfitMarginTTM"), "%"), TTM),
                                   _of(_item("ROE", M.get("roeTTM"), "%"), TTM), _of(_item("ROA", M.get("roaTTM"), "%"), TTM)]),
                # the last twelve months against the twelve before, said so on the page and to the AI read (R38-002)
                ("Growth", [{**_item("Revenue YoY", M.get("revenueGrowthTTMYoy"), "%±", TTM_YOY), "period": TTM_YOY},
                            {**_item("EPS YoY", M.get("epsGrowthTTMYoy"), "%±", TTM_YOY), "period": TTM_YOY},
                            _item("Revenue 3Y", M.get("revenueGrowth3Y"), "%±"),
                            _item("Revenue 5Y", M.get("revenueGrowth5Y"), "%±"), _item("EPS 5Y", M.get("epsGrowth5Y"), "%±")]),
                ("Financial health", [_of(_item("Current ratio", None if lender else M.get("currentRatioQuarterly")), "Latest quarter"),
                                      _of(_item("Long-term debt / equity", M.get("longTermDebt/equityQuarterly")), "Latest quarter"),
                                      _of(_item("Interest coverage", M.get("netInterestCoverageTTM")), TTM),
                                      _of(_item("Asset turnover", None if lender else M.get("assetTurnoverTTM")), TTM)]),
                # per-share money in the results' currency is per home-market share, not per US share (an ADR can be 2)
                ("Per share and returns", [_item("EPS TTM", None if one["foreign"] else M.get("epsTTM"), "money"), _item("Beta", M.get("beta")),
                                           _item("1Y return", year if year is not None else M.get("52WeekPriceReturnDaily"), "%±"),
                                           _item("Div yield", M.get("dividendYieldIndicatedAnnual"), "%"),
                                           _item("Payout ratio", M.get("payoutRatioTTM"), "%")]),
            ),
            "trend": trend,
            "earnings": [{"period": e.get("period"), "actual": e["actual"], "estimate": e["estimate"],
                          # against an estimate of 0 there's no percentage to give (R10C: it read 0%)
                          # acc131 (LIVE23A-006: the NVDA read's "3.62%, 4.34% and 3.82%" beside the table's +3.8%, +4.5%, +3.7%): the percentage is
                          # worked out from the two figures as they are printed (the page's table does the same: lib/surprise.ts), never the
                          # source's own unrounded figure, so the page, the read's facts and the read say one number
                          "surprise_pct": surprise_shown(e["actual"], e["estimate"])} for e in earn],
            "next_earnings": {"date": nxt[0]["date"], "eps_estimate": nxt[0].get("epsEstimate")} if nxt else None,
            "analysts": {k: rec.get(k, 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")} | {"period": rec.get("period")} if rec else None,
            "insider": insider_view(ins),
            # US listings only (ENI.MI is in euros), the same-size names in its sector first
            "peers": us_peers(sym, [x for x in (r.get("peers") or []) if isinstance(x, str) and not FOREIGN_TICKER.search(x)]),
            # the company's own news: a plain headline that names it, not the day's market stories the feed files under
            # every big ticker (R5O-020), nor another company's story that names it only in the summary (R12-004)
            "news": [{"headline": n.get("headline"), "url": n.get("url"), "source": news_source(n.get("source")),
                      "at": datetime.fromtimestamp(n["datetime"], timezone.utc).isoformat() if n.get("datetime") else None}
                     for n in (r.get("news") or []) if n.get("headline") and plain_headline(n["headline"])
                     and mentions(p["name"], sym, n["headline"])][:8],
            "about": {"wiki": r.get("wiki"), "profile": None},
            "sources": sources, "links": [{"label": "Yahoo Finance", "kind": "quote", "url": f"https://finance.yahoo.com/quote/{sym}"}],
            "testable": True, "instrument_id": f"US:{sym}",
        }

    @staticmethod
    def _us_trend(rep, unit: str = "USD") -> dict | None:
        by_year = {}
        for f in (rep or {}).get("data") or []:
            y = str(f.get("year") or str(f.get("endDate", ""))[:4])
            if not y or y in by_year:
                continue
            rev = ni = None
            for it in ((f.get("report") or {}).get("ic") or []):
                lab, con = str(it.get("label", "")).lower(), str(it.get("concept", ""))
                if rev is None and (lab in ("revenue", "revenues", "total revenue", "net sales", "total revenues")
                                    or con.endswith("Revenues") or "RevenueFromContractWithCustomer" in con):
                    rev = num(it.get("value"))
                if ni is None and (lab in ("net income", "net income loss", "net income (loss)")
                                   or con in ("us-gaap_NetIncomeLoss", "us-gaap_ProfitLoss")):
                    ni = num(it.get("value"))
            by_year[y] = (rev, ni)
        years = sorted(by_year)[-6:]
        rev = [{"y": f"FY{y[2:]}", "v": by_year[y][0]} for y in years if by_year[y][0] is not None]
        ni = [{"y": f"FY{y[2:]}", "v": by_year[y][1]} for y in years if by_year[y][1] is not None]
        return {"unit": unit, "revenue": rev, "profit": ni, "revenue_label": "Revenue", "profit_label": "Net income"} \
            if len(rev) > 1 or len(ni) > 1 else None

    PAGE_QUOTE_WAIT = 4.0     # seconds a company page's quote may wait for its turn on the broker's feed

    def _page_quote(self, sym: str) -> dict | None:
        try:
            return self.kite.quote([sym], max_wait=self.PAGE_QUOTE_WAIT).get(sym)
        except TypeError:             # a feed without the wait (an older stand-in)
            return self.kite.quote([sym]).get(sym)

    TRADED_WITHIN = 45        # days since its last trade for a share the broker's list leaves out to count as listed

    def _still_trades(self, sym: str) -> bool:
        """Release 265 (Lasa Supergenerics, 1 Jan 2027: "No listed company called LASA", four days after it traded): the broker's list leaves out the shares it takes no
        orders in (one session a week, under the exchanges' watch), so the market's own quote of the symbol is asked before it is called no company. The listing
        source busy is "busy", never "no such company"."""
        try:
            lst = self.yahoo.meta(_yahoo_in(sym)) or {}
        except Exception as e:
            if busy_error(e):
                raise SourceError("Research", BUSY_TEXT, busy=True) from None
            return False
        if not lst.get("name") or lst.get("currency") != "INR" or lst.get("type") not in (None, "EQUITY") or lst.get("price") is None:
            return False
        try:
            return (datetime.now(timezone.utc) - datetime.fromisoformat(str(lst.get("at")))).days <= self.TRADED_WITHIN
        except (TypeError, ValueError):
            return False

    def _company_in(self, sym: str, lean: bool = False) -> dict:
        # a BSE code of a company NSE lists too is that company's NSE page (DD-003: 500325 opened a page "on 500325" with no
        # prices and the fundamentals source's rounded 52-week range, while the search found nothing for it)
        twin = self.nse_twin(sym) if callable(self.nse_twin) and sym.isdigit() and len(sym) == 6 else None
        asked_code = sym if twin else None
        if twin:
            sym = twin
        kite_ok = self._kite()
        # a company merged away is never another listing's page under its old symbol (HDFC is not HDFC Bank, DD-012)
        inst = (self.kite.equity(sym) or self.kite.by_symbol(sym)) if kite_ok and sym not in MERGED else None
        if kite_ok and not inst and sym not in MERGED:
            # the exchanges' own lists have every listed stock: a symbol that isn't there (bar a known rename) is a typo,
            # answered now instead of spending the company-data source's per-minute allowance on it
            renamed = [h for h in self.kite.search(sym, False, 3) if not h.get("fno") and h.get("type") == "EQ"
                       and sym in getattr(self.kite, "ALIASES", {})]
            if not renamed:            # a symbol the company left behind (TAJGVK is KRISHNAGVK), as its public page follows it
                now = self.renamed_in(sym) if callable(self.renamed_in) else None
                at = self.kite.equity(now) if now and now != sym else None
                renamed = [at] if at else []
            if renamed:
                sym, inst = renamed[0]["symbol"], renamed[0]
            elif not self._still_trades(sym):
                raise NotFound("Research", f"Couldn't find {sym}. Use the NSE symbol (like RELIANCE or TCS), or the BSE code for a company listed only on BSE.")
        # listed only on BSE: the company page is under its six-digit BSE code
        code = inst.get("bse_code") if inst and inst["exchange"] == "BSE" else (sym if sym.isdigit() and len(sym) == 6 else None)
        if inst and code:
            sym = inst["symbol"]
        exchange = "BSE" if code else "NSE"
        tasks = {"scr": ("Screener.in", lambda: self._fundamentals(code or sym, asked_code))}
        if inst:
            # a page's quote never queues long behind the jobs' broker reads (R24-010: "live feed not answering", 27.7 s)
            tasks["kq"] = ("Kite", lambda: self._page_quote(sym))
            tasks["k1y"] = ("Kite", lambda: self.kite.history(inst["token"], "1d", 370))
        else:
            tasks["y"] = ("Yahoo Finance", lambda: self.yahoo.meta(_yahoo_in(code or sym)))
        r, sources = self._run(tasks)
        scr = r.get("scr")
        busy = any(x.get("busy") for x in sources if not x.get("ok"))
        # the fundamentals source busy (our rate limit under a burst of pages): the company's last stored figures stand in, said so
        kept = self._kept("IN", sym) if not scr and (busy or inst) else None
        if not scr and not r.get("kq") and not r.get("y") and not kept:
            # a busy source is never "no such company" (LIVE4-004: 21 pages at once answered "Couldn't find ITC"); a company the
            # exchanges list is real whatever the sources say
            if busy or inst:
                raise SourceError("Research", BUSY_TEXT, busy=True)
            raise NotFound("Research", f"Couldn't find {sym}. Use the NSE symbol (like RELIANCE or TCS), or the BSE code for a company listed only on BSE.")
        if inst and not (r.get("kq") or {}).get("price"):
            # the broker's feed refused, busy or down: the delayed price with its own time, not the fundamentals page's undated one (Release 242)
            r["y"] = self._listing_or_none(_yahoo_in(code or sym))
            if (r["y"] or {}).get("price") is not None:
                r["kq"] = None
                sources = [x for x in sources if x["ok"] or x["source"] != "Kite"]
        # a share listed within the year: its first day of trading (its range is since then), and the listing's own
        # answer, whose reference for the first session is the issue price (DD-010, DD-011)
        listing = r.get("y")
        listed_on = listing_day(r.get("k1y"))
        traded_from = None
        if inst and not r.get("k1y") and not listing:
            # no daily candles from the broker for a share days old (audit, 1 Nov: PARASHLTH, listed 26 Oct, had its range
            # unmarked): the listing's own first day of trading says whether it is new
            listing = self._listing_or_none(_yahoo_in(code or sym))
            first = (listing or {}).get("first_trade")
            listed_on = first if first and listing_day([{"t": first}]) else None
        elif listed_on and not listing:
            listing = self._listing_or_none(_yahoo_in(code or sym))
            if (listing or {}).get("first_trade") and listing["first_trade"] < listed_on:
                # an older share that didn't trade early in the year, not a new one; when its trading on record began within
                # the year (a share relisted or long without trades: BSE:539410, 539225 from 17 Jul), its range covers only
                # the sessions since then, and the page says so rather than "52-week" (SECMEM 6). A first trade years back (a
                # share suspended for years that trades again) still has its prices on record only from its first candle: that
                # day, never no date at all (DATA, every such share: its range read as a full year's)
                traded_from = listing["first_trade"] if listing_day([{"t": listing["first_trade"]}]) else listed_on
                listed_on = None
        elif listing and listing.get("first_trade"):
            listed_on = listing["first_trade"] if listing_day([{"t": listing["first_trade"]}]) else None
        s = scr_summary(scr, listed_on) if scr else kept_summary(kept)
        if listed_on and scr and balance_before(scr, listed_on):
            # the balance sheet's share count is from before the IPO: the source's own market value, on the shares in issue
            # now, stands (DD-011: TONBO ₹6,236 cr on the pre-IPO count against ₹6,495 cr)
            s = {**s, "market_cap_cr": num((scr.get("ratios") or {}).get("Market Cap")) or s.get("market_cap_cr")}
        name = tidy_name(self._name_in(sym, scr, kept, inst, r.get("y")))
        gone = None if inst else delisted_of(sym, name)
        name = _GONE.sub("", name).strip() or name
        clean = re.sub(r"\s+(Ltd|Limited)\.?$", "", name, flags=re.I).strip()
        r2, sources2 = ({}, []) if lean else self._run({
            "news": ("Google News", lambda: self.news.search(f"{clean} share price", "IN")),
            "wiki": ("Wikipedia", lambda: self.wiki.company(clean)),
        })
        quote, lo52, hi52 = None, s.get("low52"), s.get("high52")
        if r.get("kq"):
            quote = self._last_session(sym, r["kq"], r.get("k1y"))
        elif r.get("y"):
            y = r["y"]
            # with the time of its last trade: a price from an earlier session is said as that session's, never "now"
            quote = {**{k: y.get(k) for k in ("price", "change", "change_pct", "high", "low", "prev_close", "volume", "at")}, "delayed": True}
            lo52, hi52 = y.get("low52") or lo52, y.get("high52") or hi52
        # (a share the broker doesn't list has its year from the candles its chart draws: Lasa's read -64.4% on the card and -68%, the source's own, in the numbers)
        traded = r.get("k1y") or (self._quiet_candles(_yahoo_in(code or sym)) if not inst and r.get("y") and not lean else None)
        if r.get("k1y"):
            # the year's range as the public page works it out: the candles of exactly the last 365 days (R12-003: the
            # last 252 candles reached 368 days back, to TITAN's ₹3,401.00), as the exchange printed them, the broker's
            # scaling for an extraordinary dividend undone (R12-001: INFY ₹1,691.40 against 1,728.00)
            from .. import stock_pages
            traded = bars = stock_pages.as_traded(r["k1y"], _stored_dividends_in(sym),
                                                  reference=lambda: self.yahoo.chart(_yahoo_in(code or sym), "1d", 400)["candles"], symbol=sym)
            traded = bars = stock_pages.held_to_exchange(bars, sym)
            lo, hi = stock_pages.year_low_high(bars)
            if lo is not None and hi is not None:
                lo52, hi52 = lo, hi
        if quote is not None and r.get("kq") and first_session(quote, r.get("k1y")):
            ft = (listing or {}).get("first_trade")
            quote = against_issue(quote, (listing or {}).get("prev_close") if ft and ft == session_day(quote.get("at"), "IN") else None)
        elif quote is not None and r.get("y") and listed_on and listed_on == session_day(quote.get("at"), "IN") and quote.get("prev_close"):
            quote = {**quote, "ref": "issue"}           # the listing's answer already gives the first session against its issue price
        from .. import last_prices
        if quote is not None:
            last_prices.keep("IN", sym, quote)
        else:
            quote = last_prices.last("IN", sym)             # our own last read, dated, before the undated ones below
        if quote is None and s.get("price"):
            quote = {"price": s["price"], "at": None}      # the fundamentals page's price carries no trade time: said as unknown
        if quote is None and kept and num(kept.get("price")) is not None:
            quote = {"price": num(kept["price"]), "at": kept.get("price_at")}      # the stored page's last price, with its day
        s = at_live_price(s, num((quote or {}).get("price")), sym, (scr or {}).get("fetched_at"))
        from .. import stock_pages
        s = stock_pages.india_snap_checked(s, scr) if scr else s
        g = (scr or {}).get("growth", {})
        gs, gp, gpr = g.get("sales", {}), g.get("profit", {}), g.get("price", {})
        # one value per figure on the page: growth compounded over the reported years (as the AI read's facts and the
        # deep dive work it out), and the price's year from the same daily candles as the chart, as they traded (Release 225: ITC's year read
        # -23.5% here and -27.2% on its public page: the broker's candles are scaled down before each dividend above 2% of the price)
        mine = reported_growth(scr, traded)
        gs = {**gs, **{k: v for k, v in (("3 Years", mine.get("sales_cagr_3y")), ("5 Years", mine.get("sales_cagr_5y")), ("10 Years", mine.get("sales_cagr_10y"))) if v is not None}}
        gp = {**gp, **{k: v for k, v in (("3 Years", mine.get("profit_cagr_3y")), ("5 Years", mine.get("profit_cagr_5y")), ("10 Years", mine.get("profit_cagr_10y"))) if v is not None}}
        if mine.get("price_1y") is not None:
            gpr = {**gpr, "1 Year": mine["price_1y"]}
        pl = (scr or {}).get("pl")
        trend = None
        if pl:
            cols = pl["cols"]
            sales = next((v for k, v in pl["rows"].items() if k.lower().startswith(("sales", "revenue"))), [])
            profit = next((v for k, v in pl["rows"].items() if k.lower().startswith("net profit")), [])
            trend = {"unit": "₹ Cr", "revenue": _series(cols, sales), "profit": _series(cols, profit),
                     "revenue_label": "Revenue" if is_lender(scr) else "Sales",
                     # rel225: the source's group profit holds the other owners' part of the subsidiaries, which the P/E beside it leaves out
                     "profit_label": "Net profit incl. minority interests" if minority_part(scr) else "Net profit"}
        qt = (scr or {}).get("quarters")
        quarters = None
        if qt:
            def row(*prefixes):
                return next((v for k, v in qt["rows"].items() if k.lower().startswith(prefixes)), [])
            quarters = {"cols": qt["cols"][-8:], "sales": row("sales", "revenue")[-8:],
                        "profit": row("net profit")[-8:], "opm": row("opm", "financing margin")[-8:],
                        # the one-off lines behind a quarter's profit, for the AI read (DD-016)
                        "other_income": row("other income")[-8:], "tax_pct": row("tax %")[-8:],
                        **({"months": 6} if half_years.per(qt) == 6 else {}), "note": quarter_note("IN", scr.get("basis")) or None}
        sh = (scr or {}).get("shareholding")
        holding = None
        if sh and sh["cols"]:
            holding, ends = {"as_of": sh["cols"][-1], "rows": []}, {}
            for k in ("Promoters", "FIIs", "DIIs", "Government", "Public"):
                vals = next((v for lab, v in sh["rows"].items() if lab.lower().startswith(k.lower())), None)
                if vals and vals[-1] is not None:
                    prev = vals[-5] if len(vals) >= 5 else vals[0]
                    ends[k] = list(vals[-5:])
                    holding["rows"].append({"label": k, "value": vals[-1],
                                            "change": (vals[-1] - prev) if prev is not None else None})
            from ..company_tables import holding_quarters
            holding["note"] = holding_moves.note(holding_quarters(sh)[-5:]) or class_move_note(holding["rows"], ends)
        lender = is_lender(scr)
        # the periods each ratio is of (DD-015), a merger's year inside a growth rate's (DD-013), quarters moved by one-off
        # items (DD-016) and rates off a tiny base (DD-018)
        fy = s.get("fy")
        yr = f"Year to {fy}" if fy else None
        pe_of = {"ttm": "Last 12 months", "year": yr}.get(s.get("pe_basis") or "")
        fy_cols = [str(c).strip() for c in ((scr or {}).get("pl") or {}).get("cols") or [] if str(c).strip().upper() != "TTM"]
        merged = merger_year(scr, sym)
        span = lambda n: merger_note(merged, fy_cols[-(n + 1):])                     # noqa: E731
        nm = mine.get("nm") or {}
        effects = base_effects(scr)
        # a P/E on the four latest quarters has a lifted quarter in it: said beside the figure (RC6-012)
        lifted = pe_one_off_note(effects, scr) if s.get("pe_basis") == "ttm" else None
        ly = s.get("latest_yoy") or {}
        ago = str(ly.get("of") or "").split(" vs ")[-1] if ly.get("basis") in ("quarter", "half") else None
        base_hit = next((e for e in effects if e["quarter"] == ago), None)

        def grown(label, v, key, n):
            it = _item(label, v, "%±")
            note = span(n)
            it = {**it, "note": note} if note and it["value"] is not None else it
            return _nm(it, nm.get(key))
        profit_yoy = _latest_yoy(s, "profit")
        if base_hit and profit_yoy["value"] is not None:
            profit_yoy = {**profit_yoy, "note": f"{profit_yoy.get('note') or ''}. {base_hit['text']}".lstrip(". ")}
        if gone:
            # no longer traded: its last price on record (undated) is no price of today, and no market value, P/E, P/B or
            # yield is worked out from it; the page says what became of it (DD-012)
            gone = {**gone, "last_price": num((quote or {}).get("price"))}
            quote, lo52, hi52 = None, None, None
            s = {**s, "market_cap_cr": None, "pe": None, "pb": None, "div_yield": None}
        out = {
            "region": "IN", "symbol": sym, "name": name, "exchange": exchange, "currency": "INR", "logo": None,
            "website": own_site((scr or {}).get("website")), "industry": self._industry_in(sym, scr, kept), "bse_code": code,
            "facts": [{"label": "Listed", "value": f"BSE only · {code}" if code else f"NSE · {sym}"}] + ([{"label": "Market cap", "value": f"₹{inr(s['market_cap_cr'])} Cr"}] if s.get("market_cap_cr")
                                                                                                    else [{"label": "Market cap", "value": "Unavailable"}] if s.get("cap_problem") else []),
            "cap_note": stock_pages.CAP_UNAVAILABLE if s.get("cap_problem") else None,
            # the figures are the company's last stored ones (the fundamentals source busy): when they were worked out (LIVE4-004)
            **({"figures_kept": kept.get("built_at") or True} if kept and not scr else {}),
            "market_cap": one_cap(sym, s.get("market_cap_cr"), s.get("price")) * 1e7 if s.get("market_cap_cr") else None,
            # a share listed within the year: its range is since its first day of trading, said so (DD-011)
            "quote": quote, "range52": {"low": lo52, "high": hi52, **({"since": listed_on} if listed_on else {}),
                                     **({"traded_from": traded_from} if traded_from and not listed_on else {})},
            "margins": None,
            "metrics": _groups(
                ("Valuation", [_pe_item(_of(_item("P/E", s.get("pe")), pe_of, lifted), s.get("pe_why")), _of(_item("P/B", s.get("pb")), f"Book value as of {s['book_as_of']}" if s.get("book_as_of") else None),
                               _item("Div yield", s.get("div_yield"), "%"), _of(_item("Book value", s.get("book_value"), "money"), f"as of {s['book_as_of']}" if s.get("book_as_of") else None),
                               _item("Face value", s.get("face_value"), "money")]),
                # a bank's or lender's "operating profit" is after interest paid, so an EBITDA margin (ICICIBANK -20.0%)
                # and a debt-to-equity mean nothing for it: left out, as on its public page (R7O-001); nor does a return on
                # capital employed, its deposits being its raw material (DD-013)
                ("Returns and quality", [_of(_item("ROCE", None if lender else s.get("roce"), "%"), yr), _of(_item("ROE", s.get("roe"), "%"), yr),
                                         _gain(_of(_item("Net margin", s.get("net_margin"), "%"), yr), s.get("gain_why")),
                                         _of(_item("EBITDA margin", None if lender else s.get("opm"), "%"), yr),
                                         _item("Debt", s.get("debt_cr"), "cr", f"as of {s['debt_as_of']}" if s.get("debt_as_of") else None), _item("Total debt / equity", None if lender else s.get("debt_equity"), "x", f"as of {s['debt_as_of']}" if s.get("debt_as_of") else None)]),
                ("Banking", bank_metrics(scr, filed_npa(sym)) if lender else []),
                # a bank's top line is the interest it earns, not sales (DD-013)
                ("Revenue growth" if lender else "Sales growth", [_latest_yoy(s, "sales"), grown("3Y CAGR", gs.get("3 Years"), "sales_cagr_3y", 3),
                                  grown("5Y CAGR", gs.get("5 Years"), "sales_cagr_5y", 5), grown("10Y CAGR", gs.get("10 Years"), "sales_cagr_10y", 10)]),
                ("Profit growth", [profit_yoy, *(_gain(i, s.get("gain_why") if i["value"] is not None else None) for i in (grown("3Y CAGR", gp.get("3 Years"), "profit_cagr_3y", 3),
                                   grown("5Y CAGR", gp.get("5 Years"), "profit_cagr_5y", 5), grown("10Y CAGR", gp.get("10 Years"), "profit_cagr_10y", 10)))]),
                ("Stock price CAGR", [_item("1Y", gpr.get("1 Year"), "%±"), _item("3Y", gpr.get("3 Years"), "%±"),
                                      _item("5Y", gpr.get("5 Years"), "%±"), _item("10Y", gpr.get("10 Years"), "%±")]),
            ),
            "trend": trend, "quarters": quarters, "shareholding": holding,
            "base_effects": effects, "merger": merged,
            # no "strengths and concerns" from the fundamentals source: its lines judge ("poor sales growth of 10.2%")
            # and work figures out again at their own price ("7.20 times its book value" beside a P/B of 7.01)
            "pros": [], "cons": [],
            "earnings": [], "next_earnings": None, "analysts": None, "insider": None, "peers": [],
            # a name search also brings the market's and other companies' headlines: only the ones about this company
            "news": [n for n in (r2.get("news") or []) if company_headline(clean, sym, n.get("headline"))],
            "about": {"wiki": without_old_stake(r2.get("wiki"), holding), "profile": without_old_stake(clean_profile((scr or {}).get("about")), holding)},
            "sources": sources + sources2,
            "links": [{"label": "Screener.in", "kind": "financials", "url": (scr or {}).get("url") or f"https://www.screener.in/company/{code or sym}/"}]
                     + ([{"label": "BSE", "kind": "exchange", "url": f"https://www.bseindia.com/stock-share-price/x/x/{code}/"}] if code else []),
            "summary": s, "numbers_at": (scr or {}).get("fetched_at"), "bank": lender,
            "testable": not gone and (bool(inst) or not kite_ok),
            "instrument_id": inst["id"] if inst else None,
        }
        return {**out, "delisted": gone} if gone else out
