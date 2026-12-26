"""Admin → Check every feature: each part of StratLab run once on the live server, on live data, with what came back
compared to what it should be. The companies audit covers the deep dive; this covers everything else: prices in
every market (and how fresh they are), a backtest per market, the scans, sector rotation, the option chain, filings,
company pages, news, the database and the holiday calendar. No AI is used."""
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .data import calendar
from .data.markets import BY_ID

TIMEOUT = 45          # seconds a single check may take before it counts as failed
# A scan reads 50 stocks' daily candles, and after the close the broker's cached candles are read again (kite_service,
# R8B-001), so the evening run reads all 50 cold: the broker allows ~3 calls a second (50 reads = 18 s on their own) and
# the global source's bucket is 90 a minute after a burst of 15 (35 more reads = 23 s). Sharing those limits with the
# run's other checks and the evening jobs, that is more than 45 s on a healthy server (every automatic run since 12 Oct).
TIMEOUTS = {"Scans": 150}
SCAN_BUDGET = 120     # a scan check stops reading here, inside its limit, and reports what it got



def candle_sane(b: dict) -> bool:
    """A daily candle whose low is under (or at) its open and close and whose high over (or at) them. A difference of float noise is
    not a fault (LIVE3-008: a EUR/USD candle printed "o 1.12 h 1.12 l 1.12 c 1.12" was failed two days running)."""
    eps = 1e-9 * max(abs(b["h"]), 1.0)
    return 0 < b["l"] <= min(b["o"], b["c"]) + eps and max(b["o"], b["c"]) <= b["h"] + eps


def _day(d) -> str:
    """A date as the site writes it, "12 Oct"; text that is not a date is left as it is (R13S-010)."""
    try:
        d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
    except ValueError:
        return str(d)
    return f"{d.day} {d:%b}"


def _level(x) -> str:
    """An index level in Indian grouping with two decimals: 22,520.45."""
    from .email_kit import num
    return num(x)


def _result(name: str, area: str, state: str, detail: str, seconds: float | None = None) -> dict:
    return {"name": name, "area": area, "state": state, "detail": detail, "seconds": seconds}


def last_session(market: str, today: date) -> date:
    """The most recent trading day before today: its daily candle must exist by now."""
    d = today - timedelta(days=1)
    for _ in range(10):
        if calendar.is_trading_day(market, d):
            return d
        d -= timedelta(days=1)
    return d


def market_today(market: str, now: datetime | None = None) -> date:
    """Today where the market trades (at `now`, else now): in India after midnight, New York's session may still be running."""
    tz = ZoneInfo((BY_ID.get(market) or {}).get("tz") or "UTC")
    return (now or datetime.now(tz)).astimezone(tz).date()


# How long after a market's close its day's candle is expected: a broker's feed has it within minutes, the global
# source's daily candles can take a few hours.
CANDLE_GRACE = {"IN": timedelta(minutes=45), "MCX": timedelta(minutes=45), "CDS": timedelta(minutes=45)}
CANDLE_GRACE_DEFAULT = timedelta(hours=3)
ZONES = {"Asia/Kolkata": "IST", "America/New_York": "ET", "Europe/London": "UK time", "Europe/Berlin": "CET", "Asia/Tokyo": "JST"}


def last_completed_session(market: str, now: datetime | None = None) -> date:
    """The latest trading day whose candle should exist by `now`: today once the market's close (and a grace for the
    feed) has passed, else the last session before today. A market that doesn't close (crypto, currencies) has no
    close to wait for, so for it this is the last session before today."""
    meta = BY_ID.get(market) or {}
    tz = ZoneInfo(meta.get("tz") or "UTC")
    local = (now or datetime.now(tz)).astimezone(tz)
    close = (meta.get("hours") or {}).get("close")
    if close and calendar.is_trading_day(market, local.date()):
        h, m = (int(x) for x in close.split(":"))
        if local >= local.replace(hour=h, minute=m, second=0, microsecond=0) + CANDLE_GRACE.get(market, CANDLE_GRACE_DEFAULT):
            return local.date()
    return last_session(market, local.date())


