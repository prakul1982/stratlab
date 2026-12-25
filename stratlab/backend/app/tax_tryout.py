"""The advance-tax try-out for a visitor with no account (tax122; the landing page /tax/advance-tax).

A visitor uploads their broker's tax P&L or tradebook (or picks the built-in sample) and gets the summary the tax report and Tax tools
already work out: short-term and long-term gains, the long-term exemption, intraday and F&O business income, the tax estimate and the
advance tax due by each instalment. Nothing here is a new tax rule: the file is read by holdings_file.parse_trades, the gains and the
estimate come from tax_lots (compute, years_with_total) and the instalments from money_advance_tax (due_dates, schedule), the same
functions the signed-in pages call, on the same inputs a new account starts from (new regime, no other income, no TDS or advance tax
paid yet).

Nothing is stored. The file is read from the request body in memory, worked out, and dropped with the answer: no account, no setting, no
trade, no file and no result is written, and nothing about the visitor is kept. The per-address limit lives in memory under a salted hash of
the address (the salt is random per process and never written down) and goes when the hour ends or the process restarts. The file is held to
TRY_MAX_BYTES, one read runs at a time (a crowd of visitors never queues an account's request behind them), and the whole site's reads an hour
are capped. Arithmetic on the visitor's own file; never a view on what to do."""
import hashlib
import secrets
import threading
from datetime import date, datetime, timezone

from . import holdings_file, instrument_kinds, money_advance_tax as adv, tax_lots, tax_total
from .responses import err

TRY_MAX_BYTES = 5 * 1024 * 1024        # a file from the broker is a few hundred KB; the signed-in import takes 10 MB, this is half of it
PER_ADDRESS_PER_HOUR = 8               # reads from one address an hour (the built-in sample isn't counted: it reads no file)
READS_PER_HOUR = 600                   # reads an hour for all visitors together, whatever the addresses
WAIT_SECONDS = 15                      # how long a read waits for the one running before it says "busy"
SAMPLE_PER_HOUR = 120                  # sample views from one address an hour (cheap, but never unbounded)
MAX_PROBLEMS = 5

_SALT = secrets.token_bytes(16)
_lock = threading.Lock()
_run_lock = threading.Lock()
_hour = ""
_reads: dict[str, int] = {}
_samples: dict[str, int] = {}
_total = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _who(address: str) -> str:
    return hashlib.sha256(_SALT + (address or "?").encode()).hexdigest()[:24]


def _roll(hour: str) -> None:
    global _hour, _total
    if hour != _hour:
        _hour, _total = hour, 0
        _reads.clear()
        _samples.clear()


def _today() -> date:
    from . import money_routes          # late: it imports the tax code this file also uses
    return money_routes.today()


# ---------- what the page says it does and doesn't know ----------
NOTES = [
    "Worked out from this file alone: new tax regime, no salary or other income, and no TDS or advance tax paid yet. Your own figures can "
    "change the amount.",
    "Shown by the rules in the Income-tax Act as of FY 2026-27. An estimate, not tax advice: check it with your CA.",
]


FILE_NOTE_OTHER = ("Worked out from this file and the salary and other income you typed. New tax regime; the tax on that income is taken as already cut as "
                   "TDS by your employer, so this is what your trades add; the TDS you typed comes off too.")
FILE_NOTE_TDS = "Worked out from this file and the TDS you typed: new tax regime, no salary or other income, and no advance tax paid yet."


def _tax_of(y: dict) -> float:
    """The year's total tax as the tax report works it out, rounded as the return rounds it (money_routes._advance_year does the same)."""
    t = y["total"]
    if not t.get("available"):
        return 0.0
    rounded = (t.get("rounded") or {}).get("tax")
    return float(t["total"] if rounded is None else rounded)


def _working(t: dict) -> list[dict]:
    """The report's own steps from the gains to the tax (tax_total's lines between the total income and the estimate), so the figure can be
    followed by hand: the unused basic exemption, the gains left at each rate, the slab tax, any rebate, surcharge and cess (Release 236)."""
    if not t.get("available"):
        return []
    lines = t["lines"]
    first = next((i for i, ln in enumerate(lines) if ln["label"] == "Total income"), -1) + 1
    last = next((i for i, ln in enumerate(lines) if ln["kind"] == "total"), len(lines))
    return [{"label": ln["label"], "amount": ln["amount"]} for ln in lines[first:last]]


