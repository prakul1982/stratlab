"""The facts each newsletter reports, built from what the research pages already compute: index moves, sector
rotation, the Stage 2 and ST S2 scans, exchange filings, deals and insider trades, and headlines.

Facts only, never a view. Every source is optional: one that fails or is offline just drops its section. Data a
stock needs is fetched once per day and shared, so a hundred readers holding the same stock cost one lookup."""
import json
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .. import daily_report, db, deals, holdings, official_close, rotation, scan, universes
from ..data.calendar import had_session, is_trading_day
from ..intel.company import INDICES
from ..intel.net import TTLCache

REGIONS = ("IN", "US")
MAX_STOCKS = 25
HEADLINES = 6
MOVE = {False: 3.0, True: 5.0}       # a price move this big (%, daily or weekly) counts as news on its own
CLOSE = {"IN": ("Asia/Kolkata", time(15, 30)), "US": ("America/New_York", time(16, 0))}
# the US day's prints are final this long after the bell, the public pages' settle step (stock_pages.SETTLE, R13-003)
SETTLE_MIN = {"US": 45}
_cache = TTLCache(max_items=5000)


def _main():
    """The running app's data sources (imported late: main imports this package)."""
    from .. import main
    return main


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def closed(region: str, day: date, now: datetime | None = None) -> bool:
    """Whether `day`'s session is over in that market. Part of every cache key, so facts gathered during the day (an
    admin preview) are never reused for the issue after the close."""
    tz, at = CLOSE[region]
    local = (now or datetime.now(ZoneInfo(tz))).astimezone(ZoneInfo(tz))
    if SETTLE_MIN.get(region):
        # the closing prints settle after the bell: a US day is over for the brief once they have (R13-003)
        at = (datetime.combine(day, at) + timedelta(minutes=SETTLE_MIN[region])).time()
    if region == "IN":
        # India's day is over once its closing auction has matched and derivatives have stopped trading (15:40 since
        # 3 Aug 2026): facts read between 15:30 and then held the stocks' pre-auction prices (R8B-001)
        from ..data import sessions as S
        at = max(at, S.fo_close(day), S.close_known("cas", day))
    return local.date() > day or (local.date() == day and local.time() >= at)


def previous_trading_day(region: str, day: date) -> date:
    """The session before `day`, a special one on a weekend or holiday included (LIVE6-011: 9 Nov's brief measured from
    6 Nov, past the 8 Nov Muhurat session)."""
    d = day - timedelta(days=1)
    for _ in range(10):
        if had_session(region, d):
            return d
        d -= timedelta(days=1)
    return d


def reference_day(region: str, day: date, weekly: bool) -> date:
    """What a change is measured from: the previous trading day, or a week back for the weekly issue."""
    return day - timedelta(days=7) if weekly else previous_trading_day(region, day)


def _pct(now: float | None, then: float | None) -> float | None:
    return round((now / then - 1) * 100, 2) if now and then else None


# ---------- the Market Brief ----------
YEAR_BACK = 380               # e85: days of daily candles read before a brief's day, for its 52-week high (a year and a margin)
def index_close(sym: str, day: date, since: str | None = None, prev: str | None = None) -> dict | None:
    """An index's close on `day` and its change from the session before (or from the last close on or before `since`,
    for the week), read from the daily candles: the same numbers whenever the issue is built or rebuilt. `prev`: the
    exchange's own session before `day`; when the candles lack it the day's change is left out (None), never measured
    from an older close (R90-001: the 22 Oct India brief said NIFTY −0.88%, from 19 Oct's close, the feed not yet
    carrying 21 Oct's; it was −0.54%)."""
    upto = _index_candles(sym, day)
    if not upto or (not since and upto[-1]["t"][:10] != day.isoformat()):
        return None                                    # no candle for that day (yet); the week ends at its last close
    before = [c for c in upto if c["t"][:10] <= since] if since else upto[:-1]
    if not since and prev and before and before[-1]["t"][:10] != prev:
        before = []                                    # the session before is missing from the candles
    out = {"price": round(upto[-1]["c"], 2), "change_pct": _pct(upto[-1]["c"], before[-1]["c"]) if before else None}
    # e85 (LIVE21A-015: the 18 Nov US post "S&P 500 7,323.63 ... 6.9% below" its 52-week high of 7,844.52, 6.6%: the gap was the live
    # quote's, read at 10:52 ET on 19 Nov at 7,303.98, and stayed when the level was set to the close): the gap from the day's own close
    # to the highest high of the year of candles up to that day, when the candles hold that year
    span = _year_of(upto, day)
    if span:
        hi = max(float(c.get("h") or c["c"]) for c in span)
        if hi > 0:
            out["high52"] = round(hi, 2)
            out["from_high_pct"] = round(min(0.0, (upto[-1]["c"] / hi - 1) * 100), 1)
    return out


def _index_candles(sym: str, day: date) -> list[dict]:
    """An index's daily candles up to `day`, a year and more of them."""
    # far enough back to hold that day and the session before it; e85 (LIVE21A-015): and the year before it, for its 52-week high
    back = max(21, (date.today() - day).days + 14, (date.today() - day).days + YEAR_BACK)
    # LIVE15A-001: never a level an edge copy kept from mid-session as the day's close (closing_chart: None when no real close came)
    candles = (_safe(lambda: _main().research_hub.yahoo.closing_chart(sym, back), {}) or {}).get("candles") or []
    candles = with_special_sessions(sym, candles, day)
    candles = _official_last(sym, candles, day)
    return [c for c in candles if c["t"][:10] <= day.isoformat()]


def _year_of(upto: list[dict], day: date) -> list[dict]:
    """The candles of the year to `day`, or none when they don't reach back a year."""
    year = (day - timedelta(days=365)).isoformat()
    return [c for c in upto if c["t"][:10] > year] if upto and upto[0]["t"][:10] <= (day - timedelta(days=358)).isoformat() else []


def index_year(sym: str, day: date) -> list[float] | None:
    """[lowest, highest] level of an index over the year to `day`, for the brief's picture of where its close stands; None without a year of candles."""
    span = _year_of(_index_candles(sym, day), day)
    if not span:
        return None
    lo, hi = min(float(c.get("l") or c["c"]) for c in span), max(float(c.get("h") or c["c"]) for c in span)
    return [round(lo, 2), round(hi, 2)] if 0 < lo < hi else None