def check_market(registry, market: str, today: date | None = None, now: datetime | None = None) -> dict:
    """Daily prices for the market's first ready-made instrument: present, sane, and no older than the last session
    (by the market's own date unless `today` is given). A warning when the latest candle is the session before the
    last one to have closed: the market closed (CDS at 17:00 IST) and its candle isn't here yet (R9R-005)."""
    explicit = today is not None
    today = today or market_today(market, now)
    prov = registry.provider(market)
    if prov is None:
        return _result(f"Prices: {market}", "Prices", "fail", "Market not connected.")
    if not prov.ready():
        return _result(f"Prices: {market}", "Prices", "warn", "Offline right now (for India: the day's broker login isn't done).")
    inst = (prov.defaults() or [None])[0]
    if not inst:
        return _result(f"Prices: {market}", "Prices", "fail", "No default instrument to check.")
    bars = prov.history(inst, "1d", 30)
    if not bars:
        return _result(f"Prices: {market}", "Prices", "fail", f"No daily prices for {inst['symbol']}.")
    bad = [b for b in bars if not candle_sane(b)]
    last = datetime.fromisoformat(bars[-1]["t"]).date()
    expected = last_session(market, today)
    if bad:
        # which candles, and whether the only one is the session still trading (the source's live candle)
        live = len(bad) == 1 and bad[0] is bars[-1] and datetime.fromisoformat(bars[-1]["t"]).date() == today
        # each price with the decimals it needs (_px): four equal "1.12"s could not show which side was out (LIVE3-008)
        shown = ", ".join(f"{_day(b['t'])} (o {_px(b['o'])} h {_px(b['h'])} l {_px(b['l'])} c {_px(b['c'])})" for b in bad[-3:])
        return _result(f"Prices: {market}", "Prices", "fail",
                       f"{len(bad)} candles of {inst['symbol']} have high/low outside open/close: {shown}"
                       + (", today's candle while the session is still trading" if live else "") + "." + _why_stale(prov, inst))
    if last < expected:
        return _result(f"Prices: {market}", "Prices", "fail",
                       f"{inst['symbol']}: last daily candle {_day(last)}, but {_day(expected)} was a trading day." + _why_stale(prov, inst))
    done = expected if explicit else last_completed_session(market, now)
    if last < done:
        meta = BY_ID.get(market) or {}
        close = (meta.get("hours") or {}).get("close")
        at = f" at {close} {ZONES.get(meta.get('tz'), meta.get('tz') or 'UTC')}" if close else ""
        return _result(f"Prices: {market}", "Prices", "warn",
                       f"{inst['symbol']}: the latest daily candle is {_day(last)}, but the {_day(done)} session closed{at} and its candle should be "
                       f"here by now (last close {bars[-1]['c']:,.2f}).{_why_stale(prov, inst)}")
    # a session still running (or a market that never shuts) has a latest price, not a close; a currency pair needs its pips; and a futures
    # contract is called one (LIVE1C-021: "CMDTY close 4,058.10" at a price that moved, "FX close 1.11", "CDS USDINR close 96.21" against 95.19 spot)
    live = last > done and not explicit
    kind = FUTURES.get(market)
    price = f"close {_px(bars[-1]['c'])}"
    if live:
        # today's candle before the source's final copy is due: the session may still be trading, or have closed within the
        # grace (R11: "UK ... the session is still running" at 17:52 UTC, an hour after London's 16:30 close)
        ended = _closed_today(market, now)
        price = (f"close {_px(bars[-1]['c'])}, the session closed at {ended}" if ended else f"price so far, the session is still running, {_px(bars[-1]['c'])}")
    return _result(f"Prices: {market}", "Prices", "pass",
                   f"{inst['symbol']}{f' ({kind})' if kind else ''}: {len(bars)} daily candles, latest {_day(last)}, {price}.")


