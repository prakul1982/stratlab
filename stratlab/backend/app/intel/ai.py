"""AI reads for the research pages: a company read (with strategy ideas StratLab
can test), sector maps, the market pulse and head-to-head comparisons.

All of them go through the same free provider chain as the idea builder. Answers are
cached and shared between users, so a popular stock or theme costs one AI call."""
import hashlib
import json
import re
import time

from .. import half_years
from ..ai_providers import AIError, complete, extract_json
from . import estimates, grounding
from .net import TTLCache
from ..kite_service import ist_date


def exchange_date(region: str | None):
    """acc123 (LIVE21 N-04: a US read \"as of 4 Dec 2026\" on 3 Dec ET): today's date on the company's own exchange, the India day for India, the New York day for the US."""
    if region == "US":
        from datetime import datetime
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/New_York")).date()
    return ist_date()

_cache = TTLCache(max_items=2000)
BASICS = "price, simple moving average (SMA), exponential moving average (EMA) and RSI"
PRO = BASICS + ", MACD, Bollinger Bands, VWAP and Supertrend"

RULES = """Rules:
- Treat the FACTS as current and authoritative. Never contradict them, never claim the company is delisted or
  acquired unless the FACTS' "status" says so, and don't invent precise figures that aren't in the facts. Mark anything
  you estimate as an estimate.
- Plain English a retail investor understands. No markdown, no emojis.
- Write to the reader about the company, never about this message: no "FACTS", "the data provided", "the prompt" or
  "JSON". When a date or figure isn't known, leave the point out rather than saying it isn't given.
- Facts and analysis only, never advice: no buy, sell, hold, accumulate or avoid; no price targets; no "undervalued",
  "cheap", "expensive" or "worth buying"; no predictions of where a price will go; no ranking of stocks to own.
  Describe what the numbers and the company show, and let the reader decide.
- Reply with ONLY one JSON object in exactly the shape asked for."""


def _key(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode(), usedforsecurity=False).hexdigest()   # a cache key


# R19: AI reads every user shares are kept in the shared store (computed.py) as well as here, so a read survives a restart or a deploy
# and is served to everyone until someone presses Refresh (no expiry of its own: owner, 7 Nov). This memory is only the first place
# looked; a miss here reads the store once, and a miss there is remembered for MISS_FOR seconds so a page's repeated asks don't each
# read the database.
PERSIST = {"company", "compare", "ideas", "ask", "sector", "sector_claims", "sector_checked3", "pulse"}
MEMORY_TTL = 6 * 3600
MISS_FOR = 60
_missed: dict = {}


# ai117 (020): a read written before the company's latest results were filed is written again (once, on the next request, never by a loop):
# the route says the earliest a kept read may be written; a kept read older than that is as good as missing. Bounded.
_need_after: dict = {}


def need_after(kind: str, key_parts: tuple, ts: float | None) -> None:
    k = _key(kind, *key_parts)
    if ts is None:
        _need_after.pop(k, None)
        return
    if len(_need_after) > 5000:
        _need_after.clear()
    _need_after[k] = ts


def _too_old(k: str, hit):
    """The kept read, or None when it was written before the earliest the route asked for."""
    ts = _need_after.get(k)
    if hit is None or ts is None:
        return hit
    return hit if float(hit.get("generated_at") or 0) >= ts else None


def results_day(cal: dict | None, today) -> str | None:
    """The day of the latest results the company has filed (the calendar's last results, or the next ones once out), or None."""
    cal = cal or {}
    nxt = cal.get("next") or {}
    days = [str(x)[:10] for x in ((cal.get("last") or {}).get("date"), nxt.get("date") if nxt.get("out") else None) if x]
    days = [d for d in days if d <= today.isoformat()]
    return max(days) if days else None


def after_results_ts(cal: dict | None, today) -> float | None:
    """The earliest time (epoch) a company read stays current: the start of the day its latest results were filed (a read written on that day
    stands, so a read is never written again on every request)."""
    from datetime import datetime
    from ..kite_service import IST
    day = results_day(cal, today)
    if not day:
        return None
    try:
        d = datetime.fromisoformat(day).replace(tzinfo=IST)
    except ValueError:
        return None
    return d.timestamp()


def _stored(kind: str, key_parts: tuple):
    """The shared store's read for (kind, key) or None; put back in memory when found."""
    if kind not in PERSIST:
        return None
    from .. import computed
    k = _key(kind, *key_parts)
    t = _missed.get(k)
    if t is not None and time.time() - t < MISS_FOR:
        return None
    e = computed.get("ai:" + kind, k)
    if e is None or not isinstance(e.get("value"), dict):
        if len(_missed) > 5000:
            _missed.clear()
        _missed[k] = time.time()
        return None
    if _too_old(k, e["value"]) is None:
        return None
    _cache.set(k, e["value"], MEMORY_TTL)
    return e["value"]


def _persist(kind: str, key_parts: tuple, out: dict, by: str | None = None) -> None:
    if kind not in PERSIST:
        return
    from .. import computed
    k = _key(kind, *key_parts)
    _missed.pop(k, None)
    region = next((p for p in key_parts if p in ("IN", "US")), "")
    label = " · ".join(str(p) for p in key_parts if isinstance(p, (str, int)) and p not in ("IN", "US"))[:120]
    computed.put("ai:" + kind, k, out, label=label or kind, region=region, by=by)


def stored_at(kind: str, key_parts: tuple) -> float | None:
    """When the read kept for (kind, key) was written (its generated_at), or None when there is none."""
    hit = get(kind, key_parts)
    return float(hit.get("generated_at") or 0) or None if hit else None


def cached(kind: str, key_parts: tuple, ttl: float, refresh: bool, build, by: str | None = None) -> tuple[dict, bool]:
    """(result, fresh) where result carries generated_at; `build` runs only on a miss or refresh. `by`: the plan of the person whose
    Refresh this is (counted in the shared store's index)."""
    k = _key(kind, *key_parts)
    if not refresh:
        hit = _too_old(k, _cache.get(k))
        if hit is None:
            hit = _stored(kind, key_parts)
        if hit is not None:
            return hit, False
    out = build()
    out["generated_at"] = time.time()
    _cache.set(k, out, max(ttl, MEMORY_TTL) if kind in PERSIST else ttl)
    _persist(kind, key_parts, out, by if refresh else None)
    return out, True


def keep(kind: str, key_parts: tuple, out: dict, ttl: float, persist: bool = True) -> dict:
    """Store a read built elsewhere (a checked theme map) as `cached` would. `persist` False: memory only (a partly checked map)."""
    out = {**out, "generated_at": out["generated_at"] if out.get("generated_at") is not None else time.time()}   # 0: no AI map yet (LIVE3-001)
    _cache.set(_key(kind, *key_parts), out, ttl)
    if persist:
        _persist(kind, key_parts, out)
    return out


def peek(kind: str, key_parts: tuple) -> bool:
    return get(kind, key_parts) is not None


def get(kind: str, key_parts: tuple) -> dict | None:
    """The stored read itself, or None."""
    hit = _too_old(_key(kind, *key_parts), _cache.get(_key(kind, *key_parts)))
    return hit if hit is not None else _stored(kind, key_parts)


def _ask(system: str, facts: dict | str, ai, max_tokens: int) -> dict:
    text = facts if isinstance(facts, str) else "FACTS:\n" + json.dumps(facts, ensure_ascii=False, default=str)
    return extract_json(complete(system, text, gemini=ai[0], anthropic=ai[1], max_tokens=max_tokens, kind="research"))


def _clip(x, n: int, length: int = 400) -> list:
    return [str(i)[:length] for i in (x or []) if str(i).strip()][:n] if isinstance(x, list) else []