def _official_last(sym: str, candles: list[dict], day: date) -> list[dict]:
    """Release 225: an Indian index's candle of `day` ending on the index's official close, the one Mood, My space and the charts show (the
    24 Dec brief gave SENSEX's as 82,141.19, the other source's; it closed at 82,179.20), when that day is the last session. As given else."""
    from ..intel.company import KITE_INDEX
    if sym not in KITE_INDEX or not candles or candles[-1]["t"][:10] != day.isoformat():
        return candles
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if now.date() == day and (now.hour, now.minute) < (15, 45):
        return candles                                 # the day isn't over: its candle isn't a close yet
    return _safe(lambda: _main().research_hub._with_today("IN", sym, candles, level=True), None) or candles


def with_special_sessions(sym: str, candles: list[dict], day: date) -> list[dict]:
    """An Indian index's daily candles with the special sessions (Diwali's Muhurat trading on a weekend) the other source
    leaves out, taken from the broker's candles of the same index (LIVE6-011: no 8 Nov candle, so 9 Nov's change was
    measured from 6 Nov). The candles as given when none is missing or the broker's can't be read."""
    from ..data.calendar import special_days
    from ..intel.company import KITE_INDEX
    if sym not in KITE_INDEX:
        return candles
    have = {str(c["t"])[:10] for c in candles}
    first = min(have) if have else day.isoformat()
    want = {d for d in _safe(lambda: special_days("IN"), set()) or set() if first <= d <= day.isoformat() and d not in have}
    if not want:
        return candles
    got = _safe(lambda: _main().research_hub.chart("IN", sym, "1y", "1d"), {}) or {}
    if got.get("source") != "Kite":
        return candles
    extra = [c for c in got.get("candles") or [] if str(c["t"])[:10] in want]
    return sorted([*candles, *extra], key=lambda c: str(c["t"])[:10]) if extra else candles


def index_moves(region: str, day: date, weekly: bool) -> list[dict]:
    """The main indices: level and change on the day (from the session before), or over the week."""
    since = reference_day(region, day, True).isoformat() if weekly else None
    prev = None if weekly else reference_day(region, day, False).isoformat()
    live = {} if weekly else {r["name"]: r for r in _safe(lambda: _main().research_hub.indices(region), []) or []}
    out = []
    for name, sym in INDICES.get(region, []):
        got, now = index_close(sym, day, since, prev), live.get(name)
        # (LIVE15A-001: a level from before the session's close, `pre_close`, is never the day's close)
        today = bool(now and not weekly and now.get("day") == day.isoformat() and not now.get("stale") and not now.get("pre_close"))
        # the day's candle isn't out yet: the live quote, same measure, only if it is today's own (not a previous session's)
        if got is None and today:
            got = {"price": round(now["price"], 2), "change_pct": None if now.get("change_pct") is None else round(now["change_pct"], 2)}
        # the candle is out but the session before it isn't: the day's own quote has the exchange's change (R90-001)
        elif got is not None and got.get("change_pct") is None and today and now.get("change_pct") is not None:
            got = {**got, "change_pct": round(now["change_pct"], 2)}
        if got is None:
            continue
        # e85 (LIVE21A-015): the gap from the issue's own close, never the live quote's level (read later, at another price)
        if got.get("from_high_pct") is None and now and isinstance(now.get("high52"), (int, float)) and now["high52"] > 0:
            got["from_high_pct"] = round(min(0.0, (got["price"] / now["high52"] - 1) * 100), 1)
        elif got.get("from_high_pct") is None and today and now.get("from_high_pct") is not None:
            got["from_high_pct"] = round(now["from_high_pct"], 1)
        got.pop("high52", None)
        out.append({"name": name, **got})
    return out


def rotation_shifts(region: str, weekly: bool, day: date | None = None) -> list[dict]:
    """Sectors that moved to another quadrant of the rotation page's chart (its weekly candles) since the session
    before (a daily brief) or the week before (a weekly one), as of the brief's day."""
    return [{"sector": r["sector"], "from": r["from"], "to": r["to"]}
            for r in rotation.shifts(_main().markets, region, day.isoformat() if day else None, weekly)]


def stage2_names(region: str, weekly: bool) -> dict:
    """Stocks in the region's broad group that newly match the whole ST S2 rule (Stage 2 and the Supertrend up), and ones
    that newly entered Stage 2 without it, kept apart (R13-003: UNH, Stage 2 with its Supertrend down, was listed with the
    two that matched the rule under a lead that said two). Read from candles taken after the close settled."""
    group = universes.PRESETS[region][0]
    res = scan.run(_main().markets, region, [{"symbol": s} for s in group["symbols"]])
    window = 5 if weekly else 1

    def row(r):
        out = {"symbol": r["symbol"], "name": r.get("name"), "price": round(r["price"], 2),
               # for the brief's table (O5): the stage and the Supertrend as the scan read them, and the day the rule newly matched
               "stage": r.get("stage"), "stage_days": r.get("stage_days"), "st_up": bool(r.get("st_up")), "st_since": r.get("st_since"),
               "matched_on": max([d for d in (r.get("st_since"), r.get("stage_since")) if d], default=None) if r.get("st_up") else r.get("stage_since")}
        # the scan's change is the last session's alone: a weekly brief carried it and its summary called a one-day fall
        # the week's (DI-024: "Tech Mahindra dropped 2.14%" in a week it was flat), so only a daily brief has it
        if not weekly:
            out["change_pct"] = None if r.get("chg") is None else round(r["chg"], 2)
        return out
    # the scan's own reading of each stock (analyse): in Stage 2 with the Supertrend up is the whole rule, whichever of the two
    # came later; new = either began within the window. Stage 2 alone is Stage 2 with the Supertrend not up (R30-001: GOOGL,
    # in Stage 2 for a day with its Supertrend up for 19 days, was listed as "its Supertrend isn't up")
    rule = [r for r in res["rows"] if r["stage"] == 2 and r.get("st_up") and min(r["st_days"], r.get("stage_days") or 99) <= window]
    st_s2 = [row(r) for r in rule]
    stage2 = [row(r) for r in res["rows"] if r["stage"] == 2 and not r.get("st_up") and (r.get("stage_days") or 99) <= window]
    return {"group": group["name"], "st_s2": st_s2[:12], "stage2": stage2[:12]}