def _closed_today(market: str, now: datetime | None = None) -> str | None:
    """"16:30 UK time" when the market has a close and today's has passed (it trades today), else None: a market that never
    shuts (crypto, currencies) or one still trading."""
    meta = BY_ID.get(market) or {}
    close = (meta.get("hours") or {}).get("close")
    if not close:
        return None
    tz = ZoneInfo(meta.get("tz") or "UTC")
    local = (now or datetime.now(tz)).astimezone(tz)
    h, m = (int(x) for x in close.split(":"))
    if not calendar.is_trading_day(market, local.date()) or local < local.replace(hour=h, minute=m, second=0, microsecond=0):
        return None
    return f"{close} {ZONES.get(meta.get('tz'), meta.get('tz') or 'UTC')}"


# markets whose instruments are futures contracts, so their price is not the spot rate or the cash price
FUTURES = {"CDS": "currency futures contract, not the spot rate", "CMDTY": "futures contract", "MCX": "futures contract"}


def _px(v: float) -> str:
    """A price with the decimals it needs: four under 10 (a currency pair's pips: 1.1084, not 1.11), else two."""
    return f"{v:,.4f}" if abs(v) < 10 else f"{v:,.2f}"


def _why_stale(prov, inst) -> str:
    """For the global market data source: what the source itself says, to tell a late source from a StratLab bug.
    Its own last quote time, the latest candle in a fresh short download, and days it sent with blank prices."""
    y = getattr(prov, "yahoo", None)
    if y is None:
        return ""
    try:
        from datetime import datetime as dt, timezone as tz
        raw = y._raw_chart(inst["token"], "1d", 7)
        res = ((raw or {}).get("chart") or {}).get("result") or [{}]
        meta, ts = res[0].get("meta") or {}, res[0].get("timestamp") or []
        q = (((res[0].get("indicators") or {}).get("quote")) or [{}])[0]
        closes = q.get("close") or []
        days = [dt.fromtimestamp(t, tz.utc).date().isoformat() for t in ts]
        blank = [d for d, c in zip(days, closes) if c is None]
        quote_at = dt.fromtimestamp(meta["regularMarketTime"], tz.utc).strftime("%Y-%m-%d %H:%M UTC") if meta.get("regularMarketTime") else "?"
        return (f" The source's last quote is from {quote_at}; a fresh download's latest day is {days[-1] if days else 'none'}"
                + (f"; it sent {', '.join(blank)} with blank prices, which are left out" if blank else "") + ".")
    except Exception as e:
        return f" (Couldn't ask the source why: {str(e)[:80]}.)"


def check_backtest(registry, market: str) -> dict:
    from . import research
    from .models import Strategy
    from .universes import _Req
    prov = registry.provider(market)
    if prov is None or not prov.ready():
        return _result(f"Backtest: {market}", "Backtests", "warn", "Market offline, skipped.")
    inst = (prov.defaults() or [None])[0]
    s = Strategy(name="Check", tf="1d", entry=[{"l": {"t": "ema", "p": 10}, "op": "xa", "r": {"t": "ema", "p": 30}}],
                 exit=[{"l": {"t": "ema", "p": 10}, "op": "xb", "r": {"t": "ema", "p": 30}}])
    out = research.run(s, research.load(registry, s, _Req(inst["id"], 730)))
    st, v = out.get("stats") or {}, out.get("verdict") or {}
    costs = out.get("costs") or {}
    if not v.get("verdict"):
        return _result(f"Backtest: {market}", "Backtests", "fail", f"{inst['symbol']}: no verdict came back.")
    if st.get("n", 0) > 0 and not costs.get("items"):
        return _result(f"Backtest: {market}", "Backtests", "fail", f"{inst['symbol']}: {st['n']} trades but no costs charged.")
    return _result(f"Backtest: {market}", "Backtests", "pass",
                   f"{inst['symbol']}, 2 years: {st.get('n', 0)} trades, verdict \"{v['verdict']}\", costs charged.")