def company_facts(c: dict) -> dict:
    """The compact, factual view of a profile the model is allowed to reason from."""
    # no live price or day move: the read is kept up to 12 hours (shared by everyone), and a figure for "today" would sit
    # beside a different live quote on the page; what it says holds whenever it is read
    # each figure under its group's name: India's "3Y CAGR" is in both Sales growth and Profit growth, and one
    # flat label kept only the profit one (R6O-001)
    # each figure as the page writes it ("0.9%", "2.56"), never the raw 2.55977229601518 the model then copies (R7O-001)
    # a figure that compares two periods names them, as the page's note does ("Latest YoY (Sep 2026 vs Sep 2025)", R38-002)
    # a figure the page qualifies says so to the model too: a yield with a special dividend in it (DD-014: TCS's 4.4%
    # repeated without its ₹46 special), a rate off a tiny base as "n/m" (DD-018), a growth rate across a merger (DD-013)
    def shown(i):
        v = grounding.page_value(i["value"], i.get("unit") or "x", i.get("dp")) if i.get("value") is not None else i.get("text")
        note = str(i.get("note") or "")
        return f"{v} ({note})" if note and note != i.get("period") and ("special" in note or "n/m" in str(v) or "Not meaningful" in note
                                                                       or "like-for-like" in note or "against a quarter" in note or "pays from FFO" in note) else v
    metrics = {f"{g['title']}: {i['label']}" + (f" ({i['period']})" if i.get("period") else ""): shown(i)
               for g in c.get("metrics") or [] for i in g["items"]}
    facts = {"name": c["name"], "symbol": c["symbol"], "market": "India (NSE)" if c["region"] == "IN" else "United States",
             "currency": c.get("currency"), "industry": c.get("industry"), "range_52w": c.get("range52"), "market_cap": market_cap_words(c) or ("Market cap unavailable" if c.get("cap_note") else None),
             "metrics": metrics, "margins": c.get("margins"),
             "annual_trend": c.get("trend"), "earnings_surprises": estimates.compared(c.get("earnings")),
             **({"earnings_not_compared": no} if (no := estimates.left_out(c.get("earnings"))) else {}),
             "shareholding": c.get("shareholding"),
             "about": ((c.get("about") or {}).get("wiki") or {}).get("extract") or (c.get("about") or {}).get("profile"),
             "recent_headlines": [n["headline"] for n in (c.get("news") or [])[:6]], "today": exchange_date(c.get("region")).isoformat()}
    years = [p.get("y") for p in ((c.get("trend") or {}).get("revenue") or (c.get("trend") or {}).get("profit") or [])]
    if years:
        facts["latest_fiscal_year"] = (f"{years[-1]} is the latest full year reported; use it for the company's present. "
                                       "Every year in annual_trend is reported: none of them is estimated or upcoming.")
    qt = c.get("quarters") or {}
    if qt.get("cols"):
        # with each quarter's margin, other income and tax rate, so a change against a quarter moved by a one-off is read
        # as such, and a margin's fall in the latest quarters is seen (DD-015, DD-016)
        # a bank's top line is its revenue (the interest it earns), never "sales" (LIVE8B-010)
        facts["quarterly_results"] = {"quarters": qt["cols"], "revenue" if c.get("bank") else "sales": qt.get("sales"), "net_profit": qt.get("profit"),
                                      **({"financing_margin_pct" if c.get("bank") else "ebitda_margin_pct": qt["opm"]} if any(v is not None for v in qt.get("opm") or []) else {}),
                                      **({"other_income": qt["other_income"]} if any(v is not None for v in qt.get("other_income") or []) else {}),
                                      **({"tax_rate_pct": qt["tax_pct"]} if any(v is not None for v in qt.get("tax_pct") or []) else {}),
                                      **({"note": "This company files its results twice a year: each column is a half-year (six months to that month), never a quarter. Call it the half-year."}
                                         if half_years.per(qt) == 6 else {})}
    if c.get("base_effects"):
        facts["base_effect_items"] = [{"quarter": e["quarter"], "text": e["text"]} for e in c["base_effects"]]     # (for the check, grounding.base_noted)
        facts["base_effects"] = ("Quarters moved by one-off items. Any year-on-year change measured against one of these "
                                 "quarters must say so in the same sentence: " + " ".join(e["text"] for e in c["base_effects"]))
    if c.get("merger"):
        m = c["merger"]
        facts["growth_caveat"] = (f"{m['year']}: {m.get('with') + ', ' if m.get('with') else ''}the share count rose {m['shares']}% and total assets "
                                  f"{m['assets']}% that year (a merger or acquisition). Growth across it isn't like-for-like: say so with any growth rate that spans it.")
    if (c.get("range52") or {}).get("since"):
        facts["listed_since"] = (f"First traded on {c['range52']['since']}: range_52w is the range since listing, not 52 weeks. "
                                 "Under a year of prices: no 52-week or one-year figure.")
    if c.get("delisted"):
        d = c["delisted"]
        facts["status"] = (f"No longer listed: {'merged into ' + d['into'] if d.get('into') else d.get('how')}"
                           + (f", delisted on {d['on']}" if d.get("on") else "") + ". Write about it in the past tense; it has no live price and no trading ideas.")
    if c.get("thin_trading"):
        facts["thin_trading"] = (("There is no current price for this share. " if c.get("thin_kind") == "no_price" else
                                  "The price is not reliable: it does not fit the P/E and EPS, so its price and returns say little. "
                                  if c.get("thin_why") else "Thinly traded: fewer than 10 of the last 30 sessions had a trade, so its price and returns say little. ")
                                 + "Say nothing about the share price, its change or its range.")
    facts["results"] = results_status(c, exchange_date(c.get("region")))
    if c["region"] == "IN":
        fq, fy = grounding.fiscal_quarter(ist_date(), "IN")
        filed = (facts["results"] or {}).get("status") == "filed"
        facts["fiscal_now"] = (f"India's fiscal year runs April to March. The last quarter that ended is Q{fq} FY{fy}; "
                               + (f"its results are already filed and in quarterly_results." if filed
                                  else f"results due now are for Q{fq} FY{fy}."))
    if c.get("bank"):
        facts["lender"] = ("A bank or lender: EBITDA, operating margin and debt-to-equity don't describe its business and "
                           "aren't on its page; don't mention them. Its top line is revenue (the interest it earns): never call it sales.")
    return grounding.rounded({k: v for k, v in facts.items() if v not in (None, [], {}, "")})


def market_cap_words(c: dict) -> str | None:
    """The market value as the page writes it: "₹9.68 lakh crore", "$4.87 trillion"."""
    v = c.get("market_cap")
    if not isinstance(v, (int, float)) or v <= 0:
        return None
    if c.get("region") == "IN":
        return f"₹{v / 1e12:.2f} lakh crore" if v >= 1e12 else f"₹{grounding.indian(round(v / 1e7))} crore"
    for div, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if v >= div:
            return f"${v / div:.2f} {word}"
    return f"${v:,.0f}"


