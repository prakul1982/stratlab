"""IPOs (Invest → IPOs): India's and the US's public offerings, from the exchanges' and the regulators' own pages.

Each issue is one stored row, read every morning and evening from the sources (intel/ipo_sources.py) and, while an Indian
issue is open for bidding, every quarter of an hour: its dates, price band, lot, size (fresh issue and offer for sale),
the offer document, the bids received by category, and after its listing the listing price against the issue price.
The offer document (the DRHP or RHP filed with SEBI, the S-1 or prospectus filed with the SEC) is read by ipo_docs.py:
the facts a rule can read from it for everyone, and a quote-checked AI summary on Basic and up, made once per document.

Free for everyone: the lists, an issue's page, its subscription and its listing performance. Basic and up: the
summary of the offer document (`ipo_summary`) and alerts when an issue opens, closes, is allotted or lists (`ipo_alerts`).

Facts and arithmetic only, from official pages: no grey market premium (it is not an official number), no view on
whether to apply, and nothing here forecasts a listing. An allotment or listing date the exchange has not published is
the one SEBI's timetable gives (allotment the working day after the close, listing three working days after it), and is
marked as expected."""
import json
import os
import re
import threading
import time
import zlib
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import admin, alerts as alerts_mod, autofix, db, demergers, ipo_docs as D, ipo_more, job_status, leader, memguard, official_close, swr
from . import ai_providers as AI
from .ai_providers import AIError
from .auth import current_profile
from .data.calendar import is_trading_day
from .intel import ipo_sources as S
from .intel.net import SourceError, TTLCache
from .plans import FEATURE_PLAN, PLANS, allows, plan_of
from .responses import err, ok

IST = ZoneInfo("Asia/Kolkata")
NY = ZoneInfo("America/New_York")
ROWS_KEY = "ipo:rows:"                # ipo:rows:<IN|US> = {"as_of", "rows": [row], "checked": {...}}
STATE_KEY = "ipo:state"               # the job's last reads and problems
USER_KEY = "ipo:user:"                # ipo:user:<uid> = {"on", "events", "markets", "sme", "sent", "issues"}
LIST_MAX = 400                        # the most issues a tab is given with: every one it counts (Release 241: "Recently listed 171" over a table of 120)
KEEP_LISTED_DAYS = 120                # a listed issue stays on the list this long
KEEP_FILED_DAYS = 150                 # a filing with no dates yet stays this long after it was filed
PAST_DAYS = 130                       # how far back NSE's past issues are read
DETAIL_FOR_DAYS = 45                  # issues listed within this many days have their own page read for the final figures
BID_CLOSE = "17:00"                   # India: the last day's bidding time when the issue's page gives none (it is shown only when the page gives it, RC2A-004)
LIVE_FROM = "09:55"                   # the bids are read from here, or from the issue's own bidding hours (five minutes before them) to half an hour after its last bidding time
LIVE_EVERY = 900                      # seconds between two reads of the bids of an open issue
LIVE_FIRST = 300                      # ...and between two while an open issue has no bids stored yet: its first bids show within five minutes (RC2A-006)
LIVE_AFTER = 30                       # minutes after an issue's last bidding time that its bids are still read
RETRY_AFTER = 20 * 60                 # a read that met a busy source is read again after this long (twice a day at most), so a rate-limit note doesn't stand all day (RC2A-006)
RETRIES = 2
FINAL_AT = "19:20"                    # the exchange completes a day's bid figures about 19:00: read the final ones after it
MAX_SENT = 600
MAX_ISSUES = 60                       # single issues a user asked to be reminded of
SEBI_KEY = "ipo:sebi:"                # ipo:sebi:<draft|red_herring> = {"entries": [...], "next": page, "done": bool, "at"}: SEBI's list as read so far
SEBI_BACK_DAYS = 400                  # how far back SEBI's draft list is read (a draft is linked to its red herring prospectus up to a year later)
SEBI_BACKFILL = 4                     # older pages of it read per run until it reaches that far back
RHP_ROW_DAYS = 45                     # a red herring prospectus no exchange list names yet stays a row this long after it was filed
PROBE_DAYS, PROBE_ROWS = 21, 2        # such a row's issue page is looked for for this many days, for this many rows a run
CHECK_DAYS = 60                       # the completeness check compares the exchanges' lists over this many days
# lines of the check that wait on the issuer, not on us: a prospectus filed with the regulator that no exchange lists yet, a US final
# prospectus not yet looked at. Admin shows these as a Check, an exchange's issue missing from ours as a Problem (owner, 26 Oct)
AWAITS = ("filed a red herring prospectus with SEBI", "not yet checked whether it is a first offering")


def awaits(line: str) -> bool:
    return any(a in line for a in AWAITS)


# e57 (owner, 15 Nov: a red herring prospectus filed three days before, no exchange list naming the issue yet, was a Check that the
# self-healing re-ran and mailed about): an issuer files its red herring prospectus some days before the exchanges list its dates, so
# within RHP_WAIT_DAYS of its filing such an issue is waiting for the exchange's dates: shown in Admin, the job's state stays ok, no re-run
# and no mail. Only one still unlisted after the window is a Check (awaits), which the self-healing follows up as before.
RHP_WAIT_DAYS_DEFAULT = 10
WAITING = "waiting for the exchange's dates"


def rhp_wait_days() -> int:
    """The window, in days after its filing, that a red herring prospectus no exchange lists yet waits for the exchange's dates
    (IPO_RHP_WAIT_DAYS, default RHP_WAIT_DAYS_DEFAULT; at least 1)."""
    try:
        return max(1, int(os.environ.get("IPO_RHP_WAIT_DAYS") or RHP_WAIT_DAYS_DEFAULT))
    except ValueError:
        return RHP_WAIT_DAYS_DEFAULT


def waiting(line: str) -> bool:
    """Whether a line of the check is an issue waiting for the exchange's dates within the window (not a failure, not a Check)."""
    return WAITING in line


TIMETABLE_DAYS = 14                   # days after SEBI's timetable listing day that its dates still show for an issue not confirmed listed
LISTING_DAYS_EVERY = 10 * 60          # seconds between looks for recently listed issues still without their listing-day figures (LIVE12A-004)
LISTINGS_EVERY = 30 * 60              # seconds between looks for closed issues' stocks in the broker's list, through the day (LIVE4-003)
LISTING_CHECK_DAYS = 30               # days after its timetable listing day that a closed issue is looked for in the broker's list
CATCH_LISTED_DAYS = 60                # an issue BSE's table says listed, that no issue list gave, becomes a row for this many days
EVENTS = {"open": "Opens for bidding", "close": "Closes for bidding", "allotment": "Allotment", "listing": "Listing"}
SMALL = 3                             # offer documents the job reads per pass (each is a download and a long read)
AI_PER_DAY = 120                      # summaries the scheduled catch-up writes a day (each document is summarised once, for everyone); a person
                                      # opening an IPO is never held to it: theirs is written on the spot (item 41, owner 30 Oct)
NOTE = {"IN": ("Dates, price band, lot size and the bids received are from the exchanges' public-issue pages; the offer documents are the "
               "draft and red herring prospectuses filed with SEBI. An allotment or listing date marked expected is the one SEBI's timetable "
               "gives (allotment the working day after the close, listing three working days after it) until the exchange publishes it; "
               "once that day has passed without a confirmed date it is marked timetable. "
               "Facts, not advice."),
        "US": ("Expected, priced and filed offerings are from the public IPO calendar; the documents are the S-1, F-1 and final prospectus "
               "filed with the SEC. US offerings have no public bidding window: the price is set the evening before trading starts. "
               "Facts, not advice.")}

router = APIRouter(tags=["ipo"])
_cache = TTLCache(max_items=300)
_lock = threading.RLock()
_wire = {"feed": None, "calendar": None, "ai": None, "yahoo": None, "sebi": None, "edgar": None, "http": None, "listed": None, "second": None}


def busy(problem: str) -> bool:
    """Whether a problem line of a read is a source that was busy or rate limited (worth reading again soon), not one that is down."""
    return bool(re.search(r"busy|rate limit", problem or "", re.I))


def hm_add(hm: str, minutes: int) -> str:
    """"17:00" plus 30 minutes is "17:30" (the day's end caps at 23:59)."""
    t = min(int(hm[:2]) * 60 + int(hm[3:5]) + minutes, 23 * 60 + 59)
    return f"{t // 60:02d}:{t % 60:02d}"


def close_at(row: dict) -> str:
    """The last day's bidding time of an Indian issue: the one its exchange page gives, else five o'clock (the usual one) for working out
    the stage; the pages show the time only when it is the page's own (`close_time`)."""
    return row.get("close_time") or BID_CLOSE


def live_window(row: dict) -> tuple[str, str]:
    """When an open Indian issue's bids are read through a day: from its bidding hours' start (or LIVE_FROM) to its last bidding time plus half an hour."""
    start = hm_add(row["open_time"], -5) if row.get("open_time") else LIVE_FROM
    return start, hm_add(close_at(row), LIVE_AFTER)


def setup(feed_fn, calendar_fn, ai_fn, yahoo_fn, sebi_fn=None, edgar_fn=None, listed_fn=None, second_fn=None):
    """Where the sources come from: main.py's clients, or a test's fakes. `listed_fn(row)`: the listed stock of a closed Indian issue
    from the broker's instrument list ({"symbol", "exchange", "code", "first": its first trading day}), or None while it isn't there.
    `second_fn(first, last)`: the US offerings between two days from another source, for a month the US calendar didn't give."""
    _wire.update(feed=feed_fn, calendar=calendar_fn, ai=ai_fn, yahoo=yahoo_fn, sebi=sebi_fn or (lambda: S.Sebi()), edgar=edgar_fn or (lambda: S.Edgar()),
                 listed=listed_fn, second=second_fn)


def forget():
    _cache.clear()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- rows ----------
_loaded: dict[str, tuple[str, dict]] = {}       # perf142: market -> (the stored text, what load made of it): parsed and joined once per change


def load(market: str) -> dict:
    """The stored issues of a market. perf142 (LIVE24 B: /invest/ipos 4.8 s): the stored text is parsed and its rows joined (dedupe_india)
    once per change of it, not on every page; a copy of the answer is handed out, so a caller changing it changes nothing kept."""
    raw = db.get_setting(ROWS_KEY + market)
    hit = _loaded.get(market)
    if hit is not None and isinstance(raw, str) and hit[0] == raw:
        got = hit[1]
        return {"as_of": got["as_of"], "rows": [dict(r) for r in got["rows"]], "checked": dict(got["checked"])}
    out = _load(market, raw)
    if isinstance(raw, str):
        _loaded[market] = (raw, out)
    return {"as_of": out["as_of"], "rows": [dict(r) for r in out["rows"]], "checked": dict(out["checked"])}


def _load(market: str, raw) -> dict:
    got = db.json_value(raw, {})
    rows = [r for r in got.get("rows") or [] if isinstance(r, dict) and r.get("id")]
    if market == "IN":
        rows = dedupe_india(rows)             # the rows stored before the merge joined them (RC2A-001) show as one at once
    return {"as_of": got.get("as_of"), "rows": rows, "checked": got.get("checked") if isinstance(got.get("checked"), dict) else {}}


SIZE_MOVE = 0.005                     # an issue's size that moves more than this (a share) between two reads is a change the row says


def note_size_changes(old_rows: list[dict], rows: list[dict], now: datetime | None = None) -> int:
    """LIVE15A-015: Mahanadi Coalfields' size read ₹9,001 cr on 18 Nov and ₹6,706 cr on 19 Nov with no word of a change. A row whose
    size (sizes) moves by more than SIZE_MOVE from the stored row's keeps what it was and when it changed ("size_was": {"amount", "on"}),
    the latest change only; an issue first given a size has nothing to compare. Returns how many rows changed."""
    now = now or _now()
    day = now.astimezone(IST if (rows and rows[0].get("market") == "IN") else NY).date().isoformat()
    before = {r["id"]: sizes(r)["amount"] for r in old_rows if r.get("id")}
    n = 0
    for r in rows:
        was, new = before.get(r.get("id")), sizes(r)["amount"]
        if was and new and abs(new / was - 1) > SIZE_MOVE:
            r["size_was"] = {"amount": was, "on": day}
            n += 1
    return n


def save(market: str, rows: list[dict], checked: dict, as_of: str | None = None) -> None:
    with _lock:
        try:
            note_size_changes(load(market)["rows"], rows)
        except Exception as e:                # the rows are kept whatever the comparison does
            print("ipo: size change not noted:", str(e)[:120])
        db.set_setting(ROWS_KEY + market, json.dumps({"as_of": as_of or _now().isoformat(timespec="seconds"), "rows": rows, "checked": checked},
                                                     separators=(",", ":"), ensure_ascii=False))
        forget()
    if market == "IN":
        try:                                  # each issue's address kept, so one renamed later still answers at its old one
            from . import ipo_pages
            ipo_pages.keep_slugs()
        except Exception as e:
            print("ipo: addresses not kept:", str(e)[:120])


def state() -> dict:
    return db.json_value(db.get_setting(STATE_KEY), {})


def save_state(st: dict) -> None:
    db.set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def next_working(d: date, n: int) -> date:
    """`n` India working days after `d` (exchange holidays and weekends skipped)."""
    while n > 0:
        d += timedelta(days=1)
        if is_trading_day("IN", d):
            n -= 1
    return d


def stage_of(row: dict, now: datetime | None = None) -> str:
    """filed (an offer document, no dates yet), upcoming, open, closed (awaiting listing) or listed; "withdrawn" for an issue the
    exchange names withdrawn, postponed or cancelled (row["issue_status"] says which), "social" for a Social Stock Exchange fund
    raise, which is not an IPO: neither sits in the stages, an issue that did not go ahead has no bidding, allotment or listing."""
    now = now or _now()
    if row.get("social"):
        return "social"
    if row.get("issue_status"):
        return "withdrawn"
    if row["market"] == "US":
        if row.get("priced"):
            return "listed" if row["priced"] <= now.astimezone(NY).date().isoformat() else "closed"
        # LIVE9A-015: an offering whose expected pricing day has passed (a day's grace for the calendar to list it priced) and that has not
        # priced is not "upcoming" (Rezera "Expected to price 12 Nov" on 16 Nov): it is back among the filed ones, with the day it missed
        if row.get("expected") and row["expected"] < (now.astimezone(NY).date() - timedelta(days=1)).isoformat():
            return "filed"
        return "upcoming" if row.get("expected") else "filed"
    local = now.astimezone(IST)
    today, hm = local.date().isoformat(), local.strftime("%H:%M")
    if row.get("listing") and row["listing"] <= today and not row.get("listing_expected"):
        return "listed"
    if not row.get("open") or not row.get("close"):
        return "filed"
    if today < row["open"]:
        return "upcoming"
    if today < row["close"] or (today == row["close"] and hm < close_at(row)):
        return "open"
    if row.get("listing") and today >= row["listing"]:
        return "listed"
    return "closed"


def timeline(row: dict, now: datetime | None = None) -> dict:
    """The allotment and listing days: the exchange's own when it has published them, else SEBI's timetable (marked expected)."""
    out = {"allotment": row.get("allotment"), "allotment_expected": False, "listing": row.get("listing"), "listing_expected": False}
    if row["market"] != "IN" or not row.get("close") or row.get("issue_status") or row.get("social"):
        return out
    try:
        close = date.fromisoformat(row["close"])
    except ValueError:
        return out
    today = (now or _now()).astimezone(IST).date()
    # SEBI's timetable gives the day (allotment T+1, listing T+3, the main board and both SME platforms alike). BSE's issue list gives only
    # the bidding days and drops an issue once it closes, and its SME issues are on no listed-issues list the job reads, so for those the
    # timetable is the only date there is: it stays (marked expected) for TIMETABLE_DAYS after the listing day it gives, until the listing
    # is confirmed (confirm_listings), rather than turning into "not published" the day after it passed (owner, 5 Nov: Core4 Engineers,
    # Wiscon Industries and Carver Roboweld). Longer ago than that, no date is asserted (the issue may have moved or not gone ahead).
    listing_day = next_working(close, 3)
    if (today - listing_day).days <= TIMETABLE_DAYS:
        if not out["allotment"]:
            out["allotment"], out["allotment_expected"] = next_working(close, 1).isoformat(), True
        if not out["listing"]:
            out["listing"], out["listing_expected"] = listing_day.isoformat(), True
    return out


OVER_ALLOT = 0.15                     # the underwriters' option on a US offering: 15% more shares (LIVE9A-015)
OPTION_BASIS = "including the underwriters' option of 15% more shares"


PARTS = ("fresh", "ofs", "fresh_cr", "ofs_cr")


def with_parts(row: dict, split: dict | None = None) -> dict:
    """An Indian issue's row with what is new shares and what the present owners sell, one share never in both (Transline, December 2026: "Offer of
    sale up to 16,191,500 Equity Shares" was read as all new shares, and the owners' bar counted them again as sold). The issue's own words are read
    again here, so a row kept from an earlier reading is right too; the offer document's table (`split`, ipo_more.offer_split) settles an issue that is all of one kind."""
    if row.get("market") != "IN" or row.get("_parts"):
        return row
    out = {**row, "_parts": True}                 # settled once: a later step doesn't read the words over the document
    said = S.issue_split(row.get("issue_text")) if row.get("issue_text") else {}
    if any(said.get(k) is not None for k in PARTS):
        out.update({k: said.get(k) for k in PARTS})
    at = {r.get("key"): r.get("shares") for r in (split or {}).get("rows") or [] if isinstance(r, dict)}
    whole, before, after = at.get("total"), (split or {}).get("before"), (split or {}).get("after")
    for one, other, only in (("ofs", "fresh", bool(before and after and before == after)), ("fresh", "ofs", False)):
        if at.get(one) and not at.get(other) and (only or whole == at[one]):
            if not out.get(one) and not out.get(one + "_cr"):
                out[one] = at[one]
            out[other] = out[other + "_cr"] = None
    return out


def split_of(row: dict) -> dict | None:
    """The offer document's table of the issue, when it has been read (facts_of)."""
    return (facts_of(doc_to_read(row)) or {}).get("split") if row.get("market") == "IN" else None