def check_scan(registry, market: str, set_id: str) -> dict:
    """One preset scan, read live. It stops short of the check's own limit (SCAN_BUDGET), so a slow run says how far it
    got and what held it up (stocks not read in time, the source busy, no data) instead of a bare timeout."""
    from . import scan, universes
    preset = next(p for p in universes.PRESETS[market] if p["id"] == set_id)
    name, total = f"Scan: {preset['name']}", len(preset["symbols"])
    prov = registry.provider(market)
    if prov is not None and not prov.ready():
        return _result(name, "Scans", "warn", "Offline right now (for India: the day's broker login isn't done).")
    t = time.monotonic()
    out = scan.run(registry, market, [{"symbol": s} for s in preset["symbols"]], budget=SCAN_BUDGET)
    secs = time.monotonic() - t
    rows, missing = out.get("rows") or [], out.get("missing") or []
    late, problems = out.get("late") or [], out.get("problems") or []
    share = len(rows) / max(1, total)
    state = "pass" if share >= 0.95 else "warn" if share >= 0.8 else "fail"
    if not rows:
        lead = (f"Empty: no stock scanned in {secs:.0f} s" if problems or late or missing else "Empty: the scan returned no rows")
    else:
        lead = f"{len(rows)} of {total} stocks scanned in {secs:.0f} s"
    parts = [lead]
    if late:
        parts.append(f"timed out on {len(late)} still being read after {SCAN_BUDGET:g} s ({', '.join(late[:6])})")
    busy = [p for p in problems if _busy(p)]
    if state == "warn" and busy and len(rows) + len(busy) >= total and all("our rate limit" in p for p in busy):
        # R210 (the owner's Admin, 23 Dec: "17 of 20 ... 3 refused" as a Check): our own speed limit for the source, reached because the other
        # checks were reading beside this one, clears within the minute: the scan itself works, and the line still says what was left out
        state = "pass"
    if busy:
        parts.append(f"{len(busy)} refused by the price source (rate limit or outage): {busy[0][:100]}")
    other = [p for p in problems if not _busy(p)]
    if other:
        parts.append(f"{len(other)} errors: {'; '.join(x[:60] for x in other[:3])}")
    if missing:
        parts.append(f"not found {', '.join(missing[:6])}")
    return _result(name, "Scans", state, "; ".join(parts) + ".")


def _busy(problem: str) -> bool:
    text = problem.lower()
    return any(w in text for w in ("rate limit", "busy", "isn't answering", "couldn't reach", "too many"))


def check_rotation(registry, market: str) -> dict:
    from . import rotation
    out = rotation.run(registry, market, "sectors", None, "weekly", 5)
    rows, skipped = out.get("rows") or [], out.get("skipped") or []
    total = len(rows) + len(skipped)
    state = "pass" if rows and len(rows) >= 0.8 * total else "warn" if rows else "fail"
    return _result(f"Sector rotation: {market}", "Rotation", state,
                   f"{len(rows)} of {total} sectors placed against {out.get('benchmark')}" + (f"; skipped {', '.join(skipped[:4])}" if skipped else "") + ".")


def check_options(options, today: date) -> dict:
    if not options.ready():
        return _result("Option chain: NIFTY", "Options", "warn", "Offline right now (the day's broker login isn't done).")
    c = options.chain("NFO", "NIFTY", "current", 10)
    rows, expiry = c.get("rows") or [], c.get("expiry")
    if not rows or not expiry:
        return _result("Option chain: NIFTY", "Options", "fail", "No strikes came back.")
    if expiry < today.isoformat():
        return _result("Option chain: NIFTY", "Options", "fail", f"Offered expiry {_day(expiry)}, which has passed.")
    if not calendar.is_trading_day("IN", date.fromisoformat(expiry)):
        return _result("Option chain: NIFTY", "Options", "fail", f"Expiry {_day(expiry)} falls on a closed day.")
    quoted = sum(1 for r in rows for side in ("ce", "pe") if (r.get(side) or {}).get("ltp"))
    two_sided = sum(1 for r in rows for side in ("ce", "pe") if (r.get(side) or {}).get("bid") and (r.get(side) or {}).get("ask"))
    state = "pass" if quoted >= len(rows) else "warn"
    return _result("Option chain: NIFTY", "Options", state,
                   f"Expiry {_day(expiry)}, spot {_level(c.get('spot'))}, {len(rows)} strikes; {quoted} prices, {two_sided} with bid and ask.")