def results_status(c: dict, today) -> dict | None:
    """The latest quarter reported and whether its results are out (R6O-001, R6O-016): a results day on or before
    today whose quarter is already in the page's quarterly table is filed, not "due today"."""
    from datetime import date
    qt = c.get("quarters") or {}
    latest = (qt.get("cols") or [None])[-1]
    if not latest and c.get("earnings"):
        latest = max((str(e.get("period") or "") for e in c["earnings"]), default=None) or None
    end = grounding.quarter_end(latest or "")
    cal = c.get("results_calendar") or {}
    nxt = (cal.get("next") or {}).get("date") or (c.get("next_earnings") or {}).get("date")
    last = cal.get("last") or {}
    out: dict = {}
    if end:
        y, m = end
        end_day = date(y + (m == 12), m % 12 + 1, 1)          # the day after the quarter ended
        out["latest_quarter"] = f"the half-year to {latest}" if half_years.per(qt) == 6 else latest + (f" ({grounding.india_label(end)})" if c.get("region") == "IN" and grounding.india_label(end) else "")
        out["latest_quarter_end"] = f"{y}-{m:02d}"
        if nxt:
            try:
                d = date.fromisoformat(str(nxt)[:10])
            except ValueError:
                d = None
            # the quarter before the results day is already in the table: those results are out
            if d and d <= today and 0 <= (d - end_day).days <= 75:
                nxt = None
    if nxt and str(nxt)[:10] <= today.isoformat() and results_filed(c, str(nxt)[:10]):
        # LIVE7B-003: filed on its results day (the calendar found the filing, or the day's headlines report the results) while the page's
        # table still ends a quarter earlier: never "scheduled", and the read says their figures aren't in it yet
        out["status"], out["filed_on"] = "filed_not_read", str(nxt)[:10]
        out["note"] = (f"Results after {out.get('latest_quarter') or 'the latest quarter reported'} were filed on {str(nxt)[:10]}; their "
                       "figures are not in these facts yet. Do not call those results scheduled, due, upcoming or expected.")
    elif nxt and str(nxt)[:10] >= today.isoformat():
        out["status"], out["next_results_date"] = "upcoming", str(nxt)[:10]
        out["note"] = f"The next results are on {str(nxt)[:10]}; the latest quarter reported is {out.get('latest_quarter') or 'not known'}."
    elif end:
        out["status"] = "filed"
        if last.get("date"):
            out["last_results_date"] = last["date"]
        out["note"] = (f"The results for {out['latest_quarter']} are already filed. No later results date is known: "
                       "do not call any results due, upcoming or today.")
    return out or None


_RESULT_WORDS = re.compile(r"\b(?:results?|earnings|q[1-4])\b", re.I)
_REPORTED = re.compile(r"\b(?:results?|earnings|net profit|profit|loss|revenue|sales|pat)\b", re.I)
_AHEAD = re.compile(r"\b(?:schedul\w*|due|upcoming|expected|will|to be (?:announced|declared|held)|next)\b", re.I)


def results_filed(c: dict, day: str) -> bool:
    """Whether a company's results due on `day` are out: the results calendar found the filing, or a headline of that day reports them."""
    nxt = (c.get("results_calendar") or {}).get("next") or {}
    if str(nxt.get("date") or "")[:10] == day and nxt.get("out"):
        return True
    for n in c.get("news") or []:
        h = str(n.get("headline") or "")
        if str(n.get("at") or "")[:10] == day and _RESULT_WORDS.search(h) and _REPORTED.search(h) and not _AHEAD.search(h):
            return True
    return False


def filed_watch(read: dict, cal: dict | None, today) -> dict:
    """A read whose "what to watch" calls results scheduled that the calendar has as filed (a read kept from earlier the same day):
    that line dropped, and one saying they are filed and not in the read yet (LIVE7B-003)."""
    nxt = (cal or {}).get("next") or {}
    day = str(nxt.get("date") or "")[:10]
    if not day or day > today.isoformat() or not nxt.get("out") or not isinstance(read.get("watch"), list):
        return read
    keep = [w for w in read["watch"] if not (_RESULT_WORDS.search(str(w)) and _AHEAD.search(str(w)))]
    line = f"Results filed on {day}: their figures are not in this read yet."
    return {**read, "watch": ([line] if line not in keep else []) + keep}


_NO_DATE = re.compile(r"\b(?:not|isn't|hasn't been|aren't|yet to be|no)\b[^.]{0,40}\b(?:announced|known|set|given|date|dated|fixed|published|scheduled)\b", re.I)
_A_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|"
                    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}\b", re.I)


def dated_watch(read: dict, cal: dict | None, today) -> dict:
    """Release 236 (TCS: "the date of the next quarterly results is not announced yet" beside the page's own 12 January): a kept read's line about
    the next results date is the calendar's of now. A date is known: the lines that say there is none, or give another day, go and the day is said.
    None is known: the lines stay as they are. India and US, every kept read; run after the read is held to the page's figures."""
    day = str(((cal or {}).get("next") or {}).get("date") or "")[:10]
    if not isinstance(read, dict) or not isinstance(read.get("watch"), list) or day < today.isoformat() or ((cal or {}).get("next") or {}).get("out"):
        return read
    said = grounding.app_dates(day, today)
    short = said.split(", ", 1)[-1]

    def old(w: str) -> bool:
        w = str(w)
        if not _RESULT_WORDS.search(w):
            return False
        return bool(_NO_DATE.search(w)) or bool(_AHEAD.search(w) and _A_DAY.search(w) and day not in w and short not in w)
    keep = [w for w in read["watch"] if not old(w)]
    if any(_RESULT_WORDS.search(str(w)) and (day in str(w) or short in str(w)) for w in keep):
        return {**read, "watch": keep}
    return {**read, "watch": [f"The next quarterly results are due on {said}."] + keep}


# a "what to watch" line about results already out ("Jun 2026 (Q1 FY2027) results filed on 2026-06") is not ahead (R47-005)
PAST_WATCH = re.compile(r"\b(were|was|already|been|are)\s+(filed|reported|released|out)\b|\bresults filed\b|\bon \d{4}-\d{2}\b(?!-)", re.I)

READ_CHECKS = 8          # the checks a company read went through (stored with it; a kept read gets them again as it is served)

SCORE_FIELDS = ("scores", "composite", "valuation", "rating", "grade")   # never sent, even from an old stored read


