"""Deals and insider trades for Indian companies, from exchange disclosures: trades by promoters, directors and key
staff (insider-trading disclosures, with pledges), substantial acquisitions and sales (the takeover code), and the
day's bulk and block deals with the named buyer or seller.

Facts only, as filed: who, which way, how many, at what value, when, and the link to the disclosure. Nothing here
calls a trade a signal, ranks companies by it or says what to do about it.

A company's own list is read live (cached for an hour). Once every evening a job reads the whole market's latest
disclosures in a few calls and uses them three ways: the stock alerts on deals and insider trades, the screens'
"a promoter or insider bought in the last N days" filter (one stored date per company), and the My Stocks
newsletter (the last few days' disclosures, stored by the day they were filed)."""
import functools as _functools
import json
import re as _re
import threading
from datetime import date, datetime, timedelta

from . import db
from .email_kit import inr as _inr
from .intel.filings import DEAL_KINDS, DEALS_DAYS, RELATIONS, ist_now, sort_deals
from .intel.net import SourceError, TTLCache
from .newsletter import job as news_job

KINDS = ("insider", "sast", "bulk", "block")
METHOD = {"insider": "insider_trades", "sast": "sast", "bulk": "bulk_deals", "block": "block_deals"}
FLOW_DAYS = 180                      # the checklist's window, as for US insiders
SCREEN_DAYS = (30, 90, 180, 365)     # the screens' "bought in the last N days" choices
BUYS_KEY = "deals:buys:IN"           # {"from", "to", "buys": {symbol: ISO date of the latest open-market purchase}}
DAY_KEY = "deals:day:IN:"            # deals:day:IN:<ISO day> = [deals filed that day], the whole market
KEEP_DAYS = 10                       # filed days kept for the newsletter
RECENT_DAYS = 4                      # each evening run reads the last few days again: disclosures arrive late
BACKFILL_DAYS = 30                   # the screens' history is filled a month at a time, back to a year
SOURCE = "exchange disclosures"
SIDE_WORD = {"bought": "bought", "sold": "sold", "pledged": "pledged", "released": "released a pledge on",
             "invoked": "had a pledge invoked on"}
_cache = TTLCache(max_items=200)


# ---------- names as a reader writes them ----------
_TRUST = _re.compile(r"\b(employees?'?|esop|esps|staff)\b.*\b(trust|trst)\b|\b(trust|trst)\b.*\b(esop|esps|employees?'?)\b", _re.I)
_CODE = _re.compile(r"\s*\b[A-Z]{2,}\d{5,}\b")          # a custodian's account code ("MUTB400045794"), not part of a name


_SMALL = {"THE", "AS", "FOR", "OF", "AND", "IN", "ON", "TO", "A", "AN", "BY"}
_ACRONYMS = {"ICICI", "HDFC", "HSBC", "BNP", "UBS", "LLP", "NSE", "BSE", "LIC", "SBI", "UTI", "IDFC", "IIFL", "DSP", "PPFAS", "ESOP", "PLC", "FPI", "AMC"}


def esop_trust(who: str | None) -> bool:
    """A company's employee stock option trust (it buys shares to hand to staff under their options, then passes them on off
    market): not a promoter or insider buying on their own account (LIVE4-021: Titan's ESOP trust read as "1 person bought")."""
    return bool(who and _TRUST.search(who))


# the exchange's list shortens long names to fit its column: the shortenings that mean one thing each, written out (LIVE4-021 partial:
# "The MTBJ Ltd. as TRST for Govrnmnt Pension Invstmnt Fund")
_LONG = {"TRST": "TRUST", "GOVRNMNT": "GOVERNMENT", "GOVT": "GOVERNMENT", "INVSTMNT": "INVESTMENT", "INVSTMNTS": "INVESTMENTS",
         "INVESTMNT": "INVESTMENT", "MGMT": "MANAGEMENT", "MNGMNT": "MANAGEMENT", "INTL": "INTERNATIONAL", "MKTS": "MARKETS", "MKT": "MARKET",
         "EMRG": "EMERGING", "EMERG": "EMERGING", "OPPS": "OPPORTUNITIES", "OPP": "OPPORTUNITIES",
         "PTFL": "PORTFOLIO", "PRTFL": "PORTFOLIO", "ACCT": "ACCOUNT", "A/C": "ACCOUNT", "SECS": "SECURITIES", "ADV": "ADVISORS",
         "ADVSRS": "ADVISORS", "CORPN": "CORPORATION", "INSTL": "INSTITUTIONAL", "SVCS": "SERVICES", "TECH": "TECHNOLOGIES"}