# How old the newest item of a feed may be before a pass is a Check (DJ-033: "Insider trades … newest 13 Feb" passed
# eight months on): Reliance files with the exchange every few days and discloses insider trades every few weeks.
FRESH_DAYS = {"Exchange filings": 21, "Insider trades": 10}
# Insider trades are judged across the whole market, not one company: Reliance's own insiders may file nothing for most of a year (its
# newest was 13 Feb on 4 Nov, a Check every day though the feed was fine), while across the market disclosures come in every trading
# day, so ten days without one (a long holiday week at most) means the feed stopped.
INSIDER_WINDOW_DAYS = 14


def _newest(items: list, key: str) -> date | None:
    days = []
    for i in items:
        try:
            days.append(date.fromisoformat(str(i.get(key) or "")[:10]))
        except ValueError:
            continue
    return max(days) if days else None


def _fresh(name: str, count_text: str, newest: date | None, today: date | None = None, who: str = "Reliance") -> dict:
    """A feed's pass, or a Check when its newest item is older than FRESH_DAYS: old data isn't passed as OK."""
    today = today or date.today()
    when = _day(newest) if newest else "not dated"
    if newest and (today - newest).days > FRESH_DAYS[name]:
        return _result(name, "Filings", "warn", f"{count_text}; but the newest is {when}, {(today - newest).days} days old, which is "
                       f"unusual for {who}: the feed may be serving old data.")
    return _result(name, "Filings", "pass", f"{count_text}; newest {when}.")


def check_filings(feed) -> dict:
    items = feed.announcements("RELIANCE")
    if not items:
        return _result("Exchange filings", "Filings", "warn", "Reliance has no filings in the window, which is unusual.")
    return _fresh("Exchange filings", f"{len(items)} Reliance filings", _newest(items, "at"))


def check_insider_trades(feed) -> dict:
    """The exchange's insider-trading disclosures across the market (its list of filings, then each filing's document),
    which the deals table, the checklist, the screens and the deal alerts read. Companies file them every trading day,
    so a fortnight with none means the exchange's list stopped updating."""
    items = feed.insider_trades(None, INSIDER_WINDOW_DAYS)
    if not items:
        return _result("Insider trades", "Filings", "warn", f"No insider-trading disclosures anywhere in the market in the last {INSIDER_WINDOW_DAYS} days, "
                       "though companies file them every trading day: the exchange's insider-trading list has stopped updating.")
    stale = getattr(items, "stale_at", None)
    # the exchange didn't answer: its last list stands, with when it was read (R15: a failure in Needs your attention for a slow evening)
    note = f" (the exchange didn't answer just now: the list as read at {_when(stale)})" if stale else ""
    return _fresh("Insider trades", f"{len(items):,} insider trades across the market in the last {INSIDER_WINDOW_DAYS} days{note}",
                  _newest(items, "date"), who="the whole market")


SURV_FRESH_DAYS = 4