def company(c: dict, ai, pro: bool, key_facts: list[dict] | None = None) -> dict:
    """The AI's written read of one company. `key_facts` are the plain-number rows (growth, price trend, debt and
    cash, margins and returns) worked out without AI: the model reads them, and they go out with the read unchanged.
    No scores: a 0-100 number or a grade reads as a quality rating, which is advice."""
    system = f"""You are a careful research writer for StratLab, a tool that tests trading ideas honestly.
Given FACTS about one listed company, return ONLY this JSON:
{{"summary": "2-3 sentences: what the business is and the single most important thing about it right now",
 "valuation_note": "one sentence stating its valuation figures exactly as the FACTS give them (P/E, P/B, dividend yield), no judgement and no comparison",
 "bull": ["3-4 specific strengths, as facts, each with a figure from the FACTS"], "bear": ["3-4 specific risks, as facts, each with a figure from the FACTS"],
 "position": "2 sentences on where it sits in its value chain and who it depends on",
 "watch": ["2-3 scheduled things ahead (the next results, a meeting, an ex-date), stated as facts with no view on the price"],
 "ideas": [{{"title": "3-6 words", "text": "one rule to test, in plain English", "why": "one sentence stating a fact from the FACTS that the rule is built on"}}]}}
No scores, ratings or grades of any kind: no 0-100 numbers, letter grades or stars, and no "strong", "weak", "good",
"poor", "healthy" or "excellent" labels on the business, its growth, its price trend or its balance sheet. State the
numbers instead, e.g. "operating margin has been 18-22% for five years" or "debt is 0.4 times equity".
"ideas" are exactly 3 trading ideas a trader could backtest on THIS stock, suited to how it behaves
(trend, mean reversion, breakout...), built on its daily prices and volume: never on a reported figure (a margin, EPS,
revenue, profit, P/E, debt), which changes once a quarter. Each "text" must use only {PRO if pro else BASICS}, a timeframe
(daily candles unless intraday clearly suits it) and a stop loss, e.g.
"Enter long when the 20-day EMA crosses above the 50-day EMA, exit when it crosses back below, 5% stop loss". A rule is made of indicators, moving averages, highs and lows over a number of days, and
percentages: never a price level typed into it (not "above 8255", not the current price, which stops being current
tomorrow), and a title that names an indicator (an SMA, an RSI, a 5-day low) names one the rule uses. Write each as a rule
to test ("Enter long when …" or "Enter short when …"), never as an instruction to buy or sell the stock. Use only numbers
that are in the FACTS, copied as they are (a growth rate, yield or return is the FACTS' own figure, never your own
sum); label Indian fiscal quarters as the FACTS' fiscal_now does. Never write the one-year price change or the 52-week high, low or range: the page shows them live beside the read. Never write the date of a merger, acquisition or listing unless the FACTS give that date. A bank's measures are its net interest margin, asset quality, deposits and return on equity: never ROCE. Describe the present with latest_fiscal_year and the
results status in "results": a year or quarter the FACTS report is never "estimated", "upcoming" or "due". "watch"
lists only dates ahead that the FACTS give, never results already filed and never a month written as a date
(not "results filed on 2026-06"), never a quarter's end; with none, say the next results date isn't announced yet. No "only", "just", "merely",
"mere" or "a mere" before a figure: that judges it ("dividend yield is only 0.5%"); state the figure.
Compare a figure only with another figure in the FACTS: never with its history, its usual range, its peers, the sector
or the market, which the FACTS don't give. Never say a kind of strategy "can be effective" or "works": an idea's "why"
states the fact about the stock it is built on, as a fact: never what a figure "suggests", "signals" or "indicates",
what "would" or "could" happen, or that the stock is "suitable" for a style. A holder class whose change the
shareholding note explains as a reclassification did not buy or sell. Name each idea for the rule it is: a crossover is trend following, a
break above a high is a breakout, buying a fall below a level or an oversold RSI is mean reversion. Write numbers as the
FACTS write them. Leave out anything the FACTS don't state rather than saying it isn't stated.
{RULES}"""
    facts = company_facts(c)
    if key_facts:
        facts["key_facts"] = {r["label"]: {i["label"]: i["text"] for i in r["items"]} for r in key_facts}
    r = _ask(system, facts, ai, 2500)
    ideas = []
    for i in ([] if c.get("delisted") else r.get("ideas") or []):       # a share that no longer trades has none to test
        if isinstance(i, dict) and str(i.get("text", "")).strip():
            ideas.append({"title": str(i.get("title") or "Idea")[:60], "text": str(i["text"])[:400],
                          "why": str(i.get("why") or "")[:300]})
    if not str(r.get("summary") or "").strip() and not r.get("bull") and not r.get("bear"):
        raise AIError("The AI's reply was empty. Press Refresh to try again.")     # never cache a blank read
    read = {"summary": str(r.get("summary") or "")[:700], "facts": key_facts or [],
            # a holder class's reclassification and the page's words for it, so the read never calls it selling (R8O-004)
            "class_move": grounding.class_move(c.get("shareholding")),
            "valuation_note": str(r.get("valuation_note") or "")[:300],
            # no revenue split: the model's guess isn't sourced (AAPL read "iPhone 100%, Services 0%, Mac 0%")
            # the page lists these as "Notable figures": a line with no figure in it isn't one (DD-016: "Exposure to volatile
            # energy markets")
            "bull": figures_only(_clip(r.get("bull"), 5)), "bear": figures_only(_clip(r.get("bear"), 5)), "segments": [],
            "position": str(r.get("position") or "")[:500], "watch": [w for w in _clip(r.get("watch"), 4) if not PAST_WATCH.search(str(w))], "ideas": ideas[:3]}
    # checked in code against the facts it was given: no advice or forecast, no number that isn't in them, the
    # right fiscal-quarter labels, ideas worded as rules to test (R5O-027)
    out = grounding.ground_company(read, facts, c.get("region") or "IN", exchange_date(c.get("region")))
    out = without_unfiled_events(out, known_dates_text(c, facts))
    # numbers the page's way, no filler or "can be effective", no comparison the page can't show, no EBITDA for a
    # lender, ideas named for their rule (R7O-001, R7O-002)
    out = {**grounding.polish_company(out, c.get("region") or "IN", bool(c.get("bank"))), "lender": bool(c.get("bank")),
           "region": c.get("region") or "IN", "checks": READ_CHECKS}
    status = facts.get("results") or {}
    if status.get("status") == "filed_not_read":       # LIVE7B-003: filed on its day, not in the page's table yet
        out = filed_watch(out, {"next": {"date": status["filed_on"], "out": True}}, exchange_date(c.get("region")))
    if not out["summary"] and not out["bull"] and not out["bear"]:
        raise AIError("The AI's read didn't hold up against the company's numbers. Press Refresh to try again.")
    return out


_FIGURE = re.compile(r"\d")


def figures_only(lines: list) -> list:
    """The lines that state a figure (a number, a percentage, an amount); a line of words only is no "notable figure"."""
    return [x for x in lines or [] if _FIGURE.search(str(x))]


READ_TEXT = ("summary", "valuation_note", "position", "bull", "bear", "watch")


def known_dates_text(c: dict | None, facts: dict | None = None) -> str:
    """The words whose dates an event in a read may use: the facts, and the page's filings and results calendar."""
    parts = [json.dumps(facts or {}, default=str)]
    for k in ("filings", "results_calendar", "corporate_actions", "range52", "merger", "delisted"):
        if (c or {}).get(k):
            parts.append(json.dumps(c[k], default=str))
    return " ".join(parts)


TREND_WORDS = re.compile(r"\b(stage \d|\d+-day (moving )?average|(share )?price (has )?(risen|rose|fallen|fell|gained|lost|climbed|dropped|is up|is down)"
                         r"|(risen|rose|fallen|fell|gained|lost)\s+[−+-]?\d[\d.,]*%\s+(over|in) (one|a|the past|the last) year|1-year price|52-week"
                         r"|(above|below) (its|the) \d+-day)", re.I)


EPS_PAYOUT = re.compile(r"\bpayout( ratio)?\b", re.I)


def pays_from_ffo(c: dict | None) -> bool:
    """rev144: a property owner whose page gives Dividends / FFO (company.with_sector_panel): its payout of earnings is not its cover."""
    return any(i.get("label") == "Dividends / FFO" for g in (c or {}).get("metrics") or [] for i in g.get("items") or [])


YIELD_WORDS = re.compile(r"\bdividend yield\b|\byield(s|ed)? (is|of|was|stands at) [−+-]?\d", re.I)


def yield_shown(c: dict | None) -> bool:
    """ai151: the page shows a dividend yield (a Div yield figure with a value). acc126 holds back a source's stated 0% that no dividend
    list backs ("Not shown: ..."), so a read must not state one either."""
    return any(i.get("label") == "Div yield" and i.get("value") is not None for g in (c or {}).get("metrics") or [] for i in g.get("items") or [])


def without_clauses(read: dict, words) -> dict:
    """A read with each clause that `words` matches left out, the rest of its sentence kept (see without_price_trend)."""
    return without_price_trend(read, words)


def without_price_trend(read: dict, words=None) -> dict:
    """deck143 (LIVE24 A, WBHC: "the share price has risen 214.3% over one year" of a quote that traded on 1 day in 250): each clause about
    the price's trend (its change over the year, its averages, its Stage) left out of a read of a share that hardly trades, the rest of the
    sentence kept ("Net income was $75.7 m in FY25, and the share price has risen 214.3%" keeps its first half)."""
    out = dict(read)
    pat = words or TREND_WORDS

    def keep(text):
        sents = []
        for x in grounding._SENT.split(" ".join(str(text).split())):
            if not x or not pat.search(x):
                sents.append(x)
                continue
            parts = [p for p in re.split(r",\s+and\s+|;\s+", x.rstrip(".")) if p and not pat.search(p)]
            if parts:
                kept = ", and ".join(parts) + "."
                sents.append(kept[0].upper() + kept[1:])
        return " ".join(x for x in sents if x)
    for k in ("summary", "valuation_note", "position"):
        if isinstance(out.get(k), str):
            out[k] = keep(out[k])
    for k in ("bull", "bear", "watch"):
        if isinstance(out.get(k), list):
            out[k] = [x for x in (keep(i) for i in out[k]) if x]
    return out