def _year_row(y: dict) -> dict:
    """One year as the page lists it: the figures the tax report's year headline shows."""
    ex = y["exemption"]
    lt_taxable = sum(b["taxable"] for b in y["buckets"] if b["key"].startswith("lt"))
    fno = y["business"]
    return {"fy": y["fy"], "label": y["label"],
            "stcg": y["stcg"], "ltcg": y["ltcg"],
            "exemption": {"limit": ex["limit"], "used": ex["used"], "left": ex["left"]},
            "ltcg_taxable": round(lt_taxable, 2),
            "intraday": {"count": y["intraday"]["count"], "pnl": y["intraday"]["pnl"], "turnover": y["intraday"]["turnover"]},
            "fno": {"trades": fno["trades"], "net": fno["net"], "turnover": fno["turnover"]} if fno["segments"] else None,
            "carry_forward": y["carry_forward"], "tax": round(_tax_of(y), 2), "count": y["count"],
            "gf_missing": y["gf_missing"], "rebate": (y["total"].get("rebate") or 0.0) if y["total"].get("available") else 0.0,
            "working": _working(y["total"]),
            "income": ((y["total"].get("income") or {}).get("total") or 0.0) if y["total"].get("available") else 0.0}


def work_out(trades: list[dict], business: list[dict], acts: dict, today: date, tds: float = 0.0, inputs: dict | None = None) -> dict:
    """The summary for these trades and F&O totals: every year in them with its gains, the exemption and the estimated tax, and the
    current year's instalments (tax_lots and money_advance_tax, as Tax tools works them out with nothing entered). `inputs` (tax165): the
    tax engine's per-year inputs ({fy: the fields tax_total.clean reads}), such as the salary a visitor typed; none by default."""
    inputs = inputs or {}
    t = today.isoformat()
    cur = tax_lots.fy_of(t)
    c = tax_lots.compute(trades, acts, {}, t)
    equity, units = tax_lots.split_units(c)
    unit_rows = instrument_kinds.bucket_rows(units, c["names"])
    fys = sorted({r["fy"] for r in c["realised"]} | {i["fy"] for i in c["intraday"]} | {b["fy"] for b in business} | {cur}, reverse=True)
    got = tax_lots.years_with_total(fys, equity, c["intraday"], unit_rows, units, c["names"], business, inputs, {}, limit=0)

    def tax_by(cut: str | None) -> float:
        """The current year's tax on the sales up to `cut` (a due date): gains that arise later fall in the later instalments (section 234C)."""
        rows = [r for r in equity if cut is None or r["sold"] <= cut]
        other = [r for r in units if cut is None or r["sold"] <= cut]
        y = tax_lots.years_with_total([cur], rows, c["intraday"], instrument_kinds.bucket_rows(other, c["names"]), other, c["names"],
                                      business, inputs, {}, limit=0)[cur]
        return _tax_of(y)
    full = tax_by(None)
    upto = [tax_by(d["date"]) for d in adv.due_dates(cur)]
    biz = any(b["fy"] == cur for b in business) or any(i["fy"] == cur for i in c["intraday"])
    sched = adv.schedule(cur, full, upto, tds, [], today, biz, False)
    inst = [{"n": r["n"], "date": r["date"], "label": r["label"], "pct": r["pct"], "required": r["required"], "status": r["status"]}
            for r in sched["instalments"]]
    years = [_year_row(got[fy]) for fy in fys if got[fy]["count"] or got[fy]["intraday"]["count"] or got[fy]["business"]["segments"] or fy == cur]
    unmatched = {u["key"] for u in c["unmatched"]}
    return {"as_of": t, "fy": cur, "label": tax_lots.fy_label(cur),
            "year": next(y for y in years if y["fy"] == cur), "other_years": [y for y in years if y["fy"] != cur],
            "advance": {"tax": sched["tax"], "net": sched["net"], "due": sched["due"], "threshold": sched["threshold"], "instalments": inst,
                        "by_dec": next((r for r in inst if r["n"] == 2), None), "by_mar": next((r for r in inst if r["n"] == 3), None),
                        "business": biz,
                        # 1% a month on the dates already passed, as if nothing has been paid (nothing is entered here): Release 236
                        "interest": sched["interest_234c"], "passed": sum(r["status"] == "passed" for r in sched["instalments"])},
            "unmatched": {"companies": len(unmatched), "lines": len(c["unmatched"])},
            "notes": NOTES, "disclaimer": tax_lots.DISCLAIMER}