def check_surveillance(feed, timeout: float | None = None) -> dict:
    """The exchange's surveillance lists (ASM, GSM, ESM, the F&O ban file and the price-band file), which the badges,
    the screens' filter and the surveillance alerts read. These addresses can't be tried from a test machine, so this
    is where a changed address or shape shows first. The lists are read side by side, each with its own short time
    (surveillance.PART_TIMEOUT): one that is slow is "stale, from <when its kept copy was read>", not a failure, and the
    others stand (R15: "Took longer than 45 seconds: no answer yet, timed out" while one file hung). Any that fails is named."""
    from . import surveillance as S
    kept = S.load()
    read = S.read_parts(feed, timeout=timeout)
    count = {"asm": lambda r: len(r.get("lt") or {}) + len(r.get("st") or {}), "gsm": len, "esm": len,
             "fo_ban": lambda r: len(r.get("symbols") or []), "bands": lambda r: len(r.get("series") or {})}
    names = {"asm": "ASM", "gsm": "GSM", "esm": "ESM", "fo_ban": "F&O ban", "bands": "price bands"}
    got, bad, refused, stale = [], [], [], []
    now = datetime.now().astimezone()

    def fresh(part) -> str | None:
        """R210: when the kept copy was read, while it is recent enough to stand (SURV_FRESH_DAYS: a long weekend)."""
        at = (kept.get(part) or {}).get("checked")
        try:
            t = datetime.fromisoformat(str(at))
        except ValueError:
            return None
        return at if now - (t if t.tzinfo else t.astimezone()) < timedelta(days=SURV_FRESH_DAYS) else None
    for part in S.PARTS:
        name, res = names[part], read.get(part)
        if not isinstance(res, Exception):
            got.append(f"{name} {count[part](res[1])}")
        elif isinstance(res, S.Slow) and (kept.get(part) or {}).get("checked"):
            stale.append(f"{name}: slow to answer, stale, from {_when(kept[part]['checked'])}")
        elif getattr(res, "busy", False) and fresh(part):
            # turned away or no answer just now, with a copy read in the last days still shown: the job reads it again on its own times
            stale.append(f"{name}: not answered just now, showing the list read {_when(fresh(part))}")
        elif getattr(res, "refused", False):
            # turned away by the exchange (401/403 at every address): the source's fault, said so, not a failure of ours (LIVE4-023)
            refused.append(f"{name}: source refused")
        else:
            bad.append(f"{name}: {str(res)[:100]}")
    if not got and not stale:
        return _result("Surveillance lists", "Filings", "fail", "No list answered. " + " · ".join(bad + refused))
    detail = ("Read: " + ", ".join(got) + "." if got else "No list answered just now.") + (" " + "; ".join(stale) + "." if stale else "") + \
        (" Failed: " + " · ".join(bad) if bad else "") + \
        (" The exchange's side: " + " · ".join(refused) + " (it keeps the last copy read)." if refused else "")
    return _result("Surveillance lists", "Filings", "warn" if bad or refused or not got else "pass", detail)


def _when(iso: str) -> str:
    """"6 Nov 19:45" from a stored ISO time (India's), or the text as it is."""
    try:
        t = datetime.fromisoformat(str(iso))
    except ValueError:
        return str(iso)
    return f"{t.day} {t.strftime('%b %H:%M')}"


BSE_REFUSING = ("BSE is turning this server's requests away: {why}. Only companies listed on BSE alone are affected: "
                "companies on both exchanges read their filings from NSE, and the BSE-only ones show their documents as "
                "not checked yet and are tried again in small batches every hour until BSE answers.")


def check_bse_filings(bse) -> dict:
    """BSE's feed, which serves the companies listed only on BSE; Reliance (500325) files on both exchanges. BSE
    refusing this server is a warning, not a failure: every company on NSE too reads NSE's filings, and the BSE-only
    ones wait and are retried."""
    from .intel.net import SourceError
    try:
        items = bse.announcements("500325")
    except SourceError as e:
        if not e.busy:
            raise
        why = str(e).split(" Try again")[0].rstrip(".")
        return _result("BSE filings", "Filings", "warn", BSE_REFUSING.format(why=why[:1].lower() + why[1:]))
    if not items:
        return _result("BSE filings", "Filings", "warn", "Reliance has no BSE filings in the window, which is unusual.")
    pdfs = sum(1 for i in items if i.get("url"))
    return _result("BSE filings", "Filings", "pass" if pdfs else "warn",
                   f"{len(items)} Reliance filings on BSE, {pdfs} with a document; newest {_day(items[0]['at'])}.")


def check_company(hub, region: str, symbol: str) -> dict:
    c = hub.company(region, symbol)
    down = [s["source"] for s in c.get("sources", []) if not s.get("ok")]
    price = (c.get("quote") or {}).get("price")
    state = "pass" if price and not down else "warn" if price else "fail"
    return _result(f"Company page: {symbol}", "Research", state,
                   f"Price {price}" + (f"; sources not answering: {', '.join(down)}" if down else "; every source answered") + ".")