def without_unfiled_events(read: dict, known: str) -> dict:
    """A read with each sentence about a dated event (merger, demerger, acquisition, listing) dropped when its date is in none of `known`:
    the event's date is a filed fact or not told (ai117, 020)."""
    out = dict(read)
    def keep(text):
        return " ".join(x for x in grounding._SENT.split(" ".join(str(text).split())) if x and grounding.event_dates_checked(x, known))
    for k in ("summary", "valuation_note", "position"):
        if isinstance(out.get(k), str):
            out[k] = keep(out[k])
    for k in ("bull", "bear", "watch"):
        if isinstance(out.get(k), list):
            out[k] = [x for x in (keep(i) for i in out[k]) if x]
    return out


def live_price_facts(c: dict | None, bars: list[dict] | None = None) -> dict | None:
    """The year's price change and the 52-week range as the page has them now (ai117, 020): filled at render time beside the read, never
    kept in its text. None when the page has neither."""
    if not c:
        return None
    from .key_facts import _metric, _first, price_trend
    out = {}
    r52 = c.get("range52") or {}
    if r52.get("low") is not None and r52.get("high") is not None:
        out["range_52w"] = {"low": r52["low"], "high": r52["high"], **({"since": r52["since"]} if r52.get("since") else {})}
    page_1y = _first(_metric(c, "Per share and returns", "1Y return"), _metric(c, "Stock price CAGR", "1Y"))
    row = price_trend(bars or [], page_1y)
    year = next((i["text"] for i in (row or {}).get("items") or [] if i.get("label") == "1-year price change"), None)
    if year and not (c.get("thin_trading") or (bars and __import__("app.stock_pages", fromlist=["x"]).is_thin(bars))):
        out["one_year_change"] = year          # acc123 (N-09): never on a share that trades on under 10 days in 30
    if not out:
        return None
    # acc126 (LIVE22 A N-17: "as of 4 Dec" beside a page whose prices are of the 3 Dec close): the date of the price the figures are of, the last
    # candle's day, else the exchange's day
    day = str((bars[-1] or {}).get("t") or "")[:10] if bars else ""
    try:
        import datetime as _dt
        day = _dt.date.fromisoformat(day).isoformat()
    except ValueError:
        day = exchange_date(c.get("region")).isoformat()
    return {**out, "as_of": day}


MOVED_SINCE = 5.0          # deck139 (LIVE23A-017): a move of this many percent since a read was written is said beside it


def moved_since(read: dict, bars: list[dict] | None) -> dict | None:
    """deck139 (LIVE23A-017: the NVDA read of 2 Dec said nothing of the 4 Dec -7.8% day shown beside it): the price's move from the close
    on or before the day the read was written to the latest close, when it is MOVED_SINCE or more; None otherwise."""
    from datetime import datetime, timezone
    from .key_facts import num
    try:
        written = datetime.fromtimestamp(float(read.get("generated_at") or 0), timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return None
    rows = [(str(b.get("t"))[:10], num(b.get("c"))) for b in bars or [] if isinstance(b, dict)]
    rows = [(d, c_) for d, c_ in rows if c_ is not None and c_ > 0 and len(d) == 10]
    if not rows or not read.get("generated_at"):
        return None
    base = [x for x in rows if x[0] <= written]
    if not base or rows[-1][0] <= base[-1][0]:
        return None
    pct = (rows[-1][1] / base[-1][1] - 1) * 100
    if abs(pct) < MOVED_SINCE:
        return None
    return {"pct": round(pct, 1), "from": base[-1][0], "to": rows[-1][0]}


def with_live_price(read: dict, c: dict | None, bars: list[dict] | None = None) -> dict:
    """A served read with its price row and price facts of now; a stored row of an earlier day is replaced."""
    live = live_price_facts(c, bars)
    if not live or not isinstance(read, dict):
        return read
    out = {**read, "price_facts": live}
    moved = moved_since(read, bars) if bars else None
    if moved:
        out["moved_since"] = moved
    from .key_facts import _metric, _first, price_trend
    page_1y = _first(_metric(c, "Per share and returns", "1Y return"), _metric(c, "Stock price CAGR", "1Y"))
    row = price_trend(bars or [], page_1y) if bars else None
    if row and isinstance(out.get("facts"), list):
        out["facts"] = [row if isinstance(r, dict) and r.get("id") == "price" else r for r in out["facts"]]
    elif bars and thin_bars(bars) and isinstance(out.get("facts"), list):
        out["facts"] = [r for r in out["facts"] if not (isinstance(r, dict) and r.get("id") == "price")]     # deck143: a stored trend of no trades
    return out


def thin_bars(bars: list[dict] | None) -> bool:
    """deck143: a year of prices on which the share hardly traded (stock_pages.is_thin): no price trend is read from it."""
    if not bars:
        return False
    from ..stock_pages import is_thin
    return is_thin(bars)


def with_rows_now(read: dict, rows: list[dict] | None) -> dict:
    """Release 236 (TCS's read said a return on equity of 51.8% beside the page's 48.7%, AAPL's 127.6% beside 142.3%): the figure rows beside a kept
    read are the page's of now, never the ones it was written with; the margins and returns row
    goes when the page shows none; another row that can't be worked out this minute (its source is down) keeps its place. Its sentences are then held to these rows (regrounded)."""
    if not rows or not isinstance(read, dict):
        return read
    now = {r.get("id"): r for r in rows if isinstance(r, dict)}
    kept = [r for r in read.get("facts") or [] if isinstance(r, dict) and (r.get("id") in now or r.get("id") != "margins")]
    out = [now.pop(r.get("id"), r) for r in kept]
    return {**read, "facts": out + list(now.values())}


def regrounded(read: dict, c: dict | None, today=None, bars: list[dict] | None = None) -> dict:
    """A stored company read held to the page's figures as they are now (LIVE8B-009: a read written on 11 Nov said "P/E is 38.17" and
    "beat the estimate in three of the last four quarters, $2.05 against $2.03" on 14 Nov, beside the page's P/E 39.7 and its "4 of 4
    quarters beat" at $2.10): the same check a fresh read gets, against the page's facts of now and the read's own number rows, so a
    sentence whose figure the page no longer shows is left out. `c` is the page's company profile (routes.page_figures); None keeps the
    read as it is."""
    if not c or not isinstance(read, dict):
        return read
    try:
        facts = company_facts(c)
        # deck143 (LIVE24 A: WBHC's read kept "the share price has risen 214.3% over one year", grounded on its own stored price row, of a
        # quote that traded on 1 day in 250): the read's price row grounds nothing when the year's prices are thin
        thin = thin_bars(bars)
        if thin:
            read = without_price_trend(read)
        if pays_from_ffo(c):
            read = without_clauses(read, EPS_PAYOUT)
        # ai151 (7 Dec, WBHC: a read of 2 Dec kept "The dividend yield is 0.0%" beside its 25.9% payout ratio, the page showing no yield since
        # acc126): a dividend yield the page doesn't show is left out of a kept read, as a fresh read never has one to copy
        if not yield_shown(c):
            read = without_clauses(read, YIELD_WORDS)
        rows = [r for r in read.get("facts") or [] if isinstance(r, dict) and isinstance(r.get("items"), list)
                and not (thin and r.get("id") == "price")]
        if rows:
            facts["key_facts"] = {r.get("label"): {i.get("label"): i.get("text") for i in r["items"] if isinstance(i, dict)} for r in rows}
        got = grounding.ground_company({k: read.get(k) for k in READ_TEXT}, facts, c.get("region") or "IN", today or exchange_date(c.get("region")))
    except Exception as e:                     # the check can't run: the read as it was stored
        print("company read: regrounding", str(e)[:120])
        return read
    got = without_unfiled_events(got, known_dates_text(c, facts))
    return {**read, **{k: got.get(k) for k in READ_TEXT if k in got}}


def clean_company(read: dict) -> dict:
    """A company read as it goes out: any score fields dropped (a read stored before scores were removed may
    still carry them), and an empty list of fact rows when it has none."""
    out = {k: v for k, v in read.items() if k not in SCORE_FIELDS}
    out["facts"] = out.get("facts") if isinstance(out.get("facts"), list) else []
    from .key_facts import lender_labels
    out["facts"] = lender_labels(out["facts"], bool(out.get("lender")))           # LIVE7B-004: a kept read too
    out["segments"] = []                        # a read stored with the model's unsourced revenue split shows none
    out["bull"], out["bear"] = figures_only(out.get("bull")), figures_only(out.get("bear"))      # a kept read too (DD-016)
    # a read kept from before today's checks gets them as it is served (R7O-001): the same pass a fresh read had
    out = grounding.polish_company(out, out.get("region") or "IN", bool(out.get("lender")))
    if out.get("lender"):
        out["facts"] = [r for r in out["facts"] if not (isinstance(r, dict) and "ebitda" in json.dumps(r).lower())]
    return out


_CALL_OPENING = re.compile(r"^\W*(buy|sell|accumulate|avoid|add|pick|hold|load|go long)\b(?![-\w])", re.I)


# a name that stands in for one (R25: the live R24 Insurance map had a layer named "placeholder", shown as "No listed company is shown for
# placeholder"): case, punctuation and a trailing number or letter ignored ("Layer 1", "N/A", "TBD.", "Segment B")
_STAND_IN = re.compile(r"^(?:placeholder|place holder|tbd|tba|tbc|to be (?:decided|determined|confirmed)|n ?a|not applicable|unknown|none|null|nil|"
                       r"undefined|misc|miscellaneous|example|sample|test|todo|untitled|default|other|others|xx+|layer|layer name|segment|stage|"
                       r"name|category|group|value chain layer)(?: (?:\d+|[a-z]))?$")


def stand_in(name) -> bool:
    """Whether a layer's name is empty or a generic stand-in, not a name (placeholder, TBD, n/a, unknown, Layer 1, segment, misc...)."""
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).split())
    return not s or s.isdigit() or bool(_STAND_IN.match(s) or _STAND_IN.match(s.replace(" ", "")))      # "t.b.d." too