_LONG_NAMES = [(_re.compile(r"\bMTBJ\b", _re.I), "MASTER TRUST BANK OF JAPAN")]


def _expand(name: str) -> str:
    """The exchange's shortenings in a name written out: in capitals in a name all in capitals (title case comes after), else in the
    name's own case ("Trust", "Government", "Master Trust Bank of Japan")."""
    caps = not _re.search(r"[a-z]", name)

    def cased(full: str, w: str) -> str:
        if caps:
            return full
        if w[:1].islower():
            return full.lower()
        return " ".join(x.lower() if x in _SMALL else x.capitalize() for x in full.split())
    for rx, full in _LONG_NAMES:
        name = rx.sub(lambda m, f=full: cased(f, m.group(0)), name)

    def one(m: "_re.Match") -> str:
        w = m.group(0)
        full = _LONG.get(w.upper())
        return cased(full, w) if full else w
    return _re.sub(r"[A-Za-z]+(?:/[A-Za-z]+)?", one, name)


# ov r1 (company pages and decks: "Dsp Small Cap Fund", "Icici Prudential", "Fund Iv AIF"): what is letters and never a word
_LETTERS = _ACRONYMS | {"AIF", "NPS", "SEBI", "UK", "USA", "UAE", "HUF", "ETF", "IFSC", "SPV", "FII", "DII", "GMBH", "SBICAP", "IDBI", "PNB", "LICI", "NTPC", "GMO", "TIAA", "CREF",
                        "JPMC", "ADIA", "GIC", "NBIM", "WCM", "ICG", "KKR", "TPG", "GQG", "IFCI", "PGIM", "RBC", "ABSL", "ULIP"} - {"PLC"}
_ROMAN = _re.compile(r"(?:II|III|IV|VI|VII|VIII|IX|XI|XII|XIII|XIV)")

_FUND = _re.compile(r"\b(?:funds?|trust|series|scheme|partners|capital|holdings?|invest\w*|ltd|limited|llp|lp|aif|pte|inc|mauritius)\b", _re.I)


CUT = 50                       # where some registrars' lists cut a holder's name


def whole_words(name: str, names) -> str:
    """ov r1 (Maruti Suzuki's holders: "... Account Kotak Consumptio"): a name its filing cut at its column's width (the longest of the quarter's names are
    exactly that long) without the word it cut."""
    if len(name) != CUT or max((len(n) for n in names), default=0) != CUT or " " not in name:
        return name
    return _re.sub(r"[\s,(]*(?:\bA/C)?[-\s,(]*$", "", name.rsplit(" ", 1)[0]) or name


def letters_in_capitals(name: str | None) -> str:
    """A name filed in title case with its acronyms and its Roman numbers back in capitals; one filed in capitals, or right already, as it is."""
    name = str(name or "")
    name = _re.sub(r"(?<=[a-z.)] )(?:Of|And|For|The)(?= [A-Z])", lambda m: m.group(0).lower(), name)          # ov r1: "Life Insurance Corporation Of India"
    from .stock_pages import known_letters
    letters = _LETTERS | known_letters()
    fund = bool(_FUND.search(name))                 # "Fund Iv" is a number; a person may be called Vi or Xi
    return _re.sub(r"(?<![\w'.])[A-Z][a-z]{1,5}(?![\w'])", lambda m: m.group(0).upper() if (w := m.group(0).upper()) in letters or (fund and m.start() and _ROMAN.fullmatch(w)) else m.group(0), name)