# five large companies of different kinds (two of them a bank and an IT company, whose tables differ), read once a day: what a company
# page can't do without. One company lacking a line is that company's; the same line gone from most of them is the source's page changed
KEY_COMPANIES = ("RELIANCE", "TCS", "HDFCBANK", "ITC", "SUNPHARMA")
KEY_RATIOS = ("Market Cap", "Stock P/E", "Book Value")
KEY_TABLES = (("pl", "yearly results", ("Sales", "Revenue"), ("Net Profit",), ("EPS",)), ("quarters", "quarterly results", ("Sales", "Revenue"), ("Net Profit",)),
              ("balance", "balance sheet", ("Total Liabilities", "Total Assets")), ("cashflow", "cash flow", ("Cash from Operating",)),
              ("shareholding", "shareholding", ("Promoters", "Public", "FIIs", "DIIs")))


def missing_figures(p: dict) -> list[str]:
    """What a company's read lacks of the figures every page rests on, in words."""
    out = [k for k in KEY_RATIOS if not (p.get("ratios") or {}).get(k)]
    for key, words, *lines in KEY_TABLES:
        t = p.get(key) or {}
        rows = t.get("rows") or {}
        if not t.get("cols") or not rows:
            out.append(words)
            continue
        for names in lines:
            row = next((v for k, v in rows.items() if str(k).lower().startswith(tuple(n.lower() for n in names))), None)
            if not row or not any(v not in (None, "") for v in row):
                out.append(f"{words}: {names[0]}")
    return out


def check_key_figures(source, symbols: tuple = KEY_COMPANIES) -> dict:
    """The key figures of five Indian companies are still there (Release 242: their one source has no contract, and a changed page could
    drop fields without a word). Fails when most of those read lack the same figure, or none could be read."""
    name = "Company figures, India"
    lacks: dict[str, list[str]] = {}
    down = []
    for sym in symbols:
        try:
            for what in missing_figures(source.company(sym) or {}):
                lacks.setdefault(what, []).append(sym)
        except Exception as e:
            down.append(f"{sym}: {str(e)[:80] or e.__class__.__name__}")
    read = len(symbols) - len(down)
    if not read:
        return _result(name, "Research", "fail", f"None of {len(symbols)} companies' figures could be read. {down[0]}.")
    changed = [w for w, s in lacks.items() if read >= 3 and len(s) * 2 > read]          # one or two companies read say nothing of the page
    if changed:
        return _result(name, "Research", "fail", f"Missing for most of the {read} companies read, so the source's page looks changed: {', '.join(changed)}.")
    notes = [f"{', '.join(s)} without {w}" for w, s in lacks.items()] + ([f"not answering for {len(down)} of {len(symbols)}"] if down else [])
    return _result(name, "Research", "warn" if notes else "pass", f"Key figures read for {read} of {len(symbols)} companies" + (f": {'; '.join(notes[:4])}" if notes else "") + ".")


def check_self_fixer(on: bool, stopped: str | None, last_ok: float | None, now: float | None = None) -> dict:
    """The self-fixer can't report its own end, so the daily check does: its loop alive, and a sweep that worked in the last two hours."""
    name, now = "Self-fixer", time.time() if now is None else now
    if not on:
        return _result(name, "Server", "pass", "Switched off on this server.")
    if stopped:
        return _result(name, "Server", "fail", f"{stopped} Restart the server in Railway: every job starts again with it.")
    if last_ok and now - last_ok > 2 * 3600:
        return _result(name, "Server", "fail", f"No sweep has worked for {int((now - last_ok) // 3600)} hours, so nothing that fails is tried again.")
    return _result(name, "Server", "pass", "Running." if last_ok else "Starting: its first sweep comes a few minutes after the server.")


def check_news(hub) -> dict:
    items = hub.headlines("IN")
    return _result("News", "Research", "pass" if items else "warn", f"{len(items)} market headlines.")


def check_database(db) -> dict:
    key = "check:roundtrip"
    stamp = datetime.now(timezone.utc).isoformat()
    db.set_setting(key, stamp)
    back = db.get_setting(key)
    return _result("Database", "Server", "pass" if back == stamp else "fail",
                   "Saved and read back a value." if back == stamp else "A saved value didn't read back the same.")