# ---------- reading a file ----------
def _with_income(trades: list[dict], business: list[dict], acts: dict, today: date, tds: float, other: float) -> dict:
    """work_out() on top of a salary and other income (tax165): the tax on that income alone is taken as TDS the employer cuts, so the
    instalments are what the gains add. One way for a typed figure and a file (Release 225, P0-2: a file ignored the salary typed above it and
    said "No advance tax is due"). `rebate_ended`: the section 87A rebate the salary alone had and the gains take away (P2-12), with the income
    limit it ends at."""
    cur = tax_lots.fy_of(today.isoformat())
    inputs = {cur: {"other": other, "salary": other}} if other else None
    alone = work_out([], [], {}, today, 0.0, inputs) if other else None
    salary_tax = alone["advance"]["tax"] if alone else 0.0
    out = work_out(trades, business, acts, today, tds + salary_tax, inputs)
    ended = None
    if alone and alone["year"]["rebate"] - out["year"]["rebate"] > 0.5:
        limit = (tax_total.rules(cur, "new") or {}).get("rebate_limit") or 0
        ended = {"lost": round(alone["year"]["rebate"] - out["year"]["rebate"], 2), "left": round(out["year"]["rebate"], 2), "limit": limit,
                 "income": out["year"]["income"]}
    return {**out, "tds": tds, "other": other, "salary_tax": round(salary_tax, 2), "rebate_ended": ended}


def read(data: bytes, filename: str, match, acts_for, today: date | None = None, other: float = 0.0, tds: float = 0.0) -> dict:
    """The summary for an uploaded file. `match`: main.tax_match (a trade's listed company), `acts_for(symbols)`: each company's stored
    bonuses and splits. `other` and `tds`: the salary and TDS typed on the page, counted with the file as with typed gains. Raises the
    API's 400 for a file that can't be read. Nothing is kept."""
    oth, paid = _amount(other, "Salary and other income", low=0.0), _amount(tds, "TDS already paid", low=0.0)
    if not data:
        err(400, "bad_file", "That file is empty.")
    if len(data) > TRY_MAX_BYTES:
        err(413, "file_too_big", f"That file is larger than {TRY_MAX_BYTES // (1024 * 1024)} MB. Sign in to upload a larger one, "
                                 "or split the tradebook by year.")
    try:
        parsed = holdings_file.parse_trades(data, filename)
    except holdings_file.FileError as e:
        err(400, "bad_file", str(e))
    trades, missed = match(parsed["trades"])
    business = parsed.get("business") or []
    if not trades and not business:
        err(400, "bad_file", "No sales or purchases could be read from that file. Use the tax P&L or the tradebook from your broker's "
                             "console (Zerodha, Groww, Upstox, Angel One, ICICI Direct or HDFC Securities).")
    today = today or _today()
    syms = sorted({t["sym"] for t in trades if t.get("sym") and t.get("src") != "pnl"})
    out = _with_income(trades, business, acts_for(syms) if syms else {}, today, paid, oth)
    out["notes"] = [FILE_NOTE_OTHER, NOTES[1]] if oth else [FILE_NOTE_TDS, NOTES[1]] if paid else NOTES
    problems = parsed.get("problems") or []
    return {**out, "sample": False, "broker": parsed["broker"], "kind": parsed["kind"], "read": len(trades),
            "fno_lines": sum(b["trades"] for b in business), "problem_count": len(problems), "problems": problems[:MAX_PROBLEMS],
            "not_listed": len(missed), "skipped": parsed.get("skipped", [])[:MAX_PROBLEMS]}