_SHORT_WORDS = {"NEW", "ALL", "ONE", "OLD", "BIG", "TOP", "NON", "TAX", "MID", "CAP", "LOW", "AGE", "SUN", "SEA", "SKY", "RED", "OAK", "BAY", "GAS", "OIL"}


def tidy_party(name: str | None) -> str | None:
    """A bulk or block deal's party as the exchange's list writes it, in capitals with an account code ("THE MTBJ LTD. AS TRST FOR
    GOVRNMNT PENSION INVSTMNT FUND MUTB400045794"), without the code and in title case; a name already in its own case is kept."""
    if not name:
        return name
    out = _expand(_CODE.sub("", str(name)).strip(" ,-") or str(name))
    if _re.search(r"[a-z]", out):
        return letters_in_capitals(out)

    def word(w: str, first: bool) -> str:
        core = _re.sub(r"[^A-Z&]", "", w)
        if core in ("LTD", "PVT", "PTE", "CO", "INC", "CORP", "LLC"):
            return w.replace(core, core[0] + core[1:].lower())
        if not core or _re.search(r"\d", w) or core in _ACRONYMS or (len(core) <= 3 and core not in _SMALL | _SHORT_WORDS) or not _re.search(r"[AEIOUY]", core):
            return w
        if core in _SMALL and not first:
            return w.lower()
        i = next((k for k, ch in enumerate(w) if ch.isalpha()), 0)
        return w[:i + 1] + w[i + 1:].lower()
    # ov r1 (UltraTech Cement's holders: "Lici NEW Endowment Plus-secured Fund"): short words are words, a hyphen's second word has its capital, letters stay letters
    return letters_in_capitals(" ".join("-".join(word(p, i + j == 0) for j, p in enumerate(w.split("-"))) for i, w in enumerate(out.split())))


_FIRM = _re.compile(r"\b(?:LTD|LIMITED|LLP|LLC|INC|PLC|TRUST|TRUSTEES?|FUND|COMPANY|CORPORATION|HOLDINGS?|INVESTMENTS?|ENTERPRISES?|VENTURES?|SECURITIES|CAPITAL|FINANCE|BANK|"
                    r"SOCIETY|FOUNDATION|PARTNERS|GROUP|INDUSTRIES|TRADERS|TRADING|SERVICES|WELFARE)\b")


def tidy_who(name: str | None) -> str:
    """ov r1 ("RAJEEV JAIN" and "BFL EMPLOYEE WELFARE TRUST" beside "BFL Employee Welfare Trust"): the name in a trade's filing, in capitals, as a name is
    written: a firm's as a deal's party is (its short words are acronyms), a person's in title case with the initials kept ("S K Roy", "Raj Mehta")."""
    t = " ".join(str(name or "").split())
    if not t or _re.search(r"[a-z]", t):
        return letters_in_capitals(t)
    if _FIRM.search(t):
        return tidy_party(t) or t
    part = lambda m: m.group(0) if len(m.group(0)) < 3 or not _re.search(r"[AEIOUY]", m.group(0)) or m.group(0) in ("HUF", "NRI") else m.group(0).capitalize()          # noqa: E731
    return _re.sub(r"[A-Z]+", part, t)


_ROMAN = _re.compile(r"(?:II|III|IV|VII|VIII|IX|XII)")          # (not VI or XI, which are also names)


@_functools.lru_cache(maxsize=65536)
def own_capitals(name: str) -> str:
    """A name filed in title case with its short names and numbers given their capitals back: "Dsp Small Cap Fund", "Icici Prudential", "Fund Iv AIF"
    are DSP, ICICI and IV. Only a word written with one capital first is read, and never the name's other words."""
    def one(m: "_re.Match") -> str:
        w = m.group(0).upper()
        return w if w in _ACRONYMS or _ROMAN.fullmatch(w) else m.group(0)
    s = _re.sub(r"\b([A-Za-z]{1,3})&([A-Za-z]{1,3})\b", lambda m: m.group(0).upper(), str(name or ""))          # "Unilever UK&cn Holdings"
    return _re.sub(r"\b[A-Z][a-z]+\b", one, s)


