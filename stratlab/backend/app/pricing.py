"""Prices by currency for visitors outside India. Rupee prices live in plans.py; every other currency follows them
at a fixed price of its own (set 24 Oct 2026 from the rupee price, rounded; $8 and $20 a month for US dollars), so no
shown price moves with the exchange rate; the rates are still read daily for "about" notes on what a rupee charge is. The admin can change any price
in Admin → Money → Prices outside India, and clear it to go back to the default.

Charging: a currency is charged in that currency when its Razorpay plan IDs are set in Admin (plans are created in
the Razorpay dashboard, one per currency, plan and period). Until then visitors see the local price for reference
and pay the rupee price, which their card converts."""
import json

from . import db
from .plans import PLANS

KEY = "prices"
RATES = "fx-rates"             # app_settings: {"at": ISO, "rates": {"USD": 88.2, ...}} rupees per unit, read daily

# code: (symbol, name, monthly Basic, monthly Pro); yearly is ten months (two free), as in rupees.
CURRENCIES = {
    "INR": ("₹", "Indian rupee", None, None),
    "USD": ("$", "US dollar", 8, 20),
    "EUR": ("€", "Euro", 8, 19),
    "GBP": ("£", "British pound", 7, 16),
    "AUD": ("A$", "Australian dollar", 10, 30),
    "CAD": ("C$", "Canadian dollar", 10, 29),
    "SGD": ("S$", "Singapore dollar", 9, 27),
    "AED": ("AED ", "UAE dirham", 27, 77),
    "SAR": ("SAR ", "Saudi riyal", 28, 79),
    "CHF": ("CHF ", "Swiss franc", 6, 17),
    "JPY": ("¥", "Japanese yen", 1150, 3300),
    "HKD": ("HK$", "Hong Kong dollar", 58, 165),
    "NZD": ("NZ$", "New Zealand dollar", 13, 37),
    "SEK": ("SEK ", "Swedish krona", 73, 210),
    "NOK": ("NOK ", "Norwegian krone", 69, 195),
    "DKK": ("DKK ", "Danish krone", 49, 140),
    "ZAR": ("R", "South African rand", 120, 350),
    "MYR": ("RM", "Malaysian ringgit", 30, 86),
    "QAR": ("QAR ", "Qatari riyal", 27, 77),
}
# every currency has its own fixed price (the owner, 24 Oct: "we can't change prices every day"), set from the rupee
# price at 24 Oct's rates and rounded; dollars, euros and pounds priced like comparable apps abroad. The admin can still
# change any of them in Admin → Money → Prices outside India. None follows the exchange rate any more.
FIXED = set(CURRENCIES) - {"INR"}
FIXED_ON = "2026-10-24"        # the day those fixed prices were set, for Admin's label "Fixed (set 24 Oct)" (DJ-015)

# countries that use each currency (ISO 3166 codes); anywhere else outside India sees US dollars
COUNTRIES = {
    "IN": "INR", "US": "USD", "GB": "GBP", "AU": "AUD", "CA": "CAD", "SG": "SGD", "AE": "AED", "SA": "SAR", "CH": "CHF",
    "JP": "JPY", "HK": "HKD", "NZ": "NZD", "SE": "SEK", "NO": "NOK", "DK": "DKK", "ZA": "ZAR", "MY": "MYR", "QA": "QAR",
    **{c: "EUR" for c in ("AT", "BE", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV", "MT",
                          "NL", "PT", "SI", "SK")},
}

FIELDS = ("basic", "pro", "basic_year", "pro_year")
PLAN_FIELDS = ("plan_basic", "plan_pro", "plan_basic_year", "plan_pro_year")


def nice(v: float) -> int:
    """A tidy price: whole units under 100, then steps of 5, 50 and 500 (yen and krona run into the thousands)."""
    step = 1 if v < 100 else 5 if v < 1000 else 50 if v < 10000 else 500
    return max(step, int(round(v / step) * step))


_rates_cache: list = [0.0, {}]


def rates() -> dict:
    """{code: rupees per unit} from the last daily read, cached for ten minutes; {} before the first read."""
    import time
    if time.time() - _rates_cache[0] < 600:
        return _rates_cache[1]
    try:
        got = (json.loads(db.get_setting(RATES) or "{}").get("rates")) or {}
    except Exception:
        got = _rates_cache[1]
    _rates_cache[:] = [time.time(), got]
    return got