def sample_trades(today: date) -> tuple[list[dict], list[dict]]:
    """The built-in sample: made-up round numbers for this financial year, no real company in it (the names say "Sample"). One long-term
    sale above the exemption, one short-term, one same-day (intraday) and an F&O total. conv129: every sale is made by 15 June, so the sample's
    instalments are the plain 15%, 45%, 75% and 100% of the year's tax, the ladder the ad and the landing's first screen show (₹16,900:
    ₹2,535, ₹7,605, ₹12,675, ₹16,900); the dates are held to today for a sample drawn early in the year."""
    cur = tax_lots.fy_of(today.isoformat())

    def d(y: int, m: int, day: int) -> str:
        return min(date(y, m, day), today).isoformat()

    def trade(name: str, when: str, side: str, qty: int, price: int) -> dict:
        return {"d": when, "side": side, "qty": float(qty), "price": float(price), "symbol": name, "name": name, "isin": "", "src": "tradebook", "t": ""}
    trades = [
        trade("Sample company A", d(cur - 2, 6, 10), "B", 500, 1000), trade("Sample company A", d(cur, 6, 12), "S", 500, 2000),
        trade("Sample company B", d(cur, 4, 8), "B", 400, 500), trade("Sample company B", d(cur, 5, 20), "S", 400, 750),
        trade("Sample company C", d(cur, 6, 4), "B", 100, 1000), trade("Sample company C", d(cur, 6, 4), "S", 100, 1100),
    ]
    fno = {"seg": "fno", "fy": cur, "first": d(cur, 4, 10), "last": d(cur, 6, 5), "trades": 40, "pnl": 50000.0, "charges": 5000.0, "stt": 800.0,
           "turnover": 900000.0, "turnover_contract": 900000.0, "options": {"pnl": 50000.0, "turnover": 900000.0, "trades": 40},
           "futures": {"pnl": 0.0, "turnover": 0.0, "trades": 0}, "by": [{"u": "Sample index", "pnl": 50000.0, "turnover": 900000.0, "trades": 40}],
           "src": "sample"}
    return trades, [fno]


def sample(today: date | None = None) -> dict:
    today = today or _today()
    trades, business = sample_trades(today)
    return {**work_out(trades, business, {}, today), "sample": True, "broker": "Sample", "kind": "sample", "read": len(trades), "fno_lines": 40,
            "problem_count": 0, "problems": [], "not_listed": 0, "skipped": []}


# ---------- typed numbers: the no-file route (an in-app browser can't always open a file picker) ----------
TYPED_MAX = 1_000_000_000              # a typed amount is held to ±₹100 crore
TYPED_NOTE = ("Worked out from the figures you typed, counted as if made by 15 June, so each instalment is its usual share of the year's tax. "
              "New tax regime, no other income; the TDS you typed comes off the tax first.")
# tax165: with a salary typed (most of the ad's visitors have one) the gains are taxed on top of it, and the tax on the salary alone is taken as
# already cut by the employer, so the instalments are what the gains add
TYPED_NOTE_OTHER = ("Worked out from the figures you typed, counted as if made by 15 June. New tax regime; the tax on your salary and other "
                    "income is taken as already cut as TDS by your employer, so this is what your gains add; the TDS you typed comes off too.")


def _amount(v, name: str, low: float = -TYPED_MAX) -> float:
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        err(400, "bad_number", f"{name} should be a number in rupees.")
    if x != x or x in (float("inf"), float("-inf")) or x > TYPED_MAX or x < low:
        err(400, "bad_number", f"{name} is out of range.")
    return round(x, 2)