# a Market Brief's headline is about that region's market, an index or its economy (R6O-004: a US brief carried "Former
# German spy chief arrested", "Gen Alpha kids are earning money" and Hollywood's financing)
MARKET_WORDS = {
    "IN": re.compile(r"\b(sensex|nifty|bse|nse|dalal street|stock markets?|stocks?|shares?|equit\w*|markets?|investors?|"
                     r"rupee|rbi|repo|inflation|cpi|gdp|economy|economic|fii|fiis|dii|diis|fpi|fpis|ipo|ipos|sebi|"
                     r"smallcap|midcap|small-cap|mid-cap|crude|bond yields?|m-cap|market cap|lakh crore|trade deficit)\b", re.I),
    "US": re.compile(r"\b(s&p(?!\s+global)|s&amp;p(?!\s+global)|dow|nasdaq|wall street|stock markets?|stocks?|shares?|equit\w*|markets?|investors?|"
                     r"fed(?!\s+up)|federal reserve|powell|treasur\w*|yields?|inflation|cpi|pce|jobs report|payrolls|unemployment|gdp|"
                     r"economy|economic|earnings|ipo|ipos|dollar|oil prices?|crude|tariffs?|recession|rate cuts?|rate hikes?)\b", re.I),
}
# LIVE9A-008: a financial wire's own story is kept without naming the market, but it must still be about business: "Robert Pattinson cast as
# next James Bond", "Scores of Bahraini Shi'ite clerics get life in jail" and "Bulgaria rescues crew from capsized wheat ship" came from the
# wire's general feed under Mood's US headlines
BUSINESS_WORDS = re.compile(r"\b(compan(y|ies)|ceo|cfo|chairman|board|deal|deals|merger|mergers|acqui\w+|buyout|takeover|stake|revenue|profits?|"
                            r"losses?|sales|billion|million|bn|mln|banks?|banking|lenders?|funds?|bitcoin|crypto\w*|chips?|semiconductor\w*|"
                            r"prices?|rates?|percent|forecasts?|outlook|guidance|quarter\w*|results|bond (?:market|yields?|prices?|sales?)|debt|layoffs?|jobs|trade|exports?|"
                            r"imports?|retail\w*|inc|corp|plc|ltd|shareholders?|dividends?|buybacks?|valuation|startups?|venture|antitrust|"
                            r"regulators?|sec|ftc|opec|commodit\w*|gold|copper|oil|gas|energy|tariffs?|sanctions|automakers?|airlines?|"
                            r"spending|consumers?|housing|mortgages?|wages?|growth)\b|%|\$\d", re.I)
# a title the source cut off in the middle of a word ("... 7 key factors behind Rs 10 l")
_SHORT_OK = {"a", "an", "in", "on", "of", "to", "up", "by", "at", "is", "it", "as", "or", "and", "the", "for", "not", "off",
             "out", "yet", "now", "day", "pts", "bn", "cr", "mn", "us", "uk", "eu", "rbi", "fed", "ipo", "gdp", "cpi", "pm", "ai", "new"}


def tidy_title(t: str) -> str:
    """A headline as a whole: one cut off mid-word by its source ends at its last whole word, with an ellipsis."""
    t = " ".join(str(t or "").split())
    if len(t) >= 70 and not re.search(r"[.!?\"'’)\]…]$", t):
        last = t.rsplit(" ", 1)[-1]
        if (re.fullmatch(r"[a-z]{1,3}", last) and last not in _SHORT_OK) or re.fullmatch(r"[B-HJ-Z]", last):   # "... 7 triggers behind R"
            return t.rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"
        # an amount cut after its first digit ("Key factors behind Rs 3", R93-003): the currency and the digit go (a whole
        # amount at a headline's end has more: "dividend of Rs 10")
        words = t.split(" ")
        if len(words) > 2 and re.fullmatch(r"\d", last) and re.fullmatch(r"(?i)rs\.?|inr|₹|\$|usd", words[-2]):
            return " ".join(words[:-2]).rstrip(" ,;:-–") + "…"
    return t


def drop_publisher(title: str, source: str | None) -> str:
    """A title without its trailing " - Publisher" when the publisher is shown beside it ("... - Reuters (Reuters)")."""
    t, s = " ".join(str(title or "").split()), " ".join(str(source or "").split())
    return t[:-(len(s) + 3)].rstrip() if s and t.lower().endswith(" - " + s.lower()) and len(t) > len(s) + 3 else t


def title_key(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(t or "").lower()).strip()


# the same index move told by several sites ("Sensex crashes 900 points", "Sensex plunges over 900 points"), and a live
# blog's running title ("Sensex Today | Stock Market Live Updates: ..."): a brief carries each once (R73-008: four of five
# India headlines on 19 Oct were the one fall)
_MOVE = re.compile(r"\b(sensex|nifty|bank nifty|dow|s&p 500|nasdaq)\b[^|;:]*?\b(\d[\d,]*)\s*(?:points|pts|pt)\b", re.I)
_LIVE = re.compile(r"\b(?:live updates|live blog|stock market live|market live)\b", re.I)


# a stock-picking service's own pages: their headlines carry the service's stance even when the words don't show it ("Stocks
# try for back-to-back gains — plus, …" from CNBC's Investing Club), so a brief carries none of them (R76)
_STANCE_SOURCES = re.compile(r"^https?://(?:www\.)?cnbc\.com/investingclub/", re.I)


def stance_source(url) -> bool:
    from ..intel.news import publisher_url
    return bool(_STANCE_SOURCES.search(publisher_url(str(url or "")) or str(url or "")))


def story_keys(title: str) -> set[str]:
    """What makes a headline the same story as another already picked: the index move it reports, and being a live blog."""
    out = {f"move:{m.group(1).lower()}:{m.group(2).replace(',', '')}" for m in _MOVE.finditer(title or "")}
    if _LIVE.search(title or ""):
        out.add("live")
    return out