def rate_at(code: str) -> str | None:
    """When the stored rate of `code` was read (ISO, UTC); None before the first read."""
    try:
        got = json.loads(db.get_setting(RATES) or "{}")
    except Exception:
        return None
    return (got.get("read_at") or {}).get(code) or (got.get("at") if code in (got.get("rates") or {}) else None)


# units of a currency per US dollar, fixed by its central bank: used only when no market rate can be read
PEGS = {"SAR": 3.75, "QAR": 3.64, "AED": 3.6725, "HKD": 7.80}


def cross_rate(code: str, quote) -> float:
    """Rupees per unit of `code`. `quote(pair)` gives a market price for a pair such as "EURINR=X" (rupees per euro),
    "USDINR=X" or "SAR=X" (riyals per dollar), or None. The rupee pair first; else rupees per dollar over the
    currency's units per dollar; else, for a pegged currency, rupees per dollar over the peg (R7O-008)."""
    def read(pair):
        try:
            v = quote(pair)
            return float(v) if v and float(v) > 0 else None
        except Exception:
            return None
    direct = read(f"{code}INR=X")
    if direct:
        return direct
    usd_inr = read("USDINR=X") or read("INR=X")
    if not usd_inr:
        raise ValueError("no rupee rate for the dollar")
    if code == "USD":
        return usd_inr
    per_usd = read(f"{code}=X") or read(f"USD{code}=X") or PEGS.get(code)
    if not per_usd:
        raise ValueError("no rate")
    return usd_inr / per_usd


COARSE = 0.05                 # ov252: the source prints a pair to four decimals, so below this the quote is off by a thousandth or more
TOO_COARSE = 0.005            # ...and below this by a hundredth or more: no rate to convert an amount with


def coarse_rate(rate) -> bool:
    """Whether a rate is a quote cut to four decimals that is off by a hundredth or more (the Colombian peso's 0.0003, the Chilean one's 0.001)."""
    return bool(rate) and 0 < rate < TOO_COARSE and abs(round(rate, 4) - rate) < 1e-9


def usd_per(code: str, quote) -> float | None:
    """US dollars to one unit of `code`. ov252 (Banco de Chile's 2,690,785 million pesos shown as $2,691 m: the source's "CLPUSD=X" is 0.001, four
    decimals): a small currency's rate is read the other way round (pesos to the dollar), which has all its figures. `quote(pair)` may fail; a
    failure of both is raised as it came. None when neither gives a rate fine enough."""
    rate, failed = None, None
    try:
        rate = float(quote(f"{code}USD=X") or 0) or None
    except Exception as e:
        failed = e
    if rate and rate >= COARSE:
        return rate
    try:
        back = float(quote(f"USD{code}=X") or 0)
        if back > 0:
            return 1 / back
    except Exception:
        if failed:
            raise
    return None if coarse_rate(rate) else rate


def refresh_rates(fetch) -> dict:
    """Read every currency's rate (rupees per unit) with `fetch(code)`; keep the last good one for any that fails.
    "read_at" has each rate's own time of reading, and "at" moves only when every rate was read: a rate kept from an
    earlier day is never stamped as read now."""
    from datetime import datetime, timezone
    try:
        old = json.loads(db.get_setting(RATES) or "{}")
    except Exception:
        old = {}
    now = datetime.now(timezone.utc).isoformat()
    out, errors = dict(old.get("rates") or {}), []
    read_at = {c: (old.get("read_at") or {}).get(c) or old.get("at") for c in out}
    for code in CURRENCIES:
        if code == "INR":
            continue
        try:
            r = float(fetch(code))
            if not r > 0:
                raise ValueError("no rate")
            out[code], read_at[code] = r, now
        except Exception as e:
            errors.append(f"{code}: {str(e)[:60]}")
    state = {"at": old.get("at") if errors else now, "read_at": read_at, "rates": out, "errors": errors}
    db.set_setting(RATES, json.dumps(state))
    _rates_cache[0] = 0.0
    return state