def sizes(row: dict) -> dict:
    """The issue's size in rupees crore (or dollars): what the issue states, else the shares times the top of the band."""
    row = with_parts(row)
    if row["market"] == "US":
        shares, price = row.get("shares"), row.get("price") or row.get("high")
        amount = row.get("amount") or (round(shares * price, 0) if shares and price else None)
        # LIVE9A-015: the calendar's dollar value can include the underwriters' option to sell 15% more shares (825 m shares at $78 is
        # $64.35 billion; it said $74 billion, 1.15 times that): said so, with the size without it
        if row.get("amount") and shares and price and abs(row["amount"] / (shares * price) - (1 + OVER_ALLOT)) < 0.005:
            return {"amount": amount, "basis": OPTION_BASIS, "base": round(shares * price, 0)}
        return {"amount": amount, "basis": "stated" if row.get("amount") else "shares at the offer price" if amount else None}
    stated = None
    top = row.get("price") or row.get("high")
    fresh_cr, ofs_cr, fresh_sh, ofs_sh = row.get("fresh_cr"), row.get("ofs_cr"), row.get("fresh"), row.get("ofs")
    # a book-built issue with one part in rupees and the other in shares (fresh ₹X crore, offer for sale of N shares): the rupee part
    # alone is not the size. Both parts are shown, and the total once the band says what the shares are worth, at its top
    if (fresh_cr and not ofs_cr and ofs_sh) or (ofs_cr and not fresh_cr and fresh_sh):
        parts = {"fresh_cr": fresh_cr, "ofs_cr": ofs_cr, "fresh": None if fresh_cr else fresh_sh, "ofs": None if ofs_cr else ofs_sh}
        if top:
            total = (fresh_cr or 0) + (ofs_cr or 0) + ((ofs_sh if fresh_cr else fresh_sh) * top / 1e7)
            return {"amount": round(total, 2), "basis": "at the top of the price band" if not row.get("price") else "at the issue price", "parts": parts}
        return {"amount": None, "basis": None, "parts": parts}
    if fresh_cr or ofs_cr:
        stated = round((fresh_cr or 0) + (ofs_cr or 0), 2)
        if fresh_cr and ofs_cr:
            # both parts in rupees: the total, and the two parts it is made of, so "Issue size" says what is new shares and what is a sale
            # by existing holders (LIVE1A-030: SFC Environmental's ₹668 cr against the exchange's share count times the band)
            return {"amount": stated, "basis": "stated", "parts": {"fresh_cr": fresh_cr, "ofs_cr": ofs_cr, "fresh": None, "ofs": None}}
    elif row.get("total_cr"):
        stated = row["total_cr"]
    if stated:
        return {"amount": stated, "basis": "stated"}
    # LIVE2-022: the whole issue (fresh issue and offer for sale) when both are given in shares: the exchange's own "issue size" is the shares
    # in its bid table, which leave out the anchor portion (BLS Polymers: ₹179 cr against 1,70,00,000 fresh shares at ₹150, ₹255 cr)
    whole = (row.get("fresh") or 0) + (row.get("ofs") or 0)
    shares = whole or row.get("size_shares") or None
    if shares and top:
        out = {"amount": round(shares * top / 1e7, 2), "basis": "shares at the top of the price band" if not row.get("price") else "shares at the issue price"}
        bid = row.get("size_shares")
        if whole and bid and bid < whole:
            out["in_bids"] = round(bid * top / 1e7, 2)            # what the exchange's bid table covers: the rest is the anchor portion
        return out
    return {"amount": None, "basis": None}


# An individual's smallest bid. Main board: one lot. SME board: SEBI's issue rules (ICDR regulations as amended in 2025, for issues opening
# from 1 July 2025) ask for at least two lots and an application above Rs 2 lakh, so one lot's cost is not what a bid takes (Release 225)
SME_MIN_FROM = "2025-07-01"
SME_MIN_LOTS = 2
SME_MIN_ABOVE = 200_000