def _local_day(iso: str | None, region: str) -> str | None:
    try:
        at = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if at.tzinfo is None:
        return at.date().isoformat()
    return at.astimezone(ZoneInfo(CLOSE[region][0])).date().isoformat()


# a story about another region's market, which a brief for this one leaves out unless it names this market too (R13-003:
# "London stocks post weekly gains as gilt yields retreat; telecom stocks fall" in the US brief)
OTHER_MARKETS = {
    "US": re.compile(r"\b(london|ftse|gilts?|uk stocks|british stocks|europe(an)? (stocks|shares|markets?)|stoxx|dax|cac|euro ?zone|"
                     r"nikkei|topix|japan(ese)? (stocks|shares)|hang seng|china stocks|chinese stocks|shanghai|shenzhen|asian (stocks|shares|markets?)|"
                     r"sensex|nifty|dalal street|indian (stocks|shares|markets?)|asx|tsx|canad\w+ stocks|bovespa|"
                     # R81-010: "Gulf markets fall as fresh Houthi strikes…" led the US brief the day the NASDAQ fell 2.59%
                     r"gulf (stocks|shares|markets?|bourses?)|mideast (stocks|shares|markets?)|saudi (stocks|shares|bourse)|tadawul|"
                     # R93-005: "Moody's holds steady on France's credit rating…" as the US weekly's one headline
                     r"(?:france|germany|italy|spain|britain|the uk|japan|china|canada|mexico|brazil)(?:'s|’s)? (?:credit rating|sovereign rating|rating|budget|deficit|bonds?))\b", re.I),
    "IN": re.compile(r"\b(london stocks|ftse|gilts?|stoxx|dax|cac|nikkei|topix|hang seng|asx|tsx|bovespa|"
                     r"gulf (stocks|shares|markets?|bourses?)|mideast (stocks|shares|markets?)|saudi (stocks|shares|bourse)|tadawul)\b", re.I),
}
OWN_MARKET = {"US": re.compile(r"\b(s&p(?!\s+global)|s&amp;p(?!\s+global)|dow|nasdaq|wall street|u\.s\.|us stocks|american)\b", re.I),
              "IN": re.compile(r"\b(sensex|nifty|dalal street|india\w*|rupee)\b", re.I)}


def other_region(region: str, title: str) -> bool:
    """A headline about another region's market that doesn't name this one's."""
    rx, own = OTHER_MARKETS.get(region), OWN_MARKET.get(region)
    return bool(rx and rx.search(title or "") and not (own and own.search(title or "")))


# not a market story whatever market word it carries (R7O-005: "'I'm getting fed up': voters line up before dawn as
# early voting begins in Ohio")
OFF_TOPIC = re.compile(r"\b(voters?|early voting|ballots?|polling (station|booth)s?|campaign trail|spy chief|arrested|murder|"
                       r"jailed|in jail|sentenced|nba|nfl|flotilla|besieged|capsized|"
                       r"kids|teens?|hollywood|celebrit\w*|weddings?|recipes?|horoscope|cricket|football|"
                       r"cramer|things to watch|what to watch|endowments?|"
                       # R47-007: human-interest and political jabs ("'Everyone laughed' when he started a pumpkin farm", "Trump
                       # mocks popularity of the name …")
                       r"everyone laughed|side hustle|pumpkins?|farm(ers?)? brings? in|mocks?|mocked|mocking|"
                       # R81-006: a conflict and a religion-and-politics story under the US Market headlines
                       r"settlers?|olives?|evangelicals?|churchgoers|worshippers)\b", re.I)
_MON = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
_TITLE_DATE = re.compile(r"\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?"
                         r"|(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?)(?![\d,])", re.I)
# an index named with a move: "Sensex settles 685 pts higher", "Nifty 50 rises 220 pts", "Dow falls 300 points"
_IDX_WORDS = {"IN": [("NIFTY BANK", r"bank\s*nifty|nifty\s*bank"), ("SENSEX", r"sensex"), ("NIFTY 50", r"nifty(?:\s*50)?(?!\s*bank)")],
              "US": [("S&P 500", r"s&p(?!\s+global)(?:\s*500)?"), ("NASDAQ", r"nasdaq"), ("DOW JONES", r"\bdow(?:\s+jones)?")]}
# (recovers, rebounds, dives, dips and the like count too: "Sensex dives 995 points" over a day it fell 350 and "Sensex recovers over 700 pts" were
# not weighed against the brief's close, LIVE1C-030)
_UP = r"(gains?|gained|rises?|rose|rising|soaring|jumps?|jumped|rall(?:y|ies|ied)|surges?|surged|climbs?|climbed|soars?|soared|recover(?:s|ed|ing)?|rebound(?:s|ed|ing)?|bounces?|bounced|spikes?|spiked|leaps?|leapt|settles?[^,;]{0,25}higher|ends?[^,;]{0,25}higher|up|higher|advances?|extends? gains)"
_DOWN = r"(falls?|fell|falling|drops?|dropped|tanks?|tanked|slumps?|slumped|crash(?:es|ed|ing)?|sinks?|sinking|sank|plunges?|plunged|slides?|slid|declines?|declined|tumbles?|tumbled|dives?|dived|dips?|dipped|retreats?|retreated|skids?|skidded|nosedives?|nosedived|cracks?|cracked|erodes?|eroded|reels?|reeled|down|lower|sheds?|slips?|slipped|settles?[^,;]{0,25}lower|ends?[^,;]{0,25}lower)"


def title_dates(title: str, year: int) -> list[str]:
    """The days a headline names in its own words ("Stock Market Highlights, Sept 28", "Oct 6:"), in `year`."""
    out = []
    for m in _TITLE_DATE.finditer(title or ""):
        d, mon = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        if mon.lower() == "may" and not mon.startswith("May"):
            continue                                  # "markets may 3x", not the month
        try:
            out.append(date(year, _MON[mon[:3].lower()], int(d)).isoformat())
        except (ValueError, KeyError):
            continue
    return out