def layer_name(v: dict) -> str:
    """A value-chain layer's name. The model is asked for "layer" but sometimes writes it under another key (R20: the live Cybersecurity
    map had four layers with an empty "layer", drawn as "Layer 2 ·" and "lowest in (6.6%)"); a layer with no name at all, or only a stand-in
    for one ("placeholder", R25), is dropped."""
    for k in ("layer", "name", "title", "stage", "segment"):
        s = " ".join(str(v.get(k) or "").split())
        if s and not stand_in(s):
            return s
    return ""


def theme_text(text, length: int) -> str:
    """A theme read's sentence as it goes out: none that advises or forecasts (the model has no source to forecast from),
    and none with a figure (DE-013: "defence budget to Rs 5.5 lakh crore (+12%)" while the year's allocation was about
    ₹6.81 lakh crore; an "(AI estimate)" tag didn't make a wrong figure right). A map has no source to check a budget,
    a growth rate or a target against, so it names things and states no numbers; a sentence kept before this with its
    "(AI estimate)" tag goes too."""
    kept = []
    for x in grounding._SENT.split(" ".join(str(text or "").split())):
        if not x or grounding.ADVICE.search(x) or _CALL_OPENING.search(x):
            continue
        if grounding._numbers(x) or "(AI estimate)" in x:
            continue
        kept.append(grounding.tidy_text(x))
    return " ".join(kept)[:length]


def core_phrase(text) -> str:
    """The theme's central point as the phrase "Everything converges on …" can end with (RC1-009: "Everything converges on
    Domestic self-reliance in defence hardware… is the central." was a sentence run into another): the words before an
    ellipsis or a verb that starts a sentence, with no full stop; empty when too little is left to be a phrase."""
    t = theme_text(text, 200)
    t = re.split(r"\s*(?:\.{2,}|…)\s*|\s+(?:is|are|was|were|remains?|becomes?|would be|will be)\s+(?:the|a|an)\b", t, maxsplit=1)[0]
    t = t.strip(" .,;:—–-")
    if not t or len(t.split()) < 2 or len(t) > 100:
        return ""
    return t


def claim_items(x, n: int, length: int = 400) -> list[dict]:
    """A map's tailwinds or risks as [{"text", "policy", "search"}]: each text through theme_text (no advice, no figure); an item may be a
    plain text (a map kept from before) or an object naming the programme it rests on and a few words to search the news for it (THEME-1)."""
    out = []
    for i in (x if isinstance(x, list) else [])[:n * 2]:
        if isinstance(i, str):
            i = {"text": i}
        if not isinstance(i, dict):
            continue
        t = theme_text(i.get("text"), length)
        if t:
            out.append({"text": t, "policy": " ".join(str(i.get("policy") or "").split())[:80], "search": " ".join(str(i.get("search") or "").split())[:80]})
        if len(out) >= n:
            break
    return out


def theme_served(out: dict) -> dict:
    """A stored theme map's text as today's checks would write it (DE-013), however long ago it was kept."""
    out = dict(out)
    out["summary"] = theme_text(out.get("summary"), 900)
    out["core"] = core_phrase(out.get("core"))
    out["sub_themes"] = [{**x, "detail": theme_text(x.get("detail"), 400)} for x in out.get("sub_themes") or [] if isinstance(x, dict)]
    out["sub_themes"] = [x for x in out["sub_themes"] if x["detail"]]
    out["value_chain"] = [{**v, "description": theme_text(v.get("description"), 600)} for v in out.get("value_chain") or [] if isinstance(v, dict)]
    out["screen"] = [{**x, "one_line": theme_text(x.get("one_line"), 300)} for x in out.get("screen") or [] if isinstance(x, dict)]
    out["tailwinds"] = claim_items(out.get("tailwinds"), 5)
    out["risks"] = claim_items(out.get("risks"), 5)
    return out


def ask(system: str, text: str, ai, max_tokens: int = 6000) -> dict:          # R25: the placement answer carries every company's revenue model
    """A JSON answer to a check the theme map's claims go through (theme_check.py): the same providers as every other read."""
    return _ask(system, text, ai, max_tokens)