def defaults() -> dict:
    """Default prices: the rupee price at today's rate, tidied; the built-in amounts for FIXED currencies, and for the
    rest until a rate has been read."""
    out, fx = {}, dict(rates())
    for code, per_usd in PEGS.items():          # a pegged currency the daily read missed: the dollar's rate over the peg
        if not fx.get(code) and fx.get("USD"):
            fx[code] = fx["USD"] / per_usd
    inr = {f: PLANS[f.split("_")[0]]["price" + ("_year" if f.endswith("_year") else "")] for f in FIELDS}
    for code, (_, _, basic, pro) in CURRENCIES.items():
        if code == "INR":
            row = dict(inr)
        elif fx.get(code) and code not in FIXED:
            row = {f: nice(inr[f] / fx[code]) for f in ("basic", "pro")}
            row.update(basic_year=row["basic"] * 10, pro_year=row["pro"] * 10)
        else:
            row = {"basic": basic, "pro": pro, "basic_year": basic * 10, "pro_year": pro * 10}
        out[code] = {**row, **{f: None for f in PLAN_FIELDS}, "rate": fx.get(code)}
    return out


# The landing and plans pages ask for prices on every visit: the admin's changes are kept in memory for a minute
# (a change made here is seen at once).
_saved_cache: list = [0.0, None]
SAVED_TTL = 60


def forget():
    _saved_cache[:] = [0.0, None]


def _saved() -> dict:
    import copy
    import time
    if _saved_cache[1] is not None and time.monotonic() - _saved_cache[0] < SAVED_TTL:
        return copy.deepcopy(_saved_cache[1])
    try:
        raw = db.get_setting(KEY)
        got = json.loads(raw) if raw else {}
    except Exception:
        return {}
    _saved_cache[:] = [time.monotonic(), got]
    return copy.deepcopy(got)


def table() -> dict:
    """{code: {symbol, name, basic, pro, basic_year, pro_year, charged_in}} with the admin's changes applied.
    `charged_in` is the currency the card is actually charged in for that row (its own, or rupees)."""
    from . import cashfree
    saved, out, rupees = _saved(), {}, cashfree.on()          # through Cashfree every price is charged in rupees
    for code, row in defaults().items():
        mine = saved.get(code) or {}
        row = {**row, **{k: v for k, v in mine.items() if k in FIELDS + PLAN_FIELDS},
               "auto": not any(f in mine for f in FIELDS)}
        if code == "INR":                                  # rupee prices are plans.py's, charged on the main plans
            row.update({f: PLANS[f.split("_")[0]]["price" + ("_year" if f.endswith("_year") else "")] for f in FIELDS})
        symbol, name = CURRENCIES[code][:2]
        own = code == "INR" or not rupees and (row.get("plan_basic") and row.get("plan_pro"))
        # `converted`: the amount is the rupee charge (GST included) at today's rate, rounded, so Plans can say so; a
        # fixed price (dollars, euros, pounds) or one the admin typed in isn't (R7O-008)
        row["converted"] = bool(code != "INR" and code not in FIXED and row["auto"] and row.get("rate"))
        # `no_rate`: an automatic price that should follow the rupee price but has no exchange rate to follow, so the amount
        # is only the built-in default (R7M-003: "SAR 22" for a ₹699 charge that is about SAR 27). Visitors aren't shown
        # it (public()); Admin flags it. A price the admin typed in, and dollars, euros and pounds, never need a rate.
        row["no_rate"] = bool(code != "INR" and code not in FIXED and row["auto"] and not row.get("rate"))
        # how the price is set, for Admin's label (DJ-015: every currency read "Automatic" after they were all fixed):
        # "default" is the fixed price set on FIXED_ON, "owner" one typed in Admin, "follows" one that follows the rupee price
        row["price_set"] = "owner" if not row["auto"] else "default" if code in FIXED else "follows"
        out[code] = {**row, "symbol": symbol, "name": name, "charged_in": code if own else "INR",
                     "yearly_charged_in": code if code == "INR" or not rupees and (row.get("plan_basic_year") and row.get("plan_pro_year")) else "INR"}
    return out


# rupees per dollar when no rate has been read yet (a fresh database, a feed down for days): the dollar figure beside a rupee
# price is still only "about", so a safe round rate is better than none (owner, 29 Oct: "₹699 a month (about $8)")
USD_INR_FALLBACK = 88.0


def usd_inr() -> dict:
    """{"rate": rupees per dollar, "fallback": bool}: the daily read the app already keeps (cached), else USD_INR_FALLBACK."""
    rate = rates().get("USD")
    ok = isinstance(rate, (int, float)) and 20 < rate < 500
    return {"rate": round(float(rate), 4) if ok else USD_INR_FALLBACK, "fallback": not ok}