def contradicts(title: str, region: str, indices: list[dict] | None) -> bool:
    """A headline whose index move disagrees with the brief's own close: the other way ("Sensex settles 685 pts higher"
    in a brief where it closed 0.59% lower), or by a number of points far from the day's. Such a headline is from
    another day or an earlier part of the session, not the day the brief reports."""
    if not indices:
        return False
    by = {i["name"].upper(): i for i in indices if i.get("name") and i.get("change_pct") is not None and i.get("price")}
    for name, rx in _IDX_WORDS.get(region, []):
        i = by.get(name)
        if not i:
            continue
        # an index level written in the headline ("Nifty above 24,700") against the close, a few percent either way for a day's range
        lvl = re.search(r"\b(?:" + rx + r")\b[^,;:|]{0,24}?\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{4,6}(?:\.\d+)?)\b(?!\s*(?:pts|points|pt|%|percent))", title, re.I)
        if lvl:
            try:
                level, close = float(lvl.group(1).replace(",", "")), float(i["price"])
            except ValueError:
                level, close = 0.0, 0.0
            if level >= 1000 and close > 0 and abs(level / close - 1) > LEVEL_OFF:
                return True
        m = re.search(r"\b(?:" + rx + r")\b[^,;:|]{0,40}?\b" + "(?:" + _UP + "|" + _DOWN + r")\b", title, re.I)
        if not m:
            continue
        said = m.group(0)
        up = bool(re.search(r"\b" + _UP + r"\b", said, re.I)) and not re.search(r"\b" + _DOWN + r"\b", said, re.I)
        down = bool(re.search(r"\b" + _DOWN + r"\b", said, re.I)) and not up
        ch = float(i["change_pct"])
        if (up and ch < -0.05) or (down and ch > 0.05):
            return True
        pts = re.search(r"\b(?:" + rx + r")\b[^,;:|]{0,40}?\b([\d,]{2,6})\s*(?:pts|points)\b", title, re.I)
        if pts:
            try:
                n = float(pts.group(1).replace(",", ""))
            except ValueError:
                continue
            p = float(i["price"])
            actual = abs(p - p / (1 + ch / 100))
            if abs(n - actual) > max(60.0, 0.35 * actual):
                return True
    # the market as a whole: "India's stock market is sinking" in a brief where every index rose (6 Oct 2026, +0.98%),
    # or where the main index rose clearly though another was flat (R35: "Stock markets trade lower…" over NIFTY 50 +0.65%,
    # NIFTY BANK +0.06%)
    m = re.search(r"\b(stock markets?|markets?|stocks|shares|equities|dalal street|wall street)\b[^,;:|]{0,30}?\b(?:" + _UP + "|" + _DOWN + r")\b",
                  title, re.I)
    if m and by:
        said = m.group(0)
        up = bool(re.search(r"\b" + _UP + r"\b", said, re.I)) and not re.search(r"\b" + _DOWN + r"\b", said, re.I)
        down = bool(re.search(r"\b" + _DOWN + r"\b", said, re.I)) and not up
        moves = [float(i["change_pct"]) for i in by.values()]
        if (up and all(c < -0.3 for c in moves)) or (down and all(c > 0.3 for c in moves)):
            return True
        # the main index decides only for a story about the whole market: "Stock markets trade lower", "Dalal Street
        # slips", "Indian shares fall", not "Bank stocks fall" or "Adani shares tumble" (one sector or company)
        before = title[:m.start(1)]
        whole = m.group(1).lower() not in ("stocks", "shares") or not before.strip() or bool(
            re.search(r"\b(?:indian|india's|us|u\.s\.|american|domestic|local|global|world|asian)\s*$", before, re.I))
        main = by.get(MAIN_INDEX.get(region, "")) if whole else None
        if main is not None and ((up and float(main["change_pct"]) < -0.3) or (down and float(main["change_pct"]) > 0.3)):
            return True
    return False


MAIN_INDEX = {"IN": "NIFTY 50", "US": "S&P 500"}
LEVEL_OFF = 0.07       # a level named in a headline more than this far from the brief's close is another day's (24,700 over a 22,699 close)
_OPEN_WORD = r"(?:mixed|flat|higher|lower|positive|negative|muted|weak|strong|firm|soft|cautious|subdued|tepid|quiet|steady|gap-?up|gap-?down)"
# a story about one moment before the close (the open, early trade, the morning): the brief reports the day's close
_EARLY = re.compile(r"\b(early (?:session|trade|trading|deals|hours)|opening (?:bell|trade|session|deals)|pre-?open(?:ing)?|"
                    r"mid-?session|morning (?:trade|session|deals)|intraday (?:trade|trading|deals|session)|(?:points?|pts) intraday|"
                    r"(?:set|poised|likely|seen|expected) (?:for|to) (?:a |an )?(?:" + _OPEN_WORD + r" )?(?:open|start)\b(?! to (?:the )?year)|(?:mixed|flat|higher|lower|positive|negative|muted|weak|strong|gap-?up|gap-?down) "
                    r"(?:open|opening|start)|opens? (?:higher|lower|flat|in the green|in the red))\b", re.I)


# a preview written before the open: what "may drive" the day, the morning's checklist (R77-004: NDTV Profit's "Stock
# Market Today: Gift Nifty, Jio IPO To Oil Prices; Five Key Factors That May Drive Sensex, Nifty 50 On October 21" in
# the 21 Oct evening brief, nine hours older than the close it reports)
_PREVIEW = re.compile(r"\b(?:factors? (?:that )?(?:may|could|will|to|likely to) (?:drive|move|guide|influence|steer|decide|dictate)|"
                      r"(?:stocks?|things?|what) to watch|what to expect|trade setup|market setup|ahead of (?:the )?(?:market )?(?:open|opening|bell)|"
                      r"before (?:the )?(?:market )?(?:opens?|bell)|gift nifty)\b", re.I)


def early_story(title: str) -> bool:
    """A headline about the open or early trade (R35: 'India Set for Mixed Open', 'markets trade lower during early
    session' in the evening's brief, hours older than the close it reports), or a preview written before the open."""
    return bool(_EARLY.search(title or "") or _PREVIEW.search(title or ""))