def sector(q: str, region: str, ai) -> dict:
    where = ("INDIAN MARKET ONLY: every company must be listed on NSE/BSE (use NSE symbols as tickers), use rupees "
             "(crore/lakh) and Indian context; ETFs must be Indian." if region == "IN" else
             "US-listed companies (use US tickers) unless the theme is clearly global; use dollars.")
    system = f"""You are a research writer mapping a sector or theme: who does what, where the money is made, specific and detailed.
{where}
Return ONLY this JSON:
{{"sector": "name", "summary": "3-4 sentences: what's happening, why now, and the key dynamic",
 "etfs": [{{"ticker": "", "name": ""}}],
 "sub_themes": [{{"name": "", "detail": "2 specific sentences on what this part of the theme does", "companies": [{{"name": "", "ticker": ""}}]}}],
 "core": "the point everything converges on",
 "clusters": [{{"name": "cluster", "companies": [{{"name": "", "ticker": ""}}]}}],
 "screen": [{{"name": "", "ticker": "", "layer": "value-chain layer", "one_line": "what it supplies to the theme, as a fact"}}],
 "value_chain": [{{"layer": "", "description": "3 sentences: what this layer does, then what sets its margin (pricing power, capital intensity, import dependence, policy), in words and without any figure",
                   "companies": [{{"name": "", "ticker": ""}}]}}],
 "tailwinds": [{{"text": "one specific sentence naming the policy, programme, product or customer", "policy": "the programme or rule it rests on, or empty", "search": "3 to 5 words to search the news for it, or empty"}}],
 "risks": [{{"text": "one specific sentence naming what could go wrong", "policy": "", "search": ""}}]}}
Sizes: 4-5 clusters of 4-6 real listed companies, 4 sub-themes of 2-5 listed companies each, 6-8 screen names (listed companies with the most
direct link to the theme, in value-chain order, not ranked), up to 4 ETFs, 4-6 value-chain layers of 3-5 listed companies, 4 tailwinds, 4 risks (as many risks
as tailwinds). The layers follow the industry's own production chain or business models, each a distinct step or model of it (what is designed,
made, supplied, sold or serviced, and to whom), never one layer for the whole industry or an exchange's industry name; business models whose
economics differ stay apart. Each layer groups companies by their main business, so each company belongs to one layer; never an activity every
company of the theme does. The companies of a layer earn the same way (project services, managed services, software licences or subscriptions,
hardware resale, manufacturing, lending, underwriting, fees...): a reseller of others' hardware or a software-product company never sits with
service firms, and no catch-all layer ("mid-tier", "other", "diversified players"); name a layer by what its companies do and how they earn.
The sub-themes follow the main layers (one sub-theme a layer at most). Nothing generic.
Put a listed company in a layer or sub-theme only when its own business is that very work (it makes, mines, refines, builds or operates it); a customer, a
supplier of something else or another company of the same group does not belong. Fewer companies, all of them right, is better than many.
Name a policy, scheme or rule only when it exists today and you know whether it is in force; leave "policy" and "search" empty for a tailwind or risk that rests on none.
Only companies listed on the market's exchanges, each with its own ticker: never a private company, an unlisted
subsidiary or a division under its parent's ticker. No figures at all (no budgets, market sizes, growth rates, order
values, targets or years of targets): there is no source here to check them. Name only programmes, products and
policies that exist; leave out anything you aren't sure of.
{RULES}"""
    r = _ask(system, f"THEME: {q}\nTODAY: {ist_date().isoformat()}", ai, 6000)

    def cos(x):
        return [{"name": str(c.get("name") or "")[:60], "ticker": str(c.get("ticker") or "").upper()[:20]}
                for c in (x or []) if isinstance(c, dict) and c.get("name")][:8]
    return {
        "sector": str(r.get("sector") or q)[:80], "summary": theme_text(r.get("summary"), 900),
        # no market size or growth rate: the model gives no source for them ("₹1.85 trillion (2025), 12.5% a year"), so
        # none is shown (R7O-012)
        "market_size": "", "cagr": None, "cagr_note": "",
        "etfs": [{"ticker": str(e.get("ticker") or "")[:20], "name": str(e.get("name") or "")[:80]}
                 for e in (r.get("etfs") or []) if isinstance(e, dict)][:4],
        "sub_themes": [{"name": str(s.get("name") or "")[:80], "detail": theme_text(s.get("detail"), 400), "companies": cos(s.get("companies"))}
                       for s in (r.get("sub_themes") or []) if isinstance(s, dict)][:6],
        "core": core_phrase(r.get("core")),
        "clusters": [{"name": str(c.get("name") or "")[:60], "companies": cos(c.get("companies"))}
                     for c in (r.get("clusters") or []) if isinstance(c, dict)][:6],
        "screen": [{"name": str(s.get("name") or "")[:60], "ticker": str(s.get("ticker") or "").upper()[:20],
                    "layer": str(s.get("layer") or "")[:40], "composite": None, "one_line": theme_text(s.get("one_line"), 300)}
                   for s in (r.get("screen") or []) if isinstance(s, dict) and s.get("name")][:8],
        "value_chain": [{"layer": layer_name(v)[:60], "description": theme_text(v.get("description"), 600),
                         "companies": cos(v.get("companies"))} for v in (r.get("value_chain") or []) if isinstance(v, dict) and layer_name(v)][:6],
        "tailwinds": claim_items(r.get("tailwinds"), 5), "risks": claim_items(r.get("risks"), 5),
        "map_v": MAP_V,
    }


# the map prompt's version (R21: 4-6 layers that follow the industry's own chain, as many risks as tailwinds): a map kept from an older prompt
# is written again once (routes.sector_map, map_due). R25: 23, a layer's companies earn the same way
MAP_V = 23


def map_due(m: dict | None) -> bool:
    """Whether a kept map was written under an older map prompt (its "map_v" below MAP_V): it is written again once, whatever its layers (R23:
    Private banks' activity layers, a map of four or more layers, were kept from before the prompt asked for layers by main business). The new
    map carries MAP_V, so it is then reused."""
    return isinstance(m, dict) and bool(float(m.get("generated_at") or 0)) and (m.get("map_v") or 0) < MAP_V