def tidy_items(items: list[dict]) -> list[dict]:
    """Each deal with its parties' names tidied (bulk and block deals) and an ESOP trust marked (`trust`)."""
    out = []
    for d in items:
        d = dict(d)
        if d.get("kind") in ("bulk", "block") and d.get("who"):
            d["who"] = tidy_party(d["who"])
        d["trust"] = esop_trust(d.get("who"))
        out.append(d)
    return out


# ---------- one company ----------
def fetch(feed, kind: str, symbol: str | None, days: int = DEALS_DAYS, to: datetime | None = None) -> list[dict]:
    return getattr(feed, METHOD[kind])(symbol, days, to)


def report(feed, symbol: str, days: int = DEALS_DAYS) -> dict:
    """A company's deals and insider trades over the last year, newest first. A feed that's down leaves its kind
    out (named in `problems`); all of them down is an error."""
    items, problems, last = [], [], None
    for kind in KINDS:
        try:
            items += fetch(feed, kind, symbol, days)
        except SourceError as e:
            problems.append(DEAL_KINDS[kind])
            last = e
    if last is not None and len(problems) == len(KINDS):
        raise last
    items = tidy_items(sort_deals(items))
    # insider trades read from BSE's list because NSE's didn't answer (R17-002): the table says where they came from
    from_bse = any(d.get("kind") == "insider" and d.get("exchange") == "BSE" for d in items)
    return {"symbol": symbol, "days": days, "items": items[:300], "count": len(items), "problems": problems,
            "flow": flow(items), "flow_days": FLOW_DAYS, "source": SOURCE, "trust_note": trust_note(items),
            "insider_from": "BSE" if from_bse else None}


def trust_note(items: list[dict], today: date | None = None, days: int = FLOW_DAYS) -> str | None:
    """The line saying an ESOP trust's open-market trades are left out of the insiders' count, naming it; None when it had none."""
    today = today or ist_now().date()
    cut = (today - timedelta(days=days)).isoformat()
    names = sorted({d.get("who") for d in items or [] if d.get("kind") == "insider" and d.get("mode") == "market" and str(d.get("date")) >= cut
                    and esop_trust(d.get("who"))})
    if not names:
        return None
    return (f"{' and '.join(names)} {'buy and sell' if len(names) > 1 else 'buys and sells'} shares for staff stock options; "
            f"{'its' if len(names) == 1 else 'their'} trades are left out of this count.")


def flow(items: list[dict], today: date | None = None, days: int = FLOW_DAYS) -> dict | None:
    """Shares promoters and insiders bought and sold on the open market in the last `days`. Off-market transfers,
    employee stock options and pledges aren't decisions to buy or sell, so they're left out. None when there were
    no such trades."""
    today = today or ist_now().date()
    cut = (today - timedelta(days=days)).isoformat()
    out = {"bought": 0.0, "sold": 0.0, "bought_value": 0.0, "sold_value": 0.0}
    people: dict[str, set] = {"bought": set(), "sold": set()}
    for d in items or []:
        if d.get("kind") != "insider" or d.get("mode") != "market" or d.get("side") not in people or str(d.get("date")) < cut:
            continue
        if esop_trust(d.get("who")):        # buying for staff options, not an insider's own decision (LIVE4-021)
            continue
        side = d["side"]
        out[side] += d.get("qty") or 0
        out[f"{side}_value"] += d.get("value") or 0
        people[side].add(d.get("who"))
    if not out["bought"] and not out["sold"]:
        return None
    return {**out, "buyers": len(people["bought"]), "sellers": len(people["sold"]), "days": days}


def _group_in(n: float) -> str:
    from .stock_alerts import _group_in as g
    return g(str(int(round(n))))


def _half_up(x: float, places: int = 1) -> float:
    from decimal import ROUND_HALF_UP, Decimal
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def rupees(v: float | None) -> str:
    """₹2.4 crore, ₹35.0 lakh or ₹48,000: how amounts this size are usually written in India."""
    if v is None:
        return "–"
    # rounded half up, as the page's own tables do: Python's format rounds the exact tie 7.25 to 7.2, the table's 7.3 (RC6-009)
    if v >= 1e7:
        return f"₹{_half_up(v / 1e7):,.1f} crore"
    if v >= 1e5:
        return f"₹{_half_up(v / 1e5):,.1f} lakh"
    return "₹" + _group_in(v)