def headline_ok(region: str, title: str, frm: str | None = None, to: str | None = None, indices: list[dict] | None = None) -> bool:
    """A headline a Market Brief may carry: a story about the region's market (not a site's own title, a third party's
    trades worded as advice, or politics that only mentions the Fed), naming no day outside the brief's, and not
    contradicting the brief's own index moves (R6O-004, R7O-005)."""
    from ..intel.news import plain_headline
    if not title or not MARKET_WORDS[region].search(title) or OFF_TOPIC.search(title) or not plain_headline(title):
        return False
    if other_region(region, title):
        return False
    if frm and to:
        year = int(to[:4])
        if any(not (frm <= d <= to) for d in title_dates(title, year)):
            return False
    if indices and early_story(title):       # a daily brief reports the close (a weekly one passes no indices)
        return False
    return not contradicts(title, region, indices)


def publisher(source) -> str | None:
    """Who published a headline, for the plain-text part of an email; the aggregator a feed came through is not a
    publisher, so it is left out (R9P-009)."""
    s = " ".join(str(source or "").split())[:60]
    return None if not s or s.lower() in ("google news", "google", "yahoo", "yahoo finance", "finnhub", "rss") else s


def _story_url(url):
    """The story's own address where a news aggregator's redirect carries it (R30-006)."""
    from ..intel.news import publisher_url
    return publisher_url(url)


def pick_headlines(region: str, rows: list[dict], frm: str, to: str, seen: set[str] | None = None, n: int = HEADLINES,
                   indices: list[dict] | None = None) -> list[dict]:
    """The brief's headlines (R6O-004, R7O-005): stories about the region's market, an index or its economy, never
    advice-style or a site's title; dated within the brief's day (from `frm`, the week's start for a weekly one, to
    `to`) in the market's own time zone, so an undated one is left out; naming no other day and agreeing with the
    brief's index moves; each title once and not one an earlier brief already carried (`seen`); never cut mid-word."""
    out, keys = [], set(seen or ())
    dated = frm > "0000-00-00" or to < "9999-99-99"
    for h in rows or []:
        source = publisher(h.get("source"))
        title = tidy_title(drop_publisher(h.get("headline"), source))
        if not headline_ok(region, title, frm if dated else None, to if dated else None, indices):
            continue
        day = _local_day(h.get("at"), region)
        if dated and (not day or not (frm <= day <= to)):
            continue
        if stance_source(h.get("url")):
            continue
        k = title_key(title)
        story = story_keys(title)
        if k in keys or story & keys:
            continue
        keys.add(k)
        keys |= story
        out.append({"headline": title, "url": _story_url(h.get("url")), "at": h.get("at"), "source": source})
    return out[:n]


def earlier_titles(region: str, day: date) -> set[str]:
    """The headline titles the region's daily briefs of the last few days carried, so a story isn't repeated."""
    try:
        from .job import ids, load
    except ImportError:
        return set()
    out: set[str] = set()
    for iid in ids("market", region)[:10]:
        issue = load(iid) or {}
        # the week's brief too: a story it already carried is older than this day (R7O-005: the 1 Oct "Sensex drops 571
        # points" in the 3 Oct weekly and again in the 7 Oct daily)
        if not (day - timedelta(days=7 if issue.get("weekly") else 4)).isoformat() <= str(issue.get("day") or "") < day.isoformat():
            continue
        for s in issue.get("sections") or []:
            if s.get("title") == "Headlines":
                out |= {title_key(i.get("text")) for i in s.get("items") or []}
    return out


def week_window(region: str, day: date) -> tuple[str, str]:
    """The days a weekly brief covers: the first trading day after the reference close to the last one on or before `day`
    (Monday to Friday for a Saturday's issue), so a headline from the weekend either side isn't taken for the week's (R29B-016)."""
    start = reference_day(region, day, True) + timedelta(days=1)
    for _ in range(7):
        if had_session(region, start):
            break
        start += timedelta(days=1)
    return start.isoformat(), previous_trading_day(region, day + timedelta(days=1)).isoformat()


def closures_after(region: str, day: date) -> list[dict]:
    """The weekdays the market is shut between this brief's day and the next session, with the holiday's name when the
    calendar has one: the last brief before a holiday said nothing of it (R67-001, Mon 19 Oct before Tue 20 Oct)."""
    from ..data.calendar import holiday_name
    out, d = [], day + timedelta(days=1)
    for _ in range(10):
        if is_trading_day(region, d):
            return out + [{"next_open": d.isoformat()}] if out else []
        if d.weekday() < 5:
            out.append({"day": d.isoformat(), "name": _safe(lambda d=d: holiday_name(region, d))})
        d += timedelta(days=1)
    return []


def holidays_in_week(region: str, day: date) -> list[dict]:
    """The weekdays of a weekly brief's week the market was shut, with the holiday's name when the calendar has one: the
    week of 20 Oct's holiday said nothing of the missing session (DI-027)."""
    from ..data.calendar import holiday_name
    out, d = [], day - timedelta(days=6)
    while d <= day:
        if d.weekday() < 5 and not is_trading_day(region, d):
            out.append({"day": d.isoformat(), "name": _safe(lambda d=d: holiday_name(region, d))})
        d += timedelta(days=1)
    return out


def market_headlines(region: str, day: date | None = None, weekly: bool = False, indices: list[dict] | None = None) -> list[dict]:
    rows = [h for h in _main().research_hub.headlines(region) if h.get("headline")]
    if day is None:
        return pick_headlines(region, rows, "0000-00-00", "9999-99-99")
    frm, to = week_window(region, day) if weekly else (day.isoformat(), day.isoformat())
    return pick_headlines(region, rows, frm, to, set() if weekly else _safe(lambda: earlier_titles(region, day), set()) or set(),
                          indices=None if weekly else indices)


def pictures_due(region: str, facts: dict, now: datetime | None = None) -> bool:
    """True while the day's count of every stock is still to come for a brief due before it: the US daily run starts five minutes after the brief's slot
    and is in about ten later, and without it the brief has no picture of the market's companies (job.PICTURES_WAIT is how long it waits)."""
    from .. import breadth
    if facts.get("weekly") or (facts.get("pics") or {}).get("market") or region not in breadth.RUN_TAKES:
        return False
    tz, _ = breadth.RUN_AT[region]
    return (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo(tz)).date().isoformat() == facts["day"]


