"""Regular and special dividends: the one rule every dividend yield and payout is worked out by, in both markets.

A dividend yield is of the regular dividends with an ex-date in the 12 months to the close. A special dividend is left out of it and shown apart,
with its amount and its day (invest236: Costco's $30 of 24 Nov 2026 made its yield 3.40% and its payout 172%; its regular $5.71 is 0.54% of the price).

Which dividend is special:
- the exchange's own word, where payments are named: India's exchanges call a special dividend special, so one that they don't is never taken for
  one by its size (Release 237: TCS's yearly final ₹31, listed as "Dividend - Rs 31 Per Share" beside ₹12 interims, made its yield 1.41%);
- else, from the payment history alone (US price histories name none): a payment at least BIG times the regular one, that does not carry on. It
  stands beside the regular ones (off their schedule: EXTRA times is enough), or the payment after it went back to the regular size, or the company
  has paid such one-offs before. Paid in a regular one's place (CME's 7.45 of Mar 2026, its quarter's payment and its yearly extra in one), only
  what is above the regular payment is special. A payment in a regular one's place that came about the same day of the year before or after too, up
  to FINAL times the regular one, is the year's larger final dividend and counts whole (HSBC's fourth interim: $1.80, then $2.25, beside $0.50s).
A one-off is rare and apart: OFTEN of them in one stretch of WINDOW days are a second line of regular payments (Itau's and Bradesco's quarterly ones beside
their small monthly ones), and one that an ordinary payment comes near in size is one of a payment that varies (Petrobras).
The history must show a regular payment to compare with: at least MIN_OTHERS others within WINDOW days, STEADY of them about one size. Without one
(a yearly payer, an interim and a final of different sizes, a payment that varies with profit) nothing is called special and every payment counts.

A business split off (31 Dec 2026): a dividend from before it was paid by the whole company, and today's price is of what is left. It counts at the part
of the price that stayed with the company on that day, by the exchange's own two prices (demergers.kept); where those aren't at hand it is left out, and
the page says which (`parted_words`). A US price history gives such amounts in today's terms already."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median

RULE = 2                # the version a stored page's yield was worked out by (stock_pages.with_regular_yield)
WINDOW = 400            # days either side in which the regular payments are looked for
MIN_OTHERS = 3
STEADY = 0.75
NEAR = (0.6, 1.6)       # a payment within these times the regular one is a regular one
BIG = 3.0               # in a regular payment's place
EXTRA = 2.0             # off the regular schedule
OFTEN = 3               # this many in one stretch of WINDOW days are no one-offs
FINAL = 6.0             # a yearly final is no larger than this many regular payments (a retailer's yearly extra, paid with one, is eight or more)
YEARLY = 45             # days either side of a year in which the same payment of another year is looked for
OFF = 0.6               # off the schedule: closer to a regular payment than this share of the usual gap


def _day(s) -> date | None:
    try:
        return date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def _amount(d: dict) -> float | None:
    try:
        v = float(d.get("amount"))
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _yearly(r: dict, rows: list[dict], usual: float) -> bool:
    """Whether a payment is the larger one a company makes every year: one of about its size a year before or after it."""
    return r["amount"] <= FINAL * usual and any(
        abs(abs((o["date"] - r["date"]).days) - 365) <= YEARLY and NEAR[0] * r["amount"] <= o["amount"] <= NEAR[1] * r["amount"]
        for o in rows if o is not r and not o["said"])


def marked(payments) -> list[dict]:
    """[{"date", "amount", "special": the part of the amount that is special, 0 for a regular payment}], oldest first, from payments
    [{"date", "amount", "special"?: True when named so, "named"?: True when the exchange named its kind}] on one share basis."""
    rows = [{"date": d, "amount": a, "said": bool(p.get("special")), "named": bool(p.get("named"))}
            for p in payments or [] if isinstance(p, dict) and (d := _day(p.get("date"))) and (a := _amount(p))]
    rows.sort(key=lambda r: (r["date"], -r["amount"]))
    part = [r["amount"] if r["said"] else 0.0 for r in rows]
    earlier_one_off = any(part)
    for i, r in enumerate(rows):
        if r["said"] or r["named"]:
            continue
        others = [(o["date"], o["amount"]) for j, o in enumerate(rows) if j != i and not o["said"] and abs((o["date"] - r["date"]).days) <= WINDOW]
        if len(others) < MIN_OTHERS:
            continue
        usual = median(a for _, a in others)
        regular = [(d, a) for d, a in others if NEAR[0] * usual <= a <= NEAR[1] * usual]
        if len(regular) < STEADY * len(others) or r["amount"] < EXTRA * usual:
            continue
        days = sorted(d for d, _ in regular)
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        gap = median(gaps) if gaps else 0
        if min(abs((d - r["date"]).days) for d in days) < OFF * gap:
            part[i] = r["amount"]                                    # beside the regular payments
        elif r["amount"] >= BIG * usual and not _yearly(r, rows, usual):
            after = next(((d, a) for d, a in sorted(others) if d > r["date"]), None)
            if (after and after[1] <= NEAR[1] * usual) or (after is None and earlier_one_off):
                beside = min((x for x in regular if x[0] > r["date"]), default=None) or max(regular)
                part[i] = r["amount"] - beside[1]                    # in a regular payment's place
        earlier_one_off = earlier_one_off or part[i] > 0
    guessed = [i for i, r in enumerate(rows) if part[i] > 0 and not r["said"]]
    near = lambda i, j: i != j and abs((rows[i]["date"] - rows[j]["date"]).days) <= WINDOW                      # noqa: E731
    spans = [guessed[k:k + OFTEN] for k in range(len(guessed) - OFTEN + 1)]
    often = {i for g in spans if near(g[0], g[-1]) for i in g}
    usual_size = {i for i in guessed if any(near(i, j) and not part[j] and rows[j]["amount"] >= NEAR[0] * rows[i]["amount"] for j in range(len(rows)))}
    for i in often | usual_size:
        part[i] = 0.0
    return [{"date": r["date"].isoformat(), "amount": r["amount"], "special": round(p, 6)} for r, p in zip(rows, part)]


def of_today(payments, end: date, start: date) -> tuple[list[dict], dict]:
    """The payments as today's company would have paid them, from each one's "parted" ([[ex-date, the part of the price that stayed, or None]],
    stock_pages.dividend_list) up to `end`; and {"at": the latest such ex-date, "out": how many are left out, "level": how many are counted in
    part}, of the payments after `start`."""
    out, said = [], {"at": None, "out": 0, "level": 0}
    for p in payments or []:
        cuts = [c for c in (p.get("parted") or [] if isinstance(p, dict) else []) if (_day(c[0]) or date.max) <= end]
        if not cuts:
            out.append(p)
            continue
        read = all(c[1] for c in cuts)
        if (d := _day(p.get("date"))) and start < d <= end:
            said["at"] = max([said["at"] or "", *(c[0] for c in cuts)])
            said["level" if read else "out"] += 1
        if read and (a := _amount(p)):
            for _, part in cuts:
                a *= part
            out.append({**p, "amount": round(a, 6)})
    return out, said


def year(payments, as_of) -> dict | None:
    """The dividends with an ex-date in the 365 days to `as_of`: {"total", "regular", "special", "specials": [{"date", "amount"}], "count"};
    with "parted" (of_today) when a business was split off after one of them. None without a day."""
    end = _day(as_of)
    if end is None:
        return None
    start = end - timedelta(days=365)
    payments, parted = of_today(payments, end, start)
    got = [m for m in marked(payments) if start < _day(m["date"]) <= end]
    total, special = sum(m["amount"] for m in got), sum(m["special"] for m in got)
    return {"total": round(total, 6), "regular": round(total - special, 6), "special": round(special, 6), "count": len(got),
            "specials": [{"date": m["date"], "amount": round(m["special"], 4)} for m in got if m["special"] > 0],
            **({"parted": parted} if parted["at"] else {})}


def shown(payments, price, as_of) -> dict | None:
    """What a page keeps of a company's dividends at a close: {"div_yield": the regular dividends' (%), "div_special": the specials a share or None,
    "div_special_at": the latest one's ex-date, "div_special_n", "div_rule"}, and "div_parted" (its day), "div_parted_out" (how many dividends are
    left out) when a business was split off within the year: no yield when nothing is left to count. None without a price or a day."""
    y = year(payments, as_of)
    try:
        price = float(price)
    except (TypeError, ValueError):
        return None
    if y is None or not price > 0:
        return None
    parted = y.get("parted") or {}
    return {"div_yield": round(y["regular"] / price * 100, 2) if y["count"] or not parted.get("out") else None, "div_special": round(y["special"], 4) or None,
            "div_special_at": y["specials"][-1]["date"] if y["specials"] else None, "div_special_n": len(y["specials"]) or None, "div_rule": RULE,
            **({"div_parted": parted["at"], "div_parted_out": parted["out"] or None} if parted else {})}


def money(v: float, cur: str) -> str:
    text = f"{v:,.2f}"
    return cur + (text[:-3] if text.endswith(".00") else text)


def day_words(iso) -> str:
    d = _day(iso)
    return f"{d.day} {d:%b %Y}" if d else ""


def special_words(amount, at, n, cur: str) -> str:
    """"a special dividend of $30 (24 Nov 2026)", "2 special dividends of $8 in all (the latest 27 Dec 2026)"; "" without one."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return ""
    if amount <= 0:
        return ""
    when = day_words(at)
    if n and n > 1:
        return f"{n} special dividends of {money(amount, cur)} in all" + (f" (the latest {when})" if when else "")
    return f"a special dividend of {money(amount, cur)}" + (f" ({when})" if when else "")


def apart_words(f: dict | None, cur: str | None = None) -> str:
    """The special dividends a page's yield leaves out, from its kept facts; "" when there are none."""
    f = f or {}
    return special_words(f.get("div_special"), f.get("div_special_at"), f.get("div_special_n"), cur or ("$" if f.get("currency") == "USD" else "₹"))


def parted_words(f: dict | None, year_: dict | None = None) -> str:
    """How the dividends from before a business was split off are counted, from a page's kept facts (or `year_`, a `year`'s own answer); "" when
    there are none."""
    p = (year_ or {}).get("parted") or {}
    at, out = (p.get("at"), p.get("out")) if year_ is not None else ((f or {}).get("div_parted"), (f or {}).get("div_parted_out"))
    if not at:
        return ""
    if out:
        return f"Dividends from before {day_words(at)}, when a business was split off, are left out: they were the whole company's"
    return f"Dividends from before {day_words(at)}, when a business was split off, are counted at the part that stayed with this company"