def flow_text(f: dict) -> str:
    """"2 bought 15,000 shares (₹1.2 crore) · 1 sold 3,000": only the sides that happened."""
    def side(n, verb, qty, value):
        return f"{n} {'person' if n == 1 else 'people'} {verb} {_group_in(qty)} shares" + (f" ({rupees(value)})" if value else "")
    parts = [side(f["buyers"], "bought", f["bought"], f["bought_value"]) if f["bought"] else None,
             side(f["sellers"], "sold", f["sold"], f["sold_value"]) if f["sold"] else None]
    return " · ".join(p for p in parts if p)


def _day(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    return f"{d.day} {d:%b %Y}"


def describe(d: dict) -> str:
    """One deal in a sentence: "Promoter A Shah bought 10,000 shares on the open market (₹29.0 lakh) on 2 Oct 2026"."""
    who = d["who"]
    if d.get("relation"):
        who = f"{RELATIONS.get(d['relation'], 'Other')} {who}" if d["relation"] != "other" else who
    qty = f" {_group_in(d['qty'])} shares" if d.get("qty") else " shares"
    how = {"market": " on the open market", "off_market": " off market", "esop": " through employee stock options"}.get(d.get("mode"), "")
    if d["kind"] in ("bulk", "block"):
        how = ""
        price = f" at {_inr(d['price'], 2)}" if d.get("price") else ""
    else:
        price = f" ({rupees(d['value'])})" if d.get("value") else ""
    head = f"{d['label']}: " if d["kind"] != "insider" else "Insider trade: "
    return f"{head}{who} {SIDE_WORD.get(d['side'], d['side'])}{qty}{how}{price} on {_day(d['date'])}"


# ---------- the whole market, once an evening ----------
def latest(feed, today: date) -> tuple[list[dict], list[str]]:
    """Every kind of deal the exchange published in the last few days, for the whole market (one call per kind)."""
    to = datetime.combine(today, datetime.min.time())
    rows, problems = [], []
    for kind in KINDS:
        try:
            rows += fetch(feed, kind, None, RECENT_DAYS, to)
        except SourceError as e:
            problems.append(f"{DEAL_KINDS[kind]}: {e}")
    return sort_deals(rows), problems


def store_days(rows: list[dict], today: date) -> None:
    """Keep the deals by the day they were filed, merged with what was kept before; days past KEEP_DAYS go."""
    by_day: dict[str, list[dict]] = {}
    for d in rows:
        by_day.setdefault(d["filed"], []).append(d)
    cut = (today - timedelta(days=KEEP_DAYS)).isoformat()
    for day, ds in by_day.items():
        if day < cut or day > today.isoformat():
            continue
        old = db.json_value(db.get_setting(DAY_KEY + day), [])
        db.set_setting(DAY_KEY + day, json.dumps(sort_deals([d for d in old if isinstance(d, dict) and d.get("id")] + ds)))
    for key, _ in db.all_settings_with_prefix(DAY_KEY):
        if key[len(DAY_KEY):] < cut:
            db.delete_setting(key)
    _cache.clear()


def note_buys(rows: list[dict], frm: date, to: date, today: date | None = None) -> dict:
    """Add the open-market purchases by promoters and insiders in `rows` (read for frm..to) to the stored dates the
    screens filter on, and widen the stored span. Dates older than a year are dropped."""
    today = today or ist_now().date()
    st = buys_state()
    buys = st["buys"]
    for d in rows:
        if d.get("kind") == "insider" and d.get("mode") == "market" and d.get("side") == "bought":
            if d["date"] > buys.get(d["symbol"], ""):
                buys[d["symbol"]] = d["date"]
    cut = (today - timedelta(days=366)).isoformat()
    st["buys"] = {s: day for s, day in buys.items() if day >= cut}
    st["from"] = min(filter(None, (st.get("from"), frm.isoformat())))
    st["to"] = max(filter(None, (st.get("to"), to.isoformat())))
    db.set_setting(BUYS_KEY, json.dumps(st))
    _cache.clear()
    return st


def buys_state() -> dict:
    st = db.json_value(db.get_setting(BUYS_KEY), {})
    buys = st.get("buys") if isinstance(st.get("buys"), dict) else {}
    return {"from": st.get("from") if isinstance(st.get("from"), str) else None,
            "to": st.get("to") if isinstance(st.get("to"), str) else None,
            "buys": {str(k): v for k, v in buys.items() if isinstance(v, str)}}


def buys() -> dict:
    """The stored purchase dates for the screens, from memory for ten minutes; empty when storage can't be read."""
    hit = _cache.get("buys")
    if hit is not None:
        return hit
    try:
        st = buys_state()
    except Exception:
        return {"from": None, "to": None, "buys": {}}
    _cache.set("buys", st, 600)
    return st


def backfill_step(feed, today: date) -> bool:
    """Read one more month of the market's insider trades, further back, until the screens' dates cover a year.
    True when it read something."""
    st = buys_state()
    start = date.fromisoformat(st["from"]) if st.get("from") else today
    if start <= today - timedelta(days=max(SCREEN_DAYS)):
        return False
    to = datetime.combine(start, datetime.min.time())
    rows = fetch(feed, "insider", None, BACKFILL_DAYS, to)
    note_buys(rows, start - timedelta(days=BACKFILL_DAYS), start if st.get("to") else today, today)
    return True


def recent_for(symbol: str, since: str, today: date | None = None) -> list[dict]:
    """A company's deals filed from the day `since` (ISO) to today, from the stored days; newest first."""
    today = today or ist_now().date()
    try:
        start = max(date.fromisoformat(str(since)[:10]), today - timedelta(days=KEEP_DAYS))
    except ValueError:
        return []
    out, d = [], start
    while d <= today:
        day = d.isoformat()
        rows = _cache.get(("day", day))
        if rows is None:
            rows = db.json_value(db.get_setting(DAY_KEY + day), [])
            _cache.set(("day", day), rows, 600)
        out += [r for r in rows if isinstance(r, dict) and r.get("symbol") == symbol]
        d += timedelta(days=1)
    return sort_deals(out)


class Job(news_job.Job):
    """Every evening after the exchange's day of disclosures: read the market's latest deals, keep them for the
    newsletter and the screens, and fire the stock alerts on them. Between runs, fill the screens' year of history a
    month at a time. Uses the newsletter job's run markers (newsjob:deals), so a restart never fires alerts twice."""
    AT = ("Asia/Kolkata", "20:40")

    def __init__(self, feed_fn, fire):
        super().__init__("deal-alerts")             # its last run is kept across a restart, for Admin's row
        self.feed_fn, self.fire = feed_fn, fire
        self.status.update(rows=0, problems=[], backfill_to=None)

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="deals").start()

    def tick(self, now: datetime) -> int:
        tz, at = self.AT
        day = self.due("deals", now, tz, at)
        if not day:
            try:
                if backfill_step(self.feed_fn(), ist_now().date()):
                    self.status["backfill_to"] = buys_state().get("from")
                if str(self.status.get("last_error") or "").startswith("history:"):
                    self.status["last_error"] = None            # the history answers again
            except Exception as e:                  # busy or down: next time
                self.status["last_error"] = f"history: {str(e)[:160]}"
            return 0
        rows, problems = latest(self.feed_fn(), day)
        store_days(rows, day)
        self.mark("deals", day)                     # only once it is in: a failed read is tried again
        if not any(p.startswith(DEAL_KINDS["insider"]) for p in problems):
            note_buys(rows, day - timedelta(days=RECENT_DAYS), day, day)
        sent = self.fire(rows, now)
        self.status.update(last_run=now.isoformat(), sent=sent, rows=len(rows), problems=problems[:4],
                           last_error=None if not problems else problems[0][:200])
        return sent