def public() -> dict:
    """What the landing page and Plans need: prices, symbols and which currency is charged. Plan IDs stay on the
    server. Each currency shows the admin price table's amount ($8 and $20 for dollars, the owner's choice, 7 Oct);
    `charged_in` says when a card is still charged the rupee price instead. `usd_inr` is the rate every price's
    "about $" is worked out from (item 34: rupees first, the dollar beside them)."""
    shown = {c: r for c, r in table().items() if not r.get("no_rate")}
    return {"currencies": {c: {**{k: v for k, v in r.items() if k not in PLAN_FIELDS + ("rate", "auto", "no_rate", "price_set")}, **charge_about(c, r)}
                           for c, r in shown.items()},
            "countries": {k: c for k, c in COUNTRIES.items() if c in shown}, "usd_inr": usd_inr()}


def charge_about(code: str, row: dict) -> dict:
    """{"charge_about": {field: the rupee charge in this currency at today's rate}} for a currency with its own fixed price
    that is still charged in rupees, so Plans can say what the card is actually charged beside the price it shows
    (R8O-006: Basic €8 and £7, charged as ₹699, about €6.45 and £5.47); {} otherwise. Two decimals (none for yen)."""
    rate = row.get("rate")
    if code == "INR" or row.get("converted") or not rate or rate <= 0:
        return {}
    inr = {f: PLANS[f.split("_")[0]]["price" + ("_year" if f.endswith("_year") else "")] for f in FIELDS}
    out = {}
    for f in FIELDS:
        charged = row.get("yearly_charged_in" if f.endswith("_year") else "charged_in")
        if charged == "INR":
            v = inr[f] / rate
            out[f] = round(v) if code == "JPY" else round(v, 2)
    return {"charge_about": out} if out else {}


def save(changes: dict) -> dict:
    """Store the admin's prices and Razorpay plan IDs. Unknown currencies and fields are ignored; a blank plan ID
    clears it (back to charging in rupees)."""
    saved = _saved()
    for code, row in (changes or {}).items():
        if code not in CURRENCIES or code == "INR" or not isinstance(row, dict):
            continue
        cur = saved.setdefault(code, {})
        for f in FIELDS:
            if f in row:
                v = row[f]
                if v is None or v == "":
                    cur.pop(f, None)
                elif isinstance(v, (int, float)) and 0 < v < 10_000_000:
                    cur[f] = round(float(v), 2) if v != int(v) else int(v)
                else:
                    raise ValueError(f"{code} {f.replace('_', ' ')}: a price must be a positive number.")
        for f in PLAN_FIELDS:
            if f in row:
                v = str(row[f] or "").strip()
                if v and not (v.startswith("plan_") and len(v) <= 40 and v.replace("_", "").isalnum()):
                    raise ValueError(f"{code}: \"{v[:40]}\" doesn't look like a Razorpay plan ID (plan_…).")
                if v:
                    cur[f] = v
                else:
                    cur.pop(f, None)
    forget()
    try:
        db.set_setting(KEY, json.dumps(saved))
    finally:
        forget()
    return table()


def plan_id(currency: str, plan: str, period: str) -> str | None:
    """The Razorpay plan to subscribe to for this currency, or None to use the rupee plan. As in table(), the currency's
    own plan is used only when both its plans for the period exist."""
    from . import cashfree
    if currency in (None, "", "INR") or cashfree.on():        # Cashfree: every price is charged in rupees
        return None
    row, suffix = table().get(currency) or {}, "_year" if period == "year" else ""
    if not (row.get(f"plan_basic{suffix}") and row.get(f"plan_pro{suffix}")):
        return None
    return row[f"plan_{plan}{suffix}"]


def all_plan_ids() -> dict[str, tuple[str, str, str]]:
    """{plan id: (currency, plan, period)} for every currency's plans, so a renewal can be matched to its plan."""
    from . import cashfree
    out = {}
    if cashfree.on():
        return out
    for code, row in table().items():
        for plan in ("basic", "pro"):
            for period, suffix in (("month", ""), ("year", "_year")):
                pid = row.get(f"plan_{plan}{suffix}")
                if pid:
                    out[pid] = (code, plan, period)
    return out