def min_lots(row: dict, one: float) -> int:
    """How many lots the smallest bid is for, `one` being what one lot costs."""
    if row.get("segment") != "sme" or not one or (row.get("open") or "9999") < SME_MIN_FROM:
        return 1
    return max(SME_MIN_LOTS, int(SME_MIN_ABOVE // one) + 1)


def public(row: dict, now: datetime | None = None, split: dict | None = None) -> dict:
    """A row as the pages get it: its stage and the arithmetic worked out (minimum investment, size, timeline). `split`: its offer document's
    table, given on the issue's own page (split_of)."""
    now = now or _now()
    row = with_parts(row, split)
    out = {k: v for k, v in row.items() if k not in ("seen", "docs_checked", "detail_at", "_keys", "_parts")}
    out["stage"] = stage_of(row, now)
    out.update(timeline(row, now))
    # SEBI's timetable: the money is unblocked or refunded and the shares credited two working days after bidding closes (T+2), between the
    # allotment and the listing; the exchanges publish no day for it, so it is given only while it is ahead, marked as the timetable's
    if row["market"] == "IN" and row.get("close") and not row.get("issue_status") and not row.get("social"):
        try:
            when = next_working(date.fromisoformat(row["close"]), 2)
            if when >= (now or _now()).astimezone(IST).date():
                out["credit"], out["credit_expected"] = when.isoformat(), True
        except ValueError:
            pass
    sz = sizes(row)
    out["size"], out["size_basis"] = sz["amount"], sz["basis"]
    if sz.get("base"):
        out["size_base"] = sz["base"]
    if sz.get("in_bids"):
        out["size_in_bids"] = sz["in_bids"]
    anchor = re.search(r"anchor[^0-9]{0,30}([\d,]{5,})\s+equity shares", str(row.get("issue_text") or ""), re.I)
    if anchor:
        out["anchor_shares"] = int(anchor.group(1).replace(",", ""))
    if sz.get("parts"):
        out["size_parts"] = {k: v for k, v in sz["parts"].items() if v}
    if row["market"] == "IN" and row.get("lot") and (row.get("high") or row.get("price")):
        one = row["lot"] * (row.get("price") or row["high"])
        n = min_lots(row, one)
        out["lot_amount"], out["min_lots"], out["min_amount"] = round(one, 2), n, round(one * n, 2)
        at = "at the issue price" if row.get("price") else "at the top of the price band"
        out["min_basis"] = f"lot {at}" if n == 1 else f"{n} lots {at}"
    if out["stage"] == "listed" and row["market"] == "IN":
        out["listing_expected"] = False
    return out


# ---------- SEBI's lists, kept ----------
def sebi_index(sebi, kind: str, today: date, problems: list[str], sleep=time.sleep, pace: float = 0.6, backfill: int = SEBI_BACKFILL) -> list[dict]:
    """SEBI's list of draft ("draft") or red herring ("red_herring") offer documents as read over the runs. It is long (the draft list
    has 90 pages of 25) and the site shows one page at a time, newest first, so one page a run kept only the last weeks (a draft filed
    in June, like Jio Platforms', never showed). Each run reads the newest two pages; the draft list's older pages are read a few
    a run, until it reaches SEBI_BACK_DAYS back, and are kept (IPO-001)."""
    label = "draft offer documents" if kind == "draft" else "red herring documents"
    key = SEBI_KEY + kind
    got = db.json_value(db.get_setting(key), {})
    entries = {e["url"]: e for e in got.get("entries") or [] if isinstance(e, dict) and e.get("url") and e.get("date")}
    nxt, done = max(2, int(got.get("next") or 2)), bool(got.get("done")) or kind != "draft"
    cutoff = (today - timedelta(days=SEBI_BACK_DAYS)).isoformat()
    before = len(entries), nxt, done

    def take(rows: list[dict]):
        for e in rows:
            entries[e["url"]] = {"date": e["date"], "url": e["url"], "title": e["title"][:140], "company": e["company"], "kind": e["kind"]}

    for page in (0, 1):
        rows = _try(problems, label if page == 0 else f"{label} (page 2)", lambda page=page: sebi.listing(kind, page), None)
        if rows is None:
            if page == 0:
                backfill = 0              # SEBI isn't answering: the older pages wait for another run
            continue
        take(rows)
        sleep(pace)
    total = (getattr(sebi, "pages", None) or {}).get(kind)
    n = 0
    while not done and n < backfill:
        rows = _try(problems, f"{label} (page {nxt + 1})", lambda: sebi.listing(kind, nxt), None)
        if rows is None:
            break
        take(rows)
        n += 1
        nxt += 1
        if not rows or min(e["date"] for e in rows) < cutoff or (total and nxt >= total):
            done = True
        sleep(pace)
    kept = sorted((e for e in entries.values() if e["date"] >= cutoff), key=lambda e: (e["date"], e["url"]), reverse=True)
    if (len(kept), nxt, done) != before or kept != got.get("entries"):
        db.set_setting(key, json.dumps({"entries": kept, "next": nxt, "done": done, "at": _now().isoformat(timespec="seconds")}, separators=(",", ":"), ensure_ascii=False))
    return kept


# ---------- merging the sources ----------
def _keep_old(old: dict | None, new: dict) -> dict:
    """A row read again: the new facts over the old, but a fact the source didn't give this time is kept."""
    if not old:
        return new
    out = dict(old)
    for k, v in new.items():
        if v not in (None, [], {}, ""):
            out[k] = v
    if new.get("price") and not new.get("price_source"):
        out.pop("price_source", None)          # a list has published the price: it is no longer the one taken from the listing day's file
    return out


def _same_issue(a: dict, b: dict) -> bool:
    """Whether two Indian rows are one issue read from two lists: the same company name (case, "Limited" and punctuation aside), or the same
    dates and one name the beginning of the other; but two offers of one name more than 45 days apart are two issues."""
    ka, kb = a.get("nkey"), b.get("nkey")
    if not ka or not kb:
        return False
    if ka != kb:
        short, long_ = sorted((ka, kb), key=len)
        return bool(a.get("open") and a.get("open") == b.get("open") and a.get("close") == b.get("close") and len(short) >= 6 and long_.startswith(short))
    oa, ob = a.get("open"), b.get("open")
    try:
        return not (oa and ob and abs((date.fromisoformat(oa) - date.fromisoformat(ob)).days) > 45)
    except ValueError:
        return True


def _authority(r: dict) -> tuple:
    """Which of two rows of one issue is the more authoritative: the one read from the issue's own NSE page, then NSE's list, then BSE's."""
    return (1 if r.get("detail_at") else 0, 1 if r.get("symbol") else 0, 1 if "NSE" in (r.get("exchanges") or []) else 0, 1 if r.get("size_shares") else 0)


def dedupe_india(rows: list[dict]) -> list[dict]:
    """One row per issue (RC2A-001: SFC Environmental Technologies, BLS Polymers and M. K. Sons Fine Jewels were each listed twice, once from
    NSE's list and once from the row stored when only BSE's list had named them, with two different sizes). The most authoritative row
    stays (its id, symbol, size and dates win); the others lend what it lacks (exchanges, BSE code, documents) and are dropped. Only rows
    with dates or a listing are joined: a filing with no dates is attached to its issue by merge_india."""
    keep: list[dict] = []
    for r in sorted(rows, key=lambda r: (_authority(r), r["id"]), reverse=True):
        mate = next((k for k in keep if r.get("market") == "IN" and k.get("market") == "IN" and (r.get("open") or r.get("listing"))
                     and (k.get("open") or k.get("listing")) and _same_issue(k, r)), None)
        if mate is None:
            keep.append(r)
            continue
        mate["exchanges"] = sorted(set((mate.get("exchanges") or []) + (r.get("exchanges") or [])))
        if r.get("price") and not r.get("price_source") and mate.get("price_source"):
            mate["price"] = r["price"]                                  # a published price over one taken from the listing day's file
            mate.pop("price_source")
        priced = bool(mate.get("price"))
        for k, v in r.items():
            if (k == "price_source" and priced) or k in ("id", "nkey", "seen", "exchanges", "docs", "issue_status", "social") or v in (None, [], {}, ""):
                continue
            if mate.get(k) in (None, [], {}, ""):
                mate[k] = v
        have = {d["url"] for d in mate.get("docs") or []}
        mate["docs"] = (mate.get("docs") or []) + [d for d in r.get("docs") or [] if d["url"] not in have]
        mate["issue_status"] = mate.get("issue_status") or r.get("issue_status")
        mate["social"] = mate.get("social") or r.get("social") or None
        if not mate["docs"]:
            mate.pop("docs")
    return keep


def india_id(symbol: str | None, code: str | None, filed_id: str | None = None) -> str:
    if symbol:
        return "in-" + re.sub(r"[^a-z0-9]+", "-", symbol.lower()).strip("-")
    if code:
        return f"in-bse-{code}"
    return f"in-f-{filed_id}"


def _keyed(rows: list[dict]) -> list[dict]:
    """Stored rows with their matching name worked out again: a key kept from an older rule would hold two rows of one issue apart (R243)."""
    return [{**r, "nkey": S.name_key(r["name"])} if r.get("name") else r for r in rows]


def merge_india(old_rows: list[dict], nse: dict, bse: list[dict], bse_perf: list[dict], sebi_draft: list[dict], sebi_rhp: list[dict], today: date) -> list[dict]:
    """The Indian rows after a read: NSE's upcoming, current and past issues and BSE's list joined by company name, SEBI's
    offer documents attached by name, and the filings with no dates (a DRHP) kept as "filed"."""
    old_rows = _keyed(old_rows)
    by_id = {r["id"]: r for r in old_rows}
    out: dict[str, dict] = {}

    def put(row: dict) -> dict:
        got = _keep_old(by_id.get(row["id"]), row)
        # the exchange's note on the issue is what it says now: an issue postponed and announced again loses it (a fact the source
        # doesn't give is otherwise kept)
        got["issue_status"], got["social"] = row.get("issue_status"), bool(row.get("social")) or None
        out[row["id"]] = got
        return got

    for kind in ("past", "current", "upcoming"):         # later kinds override: an issue on the upcoming list is not yet open
        for r in nse.get(kind) or []:
            row = {"id": india_id(r["symbol"], None), "market": "IN", "segment": r["segment"], "name": r["name"], "symbol": r["symbol"],
                   "series": r.get("series"), "open": r.get("open"), "close": r.get("close"), "low": r.get("low"), "high": r.get("high"),
                   "size_shares": r.get("size_shares"), "exchanges": ["NSE"], "currency": "INR", "nkey": S.name_key(r["name"]),
                   "issue_status": r.get("issue_status"), "social": r.get("social"), **({"lot": r["lot"]} if r.get("lot") else {})}
            if kind == "past":
                row.update(listing=r.get("listing"), price=r.get("price"))
                if not r.get("listing"):
                    row["listing"] = None
            put(row)
    nkeys = {r["nkey"]: r["id"] for r in out.values() if r.get("nkey")}
    for b in bse:
        key = S.name_key(b["name"])
        if key in nkeys:
            row = out[nkeys[key]]
            row["exchanges"] = sorted(set(row.get("exchanges", []) + ["BSE"]))
            row["bse_code"] = b["code"]
            row.setdefault("face_value", b.get("face_value"))
            if b.get("lot") and not row.get("lot"):
                row["lot"] = b["lot"]                    # BSE's list has the lot the NSE row lacks
            row["issue_status"] = row.get("issue_status") or b.get("issue_status")       # either exchange's note stands
            row["social"] = row.get("social") or b.get("social") or None
            continue
        put({"id": india_id(None, b["code"]), "market": "IN", "segment": b["segment"], "name": b["name"].title() if b["name"].isupper() else b["name"],
             "symbol": None, "bse_code": b["code"], "open": b.get("open"), "close": b.get("close"), "low": b.get("low"), "high": b.get("high"),
             "face_value": b.get("face_value"), "size_shares": b.get("size_shares"), "exchanges": ["BSE"], "currency": "INR", "nkey": key,
             "issue_status": b.get("issue_status"), "social": b.get("social"), **({"lot": b["lot"]} if b.get("lot") else {})})
    # BSE's table of how its listed issues have traded: the issue price and listing day for the BSE-only ones, and a cross-check
    perf = {S.name_key(p["name"]): p for p in bse_perf}
    for r in out.values():
        p = perf.get(r.get("nkey"))
        if p:
            r["bse_perf"] = {k: p[k] for k in ("issue_price", "listed", "day_close", "latest", "url") if p.get(k) is not None}
            if (not r.get("price") or r.get("price_source")) and p.get("issue_price"):
                r["price"] = p["issue_price"]
                r.pop("price_source", None)
            if not r.get("listing") and p.get("listed"):
                r["listing"] = p["listed"]
    # an issue BSE says has listed that no issue list gave (it closed and listed between two reads, or NSE's past list was down): a
    # listed row from BSE's table, so no issue is missing from "recently listed" for want of one list (IPO-002)
    cutoff_catch = (today - timedelta(days=CATCH_LISTED_DAYS)).isoformat()
    have = {r.get("nkey") for r in out.values()} | {r.get("nkey") for r in old_rows if r.get("open") or r.get("listing")}
    for key, p in perf.items():
        code = re.search(r"/(\d{5,6})/?$", p.get("url") or "")
        if key in have or not code or not p.get("listed") or p["listed"] < cutoff_catch or p["listed"] > today.isoformat():
            continue
        row = {"id": india_id(None, code.group(1)), "market": "IN", "segment": None, "name": p["name"].title() if p["name"].isupper() else p["name"], "symbol": None, "bse_code": code.group(1), "listing": p["listed"],
               "price": p.get("issue_price"), "exchanges": ["BSE"], "currency": "INR", "nkey": key,
               "bse_perf": {k: p[k] for k in ("issue_price", "listed", "day_close", "latest", "url") if p.get(k) is not None}}
        put(row)
    # an issue row stored earlier that no list names now stays for its window: the exchanges' lists drop an issue when it closes, and NSE's
    # past list takes it up only after allotment, so for those days the stored row is the only record (a read that failed must not empty the list)
    cutoff_listed = (today - timedelta(days=KEEP_LISTED_DAYS)).isoformat()
    cutoff_filed = (today - timedelta(days=KEEP_FILED_DAYS)).isoformat()
    for rid, r in by_id.items():
        if rid in out or not (r.get("open") or r.get("listing")):
            continue
        if r.get("listing") and r["listing"] < cutoff_listed:
            continue
        out[rid] = r
    # an issue read from two lists is one row: the row stored when only BSE's list named it, kept above, is NSE's row once NSE lists it (RC2A-001)
    out = {r["id"]: r for r in dedupe_india(list(out.values()))}
    # SEBI's offer documents by company name; a filing with no dates stays a "filed" row. A draft is linked to the issue row of the same
    # company whenever it is found (the draft list is kept over many days, and an older draft is attached when the issue comes) (IPO-001)
    nkeys = {r["nkey"]: r["id"] for r in out.values() if r.get("nkey") and (r.get("open") or r.get("listing") or not r["id"].startswith("in-f-"))}
    for kind, rows in (("DRHP", sebi_draft), ("RHP", sebi_rhp)):
        for e in rows:
            if e["kind"] not in ("drhp", "rhp", "udrhp", "addendum", "prospectus"):
                continue
            key = S.name_key(e["company"])
            fid = re.search(r"_(\d+)\.html", e["url"])
            doc = {"kind": "RHP" if e["kind"] == "rhp" else "DRHP" if e["kind"] in ("drhp", "udrhp") else e["kind"].title(),
                   "label": e["title"], "url": e["url"], "date": e["date"], "source": "sebi"}
            target = out.get(nkeys.get(key, "")) or out.get(india_id(None, None, fid.group(1) if fid else None))
            if target is None:
                # a draft with no dates stays a row for 150 days; a red herring prospectus that no exchange list names yet (the issue opens within
                # days of it) for 45, so an issue the lists have missed is still on ours, and the job looks for its page
                days = KEEP_FILED_DAYS if e["kind"] in ("drhp", "udrhp") else RHP_ROW_DAYS if e["kind"] in ("rhp", "prospectus") else 0
                if not days or e["date"] < (today - timedelta(days=days)).isoformat():
                    continue
                target = put({"id": india_id(None, None, fid.group(1) if fid else key[:20]), "market": "IN", "segment": None, "name": e["company"],
                              "symbol": None, "exchanges": [], "currency": "INR", "nkey": key, "filed": e["date"]})
                nkeys.setdefault(key, target["id"])
            docs_ = [d for d in target.get("docs") or [] if d["url"] != doc["url"]]
            target["docs"] = docs_ + [doc]
            target.setdefault("sebi_url", e["url"])
    # old filings no longer on SEBI's pages stay for their window; one whose company now has an issue row hands its documents to that row
    issue_keys = {r["nkey"]: r for r in out.values() if r.get("nkey") and (r.get("open") or r.get("listing"))}
    for rid, r in by_id.items():
        if rid in out:
            continue
        if (r.get("filed") or "9999") < cutoff_filed:
            continue
        mate = issue_keys.get(r.get("nkey"))
        if mate is not None and mate["id"] != rid:
            have_urls = {d["url"] for d in mate.get("docs") or []}
            mate["docs"] = (mate.get("docs") or []) + [d for d in r.get("docs") or [] if d["url"] not in have_urls]
            mate.setdefault("filed", r.get("filed"))
            continue
        out[rid] = r
    for r in out.values():
        r.setdefault("seen", today.isoformat())
    return sorted(out.values(), key=lambda r: (r.get("open") or r.get("filed") or "", r["id"]), reverse=True)


def merge_us(old_rows: list[dict], cal: list[dict], today: date) -> list[dict]:
    """The US rows after a read: the calendar's expected, priced, filed and withdrawn offerings by deal; withdrawn ones are dropped."""
    old_rows = _keyed(old_rows)
    by_id = {r["id"]: r for r in old_rows}
    by_name = {r["nkey"]: r["id"] for r in reversed(old_rows)}
    out: dict[str, dict] = {}
    withdrawn = {S.name_key(r["name"]) for r in cal if r["stage"] == "withdrawn"}
    for c in cal:
        if c["stage"] == "withdrawn" or not c["id"]:
            continue
        rid = "us-" + re.sub(r"[^a-z0-9]+", "-", c["id"].lower()).strip("-")
        held = by_name.get(S.name_key(c["name"]))
        if held and (c["id"].startswith("name-") or held.startswith(("us-name-", "us-sec-"))):
            rid = held                      # one source has no deal number: the company's row, its address and its alerts stay
        row = {"id": rid, "market": "US", "segment": None, "name": c["name"].title() if c["name"].isupper() else c["name"], "symbol": c.get("symbol"),
               "exchange": c.get("exchange"), "currency": "USD", "low": c.get("low"), "high": c.get("high"), "shares": c.get("shares"),
               "amount": c.get("amount"), "expected": c.get("expected"), "priced": c.get("priced"), "filed": c.get("filed"),
               "nkey": S.name_key(c["name"])}
        if c["stage"] == "priced":
            row["price"] = c.get("high") or c.get("low")
            row["expected"] = None
        prev = by_id.get(rid)
        merged = _keep_old(prev, row)
        if c["stage"] != "priced" and prev and prev.get("priced"):
            merged["priced"] = prev["priced"]
        # the calendar lists a deal under every stage it has been through (its "filed" line beside its "priced" one): the priced line is the
        # deal's, whichever comes second (an offering priced in September showed as filed, IPO-003)
        same = out.get(rid)
        if c["stage"] != "priced" and same and same.get("priced"):
            merged.update(priced=same["priced"], price=same.get("price"), expected=None)
        out[rid] = merged
    # one row per company: the furthest along wins (a filing, then an expected date, then priced)
    best: dict[str, dict] = {}
    rank = lambda r: (2 if r.get("priced") else 1 if r.get("expected") else 0)   # noqa: E731
    for r in out.values():
        k = r["nkey"]
        if k not in best or rank(r) > rank(best[k]):
            best[k] = r
    out = {r["id"]: r for r in best.values() if r["nkey"] not in withdrawn or r.get("priced")}
    cutoff = (today - timedelta(days=KEEP_LISTED_DAYS)).isoformat()
    for rid, r in by_id.items():
        if rid in out or r["nkey"] in best or r["nkey"] in withdrawn:
            continue
        if (r.get("priced") or r.get("filed_last") or r.get("filed") or "9999") >= cutoff:
            out[rid] = r
    for r in out.values():
        r.setdefault("seen", today.isoformat())
    return sorted(out.values(), key=lambda r: (r.get("priced") or r.get("expected") or r.get("filed") or "", r["id"]), reverse=True)


def apply_detail(row: dict, d: dict) -> dict:
    """An issue's own page read into its row (terms, offer document, bids)."""
    for k in ("isin", "industry", "face_value", "lot", "retail_max", "issue_type", "registrar", "issue_text", "close_time", "open_time", "hours"):
        if d.get(k) not in (None, ""):
            row[k] = d[k]
    if any(d.get(k) is not None for k in PARTS):
        row.update({k: None for k in PARTS})      # the parts are one statement: a part from an earlier reading never stands beside it
    for k in ("open", "close", "low", "high", "fresh", "ofs", "fresh_cr", "ofs_cr", "total_cr"):
        if d.get(k) is not None:
            row[k] = d[k]
    if re.search(r"zero[- ]coupon|social stock exchange", f"{d.get('issue_type') or ''} {d.get('issue_text') or ''}", re.I):
        row["social"] = True                      # a Social Stock Exchange fund raise: not an IPO
    if d.get("listing"):
        row["listing"] = d["listing"]
    if d.get("lead_managers"):
        row["lead_managers"] = d["lead_managers"]
    for doc in d.get("docs") or []:
        if not any(x["url"] == doc["url"] for x in row.get("docs") or []):
            row["docs"] = (row.get("docs") or []) + [{**doc, "source": "nse"}]
    if d.get("subscription"):
        row["sub"] = d["subscription"]
        row["sub_read"] = _now().isoformat(timespec="seconds")
    row["detail_at"] = _now().isoformat(timespec="seconds")
    return row


def doc_to_read(row: dict) -> dict | None:
    """The document to read an issue from: India, the red herring prospectus, else the draft; US, the final prospectus, else the
    latest amendment, else the first filing."""
    cands = [d for d in row.get("docs") or [] if d.get("url")]
    if not cands:
        return None
    if row["market"] == "US":
        rank = {"424B4": 5, "424B1": 5, "424B3": 4, "424B5": 4, "S-1/A": 3, "F-1/A": 3, "S-1": 2, "F-1": 2}
        return max(cands, key=lambda d: (rank.get(d.get("form") or d.get("kind"), 0), d.get("date") or ""))
    rank = {"RHP": 3, "Prospectus": 3, "DRHP": 2}
    # the exchange's own copy of a red herring prospectus is read before SEBI's page for it (a fixed address, and quicker)
    return max(cands, key=lambda d: (rank.get(d.get("kind"), 1), d.get("source") == "nse", d.get("date") or ""))


# ---------- reading the sources ----------
MINOR_PREFIX = "SEC filings for "        # one company's filing page: a read that fails here leaves the feed a Check, not a Problem (LIVE1C-002)


def _try(problems: list[str], what: str, fn, default=None):
    try:
        return fn()
    except SourceError as e:
        problems.append(f"{what}: {str(e)[:120]}")
    except Exception as e:                       # a source that changed its shape must not stop the others
        problems.append(f"{what}: {type(e).__name__} {str(e)[:100]}")
    return default


def refresh_india(feed, sebi, today: date, now: datetime | None = None, details: int = 30, pace: float = 0.6, sleep=time.sleep,
                  check: list | None = None) -> tuple[list[dict], list[str]]:
    """Read India's sources and rebuild the rows. Returns (rows, problems); a source that fails leaves its part as it was. `check`, a list,
    is filled with what the exchanges' lists have that the rows don't (see india_gaps)."""
    now = now or _now()
    problems: list[str] = []
    old = load("IN")["rows"]
    nse = {"upcoming": S.nse_upcoming(_try(problems, "upcoming issues", feed.nse.ipo_upcoming, [])),
           "current": S.nse_current(_try(problems, "open issues", feed.nse.ipo_current, [])),
           "past": S.nse_past(_try(problems, "past issues", lambda: feed.nse.ipo_past(now - timedelta(days=PAST_DAYS), now), []))}
    bse = S.bse_issues(_try(problems, "the second exchange's issues", feed.bse.ipo_issues, {}))
    perf = S.bse_performance(_try(problems, "listed issues' trading", lambda: feed.bse.ipo_listed(today.year), {}))
    draft = sebi_index(sebi, "draft", today, problems, sleep, pace)
    red = sebi_index(sebi, "red_herring", today, problems, sleep, pace)
    if len(problems) >= 5 and not any(nse.values()) and not bse:        # nothing read at all: keep what is stored
        return old, problems
    rows = merge_india(old, nse, bse, perf, draft, red, today)
    # an issue only SEBI's red herring prospectus names (the exchanges' lists drop an issue when it closes and take it up again after its
    # allotment): its own page on the exchange, found by the company's name (IPO-002)
    rows = find_issue_pages(rows, feed, now, problems, sleep, pace)
    # a closed issue past its timetable listing day that no list has said listed (a BSE SME issue: see timeline): its stock in the broker's list
    confirm_listings(rows, now, problems)
    # each issue's own page: terms, the offer document and the bids, for the issues that are near or on their dates
    want = [r for r in rows if r.get("symbol") and r.get("series") and _wants_detail(r, now)]
    # the issues being bid for or just listed first; the ones only tried again for missed final bids (RC4-020) after them
    late = {id(r) for r in want if r.get("listing") and (now.astimezone(IST).date() - date.fromisoformat(r["listing"])).days > DETAIL_FOR_DAYS}
    todo = ([r for r in want if id(r) not in late] + [r for r in want if id(r) in late])[:details]
    for r in todo:
        got = _try(problems, f"{r['symbol']}", lambda r=r: S.nse_detail(feed.nse.ipo_detail(r["symbol"], r.get("series") or "EQ")))
        if got:
            apply_detail(r, got)
        sleep(pace)
    if check is not None:
        check += india_gaps(rows, nse, bse, perf, red, today, now)
    return rows, problems


def unpriced_listing(r: dict, now: datetime) -> bool:
    """A listed Indian issue whose stock has no symbol its prices can be read under (no NSE symbol, no BSE scrip code, no trading symbol),
    listed at most LISTING_CHECK_DAYS ago (LIVE7A-020: a BSE SME issue listed with a day from a list, never looked for in the broker's)."""
    if r.get("market") != "IN" or not r.get("listing") or r.get("symbol") or r.get("bse_scrip") or r.get("listed_as") or not r.get("close"):
        return False
    try:
        listed = date.fromisoformat(r["listing"])
    except ValueError:
        return False
    today = now.astimezone(IST).date()
    return listed <= today and (today - listed).days <= LISTING_CHECK_DAYS


def awaiting_listing(r: dict, now: datetime) -> bool:
    """A closed Indian issue with no listing day from any list, its timetable listing day (T+3) come, at most LISTING_CHECK_DAYS ago."""
    if r.get("market") != "IN" or r.get("listing") or not r.get("close") or stage_of(r, now) != "closed":
        return False
    try:
        due = next_working(date.fromisoformat(r["close"]), 3)
    except ValueError:
        return False
    today = now.astimezone(IST).date()
    return due <= today and (today - due).days <= LISTING_CHECK_DAYS


def confirm_listings(rows: list[dict], now: datetime, problems: list[str], lookup=None, limit: int = 12) -> int:
    """Closed Indian issues whose listing no exchange list has given, once SEBI's timetable listing day (T+3) has come: the stock is looked
    for in the broker's instrument list (by symbol, else by company name) and taken as listed only when its first trading day is on or
    after the day bidding closed, so an older company of a like name is never taken for it. Found, the row's listing day is that first
    trading day and its BSE scrip code is kept for its prices; an issue moves to "recently listed" by itself from then on (owner, 5 Nov:
    three BSE SME issues closed 27 to 30 Oct sat in "closed" with no dates, BSE's issue list having dropped them at the close and its
    listed-issues table not covering its SME platform). Returns how many were confirmed."""
    lookup = lookup or _wire.get("listed")
    if lookup is None:
        return 0
    today, n, tried = now.astimezone(IST).date(), 0, 0
    for r in rows:
        if tried >= limit:
            break
        listed = unpriced_listing(r, now)
        if not listed and not awaiting_listing(r, now):
            continue
        tried += 1
        got = _try(problems, f"the listing of {r.get('name')}", lambda r=r: lookup(r))
        first = (got or {}).get("first")
        if not first or first <= r["close"] or first > today.isoformat():
            continue
        if not listed:
            r["listing"] = first
        if got.get("code") and not r.get("symbol"):
            r["bse_scrip"] = str(got["code"])
        if got.get("symbol"):
            r["listed_as"] = got["symbol"]
        n += 1
    return n


def find_issue_pages(rows: list[dict], feed, now: datetime, problems: list[str], sleep=time.sleep, pace: float = 0.6, limit: int = PROBE_ROWS) -> list[dict]:
    """A row that is only a red herring prospectus SEBI lists (no exchange list names the issue, so there is no symbol or date): the
    issue's page on NSE is looked for under the symbols the company's name suggests ("Jio Platforms Limited" is JPL) and accepted only when
    the page names the same company. Found, the row is the issue's row from then on (dates, price band, lot, bids). A row is tried once a
    day, for PROBE_DAYS after the prospectus was filed, a few rows a run."""
    today = now.astimezone(IST).date()
    tried = 0
    for i, r in enumerate(list(rows)):
        rhp = [d for d in r.get("docs") or [] if d.get("kind") in ("RHP", "Prospectus") and d.get("source") == "sebi"]
        if tried >= limit:
            break
        # LIVE19A-021 / LIVE19B (LIVE18B-011): a main-board issue only BSE's list names, upcoming or being bid for: on 20 Nov Crystal Crop
        # Protection (closing that day) had "No NSE page yet" for its lot and bids, which are read from the issue's NSE page. Its page is
        # looked for the same way; the row keeps its id (follows and alerts are by it) and takes the symbol, as NSE's list would give it
        bse_only = (r["market"] == "IN" and not r.get("symbol") and r.get("bse_code") and r.get("segment") == "mainboard" and r.get("open")
                    and stage_of(r, now) in ("upcoming", "open"))
        if not bse_only and (r["market"] != "IN" or r.get("symbol") or r.get("open") or r.get("bse_code") or not rhp or not r["id"].startswith("in-f-")):
            continue
        filed = max(d.get("date") or "" for d in rhp) if rhp else ""
        if (not bse_only and filed < (today - timedelta(days=PROBE_DAYS)).isoformat()) or (r.get("probe_at") or "") >= today.isoformat():
            continue
        if bse_only:
            tried += 1
            r["probe_at"] = today.isoformat()
            for guess in S.symbol_guesses(r["name"]):
                got = _try(problems, f"{guess}", lambda guess=guess: S.nse_detail(feed.nse.ipo_detail(guess, "EQ")))
                sleep(pace)
                if got and S.name_key(got.get("company")) == r.get("nkey") and (not got.get("open") or got.get("open") == r.get("open")):
                    r.update(symbol=got.get("symbol") or guess, series="EQ", exchanges=sorted(set((r.get("exchanges") or []) + ["NSE"])))
                    r.pop("probe_at", None)
                    break
            continue
        tried += 1
        r["probe_at"] = today.isoformat()
        for guess in S.symbol_guesses(r["name"]):
            got = _try(problems, f"{guess}", lambda guess=guess: S.nse_detail(feed.nse.ipo_detail(guess, "EQ")))
            sleep(pace)
            if got and got.get("open") and S.name_key(got.get("company")) == r.get("nkey"):
                sym = got.get("symbol") or guess
                row = {**r, "id": india_id(sym, None), "symbol": sym, "series": "EQ", "segment": "mainboard", "exchanges": ["NSE"]}
                row.pop("probe_at", None)
                apply_detail(row, got)
                rows[rows.index(r)] = row
                break
    return rows


def india_gaps(rows: list[dict], nse: dict, bse: list[dict], perf: list[dict], red: list[dict], today: date, now: datetime) -> list[str]:
    """What the exchanges' own lists and SEBI's have, for the last CHECK_DAYS, that our rows do not: an issue on NSE's upcoming, open or past
    list or BSE's issue list (main board and SME) with no row, or a row without its dates; an issue BSE's table says listed that is not marked
    listed; a red herring prospectus filed more than three days ago for which no row has dates. Each is a line for Admin (IPO-002): a gap
    between two lists is seen the day it happens."""
    by_key = {r["nkey"]: r for r in rows if r.get("nkey")}
    since = (today - timedelta(days=CHECK_DAYS)).isoformat()
    out: list[str] = []

    def lacks(name: str, key: str, where: str, dates: bool = True):
        row = by_key.get(key)
        if row is None:
            out.append(f"{name} is on {where}, not in our list.")
        elif dates and not row.get("open") and not (row.get("listing") and stage_of(row, now) == "listed"):
            out.append(f"{name} is on {where}; our row has no dates.")

    for kind in ("upcoming", "current", "past"):
        for r in nse.get(kind) or []:
            if r.get("issue_status") or r.get("social") or (r.get("close") or r.get("open") or "9999") < since:
                continue
            lacks(r["name"], S.name_key(r["name"]), f"NSE's {'past' if kind == 'past' else 'open' if kind == 'current' else 'upcoming'} issues")
    for b in bse:
        if b.get("issue_status") or b.get("social") or (b.get("close") or b.get("open") or "9999") < since:
            continue
        lacks(b["name"], S.name_key(b["name"]), f"BSE's {'SME' if b['segment'] == 'sme' else 'main board'} issues")
    for p in perf:
        if p.get("listed") and since <= p["listed"] <= today.isoformat():
            row = by_key.get(S.name_key(p["name"]))
            if row is None:
                out.append(f"{p['name']} is listed on BSE ({p['listed']}), not in our list.")
            elif stage_of(row, now) != "listed" and not row.get("issue_status") and not row.get("social"):
                out.append(f"{p['name']} is listed on BSE ({p['listed']}); our row is not marked listed.")
    late = (today - timedelta(days=3)).isoformat()
    # e57: one filed within the window waits for the exchange's dates (a line Admin shows, not a Check); past it, a Check as before
    wait_days = rhp_wait_days()
    fresh = (today - timedelta(days=wait_days)).isoformat()
    for e in red:
        if e["kind"] not in ("rhp", "prospectus") or not since <= e["date"] <= today.isoformat():
            continue
        row = by_key.get(S.name_key(e["company"]))
        if row is not None and row.get("open"):
            continue
        if e["date"] > fresh:
            age = (today - date.fromisoformat(e["date"])).days
            out.append(f"{e['company']}: red herring prospectus filed with SEBI on {e['date']} ({age} day{'' if age == 1 else 's'} ago); {WAITING}, "
                       f"no exchange list names the issue yet (a Check if still so {wait_days} days after its filing).")
        elif e["date"] <= late:
            out.append(f"{e['company']} filed a red herring prospectus with SEBI on {e['date']}; no exchange list names the issue and our row has no dates.")
    return list(dict.fromkeys(out))


def _wants_detail(r: dict, now: datetime) -> bool:
    """Whether an issue's own page is worth reading now: it opens within ten days, is open or closed, or listed within the
    last weeks and its final figures aren't stored yet."""
    st = stage_of(r, now)
    today = now.astimezone(IST).date()
    if st in ("open", "closed"):
        return True
    if st == "upcoming":
        return bool(r.get("open")) and (date.fromisoformat(r["open"]) - today).days <= 10 and (not r.get("detail_at") or r["detail_at"][:10] < today.isoformat())
    if st == "listed" and r.get("listing"):
        age = (today - date.fromisoformat(r["listing"])).days
        if age <= DETAIL_FOR_DAYS and (not r.get("detail_at") or r["detail_at"][:10] <= r["listing"]):
            return True
        return _backfill(r, today, age)
    return False


BACKFILL_DAYS = 180                   # RC4-020: an issue listed this long ago with no final bids stored is still tried, once a week


def _backfill(r: dict, today: date, age: int) -> bool:
    """RC4-020: a listed issue whose final subscription the job missed in its first DETAIL_FOR_DAYS (its page read only then, and only
    until the final figures were stored) is read again once a week for half a year, so the IPO post's subscription table stops
    leaving it out. These come after the issues that are open, closed or newly listed (see the caller's order)."""
    if age > BACKFILL_DAYS or ((r.get("sub") or {}).get("times") is not None):
        return False
    return not r.get("detail_at") or r["detail_at"][:10] <= (today - timedelta(days=7)).isoformat()


def _calendar_months(today: date) -> list[date]:
    """The months of the US calendar a run reads: the last two, this and the next."""
    return [date(today.year + (today.month + k - 1) // 12, (today.month + k - 1) % 12 + 1, 1) for k in (-2, -1, 0, 1)]


# seconds before the calendar months that didn't answer are asked once more: longer than a source counts as down after three failures in a
# row (intel.net.Source.BREAK_FOR), or the second try is answered by that rest and never reaches the source
CALENDAR_PAUSE = 65.0


def _month_end(m: date) -> date:
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def read_calendar(calendar, today: date, problems: list[str], sleep=time.sleep, second=None) -> tuple[list[dict], list[str]]:
    """The US calendar's months: (offerings, the months that didn't answer). This month and the next are asked first: a calendar that
    is slow to answer used up its tries on the oldest months, and the ones with the coming offerings were never asked (26 Dec: the live
    list stood at 17 December). The months that didn't answer are asked once more after a rest, all of it given up at the first that fails again.
    A month still not read is asked of `second` (first day, last day -> rows), another source's list of offerings (Release 248: the calendar left
    our server's requests unanswered for nine days running, and the list stood still with them)."""
    said: dict[str, list[str]] = {}
    read: dict[date, list[dict]] = {}

    def ask(m: date) -> bool:
        label, why = f"{m:%b %Y}", []
        got = _try(why, f"{label} calendar", lambda: calendar.ipos(m))
        if got is None:
            said[label] = why
            return False
        said.pop(label, None)
        read[m] = got
        return True

    months = _calendar_months(today)
    left = [m for m in (*months[2:], *reversed(months[:2])) if not ask(m)]
    if left:
        sleep(CALENDAR_PAUSE)
        for m in left:
            if not ask(m):
                break
    if second and said:
        got = {m: _try(said[f"{m:%b %Y}"], f"{m:%b %Y} second list", lambda: second(m, _month_end(m))) for m in months if f"{m:%b %Y}" in said}
        if any(got.values()):               # nothing in any month asked is no answer: the months stay unread and are said
            for m, rows in got.items():
                if rows is not None:
                    said.pop(f"{m:%b %Y}")
                    read[m] = rows
    failed = [f"{m:%b %Y}" for m in months if f"{m:%b %Y}" in said]
    for label in failed:
        problems += said[label]
    return [r for m in months for r in read.get(m, [])], failed          # oldest month first, as merge_us reads a deal's stages


def refresh_us(calendar, edgar, today: date, now: datetime | None = None, lookups: int = 10, check: list | None = None,
               pages: dict | None = None, months_failed: list | None = None, sleep=time.sleep, second=None) -> tuple[list[dict], list[str]]:
    """Read the US calendar (last two months, this and the next) and the SEC's filings for the offerings that have a date, then the
    final prospectuses the SEC took in over the last 30 days against the rows (see add_final_prospectuses). `check`, a list, is filled
    with the IPOs that have a final prospectus and no row. `pages`, a dict, is filled with the company filing pages looked up ("read")
    and those the SEC didn't answer ("failed"): a page that didn't answer is looked up again at the next run, not two days later."""
    # `months_failed`, a list, is filled with the calendar months that didn't answer, asked twice (read_calendar).
    now = now or _now()
    problems: list[str] = []
    old = load("US")["rows"]
    cal, failed = read_calendar(calendar, today, problems, sleep, second)
    if months_failed is not None:
        months_failed += failed
    # with no month read, the rows stay as they were and the SEC's own filings still bring the offerings that priced
    rows = merge_us(old, cal, today)
    finals = _try(problems, "final prospectuses", lambda: edgar.final_prospectuses(today - timedelta(days=FINALS_DAYS), today), [])
    drop_not_shares(rows, edgar, problems)
    add_final_prospectuses(rows, finals, edgar, today, problems, check)
    filed = _try(problems, "registrations to sell shares", lambda: edgar.registrations(today - timedelta(days=FINALS_DAYS), today), [])
    add_registrations(rows, filed, edgar, today, problems)
    fill_exchanges(rows, edgar, problems)
    n = 0
    # the row looked up longest ago first: in the list's own order the newest rows took every run's lookups and the ones below them were never read
    for r in sorted(rows, key=lambda r: str(r.get("docs_checked") or "")):
        if n >= lookups:
            break
        if r.get("docs_checked") and (r.get("docs") and r["docs_checked"] >= (today - timedelta(days=2)).isoformat()
                                      or r["docs_checked"] >= (today - timedelta(days=1)).isoformat()):
            continue
        if not (r.get("expected") or r.get("priced") or r.get("filed", "") >= (today - timedelta(days=45)).isoformat()):
            continue
        n += 1
        before = len(problems)
        got = _try(problems, f"{MINOR_PREFIX}{r['name'][:30]}", lambda r=r: S.offering_docs(edgar.filings(r["cik"])) if r.get("cik") else edgar.docs_for(r["name"], today))
        if len(problems) > before:              # not answered: looked up again at the next run (the job's own retry), not marked read
            if pages is not None:
                pages.setdefault("failed", []).append(r["name"][:30])
            continue
        if pages is not None:
            pages.setdefault("read", []).append(r["name"][:30])
        r["docs_checked"] = today.isoformat()
        if got and got.get("docs"):
            r["docs"] = [{"kind": d["form"], "form": d["form"], "label": d["form"], "url": d["url"], "link": d.get("link"), "date": d["date"], "source": "sec"}
                         for d in got["docs"][:6]]
            r["cik"], r["industry"] = got["cik"], got.get("industry") or r.get("industry")
            r["symbol"] = r.get("symbol") or got.get("symbol")
    return rows, problems


FINALS_DAYS = 30                       # the SEC's final prospectuses are compared with the US rows over this many days
FIRST_KEY = "ipo:us:first"             # {cik: 1 (its final prospectus was the company's first offering) or 0}: asked of the SEC once per company
FIRST_LOOKUPS = 30                    # (the first run asks about every company in the month; after it, the day's new ones)


EXCHANGE_LOOKUPS = 6                  # US rows without an exchange looked up in one run (their SEC filing list, kept three hours)
SEC_EXCHANGE = {"nasdaq": "NASDAQ", "nyse": "NYSE", "nyse american": "NYSE American", "nyse arca": "NYSE Arca", "cboe": "Cboe"}


def fill_exchanges(rows: list[dict], edgar, problems: list[str], limit: int = EXCHANGE_LOOKUPS) -> int:
    """LIVE13A-022: a US row with no exchange (one found from its SEC prospectus, not the calendar: two recently listed rows had none beside
    "NASDAQ Global" and "NYSE") takes the exchange the SEC's filing list names for the company. Returns how many rows it filled."""
    filled, asked = 0, 0
    for r in rows:
        if asked >= limit:
            break
        if r.get("market") != "US" or r.get("exchange") or (r.get("filed_from") == "sec" and not (r.get("priced") or r.get("expected"))):
            continue                       # (a company that has only filed is on no exchange yet: asking for it left no lookups for the others)
        cik = r.get("cik") or (str(r.get("id") or "")[len("us-sec-"):] if str(r.get("id") or "").startswith("us-sec-") else None)
        if not cik or not str(cik).isdigit():
            continue
        asked += 1
        sub = _try(problems, f"SEC filings of {str(r.get('name') or '')[:30]}", lambda cik=cik: edgar.filings(cik))
        names = [str(x).strip() for x in ((sub or {}).get("exchanges") or []) if str(x or "").strip()]
        if names:
            r["exchange"] = SEC_EXCHANGE.get(names[0].lower(), names[0])
            filled += 1
    return filled


FILED_KEY = "ipo:us:filed"            # {cik: 1 or 0}: whether a company that filed an S-1 or F-1 is one selling its shares for the first time
SHARES_LOOKUPS = 10                   # rows known from the SEC alone, checked in one run to be shares


def take_docs(row: dict, sub: dict, today: date) -> None:
    """A row's offer documents, industry and symbol, from its company's own filing list (already read: no search by name for it)."""
    got = S.offering_docs(sub)
    if got["docs"]:
        row["docs"] = [{"kind": d["form"], "form": d["form"], "label": d["form"], "url": d["url"], "link": d.get("link"), "date": d["date"], "source": "sec"}
                       for d in got["docs"][:6]]
        row["docs_checked"] = today.isoformat()
    row["cik"], row["industry"] = got["cik"] or row.get("cik"), got.get("industry") or row.get("industry")
    row["symbol"] = row.get("symbol") or got.get("symbol")


def sec_name(name: str) -> str:
    """A company's name as the SEC's list gives it (often all in capitals), in the style every other page has it."""
    from .stock_pages import proper_name
    return proper_name(name) or name


def drop_not_shares(rows: list[dict], edgar, problems: list[str]) -> int:
    """The rows known from a final prospectus alone are read once against the company's own filing list, and leave when what was sold is not
    its shares (a bond backed by mortgages: S.sells_shares). Returns how many left."""
    first, asked, gone = None, 0, []
    for r in rows:
        if not str(r.get("id") or "").startswith("us-sec-") or r.get("shares_ok"):
            continue
        if asked >= SHARES_LOOKUPS:
            break
        asked += 1
        cik = str(r["id"])[len("us-sec-"):]
        sub = _try(problems, f"SEC filings of {str(r.get('name') or '')[:30]}", lambda cik=cik: edgar.filings(cik))
        if sub is None:
            break                          # the SEC isn't answering: the rest at the next run
        if S.sells_shares(sub):
            r["shares_ok"] = 1
        else:
            gone.append(r["id"])
            first = db.json_value(db.get_setting(FIRST_KEY), {}) if first is None else first
            first[cik] = 0                 # or its prospectus would bring it back while it is among the last month's
    if gone:
        rows[:] = [r for r in rows if r["id"] not in gone]
        db.set_setting(FIRST_KEY, json.dumps(dict(list(first.items())[-400:]), separators=(",", ":")))
    return len(gone)


def add_registrations(rows: list[dict], filed: list[dict], edgar, today: date, problems: list[str]) -> int:
    """The companies that filed with the SEC to sell their shares for the first time (S-1, F-1) in the last 30 days, that no calendar gave:
    a row each, under "filed". Both calendars can stand still while they answer: on 31 Dec the newest filing on the list was of 14 Dec, and
    a company that had filed on the 18th was nowhere. FIRST_LOOKUPS companies a run at most, newest first, each asked about once. Returns how
    many rows it added."""
    known = {r["nkey"] for r in rows if r.get("nkey")} | {str(r["cik"]).lstrip("0") for r in rows if r.get("cik")}
    seen = db.json_value(db.get_setting(FILED_KEY), {})
    asked, added = 0, 0
    for f in sorted(filed, key=lambda f: f["date"], reverse=True):
        key = S.name_key(f["name"])
        if not key or key in known or f["cik"] in known or f["cik"] in seen:
            continue
        if asked >= FIRST_LOOKUPS:
            break
        asked += 1
        sub = _try(problems, f"{MINOR_PREFIX}{f['name'][:30]}", lambda f=f: edgar.filings(f["cik"]))
        if sub is None:
            break                          # the SEC isn't answering: the rest at the next run
        day = S.filed_to_sell(sub)
        seen[f["cik"]] = int(bool(day))
        if not day:
            continue
        row = {"id": f"us-sec-{f['cik']}", "market": "US", "segment": None, "name": sec_name(f["name"]), "symbol": f.get("symbol"), "exchange": None,
               "currency": "USD", "filed": day, "filed_last": f["date"], "filed_from": "sec", "nkey": key, "seen": today.isoformat(), "shares_ok": 1}
        take_docs(row, sub, today)
        rows.append(row)
        known |= {key, f["cik"]}
        added += 1
    if asked:
        db.set_setting(FILED_KEY, json.dumps(dict(list(seen.items())[-600:]), separators=(",", ":")))
    rows.sort(key=lambda r: (r.get("priced") or r.get("expected") or r.get("filed") or "", r["id"]), reverse=True)
    return added


def add_final_prospectuses(rows: list[dict], finals: list[dict], edgar, today: date, problems: list[str], check: list | None = None) -> int:
    """The SEC's final prospectuses (424B4, 424B1) of the last 30 days against the US rows. The calendar lists an offering as priced late or
    never (one filed on 5 Oct was still "filed" when its final prospectus was on file on 23 Oct; others were not on it at all), so a company
    whose final prospectus is its first offering (no annual or quarterly report before it) and whose row is not priced is priced from that
    filing's day, and has a row when it had none (IPO-003). A company that is already reporting is selling more shares, not going public.
    Returns how many rows it changed; `check` gets the ones it could not settle."""
    by_key = {r["nkey"]: r for r in rows if r.get("nkey")}
    first = db.json_value(db.get_setting(FIRST_KEY), {})
    asked, changed = 0, 0
    for f in sorted(finals, key=lambda f: f["date"], reverse=True):
        key = S.name_key(f["name"])
        row = by_key.get(key)
        if (row and row.get("priced")) or not key:
            continue
        verdict = first.get(f["cik"])
        if verdict is None:
            if asked >= FIRST_LOOKUPS:
                if check is not None:
                    check.append(f"{f['name']} filed a final prospectus with the SEC on {f['date']}; not yet checked whether it is a first offering.")
                continue
            asked += 1
            sub = _try(problems, f"SEC filings of {f['name'][:30]}", lambda f=f: edgar.filings(f["cik"]))
            if sub is None:
                continue
            verdict = int(S.first_offering(sub, f["date"]))
            first[f["cik"]] = verdict
        if not verdict:
            continue
        if row:
            row.update(priced=f["date"], expected=None, priced_from="sec", symbol=row.get("symbol") or f.get("symbol"))
        else:
            row = {"id": f"us-sec-{f['cik']}", "market": "US", "segment": None, "name": sec_name(f["name"]), "symbol": f.get("symbol"), "exchange": None, "currency": "USD",
                   "priced": f["date"], "priced_from": "sec", "nkey": key, "seen": today.isoformat()}
            rows.append(row)
            by_key[key] = row
        changed += 1
    if asked:
        db.set_setting(FIRST_KEY, json.dumps(dict(list(first.items())[-400:]), separators=(",", ":")))
    rows.sort(key=lambda r: (r.get("priced") or r.get("expected") or r.get("filed") or "", r["id"]), reverse=True)
    return changed


# ---------- listing performance ----------
def yahoo_symbol(row: dict) -> str | None:
    if row["market"] == "US":
        return (row.get("symbol") or "").replace(".", "-") or None
    if row.get("symbol"):
        # an NSE SME stock is quoted as SYMBOL-SM.NS (RAVITA-SM.NS; RAVITA.NS is not found), so SME issues had no trading since listing (R17)
        return f"{row['symbol']}-SM.NS" if row.get("segment") == "sme" else f"{row['symbol']}.NS"
    # a BSE-only issue: the scrip code it trades under once listed (the issue list's code is the offer's own number, not the stock's)
    code = row.get("bse_scrip")
    if not code and row.get("listed_as"):
        return f"{row['listed_as']}.BO"          # its trading symbol on BSE, from the broker's list (confirm_listings)
    code = code or row.get("bse_code")
    return f"{code}.BO" if code else None


def _official(symbol: str, day: str, now: datetime, fetch: bool) -> float | None:
    """The exchange's official close of an NSE stock on a day: the cash bhavcopy's (stored), and with `fetch` the file is read when it is out
    and a same-day quote after the auction. A day before a split or bonus is left to the candle (official_close.before_ex_date)."""
    sym = str(symbol or "").upper()
    if not sym or not day:
        return None
    try:
        if official_close.before_ex_date(sym, day, now):
            return None
        if fetch:
            return official_close.official(sym, day, True, now)
        return (official_close.stored(day) or {}).get(sym)
    except Exception:
        return None


def _settle(row: dict, bars: list[dict], first: dict | None, now: datetime) -> tuple[list[dict], dict | None]:
    """The daily candles of an Indian issue with the closes the exchange calls official (RC2A-002: the list's "latest close" for ZETWERK was
    the 15:25 five-minute price, ₹140.70, the day's official close being ₹138.25). The latest day's close and the listing day's are the
    exchange's own when it is out and on the candle's basis; a session still going on is not a close at all and is left out."""
    if row["market"] == "US" and bars:
        # a US session still going on is not a close either: the 12:00 ET read put a midday price under "Close 28 Oct" (AMRO $6.07, the
        # close $5.86; LIVE1A-060). The last close is the one the session before it ended on.
        ny = now.astimezone(NY)
        if bars[-1]["t"][:10] == ny.date().isoformat() and (ny.hour, ny.minute) < US_CLOSE_SETTLED:
            bars = bars[:-1]
            if first and first["t"][:10] == ny.date().isoformat():
                first = None
        return bars, first
    if row["market"] != "IN" or not bars:
        return bars, first
    today = now.astimezone(IST).date().isoformat()
    if bars[-1]["t"][:10] == today:
        try:
            ended = now >= official_close.out_at(today, "cash")
        except ValueError:
            ended = True
        if not ended:
            bars = bars[:-1]
            if first and first["t"][:10] == today:
                first = None
    if not bars:
        return bars, first

    def fix(b: dict, fetch: bool) -> dict:
        c = _official(row.get("symbol") or "", b["t"][:10], now, fetch)
        if c is None or not official_close.same_basis(c, b.get("c")):
            return b
        return {**b, "c": c, "h": max(c, b.get("h") or c), "l": min(c, b.get("l") or c), "official": True}

    last = fix(bars[-1], True)
    if first is not None:
        first = last if first["t"] == bars[-1]["t"] else fix(first, False)
    return bars[:-1] + [last] + later_closes(row, bars[-1]["t"][:10], now), first


LATER_DAYS = 7                         # how far past the last candle the exchange's own closes are looked for


def closes_wanted(rows: list[dict], now: datetime) -> set[str]:
    """The days whose official closes the lists look at for these issues (official_perf): each one's listing day, its latest stored day and the
    trading days after it, and the last days for an issue with no daily prices. Read in one go before the rows are made."""
    today, days = now.astimezone(IST).date(), set()
    for r in rows:
        perf = r.get("perf") or {}
        if r.get("market") != "IN" or not r.get("symbol") or not perf:
            continue
        days.update(d for d in (perf.get("latest_date"), perf.get("listed") or r.get("listing")) if d)
        first = str(perf.get("latest_date") or "")
        try:
            days.update(d.isoformat() for n in range(1, LATER_DAYS + 1) if (d := date.fromisoformat(first) + timedelta(days=n)) <= today)
        except ValueError:
            pass
    return days | ({(today - timedelta(days=n)).isoformat() for n in range(NEWEST_BACK + 1)} if days else set())


def later_closes(row: dict, after: str, now: datetime, fetch_today: bool = True) -> list[dict]:
    """The exchange's official closes of an NSE issue for the trading days after its last daily candle, as candles (LIVE8A-016: an SME
    issue's candles ran two sessions behind, "₹304.35 · Close 11 Nov" where the exchange's 13 Nov close was ₹274.70; the cash
    bhavcopy has the SME series too). Days whose file isn't stored yet are left out; nothing past today's settled close."""
    from .data.calendar import is_trading_day
    sym = row.get("symbol") or ""
    if row.get("market") != "IN" or not sym or not after:
        return []
    try:
        d = date.fromisoformat(after)
    except ValueError:
        return []
    today = now.astimezone(IST).date()
    out = []
    for _ in range(LATER_DAYS):
        d += timedelta(days=1)
        if d > today:
            break
        if not is_trading_day("IN", d):
            continue
        if d == today:
            try:
                if now < official_close.out_at(d.isoformat(), "cash"):
                    break                      # today's session isn't settled: no close yet
            except ValueError:
                break
        c = _official(sym, d.isoformat(), now, fetch_today and d == today)
        if c is None:
            continue
        out.append({"t": d.isoformat(), "o": c, "h": c, "l": c, "c": c, "v": None, "official": True})
    return out


US_FIRST_SESSION_DAYS = 4             # a US issue prices after a close and trades from the next session (a Friday pricing: the Monday)


def first_session(row: dict, day: str, listed: str | None) -> bool:
    """Whether a daily candle of `day` is the issue's first session: an Indian issue's listing day itself; a US issue's first session on
    or within US_FIRST_SESSION_DAYS after the day it priced (LIVE12B-020: the calendar's date is the pricing, the stock trades from the
    next session, so no US issue had a listing price)."""
    if not day or not listed:
        return False
    if row.get("market") != "US":
        return day == listed
    try:
        return 0 <= (date.fromisoformat(day[:10]) - date.fromisoformat(listed[:10])).days <= US_FIRST_SESSION_DAYS
    except ValueError:
        return False


def first_open_intraday(row: dict, yahoo, sym: str, listed: str) -> dict | None:
    """The issue's first session's opening price from the intraday candles ({"t", "o"}), or None (not traded yet, or not readable)."""
    try:
        bars = yahoo.chart(sym, "5m", 5)["candles"]
    except Exception:
        return None
    b = next((b for b in bars if b.get("o") and str(b.get("t", ""))[:10] >= listed and first_session(row, str(b["t"])[:10], listed)), None)
    return {"t": str(b["t"])[:10], "o": round(float(b["o"]), 4)} if b else None


def _share_kept(row: dict, bars: list[dict]) -> float | None:
    """The part of a listed issue's first prices that is still this company after its demergers (1.0 without one; demergers.py's rule); None when
    a demerger's first price can't be read, so no change since the issue is shown."""
    who = (row["market"], str(row.get("symbol") or "").upper())
    if not bars or not who[1] or not demergers.since(*who, bars[0]["t"][:10], bars[-1]["t"][:10]):
        return 1.0
    got = demergers.level(*who, bars)
    return got[0]["c"] / bars[0]["c"] if got and got[0]["t"] == bars[0]["t"] and bars[0]["c"] else None


def performance(row: dict, yahoo, today: date | None = None, now: datetime | None = None) -> dict | None:
    """A listed issue against its issue price, from the daily prices: the listing price (the first session's opening price), that
    session's close, and the latest close, each against the issue price. None until it has traded. An Indian issue's closes are the
    exchange's official ones (see _settle)."""
    sym, issue = yahoo_symbol(row), row.get("price")
    listed = row.get("listing") if row["market"] == "IN" else row.get("priced")
    if not sym or not listed:
        return None
    age = None
    try:
        age = ((today or _now().date()) - date.fromisoformat(listed)).days
        # the prices as they traded: the listing day's are set against the issue price of that day
        bars = demergers.traded(yahoo.chart, sym, "1d", max(30, min(age + 15, 700)))["candles"]
    except Exception:
        bars = []
    first = next((b for b in bars if b["t"][:10] >= listed), None)
    opening = first
    if (opening is None or not opening.get("o")) and age is not None and 0 <= age <= (US_FIRST_SESSION_DAYS if row.get("market") == "US" else 0):
        # LIVE17A-007: in its first session the daily prices often have no candle yet (Anthropic, ANT: "–" four hours after it opened at
        # $111.50): the first open is read from the day's intraday candles
        opening = first_open_intraday(row, yahoo, sym, listed) or opening
    bars, first = _settle(row, bars, first, now or _now())
    bse = row.get("bse_perf") or {}
    issue = offer_price(row)
    # LIVE7A-020: an issue whose final price no list has given yet (a BSE SME issue shown with its band) still has its listing price and
    # closes, each without a change against an issue price it doesn't have (it showed "– · – · –" though its stock had traded two days)
    pct = (lambda v: round((v / issue - 1) * 100, 2)) if issue else (lambda v: None)      # noqa: E731
    if first is None and opening is not None and first_session(row, opening["t"][:10], listed) and opening.get("o"):
        # its listing day, the session still going on (LIVE6-010: Antala Industries traded from 11 Nov's open while the list kept it in a
        # fold of issues with no prices): the listing price is a fact from the open; the day's close and the latest wait for the close
        if not bars or bars[-1]["t"][:10] < opening["t"][:10]:
            return {"issue_price": issue, "listing_price": opening["o"], "listing_change_pct": pct(opening["o"]),
                    "day_close": None, "day_change_pct": None, "latest": None, "latest_date": None, "change_pct": None,
                    "listed": opening["t"][:10], "basis": "prices"}
    if not first or (date.fromisoformat(first["t"][:10]) - date.fromisoformat(listed)).days > 5:
        # the prices couldn't be read: BSE's own table of its listed issues, when it has this one
        if bse.get("day_close") or bse.get("latest"):
            dc, lt = bse.get("day_close"), bse.get("latest")
            return {"issue_price": issue, "listing_price": None, "listing_change_pct": None, "day_close": dc,
                    "day_change_pct": pct(dc) if dc else None, "latest": lt, "latest_date": None,
                    "change_pct": pct(lt) if lt else None, "listed": listed, "basis": "exchange"}
        return None
    last = bars[-1]
    # LIVE10A-016: the listing price is the listing day's own opening price; a first candle days after the listing (an SME issue whose early
    # sessions the daily prices lack: VPFL "₹76.65", its 13 Nov close, for a 9 Nov listing that opened at ₹94.00) is no listing price
    on_day = first_session(row, first["t"][:10], listed) and first.get("o") is not None
    lp = first["o"] if on_day else None
    kept = _share_kept(row, bars)          # a demerger since: the latest price is set against the part of the issue price that is still this company
    return {"issue_price": issue, "listing_price": lp, "listing_change_pct": pct(lp) if lp else None,
            "day_close": first["c"] if on_day else None, "day_change_pct": pct(first["c"]) if on_day else None,
            "latest": last["c"], "latest_date": last["t"][:10], "change_pct": pct(last["c"] / kept) if kept else None,
            "listed": first["t"][:10] if on_day else listed, "basis": "prices"}


US_CLOSE_SETTLED = (16, 15)            # New York time: after the 16:00 close and the closing print, a US daily candle is the day's close (LIVE1A-060)
SLOT_UNTIL = {"us-close": "05:30"}     # IST: a slot that may only run in the small hours (LIVE1A-060)
PERF_DAYS = 75                         # issues listed within this many days have their trading since listing read again at every read
PERF_RETRY_DAYS = 7                    # an older listed issue with no figures yet is tried again after this long


LISTING_DAY_READS = 6                  # listing days' bhavcopies read at most per pass (the first pass after a deploy has a backlog)


def listing_day_prices(row: dict, now: datetime, budget: list | None = None) -> dict | None:
    """LIVE11A-006: an NSE issue's listing-day open and close from that day's cash bhavcopy, the exchange's own figures ({"day", "open",
    "close"}), read once and kept on the row; None while the file can't be read (tried again the next day). The daily candles had no
    listing-day session for some issues (VPFL showed its 13 Nov close, ₹76.65, as the price it listed at on 9 Nov)."""
    if row.get("market") != "IN" or not row.get("symbol") or not row.get("listing"):
        return None
    got = row.get("listing_px")
    got = got if isinstance(got, dict) and got.get("day") == row["listing"] and got.get("open") else None
    if got and not wants_base(row, got):
        return got
    today = now.astimezone(IST).date()
    try:
        day = date.fromisoformat(row["listing"])
        if day > today or (day == today and now < official_close.out_at(day.isoformat(), "cash")) or row.get("listing_px_tried") == today.isoformat():
            return got
    except ValueError:
        return None
    files_fn = official_close._src.get("files")
    if not files_fn or (budget is not None and budget[0] <= 0):
        return got
    if budget is not None:
        budget[0] -= 1
    row["listing_px_tried"] = today.isoformat()
    try:
        from . import exchange_days
        r = (exchange_days.cash_closes(files_fn(), day) or {}).get(str(row["symbol"]).upper())
    except Exception as e:
        print("ipo listing day prices:", row["symbol"], str(e)[:100])
        return got
    if not r or not r.get("open") or not r.get("close"):
        return got
    row["listing_px"] = {"day": day.isoformat(), "open": round(float(r["open"]), 2), "close": round(float(r["close"]), 2)}
    if offer_price(row) is None:
        row["listing_px"]["base"] = r.get("prev")                       # kept even when it is no use, so the file is read for it once
        price = base_as_issue_price(row, r.get("prev"))
        if price:
            row["price"], row["price_source"] = price, FROM_LISTING_DAY
    return row["listing_px"]


FROM_LISTING_DAY = "listing_day_base"  # row["price_source"] of an issue price no list has published, taken from the exchange's listing-day file


def wants_base(row: dict, px: dict) -> bool:
    """Whether a listing day's stored prices were kept before its base price was, for an issue whose price no list has published."""
    return "base" not in px and offer_price(row) is None


def base_as_issue_price(row: dict, base) -> float | None:
    """The issue price out of the listing day's NSE cash bhavcopy: on a share's first trading day the file's "previous close" is the base
    price the exchange starts it from, which is its issue price. (Release 241: the past-issues list gave no final price for the 24 main-board
    issues listed since 27 Nov 2026. Checked on 26 Dec 2026: of the 82 listed issues with a published price and a row in their day's file,
    50 main board and 32 SME, all 82 agreed exactly, among them Runwal Enterprises, priced at 305 against a listed band of 290 to 302. BSE's
    own file gives 0.00 there on a first day, so it can't serve a BSE-only issue.)
    Taken only when it lies inside the issue's own price band and is a whole rupee, as every one of them was: were the row's listing day
    wrong, the field would be an ordinary close, which is seldom either. The band's top alone is never used."""
    lo, hi = row.get("low"), row.get("high")
    if not all(isinstance(v, (int, float)) and v > 0 for v in (base, lo, hi)):
        return None
    return float(base) if lo <= base <= hi and float(base).is_integer() else None


def offer_price(row: dict) -> float | None:
    """The issue's final price: the one the lists give, BSE's, else a band of one price (the US calendar's priced deal: Anthropic, ANT,
    "Offer price $83.00" with low = high = 83 and no separate price)."""
    p = row.get("price") or (row.get("bse_perf") or {}).get("issue_price")
    if p:
        return p
    lo, hi = row.get("low"), row.get("high")
    return lo if isinstance(lo, (int, float)) and lo > 0 and lo == hi else None


def with_issue_price(row: dict, perf: dict | None) -> dict | None:
    """LIVE18A-009: a performance worked out before the issue price was known (ANT's opening $111.50 and close $97.17, each "issue price not
    published" beside "Offer price $83.00" in the same row) with its changes against the offer price the row shows."""
    if not perf or perf.get("issue_price"):
        return perf
    issue = offer_price(row)
    if not issue:
        return perf
    pct = lambda v: round((v / issue - 1) * 100, 2) if isinstance(v, (int, float)) and v else None      # noqa: E731
    return {**perf, "issue_price": issue, "listing_change_pct": pct(perf.get("listing_price")), "day_change_pct": pct(perf.get("day_close")),
            "change_pct": pct(perf.get("latest"))}


def with_listing_day(row: dict, perf: dict | None) -> dict | None:
    """A performance with the listing-day figures the exchange gives (row["listing_px"]) laid in, or, without them, none from a stored
    read whose first candle was not the listing day's (a read kept from before LIVE10A-016: its "listing price" was a later close)."""
    perf = with_issue_price(row, perf)                                  # its latest close too, once the issue price is known
    px, listed = row.get("listing_px"), row.get("listing") if row.get("market") == "IN" else row.get("priced")
    issue = (perf or {}).get("issue_price") or offer_price(row)
    if isinstance(px, dict) and px.get("day") == listed and px.get("open"):
        pct = (lambda v: round((v / issue - 1) * 100, 2)) if issue else (lambda v: None)      # noqa: E731
        return {**(perf or {"latest": None, "latest_date": None, "change_pct": None, "basis": "exchange"}), "issue_price": issue,
                "listing_price": px["open"], "listing_change_pct": pct(px["open"]), "day_close": px.get("close"),
                "day_change_pct": pct(px["close"]) if px.get("close") else None, "listed": listed, "listing_basis": "exchange"}
    if perf and perf.get("listing_price") is not None and perf.get("listed") and listed and not first_session(row, perf["listed"], listed):
        return {**perf, "listing_price": None, "listing_change_pct": None, "day_close": None, "day_change_pct": None, "listed": listed}
    return perf


def attach_perf(rows: list[dict], now: datetime) -> int:
    """Store each recently listed issue's trading since its listing on its row (the lists show it without a price call each).
    An issue listed longer ago than PERF_DAYS, which the list still holds (KEEP_LISTED_DAYS is 120), is not read again at every read:
    its listing-day figures never change, so it is read once when it has none (the blog's IPO post counted 62 of 115 issues, the rest
    being those past the window), and again only after PERF_RETRY_DAYS if that read found nothing (RC4-003)."""
    n, today = 0, now.astimezone(IST).date() if rows and rows[0]["market"] == "IN" else now.astimezone(NY).date()
    budget = [LISTING_DAY_READS]
    for r in rows:
        listed = r.get("listing") if r["market"] == "IN" else r.get("priced")
        if stage_of(r, now) != "listed" or not listed:
            continue
        if (today - date.fromisoformat(listed)).days > PERF_DAYS:
            if (r.get("perf") or {}).get("day_change_pct") is not None or str(r.get("perf_tried") or "") > (today - timedelta(days=PERF_RETRY_DAYS)).isoformat():
                continue
            r["perf_tried"] = today.isoformat()
        got = performance(r, _wire["yahoo"](), today, now) if _wire["yahoo"] else None
        if r["market"] == "IN" and listing_day_prices(r, now, budget):            # LIVE11A-006: the exchange's own listing-day open and close
            got = with_listing_day(r, got or r.get("perf"))
        if got:
            r["perf"] = {**got, "at": now.isoformat(timespec="seconds")}
            n += 1
    return n


def wants_listing_day(r: dict, now: datetime) -> bool:
    """LIVE12A-004: a listed NSE issue of the last PERF_DAYS with no listing-day figures from its bhavcopy yet, not tried today."""
    if r.get("market") != "IN" or not r.get("symbol") or not r.get("listing") or stage_of(r, now) != "listed":
        return False
    px, today = r.get("listing_px"), now.astimezone(IST).date()
    if isinstance(px, dict) and px.get("day") == r["listing"] and px.get("open") and not wants_base(r, px):
        return False
    try:
        age = (today - date.fromisoformat(r["listing"])).days
    except ValueError:
        return False
    return 0 <= age <= PERF_DAYS and r.get("listing_px_tried") != today.isoformat()


def backfill_listing_days(rows: list[dict], now: datetime, budget: int = LISTING_DAY_READS) -> int:
    """LIVE12A-004: the listing-day open and close of every stored recently listed NSE issue that has none, from the listing day's
    bhavcopy, between the list reads: the read that takes them (attach_perf) runs only after the close, so the issues listed before a
    deploy showed "Listing price –" the next morning though the exchange's file of each listing day had the open (5 of 6 recent issues).
    Returns how many rows took figures; the rows are changed in place (their tries too)."""
    left, n = [budget], 0
    for r in rows:
        if left[0] <= 0:
            break
        if not wants_listing_day(r, now):
            continue
        if listing_day_prices(r, now, left):
            r["perf"] = {**with_listing_day(r, r.get("perf")), "at": now.isoformat(timespec="seconds")}
            n += 1
    return n


NEWEST_BACK = 10                       # days back the stored bhavcopies are looked through for an issue's newest official close


def newest_official(row: dict, perf: dict, now: datetime) -> dict:
    """LIVE11A-006: a performance from BSE's table of listed issues (no daily prices read) with the newest official close the stored cash
    bhavcopies hold, dated: its "latest" was an undated, days-old figure (BCSSL "₹89.88" where the 17 Nov close was ₹83.41). Nothing is
    read; a close far off the issue price (another listing under that symbol) is left out."""
    today = now.astimezone(IST).date()
    for back in range(NEWEST_BACK + 1):
        d = (today - timedelta(days=back)).isoformat()
        if d < str(row.get("listing") or ""):
            break
        c = _official(row["symbol"], d, now, False)
        if c and 0.2 <= c / perf["issue_price"] <= 5:
            return {**perf, "latest": c, "latest_date": d, "change_pct": round((c / perf["issue_price"] - 1) * 100, 2)}
    return perf


def official_perf(row: dict, perf: dict | None, now: datetime | None = None) -> dict | None:
    """A stored performance with the exchange's official closes put in where its bhavcopy is stored now (the figures kept at 20:10 may have
    been worked out before the file was out): the latest close and the listing day's, each against the issue price. Nothing is read."""
    perf = with_issue_price(row, with_listing_day(row, perf))
    if perf and row.get("market") == "IN" and row.get("symbol") and perf.get("basis") == "exchange" and perf.get("issue_price"):
        perf = newest_official(row, perf, now or _now())
    if not perf or row.get("market") != "IN" or not row.get("symbol") or perf.get("basis") != "prices" or not perf.get("issue_price"):
        return perf
    now, out = now or _now(), dict(perf)
    for day_key, px_key, pct_key in (("latest_date", "latest", "change_pct"), ("listed", "day_close", "day_change_pct")):
        c = _official(row["symbol"], out.get(day_key) or "", now, False)
        if c is not None and out.get(px_key) and official_close.same_basis(c, out[px_key]):
            out[px_key], out[pct_key] = c, round((c / out["issue_price"] - 1) * 100, 2)
    # LIVE9A-007: a stored figure whose latest close is days old (SME issues read "₹304.35 · Close 11 Nov" on 16 Nov) takes the newest
    # official close the stored bhavcopies hold for the trading days after it (the SME series are in the file)
    for c in reversed(later_closes(row, out.get("latest_date") or "", now, fetch_today=False)):      # stored files only: nothing is read
        if official_close.same_basis(c["c"], out.get("latest") or c["c"]):
            out["latest"], out["latest_date"], out["change_pct"] = c["c"], c["t"], round((c["c"] / out["issue_price"] - 1) * 100, 2)
            break
    return out


def listing_session_now(row: dict, now: datetime) -> bool:
    """Whether today (the market's own day) may be the issue's first session: an Indian issue's listing day; a US issue's day within
    US_FIRST_SESSION_DAYS of its pricing."""
    listed = row.get("listing") if row.get("market") == "IN" else row.get("priced")
    if not listed:
        return False
    today = now.astimezone(IST if row.get("market") == "IN" else NY).date().isoformat()
    return first_session(row, today, listed)


def perf_for(row: dict, ttl: float = 600) -> dict | None:
    key = ("perf", row["id"])
    hit = _cache.get(key)
    if hit is not None:
        return hit or None
    got = performance(row, _wire["yahoo"]()) if _wire["yahoo"] else None
    _cache.set(key, got or {}, ttl)
    return got


# ---------- the offer document: facts and summary ----------
def doc_key(d: dict) -> str:
    return D.doc_id(d["url"])


def read_doc(row: dict, d: dict, sebi=None) -> dict:
    """Download and read one offer document: the facts the rules find, and the excerpt the summary is written from. Stored for
    everyone under the document's id; raises SourceError when it can't be fetched."""
    url = d["url"]
    with memguard.heavy("ipo-document", force_release=True):       # the document (up to 40 MB) and its pages: one heavy job at a time, then dropped (MEM-001)
        return _read_doc(row, d, url, sebi)


def _read_doc(row: dict, d: dict, url: str, sebi=None) -> dict:
    if row["market"] == "US":
        text = D.html_text(D.download(url, head=D.HTML_HEAD))
        facts = {"kind": d.get("form") or d.get("kind"), "url": url, "us": D.us_facts(text)}
        more = ipo_more.us_read(text)
        facts = {**facts, **more, "us": {**facts["us"], **more.get("us", {})}}
        excerpt = D.us_excerpt(text)
    else:
        pdf_url = url
        if d.get("source") == "sebi" and url.endswith(".html"):
            pdf_url = (sebi or S.Sebi()).pdf(url)
            if not pdf_url:
                raise SourceError("SEBI", "SEBI's filing page has no offer document attached.")
        pages = D.pdf_pages(D.pdf_from(D.download(pdf_url)))
        facts = {"kind": d.get("kind"), "url": url, "pdf": pdf_url, "pages_read": len(pages), "promoters": D.promoters(pages),
                 "selling": D.selling_holders(pages), "objects": D.objects(pages), "financials": D.financials(pages),
                 # the tables read by fixed rules (O7): the proceeds' use, the risks the document puts first, its key indicators beside its
                 # listed peers', the holders before the offer, the peers' ratios and the earnings per share
                 "utilisation": D.utilisation(pages), "risks": D.risk_headings(pages), "kpis": D.kpis(pages), "holding": D.shareholding(pages),
                 "peers": D.peer_table(pages), "eps": D.eps_rows(pages)}
        # Release 241: the split of the offer, what the promoters paid, the balance sheet and cash flows, the cases, the managers and
        # the document's own sentences, from the same pages
        facts.update(ipo_more.read(pages, facts["financials"], [*facts["promoters"], *(x["name"] for x in facts["selling"])]))
        excerpt = D.india_excerpt(pages)
    out = {**{k: v for k, v in facts.items() if v not in (None, [], {})}, "reader": D.READER, "read_at": _now().isoformat(timespec="seconds"), "excerpt": excerpt[:34000]}
    db.set_setting(D.FACTS_KEY + doc_key(d), json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    return out


def facts_of(d: dict | None) -> dict | None:
    if not d:
        return None
    got = db.json_value(db.get_setting(D.FACTS_KEY + doc_key(d)), {})
    return got if (got.get("reader") or 0) >= D.READER_KEPT else None


def facts_stale(f: dict | None) -> bool:
    """Facts an older reader made: shown until the document is read again with the current rules (LO1-2)."""
    return bool(f) and (f.get("reader") or 0) < D.READER


def summary_of(d: dict | None) -> dict | None:
    if not d:
        return None
    got = db.json_value(db.get_setting(D.SUM_KEY + doc_key(d)), {})
    return got if got.get("reader") == D.SUMMARY_READER else None


def _ai_day() -> str:
    return _now().astimezone(IST).date().isoformat()


def _ai_budget() -> bool:
    """One more summary fits the scheduled catch-up's cap for today; counts it when it does. Item 41 (owner, 30 Oct): the cap is the
    catch-up's alone. Since SUMMARY_READER went to 2 every document summarised before wants a new summary, and the catch-up spent the
    whole shared cap re-doing old ones, so a person opening an IPO met a red "Today's summary limit is reached"."""
    day = _ai_day()
    n = int(db.get_setting("ipo:ai:" + day) or 0)
    if n >= AI_PER_DAY:
        return False
    db.set_setting("ipo:ai:" + day, str(n + 1))
    return True


def _count_asked() -> None:
    """A summary written because a person opened the IPO: counted apart, for Admin, never against the catch-up's cap."""
    day = _ai_day()
    db.set_setting("ipo:ai:asked:" + day, str(int(db.get_setting("ipo:ai:asked:" + day) or 0) + 1))


def _catch_up_rank(r: dict, now: datetime) -> int:
    """The catch-up's order (item 40): open and closed issues first, then upcoming, then those listed in the last 30 days, then the
    filed ones, the old listed issues last."""
    st = stage_of(r, now)
    if st in ("open", "closed"):
        return 0
    if st == "upcoming":
        return 1
    if st == "listed":
        return 2 if (r.get("listing") or r.get("priced") or "") >= (now.date() - timedelta(days=30)).isoformat() else 4
    return 3 if st == "filed" else 5


def ai_counts(now: datetime | None = None) -> dict:
    """Admin's line and its IPO queue table: today's catch-up summaries against its cap, the ones people asked for, the
    documents still waiting for a summary with the days they take at the cap, and the offer documents the background job
    still has to read (never read, or read by an older reader: SECMEM 4), SMALL at a time between its other reads, uncapped."""
    day = _ai_day()
    now = now or _now()
    waiting = to_read = 0
    for m in ("IN", "US"):
        for r in load(m)["rows"]:
            d = doc_to_read(r)
            facts = facts_of(d) if d else None
            if d and not summary_of(d) and (facts is None or facts.get("excerpt")):
                waiting += 1
            if d and (facts is None or facts_stale(facts)) and stage_of(r, now) in ("open", "upcoming", "closed", "listed", "filed"):
                to_read += 1
    return {"scheduled": int(db.get_setting("ipo:ai:" + day) or 0), "cap": AI_PER_DAY, "asked": int(db.get_setting("ipo:ai:asked:" + day) or 0),
            "waiting": waiting, "days": -(-waiting // AI_PER_DAY), "to_read": to_read, "per_pass": SMALL}


def make_summary(row: dict, d: dict, facts: dict, ai) -> dict:
    """The summary of one document, written once and kept (a problem is kept too, so it isn't asked again until the reader changes)."""
    out = {"reader": D.SUMMARY_READER, "at": _now().isoformat(timespec="seconds"), "doc": d["url"], "items": None, "problem": None}
    items = D.summarise(facts.get("excerpt") or "", ai)       # an AIError (the models busy) is raised: nothing is kept, it is tried again
    if not items.get("business") and not any(items.get(k) for k in D.MAX_ITEMS):
        out["problem"] = "No statement could be checked against the document."
    else:
        out["items"] = items
    db.set_setting(D.SUM_KEY + doc_key(d), json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    return out


# ---------- alerts ----------
def prefs(uid: str) -> dict:
    row = db.json_value(db.get_setting(USER_KEY + uid), {})
    events = [e for e in row.get("events") or [] if e in EVENTS] if isinstance(row.get("events"), list) else list(EVENTS)
    markets = [m for m in row.get("markets") or [] if m in ("IN", "US")] if isinstance(row.get("markets"), list) else ["IN"]
    return {"on": bool(row.get("on")), "events": events, "markets": markets, "sme": bool(row.get("sme")),
            "issues": [x for x in row.get("issues") or [] if isinstance(x, str)][-MAX_ISSUES:],
            "sent": [x for x in row.get("sent") or [] if isinstance(x, str)][-MAX_SENT:]}


def save_prefs(uid: str, p: dict) -> dict:
    db.set_setting(USER_KEY + uid, json.dumps({k: p[k] for k in ("on", "events", "markets", "sme", "sent", "issues")}, separators=(",", ":")))
    return p


def money(row: dict, v) -> str:
    if v is None:
        return "–"
    return f"${v:,.2f}" if row["market"] == "US" else f"₹{v:,.2f}".rstrip("0").rstrip(".") if isinstance(v, float) and v != int(v) else f"₹{int(v):,}"


def clock_text(hm: str) -> str:
    """"17:00" is "5 PM", "19:30" is "7:30 PM"."""
    h, m = int(hm[:2]), int(hm[3:5])
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''} {'PM' if h >= 12 else 'AM'}"


def events_on(rows: list[dict], market: str, day: date, now: datetime) -> list[dict]:
    """The dated events of `market`'s issues falling on `day`: [{id, kind, row, text}], the dates as the rows give them (an
    expected allotment or listing counts, and says so)."""
    out = []
    for r in rows:
        if r.get("market") != market or r.get("issue_status") or r.get("social"):      # an issue that did not go ahead has no events
            continue
        pub = public(r, now)
        name = r["name"]
        band = ""
        if r["market"] == "IN" and (r.get("low") or r.get("high")):
            band = (f"price band {money(r, r.get('low'))} to {money(r, r.get('high'))}" if r.get("low") != r.get("high") else f"price {money(r, r.get('high'))}")
            band += f", lot {r['lot']}" if r.get("lot") else ""
        d = day.isoformat()
        if r["market"] == "IN":
            if r.get("open") == d:
                out.append({"id": f"{r['id']}:open:{d}", "kind": "open", "row": r, "text": f"{name} opens for bidding today" + (f" ({band})." if band else ".")})
            if r.get("close") == d:
                out.append({"id": f"{r['id']}:close:{d}", "kind": "close", "row": r, "text": f"{name} closes for bidding today" + (f" at {clock_text(r['close_time'])} IST." if r.get("close_time") else ".")})
            if pub.get("allotment") == d and r.get("open"):
                out.append({"id": f"{r['id']}:allotment:{d}", "kind": "allotment", "row": r,
                            "text": f"{name}: the basis of allotment is expected today" + (" (SEBI's timetable)." if pub.get("allotment_expected") else ".")})
            if pub.get("listing") == d and r.get("open"):
                out.append({"id": f"{r['id']}:listing:{d}", "kind": "listing", "row": r,
                            "text": f"{name} is " + ("expected to list today (SEBI's timetable)." if pub.get("listing_expected") else "listing today.")})
        else:
            if r.get("expected") == d:
                out.append({"id": f"{r['id']}:listing:{d}", "kind": "listing", "row": r,
                            "text": f"{name} is expected to price today" + (f" at {money(r, r.get('low'))} to {money(r, r.get('high'))}." if r.get("low") else ".")})
            if r.get("priced") == d:
                out.append({"id": f"{r['id']}:listing:{d}", "kind": "listing", "row": r,
                            "text": f"{name} starts trading today after pricing at {money(r, r.get('price'))}." if r.get("price") else f"{name} starts trading today."})
    return out


def alert_text(items: list[dict], day: date) -> str:
    lines = [f"IPOs, {day:%a} {day.day} {day:%b}:"] + [f"- {i['text']}" for i in items[:12]]
    if len(items) > 12:
        lines.append(f"- and {len(items) - 12} more on the IPOs page")
    lines.append("Dates as the exchanges and regulators publish them. Facts, not advice.")
    return "\n".join(lines)


def _send(profile: dict, subject: str, text: str) -> list[str]:
    sent = []
    for channel, send in alerts_mod.jobs_for(profile, subject, text, "/invest/ipos", why="You get this because you turned on IPO alerts on StratLab.", label="IPO alert"):
        try:
            if alerts_mod.reached(channel, send()):
                sent.append(channel)
        except Exception as e:
            print("ipo alert failed:", channel, str(e)[:120])
    return sent


def send_alerts(market: str, day: date, now: datetime | None = None, send=None, profile=None) -> int:
    """One message to each user with IPO alerts on (and a plan that has them): the events falling on `day` for the markets and
    kinds they picked, that weren't sent before; and every event of the single issues they asked to be reminded of on an issue's own page,
    whatever the alerts are set to. Returns how many messages went."""
    now, send, profile = now or _now(), send or _send, profile or db.cached_profile
    rows = load(market)["rows"]
    todays = events_on(rows, market, day, now)
    if not todays:
        return 0
    sent = 0
    for key, raw in db.all_settings_with_prefix(USER_KEY):
        uid = key[len(USER_KEY):]
        row = db.json_value(raw, {})
        if not uid or not isinstance(row, dict) or not (row.get("on") or row.get("issues")):
            continue
        pr = prefs(uid)
        every, mine = pr["on"] and market in pr["markets"], set(pr["issues"])
        if not every and not any(i["row"].get("id") in mine for i in todays):
            continue
        try:
            p = profile(uid)
            if not allows(plan_of(p), "ipo_alerts"):
                continue
        except Exception:
            continue
        done = set(pr["sent"])
        hits = [i for i in todays if i["id"] not in done and (i["row"].get("id") in mine
                or (every and i["kind"] in pr["events"] and (pr["sme"] or i["row"].get("segment") != "sme")))]
        if not hits:
            continue
        subject = f"StratLab IPOs: {hits[0]['row']['name'][:60]}" + (f" and {len(hits) - 1} more" if len(hits) > 1 else "")
        before = pr["sent"]
        pr["sent"] = (before + [i["id"] for i in hits])[-MAX_SENT:]
        save_prefs(uid, pr)               # before the send: a kill in between drops it, never repeats it
        try:
            reached = send(p, subject[:150], alert_text(hits, day))
        except Exception as e:
            print("ipo alert failed:", str(e)[:120])
            reached = None
        if not reached:                   # an error, or nowhere to reach: the events are unsent again
            pr["sent"] = before
            save_prefs(uid, pr)
            continue
        sent += 1
    return sent


# ---------- the job ----------
def run_marker(name: str) -> str | None:
    return db.get_setting("ipo:ran:" + name)


class Job:
    """Reads the sources on a schedule: India's before the open, at midday, after the close and in the evening, the US calendar morning and evening (IST);
    the US closes again at 03:30 IST (after the New York close, so the listed issues' latest close is the day's); every quarter hour through the bidding hours it reads the bids of the issues open; the exchange's final figures after
    19:20; then the offer documents and their summaries, a few each pass. IPO alerts go out at 08:00 IST (India's dates)
    and 19:00 IST (the US dates, the New York morning). One leader container runs it; a run marker per slot and day means a
    restart never sends twice."""
    # India's lists are read again at midday and after the close (LIVE3-020: from 07:40 to 20:10 nothing re-read them, so at 18:45 the
    # list said "Read 07:40 IST" while the job had run an hour before); the read after the close takes the day's listing closes too
    # ...and every two hours or so through the session (LIVE4-003: "Read 07:40 IST" at 12:35 in market hours, with issues that had listed
    # still under "Closed")
    SLOTS = (("in-am", "07:40"), ("in-alert", "08:00"), ("us-am", "08:30"), ("in-open", "10:10"), ("in-noon", "11:50"), ("in-mid", "13:40"),
             ("in-close", "16:10"), ("us-alert", "19:00"), ("in-final", FINAL_AT), ("in-pm", "20:10"), ("us-pm", "21:30"), ("us-close", "03:30"))

    def __init__(self, sleep=time.sleep):
        self.sleep = sleep
        self.status = job_status.Status("ipo", {"last_run": None, "read": None, "docs": 0, "summaries": 0, "sent": 0, "problems": [], "last_error": None})
        self._live_at = 0.0
        self._docs_at = 0.0
        self._listings_at = 0.0
        self._listing_days_at = 0.0
        self.busy = threading.Lock()

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="ipos").start()

    def _loop(self):
        while True:
            if leader.leading():
                job_status.one_pass("ipo", lambda: self.tick(_now()), self.status, "ipos")
            time.sleep(60)

    def due(self, name: str, at: str, now: datetime) -> str | None:
        local = now.astimezone(IST)
        day = local.date().isoformat()
        if name in SLOT_UNTIL and local.strftime("%H:%M") > SLOT_UNTIL[name]:
            return None                       # the after-the-close read is for the small hours: later, the 08:30 and 21:30 reads have the same day's data
        if local.strftime("%H:%M") >= at and run_marker(name) != day and (local.strftime("%H:%M") < "23:30"):
            return day
        return None

    def tick(self, now: datetime) -> list[str]:
        """One pass: the slots due, the live bids, and a few documents. Returns what ran."""
        ran = []
        if not self.busy.acquire(blocking=False):
            return ran
        try:
            local = now.astimezone(IST)
            read_now: set[str] = set()
            # a market's one read this pass takes the listed issues' trading if any slot due for it wants that
            due_now = [n for n, a in self.SLOTS if self.due(n, a, now)]
            perf_for = {("IN" if n.startswith("in") else "US") for n in due_now if n.endswith(("-pm", "-close"))}
            for name, at in self.SLOTS:
                day = self.due(name, at, now)
                if not day:
                    continue
                db.set_setting("ipo:ran:" + name, day)          # marked first: a crash mid-read is the next slot's to repair, never a second send
                market = "IN" if name.startswith("in") else "US"
                if not name.endswith("-alert") and name != "in-final" and market in read_now:
                    ran.append(name)                             # several slots due at once (a server started late): one read of a market covers them
                    continue
                if name.endswith("-alert"):
                    n = send_alerts(market, local.date() if market == "IN" else now.astimezone(NY).date(), now)
                    self.status.update(sent=self.status["sent"] + n)
                elif name in ("in-final",):
                    self.read_open(now, final=True)
                else:
                    self.read(market, now, perf=market in perf_for)
                    read_now.add(market)
                ran.append(name)
            if not ran and self.listings_due(now):
                if self.check_listings(now):
                    ran.append("listings")
            if not ran and time.time() - self._listing_days_at >= LISTING_DAYS_EVERY:
                if self.fill_listing_days(now):
                    ran.append("listing-days")
            if self.live_due(now):
                self.read_open(now)
                ran.append("live")
            elif not ran and (m := self.retry_due(now)):
                self.read(m, now)
                ran.append(f"retry-{m.lower()}")
            if not ran and time.time() - self._docs_at > 120 and not self.first_read(now):
                self._docs_at = time.time()
                if self.read_docs(now):
                    ran.append("docs")
        finally:
            self.busy.release()
        return ran

    def first_read(self, now: datetime) -> bool:
        """With nothing stored yet (a new server), read both markets at once."""
        did = False
        for m in ("IN", "US"):
            if not load(m)["rows"] and not (state().get(m) or {}).get("tried", "") > (now - timedelta(minutes=30)).isoformat():
                st = state()
                st[m] = {**(st.get(m) or {}), "tried": now.isoformat(timespec="seconds")}
                save_state(st)
                self.read(m, now, perf=True)
                did = True
        return did

    def listings_due(self, now: datetime) -> bool:
        """The stored closed issues past their timetable listing day are looked for in the broker's list every LISTINGS_EVERY through the
        day, not only at a list read: the morning's read comes before the broker is signed in for the day, so an SME issue that no exchange
        list reports listed sat under "Closed" until the next day's read found the broker signed in (LIVE4-003: Core4 Engineers a week)."""
        local = now.astimezone(IST)
        if not ("08:15" <= local.strftime("%H:%M") <= "22:00") or time.time() - self._listings_at < LISTINGS_EVERY:
            return False
        return any(awaiting_listing(r, now) for r in load("IN")["rows"])

    def fill_listing_days(self, now: datetime) -> int:
        """backfill_listing_days over the stored Indian rows, kept again when any was tried (LIVE12A-004). Returns how many took figures."""
        self._listing_days_at = time.time()
        got = load("IN")
        if not any(wants_listing_day(r, now) for r in got["rows"]):
            return 0
        rows = [dict(r) for r in got["rows"]]
        n = backfill_listing_days(rows, now)
        if rows != got["rows"]:                  # a row tried (or filled): kept, so a try is made once a day
            save("IN", rows, got["checked"], as_of=got["as_of"])
            keep_list("IN")
        return n

    def check_listings(self, now: datetime) -> int:
        """confirm_listings over the stored rows; the rows are kept again when one moved. Returns how many moved."""
        self._listings_at = time.time()
        got = load("IN")
        rows, problems = [dict(r) for r in got["rows"]], []
        n = confirm_listings(rows, now, problems)
        if n:
            save("IN", rows, got["checked"], as_of=got["as_of"])
            keep_list("IN")
        return n

    def live_due(self, now: datetime) -> bool:
        """An open issue's bids are read every quarter hour through its bidding hours, and every five minutes while it has none stored yet,
        so the first bids show at once (RC2A-006: EAAA's came up on NSE at 10:03 and on ours at 10:06, on someone's request)."""
        local = now.astimezone(IST)
        hm = local.strftime("%H:%M")
        if not is_trading_day("IN", local.date()):
            return False
        live = [r for r in load("IN")["rows"] if stage_of(r, now) == "open" and (lambda w: w[0] <= hm <= w[1])(live_window(r))]
        if not live:
            return False
        every = LIVE_FIRST if any(not r.get("sub") for r in live) else LIVE_EVERY
        return time.time() - self._live_at >= every

    def retry_due(self, now: datetime) -> str | None:
        """The market whose last read met a busy source (a rate limit) and is read again, twice a day at most, after RETRY_AFTER: the note
        that "some sources couldn't be read" would otherwise stand until the evening's read (RC2A-006). Inside the job's own loop."""
        local = now.astimezone(IST)
        if not ("08:15" <= local.strftime("%H:%M") <= "22:00"):
            return None
        day = local.date().isoformat()
        for m in ("IN", "US"):
            st = (state().get(m) or {})
            if not any(busy(x) for x in st.get("problems") or []) or not st.get("read"):
                continue
            if datetime.fromisoformat(st["read"]) > now - timedelta(seconds=RETRY_AFTER):
                continue
            tried = db.json_value(db.get_setting(f"ipo:retry:{m}"), {})
            if tried.get("day") == day and tried.get("n", 0) >= RETRIES:
                continue
            db.set_setting(f"ipo:retry:{m}", json.dumps({"day": day, "n": tried.get("n", 0) + 1 if tried.get("day") == day else 1}))
            return m
        return None

    def read(self, market: str, now: datetime, perf: bool = False) -> dict:
        """Read one market's sources and keep the rows; with `perf`, also how each recently listed issue has traded since."""
        today = now.astimezone(IST).date() if market == "IN" else now.astimezone(NY).date()
        missing: list[str] = []
        pages: dict = {}
        months: list[str] = []
        if market == "IN":
            feed = _wire["feed"]()
            rows, problems = refresh_india(feed, _wire["sebi"](), today, now, sleep=self.sleep, check=missing)
        else:
            rows, problems = refresh_us(_wire["calendar"](), _wire["edgar"](), today, now, check=missing, pages=pages, months_failed=months, sleep=self.sleep,
                                        second=_wire["second"])
        if perf:
            attach_perf(rows, now)
        if market == "IN":
            # the listed issues go into the two-year history too (ipo_history.py), so it stays current without reading anything again
            from . import ipo_history
            _try(problems, "the IPO history", lambda: ipo_history.absorb(rows, today, now))
        # e57: the issues waiting for the exchange's dates last, so a gap or a Check is never pushed out of the kept lines by them
        missing.sort(key=lambda x: waiting(x))
        load_ = load(market)
        # (the check compares with what the lists said this read; when they weren't read, nothing is compared)
        checked = {**load_["checked"], "read": now.isoformat(timespec="seconds"), "problems": problems[:6], "missing": missing[:12]}
        if rows is not load_["rows"] or problems or missing:
            save(market, rows, checked, as_of=now.isoformat(timespec="seconds") if len(problems) < 4 else load_["as_of"])
            keep_list(market)
        st = state()
        prev = st.get(market) or {}
        st[market] = {**prev, "read": now.isoformat(timespec="seconds"), "problems": problems[:6], "missing": missing[:12], "rows": len(rows)}
        if market == "US":
            # the company filing pages the SEC didn't answer: each runs in a row (autofix.streaks), and those worth a check (owner, 13 Nov:
            # 2 pages that didn't answer once opened a check that cleared on the retry, every few hours): the same page failing two runs
            # running, or a large share of the pages looked up failing in this run
            # R210 (the owner's Admin, 23 Dec: "Oct 2026 calendar: Couldn't reach The US market calendar" as a Check until the retry): the rows of
            # a month that didn't answer once stay as they were read this morning, so it is said only when it fails runs in a row, or most fail
            st[market]["months_failing"] = streak = autofix.streaks(prev.get("months_failing"), months, [
                f"{m:%b %Y}" for m in _calendar_months(today) if f"{m:%b %Y}" not in months])
            quiet = {m for m in months if m not in autofix.lasting(months, streak, len(_calendar_months(today)))}
            problems = [p for p in problems if not any(p.startswith(f"{m} calendar: ") for m in quiet)]
            st[market]["problems"] = problems[:6]
            failed, read_ = pages.get("failed") or [], pages.get("read") or []
            counts = autofix.streaks(prev.get("pages_failing"), failed, read_)
            keep = autofix.lasting(failed, counts, len(failed) + len(read_))
            again = all(counts.get(k, 0) >= autofix.REPEAT_RUNS for k in keep)
            st[market].update(pages_failing=counts, pages_note=(
                (f"{len(keep)} company filing page{'s' if len(keep) != 1 else ''} the SEC didn't answer in {autofix.REPEAT_RUNS} runs in a row "
                 if again else f"{len(failed)} of {len(failed) + len(read_)} company filing pages the SEC didn't answer in the last run ")
                + f"({keep[0]}{' and more' if len(keep) > 1 else ''}); read again at the next run.") if keep else None)
        save_state(st)
        # Admin shows a gap the same day: what a list has that ours doesn't, from both markets' last reads, as the job's problems (IPO-002);
        # a line that waits on the issuer (AWAITS) is a Check, not a Problem
        lines = [(f"{'India' if m == 'IN' else 'US'}", x) for m in ("IN", "US") for x in (st.get(m) or {}).get("missing", [])[:6]]
        gaps = [f"Missing ({where}): {x}" for where, x in lines if not awaits(x) and not waiting(x)]
        waits = [f"To check ({where}): {x}" for where, x in lines if awaits(x)]
        # e57: a red herring prospectus filed within the window, no exchange list naming the issue yet: waiting, never a failure or a Check
        pending = [f"Waiting ({where}): {x}" for where, x in lines if waiting(x)]
        # one company's filing page the SEC answered with a 500 is a Check with its own words, not a red feed (LIVE1C-002): a Problem is
        # the feed itself failing, and the same feed reads India's issues and bids besides
        # ...and only a page that keeps failing (or many at once) is one: one that didn't answer in a single run is in the log, and the job
        # looks it up again at its next run by itself
        major = [p for p in problems if not p.startswith(MINOR_PREFIX)]
        minor = (st.get("US") or {}).get("pages_note")
        notes = ([f"{len(waits)} filing{'s' if len(waits) != 1 else ''} with the regulators {'has' if len(waits) == 1 else 'have'} no exchange "
                  "listing yet; looked for again each day."] if waits else []) + ([minor] if minor else [])
        self.status.update(last_run=now.isoformat(timespec="seconds"), read=market, problems=(gaps + waits + problems[:5])[:10],
                           last_error=(f"{len(gaps)} issue{'s' if len(gaps) != 1 else ''} on the exchanges' lists {'is' if len(gaps) == 1 else 'are'} missing from ours."
                                       if gaps else major[0][:200] if major else None),
                           check=" ".join(notes) or None, waiting=pending)
        return {"rows": len(rows), "problems": problems, "missing": missing}

    def read_open(self, now: datetime, final: bool = False) -> int:
        """The bids of the Indian issues open now (or, after 19:20, the issues that closed in the last two days): their own pages."""
        feed = _wire["feed"]()
        rows = load("IN")["rows"]
        local = now.astimezone(IST).date()
        problems, n = [], 0
        for r in rows:
            st = stage_of(r, now)
            recent = r.get("close") and (local - date.fromisoformat(r["close"])).days <= 2
            if not r.get("symbol") or not (st == "open" or (final and (st == "closed" or recent))):
                continue
            got = _try(problems, r["symbol"], lambda r=r: S.nse_detail(feed.nse.ipo_detail(r["symbol"], r.get("series") or "EQ")))
            if got:
                apply_detail(r, got)
                n += 1
            self.sleep(0.6)
        if n:
            load_ = load("IN")
            save("IN", rows, load_["checked"], as_of=load_["as_of"])
            keep_list("IN")
        self._live_at = time.time()
        self.status.update(last_run=now.isoformat(timespec="seconds"), read="IN bids", problems=problems[:5], last_error=problems[0][:200] if problems else None)
        return n

    def read_docs(self, now: datetime, limit: int = SMALL) -> int:
        """Read the offer documents not read yet (the ones nearest their dates first), then summarise the ones read: a few a pass."""
        todo = []
        for m in ("IN", "US"):
            for r in load(m)["rows"]:
                d = doc_to_read(r)
                st = stage_of(r, now)
                kept = facts_of(d) if d else None
                if d and st in ("open", "upcoming", "closed", "listed", "filed") and (not kept or facts_stale(kept)) and (st != "listed" or not (r.get("listing") or r.get("priced") or "") < (now.date() - timedelta(days=30)).isoformat()):
                    # a document an older reader read waits behind every one not read at all (LO1-2)
                    todo.append(((0 if st in ("open", "closed") else 1 if st == "upcoming" else 2) + (3 if kept else 0), r.get("open") or r.get("expected") or r.get("filed") or "", r, d))
        todo.sort(key=lambda t: (t[0], t[1]))
        done, problems = 0, []
        for _, _, r, d in todo[:limit]:
            tried = db.json_value(db.get_setting("ipo:try:" + doc_key(d)), {})
            if tried.get("n", 0) >= 3 and tried.get("at", "") > (now - timedelta(days=1)).isoformat():
                continue
            try:
                read_doc(r, d, _wire["sebi"]())
                done += 1
            except Exception as e:
                problems.append(f"{r['name'][:30]}: {str(e)[:100]}")
                db.set_setting("ipo:try:" + doc_key(d), json.dumps({"n": tried.get("n", 0) + 1, "at": now.isoformat(timespec="seconds")}))
        made = 0
        waiting = []
        for m in ("IN", "US"):
            for r in load(m)["rows"]:
                d = doc_to_read(r)
                facts = facts_of(d)
                if r.get("filed_from") == "sec" and stage_of(r, now) == "filed":
                    continue               # a company that has only filed, known from the SEC alone: its summary is written when someone opens it
                if d and facts and not summary_of(d) and facts.get("excerpt"):
                    waiting.append((_catch_up_rank(r, now), -int((r.get("open") or r.get("listing") or r.get("priced") or r.get("filed") or "0000").replace("-", "")[:8] or 0), r, d, facts))
        # the issues people are looking at now first, the old listed ones last (item 40)
        waiting.sort(key=lambda t: (t[0], t[1]))
        for _, _, r, d, facts in waiting[:2]:
            if not _ai_budget():
                problems.append("Today's catch-up limit is reached; the rest are written tomorrow (a person opening an IPO still gets its summary).")
                break
            try:
                with AI.bulk():                  # the catch-up pass: Claude Haiku only (a person opening an IPO keeps Sonnet)
                    make_summary(r, d, facts, _wire["ai"]() if _wire["ai"] else None)
                made += 1
            except AIError as e:
                problems.append(f"{r['name'][:30]}: {str(e)[:100]}")
                break
        if done or made or problems:
            self.status.update(docs=self.status["docs"] + done, summaries=self.status["summaries"] + made, last_run=now.isoformat(timespec="seconds"),
                               **({"problems": problems[:5], "last_error": problems[0][:200]} if problems else {}))
        # LIVE3-007: this pass's own outcome, kept apart from the job's last_error (the next bids read, every quarter of an hour, wrote
        # that back to none, so a catch-up that wrote 0 of 120 all day said nothing on Admin)
        self.status["docs_pass"] = {"at": now.isoformat(timespec="seconds"), "read": done, "summaries": made, "waiting": len(waiting),
                                    "error": problems[0][:200] if problems else None}
        return done + made


job = Job()


# ---------- the API ----------
def _rows_of(market: str) -> list[dict]:
    return load(market)["rows"]


def _find(rid: str) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", rid or ""):
        err(404, "no_ipo", "That IPO isn't on the list.")
    for m in ("IN", "US"):
        for r in _rows_of(m):
            if r["id"] == rid:
                return r
    err(404, "no_ipo", "That IPO isn't on the list.")


DOC_NAMES = {"RHP": "Red herring prospectus (RHP)", "DRHP": "Draft red herring prospectus (DRHP)", "Prospectus": "Prospectus", "Addendum": "Addendum",
             "S-1": "Registration statement (S-1)", "S-1/A": "Amended registration statement (S-1/A)", "F-1": "Registration statement (F-1)",
             "F-1/A": "Amended registration statement (F-1/A)", "424B4": "Final prospectus (424B4)", "424B1": "Final prospectus (424B1)",
             "424B3": "Prospectus (424B3)", "424B5": "Prospectus (424B5)"}
SOURCE_NAMES = {"sebi": "SEBI", "nse": "NSE, ZIP", "sec": "SEC"}
LINK_HOSTS = ("https://www.sebi.gov.in/", *(f"https://{h}/" for h in D.nse_archive.HOSTS), "https://www.sec.gov/")   # every archive host (fix98)


def doc_links(row: dict) -> list[dict]:
    """The offer documents to open, from the regulators' and exchanges' own sites, the one the facts are read from first."""
    first = doc_to_read(row)
    out = []
    for d in row.get("docs") or []:
        url = d.get("link") or d.get("url") or ""
        if not url.startswith(LINK_HOSTS):
            continue
        kind = d.get("kind") or ""
        out.append({"kind": kind, "label": DOC_NAMES.get(kind, kind or "Document"), "source": SOURCE_NAMES.get(d.get("source"), ""), "url": url,
                    "date": d.get("date"), "read": bool(first and first.get("url") == d.get("url"))})
    order = {"RHP": 0, "Prospectus": 0, "424B4": 0, "424B1": 0, "DRHP": 1, "S-1/A": 1, "F-1/A": 1, "S-1": 2, "F-1": 2}
    return sorted(out, key=lambda d: (order.get(d["kind"], 3), d["source"] != "SEBI", d["date"] or ""))[:8]


FIRST_DAY_WAIT = 1.0                   # seconds the list waits, in all, for the opening prices of the issues in their first session


def needs_opening(row: dict, perf: dict | None, now: datetime) -> bool:
    return not (perf or {}).get("listing_price") and listing_session_now(row, now)


def first_day_perfs(rows: list[dict], now: datetime) -> dict[str, dict]:
    """The performance of each listed issue in its first session, read from its prices once for every visitor: {id: performance}. The reads go
    one after another in a single background read that the list waits a second for, in all; what isn't back yet is there on the next look
    (30 Dec 2026: each one was read while the page waited, a second or more an issue, every ten minutes)."""
    due = [r for r in rows if listing_session_now(r, now) and needs_opening(r, official_perf(r, r.get("perf"), now), now)]
    if not due:
        return {}
    try:
        return swr.get(("ipo-first-day", *(r["id"] for r in due)), lambda: {r["id"]: p for r in due if (p := perf_for(r))}, fresh=600, keep=1800, wait=FIRST_DAY_WAIT)
    except swr.Pending:
        return {r["id"]: hit for r in due if (hit := _cache.get(("perf", r["id"])))}
    except Exception:                      # the prices didn't answer: the stored figures stand
        return {}


def list_row(row: dict, now: datetime, first: dict | None = None) -> dict:
    """`first`: the first-session performances already read for the whole list (first_day_perfs); without it this row's is read here."""
    pub = public(row, now)
    sub = row.get("sub") or {}
    perf = official_perf(row, row.get("perf"), now)
    if pub["stage"] == "listed" and needs_opening(row, perf, now):
        # LIVE17A-007: the lists' stored figures are taken after the close; on its first session an issue's opening price is read here
        # (kept 10 minutes for every visitor) once it has opened
        perf = official_perf(row, (perf_for(row) if first is None else first.get(row["id"])) or perf, now)
    keys = ("id", "market", "segment", "name", "symbol", "stage", "open", "close", "close_time", "allotment", "allotment_expected", "listing", "listing_expected",
            "low", "high", "price", "price_source", "lot", "lot_amount", "min_lots", "min_amount", "min_basis", "size", "size_basis", "size_base", "size_parts", "issue_status", "exchanges", "exchange",
            "expected", "priced", "filed", "shares", "currency", "size_was")
    out = {k: pub.get(k) for k in keys if pub.get(k) is not None}
    out["docs"] = sorted({d["kind"] for d in doc_links(row) if d["kind"]})
    if sub.get("times") is not None:
        out["sub_times"], out["sub_as_of"] = sub["times"], sub.get("as_of")
        if pub["stage"] == "open" and row.get("sub_read"):
            out["sub_read"] = row["sub_read"]
    if perf:
        out["perf"] = {k: perf.get(k) for k in ("listing_price", "listing_change_pct", "latest", "change_pct", "latest_date", "at") if perf.get(k) is not None}
    # LIVE14A-013: where the lot and the bids come from, so a row without them says why: the issue's own NSE page (read every quarter
    # hour while bidding), whether the app has that page for the issue ("page"), and when it last read it ("page_at")
    if row.get("market") == "IN" and pub["stage"] in ("upcoming", "open", "closed"):
        out["page"] = bool(row.get("symbol") and row.get("series"))
        if row.get("detail_at"):
            out["page_at"] = row["detail_at"]
    return out


ORDER = {"upcoming": (lambda r: r.get("open") or r.get("expected") or "9999", False), "open": (lambda r: r.get("close") or "", False),
         "closed": (lambda r: r.get("listing") or r.get("close") or "", False), "listed": (lambda r: r.get("listing") or r.get("priced") or "", True),
         "filed": (lambda r: r.get("filed") or "", True),
         "withdrawn": (lambda r: r.get("close") or r.get("open") or "", True), "social": (lambda r: r.get("close") or r.get("open") or "", True)}


def channels_of(profile: dict) -> list[str]:
    from . import stock_alerts
    try:
        return stock_alerts.channels(profile)
    except Exception:
        return []


def prefs_view(profile: dict) -> dict:
    p = prefs(profile["id"])
    return {"on": p["on"], "events": p["events"], "markets": p["markets"], "sme": p["sme"], "issues": p["issues"], "allowed": allows(profile["_plan"], "ipo_alerts"),
            "plan": PLANS[FEATURE_PLAN["ipo_alerts"]]["name"], "channels": channels_of(profile), "event_names": EVENTS}


def reminders(profile: dict, now: datetime | None = None) -> dict | None:
    """What the Alerts page says of a person's IPO reminders: the general alert, and each issue asked for on its own page with its next date
    ahead (31 Dec 2026: a reminder was kept and sent, and the page that lists every alert said "No alerts on"). None when nothing is set."""
    p = prefs(profile["id"])
    if not p["on"] and not p["issues"]:
        return None
    now = now or _now()
    today, out = now.astimezone(IST).date().isoformat(), []
    want = set(p["issues"])
    for m in ("IN", "US") if want else ():
        for r in load(m)["rows"]:
            if r["id"] not in want:
                continue
            pub = public(r, now)
            days = ([("open", r.get("open"), False), ("close", r.get("close"), False), ("allotment", pub.get("allotment"), bool(pub.get("allotment_expected"))),
                     ("listing", pub.get("listing"), bool(pub.get("listing_expected")))] if m == "IN" else [("listing", r.get("priced") or r.get("expected"), not r.get("priced"))])
            ahead = [] if r.get("issue_status") or r.get("social") else sorted((d, i, k, e) for i, (k, d, e) in enumerate(days) if d and d >= today)
            nxt = ahead[0] if ahead else None
            out.append({"id": r["id"], "name": r["name"], "market": m, "kind": nxt and nxt[2], "date": nxt and nxt[0], "expected": bool(nxt and nxt[3])})
    out.sort(key=lambda x: (x["date"] is None, x["date"] or "", x["name"]))
    return {"on": p["on"], "markets": p["markets"], "allowed": allows(profile["_plan"], "ipo_alerts"), "plan": PLANS[FEATURE_PLAN["ipo_alerts"]]["name"], "issues": out}


def next_read(market: str, now: datetime, problems: list[str] | None = None, read_at: str | None = None) -> str | None:
    """LIVE20A-007: when the market's list is read next (ISO, with its offset): the job's next slot for that market, or the retry of a read that
    met a busy source when it comes first. The note under a read with problems said "It is read again within the hour" at 08:24 ET, 10.4 h
    after the read, while the next US read was the 21:30 IST slot; it now says when."""
    local = now.astimezone(IST)
    slots = [(n, a) for n, a in Job.SLOTS if n.startswith(market.lower()) and not n.endswith("-alert") and n != "in-final"]
    best = None
    for days in range(0, 3):
        day = (local + timedelta(days=days)).date()
        for n, a in slots:
            hh, mm = (int(x) for x in a.split(":"))
            t = datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST)
            if t <= local or (n in SLOT_UNTIL and a > SLOT_UNTIL[n]):
                continue
            best = t if best is None or t < best else best
        if best:
            break
    if problems and read_at and any(busy(x) for x in problems):
        try:
            retry = datetime.fromisoformat(read_at) + timedelta(seconds=RETRY_AFTER)
            r_local = max(retry, now).astimezone(IST)
            if "08:15" <= r_local.strftime("%H:%M") <= "22:00" and (best is None or r_local < best):
                best = r_local
        except ValueError:
            pass
    return best.isoformat(timespec="minutes") if best else None


def warm() -> None:
    """Both lists' stored rows and the closes they show, read once after a restart, so the first person to open the page doesn't wait for them
    (2.3 s on 31 Dec 2026, half a second from then on). Stored copies only, in the memory the page itself fills."""
    now = _now()
    with db.reading():
        for market in ("IN", "US"):
            official_close.read_ahead(closes_wanted([r for r in load(market)["rows"] if stage_of(r, now) == "listed"], now))
        for d in list(db._memo.get() or {}):
            if d.startswith(official_close.KEY):
                official_close.stored(d[len(official_close.KEY):])
    for market in ("IN", "US"):
        keep_list(market)


def keep_list(market: str) -> None:
    """The list made ahead of its next visitor: after a restart, and when its rows were stored anew."""
    try:
        got = load(market)
        shared_list(market, got, _now())
    except Exception as e:                 # the page makes its own
        print("ipo: list not made ahead:", market, str(e)[:120])


@router.get("/invest/ipos")
def ipos_list(market: str = "IN", profile=Depends(current_profile)):
    """One market's issues in their stages (upcoming, open, closed and awaiting listing, recently listed, and offer documents filed with no dates
    yet), each with its dates, price band, lot, size and the bids so far; and your IPO alert settings. Free for everyone."""
    if market not in ("IN", "US"):
        err(404, "no_market", "That market isn't on the list.")
    now = _now()
    got = load(market)
    return ok({**shared_list(market, got, now), "next_read": next_read(market, now, got["checked"].get("problems"), got["checked"].get("read")),
               "prefs": prefs_view(profile)})


LIST_FRESH, LIST_KEEP = 120, 6 * 3600  # seconds the made list is served as it is, and then served while it is made again behind the page
FIRST_DAY_FRESH = 20                   # ...on a day an issue on it starts trading: its opening price comes in within the minute


_list_key: dict[str, tuple] = {}       # market -> the key of the list kept now


def shared_list(market: str, got: dict, now: datetime) -> dict:
    """The part of a market's list that is the same for everyone, made once for all visitors. 1 Jan 2027: each visit made it again from some
    280 issues, 2 to 17 s while the server was building decks, and the Calendar waited for it too. A kept one is for the rows as stored, the
    day, each issue's stage and the closes stored: when one of them changes it is made again at once, never served as it was."""
    rows, today = got["rows"], now.astimezone(IST if market == "IN" else NY).date().isoformat()
    stages = [stage_of(r, now) for r in rows]
    if not rows:
        return make_list(market, got, now)
    key = ("ipo-list", market, today, zlib.crc32("".join(stages).encode()), zlib.crc32(str(db.get_setting(ROWS_KEY + market)).encode()),
           official_close.saves[0] if market == "IN" else 0)
    if _list_key.get(market) != key:       # the one made before this change is of no use to anyone
        swr.drop(_list_key.get(market))
        _list_key[market] = key
    first = any(s == "listed" and listing_session_now(r, now) for r, s in zip(rows, stages))

    def read():
        with db.reading():
            return make_list(market, got, now)
    return swr.get(key, read, fresh=FIRST_DAY_FRESH if first else LIST_FRESH, keep=LIST_KEEP)


def make_list(market: str, got: dict, now: datetime) -> dict:
    tabs: dict[str, list] = {k: [] for k in ORDER}
    for r in got["rows"]:
        tabs.setdefault(stage_of(r, now), []).append(r)
    official_close.read_ahead(closes_wanted(tabs["listed"], now))
    out, first = {}, first_day_perfs(tabs["listed"], now)
    for k, rows in tabs.items():
        key, rev = ORDER[k]
        out[k] = [list_row(r, now, first) for r in sorted(rows, key=key, reverse=rev)][:LIST_MAX]
    # the bids of the open issues are read through the day, the lists twice: when the newest bids were read, and when the lists' problems were noted
    reads = [r.get("sub_read") for r in tabs.get("open", []) if r.get("sub_read")]
    return {"market": market, "as_of": got["as_of"], "bids_read": max(reads) if reads else None, "tabs": out, "counts": {k: len(v) for k, v in tabs.items()}, "note": NOTE[market],
            "problems": (got["checked"].get("problems") or [])[:3], "problems_at": got["checked"].get("read") if got["checked"].get("problems") else None,
            "today": now.astimezone(IST if market == "IN" else NY).date().isoformat()}


_live: dict[str, float] = {}


def live_refresh(row: dict, now: datetime) -> bool:
    """An open Indian issue's bids, read again when the stored ones are older than five minutes (through the bidding hours), so a
    page open during bidding is never a quarter of an hour behind. One read per issue at a time."""
    if row["market"] != "IN" or stage_of(row, now) != "open" or not row.get("symbol") or not _wire["feed"]:
        return False
    local = now.astimezone(IST)
    lo, hi = live_window(row)
    if not (lo <= local.strftime("%H:%M") <= hm_add(hi, -LIVE_AFTER)):
        return False
    if time.time() - _live.get(row["id"], 0) < 300:
        return False
    _live[row["id"]] = time.time()
    try:
        got = S.nse_detail(_wire["feed"]().nse.ipo_detail(row["symbol"], row.get("series") or "EQ"))
    except Exception:
        return False
    if not got:
        return False
    with _lock:
        cur = load("IN")
        for r in cur["rows"]:
            if r["id"] == row["id"]:
                apply_detail(r, got)
                row.update(r)
        save("IN", cur["rows"], cur["checked"], as_of=cur["as_of"])
    return True


def facts_view(row: dict) -> dict:
    d = doc_to_read(row)
    f = facts_of(d)
    if not d:
        return {"state": "none"}
    if not f:
        return {"state": "pending", "kind": d.get("kind")}
    out = {k: f[k] for k in ("promoters", "selling", "objects", "financials", "us", "pages_read", "utilisation", "risks", "kpis", "holding", "peers", "eps",
                             "split", "cost", "statements", "contingent", "cases", "handlers", "says") if k in f}
    if out.get("objects"):
        out["objects"] = D.objects_view(out["objects"])
    if "us" not in f and not out.get("holding") and not facts_stale(f):
        out["holding_unread"] = True          # the page says the table couldn't be read, not an empty space (LO1-2)
    return {"state": "ready", "kind": f.get("kind"), "read_at": f.get("read_at"), **out}


def summary_view(row: dict, profile: dict) -> dict:
    allowed = allows(profile["_plan"], "ipo_summary")
    plan = PLANS[FEATURE_PLAN["ipo_summary"]]["name"]
    d = doc_to_read(row)
    if not allowed:
        return {"allowed": False, "plan": plan, "state": "locked", "kind": d.get("kind") if d else None}
    if not d:
        return {"allowed": True, "plan": plan, "state": "none"}
    s = summary_of(d)
    if s and s.get("items"):
        return {"allowed": True, "plan": plan, "state": "ready", "kind": d.get("kind"), "at": s.get("at"), "items": D.tidy_summary(s["items"])}
    if s and s.get("problem"):
        return {"allowed": True, "plan": plan, "state": "problem", "kind": d.get("kind"), "message": s["problem"]}
    return {"allowed": True, "plan": plan, "state": "pending", "kind": d.get("kind")}


@router.get("/invest/ipos/alerts")
def ipos_alerts_get(profile=Depends(current_profile)):
    return ok(prefs_view(profile))


class AlertReq(BaseModel):
    on: bool = False
    events: list[str] = Field(default_factory=lambda: list(EVENTS), max_length=len(EVENTS))
    markets: list[str] = Field(default_factory=lambda: ["IN"], max_length=2)
    sme: bool = False
    issues: list[str] | None = Field(default=None, max_length=MAX_ISSUES)        # the single issues to be reminded of; left out, they stay as they are


@router.put("/invest/ipos/alerts")
def ipos_alerts_put(req: AlertReq, profile=Depends(current_profile)):
    """Your IPO alert settings: which events, which markets, whether SME issues count, and the single issues to be reminded of. Turning
    alerts on is Basic and up."""
    p = prefs(profile["id"])
    if (req.on or set(req.issues or ()) - set(p["issues"])) and not allows(profile["_plan"], "ipo_alerts"):
        err(402, "upgrade_required", f"IPO alerts are on the {PLANS[FEATURE_PLAN['ipo_alerts']]['name']} plan.")
    events = [e for e in dict.fromkeys(req.events) if e in EVENTS]
    markets = [m for m in dict.fromkeys(req.markets) if m in ("IN", "US")]
    if req.on and (not events or not markets):
        err(400, "nothing_picked", "Pick at least one kind of event and one market to be alerted about.")
    p.update(on=req.on, events=events, markets=markets, sme=req.sme)
    if req.issues is not None:
        known = {r["id"] for m in ("IN", "US") for r in load(m)["rows"]}
        p["issues"] = [i for i in dict.fromkeys(req.issues) if i in known]
    save_prefs(profile["id"], p)
    return ok(prefs_view(profile))


@router.get("/invest/ipos/{rid}")
def ipo_detail(rid: str, profile=Depends(current_profile)):
    """One issue: its dates, price band, lot, size, the offer document and what a rule reads from it (promoters, selling
    shareholders, the objects, the last three years' revenue and profit), the bids by category, how it has traded since listing, and
    the summary (Basic and up). Free for everyone except the summary."""
    row = _find(rid)
    now = _now()
    live_refresh(row, now)
    pub = public(row, now, split_of(row))
    sub = (row.get("sub") or None)
    perf = row.get("perf") if (row.get("perf") or {}).get("at", "") > (now - timedelta(hours=1)).isoformat() else None
    if pub["stage"] == "listed" and not perf:
        perf = perf_for(row) or row.get("perf")
    perf = official_perf(row, perf, now)
    keys = ("id", "market", "segment", "name", "symbol", "stage", "isin", "industry", "exchanges", "exchange", "open", "close", "close_time", "hours", "allotment", "allotment_expected",
            "listing", "listing_expected", "low", "high", "price", "price_source", "lot", "retail_max", "face_value", "lot_amount", "min_lots", "min_amount", "min_basis", "size", "size_basis", "size_base", "size_parts", "issue_status",
            "fresh", "ofs", "fresh_cr", "ofs_cr", "size_shares", "issue_type", "issue_text", "lead_managers", "registrar", "expected", "priced", "filed",
            "shares", "amount", "currency", "industry", "credit", "credit_expected", "size_in_bids", "anchor_shares", "size_was")
    ipo = {k: pub.get(k) for k in keys if pub.get(k) is not None}
    if row["market"] == "IN" and row.get("symbol"):
        ipo["company_link"] = f"/research/IN/{row['symbol']}"
    elif row["market"] == "US" and row.get("symbol"):
        ipo["company_link"] = f"/research/US/{row['symbol']}"
    try:                     # seo208: the issue's public page, to share (an Indian issue in a stage with a page)
        from .ipo_pages import public_path
        page = public_path(rid)
    except Exception:
        page = None
    return ok({"ipo": ipo, "documents": doc_links(row), "facts": facts_view(row), "summary": summary_view(row, profile), "public_page": page,
               "subscription": ({**sub, "live": pub["stage"] == "open", "read": row.get("sub_read")} if sub else None), "perf": perf,
               "note": NOTE[row["market"]], "prefs": prefs_view(profile)})


_reading = threading.Lock()


@router.post("/invest/ipos/{rid}/summary")
def ipo_summary(rid: str, profile=Depends(current_profile)):
    """Read the offer document and write its summary now, when the scheduled job hasn't yet (Basic and up). Each document is
    summarised once for everyone; this reads one at a time ("busy": the page waits and asks again by itself). Item 41: a person is
    never held to the day's cap, which is the scheduled catch-up's alone."""
    if not allows(profile["_plan"], "ipo_summary"):
        err(402, "upgrade_required", f"The summary of the offer document is on the {PLANS[FEATURE_PLAN['ipo_summary']]['name']} plan.")
    row = _find(rid)
    d = doc_to_read(row)
    if not d:
        err(404, "no_document", "No offer document has been found for this issue yet.")
    if not summary_of(d):
        if not _reading.acquire(blocking=False):
            err(429, "busy", "Another offer document is being read. Try again in a minute.")
        try:
            facts = facts_of(d)
            try:
                facts = facts or read_doc(row, d, _wire["sebi"]())
                if not summary_of(d):
                    make_summary(row, d, facts, _wire["ai"]() if _wire["ai"] else None)
                    _count_asked()
            except AIError as e:
                err(503, "ai_unavailable", str(e))
            except SourceError as e:
                err(503, "document_unavailable", str(e))
        finally:
            _reading.release()
    return ok({"facts": facts_view(row), "summary": summary_view(row, profile)})


@router.get("/admin/ipos/queue")
def ipos_queue(_=Depends(admin.admin_profile)):
    """Admin's IPO queue (SECMEM 4, item 40c): today's summaries, the background backlog and the days it takes to clear.
    Reads only what is stored; a person's own summary is never held by it (item 41)."""
    return ok(ai_counts())


@router.post("/admin/ipos/refresh")
def ipos_refresh(_=Depends(admin.admin_profile)):
    """Read both markets' sources now, in the background (a minute or two), and the offer documents after them. No alerts go out."""
    if not job.busy.acquire(blocking=False):
        return ok({"started": False, "job": job.status})

    def run():
        try:
            now = _now()
            for m in ("IN", "US"):
                job.read(m, now, perf=True)
            job.read_open(now)
            job.read_docs(now, limit=6)
        except Exception as e:
            job.status["last_error"] = str(e)[:200]
            print("ipos refresh failed:", type(e).__name__, str(e)[:160])
        finally:
            job.busy.release()
    threading.Thread(target=run, daemon=True, name="ipos-refresh").start()
    return ok({"started": True, "job": job.status})