def check_calendar(today: date) -> dict:
    """Every market with exchange holidays: a warning if any has fewer than 60 days of them known ahead."""
    rows = [r for r in calendar.all_coverage(today) if r["state"] != "none"]
    short = [r for r in rows if r["state"] != "ok"]
    india = next((r for r in rows if r["market"] == "IN"), None)
    if short:
        detail = "Fewer than 60 days of holidays known: " + ", ".join(
            f"{r['name']} ({r['days_left']} day{'' if r['days_left'] == 1 else 's'})" if r["days_left"] is not None else f"{r['name']} (none loaded)" for r in short) + "."
    elif any(r.get("hint") == calendar.AWAITED for r in rows):
        # this year known to its end and next year's lists not out yet: expected, a pass that says so (owner, 4 Nov)
        waiting = [r for r in rows if r.get("hint") == calendar.AWAITED]
        detail = (f"Holidays known to {waiting[0]['known_until']} for {', '.join(r['name'] for r in waiting)} ({waiting[0]['days_left']} days) "
                  f"and at least 60 days ahead elsewhere. {calendar.AWAITED}")
    else:
        detail = (f"Holidays known at least 60 days ahead in all {len(rows)} markets"
                  + (f"; India's until {india['known_until']} ({india['days_left']} day{'' if india['days_left'] == 1 else 's'})." if india and india["known_until"] else "."))
    return _result("Holiday calendar", "Server", "warn" if short else "pass", detail)


def check_rules(today: date, watch: dict | None = None) -> dict:
    """Rates and rules last reviewed: a warning when an area of rules.py is more than 90 days old, a known change day
    (1 April, the quarterly small-savings rates, the SEC's fiscal year) has passed since its review, or the daily
    rules watch found a change nobody has marked seen."""
    from . import rules
    return rules.check(today, watch=watch)


def check_fund_costs(ter) -> dict:
    """Fund costs (TER): the last good read of the TER disclosure had enough schemes and is recent (money_mf_ter.check
    says how much and how recent); a failure when nothing has ever been read, with the last error."""
    return ter.check()


def run_all(checks: list[tuple[str, callable]]) -> dict:
    """Run every check in parallel, each with a time limit; a check that raises or runs out of time is a failure,
    never the end of the run. The limit counts from when the check starts, not while it waits for a free worker behind
    slower checks, and a result keeps the name it was run under (a retry finds it by that name)."""
    out = []
    with ThreadPoolExecutor(max_workers=6, thread_name_prefix="check") as pool:
        futures = []
        for name, area, fn in checks:
            box: dict = {"made": time.monotonic()}
            futures.append((name, area, box, pool.submit(_timed, fn, box)))
        for name, area, box, f in futures:
            limit = TIMEOUTS.get(area, TIMEOUT)
            try:
                res, secs = _wait(f, box, limit)
                res["name"], res["seconds"] = name, secs
                out.append(res)
            except FutureTimeout:
                out.append(_result(name, area, "fail", f"Took longer than {limit:g} seconds: no answer yet, timed out "
                                   f"(it waited {box.get('queued', 0):.0f} s for a free worker first)."))
            except Exception as e:
                msg = getattr(e, "detail", None)
                msg = msg.get("message") if isinstance(msg, dict) else (str(e) or e.__class__.__name__)
                out.append(_result(name, area, "fail", f"Error ({e.__class__.__name__}): {str(msg)[:220]}"))
    counts = {k: sum(1 for r in out if r["state"] == k) for k in ("pass", "warn", "fail")}
    return {"at": datetime.now(timezone.utc).isoformat(), "counts": counts, "checks": out}


def _wait(f, box: dict, limit: float):
    """The check's answer, or FutureTimeout once it has run `limit` seconds since it started."""
    while True:
        started = box.get("start")
        left = limit if started is None else limit - (time.monotonic() - started)
        if left <= 0:
            raise FutureTimeout()
        try:
            return f.result(timeout=min(left, 0.5) if started is None else left)
        except FutureTimeout:
            if box.get("start") is not None and time.monotonic() - box["start"] >= limit:
                raise


def _timed(fn, box: dict | None = None):
    t = time.monotonic()
    if box is not None:
        box["queued"], box["start"] = t - box.get("made", t), t
    res = fn()
    return res, round(time.monotonic() - t, 1)