def market_facts(region: str, day: date, weekly: bool = False) -> dict:
    """Everything the Market Brief reports for one region on one day (or the week to that day). Built once and shared."""
    key = ("market", region, day.isoformat(), weekly, closed(region, day))
    from . import pictures
    hit = _cache.get(key)
    if hit is not None:
        if pictures_due(region, hit) and (pics := _safe(lambda: pictures.gather(region, day, weekly, hit))):      # only the pictures' own figures are read again
            hit["pics"] = pics
        return hit
    facts = {"kind": "market", "region": region, "day": day.isoformat(), "weekly": weekly,
             "since": reference_day(region, day, weekly).isoformat()}
    for name, fn in (("indices", lambda: index_moves(region, day, weekly)), ("rotation", lambda: rotation_shifts(region, weekly, day)),
                     ("scan", lambda: stage2_names(region, weekly)),
                     ("headlines", lambda: market_headlines(region, day, weekly, facts.get("indices")))):
        got = _safe(fn)
        if got and (name != "scan" or got["st_s2"] or got["stage2"]):
            facts[name] = got
    shut = _safe(lambda: closures_after(region, day), [])
    if shut:
        facts["closures"] = shut
    if weekly:
        gaps = _safe(lambda: holidays_in_week(region, day), [])
        if gaps:
            facts["holidays"] = gaps
    pics = _safe(lambda: pictures.gather(region, day, weekly, facts))
    if pics:
        facts["pics"] = pics
    # (LIVE15A-001: a day's facts without its index closes are not kept, so the next check reads the closes again)
    if any(k in facts for k in ("indices", "rotation", "scan", "headlines")) and (weekly or facts.get("indices")):
        _cache.set(key, facts, 6 * 3600)
    return facts


# ---------- My Stocks ----------
def _add(out: list, seen: set, region, symbol):
    region, symbol = str(region or "").upper(), str(symbol or "").strip().upper()
    if region in REGIONS and symbol and (region, symbol) not in seen and len(out) < MAX_STOCKS:
        seen.add((region, symbol))
        out.append((region, symbol))


def my_stocks(uid: str) -> list[tuple[str, str]]:
    """(region, symbol) for the user's watchlist and holdings only, up to 25 (R29B-012: notebook and paper instruments put RELIANCE
in an email for a watchlist of TCS and NVDA)."""
    out, seen = [], set()
    try:
        items = json.loads(db.get_setting(f"watchlist:{uid}") or "{}").get("items") or []
    except (ValueError, TypeError, AttributeError):
        items = []
    for i in items:
        if isinstance(i, dict):
            _add(out, seen, i.get("region"), i.get("symbol"))
    for sym in _safe(lambda: holdings.symbols(uid), []) or []:     # holdings count like watchlist names (Indian stocks)
        _add(out, seen, "IN", sym)
    return out


def official_bars(region: str, sym: str, bars: list[dict] | None, now: datetime | None = None) -> list[dict] | None:
    """An Indian stock's daily candles with the last close set to the exchange's official close of that day: the
    bhavcopy's when it is out, else the same-day quote once the closing auction has matched, which is what the company
    page and the India brief show after 15:40 (R11P-002). Whatever candle the broker's cache holds, the email says the
    page's figure. Other regions, and a day with no official close yet, are left as they are."""
    if region != "IN" or not bars:
        return bars
    try:
        return official_close.overlay_bars(list(bars), official_close.base_symbol(sym), True, now)
    except Exception as e:                     # the candles as they are rather than none
        print("official close for a newsletter:", sym, str(e)[:120])
        return bars


def _symbol_data(region: str, sym: str, day: date, now: datetime | None = None) -> dict:
    """One stock's daily candles, filings (India) and recent headlines: fetched once a day for every reader."""
    key = ("stock", region, sym, day.isoformat(), closed(region, day, now))
    hit = _cache.get(key)
    if hit is not None:
        return hit
    m = _main()

    def bars():
        ids, _ = universes.resolve(m.markets, region, [{"symbol": sym}])
        return official_bars(region, sym, scan._bars(m.markets, ids[0]), now) if ids else None
    data = {"bars": _safe(bars),
            "filings": _safe(lambda: m.filings_feed.announcements(sym, 30)) if region == "IN" else None,
            "news": _safe(lambda: m.research_hub.news.search(f"{sym} share price" if region == "IN" else f"{sym} stock", region, limit=6), [])}
    _cache.set(key, data, 12 * 3600)
    return data


def _plain_title(t: str) -> bool:
    """A stock's headline My Stocks may carry: the same advice-worded titles left out as on the company page (R8B-012)."""
    from ..intel.news import plain_headline
    return plain_headline(t)


def page_shows_stage(region: str, sym: str) -> bool:
    """False when the stock's stored page is built with no Stage row; a page not stored yet is built with one when it can."""
    try:
        facts = _main().stock_page_store.peek(region, sym)
    except Exception:
        return True
    return not facts or bool(facts.get("stage"))