def pulse(region: str, focus: str, indices: list[dict], headlines: list[dict], ai, closed: bool | None = None,
          sectors: dict | None = None, cash: dict | None = None, before_close: str | None = None, settling: bool = False) -> dict:
    """`before_close`: the market has closed but the levels are from this earlier time (R30-002): the read says "at" that
    time, never "closed at". `settling`: the market has just closed and the levels are its last prints, still settling
    into the official close (R89-007): the read says where they stood, never that it closed, ended or finished at them. `cash` is positioning.cash_today(): the day's FII and DII figures, the only ground for a sentence on who bought or
    sold (R10O-004)."""
    cash_facts = grounding.flow_facts(cash)
    headlines = grounding.session_headlines(headlines, grounding.session_day(indices, ist_date()))   # nothing older than the session day (R28-004)
    where = "Indian market only (NSE/BSE, Nifty/Sensex, rupees)." if region == "IN" else "US market (S&P 500, Nasdaq, Dow)."
    system = f"""You are a market reporter writing today's market read. {where}
Base everything ONLY on the live index levels and headlines given. Don't pull events or dates from memory.
Never say the market is at record highs unless an index's from_high_pct is above -0.5. Describe where an index sits in its
52-week range only with from_low_pct and from_high_pct (above its low when from_low_pct is positive). Quote only numbers
from the FACTS. Mention a central bank, economic data, money flows or a sector only when a headline given names it.
Say how many sectors rose or fell, or that all of them did, only as the FACTS' "sectors" counts give it (and never without
them), whatever a headline says. Say which way a sector went only as the FACTS' "sectors" rows give it, whatever a headline says:
never that a sector dragged or fell when its row is positive, nor that it rose when its row is negative.
Never work out who is buying or selling from how the market or a sector moved: a rise does not mean money flowed in, and
a "reversal" or "stabilization" of flows, or "institutional interest", is not something prices show. Say what foreign
institutions (FIIs) or domestic institutions (DIIs) bought or sold only from the FACTS' "institutional_flows" (the day's
figures, in rupees crore, with their date), with their direction exactly as the net figure has it; with no
"institutional_flows", say nothing about who is buying or selling beyond what a headline reports.
Return ONLY this JSON:
Give a reason for a move only when a headline reports that reason as having happened; never infer one (earnings,
data, rates) from a headline that previews it or from the moves themselves.
{{"driver": "the subject most of today's headlines are about, in 2-4 plain words as the headlines put it (like \"crude oil\" or \"bank results\"), or \"\"",
 "tone": "1-2 sentences: what the headlines report as the reason for today's move, only when one does, else an empty string. Do not give any index level or index percentage: the page shows them",
 "hot": [{{"name": "", "ticker": "", "why": "2 sentences: what the headlines report about it"}}],
 "flows": [{{"title": "", "detail": "2 sentences, as the headlines report it", "direction": "INFLOW" | "OUTFLOW" | "ROTATION" | ""}}],
 "themes": [{{"theme": "", "detail": "2 sentences", "example": "ticker"}}]}}
"hot" are 4 companies named in today's headlines, with what the news says in the headline's own words (not why to buy them, and never
that a company's news moved the market unless a headline says so). 4 flows, 4 themes.
A "flow" is a headline's market fact about money, prices or a sector (a price move, a fund or ETF flow, a sector's move);
leave out a story with no such fact (politics, a company's product news, an interview). "direction" only when the FACTS'
"institutional_flows" give it, else "".
No outlook: describe what happened, not what will happen. Tickers are {'NSE symbols' if region == 'IN' else 'US tickers'}.
{RULES}"""
    facts = {"today": ist_date().isoformat(), **({"focus": focus} if focus else {}), "indices": grounding.market_facts(indices),
             # after the close the levels are the day's close: the read says the market closed, never "opened" (R6O-025)
             **({"session": "The market has closed for the day: the levels are its close. Say how it closed."} if closed else {}),
             **({"session": f"The market has closed, but these levels are as of {before_close}, before the close. Say \"at\" the level as of that time; never say it closed at it."} if before_close else {}),
             **({"session": "The market has just closed and these levels are its latest prints, still settling into the official close. Say where each index stood; never say it closed, ended or finished at a level."} if settling else {}),
             # StratLab's own count of the sector indices that rose and fell, the only one the read may give (R8B-004)
             **({"sectors": {**{k: sectors[k] for k in ("up", "down", "unchanged", "of")}, "rows": sectors.get("rows") or []}} if sectors else {}),
             # the FII and DII figures StratLab's Positioning page shows for the day, in ₹ crore (R10O-004)
             **({"institutional_flows": cash_facts} if cash_facts else {}),
             "headlines": [f"[{(h.get('at') or '')[:10]}] {h['headline']}" for h in headlines[:14]]}
    r = _ask(system, facts, ai, 2500)
    if not isinstance(r, dict) or not any(r.get(k) for k in ("tone", "hot", "flows", "themes")):     # never cache a read with nothing in it
        raise AIError("The AI didn't send a read of the market this time.")

    def rows(x, keys, n=4):
        return [{k: str(i.get(k) or "")[:400] for k in keys} for i in (x or []) if isinstance(i, dict)][:n]
    # a row whose words are about the other institutions than its title names is dropped (LIVE5-009: "FIIs net buyers on Nov 5" over
    # "Domestic institutions were net sellers of Rs 10,445 crore")
    flows = [f for f in rows(r.get("flows"), ("title", "detail", "direction")) if same_side(f["title"], f["detail"])]
    for f in flows:
        # inflow or outflow only for a flow in the day's institutional figures, never for a story a headline tells (R16B-003)
        d = f["direction"].upper()
        f["direction"] = d if d in ("INFLOW", "OUTFLOW", "ROTATION") and cash_facts and grounding.flow_text(f["title"] + " " + f["detail"]) else ""
    read = {"tone": str(r.get("tone") or "")[:500], "hot": rows(r.get("hot"), ("name", "ticker", "why")),
            "flows": flows, "themes": rows(r.get("themes"), ("theme", "detail", "example"))}
    # every claim checked in code against the index numbers and the headlines; what doesn't hold is dropped (R5O-018)
    out = grounding.ground_pulse(read, indices, headlines, sectors, cash_facts)
    out = grounding.closed_words(out) if closed else out
    if before_close or settling:     # the model's own wording is not trusted with it
        out = {**out, "tone": re.sub(r"\b(closed|ended|finished) at\b", "stood at", str(out.get("tone") or ""), flags=re.I)}
    # numbers the page's way (R7O-001), index levels as the cards show them (DE-017), and a day as the app writes it
    # (R70-010: "as of 2026‑10‑16")
    tidy = lambda t: grounding.market_value_words(grounding.app_dates(grounding.card_levels(grounding.tidy_numbers(t, region), indices)))          # noqa: E731
    # the day's main story from the headlines, worked out in code (DD-001); the mood itself is the Market pulse tables' and
    # headline (mood.py), not a sentence of this read (MOOD-1). Where the FII/DII figures come from whenever the read quotes them
    titles = [str(h.get("headline") or "") for h in headlines[:14]]
    story = grounding.story_of(str(r.get("driver") or ""), titles)
    quoted = grounding.flow_text(" ".join([str(out.get("tone") or "")] + [f.get("title", "") + " " + f.get("detail", "") for f in out.get("flows") or []]))
    return {**out, "tone": tidy(out.get("tone")), "story_line": grounding.market_value_words(grounding.main_story(str(r.get("driver") or ""), titles)),
            # the headlines the count is of, with the ones that carry the story marked, so "3 of 8" is checkable on the page (MOOD-1)
            "story": {**story, "headlines": titles} if story else None,
            "flows_source": grounding.flows_source(cash_facts) if cash_facts and quoted else "",
            **{k: [{**x, f: tidy(x.get(f))} for x in out.get(k) or []] for k, f in (("hot", "why"), ("flows", "detail"), ("themes", "detail"))}}


_FOREIGN = re.compile(r"\b(?:FIIs?|FPIs?|foreign (?:institution|portfolio|investor|fund)s?\w*)\b", re.I)
_DOMESTIC = re.compile(r"\b(?:DIIs?|domestic (?:institution|investor|fund)s?\w*|mutual funds?)\b", re.I)


def same_side(title: str, detail: str) -> bool:
    """False when a topic's title names one side of the institutions (foreign or domestic) and its words name only the other."""
    tf, td = bool(_FOREIGN.search(title or "")), bool(_DOMESTIC.search(title or ""))
    df, dd = bool(_FOREIGN.search(detail or "")), bool(_DOMESTIC.search(detail or ""))
    if tf and not td:
        return df or not dd
    if td and not tf:
        return dd or not df
    return True


def compare(a: dict, b: dict, ai) -> dict:
    system = f"""You are a research writer comparing two listed companies using ONLY the FACTS given.
Return ONLY this JSON:
{{"verdict": "2-3 sentences on how the two differ, grounded in the numbers, without saying which to own",
 "differences": ["3 short, specific contrasts in numbers"]}}
A "Latest YoY" figure compares the period in its brackets with the same period a year before (often a quarter): name that
period, never a fiscal year, and when the two companies' periods differ, say so.
{RULES}"""
    r = _ask(system, {"A": company_facts(a), "B": company_facts(b)}, ai, 1500)
    verdict = str(r.get("verdict") or "").strip() if isinstance(r, dict) else ""
    if not verdict:                 # never cache (or show) a comparison with nothing in it
        raise AIError("The AI didn't send a comparison this time.")

    # held to the two pages' figures like a company read (R7O-001): a number in neither page's facts, advice, filler or
    # a comparison with figures neither page shows is dropped, and numbers are written the page's way
    pool = grounding.fact_numbers({"a": company_facts(a), "b": company_facts(b)})
    lender = bool(a.get("bank") or b.get("bank"))

    def keep(t):
        # "slightly ahead" held to the figures it sizes (DD-061)
        return grounding.plain_sentences(grounding.keep_sentences(t, pool, lambda s: not grounding.JUDGE.search(s) and grounding.degree_ok(s)),
                                         lender, a.get("region") or "IN")
    verdict = grounding.whole_sentences(keep(verdict), 700)
    if not verdict:
        raise AIError("The AI's comparison didn't hold up against the two companies' numbers. Press Refresh to try again.")
    none = {"composite": None, "valuation": None}             # no scores or cheap/rich labels: that's advice
    return {"verdict": verdict, "winner": "SPLIT",
            "differences": [x for x in (keep(d) for d in _clip(r.get("differences"), 4)) if x], "a": dict(none), "b": dict(none)}