def typed(stcg, ltcg, business, tds, today: date | None = None, other=0.0) -> dict:
    """The summary for amounts a visitor typed (short-term and long-term gains on shares, F&O and intraday income, TDS already paid): the
    same tax_lots and money_advance_tax code as a file, fed one made-up purchase and sale per amount, all dated as if made by the first due
    date. Nothing is kept.

    tax165: `other` is the year's salary and other income (taken as salary). Without it the gains alone meet the basic exemption and the 87A
    rebate, which someone with a salary has already used, so the answer was ₹0 for most visitors. With it the year is worked out on that
    income too (the tax engine's inputs), and the tax on the salary alone (the same engine, no trades) counts as TDS the employer cuts: the
    instalments are what the gains add."""
    today = today or _today()
    st, lt, bz = _amount(stcg, "Short-term gains"), _amount(ltcg, "Long-term gains"), _amount(business, "F&O and intraday income")
    tds = _amount(tds, "TDS already paid", low=0.0)
    oth = _amount(other, "Salary and other income", low=0.0)
    cur = tax_lots.fy_of(today.isoformat())
    sold = min(date(cur, 4, 2), today).isoformat()

    def trade(name: str, when: str, side: str, price: float) -> dict:
        return {"d": when, "side": side, "qty": 1.0, "price": price, "symbol": name, "name": name, "isin": "", "src": "tradebook", "t": ""}

    def pair(name: str, gain: float, bought: str) -> list[dict]:
        return [trade(name, bought, "B", 1.0 if gain >= 0 else 1.0 - gain), trade(name, sold, "S", 1.0 + gain if gain >= 0 else 1.0)]
    trades: list[dict] = []
    if st:
        trades += pair("Typed short-term", st, date.fromordinal(date.fromisoformat(sold).toordinal() - 30).isoformat())     # not the same day: that is intraday
    if lt:
        trades += pair("Typed long-term", lt, date(cur - 2, 4, 1).isoformat())
    business_rows = []
    if bz:
        business_rows = [{"seg": "fno", "fy": cur, "first": sold, "last": sold, "trades": 1, "pnl": bz, "charges": 0.0, "stt": 0.0,
                          "turnover": abs(bz), "turnover_contract": abs(bz), "options": {"pnl": bz, "turnover": abs(bz), "trades": 1},
                          "futures": {"pnl": 0.0, "turnover": 0.0, "trades": 0}, "by": [{"u": "Typed", "pnl": bz, "turnover": abs(bz), "trades": 1}],
                          "src": "typed"}]
    out = _with_income(trades, business_rows, {}, today, tds, oth)
    return {**out, "sample": False, "typed": True, "broker": "Typed figures", "kind": "typed", "read": len(trades), "fno_lines": 1 if bz else 0,
            "problem_count": 0, "problems": [], "not_listed": 0, "skipped": [],
            "notes": [TYPED_NOTE_OTHER if oth else TYPED_NOTE, NOTES[1]]}


# ---------- limits ----------
def check(address: str, sample_only: bool = False, now: datetime | None = None) -> str:
    """Count one read for this address in this hour and return its salted key; raises 429 over the address's limit, 503 over the site's."""
    global _total
    hour = (now or _now()).strftime("%Y-%m-%dT%H")
    who = _who(address)
    with _lock:
        _roll(hour)
        if sample_only:
            if _samples.get(who, 0) >= SAMPLE_PER_HOUR:
                err(429, "tryout_limit", "That's a lot of views in an hour. Try again a little later.")
            _samples[who] = _samples.get(who, 0) + 1
            return who
        if _reads.get(who, 0) >= PER_ADDRESS_PER_HOUR:
            err(429, "tryout_limit", f"That's {PER_ADDRESS_PER_HOUR} files in an hour without an account. Try again in a little while, "
                                     "or sign in free: there is no hourly limit on your own report.")
        if _total >= READS_PER_HOUR:
            err(503, "tryout_busy", "Lots of people are trying their files right now. Try again in a few minutes, or sign in free.")
        _reads[who] = _reads.get(who, 0) + 1
        _total += 1
    return who


def release(who: str) -> None:
    """Give a read back (the file never got read: the server was busy), so a refused try doesn't use up the address's hour."""
    global _total
    with _lock:
        if _reads.get(who):
            _reads[who] -= 1
            _total = max(0, _total - 1)


def run(data: bytes, filename: str, address: str, match, acts_for, other: float = 0.0, tds: float = 0.0) -> dict:
    """One read for a visitor: within the address's and the site's hourly limits, one at a time."""
    who = check(address)
    if not _run_lock.acquire(timeout=WAIT_SECONDS):
        release(who)
        err(503, "tryout_busy", "Another file is being read. Try again in a minute.")
    try:
        return read(data, filename, match, acts_for, other=other, tds=tds)
    finally:
        _run_lock.release()