def stock_row(region: str, sym: str, day: date, weekly: bool, since: str) -> dict | None:
    """What changed for one stock since `since` (an ISO date): price, stage, a fresh ST S2 signal, red or amber
    filings and a couple of headlines. None when there's no price data."""
    data = _symbol_data(region, sym, day)
    bars = data["bars"]
    if not bars:
        return None
    # measured from the session before the stock's own last bar (a week before it, for the weekly issue): a US stock's
    # last bar is the previous US session when the India-dated issue goes out, which the day's reference would equal
    last = str(bars[-1]["t"])[:10]
    stale = last < previous_trading_day(region, day).isoformat()       # no new session since: nothing to measure
    ref = (date.fromisoformat(last) - timedelta(days=7) if weekly else previous_trading_day(region, date.fromisoformat(last))).isoformat()
    if region == "IN" and not stale:       # the change is measured between two official closes (R11P-002)
        try:
            bars = official_close.with_reference(bars, official_close.base_symbol(sym), ref)
        except Exception as e:
            print("official reference close:", sym, str(e)[:120])
    now = scan.analyse(bars)
    before_bars = [b for b in bars if str(b["t"])[:10] <= ref] if not stale else []
    before = scan.analyse(before_bars) if before_bars else None
    if not now:
        return None
    change = _pct(now["price"], before_bars[-1]["c"] if before_bars else None)
    flags = [{"label": i["label"], "severity": i["severity"], "subject": i["subject"], "at": i["at"], "url": i.get("url")}
             for i in data["filings"] or [] if i["severity"] in ("red", "amber") and i["at"] > since][:4]
    news = [{"headline": drop_publisher(n["headline"], publisher(n.get("source"))), "url": n.get("url"), "at": n.get("at"), "source": publisher(n.get("source"))} for n in data["news"] or []
            if n.get("headline") and _plain_title(n["headline"]) and (not n.get("at") or str(n["at"])[:10] >= since[:10])][:2]
    trades = [{"text": deals.describe(d), "url": d.get("url"), "filed": d["filed"]}
              for d in (_safe(lambda: deals.recent_for(sym, since)) or [] if region == "IN" else [])][:4]
    surv = _safe(lambda: surveillance_lines(sym, since)) if region == "IN" else None
    stage_before = before["stage"] if before else None
    if not page_shows_stage(region, sym):          # the email states a Stage only where the stock's page shows one (R28-014)
        now = {**now, "stage": None}
        stage_before = None
    signal = now["signal"] == "fresh" and now["st_days"] <= (5 if weekly else 1)
    stage_moved = now["stage"] is not None and stage_before is not None and now["stage"] != stage_before
    changed = bool(stage_moved or signal or flags or trades or (surv or {}).get("changes") or (change is not None and abs(change) >= MOVE[weekly]))
    return {"symbol": sym, "region": region, "price": round(now["price"], 2), "change_pct": change, "stage": now["stage"],
            "stage_before": stage_before, "stage_changed": stage_moved, "since_day": str(before_bars[-1]["t"])[:10] if before_bars else None, "price_day": last, "st_s2": signal, "filings": flags, "deals": trades, "surveillance": surv, "headlines": news,
            "changed": changed}


def surveillance_lines(sym: str, since: str) -> dict | None:
    """The stock's exchange surveillance news since `since`: the lists it entered, left or moved stage on (with the
    list's date), and the lists it is on now. None when there is neither."""
    from .. import surveillance
    changes = [{"text": surveillance.change_text(c), "day": c.get("day")} for c in surveillance.changes_for(sym, since)][-4:]
    now = [f["label"] for f in surveillance.flags_for(sym)]
    return {"changes": changes, "now": now} if changes or now else None


def paper_lines(uid: str, day: date) -> list[dict]:
    """The user's running paper sessions: today's closed trades and the result since each started."""
    out = []
    for s in _safe(lambda: _main().manager.user_running(uid), []) or []:
        r = _safe(lambda: daily_report.summarise(s, day.isoformat()))
        if not r:
            continue
        total = r["equity"] - r["capital"]
        out.append({"name": r["name"], "currency": r["currency"], "closed": r["closed"], "pnl": round(r["pnl"], 2),
                    "total": round(total, 2), "total_pct": round(total / r["capital"] * 100, 2) if r["capital"] else None})
    return out


def results_week(uid: str, day: date, weekly: bool, since: str) -> list[dict]:
    """The user's stocks with results in the seven days from the issue's day (the week ahead, for Saturday's issue),
    from the stored results calendar, and ones whose results were filed since `since`."""
    from .. import results
    start = day + timedelta(days=1) if weekly else day
    end = start + timedelta(days=6)
    out = []
    for region in REGIONS:
        syms = {s for r, s in my_stocks(uid) if r == region}
        if not syms:
            continue
        for r in _safe(lambda: results.between(region, day - timedelta(days=results.OUT_DAYS + (5 if weekly else 0)), end, syms), []) or []:
            filed = (r.get("out") or {}).get("at")
            if r["date"] >= start.isoformat() or (filed and str(filed) > since):
                out.append({k: r.get(k) for k in ("symbol", "region", "date", "purpose", "when", "out")})
    return sorted(out, key=lambda r: (r["date"], r["symbol"]))


def actions_week(uid: str, day: date, weekly: bool) -> list[dict]:
    """The user's stocks with an ex-date (dividend, bonus, split, buyback, rights) in the seven days from the issue's
    day (the week ahead, for Saturday's issue), from the stored corporate-actions calendar."""
    from .. import corp_actions
    start = day + timedelta(days=1) if weekly else day
    out = []
    for region in REGIONS:
        syms = {s for r, s in my_stocks(uid) if r == region}
        if syms:
            out += [{k: r.get(k) for k in ("symbol", "region", "kind", "text", "ex_date", "record_date")}
                    for r in _safe(lambda: corp_actions.between(region, start, start + timedelta(days=6), syms), []) or []]
    return sorted(out, key=lambda r: (r["ex_date"], r["symbol"]))


def stock_facts(uid: str, day: date, weekly: bool = False, since: str | None = None) -> dict:
    """Everything My Stocks reports for one user. `since` is when their last issue went out (ISO); filings are
    counted from then, or from the reference day if that is later. `changed` is False when there is nothing to send."""
    floor = reference_day("IN", day, weekly).isoformat()
    since = max(since or floor, floor)
    rows = [r for r in (_safe(lambda: stock_row(region, sym, day, weekly, since)) for region, sym in my_stocks(uid)) if r]
    moved = [r for r in rows if r["changed"]]
    due = results_week(uid, day, weekly, since)
    # results count as news on their own when they're today or tomorrow (any day of the week ahead, weekly), or filed
    soon = (day + timedelta(days=7 if weekly else 1)).isoformat()
    news = [r for r in due if r.get("out") or r["date"] <= soon]
    acts = actions_week(uid, day, weekly)          # an ex-date counts as news on the same terms as a results date
    news += [r for r in acts if r["ex_date"] <= soon]
    return {"kind": "my_stocks", "uid": uid, "day": day.isoformat(), "weekly": weekly, "since": since,
            "stocks": moved, "unchanged": [r["symbol"] for r in rows if not r["changed"]],
            "results": due, "actions": acts, "paper": paper_lines(uid, day), "changed": bool(moved or news)}
